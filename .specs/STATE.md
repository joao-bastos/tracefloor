# Project state

## Decisions

| ID | Decision | Rationale | Status | Date |
| --- | --- | --- | --- | --- |
| AD-001 | No code outside the LLM adapter layer imports a provider SDK or branches on a provider; provider and model are configuration | user: "plug and play e não deve ser refém de nenhum provedor de IA" (docs/frontend.md) | active | 2026-12-13 |
| AD-002 | Text the AI writes (cause summaries, rationales, inspector lines) is always English; the UI translates structured codes, never AI prose | user decision recorded in docs/frontend.md §4.5 and §8 item 6 | active | 2026-12-13 |
| AD-003 | The API returns stable lowercase snake_case codes (`stopped`, `material_lot`, `segregate_lot`), never display labels; the front translates them | docs/frontend.md §4.5, follows from the en / pt-BR decision | active | 2026-12-13 |
| AD-004 | The dossier contract is a Pydantic model exposed through FastAPI's OpenAPI; front types are generated from it | docs/frontend.md §4.4 | active | 2026-12-13 |
| AD-005 | Without an LLM key the app serves recorded runs (replay), and every replayed result is labelled as recorded | user: "Faz normal cara segue a recomendação." on docs/frontend.md §8 item 5 | active | 2026-12-13 |
| AD-006 | Production orders are planned in the **PCP** screen/module (not "Almoxarifado"); lots are listed there too | user: "o \"pcp\" é o nome do local de planejamento de ordens etc." - departs from docs/frontend.md T3 | active | 2026-12-14 |
| AD-007 | Backend runs on Python 3.14 managed by uv, FastAPI, pytest, ruff; front in web/ with React + Vite + TypeScript + Tailwind v4 + react-i18next | user: "Sim, 3.14" (asked: 3.12 is security-only, 3.14 has bugfix support and library support) | active | 2026-12-14 |
| AD-008 | One SQLite file per game at data/games/<game_id>.sqlite | a single DB would need a game filter in every query; a missed filter mixes games | superseded by AD-013 | 2026-12-14 |
| AD-009 | Record IDs are typed strings matching ^[A-Z][A-Z0-9]*(-[A-Z0-9]+)+$ (L1-FLOW, PO-0031, LOT-FILM-0042, DT-0117, INC-0009, D002-T1) | AI tools and guardrails need to know an ID's table from its shape | active | 2026-12-14 |
| AD-010 | Every API contract (not only the dossier) is a Pydantic model exposed in OpenAPI; web types are generated with openapi-typescript and checked in CI | extends AD-004; hand-written types drift silently | active | 2026-12-14 |
| AD-011 | In the base, material lots are allocated automatically FIFO per material (FILM consumed in rolls, 2 per lot); the PCP lists lots read-only; manual allocation comes later | asked: "Lotes: consumo automático por FIFO... diverge do idea.md (usuário aloca lotes)"; user: "Sigo as recomendações" - departs from docs/idea.md §3 item 1 | active | 2026-12-14 |
| AD-012 | The AI agent never reads the `app` schema (`app.games`) nor receives `level_id`; its tools reach only the `mes` schema | `level_id` (`film_lot_defect`) names the planted cause, so an eval would measure reading the answer instead of investigating | active | 2026-12-15 |
| AD-013 | All games live in one Postgres database: Supabase in the cloud, Docker locally. `game_id` is part of every primary and foreign key; tables live in the `app` and `mes` schemas, never in `public`; migrations in supabase/migrations/ | asked: swap SQLite for Postgres, because Vercel does not keep files between runs; user: "pode trocar" | active | 2026-12-15 |
| AD-014 | Cloud database: Supabase project `tracefloor` in us-west-2; the API on Vercel runs in pdx1, next to it | user: "americas pq quero compartilhar com recrutadores dos eua"; a shift makes about 50 queries, so the API must sit beside the database (confirmed on the first deploy: the Python function answered from pdx1) | active | 2026-12-15 |
| AD-015 | `AGENTS.md` is the contract for coding agents (`CLAUDE.md` only imports it); `make check` and `make verify` are the only check commands that docs call, and hooks and CI must call them too when they exist | user: "pode implantar a parte 1 com essa tabela"; one list of checks cannot drift between the README, hooks and CI | active | 2026-12-17 |
