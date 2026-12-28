import pytest

from src.config.grid_config import GridConfig
from src.domain.grid_level import GridLevel, Direction, LevelState
from src.infrastructure.mt5_order_repository import MT5OrderRepository
from src.infrastructure.state_store import GridStateStore
from src.application.reconciler import reconcile
from tests.fakes.fake_mt5_client import FakeMT5Client


@pytest.fixture
def config():
    return GridConfig(
        symbol="XAUUSD.ecn", step_size=1.36, levels_per_side=10, tier_width=10,
        base_lot=0.01, tier_multiplier=3.0, profit_target_usd=1.0,
        magic_number=20260807, trade_comment="GridPulseV1",
    )


@pytest.fixture
def store(tmp_path):
    return GridStateStore(str(tmp_path / "grid_state.db"))


@pytest.fixture
def fake_client():
    client = FakeMT5Client(current_price=4058.58)
    client.connect()
    return client


@pytest.fixture
def repo(fake_client, config):
    return MT5OrderRepository(fake_client, config)


def test_reconcile_confirms_matching_pending_order(store, repo, config):
    level = GridLevel(level_index=1, direction=Direction.BUY, price=4073.13,
                       lot_size=0.01, tier_index=0)
    repo.place_level(level)
    store.upsert(level)

    reconcile(store, repo, config)

    reloaded = store.load_one(1)
    assert reloaded.state == LevelState.PENDING
    assert reloaded.order_ticket == level.order_ticket


def test_reconcile_upgrades_pending_to_filled_when_broker_shows_position(
    store, repo, config, fake_client,
):
    level = GridLevel(level_index=1, direction=Direction.BUY, price=4073.13,
                       lot_size=0.01, tier_index=0)
    repo.place_level(level)
    store.upsert(level)

    # simulate the EA being offline while the order actually triggered
    fake_client.simulate_fill(level.order_ticket, profit_usd=2.5)

    reconcile(store, repo, config)

    reloaded = store.load_one(1)
    assert reloaded.state == LevelState.FILLED
    assert reloaded.position_ticket != 0
    assert reloaded.order_ticket == 0


def test_reconcile_marks_closed_when_broker_shows_nothing(store, repo, config):
    # locally we think this level is FILLED, but broker has no matching
    # order or position -- e.g. position was closed while EA was offline
    level = GridLevel(level_index=2, direction=Direction.BUY, price=4074.49,
                       lot_size=0.01, tier_index=0, state=LevelState.FILLED,
                       position_ticket=9999)
    store.upsert(level)

    reconcile(store, repo, config)

    reloaded = store.load_one(2)
    assert reloaded.state == LevelState.CLOSED
    assert reloaded.position_ticket == 0


def test_reconcile_flags_orphan_broker_orders_without_raising(
    store, repo, config, fake_client, caplog,
):
    # broker has an order under our magic number that local state knows nothing about
    from src.infrastructure.mt5_client import MT5OrderType
    fake_client.place_pending_order(
        symbol=config.symbol, order_type=MT5OrderType.BUY_STOP, price=4090.0,
        lot_size=0.01, magic_number=config.magic_number,
        comment=f"{config.trade_comment}:99",
    )
    with caplog.at_level("ERROR"):
        reconcile(store, repo, config)
    assert any("orphaned" in msg for msg in caplog.messages)
