# USTEC multithreaded architecture workflow

```mermaid
flowchart LR
    A["Inspect strategies"] --> B["Trace server events"] --> C["Review the UI"]
```

![Inspect strategies → Trace server events → Review the UI](media/workflow.png)

Compare a strategy update with the corresponding server event and UI handler. Check state separation using synthetic inputs in a disconnected environment.
