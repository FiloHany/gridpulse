"""
Orchestrates the full grid lifecycle: initial build, per-cycle reconciliation,
profit-target exits, and same-price refills.

This class calls domain services (spacing/lot math) and infrastructure
(repository/store) but contains no MT5-API calls and no SQL of its own --
it only coordinates.
"""
import logging

from src.config.grid_config import GridConfig
from src.domain.grid_level import GridLevel, LevelState
from src.domain.spacing_calculator import generate_level_indices, price_for_level, direction_for_level
from src.domain.lot_sizer import lot_for_level, tier_index_for_level
from src.infrastructure.mt5_order_repository import MT5OrderRepository
from src.infrastructure.state_store import GridStateStore
from src.application.reconciler import reconcile

logger = logging.getLogger(__name__)


class GridEngine:
    def __init__(self, config: GridConfig, repo: MT5OrderRepository, store: GridStateStore):
        self._config = config
        self._repo = repo
        self._store = store

    def initialize(self) -> None:
        """
        Builds the full symmetric grid on first run. If state already exists
        (from a previous run), skips building -- reconcile() handles bringing
        it up to date with the live broker state instead.
        """
        existing = self._store.load_all()
        if existing:
            logger.info("Existing grid state found (%d levels), skipping build", len(existing))
            return

        origin_price = self._repo.get_current_price()
        logger.info("Building new grid for %s, origin=%.2f", self._config.symbol, origin_price)

        for idx in generate_level_indices(self._config):
            level = GridLevel(
                level_index=idx,
                direction=direction_for_level(idx),
                price=price_for_level(origin_price, idx, self._config),
                lot_size=lot_for_level(idx, self._config),
                tier_index=tier_index_for_level(idx, self._config),
            )
            placed = self._repo.place_level(level)
            if not placed:
                logger.error(
                    "Failed to place initial level %s -- left as PENDING with no ticket, "
                    "will retry on next cycle", idx,
                )
            self._store.upsert(level)

    def run_cycle(self) -> None:
        """
        One iteration of the engine loop:
        1. Reconcile local state against live broker truth.
        2. Close any FILLED level that has hit its profit target.
        3. Refill any CLOSED level with a fresh pending order at the same price.
        4. Retry placing any level that's PENDING locally but has no live order
           (covers failed placements from initialize() or a prior cycle).
        """
        reconcile(self._store, self._repo, self._config)

        live_positions_by_ticket = {p.ticket: p for p in self._repo.fetch_live_positions()}
        live_pending_tickets = {o.ticket for o in self._repo.fetch_live_pending_orders()}

        for level in self._store.load_all():
            if level.state == LevelState.FILLED:
                self._check_profit_target(level, live_positions_by_ticket)
            elif level.state == LevelState.CLOSED:
                self._refill(level)
            elif level.state == LevelState.PENDING and level.order_ticket == 0:
                self._retry_placement(level)
            elif level.state == LevelState.PENDING and level.order_ticket not in live_pending_tickets:
                # order_ticket set locally but broker doesn't have it and reconcile
                # didn't already correct it this cycle -- treat as lost, retry placement
                logger.warning("Level %s has stale ticket %s, retrying placement",
                                level.level_index, level.order_ticket)
                level.order_ticket = 0
                self._retry_placement(level)

    def _check_profit_target(self, level: GridLevel, live_positions_by_ticket: dict) -> None:
        pos = live_positions_by_ticket.get(level.position_ticket)
        if pos is None:
            return  # will be corrected by reconcile() next cycle

        self._update_trailing_stop(level, pos)

        if pos.profit_usd >= self._config.profit_target_usd:
            logger.info(
                "Level %s hit profit target (%.2f USD >= %.2f USD), closing",
                level.level_index, pos.profit_usd, self._config.profit_target_usd,
            )
            if self._repo.close_level(level):
                level.mark_closed()
                self._store.upsert(level)
            else:
                logger.error("Failed to close level %s (ticket %s), will retry next cycle",
                              level.level_index, level.position_ticket)

    def _refill(self, level: GridLevel) -> None:
        level.reset_to_pending()
        if self._repo.place_level(level):
            self._store.upsert(level)
        else:
            logger.error("Refill failed for level %s, reverting to CLOSED for retry", level.level_index)
            level.state = LevelState.CLOSED
            self._store.upsert(level)

    def _update_trailing_stop(self, level: GridLevel, pos) -> None:
        """
        Apply a trailing stop only after the position has moved at least 20 pips in
        favor. At 20 pips the stop moves to breakeven, then it advances by 10 pips
        for every additional 20 pips of favorable movement.
        """
        if level.state != LevelState.FILLED:
            return

        tick = self._repo.get_symbol_tick(self._config.symbol)
        pip_size = tick.point * 10
        entry_price = pos.open_price
        current_price = self._repo.get_current_price()
        if pos.direction == "BUY":
            pips = (current_price - entry_price) / pip_size
            if pos.stop_loss == 0.0:
                new_sl = entry_price
            elif pips < 2:
                return
            else:
                trail_steps = int(pips // 2)
                new_sl = entry_price + max(0, trail_steps - 1) * 10 * pip_size
                new_sl = max(entry_price, new_sl)
        else:
            pips = (entry_price - current_price) / pip_size
            if pos.stop_loss == 0.0:
                new_sl = entry_price
            elif pips < 2:
                return
            else:
                trail_steps = int(pips // 2)
                new_sl = entry_price - max(0, trail_steps - 1) * 10 * pip_size
                new_sl = min(entry_price, new_sl)

        if pos.stop_loss != 0.0 and new_sl == pos.stop_loss:
            return

        if self._repo.modify_position_stop_loss(level.position_ticket, new_sl):
            logger.info(
                "Updated stop loss for level %s from %.5f to %.5f",
                level.level_index, pos.stop_loss, new_sl,
            )
        else:
            logger.error("Failed to update stop loss for level %s", level.level_index)

    def _retry_placement(self, level: GridLevel) -> None:
        if self._repo.place_level(level):
            self._store.upsert(level)
