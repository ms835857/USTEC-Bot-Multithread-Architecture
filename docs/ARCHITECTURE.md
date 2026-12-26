# USTEC multithreaded architecture · Code map

Python, MetaTrader 5 and Electron

[Follow the workflow](WORKFLOW.md)

- [`strategies`](../strategies)
- [`live_engine.py`](../live_engine.py)
- [`web_server.py`](../web_server.py)
- [`web/app.js`](../web/app.js)
- [`main.js`](../main.js)

## Integration boundaries

Do not start the engine or connect to a live broker during review. Keep account and notification configuration local.

[Local validation](RUNBOOK.md)
