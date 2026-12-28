"""
Local persistence for grid state, so the EA can survive a restart without
losing track of which level_index owns which MT5 ticket.

This is NOT the source of truth for "is this position actually open" --
MT5's own broker-side state always wins on conflict. This store is a cache
that gets reconciled against live MT5 data on startup (see reconciler.py).
"""
import sqlite3
from contextlib import contextmanager
from pathlib import Path

from src.domain.grid_level import GridLevel, Direction, LevelState


class GridStateStore:
    def __init__(self, db_path: str):
        self._db_path = db_path
        Path(db_path).parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    @contextmanager
    def _connect(self):
        conn = sqlite3.connect(self._db_path)
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS grid_levels (
                    level_index      INTEGER PRIMARY KEY,
                    direction        TEXT NOT NULL CHECK(direction IN ('BUY','SELL')),
                    price            REAL NOT NULL,
                    lot_size         REAL NOT NULL,
                    tier_index       INTEGER NOT NULL,
                    state            TEXT NOT NULL CHECK(state IN ('PENDING','FILLED','CLOSED')),
                    order_ticket     INTEGER NOT NULL DEFAULT 0,
                    position_ticket  INTEGER NOT NULL DEFAULT 0
                )
            """)

    def upsert(self, level: GridLevel) -> None:
        with self._connect() as conn:
            conn.execute("""
                INSERT INTO grid_levels
                    (level_index, direction, price, lot_size, tier_index,
                     state, order_ticket, position_ticket)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(level_index) DO UPDATE SET
                    direction=excluded.direction,
                    price=excluded.price,
                    lot_size=excluded.lot_size,
                    tier_index=excluded.tier_index,
                    state=excluded.state,
                    order_ticket=excluded.order_ticket,
                    position_ticket=excluded.position_ticket
            """, (
                level.level_index, level.direction.name, level.price, level.lot_size,
                level.tier_index, level.state.name, level.order_ticket, level.position_ticket,
            ))

    def upsert_many(self, levels: list[GridLevel]) -> None:
        for level in levels:
            self.upsert(level)

    def load_all(self) -> list[GridLevel]:
        with self._connect() as conn:
            rows = conn.execute("SELECT * FROM grid_levels ORDER BY level_index").fetchall()
        return [self._row_to_level(row) for row in rows]

    def load_one(self, level_index: int) -> GridLevel | None:
        with self._connect() as conn:
            row = conn.execute(
                "SELECT * FROM grid_levels WHERE level_index = ?", (level_index,)
            ).fetchone()
        return self._row_to_level(row) if row else None

    def delete_all(self) -> None:
        """Used only in tests / full grid reset -- never called from live trading paths."""
        with self._connect() as conn:
            conn.execute("DELETE FROM grid_levels")

    @staticmethod
    def _row_to_level(row: tuple) -> GridLevel:
        (level_index, direction, price, lot_size, tier_index,
         state, order_ticket, position_ticket) = row
        return GridLevel(
            level_index=level_index,
            direction=Direction[direction],
            price=price,
            lot_size=lot_size,
            tier_index=tier_index,
            state=LevelState[state],
            order_ticket=order_ticket,
            position_ticket=position_ticket,
        )
