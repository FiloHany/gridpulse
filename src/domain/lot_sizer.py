"""
Pure lot-sizing math for GridPulse V1.

Implements the tiered geometric progression observed in the reverse-engineered
bot: lot size multiplies every `tier_width` levels of distance from the origin.
Example with base_lot=0.01, tier_multiplier=3, tier_width=10:
  levels 1-10  -> 0.01
  levels 11-20 -> 0.03
  levels 21-30 -> 0.09

NOTE (carried over from the architecture review): this is the mechanism that
makes V1 structurally risky in a sustained trend — it is being implemented
as specified because V1's purpose is a faithful clone. V2 (Design C) caps
this progression and adds a basket stop loss.
"""
from src.config.grid_config import GridConfig


def tier_index_for_level(level_index: int, config: GridConfig) -> int:
    """
    Maps a signed level_index to a zero-based tier index, using distance
    from origin (direction-agnostic — tier 0 exists on both sides).
    """
    distance = abs(level_index)
    if distance == 0:
        raise ValueError("level_index 0 is the origin, has no tier")
    return (distance - 1) // config.tier_width


def lot_for_level(level_index: int, config: GridConfig) -> float:
    """
    Returns the lot size for a given level_index, rounded to 2 decimal
    places (standard broker lot precision confirmed from account screenshots).
    """
    tier = tier_index_for_level(level_index, config)
    raw_lot = config.base_lot * (config.tier_multiplier ** tier)
    return round(raw_lot, 2)
