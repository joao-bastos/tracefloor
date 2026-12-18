# The development harness

**Version 1.2, 2026-12-18.** Português: [harness.pt-BR.md](harness.pt-BR.md). The two files say the
same thing; change both together.

The harness is everything around the coding agent that lets it deliver a whole slice with little
supervision: what it is told, what checks its work, what stops it, and what proves the result to
João without his machine. Its goal: João approves a plan and a pull request, and steps in at most
once in between.

**Guide, then enforce.** `AGENTS.md` tells the agent what to do. Hooks and CI check that it was done,
because an instruction can be forgotten and a program that runs every time cannot.

## The delivery loop

```mermaid
flowchart LR
    A[João approves the plan] --> B[Agent builds a slice<br/>in its own worktree]
    B --> C{Agent tries to finish}
    C -->|make check red| B
    C -->|green| D[make verify, commit,<br/>push, open the PR]
    D --> E{CI on GitHub}
    E -->|red| B
    E -->|green| F[João reads the PR<br/>and approves the merge]
```

| Step | Who acts | What makes it safe |
| --- | --- | --- |
| Plan | João approves | The `tlc-spec-lean` skill: criteria written before code |
| Build | Agent | `AGENTS.md`: the map, the rules, what it may decide |
| Finish a turn | Claude Code | The stop hook runs `make check` |
| Deliver | Agent | `make verify`, the PR template |
| Prove | GitHub | CI runs `make verify` on a clean machine |
| Merge | João | A permission rule asks him on screen |
| Clean up | GitHub, the app, a hook | The branch, the worktree and the local branch go away on their own |

## Part 1: the contract and the checks

### `AGENTS.md`

The one file every coding agent reads; `CLAUDE.md` only imports it (AD-015). It holds:

- **A map:** which folder holds what, and that `STATE.md` wins over older docs.
- **Commands:** which one to run and when.
- **Never break:** the rules a change must keep: deterministic shifts, `game_id` in every key,
  generated API types, codes instead of labels, an AI that never sees the answer.
- **What you may do:** three columns. *Do it* (branch, code, tests, commit, push the branch, open a
  PR); *decide and record it* (names, structure, reversible choices, development dependencies,
  adjustments to the approved Surface); *stop and ask* (approved criteria and one-way doors,
  cloud, deploy, money, app dependencies, secrets, merging).
- **Surface adjustments are reviewed at the PR, not mid-build.** In the S2 pilot the agent changed
  five details of the approved API without asking first. João chose to keep the work flowing: the
  agent adjusts the Surface while it builds and lists each change, before and after, in the PR.
  João approves them with the merge, and what he refuses is undone before it. The cost is rework
  when he refuses; early on, with small changes, it costs less than stopping mid-build.
- **When you are stuck:** three failed attempts at one error, then stop and explain. Questions are
  batched.
- **Done means:** five conditions a pull request must meet before João is asked to merge it.

### `make check` and `make verify`

The only two check commands. The docs, the hook and CI all call these, so the list of checks lives in
one place, the `Makefile` (AD-015).

| Command | Runs | Time | Needs |
| --- | --- | --- | --- |
| `make check` | duplicate AD numbers, ruff lint and format, rule tests, web lint (ESLint, theme tokens, API types against the API), type check and build, web unit tests | about 4 s | nothing |
| `make verify` | `make check`, every Python test on a throwaway database, browser tests on desktop and mobile | about 51 s | Docker, or a database in `TEST_DATABASE_URL` |
| `make setup` | `uv sync`, `npm ci`, the Playwright browser | about 2 s once cached | network |
| `make tidy` | deletes local branches already merged into `main` | about 1 s | network |

Tests never touch João's saved games: each run creates a throwaway database and drops it afterwards.

## Part 2: automatic guardrails

All of them live in `.claude/settings.json` and the `Makefile` (AD-017).

### The stop hook

`.claude/hooks/stop_check.py` runs whenever the agent tries to end its turn.

1. If the code is the same as at the last green run, it exits at once (about 0.05 s). A conversation
   that changes nothing never waits.
2. Otherwise it runs `make check` in the checkout the agent is working in, a worktree included.
3. **Green:** the agent finishes. **Red:** the stop is blocked and the end of the error output goes
   back to the agent, which keeps working.
4. After three blocked stops in a row it lets the agent finish and shows João a warning. While the
   code stays the same, later stops warn without blocking.

Details that matter:

- "The same code" is a hash of the commit, the uncommitted changes and the new files. The state
  is kept inside `.git/`, one per worktree, and is never committed.
- The count of three follows the chain of blocked stops, not the code. Counting by code would reset
  on every fix, and the agent could loop forever.
- It runs on the system `python3` (3.9 on macOS) with the standard library only. Ruff skips
  `.claude/`, because formatting for Python 3.14 breaks it.
- Claude Code also lets an agent go after 8 blocks, but that count resets whenever the agent uses a
  tool, so it is not a real limit.

### Permission rules

Rules in `.claude/settings.json` that Claude Code checks before a shell command runs.

