"""
Reconciles the local SQLite state cache against live MT5 broker data on
startup. This is where "(b) local state file, reconciled against MT5" from
the design decision actually gets implemented.

Rule: the broker is always the source of truth. The local store is only a
convenience cache of level_index -> ticket mapping; if it disagrees with
what MT5 actually has open, MT5 wins and the local row is corrected.
"""
import logging

from src.config.grid_config import GridConfig
from src.domain.grid_level import LevelState
from src.infrastructure.mt5_order_repository import MT5OrderRepository
from src.infrastructure.state_store import GridStateStore

logger = logging.getLogger(__name__)


def _parse_level_index_from_comment(comment: str, expected_prefix: str) -> int | None:
    prefix = f"{expected_prefix}:"
    if not comment.startswith(prefix):
        return None
    try:
        return int(comment[len(prefix):])
    except ValueError:
        return None


def reconcile(store: GridStateStore, repo: MT5OrderRepository, config: GridConfig) -> None:
    local_levels = {lvl.level_index: lvl for lvl in store.load_all()}
    live_pending = repo.fetch_live_pending_orders()
    live_positions = repo.fetch_live_positions()

    live_pending_by_index = {}
    for order in live_pending:
        idx = _parse_level_index_from_comment(order.comment, config.trade_comment)
        if idx is not None:
            live_pending_by_index[idx] = order

    live_position_by_index = {}
    for pos in live_positions:
        idx = _parse_level_index_from_comment(pos.comment, config.trade_comment)
        if idx is not None:
            live_position_by_index[idx] = pos

    for idx, level in local_levels.items():
        if idx in live_position_by_index:
            pos = live_position_by_index[idx]
            if level.state != LevelState.FILLED or level.position_ticket != pos.ticket:
                logger.warning(
                    "Reconcile: level %s was %s locally, MT5 shows open position ticket=%s -> correcting to FILLED",
                    idx, level.state, pos.ticket,
                )
                level.state = LevelState.FILLED
                level.position_ticket = pos.ticket
                level.order_ticket = 0
                store.upsert(level)

        elif idx in live_pending_by_index:
            order = live_pending_by_index[idx]
            if level.state != LevelState.PENDING or level.order_ticket != order.ticket:
                logger.warning(
                    "Reconcile: level %s was %s locally, MT5 shows pending order ticket=%s -> correcting to PENDING",
                    idx, level.state, order.ticket,
                )
                level.state = LevelState.PENDING
                level.order_ticket = order.ticket
                level.position_ticket = 0
                store.upsert(level)

        else:
            # MT5 has neither a pending order nor a position for this level.
            # Either it was closed/cancelled externally, or it's a stale FILLED
            # level whose position already got closed (e.g. hit profit target
            # while the EA was offline). Either way it needs to be treated as
            # eligible for a fresh pending order on the next engine cycle.
            if level.state != LevelState.CLOSED:
                logger.warning(
                    "Reconcile: level %s was %s locally, MT5 shows nothing for it -> marking CLOSED for refill",
                    idx, level.state,
                )
                level.state = LevelState.CLOSED
                level.order_ticket = 0
                level.position_ticket = 0
                store.upsert(level)

    known_indices = set(local_levels.keys())
    orphan_pending = set(live_pending_by_index.keys()) - known_indices
    orphan_positions = set(live_position_by_index.keys()) - known_indices
    if orphan_pending or orphan_positions:
        logger.error(
            "Reconcile found orphaned MT5 orders/positions with our magic number but "
            "no local record: pending=%s positions=%s -- investigate manually before trading",
            orphan_pending, orphan_positions,
        )
