# Implementation Task Checklist

## Phase 1: Environment & Structural Setup
- [x] Create `package.json` with Electron dev dependency and launch scripts.
- [x] Create `preload.js` with secure context isolation bridge.
- [x] Implement `main.js` to spawn `python web_server.py` using system Python.
- [x] Add system tray initialization and window hide/close hooks in `main.js`.

## Phase 2: Backend Integration (`web_server.py`)
- [x] Ensure `web_server.py` handles `/api/engine/start` and `/api/engine/stop` requests non-blockingly.
- [x] Implement dynamic strategy scanning logic from `strategies/` directory.
- [x] Add WebSocket broadcast loop to stream MT5 account state and strategy thread heartbeats.

## Phase 3: UI Dashboard Integration (`web/`)
- [x] Integrate the dark-mode dashboard UI into `web/index.html`, `web/style.css`, and `web/app.js`.
- [x] Connect Start/Stop UI buttons to `web_server.py` endpoints.
- [x] Bind WebSocket listener to dynamically update account balance, open positions, and strategy status cards.
- [x] Implement modal popup view for strategy execution logs.

## Phase 4: Production Build Pipeline
- [x] Test local app execution via `npm start`.
- [x] Package Python engine via PyInstaller: `pyinstaller --noconfirm --onedir web_server.py`.
- [x] Configure `electron-builder` in `package.json` to bundle `dist/web_server/` sidecar.
- [x] Build Windows installer `.exe` via `npm run dist`.