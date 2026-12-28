"""
Abstraction boundary around the `MetaTrader5` package.

Nothing outside this module (and its Fake counterpart used in tests) should
ever import `MetaTrader5` directly. That keeps all trading logic testable
on any machine, including this one, without a live MT5 terminal.
"""
from abc import ABC, abstractmethod
from dataclasses import dataclass
from enum import Enum, auto


@dataclass(frozen=True)
class MT5OrderType(Enum):
    BUY_STOP = auto()
    SELL_STOP = auto()
    BUY_LIMIT = auto()
    SELL_LIMIT = auto()


@dataclass(frozen=True)
class SymbolTick:
    bid: float
    ask: float
    point: float
    digits: int
    trade_stops_level: int


@dataclass(frozen=True)
class OrderSendResult:
    success: bool
    ticket: int
    error_code: int = 0
    error_message: str = ""


@dataclass(frozen=True)
class PendingOrderSnapshot:
    ticket: int
    symbol: str
    order_type: MT5OrderType
    price: float
    lot_size: float
    magic_number: int
    comment: str


@dataclass(frozen=True)
class PositionSnapshot:
    ticket: int
    symbol: str
    direction: str  # "BUY" or "SELL"
    open_price: float
    lot_size: float
    profit_usd: float
    stop_loss: float
    magic_number: int
    comment: str


class IMT5Client(ABC):
    @abstractmethod
    def connect(self) -> bool: ...

    @abstractmethod
    def disconnect(self) -> None: ...

    @abstractmethod
    def get_current_price(self, symbol: str) -> float: ...

    @abstractmethod
    def get_symbol_tick(self, symbol: str) -> SymbolTick: ...

    @abstractmethod
    def normalize_price(self, symbol: str, price: float) -> float: ...

    @abstractmethod
    def place_pending_order(
        self, symbol: str, order_type: MT5OrderType, price: float,
        lot_size: float, magic_number: int, comment: str,
    ) -> OrderSendResult: ...

    @abstractmethod
    def cancel_pending_order(self, ticket: int) -> bool: ...

    @abstractmethod
    def modify_position_stop_loss(self, ticket: int, stop_loss: float) -> bool: ...

    @abstractmethod
    def get_open_positions(self, symbol: str, magic_number: int) -> list[PositionSnapshot]: ...

    @abstractmethod
    def get_pending_orders(self, symbol: str, magic_number: int) -> list[PendingOrderSnapshot]: ...