| Rule | Commands |
| --- | --- |
| **Ask João** | `gh pr merge`, `git push` to `main`, any `vercel` command, `supabase link`, `supabase db push`, `supabase db reset`, `supabase migration repair`, any `supabase` command with `--remote` or `--linked` |
| **Refuse** | force push: `git push --force`, `-f`, `--force-with-lease` |

They match the text of a command, so `git -C . push` or a script slips past them. They are a safety
net under the `AGENTS.md` table, not a replacement for it. An ask rule prompts even in auto mode
(confirmed on 2026-12-17 with `gh pr merge --help`).

### Duplicate decision numbers

`make decisions`, part of `make check`, fails when two rows of `.specs/STATE.md` share an AD number.
It exists because two conversations once picked the same next number on the same day.

### Worktrees and `make setup`

A conversation that changes files works in its own git worktree, so two conversations never share a
branch. A new worktree has no dependencies: `make check` fails with `eslint: command not found`
until `make setup` runs.

### Cleaning up after a merge

A worktree takes about 320 MB, 258 MB of it the web dependencies, and every slice makes a new
branch. Nobody has to remember to clean up:

| What | Removed by | When |
| --- | --- | --- |
| The branch on GitHub | GitHub: "Automatically delete head branches" is on | At the merge |
| The worktree | The Claude app: "Auto-archive after PR merge or close" is on. It archives the session, and the worktree goes back to the app's reuse pool, which it reuses or removes | When the PR merges |
| The local branch | `make tidy`, which a `SessionStart` hook in `.claude/settings.json` runs whenever a conversation starts | The next conversation |

`make tidy` uses `git branch -d`, which refuses a branch that is not merged, and it skips a branch
still open in a worktree. Work that never reached `main` is never deleted. Git ignores files such as
`.env` in an archived worktree, and they are lost: keep nothing there that `make setup` cannot
rebuild.

## Part 3: CI and the pull request

### CI

`.github/workflows/ci.yml` runs `make verify` on every pull request and on every push to `main`
(AD-018).

- A clean Ubuntu machine, with a plain `postgres:17` service beside it, the major version Supabase
  runs locally. No Supabase, no Docker inside the job. It works because the tests apply the
  migrations themselves and the migrations use standard SQL only.
- No secrets, a read-only token. It never touches the cloud database or Vercel.
- A new push to the same branch cancels the run it makes obsolete.
- On failure, the Playwright HTML report with a trace of each failed browser test is attached to
  the run for 7 days.
- Free: GitHub Actions costs nothing on a public repository.
- About 2 minutes. On its first proof, a deliberately broken rule turned it red in 54 s, with the two
  failing tests named in the log.

**It warns; it does not block.** A red run puts a ❌ on the PR, and the merge button stays enabled.

### The pull request template

`.github/pull_request_template.md` opens each PR with the sections of "Done means": what changed,
the changes to the approved Surface (before and after), which test proves each criterion, how to try it, what João needs to understand, and one question
for him. `gh pr create --body-file` skips the template, so `AGENTS.md` tells the agent to follow
its sections.

## What is left out, on purpose

| Not there | Why | When to add it |
| --- | --- | --- |
| Branch protection on `main` | No users yet: speed wins, and a bad merge is undone with a revert | When the app is shown to people. CI already exists, so it is a GitHub setting |
| A git hook that refuses commits on `main` | It would also stop João, and the agent already uses branches | With branch protection |
| `make verify` in the stop hook | 51 s on every turn is friction; it runs before each PR and in CI | Not planned |
| Two `make verify` at once | They share ports 8123 and 5199, so one fails | If it starts to get in the way |
| A preview deploy per PR | It changes the Vercel account | A separate decision |
| A prompt on screen whenever the API changes | João prefers to review Surface changes at the PR | If a refused change ever costs real rework |
| CI auto-fix, auto-merge, parallel agents | The basic loop must prove itself first | After the S2 pilot |

## Changing the harness

- Change `docs/harness.md` and `docs/harness.pt-BR.md` together, and raise the version: the minor
  number for a new or changed piece, the major one when the loop itself changes.
- A choice later work must follow goes to `.specs/STATE.md` as a new AD.
- Prove each guardrail by breaking it on purpose, and say in the PR what the proof showed.

## History

| Version | Date | Change | PR |
| --- | --- | --- | --- |
| 1.2 | 2026-12-18 | Surface adjustments reviewed at the PR, with their own template section | [#7](https://github.com/joao-bastos/tracefloor/pull/7) |
| 1.1 | 2026-12-18 | Cleanup after a merge: `make tidy`, its hook, the GitHub and app settings | [#6](https://github.com/joao-bastos/tracefloor/pull/6) |
| 1.0 | 2026-12-18 | This document | [#4](https://github.com/joao-bastos/tracefloor/pull/4) |
| — | 2026-12-18 | CI on every PR and on `main`, PR template (part 3) | [#3](https://github.com/joao-bastos/tracefloor/pull/3) |
| — | 2026-12-17 | Stop hook, permission rules, duplicate AD check, `make setup` (part 2) | [#2](https://github.com/joao-bastos/tracefloor/pull/2) |
| — | 2026-12-17 | `AGENTS.md`, `make check`, `make verify` (part 1) | [#1](https://github.com/joao-bastos/tracefloor/pull/1) |
