"""
Live Execution Engine for USTEC_Tested_V1_Engine.

Runs all 11 strategies concurrently in separate Python background threads.
Synchronizes all MT5 API execution calls via a single shared threading.Lock().
Integrated Web Server & SSE Stream Dashboard at http://localhost:5000.
"""

import sys
sys.stdout.reconfigure(encoding='utf-8', errors='replace')

import os
import time
import threading
import logging
from datetime import datetime, timezone
import MetaTrader5 as mt5

import config
import web_server
from utils import helpers
from strategies import (
    PreMarketSweepStrategy,
    EMABounceStrategy,
    H1BreakoutStrategy,
    TrendFVGStrategy,
    CounterTrendDivergenceStrategy,
    DeepOversoldScalpStrategy,
    ORBBreakoutStrategy,
    GapFillStrategy,
    VWAPReclaimStrategy,
    AMDSweepStrategy,
    SilverBulletStrategy,
)

STRATEGY_VISUALS = {
    "PreMarket_Sweep": {"color": "\033[96m", "icon": "🌅"},
    "EMA20_Bounce": {"color": "\033[93m", "icon": "📈"},
    "H1_Breakout": {"color": "\033[94m", "icon": "🚀"},
    "Trend_FVG": {"color": "\033[95m", "icon": "⚡"},
    "Counter_Trend_Divergence": {"color": "\033[91m", "icon": "🔄"},
    "Deep_Oversold_Scalp": {"color": "\033[92m", "icon": "💎"},
    "ORB_Breakout": {"color": "\033[97m", "icon": "💥"},
    "Gap_Fill": {"color": "\033[33m", "icon": "🎯"},
    "VWAP_Reclaim": {"color": "\033[36m", "icon": "🌊"},
    "AMD_Sweep": {"color": "\033[35m", "icon": "🦊"},
    "Silver_Bullet": {"color": "\033[32m", "icon": "🥈"},
}
DEFAULT_VISUAL = {"color": "\033[92m", "icon": "🤖"}

logger_cache = {}
# Use web_server's MT5 lock as the single global lock for all MT5 API calls.
# In the main branch, live_engine.py was the entry point and owned the only lock.
# Now that web_server.py is the entry point, we share its lock to prevent
# concurrent MT5 IPC calls which cause None returns from the single-threaded DLL.
mt5_lock = web_server.mt5_init_lock


class AutoFlushingFileHandler(logging.FileHandler):
    """Custom FileHandler that flushes immediately after every emit."""
    def emit(self, record):
        super().emit(record)
        self.flush()


