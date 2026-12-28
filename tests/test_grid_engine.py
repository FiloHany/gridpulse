import pytest

from src.config.grid_config import GridConfig
from src.domain.grid_level import LevelState
from src.infrastructure.mt5_order_repository import MT5OrderRepository
from src.infrastructure.state_store import GridStateStore
from src.application.grid_engine import GridEngine
from tests.fakes.fake_mt5_client import FakeMT5Client


@pytest.fixture
def config():
    return GridConfig(
        symbol="XAUUSD.ecn", step_size=1.36, levels_per_side=3, tier_width=10,
        base_lot=0.01, tier_multiplier=3.0, profit_target_usd=2.0,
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


@pytest.fixture
def engine(config, repo, store):
    return GridEngine(config, repo, store)


def test_initialize_builds_full_symmetric_grid(engine, store, config):
    engine.initialize()
    levels = store.load_all()
    assert len(levels) == config.levels_per_side * 2
    assert all(lvl.state == LevelState.PENDING for lvl in levels)
    assert all(lvl.order_ticket != 0 for lvl in levels)


def test_initialize_is_idempotent_when_state_exists(engine, store, config, repo):
    engine.initialize()
    first_run_levels = store.load_all()
    engine.initialize()  # should be a no-op
    second_run_levels = store.load_all()
    assert len(first_run_levels) == len(second_run_levels)
    assert len(repo.fetch_live_pending_orders()) == config.levels_per_side * 2


def test_run_cycle_detects_fill_and_marks_filled(engine, store, fake_client):
    engine.initialize()
    level = store.load_one(1)
    fake_client.simulate_fill(level.order_ticket, profit_usd=0.5)

    engine.run_cycle()

    updated = store.load_one(1)
    assert updated.state == LevelState.FILLED
    assert updated.position_ticket != 0


def test_run_cycle_closes_level_at_profit_target(engine, store, fake_client, config):
    engine.initialize()
    level = store.load_one(1)
    fake_client.simulate_fill(level.order_ticket, profit_usd=config.profit_target_usd + 0.1)

    engine.run_cycle()

    updated = store.load_one(1)
    assert updated.state == LevelState.CLOSED


def test_run_cycle_refills_closed_level_at_same_price(engine, store, fake_client, config):
    engine.initialize()
    level = store.load_one(1)
    original_price = level.price
    fake_client.simulate_fill(level.order_ticket, profit_usd=config.profit_target_usd + 0.1)
    engine.run_cycle()  # detects fill + closes (profit target hit)

    engine.run_cycle()  # refills

    refilled = store.load_one(1)
    assert refilled.state == LevelState.PENDING
    assert refilled.price == pytest.approx(original_price)
    assert refilled.order_ticket != 0

    live_orders = {o.ticket: o for o in fake_client.get_pending_orders(config.symbol, config.magic_number)}
    assert refilled.order_ticket in live_orders
    assert live_orders[refilled.order_ticket].price == pytest.approx(original_price)


def test_run_cycle_below_profit_target_stays_open(engine, store, fake_client, config):
    engine.initialize()
    level = store.load_one(1)
    fake_client.simulate_fill(level.order_ticket, profit_usd=config.profit_target_usd - 1.0)

    engine.run_cycle()

    updated = store.load_one(1)
    assert updated.state == LevelState.FILLED  # not closed yet


def test_initialize_creates_buy_and_sell_levels(engine, store, config):
    engine.initialize()
    levels = store.load_all()
    assert any(level.direction.name == "BUY" for level in levels)
    assert any(level.direction.name == "SELL" for level in levels)
    assert len(levels) == config.levels_per_side * 2
