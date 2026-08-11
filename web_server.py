"""
Embedded Multi-Threaded Web Server & Real-Time API for USTEC_Tested_V1_Engine.
Provides REST endpoints and Server-Sent Events (SSE) for instant sub-50ms dashboard updates.
Uses ThreadingMixIn for non-blocking concurrent request handling.
Enforces zero browser caching for static files so HTML/CSS/JS edits take effect instantly.
"""

import os
import sys
import json
import time
import queue
import csv
import threading
import importlib
import inspect
import pkgutil
from socketserver import ThreadingMixIn
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
import MetaTrader5 as mt5

# CRITICAL: When run as `python web_server.py`, Python registers this module as '__main__',
# not 'web_server'. But live_engine.py and strategies/*.py do `import web_server`, which
# would create a SECOND module instance with separate strategy_states, sse_clients, etc.
# This alias MUST be set before discover_strategies() (below) triggers strategy imports.
if __name__ == '__main__':
    sys.modules['web_server'] = sys.modules['__main__']

import config

# Non-Blocking Engine Execution State Control
engine_running_event = threading.Event()
engine_running_event.set()  # Default engine active

# Global SSE Event Queue
sse_clients = []
sse_lock = threading.Lock()

# Strategy States Registry
strategy_states = {}
strategy_states_lock = threading.Lock()

broadcast_thread_started = False
broadcast_thread_lock = threading.Lock()


def discover_strategies():
    """
    Dynamically scans and instantiates strategy subclasses of BaseStrategy.
    Supports both standard directory scanning and PyInstaller bundled module inspection.
    """
    discovered = []
    try:
        from strategies.base_strategy import BaseStrategy
        
        known_module_names = [
            "premarket_sweep", "ema_bounce", "h1_breakout", "trend_fvg",
            "counter_trend_divergence", "deep_oversold_scalp", "orb_breakout",
            "gap_fill", "vwap_reclaim", "amd_sweep", "silver_bullet"
        ]

        strategies_dir = os.path.join(os.path.dirname(__file__), "strategies")
        if os.path.isdir(strategies_dir):
            dir_modules = [
                filename[:-3] for filename in os.listdir(strategies_dir)
                if filename.endswith(".py") and filename not in ("__init__.py", "base_strategy.py")
            ]
            module_names = list(set(dir_modules + known_module_names))
        else:
            module_names = known_module_names

        for mod_name in module_names:
            try:
                mod = importlib.import_module(f"strategies.{mod_name}")
                for attr_name in dir(mod):
                    attr = getattr(mod, attr_name)
                    if (inspect.isclass(attr) and 
                        any(b.__name__ == "BaseStrategy" for b in attr.__mro__) and 
                        attr.__name__ != "BaseStrategy"):
                        instance = attr()
                        if not any(d.strategy_name == instance.strategy_name for d in discovered):
                            discovered.append(instance)
            except Exception as err:
                print(f"[DISCOVERY WARNING] Could not load strategy module {mod_name}: {err}")
    except Exception as e:
        print(f"[DISCOVERY WARNING] Error scanning strategies package: {e}")

    return discovered


# Dynamic Strategy Discovery & Magic Number Setup
discovered_strategies = discover_strategies()
if discovered_strategies:
    ENGINE_MAGIC_NUMBERS = {s.magic_number for s in discovered_strategies}
else:
    ENGINE_MAGIC_NUMBERS = set(config.MAGIC_NUMBERS.values())

# Initialize strategy states for all discovered strategies
for strat in discovered_strategies:
    strategy_states[strat.strategy_name] = {
        "name": strat.strategy_name,
        "magic": strat.magic_number,
        "status": "SCANNING",
        "last_action": "Thread registered.",
        "trade_count": 0,
        "position": None,
        "heartbeat_time": time.strftime("%H:%M:%S", time.localtime()),
        "heartbeat_ts": time.time(),
        "timestamp": time.time()
    }


