"""
Loads GridConfig from a YAML file, and MT5 credentials separately from
environment variables. Credentials are never allowed to live in the YAML
file so it's safe to commit config.yaml to version control.
"""
import os
from dataclasses import dataclass

import yaml

from src.config.grid_config import GridConfig


@dataclass(frozen=True)
class MT5Credentials:
    login: int
    password: str
    server: str
    terminal_path: str | None = None


def load_grid_config(yaml_path: str) -> GridConfig:
    with open(yaml_path, "r", encoding="utf-8") as f:
        raw = yaml.safe_load(f)

    config = GridConfig(
        symbol=raw["symbol"],
        step_size=float(raw["step_size"]),
        levels_per_side=int(raw["levels_per_side"]),
        tier_width=int(raw["tier_width"]),
        base_lot=float(raw["base_lot"]),
        tier_multiplier=float(raw["tier_multiplier"]),
        profit_target_usd=float(raw["profit_target_usd"]),
        magic_number=int(raw["magic_number"]),
        trade_comment=raw.get("trade_comment", "GridPulseV1"),
    )
    config.validate()
    return config


def load_mt5_credentials() -> MT5Credentials:
    """
    Reads from environment variables (populate via .env + python-dotenv,
    or your process manager / systemd EnvironmentFile). Never hardcode
    these values in source or in config.yaml.
    """
    try:
        login = int(os.environ["MT5_LOGIN"])
        password = os.environ["MT5_PASSWORD"]
        server = os.environ["MT5_SERVER"]
    except KeyError as e:
        raise RuntimeError(
            f"Missing required environment variable: {e}. "
            "Set MT5_LOGIN, MT5_PASSWORD, MT5_SERVER (see .env.example)."
        ) from e
    terminal_path = os.environ.get("MT5_TERMINAL_PATH") or None
    return MT5Credentials(login=login, password=password, server=server, terminal_path=terminal_path)
