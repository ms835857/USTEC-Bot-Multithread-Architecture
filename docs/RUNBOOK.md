# USTEC multithreaded architecture · Local guide

## Requirements

Python, MetaTrader 5 and Electron

## Setup and review

Use Python 3 for the offline syntax check and `node --check main.js` for the shell. Inspect `package.json` for the Windows packaging steps.

`python3 -m py_compile live_engine.py web_server.py`

## Verify the result

Compare a strategy update with the corresponding server event and UI handler. Check state separation using synthetic inputs in a disconnected environment.

## Before sharing

Do not start the engine or connect to a live broker during review. Keep account and notification configuration local.

[Recorded checks](../PROJECT_STATUS.md)
