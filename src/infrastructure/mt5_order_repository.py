"""
Translates grid domain operations into IMT5Client calls.

GridEngine talks to this, never to IMT5Client directly -- this is the layer
that knows "a SELL grid level becomes a SELL_STOP order", not the client.
"""
import logging

from src.config.grid_config import GridConfig
from src.domain.grid_level import GridLevel, Direction, LevelState
from src.infrastructure.mt5_client import IMT5Client, MT5OrderType

logger = logging.getLogger(__name__)


class MT5OrderRepository:
    def __init__(self, client: IMT5Client, config: GridConfig):
        self._client = client
        self._config = config

    def place_level(self, level: GridLevel) -> bool:
        if level.state != LevelState.PENDING:
            raise ValueError(f"Cannot place level {level.level_index}: state is {level.state}, expected PENDING")
        level.price = self._client.normalize_price(self._config.symbol, level.price)
        order_type = MT5OrderType.BUY_STOP if level.direction == Direction.BUY else MT5OrderType.SELL_STOP
        comment = f"{self._config.trade_comment}:{level.level_index}"
        result = self._client.place_pending_order(
            symbol=self._config.symbol, order_type=order_type, price=level.price,
            lot_size=level.lot_size, magic_number=self._config.magic_number, comment=comment,
        )
        if not result.success:
            logger.error(
                "Failed to place level %s at %.2f: %s",
                level.level_index, level.price, result.error_message,
            )
            return False
        level.order_ticket = result.ticket
        logger.info("Placed level %s (%s %.2f lots @ %.2f) ticket=%s",
                     level.level_index, level.direction.name, level.lot_size, level.price, result.ticket)
        return True

    def cancel_level(self, level: GridLevel) -> bool:
        if level.order_ticket == 0:
            return True  # nothing to cancel
        ok = self._client.cancel_pending_order(level.order_ticket)
        if ok:
            level.order_ticket = 0
        return ok

    def close_level(self, level: GridLevel) -> bool:
        if level.position_ticket == 0:
            raise ValueError(f"Cannot close level {level.level_index}: no open position")
        return self._client.close_position(level.position_ticket)

    def fetch_live_positions(self):
        return self._client.get_open_positions(self._config.symbol, self._config.magic_number)

    def fetch_live_pending_orders(self):
        return self._client.get_pending_orders(self._config.symbol, self._config.magic_number)

    def get_symbol_tick(self, symbol: str):
        return self._client.get_symbol_tick(symbol)

    def normalize_price(self, symbol: str, price: float) -> float:
        return self._client.normalize_price(symbol, price)

    def modify_position_stop_loss(self, ticket: int, stop_loss: float) -> bool:
        return self._client.modify_position_stop_loss(ticket, stop_loss)

    def get_current_price(self) -> float:
        return self._client.get_current_price(self._config.symbol)
