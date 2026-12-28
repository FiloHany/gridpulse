"""
Immutable configuration for GridPulse V1.

All tunable values live here. No other module should hardcode
grid math constants (step size, tier width, lot progression, etc).
"""
from dataclasses import dataclass


@dataclass(frozen=True)
class GridConfig:
    symbol: str                # e.g. "XAUUSD.ecn" — must match broker symbol exactly
    step_size: float           # fixed spacing between grid levels, price units (observed: 1.36)
    levels_per_side: int       # number of pending order levels above AND below origin
    tier_width: int            # levels per lot tier before it multiplies (observed: ~10)
    base_lot: float            # smallest lot size, nearest tier (observed: 0.01)
    tier_multiplier: float     # multiplier applied per tier (observed: 3.0 -> 0.01/0.03/0.09)
    profit_target_usd: float   # per-position profit target in account currency
    magic_number: int          # EA magic number for order ownership
    trade_comment: str = "GridPulseV1"

    def validate(self) -> None:
        """Fail fast on invalid config rather than producing silently-wrong grid math."""
        errors = []
        if self.step_size <= 0:
            errors.append("step_size must be > 0")
        if self.levels_per_side <= 0:
            errors.append("levels_per_side must be > 0")
        if self.tier_width <= 0:
            errors.append("tier_width must be > 0")
        if self.base_lot <= 0:
            errors.append("base_lot must be > 0")
        if self.tier_multiplier <= 1.0:
            errors.append("tier_multiplier must be > 1.0 (tiers must grow outward)")
        if self.profit_target_usd <= 0:
            errors.append("profit_target_usd must be > 0")
        if not self.symbol:
            errors.append("symbol must not be empty")

        if errors:
            raise ValueError(f"Invalid GridConfig: {'; '.join(errors)}")
