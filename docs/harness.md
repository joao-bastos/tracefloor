# The development harness

**Version 2.0, 2026-12-24.** Português: [harness.pt-BR.md](harness.pt-BR.md). The two files say the
same thing; change both together.

The harness is everything around the coding agent that lets it deliver a whole feature with little
supervision: what it is told, what checks its work, what stops it, and what proves the result to
João without his machine. Its goal: João approves **one plan per feature**; the agent then builds
every vertical slice in sequence, verifies it, runs the fresh-subagent review and fix pass, opens
the PR, waits for green CI, and merges automatically through programmatic gates, stopping only for
decisions that truly need a human.

**Guide, then enforce.** `AGENTS.md` tells the agent what to do. Hooks and CI check that it was done,
because an instruction can be forgotten and a program that runs every time cannot.

## The delivery loop

```mermaid
flowchart LR
    A[João approves plan.md] --> B[Agent builds S1..Sn<br/>1 commit per slice in 1 worktree]
    B --> C{Agent tries to finish}
    C -->|make check red| B
    C -->|green| D[Fresh-subagent review<br/>+ fix pass + make verify]
    D --> E[Open PR + wait for CI]
    E -->|CI red| B
    E -->|CI green| F{Merge gate<br/>guard_command.py}
    F -->|blocked| B
    F -->|all gates green| G[gh pr merge --squash<br/>+ learning summary]
```

| Step | Who acts | What makes it safe |
| --- | --- | --- |
| Plan | João approves | The `tlc-spec-lean` skill: criteria written before code, broken by a fresh subagent first |
| Build | Agent | `AGENTS.md`: the map, the rules, 1 verified commit per vertical slice (`check_commit.py`) |
| Finish a turn | Antigravity & Claude Code | The stop hook runs `make check` (`.agents/hooks/stop_check.py`, `.claude/hooks/stop_check.py`) |
| Review | Fresh subagent + Agent | `tlc-spec-lean` review + one fix pass recorded in `plan.md` before merging |
| Deliver | Agent | `make verify`, the PR template, `docs/conceitos.md` |
| Prove | GitHub | CI runs `make verify` on a clean machine |
| Merge | Agent (gated) | Programmatic merge gate in `.agents/hooks/guard_command.py` (AD-025) + GitHub branch rule |
| Clean up | GitHub, the app, a hook | The branch, the worktree and the local branch go away on their own |

## Part 1: the contract and the checks

### `AGENTS.md`

The one file every coding agent reads; `CLAUDE.md` only imports it (AD-015). It holds:

- **A map:** which folder holds what, and that `STATE.md` wins over older docs.
- **Commands:** which one to run and when.
- **Never break:** the rules a change must keep: deterministic shifts, `game_id` in every key,
  generated API types, codes instead of labels, an AI that never sees the answer.
- **What you may do:** three columns. *Do it* (branch, code, tests, commit each slice, push the
  branch, open a PR, wait for green CI, and merge once the merge gate passes); *decide and record
  it* (names, structure, reversible choices, development dependencies, adjustments to the approved
  Surface); *stop and ask* (approving a feature's initial `plan.md`, changing approved criteria or
  one-way doors, cloud, deploy, money, app dependencies, secrets).
- **One PR per feature, one commit per slice (AD-025).** After `plan.md` is approved, the agent runs
  through `S1 → S2 → ... → Sn` without pausing between slices. Each vertical slice gets its own
  verified commit, followed by the fresh-subagent `tlc-spec-lean` review and fix pass before
  opening/merging the PR.
- **When you are stuck:** three failed attempts at one error (local or CI), then stop and explain.
  Questions are batched.
- **Done means:** seven conditions a PR fulfills before merging, ending with a learning summary for
  João and updated entries in `docs/conceitos.md`.

### `make check` and `make verify`

The only two check commands. The docs, the hooks and CI all call these, so the list of checks lives
in one place, the `Makefile` (AD-015).

| Command | Runs | Time | Needs |
| --- | --- | --- | --- |
| `make check` | duplicate AD numbers, ruff lint and format, rule tests, web lint (ESLint, theme tokens, API types against the API), type check and build, web unit tests | about 4 s | nothing |
| `make verify` | `make check`, every Python test on a throwaway database (including `tests/test_harness.py`), browser tests on desktop and mobile | about 51 s | Docker, or a database in `TEST_DATABASE_URL` |
| `make setup` | `uv sync`, `npm ci`, the Playwright browser | about 2 s once cached | network |
| `make tidy` | deletes local branches already merged into `main` | about 1 s | network |

Tests never touch João's saved games: each run creates a throwaway database and drops it afterwards.

## Part 2: automatic guardrails (Antigravity + Claude Code)

All guardrails are enforced in **both** Antigravity (`.agents/hooks.json`) and Claude Code
(`.claude/settings.json`), sharing `.agents/hooks/guard_command.py` (AD-017, AD-025).

### The stop hook

- Claude Code: `.claude/hooks/stop_check.py`
- Antigravity: `.agents/hooks/stop_check.py`

Both run whenever the agent tries to end its turn:

1. If the code is the same as at the last green run, it exits at once (about 0.05 s). A conversation
   that changes nothing never waits.
2. Otherwise it runs `make check` in the checkout the agent is working in, a worktree included.
3. **Green:** the agent finishes. **Red:** the stop is blocked (`decision: "block"` in Claude Code,
   `decision: "continue"` in Antigravity) and the end of the error output goes back to the agent,
   which keeps working.
