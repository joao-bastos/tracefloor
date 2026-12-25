verified_sha: bef5caa773898c48d58d0e021dc169fb2db7b993
fix_pass_sha: d24022db1d1de7b67ce6e5d51085871370efde64

## Verdict

**Changes requested.** O núcleo do simulador (ticks de 15 min, determinismo entre passos de 15m/1h/turno, Sandbox 24h, CRUD de receitas/BOM, operações diárias, T2 Máquina, T4 Rastreio, responsividade 1440/390 px, i18n EN/PT-BR e isolamento do `ai/` S1 congelado) está implementado e navegável, mas 8 probes comportamentais confirmaram bugs concretos — incluindo falha na migration sobre jogos salvos existentes, violação da invariante de estoque de `FILM`, sobreposição em `mes.downtime_events` ao pausar/manter durante uma parada ativa, quebra da precedência de tick, BOM de `FILM > 1` ignorada, selo falso `"Tuned until shift 0"` em toda estação na T2, manutenção sem efeito fora do sandbox e `500 internal_error` em overflow numérico.

**Ambiente e dados usados na revisão:**
- O Postgres local (`127.0.0.1:54422/postgres`) ainda estava sem as migrations `20261225*` aplicadas e com zero jogos salvos; nenhuma alteração foi feita nele. Todos os probes e a execução do app na porta `8124` rodaram em cópias descartáveis do banco (`tests/database.py`), removidas ao final.
- `.specs/features/mes-simulator/captures/` não existe nesta feature (sem capturas de design vinculantes para tabela de inventário). Todas as 5 telas (T0, T1, PCP, T2 e T4) foram exercitadas em Chromium via Playwright (o Chrome local não tinha remote debugging ativo) em `1440×900` e `390×844` em `en` e `pt-BR`, com zero `pageerror` e `scrollWidth === innerWidth` em todas as telas.
- Scripts de probe mantidos em `/Users/joaobastos/.gemini/antigravity/brain/15bd0429-7b88-49d4-94d4-6f62533b8002/scratch/review-probes/run_probes.py` e `inspect_ui.mjs`.

## Findings

