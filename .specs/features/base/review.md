verified_sha: f6441035dbe401fda6ac50333b61c335e3dc53b9
fix_pass_sha: 936e0bcc111d58a078d8eaf814f093a8f98f0497

# Review - base, slice S2 (PCP, criteria 27-37)

Scope: every commit after ff02dc7 (one commit, f644103) plus the uncommitted `plan.md` line
`**Review:** sent at f644103`. Read against the request, `plan.md` (criteria 27-37, Must never,
Surface, Answers) and `web/DESIGN.md`. Checked in the running app at http://127.0.0.1:8131 (the
throwaway database; games created there only), at 1440 px and 390 px (and 375 px), in `en` and
`pt-BR`. `uv run pytest`: 293 passed. `make check`: green. `make verify` and the e2e suite were
not run by this review.

## Verdict

The backend does what criteria 27-33 and 36 ask. Every probe of quantity, SKU, line, finished
game, cancel rules, simultaneous orders and cancel racing a shift returned what the plan says.
The screen meets criteria 34, 35 and 37 at 1440 px. At 390 px it does not follow the binding
`web/DESIGN.md` line for the PCP on mobile ("abas por linha, ordens em cartões, lotes em lista"):
the two line queues are stacked with no tabs, and the lots are a table. These are the only
differences. Not ready to merge until João accepts the mobile layout or it is changed, and
until the Surface changes in `plan.md` carry his approval (see Notes).

## Captures

`.specs/features/base/captures/` does not exist, in this worktree or in the main checkout, and
`web/design/stitch/` does not exist either (`web/DESIGN.md` lists it under "Pendente"). No
capture could be inventoried. The tables below inventory the running screen against what the
binding `web/DESIGN.md` draws for the PCP, one table per size and state reached.

### PCP, 1440 px, game after shift 4 with two player orders on L1 (pt-BR, then en)

| What DESIGN.md draws | Running screen | Mark |
| --- | --- | --- |
| Content max width 80 rem, desktop margins | `max-w-7xl` (80 rem), `px-6` | same |
| Title in Space Grotesk | "Planejamento da produção (PCP)" / "Production planning (PCP)" in the display font | same |
| Level and clock line | "Lote de filme defeituoso · Dia 2 · Turno T1", mono | same |
| Top bar tabs Factory / PCP (plan, Changes underneath) | two joined tabs, active one filled black | same |
| Card: surface, thick outline, hard shadow, 4 px radius | form, both queues and lots are such cards | same |
| Orange only on the primary button (Plan order) | only "Planejar ordem" / "Plan order" is orange | same |
| Cancel as a secondary button | white button with outline, 44 px high, only on cancellable orders | same |
| IDs in mono IdTag, sunken background, no wrap | `PO-0001`, `L1`, `LOT-DOUGH-0011` as IdTags | same |
| Normal states neutral (ISA-101), no colour | Planned (dashed border), Running / Completed (sunken chip) neutral | same |
| Numbers mono tabular | "Produzido 40.000 / 40.000", lot balances right-aligned mono | same |
| Table header band in surface-sunken | lots table header sunken | same |
| Validation error in error-text under the field, red border | "Digite um número inteiro de pacotes acima de 0." under quantity, red border, "1.5" kept | same |
| API error banner: stopped family, message, code, Try again | pink banner, "Only a planned order made in the PCP can be cancelled.", `order_not_cancellable`, "Try again" | same |
| Disabled control shows its reason in visible text | finished game: "The level is complete: there are no shifts left to make new orders." over a disabled form | same |
| pt-BR wraps, never truncates | long labels wrap | same |
| Fits the window | no horizontal scroll | same |

### PCP, 390 px (and 375 px), same game, pt-BR