def get_active_engine_positions():
    """Helper to fetch open positions filtered strictly by engine Magic Numbers."""
    ensure_mt5_initialized()
    with mt5_init_lock:
        positions = mt5.positions_get() or []
    res = []
    for p in positions:
        if int(p.magic) in ENGINE_MAGIC_NUMBERS:
            res.append({
                "ticket": p.ticket,
                "symbol": p.symbol,
                "magic": p.magic,
                "type": "BUY" if p.type == mt5.ORDER_TYPE_BUY else "SELL",
                "volume": p.volume,
                "price_open": round(p.price_open, 2),
                "sl": round(p.sl, 2),
                "tp": round(p.tp, 2),
                "profit": round(p.profit, 2),
                "time": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(p.time))
            })
    return res


def update_strategy_state(name, magic, status="SCANNING", last_action="Scanning market...", trade_count=0, position=None):
    now_ts = time.time()
    now_str = time.strftime("%H:%M:%S", time.localtime(now_ts))

    ws_mod = sys.modules.get('web_server', sys.modules.get('__main__'))
    target_dict = getattr(ws_mod, 'strategy_states', strategy_states)

    with strategy_states_lock:
        prev = target_dict.get(name, {})
        state_obj = {
            "name": name,
            "magic": magic,
            "status": status,
            "last_action": last_action,
            "trade_count": trade_count if trade_count else prev.get("trade_count", 0),
            "position": position,
            "heartbeat_time": now_str,
            "heartbeat_ts": now_ts,
            "timestamp": now_ts
        }
        target_dict[name] = state_obj
        strategy_states[name] = state_obj

    broadcast_sse("strategy_update", state_obj)

    if position or status in ["POSITION_ACTIVE", "TRADE_OPEN"]:
        pos_list = get_active_engine_positions()
        broadcast_sse("positions_update", pos_list)


def broadcast_sse(event_type, data):
    """Pushes instant SSE event to all connected web dashboard clients."""
    payload = f"event: {event_type}\ndata: {json.dumps(data)}\n\n"
    with sse_lock:
        to_remove = []
        for client_q in sse_clients:
            try:
                client_q.put_nowait(payload)
            except Exception:
                to_remove.append(client_q)
        for client_q in to_remove:
            if client_q in sse_clients:
                sse_clients.remove(client_q)


mt5_init_lock = threading.Lock()


def ensure_mt5_initialized():
    """Ensures MT5 terminal IPC connection is initialized and active."""
    with mt5_init_lock:
        account = mt5.account_info()
        if account is None:
            if mt5.initialize():
                account = mt5.account_info()
                if account:
                    print(f"[MT5 SUCCESS] Connected to Account #{account.login} (Server: {account.server}, Balance: ${account.balance:.2f})")
                return account is not None
            else:
                print(f"[MT5 WARNING] MT5 Initialization failed: {mt5.last_error()}")
                return False
        return True


engine_threads_started = False
engine_threads_lock = threading.Lock()


def start_engine_worker_threads():
    global engine_threads_started
    with engine_threads_lock:
        if engine_threads_started:
            return
        ensure_mt5_initialized()
        try:
            from live_engine import run_strategy_loop
            strategies = discovered_strategies if discovered_strategies else discover_strategies()
            print(f"\n[ENGINE] Initializing {len(strategies)} strategy worker threads...")
            for idx, strat in enumerate(strategies, start=1):
                update_strategy_state(strat.strategy_name, strat.magic_number, status="SCANNING", last_action="Thread registered.")
                t = threading.Thread(
                    target=run_strategy_loop,
                    args=(strat, config.SYMBOL, config.CORR_SYMBOL),
                    name=f"Thread_{strat.strategy_name}",
                    daemon=True
                )
                t.start()
            engine_threads_started = True
            print(f"[ENGINE] All {len(strategies)} strategy worker threads spawned concurrently.\n")
        except Exception as e:
            print(f"[ENGINE WARNING] Could not start strategy threads: {e}")


