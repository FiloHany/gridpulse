import pytest
from src.config.grid_config import GridConfig
from src.domain.lot_sizer import tier_index_for_level, lot_for_level


@pytest.fixture
def config():
    return GridConfig(
        symbol="XAUUSD.ecn",
        step_size=1.36,
        levels_per_side=30,
        tier_width=10,
        base_lot=0.01,
        tier_multiplier=3.0,
        profit_target_usd=1.0,
        magic_number=20260807,
    )


@pytest.mark.parametrize("level_index,expected_lot", [
    (1, 0.01), (5, 0.01), (10, 0.01),      # tier 0: observed 0.01
    (11, 0.03), (15, 0.03), (20, 0.03),    # tier 1: observed 0.03
    (21, 0.09), (25, 0.09), (30, 0.09),    # tier 2: observed 0.09
    (-1, 0.01), (-11, 0.03), (-21, 0.09),  # symmetric on sell side
])
def test_lot_for_level_matches_observed_tiers(config, level_index, expected_lot):
    assert lot_for_level(level_index, config) == pytest.approx(expected_lot)


def test_tier_index_for_level_zero_raises(config):
    with pytest.raises(ValueError):
        tier_index_for_level(0, config)


def test_lot_for_level_zero_raises(config):
    with pytest.raises(ValueError):
        lot_for_level(0, config)


def test_tier_boundaries_are_exact(config):
    # Level 10 and level 11 must fall in different tiers -- this is the
    # exact boundary condition where a fencepost error would hide.
    assert tier_index_for_level(10, config) == 0
    assert tier_index_for_level(11, config) == 1
