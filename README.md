# tracefloor
Playable MES simulator with auditable AI root-cause triage, read-only MCP tools, and ground-truth evals.

## Run it locally

Needs [uv](https://docs.astral.sh/uv/) (it downloads Python 3.14), Node 24 (`fnm use`), Docker running
and the [Supabase CLI](https://supabase.com/docs/guides/local-development/cli/getting-started).

Install the dependencies, the browser for the tests included. Run it again in every new clone or
worktree:

```bash
make setup
```

Start the database. It keeps your games between runs; `supabase db reset` rebuilds it empty:

```bash
supabase db start
```

Start the API, then the web app in another terminal, and open http://localhost:5173:

```bash
uv run uvicorn api.main:app --reload
```

```bash
npm --prefix web run dev
```

Checks, from the project root. `check` takes seconds; `verify` adds the database and browser tests
(they use a throwaway copy, never your games):

```bash
make check
make verify
```

GitHub runs `make verify` on every pull request and on `main` (`.github/workflows/ci.yml`). A red
run warns; it does not block a merge.

In Claude Code, `.claude/settings.json` runs `make check` whenever the agent tries to finish, and
asks you before a merge, a deploy or a cloud database command. The whole development harness is in
[docs/harness.md](docs/harness.md) ([português](docs/harness.pt-BR.md)).
