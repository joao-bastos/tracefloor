# The project's checks. "check" is for while you work, "verify" is for before you deliver.

# Node comes from .nvmrc through fnm when it is installed, whatever version the shell is on.
NODE := $(if $(shell command -v fnm),fnm exec --,)
NPM := $(NODE) npm --prefix web

.PHONY: help check verify db

help:
	@echo "make check   lint, types, build and fast tests (seconds, no database)"
	@echo "make verify  check, then every test, with the database and a browser"

check:
	uv run ruff check .
	uv run ruff format --check .
	uv run pytest -q tests/test_rules.py
	$(NPM) run lint
	$(NPM) run build
	$(NPM) test

verify: check db
	uv run pytest -q
	$(NPM) run e2e

# Uses the Postgres in TEST_DATABASE_URL when it is set, or starts the local Supabase one.
db:
	@test -n "$$TEST_DATABASE_URL" || supabase db start
