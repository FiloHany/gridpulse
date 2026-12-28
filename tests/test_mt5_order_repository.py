import pytest

from src.config.grid_config import GridConfig
from src.domain.grid_level import GridLevel, Direction, LevelState
from src.infrastructure.mt5_order_repository import MT5OrderRepository
from tests.fakes.fake_mt5_client import FakeMT5Client


@pytest.fixture
def config():
    return GridConfig(
        symbol="XAUUSD.ecn", step_size=1.36, levels_per_side=10, tier_width=10,
        base_lot=0.01, tier_multiplier=3.0, profit_target_usd=1.0,
        magic_number=20260807, trade_comment="GridPulseV1",
    )


@pytest.fixture
def fake_client():
    return FakeMT5Client(current_price=4058.58)


@pytest.fixture
def repo(fake_client, config):
    fake_client.connect()
    return MT5OrderRepository(fake_client, config)


def test_place_level_assigns_ticket(repo):
    level = GridLevel(level_index=1, direction=Direction.BUY, price=4073.13,
                       lot_size=0.01, tier_index=0)
    ok = repo.place_level(level)
    assert ok is True
    assert level.order_ticket != 0


def test_place_level_rejects_non_pending_state(repo):
    level = GridLevel(level_index=1, direction=Direction.BUY, price=4073.13,
                       lot_size=0.01, tier_index=0, state=LevelState.FILLED)
    with pytest.raises(ValueError):
        repo.place_level(level)


def test_cancel_level_clears_ticket(repo):
    level = GridLevel(level_index=1, direction=Direction.BUY, price=4073.13,
                       lot_size=0.01, tier_index=0)
    repo.place_level(level)
    ok = repo.cancel_level(level)
    assert ok is True
    assert level.order_ticket == 0


def test_fetch_live_pending_orders_reflects_placed_levels(repo, fake_client):
    level = GridLevel(level_index=-1, direction=Direction.SELL, price=4057.22,
                       lot_size=0.01, tier_index=0)
    repo.place_level(level)
    live = repo.fetch_live_pending_orders()
    assert len(live) == 1
    assert live[0].ticket == level.order_ticket


def test_close_level_without_position_raises(repo):
    level = GridLevel(level_index=1, direction=Direction.BUY, price=4073.13,
                       lot_size=0.01, tier_index=0)
    with pytest.raises(ValueError):
        repo.close_level(level)
