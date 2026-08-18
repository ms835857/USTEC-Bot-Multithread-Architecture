# Product Requirements Document (PRD)

## 1. Executive Summary
A high-frequency desktop trading console for MT5 (USTEC index) featuring a multi-threaded parallel execution engine. The application operates as a native Windows desktop app via Electron, displaying real-time trading metrics, dynamic strategy controls, open position state, and heartbeat thread logs via a dark-mode web UI.

## 2. Core Functional Requirements
- **Master Engine Control:** Toggle engine state via UI Start/Stop triggers. Stopping the engine must set atomic thread execution flags without killing the desktop window or web server.
- **Dynamic Strategy Discovery:** Automatically discover and load strategy modules from `strategies/` directory without hardcoding magic numbers or strategy lists.
- **Non-Blocking Architecture:** Every strategy thread runs independently on Python `threading.Thread`. Signal evaluation must never block other threads or trade context execution.
- **Thread-Safe Order Queue:** Parallel trade signals must route through a thread-safe synchronized queue (`queue.Queue` with `threading.Lock`) before hitting MT5 `OrderSend`.
- **System Tray & Persistence:** Minimizing or closing the app window hides it to the Windows system tray. Complete exit is explicitly managed via system tray context menu.

## 3. Operational Constraints
- **Directional Restraint:** Buy-Only orders (No Sell positions).
- **Environment:** Native System Python (`python` on system PATH). No virtual environment wrappers.
- **Port Binding:** Fixed local port `8000` for communication between UI and `web_server.py`.