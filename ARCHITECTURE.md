# System Architecture Specification

## 1. System Topology
```text
┌────────────────────────────────────────────────────────────────────────┐
│                        ELECTRON DESKTOP CONTAINER                      │
│                                                                        │
│  ┌───────────────────────┐   IPC    ┌──────────────────────────────┐   │
│  │   UI Renderer Process │ ───────> │     Electron Main Process    │   │
│  │  (Vanilla JS / CSS)   │ <─────── │         (main.js)            │   │
│  └───────────────────────┘          └──────────────┬───────────────┘   │
└────────────────────────────────────────────────────┼───────────────────┘
                                                     │
                                      child_process.spawn("python web_server.py")
                                                     │
                                                     ▼
                                      ┌──────────────────────────────┐
                                      │   PYTHON ENGINE BACKGROUND   │
                                      │        (web_server.py)       │
                                      │    (http.server / WS)        │
                                      └──────────────┬───────────────┘
                                                     │
                                                     ▼
                                      ┌──────────────────────────────┐
                                      │     MT5 TERMINAL & BOT       │
                                      │    (live_engine.py, etc.)    │
                                      └──────────────┴───────────────┘