# tracefloor
Playable MES simulator with auditable AI root-cause triage, read-only MCP tools, and ground-truth evals.

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) (it downloads Python 3.14) and Node 24 (`fnm use`).

Start the API, then the web app in another terminal, and open http://localhost:5173:

```bash
uv run uvicorn api.main:app --reload
```

```bash
npm --prefix web install && npm --prefix web run dev
```

Checks:

```bash
uv run pytest && uv run ruff check . && uv run ruff format --check .
npm --prefix web test && npm --prefix web run lint && npm --prefix web run build && npm --prefix web run e2e
```
