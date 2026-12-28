# GridPulse V1

A faithful reconstruction of a reverse-engineered XAUUSD pending-order grid
bot, built as a Python service against the official `MetaTrader5` package.

## ⚠️ V1 risk disclosure — read before running with real money

V1 intentionally clones the **observed** strategy, including its weaknesses:

- **No basket-level stop loss.** Losing positions are not force-closed.
- **No max-exposure cap.** All 2×`levels_per_side` levels can be filled simultaneously.
- **Geometric lot progression (0.01 → 0.03 → 0.09 → ...) with no ceiling.**
  In a strong sustained trend, this grows exposure against price with no
  built-in brake.
- **Fixed spacing, no volatility adaptation.** Overtrades in choppy markets,
  under-reacts in fast ones.

These are known, deliberate scope decisions for V1 (see NFR-5 in the
architecture notes), not oversights. V2 (Design C — ATR-adaptive spacing,
capped tiers, basket stop loss) is the hardened version. **Do not run V1
against a live account with capital you are not prepared to lose entirely
in a strong trending move.**

## Architecture

```
main.py                          # entry point, polling loop
src/
  config/
    grid_config.py                # immutable, validated config
    loader.py                     # YAML (params) + env vars (secrets)
  domain/
    grid_level.py                 # GridLevel entity, Direction/LevelState enums
    spacing_calculator.py         # pure: level_index -> price
    lot_sizer.py                  # pure: level_index -> lot size (tiered)
  infrastructure/
    mt5_client.py                 # IMT5Client interface + snapshot value objects
    real_mt5_client.py            # wraps the MetaTrader5 package
    mt5_order_repository.py       # GridLevel <-> MT5 order/position translation
    state_store.py                # SQLite cache of grid state
    logging_setup.py
  application/
    grid_engine.py                # orchestrates build / fill-detect / close / refill
    reconciler.py                 # reconciles local state against live broker truth
tests/
  fakes/fake_mt5_client.py        # in-memory IMT5Client for deterministic tests
  test_*.py                       # 37 tests, no live MT5 terminal required
```

**Why the `IMT5Client` seam exists:** the `MetaTrader5` package only runs on
Windows next to a live terminal. Every trading rule in this project is
tested through `FakeMT5Client` instead, so `pytest` runs anywhere, including
in CI.

**State recovery model:** on every cycle (not just startup), `reconciler.py`
compares the local SQLite cache against live MT5 orders/positions, matched
by parsing `level_index` out of the order comment (`GridPulseV1:<index>`).
The broker is always the source of truth — the local store only exists to
remember which `level_index` a ticket belongs to, since MT5 itself doesn't
track that.

**Refill behavior:** when a filled position hits its profit target and
closes, the vacated level is refilled at the **same price**, not re-anchored
to current price. This matches the observed bot (its ladder holds fixed
absolute prices) and avoids the grid "chasing" price in a trend.

## Setup

```bash
pip install -r requirements.txt
cp config.example.yaml config.yaml   # edit grid parameters
cp .env.example .env                  # fill in MT5 login/password/server
python main.py --config config.yaml
```

## Running tests

```bash
pytest tests/ -v
```

All 37 tests run without a live MT5 terminal, using `FakeMT5Client`.

## Next steps (not yet built)

- Startup smoke test against a demo account before any live deployment
- V2 (Design C): ATR-based spacing, capped lot tiers, basket-level equity stop
- Structured metrics/alerting (current logging is file + console only)
