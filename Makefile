# The project's checks. "check" is for while you work, "verify" is for before you deliver.

# Node comes from .nvmrc through fnm when it is installed, whatever version the shell is on.
NODE := $(if $(shell command -v fnm),fnm exec --,)
NPM := $(NODE) npm --prefix web

.PHONY: help setup check verify db decisions tidy

help:
	@echo "make setup   install dependencies; run it in every new clone or worktree"
	@echo "make check   lint, types, build and fast tests (seconds, no database)"
	@echo "make verify  check, then every test, with the database and a browser"
	@echo "make tidy    delete local branches already merged into main"

setup:
	uv sync
	$(NPM) ci
	$(NPM) exec playwright install chromium

check: decisions
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q tests/test_rules.py tests/test_ai_rules.py tests/test_harness.py
	$(NPM) run lint
	$(NPM) run build
	$(NPM) test

verify: check db
	uv run pytest -q
	$(NPM) run e2e

# Uses the Postgres in TEST_DATABASE_URL when it is set, or starts the local Supabase one.
db:
	@test -n "$$TEST_DATABASE_URL" || supabase db start

# Deletes local branches already merged into main. git branch -d refuses anything unmerged, and a
# branch still checked out in a worktree is skipped. A hook runs this when a conversation starts.
tidy:
	@git fetch --prune --quiet origin
	@git for-each-ref --merged origin/main --format='%(refname:short)' refs/heads \
		| grep -vx main | while read -r branch; do git branch -d "$$branch" 2>/dev/null || true; done

# Two conversations can pick the same next AD number; this catches it before the merge.
decisions:
	@dups=$$(grep -oE '^\| AD-[0-9]+ ' .specs/STATE.md | cut -d' ' -f2 | sort | uniq -d); \
	test -z "$$dups" || { echo "Duplicate decision numbers in .specs/STATE.md:" $$dups; exit 1; }