1. **Migration `20261225000000_mes_continuous.sql` falha em qualquer banco com jogos salvos existentes (`Must never` #6, D5, critério 15)**
   - `supabase/migrations/20261225000000_mes_continuous.sql:42-44` adiciona `live_status text NOT NULL DEFAULT 'ok' CHECK (live_status IN ('running', 'stopped', 'setup', 'paused', 'starved', 'maintenance', 'idle'))`. Como `'ok'` não pertence ao `CHECK`, aplicar a migration em um banco que já tenha ao menos 1 linha em `mes.station_metrics` aborta com `CheckViolation`.
   - **Probe (`run_probes.py#probe_1_migration_on_existing_saved_game`):**
     - *Input:* banco descartável com `20261215000000_base.sql` + `20261221000000_ai_triage.sql` e 1 jogo salvo (`aabbccddeeff`) com 1 linha em `mes.station_metrics` (`status='ok'`); execução de `20261225000000_mes_continuous.sql`.
     - *Output:* `psycopg.errors.CheckViolation: check constraint "station_metrics_live_status_check" of relation "station_metrics" is violated by some row`.

2. **Invariante de estoque de `FILM` (`quantity - remaining == SUM(material_consumption.quantity)`) violada em montagem sem produção e em troca A → B → A no mesmo turno (`Must never` #4, critério 24, D7/D8)**
   - (a) Em `sim/engine.py:550-555`, `_mount_film` desconta `1` rolo de `mes.material_lots.remaining` antes de verificar `setup` ou saldo de `DOUGH`/`FILL`/`BOX`. Quando `auto_replenish = false` e falta `DOUGH`/`FILL`/`BOX` (ou a linha só executa `setup` e o lote é segregado/trocado com `0` pacotes produzidos), `_ensure_film_consumption_row` nunca roda e o rolo some do estoque sem consumo correspondente.
   - **Probe (`run_probes.py#probe_2a_film_invariant_when_starved_on_dough`):**
     - *Input:* jogo `sandbox` (`seed=1`), `PATCH /settings {auto_replenish: false}`, segregação de todos os lotes de `DOUGH`, `POST /ticks {steps: 1}`.
     - *Output:* `LOT-FILM-0039` ficou com `quantity=2.0000`, `remaining=0.0000` (`quantity - remaining = 2.0000`), enquanto `SUM(material_consumption.quantity) = 0` (`diff = 2.0000`).
   - (b) Em `sim/engine.py:988-1024`, `_rebalance_film_consumption` sempre distribui `Decimal("1.0000")` fixo sobre todas as linhas de `(shift_id, line_id, film_lot_id)`. Se o operador trocar `LOT-FILM-0039 → LOT-FILM-0040 → LOT-FILM-0039` na mesma linha e turno (montando os 2 rolos do mesmo lote naquela linha), `remaining` cai em `2`, mas a soma em `mes.material_consumption` é sobrescrita para `1.0000`.
   - **Probe (`run_probes.py#probe_2b_film_invariant_when_swapped_back_same_shift`):**
     - *Input:* jogo `sandbox` (`seed=2`), `L2` alocado em `LOT-FILM-0041`, `L1` avança 1 tick com `LOT-FILM-0039`, troca `L1` para `LOT-FILM-0040` (+1 tick), troca `L1` de volta para `LOT-FILM-0039` (+1 tick).
     - *Output:* `LOT-FILM-0039` com `quantity=2.0000`, `remaining=0.0000` (`quantity - remaining = 2.0000`), `SUM(material_consumption.quantity) = 1.0000` (`diff = 1.0000`).

3. **Sobreposição de eventos em `mes.downtime_events` quando pausa da linha ou manutenção interrompe um `active_stop` (`Must never` #6, critérios 8, 26, 28, D7)**
   - Em `sim/engine.py:499-547`, pausar a linha (ou executar `maintenance`) durante um tick com `active_stop_remaining_min > 0` preserva `active_stop_event_id` em `mes.lines`. Ao retomar no tick seguinte, `sim/engine.py:623-624` chama `_extend_stop(active_event_id, take)` e soma os minutos restantes ao evento anterior à pausa, fazendo o intervalo `[start_minute, start_minute + minutes)` invadir o evento `operator_pause` / `planned_maintenance`.
   - **Probe (`run_probes.py#probe_3_overlapping_downtime_when_pause_or_maint_interrupts_active_stop`):**
     - *Input:* `film_lot_defect` (`seed=42`), turnos 1–3 completos, 4 ticks em `D002-T1` (obtendo `L1` com `active_stop=('DT-0024', 5)`), `PATCH /lines/L1 {paused: true}`, +1 tick, `PATCH /lines/L1 {paused: false}`, +1 tick.
     - *Output:* `DT-0024` (`L1-FLOW`, `unplanned`, `jam_seal`, `start_minute=47`, `minutes=18`, intervalo `[47, 65)`) sobrepõe `DT-0026` (`L1-FORM`, `planned`, `operator_pause`, `start_minute=60`, `minutes=15`, intervalo `[60, 75)`).

4. **Precedência estrita `paused > maintenance > active_stop > setup > produção/falta` quebrada quando falta `FILM` durante `active_stop` (`Must never` #6, critérios 8, 23)**
   - Em `sim/engine.py:550-579`, `_mount_film` e o retorno antecipado por `material_shortage` de `FILM` executam antes do bloco de continuação de `active_stop` (`sim/engine.py:615`) e `setup` (`sim/engine.py:643`). Se `mounted_film_lot_id` estiver vazio (após segregação ou virada de turno) e não houver `FILM` com `auto_replenish = false`, o motor grava `material_shortage` em vez de concluir o `active_stop` primeiro.
   - **Probe (`run_probes.py#probe_4_precedence_active_stop_vs_film_shortage`):**
     - *Input:* `film_lot_defect` (`seed=42`), tick 4 de `D002-T1` com `L1` em `active_stop=('DT-0024', 5)`, segregação de todos os lotes de `FILM` disponíveis, `POST /ticks {steps: 1}`.
     - *Output:* `L1` gravou `DT-0026` (`L1-FORM`, `material_shortage`, `start_minute=60`, `minutes=15`) e manteve `active_stop=('DT-0024', 5)` congelado sem consumir seu tempo restante.

5. **Quantidade de `FILM` na BOM (`> 1` rolo/turno) é aceita no CRUD de receitas mas ignorada pelo motor (D6, critérios 14, 16)**
   - `sim/recipes.py:289-292` e o `CHECK` de `mes.sku_bom` permitem configurar `FILM` inteiro `>= 1` (ex.: `2` rolos/turno), mas `_mount_film` (`sim/engine.py:948-951`) e `_rebalance_film_consumption` (`sim/engine.py:1016`) usam `Decimal("1")` fixo sem consultar `mes.sku_bom`.
   - **Probe (`run_probes.py#probe_2c_film_bom_quantity_gt_1_ignored`):**
     - *Input:* `sandbox` (`seed=3`), `PATCH /skus/SKU-CHOC` com `FILM quantity=2`, `L2` pausada, `POST /shifts`.
     - *Output:* consumo total de `FILM` pela `L1` no turno foi `1.0` rolo em vez de `2.0`.

6. **T2 Máquina exibe o selo incorreto `"Tuned until shift 0"` / `"Ajustada até o turno 0"` em toda estação sem manutenção (critérios 28, 33, D7)**
   - `mes.stations.tuned_until_shift` tem `DEFAULT 0 NOT NULL` (`api/models.py:221` expõe `int`, nunca `null`). `web/src/pages/StationDetail.tsx:138` testa `detail.tuned_until_shift !== null`, renderizando `"Tuned until shift 0"` / `"Ajustada até o turno 0"` em todas as estações (inclusive em jogos novos antes do 1º tick e mesmo depois que o turno atual já ultrapassou `tuned_until_shift`).
   - **Probe (`run_probes.py#probe_5_tuned_until_shift_on_fresh_game` + `inspect_ui.mjs`):**
     - *Input:* jogo novo `sandbox` (`seed=42`), `GET /api/games/{id}/stations/L1-FORM` e navegação para `/games/{id}/stations/L1-FORM`.
     - *Output:* API retornou `tuned_until_shift=0` (`int`); a tela T2 renderizou no cabeçalho `L1-FORM | L1 | Not started | Tuned until shift 0`.

7. **Manutenção concluída (`tuned_until_shift`) não reduz paradas aleatórias em fases (`mode = 'level'`) (critério 28, D7)**
   - Em `sim/engine.py:1180-1220`, `tuned` só reduz a probabilidade de paradas dentro de `if is_sandbox:`. No ramo `else:` (fases plantadas como `film_lot_defect`), as paradas aleatórias menores (`feed_gap`, `film_splice`, `case_misfeed`) nunca verificam `tuned`, fazendo a manutenção não ter efeito nos 2 turnos seguintes fora do sandbox.
   - **Probe (`run_probes.py#probe_6_maintenance_effect_in_level_mode`):**
     - *Input:* 20 pares de jogos `film_lot_defect` (`seed=0..19`), agendando 15 min de manutenção em `L1-FORM` no turno 1 apenas no segundo jogo de cada par, e contando paradas não planejadas em `L1-FORM` no turno 2.
     - *Output:* `baseline=15`, `tuned=15` (redução zero).

8. **Quantidades numéricas acima da precisão de `numeric(12, 4)` / `numeric(12, 6)` derrubam a API com `500 internal_error` em vez de `422` (critérios 14, 19)**
   - `sim/operations.py:89-97` (`receive_lot`) e `sim/recipes.py:284-296` (`_validate_bom`) aceitam números positivos sem limite superior, estourando `numeric(12, 4)` (`>= 10^8`) e `numeric(12, 6)` (`>= 10^6`) no Postgres.
   - **Probe (`run_probes.py#probe_7_numeric_overflow_returns_500`):**
     - *Input:* `POST /lots {material: "DOUGH", quantity: 100000000}` e `POST /skus` com item `DOUGH quantity=1000000`.
     - *Output:* ambos retornaram HTTP `500` com `{"error": {"code": "internal_error", ...}}` (`psycopg.errors.NumericValueOutOfRange`) em vez de `422 invalid_quantity` / `422 invalid_bom`.

## Notes

- `web/src/pages/Factory.tsx:117` não inclui `pauseLine.error` na variável `error`, portanto falhas de API ao clicar em `Pause line` / `Resume line` na T1 não exibem `ErrorBanner`.
- `web/src/pages/Factory.tsx:75-83` faz o botão `Try again` chamar `api.runShift` mesmo quando o erro original ocorreu em `POST /ticks` (`+15m`, `+1h` ou `Play`).
- `web/src/pages/Factory.tsx:178` pinta o botão ativo do seletor `1x`/`5x` com `bg-action-primary` (laranja), o que contraria `web/DESIGN.md` ("Não faça: laranja fora do botão primário"); além disso, `1x`/`5x` não ficam `aria-disabled` quando `game.status === 'finished'`.
- `web/src/pages/StationDetail.tsx:123-125` mostra o status acumulado da estação na T2 como chip neutro sem ícone nem cores ISA-101 (`alert`/`stopped`), divergindo do `StatusBadge` de `web/DESIGN.md`.
- `web/src/components/StationBox.tsx:67` usa a classe `hover:shadow-card` (não definida em `web/src/styles/theme.css`) e `focus-visible:outline-outline` em vez de `focus-ring`.
- `web/src/pages/Entry.tsx:23` descarta silenciosamente sementes inválidas (ex.: número negativo) no cartão do Sandbox e cria o jogo com semente padrão `42` sem feedback ao usuário.
- `sim/engine.py:643-656` continua um `setup_remaining_min > 0` até o fim para `setup_target_sku_id` mesmo se a ordem que motivou a troca tiver sido cancelada ou reordenada atrás de uma ordem com o mesmo SKU de `last_sku_id`.
- `mes.line_lot_allocations` não é limpa quando um lote alocado zera (`consumed`), deixando o badge `L1`/`L2` visível ao lado de lotes consumidos no PCP enquanto o motor já usa FIFO.
- `web/src/components/LotsSection.tsx:225-230` calcula no front-end quais lotes podem ser alocados (`status` + `remaining > 0`) em vez de receber um booleano calculado em `sim/` (AD-019).
