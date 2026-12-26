# USTEC multithreaded architecture · Project brief

This project separates concurrent strategy processing, a Python HTTP server and an Electron interface. It exposes strategy state to a local dashboard.

## User story

As a maintainer, I want to trace one strategy update to the interface without starting the trading terminal.

## Scope

Inspect strategies → Trace server events → Review the UI

Do not start the engine or connect to a live broker during review. Keep account and notification configuration local.

## Acceptance checks

- [ ] Compare a strategy update with the corresponding server event and UI handler.
- [ ] Check state separation using synthetic inputs in a disconnected environment.