4. After three blocked stops in a row it releases the agent so it never loops forever.

Details that matter:

- "The same code" is a hash of the commit, the uncommitted changes and the new files. The state is
  kept inside `.git/`, one per worktree, and is never committed.
- Both scripts run on the system `python3` (3.9 on macOS) with the standard library only. Ruff skips
  `.agents/` and `.claude/`, because formatting for Python 3.14 breaks Python 3.9.

### Command guardrail and programmatic merge gate

`.agents/hooks/guard_command.py` runs in `PreToolUse` before shell commands (`run_command` in
Antigravity, `Bash` in Claude Code). `.claude/settings.json` also keeps static permission rules as
belt-and-suspenders.

| Rule | Commands | Behavior |
| --- | --- | --- |
| **Refuse (`deny`)** | Force push (`--force`, `-f`, `--force-with-lease`), direct push to `main` (`HEAD:main`, `main`, or bare `git push` while on `main`), `gh pr merge --admin` | Always blocked |
| **Ask João (`ask`)** | Any `vercel` / `npx vercel` command; `supabase link`, `db push`, `db reset`, `migration repair`, or any `supabase` command with `--remote` or `--linked` | Prompts João on screen |
| **Merge gate (`allow` / `deny`)** | `gh pr merge` | Allowed **only** if: (1) on a non-`main` branch with a clean working tree; (2) PR is `OPEN` targeting `main`; (3) all GitHub CI checks finished with `SUCCESS`, including `verify`; (4) if the PR touches app code (`sim/`, `ai/`, `api/`, `web/`, `supabase/`) with an approved `.specs/features/*/plan.md`, both `**Review**: sent at ...` and `**Fix pass**: done` are recorded |

### Duplicate decision numbers

`make decisions`, part of `make check`, fails when two rows of `.specs/STATE.md` share an AD number.
It exists because two conversations once picked the same next number on the same day.

### Worktrees and `make setup`

A conversation that changes files works in its own git worktree, so two conversations never share a
branch. A new worktree has no dependencies: `make check` fails with `eslint: command not found`
until `make setup` runs.

### Cleaning up after a merge

| What | Removed by | When |
| --- | --- | --- |
| The branch on GitHub | GitHub: "Automatically delete head branches" is on | At the merge |
| The worktree | Claude app auto-archive, or `git worktree remove` after merge | When the PR merges |
| The local branch | `make tidy`, run by `SessionStart` hooks in both `.agents/hooks.json` and `.claude/settings.json` | The next conversation |

## Part 3: CI and the pull request

### CI

`.github/workflows/ci.yml` runs `make verify` on every pull request and on every push to `main`
(AD-018).

- Clean Ubuntu runner + plain `postgres:17` service via `TEST_DATABASE_URL`, no secrets, read-only
  token, ~2 minutes.
- A new push to the same branch cancels the stale run.
- On failure, the Playwright HTML report stays attached for 7 days.
- **Recommended GitHub Ruleset on `main`:** require the `verify` check to pass and block direct
  pushes / force-pushes to `main`, backing up `.agents/hooks/guard_command.py` on the server side.

### The pull request template

`.github/pull_request_template.md` opens each PR with the sections of "Done means": what changed,
changes to the approved Surface (before and after), which test proves each criterion, how to try it,
what João needs to understand, and a question or note for him.

## What is left out, on purpose

| Not there | Why | When to add it |
| --- | --- | --- |
| `make verify` in the stop hook | 51 s on every turn is friction; it runs before each PR and in CI | Not planned |
| Two `make verify` at once | They share ports 8123 and 5199, so one fails | If it starts to get in the way |
| A preview deploy per PR | It changes the Vercel account | A separate decision |
| Auto-merging without green CI | A bad merge would break `main` for the next feature | Never |

## Changing the harness

- Change `docs/harness.md` and `docs/harness.pt-BR.md` together, and raise the version: the minor
  number for a new or changed piece, the major one when the loop itself changes.
- A choice later work must follow goes to `.specs/STATE.md` as a new AD.
- Prove each guardrail by breaking it on purpose (automated in `tests/test_harness.py`), and say in
  the PR what the proof showed.

## History

| Version | Date | Change | PR |
| --- | --- | --- | --- |
| 2.0 | 2026-12-24 | Autonomous feature loop (1 PR/feature, 1 commit/slice), programmatic merge gate (`guard_command.py`), Antigravity hooks (`.agents/hooks.json`), harness test suite (AD-025) | — |
| 1.2 | 2026-12-18 | Surface adjustments reviewed at the PR, with their own template section | [#7](https://github.com/joao-bastos/tracefloor/pull/7) |
| 1.1 | 2026-12-18 | Cleanup after a merge: `make tidy`, its hook, the GitHub and app settings | [#6](https://github.com/joao-bastos/tracefloor/pull/6) |
| 1.0 | 2026-12-18 | This document | [#4](https://github.com/joao-bastos/tracefloor/pull/4) |
| — | 2026-12-18 | CI on every PR and on `main`, PR template (part 3) | [#3](https://github.com/joao-bastos/tracefloor/pull/3) |
| — | 2026-12-17 | Stop hook, permission rules, duplicate AD check, `make setup` (part 2) | [#2](https://github.com/joao-bastos/tracefloor/pull/2) |
| — | 2026-12-17 | `AGENTS.md`, `make check`, `make verify` (part 1) | [#1](https://github.com/joao-bastos/tracefloor/pull/1) |
