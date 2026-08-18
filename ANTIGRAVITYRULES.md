---

### CURSORRULES.md

```markdown
# Development Rules & Constraints

- Do NOT install or generate virtual environment paths (e.g., `.venv`). Use system `python`.
- Do NOT hardcode strategy lists or magic numbers in the frontend. Fetch dynamically via `/api/strategies`.
- Do NOT add heavy JavaScript framework dependencies (e.g., React, Vue, Angular). Use Vanilla JS + Tailwind CSS.
- Ensure all Python child processes spawned by Electron are killed on app exit (`SIGTERM` / `taskkill`).
- Wrap all MT5 execution calls inside a mutex lock to guarantee thread-safe trade execution.
- Maintain Buy-Only logic constraints across all trading strategy modules.