# tracefloor
Playable MES simulator with auditable AI root-cause triage, read-only MCP tools, and ground-truth evals.

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) (it downloads Python 3.14), Node 24 (`fnm use`), Docker running
and the [Supabase CLI](https://supabase.com/docs/guides/local-development/cli/getting-started).

Start the database. It keeps your games between runs; `supabase db reset` rebuilds it empty:

```bash
supabase db start
```

Start the API, then the web app in another terminal, and open http://localhost:5173:

```bash
uv run uvicorn api.main:app --reload
```

```bash
npm --prefix web install && npm --prefix web run dev
```

Checks, from the project root. `check` takes seconds; `verify` adds the database and browser tests
(they use a throwaway copy, never your games):

```bash
make check
make verify
```

The first time, install the browser for `verify`:

```bash
npm --prefix web exec playwright install chromium
```