def background_broadcast_loop():
    """
    1000ms WebSocket/SSE Broadcast Loop
    Streams MT5 account state, open positions, and strategy thread heartbeats every 1000ms.
    """
    ensure_mt5_initialized()
    while True:
        try:
            time.sleep(1.0)
            ensure_mt5_initialized()
            with mt5_init_lock:
                account = mt5.account_info()
            status_data = {
                "symbol": config.SYMBOL,
                "connected": account is not None,
                "account_id": account.login if account else "N/A",
                "server": account.server if account else "N/A",
                "balance": round(account.balance, 2) if account else 0.0,
                "equity": round(account.equity, 2) if account else 0.0,
                "margin": round(account.margin, 2) if account else 0.0,
                "free_margin": round(account.margin_free, 2) if account else 0.0,
                "profit": round(account.profit, 2) if account else 0.0,
                "engine_running": engine_running_event.is_set(),
                "engine_time": time.strftime("%H:%M:%S", time.localtime()),
                "engine_ts": time.time()
            }
            broadcast_sse("status_update", status_data)

            pos_list = get_active_engine_positions()
            broadcast_sse("positions_update", pos_list)

            with strategy_states_lock:
                strats = list(strategy_states.values())
            broadcast_sse("strategies_update", strats)
        except Exception:
            pass


def start_broadcast_loop_if_needed():
    global broadcast_thread_started
    with broadcast_thread_lock:
        if not broadcast_thread_started:
            t = threading.Thread(target=background_broadcast_loop, daemon=True, name="SSE_1000ms_Loop")
            t.start()
            broadcast_thread_started = True


