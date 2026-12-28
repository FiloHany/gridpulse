import pytest
from src.config.grid_config import GridConfig
from src.domain.grid_level import Direction
from src.domain.spacing_calculator import (
    price_for_level,
    direction_for_level,
    generate_level_indices,
)


@pytest.fixture
def config():
    return GridConfig(
        symbol="XAUUSD.ecn",
        step_size=1.36,
        levels_per_side=6,
        tier_width=10,
        base_lot=0.01,
        tier_multiplier=3.0,
        profit_target_usd=1.0,
        magic_number=20260807,
    )


def test_price_for_level_matches_observed_buy_ladder(config):
    # Observed in screenshot: origin ~4071.77 area, buy stops at
    # 4073.13, 4074.49, 4075.85, 4077.21, 4078.57, 4079.93 (step 1.36)
    origin = 4071.77
    assert price_for_level(origin, 1, config) == pytest.approx(4073.13, abs=0.01)
    assert price_for_level(origin, 2, config) == pytest.approx(4074.49, abs=0.01)
    assert price_for_level(origin, 6, config) == pytest.approx(4079.93, abs=0.01)


def test_price_for_level_below_origin_is_symmetric(config):
    origin = 4071.77
    above = price_for_level(origin, 3, config)
    below = price_for_level(origin, -3, config)
    assert (above - origin) == pytest.approx(-(below - origin))


def test_direction_for_level_positive_is_buy():
    assert direction_for_level(5) == Direction.BUY


def test_direction_for_level_negative_is_sell():
    assert direction_for_level(-5) == Direction.SELL


def test_direction_for_level_zero_raises():
    with pytest.raises(ValueError):
        direction_for_level(0)


def test_generate_level_indices_excludes_origin(config):
    indices = generate_level_indices(config)
    assert 0 not in indices
    assert len(indices) == config.levels_per_side * 2


def test_generate_level_indices_is_symmetric(config):
    indices = generate_level_indices(config)
    assert min(indices) == -config.levels_per_side
    assert max(indices) == config.levels_per_side
