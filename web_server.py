"""
Embedded Multi-Threaded Web Server & Real-Time API for USTEC_Tested_V1_Engine.
Provides REST endpoints and Server-Sent Events (SSE) for instant sub-50ms dashboard updates.
Uses ThreadingMixIn for non-blocking concurrent request handling (instant page reloads & position table updates).
Enforces zero browser caching for static files so HTML/CSS/JS edits take effect instantly on refresh.
"""

import os
import sys
import json
import time
import queue
import csv
import threading
from socketserver import ThreadingMixIn
from http.server import HTTPServer, BaseHTTPRequestHandler
from urllib.parse import parse_qs, urlparse
import MetaTrader5 as mt5

import config

# Global SSE Event Queue
sse_clients = []
sse_lock = threading.Lock()

# Strategy States Registry
strategy_states = {}
strategy_states_lock = threading.Lock()

ENGINE_MAGIC_NUMBERS = set(config.MAGIC_NUMBERS.values())


def get_active_engine_positions():
    """Helper to fetch open positions filtered strictly by engine Magic Numbers."""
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

    with strategy_states_lock:
        prev = strategy_states.get(name, {})
        strategy_states[name] = {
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
    broadcast_sse("strategy_update", strategy_states[name])

    # If position status changed or trade was opened, instantly push position table update to dashboard!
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


class ThreadingQuietHTTPServer(ThreadingMixIn, HTTPServer):
    """Multi-threaded HTTPServer that handles requests concurrently in daemon threads
    and silently suppresses browser socket disconnect tracebacks."""
    daemon_threads = True

    def handle_error(self, request, client_address):
        exc_type = sys.exc_info()[0]
        if exc_type in (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            return
        super().handle_error(request, client_address)


class EngineDashboardHandler(BaseHTTPRequestHandler):
    def log_message(self, format, *args):
        pass

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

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
            else:
                self.handle_static_file(path)
        except (ConnectionAbortedError, ConnectionResetError, BrokenPipeError):
            pass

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

        # Push initial position list on SSE connect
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
            "engine_time": time.strftime("%H:%M:%S", time.localtime()),
            "engine_ts": time.time()
        }
        self.send_json(data)

    def handle_api_strategies(self):
        with strategy_states_lock:
            data = list(strategy_states.values())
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


def start_web_server(port=5000):
    server = ThreadingQuietHTTPServer(("0.0.0.0", port), EngineDashboardHandler)
    server_thread = threading.Thread(target=server.serve_forever, daemon=True)
    server_thread.start()
    return port
