"""
GridPulse V1 entry point.

MT5's Python API is poll-based, not push-based -- there is no OnTick
equivalent, so the engine runs as an explicit loop with a sleep interval.
"""
import argparse
import logging
import signal
import sys
import time

from dotenv import load_dotenv

from src.config.loader import load_grid_config, load_mt5_credentials
from src.infrastructure.logging_setup import setup_logging
from src.infrastructure.real_mt5_client import RealMT5Client
from src.infrastructure.mt5_order_repository import MT5OrderRepository
from src.infrastructure.state_store import GridStateStore
from src.application.grid_engine import GridEngine

logger = logging.getLogger(__name__)

_shutdown_requested = False


def _handle_shutdown_signal(signum, frame):
    global _shutdown_requested
    logger.info("Shutdown signal received (%s), finishing current cycle then exiting", signum)
    _shutdown_requested = True


def main() -> int:
    parser = argparse.ArgumentParser(description="GridPulse V1 -- fixed-grid XAUUSD pending order engine")
    parser.add_argument("--config", default="config.yaml", help="Path to grid config YAML")
    parser.add_argument("--state-db", default="data/grid_state.db", help="Path to SQLite state file")
    parser.add_argument("--log-file", default="logs/gridpulse.log", help="Path to log file")
    parser.add_argument("--log-level", default="INFO")
    parser.add_argument("--poll-seconds", type=float, default=5.0, help="Seconds between engine cycles")
    args = parser.parse_args()

    setup_logging(args.log_file, args.log_level)
    load_dotenv()

    logger.info("=== GridPulse V1 starting ===")
    logger.warning(
        "V1 is a faithful clone of the observed bot and has NO basket-level "
        "stop loss and NO max-exposure cap by design (see NFR-5). Run with "
        "position sizing you are fully prepared to lose."
    )

    try:
        config = load_grid_config(args.config)
        creds = load_mt5_credentials()
    except Exception:
        logger.exception("Failed to load configuration")
        return 1

    client = RealMT5Client(
        login=creds.login, password=creds.password,
        server=creds.server, terminal_path=creds.terminal_path,
    )
    if not client.connect():
        logger.error("Could not connect to MT5 terminal, exiting")
        return 1

    signal.signal(signal.SIGINT, _handle_shutdown_signal)
    signal.signal(signal.SIGTERM, _handle_shutdown_signal)

    try:
        store = GridStateStore(args.state_db)
        repo = MT5OrderRepository(client, config)
        engine = GridEngine(config, repo, store)

        engine.initialize()

        while not _shutdown_requested:
            try:
                engine.run_cycle()
            except Exception:
                # A single bad cycle must not kill the process -- log and
                # keep going, since open positions still need monitoring.
                logger.exception("Error during engine cycle, continuing")
            time.sleep(args.poll_seconds)

    finally:
        client.disconnect()
        logger.info("=== GridPulse V1 stopped ===")

    return 0


if __name__ == "__main__":
    sys.exit(main())