| What DESIGN.md draws | Running screen | Mark |
| --- | --- | --- |
| No horizontal scroll, mobile margins | `scrollWidth` 390 = `clientWidth` 390 (375 = 375); `px-4` | same |
| Top bar on mobile | name + EN/PT-BR on one row, Factory / PCP tabs full width on a second row | same |
| "PCP: abas por linha" | no per-line tabs: form, queue of line 1 and queue of line 2 stacked one below the other (page 3 765 px tall at 375 px) | differs |
| "ordens em cartões" | orders are rows inside one card per line, separated by divider lines, not a card each | differs |
| "lotes em lista" | lots stay a table; the Material column is hidden and "0 de 6.000 kg" wraps onto two lines | differs |
| Primary button orange, full controls 44 px | "Planejar ordem" orange, selects and input 44 px | same |
| Title wraps, not cut | "Planejamento da produção (PCP)" and the clock line wrap | same |

## Findings

No probe confirmed a wrong behavior. The `differs` rows above are the findings:

1. 390 px: no per-line tabs in the PCP; both queues are stacked (DESIGN.md, Layout, "PCP: abas por linha").
2. 390 px: orders are rows in one card per line, not one card per order (DESIGN.md, "ordens em cartões").
3. 390 px: lots are a table with a hidden column, not a list (DESIGN.md, "lotes em lista").

Probes run, all against the throwaway API at 127.0.0.1:8131, scripts and outputs in
`/private/tmp/claude-501/s/631997971002/scratchpad/probes/`; each returned what the plan asks:

| Probe | Input | Returned |
| --- | --- | --- |
| quantity | `0`, `-5`, `1.5`, `2.0`, `1e3`, `2147483648` | `422 invalid_quantity` each |
| quantity type | `"10"`, `true`, `null` | `422 invalid_request` |
| SKU / line | `SKU-XYZ` + `L9`; `SKU-CHOC` + `L9`; `sku-choc` + `l1` | `sku_not_found`; `line_not_found`; `sku_not_found` |
| finished game | quantity `0` on a finished game | `409 game_finished` |
| cancel | level order `PO-0001`; `PO-9999` | `409 order_not_cancellable`; `404 order_not_found` |
| simultaneous orders | 6 parallel `POST /orders` on L2 | `PO-0009`..`PO-0014`, positions 5..10, no duplicate |
| cancel vs shift | 4 games: after shift 4, one player order on L1, cancel and shift 5 sent together | each time the shift made 5 000 and the cancel got `409`; order `completed`, never both |
| lots / FIFO | game with L1 orders through shift 6 | FILM 0039-0043 consumed, 0044 released 2 rolls; DOUGH 0014 `in_use` |

## Notes

- `plan.md` Surface was changed in f644103 (`cancellable`, `unit`, `skus` in the game state, list without `cancelled`, StrictInt|StrictFloat, PCP route) without a recorded approval from João in "Settled mid-build"; AGENTS.md puts Surface changes under "Stop and ask".
- `quantity: 2.0` and `1e3` (whole values sent as JSON floats) get `invalid_quantity`; the plan says "não inteira", which they are not. The web never sends them (JSON.stringify(2) is "2").
- A planned player order in a finished game still shows `Cancel`, and the API cancels it; harmless, not forbidden by criterion 36.
- After a failed cancel (`409`), the stale order keeps its `Planned` chip and `Cancel` until "Try again" reloads the queue.
- The empty state "No orders planned" is unreachable with real data: level orders stay listed as `Completed`, so every line always shows rows.
- The PCP fetch goes through `openapi-fetch`, which keeps its own `fetch`; overriding `window.fetch` in the browser does not stub it, so the load-error banner was not reached here (the cancel-error banner was, with real data).
- Order numbering uses `COUNT(*) + 1` under the game lock; correct because orders are never deleted, only cancelled.
- The PR is not open and the branch is not pushed yet (Done means item 4 and 5 still pending); `.claude/launch.json` is untracked.
- No AI code in the diff (Answers: "por enquanto nao quero nem olhama nem modelo pago").