class ThreadingQuietHTTPServer(ThreadingMixIn, HTTPServer):
    """Multi-threaded HTTPServer that handles requests concurrently in daemon threads."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc_type = sys.exc_info()[0]
        if exc_type in (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return
        super().handle_error(request, client_address)


class EngineDashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type, Access-Control-Allow-Headers, Authorization, X-Requested-With")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")
        if path == "":
            path = "/"

        try:
            if path == "/api/stream":
                self.handle_sse_stream()
                return
            elif path == "/api/status":
                self.handle_api_status()
                return
            elif path == "/api/strategies":
                self.handle_api_strategies()
                return
            elif path == "/api/positions":
                self.handle_api_positions()
                return
            elif path == "/api/trades":
                self.handle_api_trades()
                return
            elif path == "/api/engine/start":
                engine_running_event.set()
                self.send_json({"status": "success", "message": "Engine Started", "running": True})
                return
            elif path == "/api/engine/stop":
                engine_running_event.clear()
                self.send_json({"status": "success", "message": "Engine Stopped", "running": False})
                return
            else:
                self.handle_static_file(parsed.path)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/")

        if path in ("/api/engine/start", "/api/engine/start/"):
            engine_running_event.set()
            broadcast_sse("notification", {"title": "▶️ USTEC Engine Started", "body": "Master Execution Engine resumed. All 11 strategies scanning."})
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response_data = json.dumps({"status": "success", "message": "Engine Started", "running": True}).encode("utf-8")
            self.wfile.write(response_data)

        elif path in ("/api/engine/stop", "/api/engine/stop/"):
            engine_running_event.clear()
            broadcast_sse("notification", {"title": "⏸️ USTEC Engine Paused", "body": "Master Control paused engine loops. Market scanning halted."})
            self.send_response(200)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            response_data = json.dumps({"status": "success", "message": "Engine Stopped", "running": False}).encode("utf-8")
            self.wfile.write(response_data)

        else:
            self.send_response(404)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status": "error", "message": "Endpoint Not Found"}')

    def handle_sse_stream(self):
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return

        client_q = queue.Queue(maxsize=100)
        with sse_lock:
            sse_clients.append(client_q)

        with strategy_states_lock:
            init_payload = f"event: init\ndata: {json.dumps(list(strategy_states.values()))}\n\n"
            try:
                self.wfile.write(init_payload.encode("utf-8"))
                self.wfile.flush()
            except Exception:
                pass

        pos_init = f"event: positions_update\ndata: {json.dumps(get_active_engine_positions())}\n\n"
        try:
            self.wfile.write(pos_init.encode("utf-8"))
            self.wfile.flush()
        except Exception:
            pass

        try:
            while True:
                try:
                    msg = client_q.get(timeout=15)
                    self.wfile.write(msg.encode("utf-8"))
                    self.wfile.flush()
                except queue.Empty:
                    self.wfile.write(":\n\n".encode("utf-8"))
                    self.wfile.flush()
        except Exception:
            with sse_lock:
                if client_q in sse_clients:
                    sse_clients.remove(client_q)

    def handle_api_status(self):
        ensure_mt5_initialized()
        with mt5_init_lock:
            account = mt5.account_info()
        data = {
            "symbol": config.SYMBOL,
            "connected": account is not None,
            "account_id": account.login if account else "N/A",
            "server": account.server if account else "N/A",
            "balance": round(account.balance, 2) if account else 0.0,
            "equity": round(account.equity, 2) if account else 0.0,
            "margin": round(account.margin, 2) if account else 0.0,
            "free_margin": round(account.margin_free, 2) if account else 0.0,
            "profit": round(account.profit, 2) if account else 0.0,
            "engine_running": engine_running_event.is_set(),
            "engine_time": time.strftime("%H:%M:%S", time.localtime()),
            "engine_ts": time.time()
        }
        self.send_json(data)

    def handle_api_strategies(self):
        ws_mod = sys.modules.get('web_server', sys.modules.get('__main__'))
        target_dict = getattr(ws_mod, 'strategy_states', strategy_states)
        with strategy_states_lock:
            data = list(target_dict.values())
            try:
                with open("debug_api.txt", "a", encoding="utf-8") as f:
                    f.write(f"[{time.strftime('%H:%M:%S')}] handle_api_strategies returning {len(data)} items: {list(target_dict.keys())}\n")
            except Exception:
                pass
        self.send_json(data)

    def handle_api_positions(self):
        """Strictly filter all MT5 open positions to ONLY this bot's Magic Numbers."""
        res = get_active_engine_positions()
        self.send_json(res)

    def handle_api_trades(self):
        csv_path = "USTEC_Tested_V1.csv"
        trades = []
        if os.path.exists(csv_path):
            try:
                with open(csv_path, mode="r", encoding="utf-8") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        trades.append(row)
            except Exception:
                pass
        self.send_json(trades[-50:])

    def handle_static_file(self, req_path):
        if req_path in ["/", ""]:
            req_path = "/index.html"
        
        web_dir = os.path.join(os.path.dirname(__file__), "web")
        file_path = os.path.normpath(os.path.join(web_dir, req_path.lstrip("/")))

        if not file_path.startswith(web_dir) or not os.path.isfile(file_path):
            self.send_error(404, "File Not Found")
            return

        ext = os.path.splitext(file_path)[1].lower()
        mime_types = {
            ".html": "text/html",
            ".css": "text/css",
            ".js": "application/javascript",
            ".json": "application/json",
            ".png": "image/png",
            ".svg": "image/svg+xml",
        }
        content_type = mime_types.get(ext, "application/octet-stream")

        try:
            with open(file_path, "rb") as f:
                content = f.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Expires", "0")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(content)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass
        except Exception:
            self.send_error(500, "Internal Server Error")

    def send_json(self, data):
        try:
            content = json.dumps(data).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(content)))
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(content)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass
        except Exception:
            pass


def start_web_server(port=8000):
    ensure_mt5_initialized()
    start_broadcast_loop_if_needed()
    start_engine_worker_threads()
    server = ThreadingQuietHTTPServer(("0.0.0.0", port), EngineDashboardHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    return port


if __name__ == "__main__":
    port = 8000
    if len(sys.argv) > 1:
        try:
            port = int(sys.argv[1])
        except ValueError:
            pass
    print(f"[WEB SERVER] Starting server on http://127.0.0.1:{port}")
    ensure_mt5_initialized()
    start_broadcast_loop_if_needed()
    start_engine_worker_threads()
    server = ThreadingQuietHTTPServer(("0.0.0.0", port), EngineDashboardHandler)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("[WEB SERVER] Server stopped.")