def get_strategy_logger(strategy_name: str) -> logging.Logger:
    """Creates or retrieves a dedicated logger for strategy_name."""
    if strategy_name in logger_cache:
        return logger_cache[strategy_name]

    logger = logging.getLogger(strategy_name)
    logger.setLevel(logging.INFO)
    logger.propagate = False

    if logger.hasHandlers():
        logger.handlers.clear()

    log_dir = "logs"
    os.makedirs(log_dir, exist_ok=True)
    file_path = os.path.join(log_dir, f"{strategy_name}.log")

    file_formatter = logging.Formatter(
        fmt="[%(asctime)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )
    file_handler = AutoFlushingFileHandler(file_path, encoding="utf-8")
    file_handler.setFormatter(file_formatter)
    logger.addHandler(file_handler)

    visuals = STRATEGY_VISUALS.get(strategy_name, DEFAULT_VISUAL)
    color = visuals["color"]
    icon = visuals["icon"]
    reset = "\033[0m"

    tag_str = f"{icon} [{strategy_name}]"
    formatted_tag = f"{tag_str:<26}"

    class ConsoleFormatter(logging.Formatter):
        def format(self, record):
            now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            return f"{color}[{now_str}] {formatted_tag} {record.getMessage()}{reset}"

    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setFormatter(ConsoleFormatter())
    logger.addHandler(console_handler)

    logger_cache[strategy_name] = logger
    return logger


def run_strategy_loop(strategy, symbol: str, corr_symbol: str):
    """Execution loop for an individual strategy daemon thread."""
    logger = get_strategy_logger(strategy.strategy_name)
    logger.info(f"Initialized strategy thread (Magic #{strategy.magic_number})")

    web_server.update_strategy_state(
        strategy.strategy_name,
        strategy.magic_number,
        status="SCANNING",
        last_action="Scanning market..."
    )

    while True:
        if not web_server.engine_running_event.is_set():
            web_server.update_strategy_state(
                strategy.strategy_name,
                strategy.magic_number,
                status="PAUSED",
                last_action="Engine paused via Master Control."
            )
            time.sleep(1)
            continue
        try:
            if mt5_lock.acquire(timeout=3.0):
                try:
                    helpers.update_session_data(symbol)
                finally:
                    mt5_lock.release()
            else:
                time.sleep(1)
                continue

            # Check if active trade is already open for this strategy
            pos_info = helpers.manage_open_position(
                symbol, strategy.magic_number, logger=logger, mt5_lock=mt5_lock
            )

            if pos_info:
                web_server.update_strategy_state(
                    strategy.strategy_name,
                    strategy.magic_number,
                    status="POSITION_ACTIVE",
                    last_action=f"Position Active (Ticket #{pos_info['ticket']}). Managing SL/TP...",
                    position=pos_info
                )
            else:
                with web_server.strategy_states_lock:
                    prev_state = web_server.strategy_states.get(strategy.strategy_name, {})
                if prev_state.get("status") == "POSITION_ACTIVE" or prev_state.get("position") is not None:
                    web_server.update_strategy_state(
                        strategy.strategy_name,
                        strategy.magic_number,
                        status="SCANNING",
                        last_action="Position Closed. Resuming market scan...",
                        position=None
                    )
                strategy.run_strategy_step(symbol, corr_symbol, mt5_lock=mt5_lock, logger=logger)

            time.sleep(3)
        except Exception as e:
            logger.error(f"Error in execution loop: {e}")
            web_server.update_strategy_state(
                strategy.strategy_name,
                strategy.magic_number,
                status="IDLE",
                last_action=f"Error: {e}"
            )
            time.sleep(5)


def main():
    print("=" * 70)
    print("      USTEC_Tested_V1 MULTI-THREADED STRATEGY ENGINE INITIALIZING     ")
    print("=" * 70)

    if not mt5.initialize():
        print(f"[!] MT5 Initialization Failed. Error code: {mt5.last_error()}")
        sys.exit(1)

    account_info = mt5.account_info()
    if account_info:
        print(f"[MT5] Connected to Account #{account_info.login} (Server: {account_info.server}, Balance: ${account_info.balance:.2f})")
    else:
        print("[!] Failed to retrieve MT5 account info.")

    # Start Web Dashboard Server
    port = web_server.start_web_server(port=5000)
    print(f"\n[WEB] Live Dashboard Running: http://localhost:{port}")
    print(f"[WEB] Sub-50ms Real-Time SSE Event Stream Activated.")

    strategies = [
        PreMarketSweepStrategy(),
        EMABounceStrategy(),
        H1BreakoutStrategy(),
        TrendFVGStrategy(),
        CounterTrendDivergenceStrategy(),
        DeepOversoldScalpStrategy(),
        ORBBreakoutStrategy(),
        GapFillStrategy(),
        VWAPReclaimStrategy(),
        AMDSweepStrategy(),
        SilverBulletStrategy(),
    ]

    print(f"\n[MAIN] Registering {len(strategies)} strategy worker threads:")
    threads = []
    for idx, strat in enumerate(strategies, start=1):
        web_server.update_strategy_state(strat.strategy_name, strat.magic_number, status="SCANNING", last_action="Thread registered.")
        print(f"  [{idx:02d}/11] Registered Strategy: {strat.strategy_name:<26} (Magic #{strat.magic_number})")
        t = threading.Thread(
            target=run_strategy_loop,
            args=(strat, config.SYMBOL, config.CORR_SYMBOL),
            name=f"Thread_{strat.strategy_name}",
            daemon=True
        )
        threads.append(t)

    print(f"\n[MAIN] Spawning all 11 strategy threads concurrently...")
    for t in threads:
        t.start()

    print(f"[MAIN] All 11 strategy threads are running concurrently.")
    print(f"[MAIN] Open http://localhost:{port} in your browser to view live dashboard.\n")

    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        print("\n[SHUTDOWN] Terminating strategy engine...")
        mt5.shutdown()
        sys.exit(0)


if __name__ == "__main__":
    main()
