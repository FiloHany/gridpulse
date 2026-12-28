"""
Core domain entities for the grid.

GridLevel is a mutable entity (it has identity and a lifecycle: PENDING -> FILLED
-> CLOSED). Direction and LevelState are value objects / enums.
"""
from dataclasses import dataclass
from enum import Enum, auto


class Direction(Enum):
    BUY = auto()
    SELL = auto()


class LevelState(Enum):
    PENDING = auto()   # pending order placed, not yet triggered
    FILLED = auto()     # order triggered, position open
    CLOSED = auto()      # position closed, level eligible for refill


@dataclass
class GridLevel:
    """
    One rung of the grid ladder.

    level_index: signed integer distance from the grid origin.
                 Positive = above origin (BUY stops), negative = below (SELL stops).
                 This is the single source of truth used to derive price, tier,
                 and direction — never store price/tier/direction independently
                 of level_index, or they can drift out of sync.
    """
    level_index: int
    direction: Direction
    price: float
    lot_size: float
    tier_index: int
    state: LevelState = LevelState.PENDING
    order_ticket: int = 0        # MT5 pending order ticket, 0 = not yet placed
    position_ticket: int = 0     # MT5 position ticket once filled, 0 = not filled

    def mark_filled(self, position_ticket: int) -> None:
        if self.state != LevelState.PENDING:
            raise ValueError(
                f"Cannot fill level {self.level_index}: expected PENDING, got {self.state}"
            )
        self.state = LevelState.FILLED
        self.position_ticket = position_ticket

    def mark_closed(self) -> None:
        if self.state != LevelState.FILLED:
            raise ValueError(
                f"Cannot close level {self.level_index}: expected FILLED, got {self.state}"
            )
        self.state = LevelState.CLOSED
        self.position_ticket = 0

    def reset_to_pending(self) -> None:
        """
        Used for refills: a CLOSED level becomes eligible for a fresh pending
        order at the SAME price/lot/tier it originally had (no re-anchoring --
        matches the observed bot's fixed-price ladder behavior).
        """
        if self.state != LevelState.CLOSED:
            raise ValueError(
                f"Cannot reset level {self.level_index} to pending: expected CLOSED, got {self.state}"
            )
        self.state = LevelState.PENDING
        self.order_ticket = 0
        self.position_ticket = 0
