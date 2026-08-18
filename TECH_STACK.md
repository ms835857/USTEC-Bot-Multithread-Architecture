---

### TECH_STACK.md

```markdown
# Technical Stack & Runtime Environment

## Core Runtimes
- **Desktop Shell:** Electron (v30+)
- **System Language:** Node.js (v20+)
- **Backend Language:** Python 3.11+ (System Python via PATH)
- **Broker Interface:** `MetaTrader5` Python Library

## Frontend Stack
- **Structure:** HTML5, CSS3 (Tailwind CSS via CDN or local build)
- **Scripting:** Vanilla JavaScript (ES6+)
- **Data Transfer:** WebSockets / HTTP REST (via standard browser `fetch` & `WebSocket` APIs)

## Build & Packaging Tooling
- **Engine Compiler:** `pyinstaller` (Compiles `web_server.py` into executable sidecar)
- **Desktop Installer:** `electron-builder` (Creates NSIS Windows Setup `.exe`)