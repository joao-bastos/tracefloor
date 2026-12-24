# TraceFloor

A playable mini-MES of a fictional cookie factory, and an AI agent that investigates its incidents,
now being built. The owner, João, builds it to learn: work he cannot explain is not delivered. Talk to him in Portuguese, pull requests and plans included; code, commits and
this file are in English.

## Where things are

| Path | What lives there |
| --- | --- |
| `sim/` | Every game rule. `rules.py` holds station status and OEE, `engine.py` runs a shift, `levels.py` declares the levels, `store.py` talks to Postgres |
| `ai/` | The triage. `triage.py` runs the loop and its limits, `tools.py` reads the MES, `dossier.py` is the contract, `ids.py` the guardrail, `llm/` the model port and its adapters |
| `api/` | HTTP only: translates requests to `sim/` and `ai/` and back |
| `web/` | Shows and translates. No game rule. Look: `web/DESIGN.md` |
| `supabase/migrations/` | The database schema |
| `.specs/STATE.md` | Decisions (AD-NNN). Read it before you design anything |
| `.specs/features/*/plan.md` | What each feature must do. `base` is built; `ai-triage-phase-1` is being built; `backend-phase-1` is retired |
| `docs/` | The original idea and front-end design. Where they disagree with `STATE.md`, `STATE.md` wins |
| `docs/harness.md` | How the agent is guided, checked and stopped. Change it, and its `pt-BR` copy, with the harness |
| `docs/conceitos.md` | João's notebook, in Portuguese: each concept already applied in `main`, where it lives and the test that proves it |

Features follow the `tlc-spec-lean` skill: plan, build slice by slice, review.

## Commands

| Command | When |
| --- | --- |
| `make setup` | Once in every new clone or worktree: it starts with no dependencies |
| `make check` | While you work. Seconds, no database. A hook runs it when you try to finish |
| `make verify` | Before you deliver. Needs Docker running; starts the local database itself |
| `make tidy` | Deletes local branches already merged into `main`. A hook runs it when a conversation starts |
| `npm --prefix web run gen:api` | After you change an API model or route |
| `supabase migration up` | After you add a migration; local only, never with `--remote`. Never edit one already on `main`: add another |
| `uv add --dev <package>`, `npm --prefix web install -D <package>` | To add a development dependency |

Never run `supabase db reset` without asking: it erases João's saved games.

`README.md` says how to run the app. The shell may open on another Node: run `fnm use` before a
bare `npm`. The `make` commands already pick the right one.

## Never break

- The same level, seed and actions give the same shifts. The engine reads no clock and draws only
  from its seeded generator, never from global `random` or `hash()`. Only `game_id` is random.
- Every `mes` table has `game_id` in its primary key and in its foreign keys (AD-013).
- `web/src/api/schema.ts` is generated. Never edit it by hand (AD-010).
- The API returns stable codes, never display labels. The web app translates them, in `en` and
  `pt-BR` (AD-003).
- The AI never reads the `app` schema nor receives `level_id`: it names the planted cause (AD-012).
  Its tools read as the `mes_reader` role, and what it produces goes to the `ai` schema (AD-024).
- No provider SDK is imported outside `ai/llm/` (AD-001).
- A test changes only when the criterion it proves changes, never to make it pass.

## What you may do

| Do it | Decide and record it | Stop and ask |
| --- | --- | --- |
| Create a branch, write code and tests | Names and internal structure | Approve a feature's initial `plan.md` |
| Commit each slice, and push the branch | A reversible choice inside the plan | Change an approved criterion or one-way door |
| Open a PR, wait for green CI, and merge once the merge gate passes (AD-025) | A development dependency, an adjustment to the approved Surface | Cloud database, deploy, anything that costs money, an app dependency, secrets |

- "Approved criterion" is a criterion of the plan; a "one-way door" is a row of its Landing. Both
  need João's answer before the change is built.
- The Surface (routes, fields, statuses, errors, validation) may be adjusted while you build,
  without stopping. List every adjustment, before and after, in the pull request section
  "Mudanças na Surface aprovada".
- Record a choice in the pull request, and keep the plan true as the skill asks. If later features
  must follow it, add it to `STATE.md`.
- Never commit to `main`. Never print a secret or ask for one in the chat.
- A conversation that changes files works in its own worktree, so two conversations never share a
  branch.
- `.agents/hooks.json` (Antigravity) and `.claude/settings.json` (Claude Code) run
  `.agents/hooks/guard_command.py` before shell commands and `make check` on Stop (AD-017, AD-025).
  They refuse force push and direct push to `main`, ask João before cloud/deploy/destructive
  Supabase commands, and gate `gh pr merge` on a clean worktree, green `CI / verify`, and—for
  features—recorded `tlc-spec-lean` review and fix pass. Their rules are a safety net, not the
  permission: the table still decides.
- This table overrides the skill where the two differ, such as on pushing and merging.
- Commits follow Conventional Commits, with no `Co-Authored-By` or other agent trailer.

## When you are stuck

- Three failed attempts at the same error (local or CI): stop, and show what you tried and what you
  think it is. The stop hook follows the same limit: after three red `make check` runs in a row it
  lets you finish, and warns João.
- Missing an answer from João: finish what does not depend on it, then ask everything at once.

## Done means

Once a feature's `plan.md` is approved, build all its vertical slices in sequence in **one feature
branch and one pull request** (AD-025): one verified commit per slice (`S1`, `S2`, ...), validated
with `check_commit.py`, followed by the fresh-subagent `tlc-spec-lean` review and one fix pass
before merging.

1. Each criterion has a test that fails when the rule is wrong.
2. `make verify` passes locally, and you say so with its result.
3. Every changed screen was used in a browser, on desktop (1440 px) and mobile (390 px) sizes.
4. For a feature, a fresh subagent ran the `tlc-spec-lean` review, its fix pass is done, and both
   `**Review**:` and `**Fix pass**:` are recorded in `plan.md`.
5. Everything is committed and pushed, the pull request is open with every section of
   `.github/pull_request_template.md` filled in (what changed, Surface adjustments, criterion
   proofs, how to try it, what João needs to understand), and its CI run is green
   (`gh pr checks --watch`).
6. A pull request that applies a concept not yet in `docs/conceitos.md` adds its entry, in the
   file's format and with a line in its index. Only what the pull request applies goes in, never
   what is still a plan.
7. Once all checks above pass, merge via `gh pr merge --squash` (guarded by the merge gate) and
   present a concise learning summary to João. Only stop before merging if a guardrail blocks you or
   a decision falls into "Stop and ask".
