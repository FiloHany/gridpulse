"""
In-memory fake of IMT5Client, used by tests to simulate broker behavior
deterministically -- including fills, which a real terminal can't do on demand.
"""
import itertools

from src.infrastructure.mt5_client import (
    IMT5Client, MT5OrderType, OrderSendResult, SymbolTick,
    PendingOrderSnapshot, PositionSnapshot,
)


class FakeMT5Client(IMT5Client):
    def __init__(self, current_price: float = 4058.58):
        self._connected = False
        self._current_price = current_price
        self._ticket_counter = itertools.count(1000)
        self._pending: dict[int, PendingOrderSnapshot] = {}
        self._positions: dict[int, PositionSnapshot] = {}

    def connect(self) -> bool:
        self._connected = True
        return True

    def disconnect(self) -> None:
        self._connected = False

    def get_current_price(self, symbol: str) -> float:
        return self._current_price

    def get_symbol_tick(self, symbol: str) -> SymbolTick:
        # Use a generic 2-decimal tick for tests unless overridden.
        return SymbolTick(
            bid=self._current_price - 0.05,
            ask=self._current_price + 0.05,
            point=0.01,
            digits=2,
            trade_stops_level=10,
        )

    def normalize_price(self, symbol: str, price: float) -> float:
        tick = self.get_symbol_tick(symbol)
        step = 10 ** -tick.digits
        normalized = round(price / step) * step
        return float(f"{normalized:.{tick.digits}f}")

    def set_current_price(self, price: float) -> None:
        """Test helper -- not part of IMT5Client."""
        self._current_price = price

    def place_pending_order(
        self, symbol: str, order_type: MT5OrderType, price: float,
        lot_size: float, magic_number: int, comment: str,
    ) -> OrderSendResult:
        ticket = next(self._ticket_counter)
        self._pending[ticket] = PendingOrderSnapshot(
            ticket=ticket, symbol=symbol, order_type=order_type, price=price,
            lot_size=lot_size, magic_number=magic_number, comment=comment,
        )
        return OrderSendResult(success=True, ticket=ticket)

    def cancel_pending_order(self, ticket: int) -> bool:
        return self._pending.pop(ticket, None) is not None

    def close_position(self, ticket: int) -> bool:
        return self._positions.pop(ticket, None) is not None

    def modify_position_stop_loss(self, ticket: int, stop_loss: float) -> bool:
        pos = self._positions.get(ticket)
        if pos is None:
            return False
        self._positions[ticket] = PositionSnapshot(
            ticket=pos.ticket, symbol=pos.symbol, direction=pos.direction,
            open_price=pos.open_price, lot_size=pos.lot_size, profit_usd=pos.profit_usd,
            stop_loss=stop_loss, magic_number=pos.magic_number, comment=pos.comment,
        )
        return True

    def get_open_positions(self, symbol: str, magic_number: int) -> list[PositionSnapshot]:
        return [p for p in self._positions.values()
                if p.symbol == symbol and p.magic_number == magic_number]

    def get_pending_orders(self, symbol: str, magic_number: int) -> list[PendingOrderSnapshot]:
        return [o for o in self._pending.values()
                if o.symbol == symbol and o.magic_number == magic_number]

    def simulate_fill(self, order_ticket: int, profit_usd: float = 0.0, stop_loss: float | None = None) -> int:
        """Test helper: moves a pending order into an open position, as if triggered."""
        order = self._pending.pop(order_ticket)
        direction = "BUY" if order.order_type == MT5OrderType.BUY_STOP else "SELL"
        position_ticket = next(self._ticket_counter)
        self._positions[position_ticket] = PositionSnapshot(
            ticket=position_ticket, symbol=order.symbol, direction=direction,
            open_price=order.price, lot_size=order.lot_size, profit_usd=profit_usd,
            stop_loss=stop_loss if stop_loss is not None else 0.0,
            magic_number=order.magic_number, comment=order.comment,
        )
        return position_ticket
