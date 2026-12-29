<img src=".github/banner.svg" width="100%" alt="GridPulse: A pending-order grid bot for gold, with its risks written down first.">

# GridPulse

A grid places many small orders above and below the current price and closes each one at a small profit. GridPulse rebuilds a grid bot I observed trading XAUUSD, as a clean Python service that can be tested without a broker.

> [!WARNING]
> **This version keeps the original strategy's flaws on purpose.** It has no overall stop loss, no exposure cap, and lot sizes that triple every 10 levels. A strong trend can empty the account. Demo accounts only.

## How it works

```mermaid
flowchart LR
  A[Config] --> B[Grid engine]
  B --> C[Place orders<br/>30 above, 30 below]
  C --> D[MetaTrader 5]
  D --> E[Reconciler]
  E <--> F[(SQLite state)]
  E --> B
```

1. Build a ladder of stop orders at fixed distances from the price.
2. Close each filled position once it reaches its profit target.
3. Place the order again at the **same price**, so the grid never chases the market.

**The broker is the source of truth.** Every cycle compares local state with the live orders, so a crash or restart does not lose track of positions.

## Default settings

| Setting | Value |
| :-- | :-- |
| Distance between levels | $1.36 |
| Levels per side | 30 |
| Lot per tier of 10 | 0.01, 0.03, 0.09 |
| Profit target per position | $1.00 |

Change them in [`config.yaml`](config.yaml).

## Quick start

Needs Windows with a MetaTrader 5 terminal. The tests run anywhere.

```bash
pip install -r requirements.txt
python -m pytest -q
python main.py --config config.yaml
```

Set `MT5_LOGIN`, `MT5_PASSWORD` and `MT5_SERVER` as environment variables. `MT5_TERMINAL_PATH` is optional.

## Project layout

| Path | What it does |
| :-- | :-- |
| `src/domain/` | Pure rules: spacing, lot size, level state |
| `src/application/` | Grid engine and reconciler |
| `src/infrastructure/` | MT5 client, order mapping, SQLite store |
| `tests/` | Runs against an in-memory fake broker |

## Next version

Spacing that adapts to volatility, capped lot tiers and a stop loss for the whole grid.

## Disclaimer

Research and educational code, not financial advice. Trading can lose money. Use a demo account.

---

Built by [Filopater Hany](https://github.com/FiloHany) · [LinkedIn](https://linkedin.com/in/filo-hany)
