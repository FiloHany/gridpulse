"""
Pure spacing math for GridPulse V1.

Deliberately has ZERO dependency on MetaTrader5 or any I/O — this is what
makes it a true unit-testable domain service rather than an integration test
in disguise. Every function here is a pure function of its inputs.
"""
from src.config.grid_config import GridConfig
from src.domain.grid_level import Direction


def price_for_level(origin_price: float, level_index: int, config: GridConfig) -> float:
    """
    Compute the price for a given level index relative to the grid origin.

    level_index > 0  -> above origin (BUY stop territory)
    level_index < 0  -> below origin (SELL stop territory)
    level_index == 0 -> origin itself (not a valid tradeable level, caller should skip)
    """
    return origin_price + (level_index * config.step_size)


def direction_for_level(level_index: int) -> Direction:
    if level_index == 0:
        raise ValueError("level_index 0 is the origin, has no direction")
    return Direction.BUY if level_index > 0 else Direction.SELL


def generate_level_indices(config: GridConfig) -> list[int]:
    """
    Returns all level indices for a full symmetric grid, e.g. for
    levels_per_side=3: [-3, -2, -1, 1, 2, 3] (0 / origin excluded).
    """
    above = list(range(1, config.levels_per_side + 1))
    below = list(range(-config.levels_per_side, 0))
    return below + above
