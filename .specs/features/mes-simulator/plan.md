# Simulador MES completo (modo simples)

**Approved**: 2026-12-25 - user: "Ok USA o goal merge feito"
**Settled mid-build:** none
**Review**: sent at bef5caa
**Fix pass**: done - corrigidos todos os 8 findings da revisão: (1) default `running` em `mes.station_metrics.live_status` na migration `20261225000000_mes_continuous.sql` para preservar jogos salvos; (2) montagem de `FILM` sob demanda após validar produção (`good > 0`) e rebalanceamento usando o total real consumido para manter `quantity - remaining == SUM(material_consumption.quantity)` em falta de massa e troca A→B→A; (3) desacoplamento de `active_stop_event_id` em pausa/manutenção eliminando sobreposição em `mes.downtime_events`; (4) `active_stop` e `setup` executados antes da verificação de falta de `FILM`; (5) leitura da quantidade de `FILM` (`>= 1` rolos/turno) na BOM; (6) `tuned_until_shift` anulável em `StationDetailOut` eliminando selo falso `"Tuned until shift 0"`; (7) aplicação do efeito `tuned_until_shift` em `mode = 'level'` sem mascarar `jam_seal`; (8) limites superiores de precisão numérica devolvendo `422` em vez de `500` em `receive_lot` e `_validate_bom` + testes de regressão em `tests/test_review_fixes.py` e conceitos #13–#14 em `docs/conceitos.md`
**Break the plan:** round 1 - critical: 3, high: 4 - (C1) lote FILM de 2 rolos virava `consumed` no tick 1 e impedia segregação no meio do turno além de omitir 2ª ordem no rastreio: lote montado em linha permanece `in_use` até desmontar no fim do turno/troca/segregação, segregação desmonta o rolo ativo e `material_consumption` rebalanceia o rolo entre todas as ordens do turno (Landing door 3, critérios 20, 21, 24, 25); (C2) falta parcial de estoque (`0 < remaining < needed`) com `auto_replenish = false` lançava `RuntimeError` ou encalhava saldo: produção parcial proporcional ao estoque disponível e `material_shortage` no restante do tick (Must never, critério 23); (C3) estado entre ticks na API stateless (Vercel/Postgres): adicionadas colunas persistidas em `mes.lines` (`active_stop_*`, `setup_remaining_min`, `setup_target_sku_id`, `mounted_film_lot_id`, `mounted_film_shift_id`) e `mes.shift_metrics.ideal_run_time` (Landing doors 1, 2, 3, 4, Changes underneath); (H4) `setup_minutes: 15` comprimia a margem do turno 4 em `film_lot_defect` e `test_what_cannot_be_cancelled`: SKUs prontos usam `setup_minutes: 10` e transições de ordem/setup continuam dentro do mesmo tick sem tempo morto (critérios 3, 13, 16); (H5) manutenção simultânea em duas estações da linha e precedência indefinida geravam paradas sobrepostas: exclusividade de manutenção por linha (`409 maintenance_already_active`) e precedência estrita `idle/paused > maintenance > active_stop > setup > produção/falta` com cursor monotônico no tick (Must never, critérios 8, 26, 28); (H6) `mes.sku_bom` aceitava unidade/base incompatível com o material: `CHECK` no Postgres e validação em `sim/recipes.py` travam `unit` e `basis` por material e `FILM` inteiro `>= 1` (Landing door 2, critérios 14, 15); (H7) `Play` infinito no sandbox podia drenar cota serverless/Postgres e crescer payloads sem limite: auto-pausa em `visibilitychange` (aba oculta) e após 96 ticks automáticos (24h), além de teto de 50 registros históricos em `orders`/`lots`/`open_incidents` (Must never, critérios 12, 30)

## Problem

Hoje o TraceFloor roda apenas em saltos fechados de um turno inteiro (`480 min` de uma vez), só tem o cenário fixo `film_lot_defect`, fixa receita e velocidade em constantes de código (`PACKS_PER_MINUTE = 100`, `USE_PER_PACK`), só permite criar/cancelar ordens sem mexer em lotes, linha ou máquina, e não oferece visão de detalhe por máquina (T2) nem rastreio de lote (T4). Quem paga é o João: antes de aplicar conceitos de IA (tool use, guardrails, evals) sobre o sistema, ele precisa ter o contexto de MES funcionando de verdade e jogável no dia a dia de fábrica — caso contrário fica mais difícil entender e validar o que o agente de IA está investigando. Não há evidência medida; a fonte é o relato direto do João.

Quando isto entrar: o João abre o app (em uma fase com cenário plantado ou no novo **Modo Sandbox 24h**), acompanha o relógio simulado contínuo em passos de 15 minutos (`Play/Pause`, `1x/5x`, `+15m`, `+1h`, `Finalizar turno`, com `T1/T2/T3` virando automaticamente) vendo o status ao vivo e o acumulado do turno em cada máquina, cadastra e edita produtos/receitas (BOM de `DOUGH/FILL/FILM/BOX`, velocidade ideal e tempo de setup), executa as operações diárias na linha (alocar/trocar/segregar lote, receber lote e alternar reposição automática, pausar/retomar linha, reordenar ordens com setup, manutenção/ajuste de máquina e apontamento/classificação de paradas) e navega pela T2 Máquina e pela T4 Rastreio de lote — tudo no modo simples, preservando integralmente o cenário `film_lot_defect` e o `ai/` S1 congelado na `main`.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| quebrar o módulo `ai/` S1 congelado na `main` ou expor `app.games` ao papel `mes_reader` | todas as colunas novas em `mes.*` são aditivas (nenhuma coluna lida por `ai/tools.py` ou `ai/ids.py` muda de nome ou tipo); novas tabelas em `mes` recebem `GRANT SELECT ... TO mes_reader` explícito; SKUs e lotes criados seguem os formatos de `ai/ids.py` (`SKU-[A-Z0-9]+`, `LOT-[A-Z]+-\d{4}`); `tests/test_triage.py` roda intacto no `make verify` | 10, 17, 25 |
| quebrar o determinismo do simulador ou divergir entre avançar em passos de 15 min e avançar o turno inteiro | o motor executa uma única função pura de tick de 15 min semeada por `SHA-256` de `(level_id, seed, shift_number, line_id, tick)` (nunca `hash()`, relógio de parede ou `random` global); `POST /shifts` executa exatamente os ticks restantes do turno pelo mesmo motor; teste entre processos compara jogos em passos de 15 min, 1h e turno inteiro | 4, 7, 8, 9 |
| corromper estado por concorrência (Play + ação manual simultânea, dois ticks juntos, troca/segregação de lote durante tick, reordenação simultânea) | toda mutação (`ticks`, `shifts`, `orders`, `skus`, `lots`, `lines`, `stations`, `downtime`, `settings`) trava `app.games` com `SELECT ... FOR UPDATE` (`store.write`) antes de ler ou gravar; o `Play` no front encadeia chamadas sequenciais e nunca dispara duas ao mesmo tempo | 5, 12, 27 |
| violar a invariante de estoque (`quantity - remaining == SUM(material_consumption.quantity)`) ou derrubar o servidor quando falta material (`RuntimeError`), inclusive em saldo parcial (`0 < remaining < needed`) | cada consumo atualiza `mes.material_lots.remaining` (`CHECK (remaining BETWEEN 0 AND quantity)`) e `mes.material_consumption` na mesma transação; com `auto_replenish = false`, o motor produz apenas os pacotes suportados pelo saldo disponível (produção parcial no tick) e registra parada `unplanned` (`material_shortage`) + `live_status = 'starved'` para o restante do tick em vez de lançar exceção | 22, 23, 24 |
| alterar histórico de turnos já rodados ao editar receita, reordenar fila, pausar linha, trocar/segregar lote ou apontar parada | edições de SKU/BOM, alocações, pausa e reordenação só valem para ticks futuros; `mes.shift_metrics.ideal_run_time` acumula o tempo ideal já rodado (imune a edições posteriores de `ideal_rate_ppm`); apontamento de parada grava apenas `operator_reason`/`operator_note` sem sobrescrever `symptom` nem `class` da telemetria; ordens `running`/`completed`/`cancelled` e ordens `origin = 'level'` nunca são reordenadas nem canceladas | 15, 16, 20, 27, 29 |
| perder jogos salvos do João ao aplicar migrations ou criar paradas sobrepostas que quebrem os testes de `film_lot_defect` | migrations novas são estritamente aditivas com `DEFAULT` seguro e backfill de `mes.sku_bom` e `mes.shift_metrics.ideal_run_time` para jogos existentes (sem `supabase db reset`); manutenção é exclusiva por linha e cada tick usa cursor monotônico com precedência estrita (`paused > maintenance > active_stop > setup > produção/falta`), gerando no máximo um evento por intervalo dentro de `[0, 480]` sem sobreposição; `jam_seal` em `film_lot_defect` continua restrito a linhas que consomem `LOT-FILM-0042` | 3, 6, 8, 15, 16, 28 |
| mascarar a causa plantada `LOT-FILM-0042` via manutenção de máquina | a ação de manutenção/ajuste reduz apenas a probabilidade de falhas aleatórias mecânicas da estação (`tuned_until_shift`), nunca suprime `jam_seal` causado por lote de filme defeituoso montado na linha | 28 |
| esgotar cota serverless/Postgres ou crescer payloads sem limite por deixar uma aba do Sandbox em `Play` indefinidamente | o `Play` pausa automaticamente ao ocultar a aba (`visibilitychange`) e após 96 ticks automáticos consecutivos (24h simuladas sem interação); listagens históricas (`orders` concluídas, `lots` consumidos e `open_incidents`) aplicam teto de 50 itens mais recentes mantendo 100% dos registros ativos visíveis | 12, 30 |

## External behavior

None - nada fora da máquina é chamado: o simulador MES roda 100% local contra o Postgres do TraceFloor, sem chamadas de LLM nem serviços externos (`ai/` permanece congelado nesta feature).

## Shape

Reaproveita o schema `app`/`mes`, o padrão `store.write(game_id)` com `FOR UPDATE`, o contrato OpenAPI → `web/src/api/schema.ts` (AD-010), as regras puras de OEE/status em `sim/rules.py` (AD-016), o padrão de capacidades calculadas em `sim/` (AD-019) e os tokens ISA-101 de `web/DESIGN.md`. Todas as regras de simulação de ticks, consumo por receita/BOM, setup, falta de material, sandbox, ações operacionais e consultas de rastreio rodam em `sim/` (cobertas por `pytest`); `api/` apenas traduz HTTP/Pydantic e `web/` apenas apresenta e traduz em `en` e `pt-BR`.

1. `POST /api/games` (com `level_id: "sandbox"` ou fase plantada), `POST /api/games/{id}/ticks`, `POST /api/games/{id}/shifts` → `api/main.py` (exists) → `sim/store.py` (exists) / `sim/engine.py` (exists) — inicializa jogo (nível ou sandbox 24h) com receitas/BOM (door 2) e avança 1..32 ticks de 15 min (door 1), recalculando `shift_metrics`, `station_metrics` (status acumulado AD-016 + `live_status`), `downtime_events`, `material_consumption` e `incidents` ao fechar cada turno de 480 min
2. `GET/POST/PATCH /api/games/{id}/skus` → `api/main.py` (exists) → `sim/recipes.py` (new) — valida e persiste SKUs (`^SKU-[A-Z0-9]{2,12}$`), velocidade ideal, tempo de setup e BOM (`DOUGH`, `FILL`, `FILM`, `BOX`) em `mes.skus` e `mes.sku_bom` (door 2)
3. `POST /lots`, `POST /lots/{lot}/segregate`, `PUT /lines/{line}/lots/{material}`, `PATCH /settings`, `PATCH /lines/{line}`, `PUT /lines/{line}/orders/reorder`, `POST /stations/{station}/maintenance`, `PATCH /downtime/{event}` → `api/main.py` (exists) → `sim/operations.py` (new) / `sim/pcp.py` (exists) — executa ações diárias de chão de fábrica sob trava `FOR UPDATE`, persistindo alocações (door 3), estado operacional e apontamentos de parada (door 4)
4. `GET /api/games/{id}/stations/{station}`, `GET /api/games/{id}/lots/{lot}/trace` → `api/main.py` (exists) → `sim/queries.py` (new) — lê snapshot consistente (`REPEATABLE READ, READ ONLY`) com detalhe da máquina (T2) e genealogia completa do lote (T4)
5. out: modelos Pydantic em `api/models.py` (exists) → cliente gerado em `web/src/api/schema.ts` (exists) → `web/` (exists: T0 Entrada, T1 Fábrica com relógio contínuo, PCP com Receitas/Lotes/Fila; new: T2 Máquina e T4 Rastreio de lote no modo simples)

```mermaid
flowchart LR
    W["web (exists: T0, T1, PCP; new: T2, T4)"] -->|1. /games, /ticks, /shifts| API["api/main.py (exists)"]
    W -->|2. /skus| API
    W -->|3. /lots, /lines, /stations, /downtime, /settings| API
    W -->|4. /stations/id, /lots/id/trace| API
    API --> ENG["sim/engine.py (exists - door 1)"]
    API --> STO["sim/store.py (exists)"]
    API --> REC["sim/recipes.py (new - door 2)"]
    API --> OPS["sim/operations.py (new - door 3, door 4)"]
    API --> PCP["sim/pcp.py (exists)"]
    API --> QRY["sim/queries.py (new)"]
    ENG --> DB[("Postgres app + mes (exists - doors 1..4)")]
    STO --> DB
    REC --> DB
    OPS --> DB
    PCP --> DB
    QRY --> DB
    API -->|5. api/models.py -> web/src/api/schema.ts (exists)| W
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | `turno` deixa de ser atômico e passa a avançar em 32 ticks de 15 min (`in_progress` → `completed`); `estação` passa a carregar dois status: `status` (acumulado do turno pelos limiares AD-016) e `live_status` (estado no tick atual); `material_lots.status` ganha `'segregated'`; `downtime_events` ganha classificação do operador (`operator_reason`, `operator_note`) sem alterar `symptom`/`class`; `app.games` ganha `mode` (`level` ou `sandbox`), `shift_count` anulável e `auto_replenish` — quem ramifica hoje: `sim/rules.py`, `sim/engine.py`, `sim/store.py`, `web/src/components/StationBox.tsx`, `web/src/pages/Factory.tsx`, `web/src/pages/Pcp.tsx` |
| stored data | novas migrations aditivas em `supabase/migrations/` (nunca editar as já na `main`): novas colunas com `DEFAULT` seguro em `app.games` (`mode`, `shift_count` anulável, `auto_replenish`), `mes.shifts` (`elapsed_minutes`, `status`), `mes.lines` (`paused`, `last_sku_id`, `setup_remaining_min`, `setup_target_sku_id`, `mounted_film_lot_id`, `mounted_film_shift_id`, `active_stop_station_id`, `active_stop_event_id`, `active_stop_class`, `active_stop_symptom`, `active_stop_remaining_min`), `mes.stations` (`maintenance_remaining_min`, `tuned_until_shift`), `mes.skus` (`name`, `origin`, `ideal_rate_ppm`, `setup_minutes`), `mes.downtime_events` (`operator_reason`, `operator_note`, `classified_at_shift`), `mes.shift_metrics` (`ideal_run_time`) e `mes.station_metrics` (`live_status`); atualização de `CHECK` em `app.games.shifts_run` e `mes.material_lots.status`; novas tabelas `mes.sku_bom` (com `CHECK` travando `unit` e `basis` por material) e `mes.line_lot_allocations` com `GRANT SELECT TO mes_reader`; backfill de `mes.sku_bom`, `mes.shifts.elapsed_minutes = 480` e `mes.shift_metrics.ideal_run_time = total_count / 100.0` para jogos já salvos |
| readers | `web/` (T0, T1, PCP, T2, T4) passa a ler os novos campos e rotas via OpenAPI gerado; `ai/tools.py` e `ai/ids.py` (congelados na `main`) continuam lendo as mesmas tabelas e colunas de `mes.*` sem quebra (critérios 10, 17, 25) |
| shared code | `sim/engine.py#run_shift` passa a delegar para o motor de ticks de 15 min (completando o turno atual) — callers (`grep -rn "run_shift"`): `api/main.py`, `tests/test_engine.py`, `tests/test_pcp.py`, `tests/test_triage.py`, `tests/demo_triage.py` (critérios 3, 4, 10); `sim/store.py#read_state` e `GameStore.create` passam a incluir relógio/live_status/sandbox/receitas — callers (`grep -rn "read_state"` e `grep -rn "GameStore"`): `sim/engine.py`, `api/main.py`, `ai/tools.py`, `ai/triage.py`, `tests/conftest.py`, `tests/test_engine.py`, `tests/test_triage.py`, `tests/demo_triage.py` (critérios 1, 2, 10); `sim/rules.py#calculate_oee` e `station_status` mantêm assinatura compatível e ganham função pura de `live_status` — callers (`grep -rn "station_status"` e `grep -rn "calculate_oee"`): `sim/engine.py`, `tests/test_rules.py` (critérios 6, 7); `sim/pcp.py#list_orders`, `list_lots` ganham `reorderable` e `segregable` (AD-019) — callers (`grep -rn "list_orders"` e `grep -rn "list_lots"`): `api/main.py`, `tests/test_pcp.py` (critérios 25, 27); `web/src/components/TopBar.tsx`, `StationBox.tsx`, `LineCard.tsx` passam a suportar navegação para T2 e exibição de `live_status` (critérios 12, 33) |

```mermaid
erDiagram
    games ||--|{ lines : "tem"
    games ||--|{ skus : "define"
    skus ||--|{ sku_bom : "receita (4 materiais)"
    lines ||--|{ stations : "tem 3"
    lines ||--o{ production_orders : "fila"
    skus ||--o{ production_orders : "produz"
    lines ||--o{ line_lot_allocations : "aloca lote por material"
    material_lots ||--o{ line_lot_allocations : "alocado em"
    shifts ||--|{ shift_metrics : "por linha"
    lines ||--o{ shift_metrics : ""
    shifts ||--|{ station_metrics : "por estação"
    stations ||--o{ station_metrics : ""
    shifts ||--o{ downtime_events : "durante"
    stations ||--o{ downtime_events : "para"
    shifts ||--o{ material_consumption : "no turno"
    lines ||--o{ material_consumption : ""
    production_orders ||--o{ material_consumption : "consome"
    material_lots ||--o{ material_consumption : "consumido em"
    shifts ||--o{ incidents : "abre"
    incidents ||--|{ incident_stations : "envolve"
    stations ||--o{ incident_stations : ""
```

New: `mes.sku_bom` (BOM por SKU e material, ligada a `mes.skus`) e `mes.line_lot_allocations` (alocação manual por linha e material, ligada a `mes.lines` e `mes.material_lots`). One-way constraints: `(game_id, sku_id, material)` PK em `mes.sku_bom` (door 2), `(game_id, line_id, material)` PK em `mes.line_lot_allocations` (door 3), `game_id` em todas as chaves primárias e estrangeiras (AD-013), `GRANT SELECT TO mes_reader` em todas as tabelas `mes.*` (AD-024).

```mermaid
stateDiagram-v2
    state "Turno (mes.shifts)" as S {
        [*] --> in_progress : 1o tick (+15m / +1h / Play)
        in_progress --> in_progress : tick (+15m) com elapsed < 480
        in_progress --> completed : elapsed == 480 (abre incidente se AD-016)
    }
    state "Lote (mes.material_lots)" as L {
        [*] --> released : criação do jogo / Receber lote / auto_replenish
        released --> in_use : 1o consumo ou rolo FILM montado em linha
        released --> consumed : consumo zera remaining (e nenhum rolo montado)
        in_use --> consumed : remaining == 0 e nenhuma linha com o lote montado
        released --> segregated : POST /lots/{id}/segregate
        in_use --> segregated : POST /lots/{id}/segregate (desaloca e desmonta da linha)
    }
    state "Estação ao vivo (live_status)" as ST {
        [*] --> idle : sem ordem na fila
        idle --> setup : nova ordem com SKU != last_sku_id
        idle --> running : nova ordem com mesmo SKU ou 1a ordem
        setup --> running : setup_minutes zerado
        running --> stopped : parada unplanned no tick
        running --> maintenance : manutenção agendada na estação
        running --> paused : operador pausa a linha
        running --> starved : estoque 0 e auto_replenish = false
        stopped --> running : parada encerra no tick seguinte
        maintenance --> running : maintenance_remaining_min == 0
        paused --> running : operador retoma a linha
        starved --> running : lote recebido ou auto_replenish = true
    }
```

## Surface

Todas as rotas existentes da feature `base` e de `ai/` S1 são mantidas. Abaixo estão as rotas novas e as rotas existentes cujo contrato muda:

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `POST /api/games` | `{level_id, seed?}` (`level_id` agora aceita `"sandbox"` além das fases liberadas) | `GameOut` (agora inclui `mode`, `shift_count` int ou null, `shift_minute`, `clock_time`, `shift_in_progress`, `auto_replenish`, `lines[].paused`, `lines[].stations[].live_status`) | `201`, `422 level_not_found`, `422 level_not_available`, `422 invalid_request` | anyone (app local, sem login) |
| `GET /api/games/{game_id}` | — | `GameOut` atualizado | `200`, `404 game_not_found` | anyone |
| `POST /api/games/{game_id}/ticks` | `{steps?}` (`StrictInt` `1..32`, padrão `1` = 15 min) | `GameOut` após avançar `steps` ticks | `200`, `404 game_not_found`, `409 game_finished`, `422 invalid_steps`, `422 invalid_request` | anyone |
| `POST /api/games/{game_id}/shifts` | — | `GameOut` após concluir o turno atual (ou rodar 1 turno cheio se no minuto 0) | `200`, `404 game_not_found`, `409 game_finished` | anyone |
| `PATCH /api/games/{game_id}/settings` | `{auto_replenish}` (`bool`) | `GameOut` atualizado | `200`, `404 game_not_found`, `409 game_finished`, `422 invalid_request` | anyone |
| `GET /api/games/{game_id}/skus` | — | `[{sku_id, name, origin, ideal_rate_ppm, setup_minutes, bom: [{material, quantity, unit, basis}]}]` | `200`, `404 game_not_found` | anyone |
| `POST /api/games/{game_id}/skus` | `{sku_id, name, ideal_rate_ppm, setup_minutes, bom}` | `SkuOut` criado | `201`, `404 game_not_found`, `409 game_finished`, `409 sku_already_exists`, `422 invalid_sku`, `422 invalid_bom` | anyone |
| `PATCH /api/games/{game_id}/skus/{sku_id}` | `{name?, ideal_rate_ppm?, setup_minutes?, bom?}` | `SkuOut` atualizado | `200`, `404 game_not_found`, `404 sku_not_found`, `409 game_finished`, `422 invalid_sku`, `422 invalid_bom` | anyone |
| `GET /api/games/{game_id}/orders` | — | `[OrderOut]` (ganha `reorderable: bool`, AD-019) | `200`, `404 game_not_found` | anyone |
| `PUT /api/games/{game_id}/lines/{line_id}/orders/reorder` | `{order_ids: list[str]}` (ordem desejada das ordens `planned` da linha) | `[OrderOut]` da linha na nova ordem | `200`, `404 game_not_found`, `409 game_finished`, `409 order_not_reorderable`, `422 line_not_found`, `422 invalid_reorder` | anyone |
| `GET /api/games/{game_id}/lots` | — | `[LotOut]` (status inclui `'segregated'`; ganha `segregable: bool` e `allocated_lines: list[str]`) | `200`, `404 game_not_found` | anyone |
| `POST /api/games/{game_id}/lots` | `{material, quantity?}` (`DOUGH`, `FILL`, `FILM` ou `BOX`; `quantity` padrão por material se omitido) | `LotOut` recebido | `201`, `404 game_not_found`, `409 game_finished`, `422 invalid_material`, `422 invalid_quantity` | anyone |
| `POST /api/games/{game_id}/lots/{lot_id}/segregate` | — | `LotOut` segregado | `200`, `404 game_not_found`, `404 lot_not_found`, `409 game_finished`, `409 lot_not_segregable` | anyone |
| `PUT /api/games/{game_id}/lines/{line_id}/lots/{material}` | `{lot_id}` (`str` ou `null`; `null` volta para FIFO) | `{line_id, material, lot_id}` | `200`, `404 game_not_found`, `404 lot_not_found`, `409 game_finished`, `409 lot_not_available`, `422 line_not_found`, `422 invalid_material`, `422 material_mismatch` | anyone |
| `PATCH /api/games/{game_id}/lines/{line_id}` | `{paused: bool}` | `GameOut` atualizado | `200`, `404 game_not_found`, `409 game_finished`, `422 line_not_found`, `422 invalid_request` | anyone |
| `POST /api/games/{game_id}/stations/{station_id}/maintenance` | `{duration_minutes}` (`15`, `30`, `45` ou `60`) | `GameOut` atualizado | `200`, `404 game_not_found`, `404 station_not_found`, `409 game_finished`, `409 maintenance_already_active`, `422 invalid_duration` | anyone |
| `PATCH /api/games/{game_id}/downtime/{event_id}` | `{operator_reason, operator_note?}` | `DowntimeEventOut` atualizado | `200`, `404 game_not_found`, `404 downtime_not_found`, `422 invalid_reason`, `422 invalid_note` | anyone |
| `GET /api/games/{game_id}/stations/{station_id}` | — | `StationDetailOut` (metadados, `status`, `live_status`, OEE/A×P×Q da linha, ordem ativa, lotes em uso/alocados, paradas do turno com apontamento, histórico dos últimos 10 turnos) | `200`, `404 game_not_found`, `404 station_not_found` | anyone |
| `GET /api/games/{game_id}/lots/{lot_id}/trace` | — | `LotTraceOut` (`lot`, `consumptions`, `related_downtime`, `related_incidents`) | `200`, `404 game_not_found`, `404 lot_not_found` | anyone |

Rotas no front (`web/src/App.tsx`): mantém `/`, `/games/:gameId`, `/games/:gameId/pcp`, e adiciona `/games/:gameId/stations/:stationId` (T2 Máquina) e `/games/:gameId/lots/:lotId` (T4 Rastreio de lote). Todos os erros mantêm o formato `{"error": {"code", "message", "details"}}` (AD-003).

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Modelo de tempo contínuo em ticks de 15 min, estado entre ticks e modo Sandbox 24h (futura AD-026) | `TICK_MINUTES = 15`, `TICKS_PER_SHIFT = 32` (`480 min/turno`), relógio `T1` 06:00–14:00 / `T2` 14:00–22:00 / `T3` 22:00–06:00; `app.games` ganha `mode IN ('level', 'sandbox')`, `shift_count` anulável (`NULL` no sandbox) e `auto_replenish boolean`; `mes.shifts` ganha `elapsed_minutes` (`0..480`) e `status IN ('in_progress', 'completed')`; `mes.lines` persiste o estado entre ticks na API stateless (`active_stop_station_id`, `active_stop_event_id`, `active_stop_class`, `active_stop_symptom`, `active_stop_remaining_min`, `setup_remaining_min`, `setup_target_sku_id`, `mounted_film_lot_id`, `mounted_film_shift_id`); `mes.shift_metrics` ganha `ideal_run_time double precision`; `mes.station_metrics` ganha `live_status IN ('running', 'stopped', 'setup', 'paused', 'starved', 'maintenance', 'idle')`; `POST /ticks` avança `1..32` passos; `POST /shifts` completa o turno atual pelo mesmo motor | manter dois motores separados (um por turno para níveis e outro por tick para sandbox) ou estado em memória — duplicaria toda a regra de fábrica e perderia estado entre chamadas serverless na Vercel |
| 2. Schema de Produtos e Receitas em Postgres (futura AD-027) | `mes.skus` ganha `name text`, `origin IN ('builtin', 'player')`, `ideal_rate_ppm integer (10..500)`, `setup_minutes integer (0..120)` (padrão `10` nos 3 SKUs prontos); nova tabela `mes.sku_bom` com PK `(game_id, sku_id, material)`, `quantity numeric(12, 6) > 0`, `CHECK` travando `unit` e `basis` por material (`DOUGH/FILL`: `kg` + `per_pack`; `BOX`: `unit` + `per_pack`; `FILM`: `roll` + `per_shift_roll` + inteiro `>= 1`) e `GRANT SELECT TO mes_reader`; `sku_id` segue `^SKU-[A-Z0-9]{2,12}$` (compatível com `ai/ids.py` e AD-009); backfill dos 3 SKUs existentes na migration | guardar receitas em `jsonb`, em código Python ou sem travar `unit`/`basis` por material — impediria consultas SQL diretas das futuras ferramentas de IA sobre BOM/setup e permitiria receitas com unidades incompatíveis corrompendo o estoque |
| 3. Alocação explícita de lotes, ciclo de rolo montado e status `segregated` (futura AD-028, evolui AD-011) | `mes.material_lots.status` amplia `CHECK` para `('released', 'in_use', 'consumed', 'segregated')`; um lote `FILM` montado em `mes.lines.mounted_film_lot_id` permanece `in_use` (mesmo com `remaining = 0`) até ser desmontado no fim do turno, trocado ou segregado, quando então passa a `consumed` se `remaining = 0`; nova tabela `mes.line_lot_allocations` com PK `(game_id, line_id, material)`, FK para `mes.lines` e `mes.material_lots`, e `GRANT SELECT TO mes_reader`; se não houver alocação manual ativa com saldo, o motor cai em FIFO por `received_order` | marcar `FILM` como `consumed` imediatamente ao montar o 2º rolo (ou sobrescrever `received_order`) — impediria segregar um lote de filme de 2 rolos no meio do turno e quebraria a ordem cronológica de rastreio |
| 4. Separação entre telemetria de parada e apontamento do operador (futura AD-029) | `mes.downtime_events` preserva `class` e `symptom` imutáveis (telemetria lida pela IA) e ganha colunas anuláveis `operator_reason` (catálogo fechado `snake_case`: `mechanical_failure`, `material_defect`, `changeover_setup`, `electrical_fault`, `sensor_drift`, `operator_pause`, `material_shortage`, `planned_maintenance`, `other`), `operator_note text` (≤ 200 chars) e `classified_at_shift text`; `mes.lines` ganha `paused boolean` e `last_sku_id text`; `mes.stations` ganha `maintenance_remaining_min integer` e `tuned_until_shift integer` (com exclusividade de manutenção ativa por linha) | deixar o operador sobrescrever `symptom` ou `class`, ou permitir duas manutenções simultâneas na mesma linha — adulteraria o registro bruto da máquina para a IA e criaria paradas sobrepostas em `mes.downtime_events` |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Motor contínuo de 15 min, Sandbox 24h e controles de relógio na T1 (P1)

O João pode abrir tanto `film_lot_defect` quanto o **Modo Sandbox 24h**, controlar o relógio simulado na T1 (`Play/Pause`, `1x/5x`, `+15m`, `+1h`, `Finalizar turno`) com virada automática `T1 → T2 → T3 → Dia+1` e acompanhar status ao vivo + acumulado do turno em cada estação, mantendo 100% dos testes existentes verdes.

**Acceptance Criteria**

1. WHEN `POST /api/games` recebe `{"level_id": "sandbox"}` (com `seed` opcional) THEN o sistema SHALL devolver `201` com `mode: "sandbox"`, `shift_count: null`, `status: "running"`, `day: 1`, `shift: null`, `shift_minute: 0`, `clock_time: "06:00"`, `shift_in_progress: false`, `auto_replenish: true`, 2 linhas × 3 estações com `status: null` e `live_status: null`, ordens iniciais `origin = 'player'` nas duas linhas e estoque inicial dos 4 materiais
   - `GET /api/levels` continua devolvendo exatamente as 5 fases plantadas (`film_lot_defect` disponível, 4 bloqueadas) sem quebrar `test_levels`
   - `POST /api/games` com `{"level_id": "film_lot_defect"}` devolve `mode: "level"`, `shift_count: 6`, `auto_replenish: false`
2. WHEN `POST /api/games/{game_id}/ticks` recebe `{"steps": n}` (`1 <= n <= 32`, padrão `1`) num jogo `running` THEN o sistema SHALL avançar `n × 15` minutos simulados, gravar/atualizar `mes.shifts` (`elapsed_minutes`, `status`), `mes.shift_metrics`, `mes.station_metrics`, `mes.downtime_events`, `mes.production_orders` e `mes.material_consumption`, e devolver `200` com o `GameOut` atualizado
   - `steps: 1` no início → `D001-T1`, `shift_minute: 15`, `clock_time: "06:15"`, `shift_in_progress: true`, `shifts_run: 0`
   - `steps: 4` a partir de `shift_minute: 450` (`D001-T1`, `13:30`) → fecha `D001-T1` no minuto 480 (`shifts_run: 1`), abre `D001-T2` e termina em `shift_minute: 30`, `clock_time: "14:30"`
   - virada de `D001-T3` (`shift_minute: 465`, `05:45`) com `steps: 2` → fecha `D001-T3`, vira para `D002-T1`, `shift_minute: 15`, `clock_time: "06:15"`
   - `steps: 0`, `-1`, `33` → `422 invalid_steps`; `steps: "1"` ou `1.5` → `422 invalid_request`; jogo `finished` → `409 game_finished`
3. WHEN `POST /api/games/{game_id}/shifts` é chamado THEN o sistema SHALL completar o turno atual (se `shift_in_progress: true`, roda os `(480 - shift_minute) / 15` ticks restantes; se `shift_in_progress: false`, roda 32 ticks de um novo turno) usando o mesmo motor de ticks, fechar o turno, incrementar `shifts_run` e abrir `INC-NNNN` se alguma estação fechar em `alert` ou `stopped`
   - `film_lot_defect` em todas as sementes `[None, *range(200)]` mantém exatamente: turnos 1–3 todas as estações `ok` sem incidente; turno 4 `INC-0001` em `D002-T1` com `L1-FLOW` e `L2-FLOW` e sintoma `jam_seal`; turnos 5–6 `idle` com `oee: null`; todas as 8 ordens da fase concluídas; `downtime_events` sem sobreposição em `[0, 480]`
   - em `film_lot_defect`, `POST /ticks {steps: 4}` no minuto 450 do turno 6 (último turno) fecha o turno 6 no minuto 480, marca `status: "finished"` e não cria turno 7
4. WHEN dois jogos (em `film_lot_defect` ou `sandbox`) com a mesma semente avançam o mesmo tempo simulado sem ações intermediárias — um via `32 × POST /ticks {steps: 1}`, outro via `8 × POST /ticks {steps: 4}` e outro via `1 × POST /shifts` — THEN o sistema SHALL produzir conteúdo idêntico em todas as tabelas do MES, inclusive entre processos Python com `PYTHONHASHSEED` diferentes
5. WHEN dois pedidos simultâneos (`POST /ticks` e `POST /ticks`, ou `POST /ticks` e `POST /shifts`) chegam ao mesmo jogo THEN o sistema SHALL serializá-los via `FOR UPDATE` em `app.games`, sem duplicar turno, sem ultrapassar `shift_count` e sem perder ticks
6. The sistema SHALL manter `status` da estação segundo AD-016 (`idle` sem ordem; `stopped` se `unplanned >= 60 min`; `alert` se `unplanned >= 15 min` ou refugo `>= 3%`; senão `ok`) sobre o acumulado do turno em curso, e calcular `live_status` apenas pelo último tick de 15 min (`running`, `stopped`, `setup`, `paused`, `starved`, `maintenance`, `idle`)
   - exemplo: no 1º tick de `D002-T1` com `jam_seal` de 12 min em `L1-FLOW`, `live_status` é `"stopped"` enquanto `status` acumulado ainda é `"ok"` (12 < 15); no 2º tick com mais 10 min de `jam_seal`, `status` sobe para `"alert"` (22 min ≥ 15) e `live_status` segue `"stopped"`; quando um tick posterior roda sem parada naquela estação, `live_status` volta para `"running"` enquanto `status` permanece `"alert"` pelo acumulado do turno
7. WHEN um jogo `sandbox` avança 24h simuladas (96 ticks = 3 turnos completos `T1`, `T2`, `T3`) THEN o sistema SHALL continuar em `status: "running"` (nunca encerra automaticamente), virar `D001-T1 → D001-T2 → D001-T3 → D002-T1`, gerar paradas aleatórias determinísticas pela semente e abrir incidente ao fim de qualquer turno em que alguma estação feche em `alert` ou `stopped`
   - sementes diferentes (`seed: 1` vs `seed: 2`) produzem eventos e produção distintos no sandbox; mesma semente produz exatamente o mesmo MES
8. WHEN uma parada gerada no motor ultrapassa o limite de 15 min do tick atual (ex.: parada de 18 min iniciada no minuto 10) THEN o sistema SHALL persistir o tempo restante em `mes.lines.active_stop_*` e estender o mesmo `downtime_event` no tick seguinte até concluir sua duração (mesmo entre requisições HTTP separadas), respeitando o teto do minuto `480` do turno (se atravessar a virada de turno, encerra no minuto `480` e abre evento de continuação a partir do minuto `0` do próximo turno) e a precedência estrita sem sobreposição por linha (`paused > maintenance > active_stop > setup > produção/falta`) com cursor monotônico dentro de `[t*15, (t+1)*15)`
9. IF o processo cai durante `POST /ticks` THEN o banco SHALL fazer rollback completo da transação e nenhuma tabela de `app` ou `mes` SHALL ficar parcialmente atualizada
10. The suíte existente (`tests/test_rules.py`, `tests/test_engine.py`, `tests/test_pcp.py`, `tests/test_api.py` e `tests/test_triage.py`, que testa `ai/` S1 congelado) SHALL passar integralmente após a migração e troca para o motor de ticks
11. WHEN o João abre a T0 Entrada THEN a interface SHALL exibir o cartão **Modo Sandbox 24h** (com campo opcional de semente numérica e botão `Start sandbox` / `Iniciar sandbox`) além da lista das 5 fases (`1 / 5 available`); ao usar `Start sandbox`, cria o jogo e navega para `/games/<game_id>`
12. WHEN o João abre a T1 Fábrica THEN a interface SHALL exibir o relógio simulado (`Day N · Shift T1 · HH:MM` e `elapsed / 480 min`), os controles `Play` / `Pause`, seletor de velocidade `1x` / `5x`, `+15m`, `+1h` e `Finish shift`, além de mostrar em cada `StationBox` o badge de status do turno (ISA-101) e o indicador de `live_status` quando o turno estiver em andamento
    - `Play` dispara `POST /ticks {steps: 1}` em loop sequencial (a cada ~1000 ms em `1x` e ~200 ms em `5x`, sempre aguardando a resposta anterior); `Pause`, erro de API, saída da rota, aba oculta (`document.visibilityState === 'hidden'`), `status: "finished"` ou 96 ticks automáticos consecutivos (24h simuladas sem interação, exibindo aviso traduzido com opção de clicar `Play` novamente) interrompem o loop imediatamente
    - `GameOut.open_incidents` limita-se aos 50 incidentes abertos mais recentes, evitando crescimento ilimitado em sessões longas de sandbox
    - quando `status: "finished"`, todos os controles de avanço ficam desabilitados com o banner "Level complete" / "Fase concluída"; no modo `sandbox`, mostra o indicador de operação contínua sem limite de turnos
    - funciona em 1440 px e 390 px sem rolagem horizontal, com barra de controles fixa no rodapé em 390 px, i18n completo `en` + `pt-BR` e zero violações `serious`/`critical` no `@axe-core/playwright`

### S2: Produtos e Receitas — BOM, velocidade ideal e tempo de setup (P1)

O João vê as receitas dos 3 SKUs prontos no PCP, cria novos SKUs e edita BOM/velocidade/setup, e o motor consome material, calcula OEE e executa setup de troca de sabor lendo diretamente do Postgres.

**Acceptance Criteria**

13. WHEN um jogo é criado (nível ou sandbox) THEN o sistema SHALL gravar em `mes.skus` e `mes.sku_bom` os 3 SKUs prontos (`SKU-CHOC`, `SKU-MOR`, `SKU-BAUN`) com `origin: "builtin"`, `ideal_rate_ppm: 100`, `setup_minutes: 10` e os 4 materiais da BOM (`DOUGH`, `FILL`, `BOX` em `per_pack` e `FILM` em `per_shift_roll` = `1`), e `GET /api/games/{game_id}/skus` SHALL retorná-los ordenados por `sku_id`
    - `SKU-CHOC`: `DOUGH 0.06 kg`, `FILL 0.03 kg`, `BOX 0.041667 unit` (1/24), `FILM 1 roll/turno`; `SKU-MOR`: `DOUGH 0.06 kg`, `FILL 0.032 kg`, `BOX 0.041667 unit`, `FILM 1 roll/turno`; `SKU-BAUN`: `DOUGH 0.058 kg`, `FILL 0.028 kg`, `BOX 0.041667 unit`, `FILM 1 roll/turno`
14. WHEN `POST /api/games/{game_id}/skus` recebe `{sku_id, name, ideal_rate_ppm, setup_minutes, bom}` válido num jogo `running` THEN o sistema SHALL criar o SKU com `origin: "player"`, gravar seus 4 itens em `mes.sku_bom`, incluí-lo em `GameOut.skus` e devolver `201`
    - `sku_id` fora de `^SKU-[A-Z0-9]{2,12}$` (ex.: `"CHOC"`, `"sku-1"`, `"SKU-A B"`) ou `name` vazio / > 60 chars → `422 invalid_sku`
    - `sku_id` já existente no jogo → `409 sku_already_exists`
    - `ideal_rate_ppm` < 10 ou > 500, ou `setup_minutes` < 0 ou > 120 → `422 invalid_sku`
    - `bom` sem exatamente os 4 materiais (`DOUGH`, `FILL`, `FILM`, `BOX`), com `quantity <= 0`, com `unit`/`basis` incompatível com o material (`DOUGH`/`FILL`: `kg` + `per_pack`; `BOX`: `unit` + `per_pack`; `FILM`: `roll` + `per_shift_roll`), ou `FILM` não inteiro → `422 invalid_bom`
    - jogo `finished` → `409 game_finished`
15. WHEN `PATCH /api/games/{game_id}/skus/{sku_id}` recebe alterações válidas num jogo `running` THEN o sistema SHALL atualizar `mes.skus` e `mes.sku_bom` apenas para ticks futuros, sem alterar turnos, métricas, `ideal_run_time` acumulado ou consumos já gravados
    - `sku_id` inexistente → `404 sku_not_found`; regras de validação idênticas ao `POST`
    - jogos já salvos no banco antes da migration recebem backfill dos 3 SKUs padrão, seus itens em `mes.sku_bom` e `mes.shift_metrics.ideal_run_time = total_count / 100.0` sem perda de dados
16. WHEN uma linha produz uma ordem THEN o motor SHALL ler `ideal_rate_ppm`, `setup_minutes` e `mes.sku_bom` do SKU no Postgres e executar transições de ordem e setup de forma contínua dentro do mesmo tick (sem desperdiçar minutos restantes do tick após concluir uma ordem):
    - a taxa de produção do tick usa `ideal_rate_ppm * speed_factor`; cada tick soma `tick_total_count / ideal_rate_ppm` em `mes.shift_metrics.ideal_run_time`, e `performance = min(1.0, ideal_run_time / run_time)`
    - ao trocar de um SKU diferente de `mes.lines.last_sku_id` (quando `last_sku_id IS NOT NULL` e `setup_minutes > 0`), o motor persiste `setup_target_sku_id` e `setup_remaining_min = setup_minutes` em `mes.lines` e executa parada `planned` (`symptom: "changeover_setup"`) em `{line_id}-FORM` com `live_status: "setup"` até zerar `setup_remaining_min`, quando atualiza `last_sku_id = setup_target_sku_id` e inicia a produção com os minutos restantes do tick; se o SKU for igual ao `last_sku_id`, zero minutos de setup
    - exemplo: ordem de `SKU-LIMAO` (`ideal_rate_ppm: 50`, `setup_minutes: 30`, `DOUGH: 0.12 kg/pack`) após `SKU-CHOC` → 2 ticks (30 min) em `setup` (`planned`, não gera incidente), mesmo em chamadas separadas de `POST /ticks {steps: 1}`, e no 3º tick produz ~50 packs/min consumindo `0.12 kg` de `DOUGH` por pacote
    - exemplo de fronteira: em `film_lot_defect` (incluindo o caso de `test_what_cannot_be_cancelled` com 4 trocas de SKU em `L1`), `setup_minutes: 10` com continuidade intra-tick completa todas as ordens dentro do turno 4 em todas as sementes `[None, *range(200)]` sem vazar para o turno 5
17. The tabela `mes.sku_bom` SHALL possuir `GRANT SELECT TO mes_reader` na migration, e todo `sku_id` criado pelo jogador SHALL ser reconhecido por `ai/ids.py#record_exists` (teste dedicado confirma que `mes_reader` lê `mes.sku_bom` e que `SKU-LIMAO` é validado por `ai/ids.py`)
18. WHEN o João abre o PCP THEN a interface SHALL exibir a seção/aba **Products & Recipes** (`Produtos e Receitas`) listando os 3 SKUs prontos e os criados (ID, nome, velocidade ideal, setup e BOM dos 4 materiais), com formulários para criar novo SKU e editar qualquer SKU existente; o novo SKU aparece imediatamente no seletor de SKU do formulário `Plan order`
    - validação com mensagens traduzidas junto ao campo sem perder o texto digitado; funciona em 1440 px e 390 px, `en` e `pt-BR`, zero violações `serious`/`critical` no axe

### S3: Operações diárias na linha — lotes, reposição, pausa, reordenação, manutenção e paradas (P1)

O João opera a linha como um supervisor de MES no dia a dia: recebe lotes, liga/desliga reposição automática, aloca/troca/segrega lotes, pausa/retoma linha, reordena fila provocando setup, agenda manutenção/ajuste em máquina e classifica paradas.

**Acceptance Criteria**

19. WHEN `POST /api/games/{game_id}/lots` recebe `{material, quantity?}` válido num jogo `running` THEN o sistema SHALL criar um novo lote `LOT-<MATERIAL>-NNNN` com `status: "released"`, próximo `received_order` e unidade do material (`DOUGH: kg`, `FILL: kg`, `FILM: roll`, `BOX: unit`; quantidades padrão `6000`, `3000`, `2`, `4000` se `quantity` omitido) e devolver `201`
    - `material` fora dos 4 válidos → `422 invalid_material`; `quantity <= 0` → `422 invalid_quantity`; jogo `finished` → `409 game_finished`
20. WHEN `POST /api/games/{game_id}/lots/{lot_id}/segregate` é chamado num lote `released` ou `in_use` de um jogo `running` THEN o sistema SHALL marcar `status = 'segregated'`, remover qualquer alocação desse lote em `mes.line_lot_allocations`, desmontar imediatamente o lote de qualquer linha com `mounted_film_lot_id = lot_id` e impedir seu consumo em todos os ticks futuros, devolvendo `200` com `segregable: false`
    - enquanto um lote `FILM` estiver montado em qualquer linha (`mes.lines.mounted_film_lot_id`), seu status permanece `in_use` (mesmo quando `remaining == 0`), tornando-o segregável durante o turno; ao fechar o turno (ou ao ser trocado em todas as linhas), passa a `consumed` se `remaining == 0`
    - lote `consumed` ou já `segregated` → `409 lot_not_segregable`; lote inexistente → `404 lot_not_found`
    - exemplo forte: em `film_lot_defect`, após os 2 primeiros ticks de `D002-T1` (com `LOT-FILM-0042` montado em `L1` e `L2` e `remaining == 0`), `LOT-FILM-0042` ainda está `in_use` (`segregable: true`); ao chamar `POST /lots/LOT-FILM-0042/segregate`, o lote vira `segregated`, é desmontado das duas linhas e nos ticks 3..32 nenhuma linha consome `LOT-FILM-0042` nem gera novos `jam_seal`
21. WHEN `PUT /api/games/{game_id}/lines/{line_id}/lots/{material}` recebe `{"lot_id": "<id>"}` válido num jogo `running` THEN o sistema SHALL gravar em `mes.line_lot_allocations` e o motor SHALL consumir prioritariamente esse lote para `(line_id, material)` nos próximos ticks (para `FILM`, se o lote escolhido for diferente de `mes.lines.mounted_film_lot_id`, a linha desmonta o rolo anterior e monta o novo rolo no próximo tick ativo); enviar `{"lot_id": null}` remove a alocação manual e volta ao FIFO
    - lote de outro material (ex.: alocar `LOT-DOUGH-0011` em `FILM`) → `422 material_mismatch`
    - lote `consumed`, `segregated` ou `remaining == 0` → `409 lot_not_available`; linha inexistente → `422 line_not_found`; lote inexistente → `404 lot_not_found`
22. WHEN `PATCH /api/games/{game_id}/settings` recebe `{"auto_replenish": true | false}` num jogo `running` THEN o sistema SHALL persistir `app.games.auto_replenish` e devolver `200` com `GameOut` atualizado
23. WHILE `auto_replenish` é `false`, IF uma linha com ordem ativa tem estoque disponível insuficiente para produzir o tick inteiro (seja `0`, `< 1` rolo de `FILM` ao montar, ou saldo parcial `0 < remaining < needed` para `DOUGH`/`FILL`/`BOX`) THEN o motor SHALL NOT lançar erro, SHALL produzir apenas `max_packs = min(tick_packs, floor(saldo_material / bom_material))` pacotes com o estoque disponível (consumindo o saldo proporcionalmente) e SHALL registrar parada `unplanned` com `symptom: "material_shortage"` em `{line_id}-FORM` para os minutos restantes do tick (15 min se `max_packs == 0`), marcando `live_status: "starved"`
    - exemplo forte: restando `7.35 kg` de `DOUGH` (`BOM = 0.06 kg/pack`) e precisando de `~87 kg` no tick → produz `122` pacotes consumindo `7.32 kg` (restam `0.03 kg < 1 pacote`), registra `material_shortage` no restante do tick (`live_status: "starved"`), e no tick seguinte produz `0` pacotes com `15` min de `material_shortage`; ao chamar `POST /lots` com novo lote de `DOUGH`, o próximo tick consome primeiro os `0.03 kg` residuais (FIFO) + o novo lote e retoma produção normal
    - WHILE `auto_replenish` é `true`, ao faltar saldo o motor cria automaticamente o próximo `LOT-<MATERIAL>-NNNN` com quantidade padrão e continua produzindo sem parada `material_shortage`
24. The invariante `quantity - remaining == SUM(material_consumption.quantity)` SHALL valer em todos os lotes após qualquer combinação de ticks, produção parcial por falta de estoque, troca de lote de filme no meio do turno, segregação, recebimento manual e reposição automática; para cada rolo de `FILM` montado no turno, o motor SHALL rebalancear o `1.0000` rolo em `mes.material_consumption` proporcionalmente entre todas as ordens produzidas na linha enquanto aquele rolo esteve montado (última ordem recebe o complemento para soma exata `1.0000`), garantindo que toda ordem rastreie ao lote de filme que a embalou
25. The tabela `mes.line_lot_allocations` SHALL possuir `GRANT SELECT TO mes_reader`, e `GET /api/games/{game_id}/lots` SHALL retornar `segregable` calculado em `sim/` (`status IN ('released', 'in_use')`, AD-019) e `allocated_lines`, retornando todos os lotes ativos (`released`, `in_use`, `segregated`) e no máximo os 50 lotes `consumed` mais recentes
26. WHEN `PATCH /api/games/{game_id}/lines/{line_id}` recebe `{"paused": true}` num jogo `running` THEN a linha com ordem ativa SHALL registrar `15` min de parada `planned` (`symptom: "operator_pause"`) em `{line_id}-FORM` por tick (congelando contagens de `setup_remaining_min`, `maintenance_remaining_min` e `active_stop_remaining_min` enquanto pausada), produzir `0` pacotes e exibir `live_status: "paused"` (sem gerar incidente nem penalizar disponibilidade por parada não planejada); `{"paused": false}` retoma a operação no próximo tick
    - se a linha pausada não tem ordem na fila, permanece `idle` sem gravar `downtime_events`
27. WHEN `PUT /api/games/{game_id}/lines/{line_id}/orders/reorder` recebe `{"order_ids": [...]}` contendo exatamente os IDs das ordens `planned` e `reorderable` daquela linha THEN o sistema SHALL atualizar suas posições atomicamente na ordem enviada sem colidir na chave única `(game_id, line_id, position)` e devolver `200` com a fila da linha
    - lista incompleta, duplicada ou com ordem de outra linha → `422 invalid_reorder`
    - incluir ordem `running`, `completed`, `cancelled` ou ordem `origin = 'level'` → `409 order_not_reorderable`
    - `GET /api/games/{game_id}/orders` retorna `reorderable` calculado em `sim/` (`origin = 'player' AND status = 'planned'`, AD-019), mantendo todas as ordens `planned`/`running` e no máximo as 50 ordens `completed` mais recentes por linha
    - reordenar colocando um SKU diferente como próxima ordem dispara o `setup_minutes` de `changeover_setup` quando a ordem atual terminar
28. WHEN `POST /api/games/{game_id}/stations/{station_id}/maintenance` recebe `{"duration_minutes": d}` (`d` em `15, 30, 45, 60`) num jogo `running` THEN o sistema SHALL agendar `maintenance_remaining_min = d` na estação e nos ticks seguintes a linha SHALL executar parada `planned` (`symptom: "planned_maintenance"`) naquela estação com `live_status: "maintenance"` até zerar `d`; ao concluir a manutenção, `tuned_until_shift` é definido para `turno_atual + 2`, reduzindo a probabilidade de paradas aleatórias daquela estação nos 2 turnos seguintes
    - `duration_minutes` fora de `{15, 30, 45, 60}` → `422 invalid_duration`; qualquer estação da mesma linha já com `maintenance_remaining_min > 0` → `409 maintenance_already_active` (garantindo zero sobreposição em `mes.downtime_events`); estação inexistente → `404 station_not_found`
    - em `film_lot_defect`, concluir manutenção em `L1-FLOW` NÃO suprime `jam_seal` enquanto `LOT-FILM-0042` estiver em uso na linha
29. WHEN `PATCH /api/games/{game_id}/downtime/{event_id}` recebe `{"operator_reason": code, "operator_note": text?}` THEN o sistema SHALL gravar `operator_reason`, `operator_note` e `classified_at_shift` mantendo `symptom` e `class` originais intocados, e devolver `200` com o evento atualizado (permitido também em jogo `finished` para auditoria pós-turno, ou enquanto `running`)
    - `operator_reason` fora do catálogo fechado (`mechanical_failure`, `material_defect`, `changeover_setup`, `electrical_fault`, `sensor_drift`, `operator_pause`, `material_shortage`, `planned_maintenance`, `other`) → `422 invalid_reason`; `operator_note` > 200 caracteres → `422 invalid_note`; `event_id` inexistente → `404 downtime_not_found`
30. WHEN o João usa os controles operacionais na T1 e no PCP THEN a interface SHALL refletir cada ação após a resposta da API, respeitando os booleanos vindos do `sim/`:
    - na T1, cada linha tem botão `Pause line` / `Resume line` (`Pausar linha` / `Retomar linha`), refletindo `paused` imediatamente após a resposta
    - no PCP, há o botão `Receive lot` (`Receber lote`) com formulário de material/quantidade, o toggle `Auto-replenish` (`Reposição automática`), controles para alocar/trocar lote por linha e material (ou voltar para FIFO), botão `Segregate` (`Segregar`) com confirmação visível para lotes `segregable: true`, e botões subir/descer (`Move up` / `Move down`) para reordenar ordens `reorderable: true`
    - ações bloqueadas por regra de domínio não aparecem (ou ficam claramente desabilitadas conforme os booleanos vindos do `sim/`); erros mostram mensagem traduzida; tudo funciona em 1440 px e 390 px, `en` e `pt-BR`, zero violações `serious`/`critical` no axe

### S4: Visibilidade MES — T2 Máquina e T4 Rastreio de lote (P1)

O João clica em qualquer máquina na T1 para abrir a T2 Máquina (paradas, apontamento, manutenção, lotes em uso, A×P×Q e histórico) e clica em qualquer lote no PCP ou na T2 para abrir a T4 Rastreio de lote com genealogia completa navegável.

**Acceptance Criteria**

31. WHEN `GET /api/games/{game_id}/stations/{station_id}` é chamado THEN o sistema SHALL devolver `200` com: metadados da estação (`station_id`, `line_id`, `kind`, `status`, `live_status`, `downtime_min`, `symptom`, `maintenance_remaining_min`, `tuned_until_shift`, `line_paused`), métricas da linha no turno atual (`oee`, `availability`, `performance`, `quality`, `scrap_rate`, `produced`), `active_order` (ou `null`), `active_lots` (os 4 materiais com lote alocado ou em uso no turno atual), `downtime_events` do turno atual na estação (incluindo `operator_reason` e `operator_note`) e `history` dos últimos até 10 turnos da estação em ordem decrescente
    - `station_id` inexistente ou de outro jogo → `404 station_not_found`; `game_id` inexistente → `404 game_not_found`
    - antes do 1º tick → `status: null`, `live_status: null`, `downtime_events: []`, `history: []`
32. WHEN `GET /api/games/{game_id}/lots/{lot_id}/trace` é chamado THEN o sistema SHALL devolver `200` com: `lot` (`LotOut` completo), `consumptions` (cada registro agrupado por `(shift_id, line_id, order_id)` com `sku_id`, `quantity`, `order_status`, `order_produced`, ordenado cronologicamente), `related_downtime` (eventos de parada nos mesmos `(shift_id, line_id)` onde o lote foi consumido) e `related_incidents` (incidentes abertos nesses turnos envolvendo estações dessas linhas)
    - em `film_lot_defect` após o turno 4, `GET .../lots/LOT-FILM-0042/trace` retorna consumos em `L1` e `L2` no turno `D002-T1`, os eventos `jam_seal` em `L1-FLOW` e `L2-FLOW` em `related_downtime`, e `INC-0001` em `related_incidents`
    - lote nunca consumido → `consumptions: []`, `related_downtime: []`, `related_incidents: []`
    - `lot_id` inexistente ou de outro jogo → `404 lot_not_found`
33. WHEN o João clica em qualquer `StationBox` na T1 THEN a interface SHALL navegar para `/games/<game_id>/stations/<station_id>` (T2 Máquina) mostrando status do turno + `live_status`, OEE com decomposição A×P×Q, ordem ativa, lotes em uso (cada `IdTag` clicável para T4), lista de paradas do turno com controle inline para classificar `operator_reason` + `operator_note`, ação `Schedule maintenance` (`Agendar manutenção`, escolhendo 15/30/45/60 min), botão `Pause/Resume line` e tabela de histórico dos últimos turnos
    - estado vazio antes do 1º tick mostra "No shifts recorded yet" / "Nenhum turno registrado ainda" sem quebrar; recarregar a URL preserva a tela; estação inexistente exibe tela "Station not found" com volta para a T1
34. WHEN o João clica em qualquer `lot_id` no PCP ou na T2 THEN a interface SHALL navegar para `/games/<game_id>/lots/<lot_id>` (T4 Rastreio de lote) mostrando o cabeçalho do lote (ID, material, status, saldo, botão `Segregate lot` se `segregable: true`), a genealogia navegável (Lote → Ordens/SKUs/Linhas → Turnos → Paradas e Incidentes ligados), com links clicáveis para cada estação na T2 e para o PCP
    - lote sem consumo mostra estado vazio claro ("This lot has not been consumed yet" / "Este lote ainda não foi consumido")
    - lote inexistente exibe tela "Lot not found" com volta para o PCP
35. The telas T2 e T4 SHALL atender todos os requisitos de qualidade do modo simples: tratamento de erro com `Try again`, seletor EN / PT-BR com formatação `Intl`, responsividade em 1440 px e 390 px sem rolagem horizontal, zero strings literais (`i18next/no-literal-string`), zero cor hex fora de `web/src/styles/theme.css`, tipos exclusivamente do `schema.ts` gerado e zero violações `serious`/`critical` no `@axe-core/playwright` (em `en` e `pt-BR`)

## Out of scope

| Excluded | Why |
| --- | --- |
| Diorama ilustrado, céu mudando de cor, biscoitos andando na esteira, fumaça, mascote Crumb, estrelas, conquistas, som e tema escuro | Decisão 2 e 10 do João: entram na Feature 2 (`diorama-ui`), por cima do simulador MES pronto no modo simples |
| Qualquer mudança em `ai/` (triagem S2, UI T5–T7, decisão humana, fechamento de incidente, SOPs T11, Evals T10, novos provedores/modelos) | Decisão 1 do João: `ai/` S1 fica congelado na `main` até o simulador MES e o diorama estarem prontos |
| Desbloquear as fases 2–5 (`changeover_micro_stops`, `dough_moisture`, `external_power_outage`, `inconclusive_data`) | Decisão 10 do João: as fases 2–5 entram ao voltar para a frente de IA (elas são os gabaritos de evals) |
| Placar (T8), Conquistas (T9), Como funciona (T12) e Configuração global (T13) | Pertencem às features seguintes (diorama e IA) |
| Excluir (deletar) um SKU ou um lote já existente | No MES real, receitas e lotes com possível rastreio nunca são apagados do histórico; edição de receita e segregação de lote cobrem a operação |
| Múltiplas fábricas, turnos com duração customizável ou criação/exclusão de linhas/estações | O domínio fixo do TraceFloor é 2 linhas (`L1`, `L2`) × 3 estações (`FORM`, `FLOW`, `INSP`) em 3 turnos de 8h (`T1`, `T2`, `T3`) |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Congelamento de `ai/` S1 | `ai/` S1 permanece intacto na `main`, sem novas mudanças nem UI de triagem nesta feature | Decisão 1 do João: concluir o MES antes de retomar IA | y |
| Ordem de entrega (modo simples vs diorama) | Todo o MES entra no modo simples primeiro (`mes-simulator`); diorama e animações entram na feature seguinte | Decisão 2 e 10 do João: prova regras e telas antes da camada visual animada | y |
| Granularidade do relógio contínuo | Passos de 15 min simulados (32 ticks/turno de 480 min); `Play` chama +15m em loop (`1x` ~1s / `5x` ~200ms); `+1h` = 4 ticks; `Finalizar turno` completa o turno atual; `T1/T2/T3` viram automaticamente | Decisão 3 do João | y |
| Escopo dos blocos MES e Sandbox 24h | Inclui Produtos/Receitas, Ações diárias na linha, T2 Máquina, T4 Rastreio e Modo Sandbox 24h com eventos aleatórios por semente | Decisão 4 do João | y |
| Evolução do schema Postgres | Novas migrations aditivas + futuras ADs (`AD-026+` após `AD-025`), preservando cenários e testes existentes | Decisão 5 do João | y |
| Receita por SKU | BOM dos 4 materiais (`DOUGH`, `FILL`, `FILM`, `BOX`), velocidade ideal (`packs/min`) e tempo de setup (`min`); 3 SKUs prontos + criar e editar novos | Decisão 6 do João | y |
| Pacote de ações operacionais na linha | Lotes (alocar/trocar/segregar) + linha/ordens (pausar/retomar, reordenar com setup) + máquina (manutenção/ajuste, apontamento/classificação de parada) | Decisão 7 do João | y |
| Reposição de material no Sandbox e em fases | Botão `Receber lote` no PCP + toggle `Reposição automática` (padrão `true` no Sandbox e `false` nas fases plantadas; desligado = linha para por `material_shortage` se acabar) | Decisão 8 do João | y |
| Status ao vivo vs AD-016 | Dois status por estação: `live_status` (tick atual: rodando/parada/setup/pausada/sem material/manutenção/ociosa) + `status` acumulado do turno mantendo os limiares AD-016 (15m / 60m / 3%) para turno e incidentes | Decisão 9 do João | y |
| Divisão em 4 fatias verticais | S1 (motor 15m + sandbox + relógio T1 + live_status), S2 (produtos/receitas), S3 (operações na linha), S4 (T2 Máquina + T4 Rastreio) | Decisão 10 do João | y |
| Velocidades de `Play` (`1x` e `5x`) | `1x` = 1 tick (15 min sim) por 1 segundo real (~32 s/turno); `5x` = 1 tick por 200 ms (~6,4 s/turno) | Permite observar mudanças tick a tick em `1x` e percorrer vários turnos rapidamente em `5x` sem sobrecarregar o Postgres local | y |
| Efeito da manutenção/ajuste em máquina | Manutenção planejada (15/30/45/60 min) reduz falhas aleatórias da estação pelos próximos 2 turnos (`tuned_until_shift`), mas nunca mascara defeito de matéria-prima (`LOT-FILM-0042`) | Dá consequência real de MES à ação sem violar o gabarito de causa plantada | y |

**Open questions:** none - all resolved or logged above.

## Answers

- Pedido inicial - user: "I want to make some changes in TraceFloor because it's taking too long to start learning the concepts from AI development. I want to finish the TraceFloor simulator from a manufacturing execution system before applying those techniques. It will be easier to understand what I'm doing if the simulator is done. I want the full simulator to be working and the interface, just like we were predicting in the first plan. I would like to have the animations, but also I would like to have the order creation, receipt [recipes], and products. I would like to be able to change stuff on the line, the basic and daily behavior from a manufacturing execution system. ... Only when the context of manufacturing execution system is ready, only after the system is working and playable, we are going to apply the AI techniques." - Problem, Assumptions, Out of scope, criteria 1–35
- D1 (`ai/` S1) - user: "Congelar o ai/ S1 na main sem mexer até o MES ficar pronto" - Must never, Out of scope, Assumptions, criteria 10, 17, 25
- D2 (ordem modo simples vs diorama) - user: "Regras MES no modo simples primeiro, depois Diorama e animações por cima" - Out of scope, Assumptions, criteria 12, 18, 30, 33, 34, 35
- D3 (modelo de tempo) - user: "Relógio simulado contínuo (Play/Pause, 1x/5x, avançar 15m/1h/turno, T1/T2/T3 virando sozinhos)" e "Passos de 15 min simulados (32 passos/turno de 480 min; Play avança 15m por chamada, +1h e Finalizar turno viram T1/T2/T3)" - Landing door 1 (futura AD-026), Assumptions, criteria 2, 3, 4, 8, 12
- D4 (escopo MES + Sandbox 24h) - user: "Todos os blocos do MES: Produtos/Receitas + Ações na linha + T2 Máquina e T4 Rastreio + Sandbox 24h + Diorama depois" e "Modo Sandbox 24h (eventos aleatórios de parada/refugo por seed) além das fases com cenários plantados" - Landing door 1, Assumptions, criteria 1, 7, 11, 13–35
- D5 (evolução do schema) - user: "Evoluir o schema MES atual (novas migrations + novas ADs no STATE.md), preservando os cenários e testes existentes" - Must never, Shape (Changes underneath), Landing doors 1–4, criteria 3, 10, 15
- D6 (produtos e receitas) - user: "Receita enxuta por SKU: BOM (DOUGH/FILL/FILM/BOX), velocidade ideal (packs/min) e tempo de setup; 3 SKUs prontos + criar/editar novos" - Landing door 2 (futura AD-027), Assumptions, criteria 13–18
- D7 (ações diárias na linha) - user: "Pacote completo: lotes (alocar/trocar/segregar) + linha/ordens (pausar, reordenar, setup) + máquina (ajuste/manutenção, classificar parada)" - Landing doors 3 e 4 (futuras AD-028, AD-029), Assumptions, criteria 19–30
- D8 (reposição de material) - user: "Botão 'Receber lote' no PCP + toggle de reposição automática (desligado = linha para por falta de material se acabar)" - Must never, Assumptions, criteria 19, 22, 23, 24, 30
- D9 (status ao vivo vs AD-016) - user: "Status ao vivo + acumulado do turno (mostra parada ativa/setup durante o tick e mantém os limiares AD-016 de 15m/60m/3% para o turno e incidentes)" - Landing door 1, Assumptions, criteria 6, 12, 31, 33
- D10 (divisão em features e fatias) - user: "2 features antes da IA: (1) MES contínuo + Receitas + Ações + T2/T4 + Sandbox no modo simples; (2) Diorama e animações (fases 2–5 entram ao voltar pra IA)" - Out of scope, Assumptions, estrutura S1–S4
- Aprovação + Q1/Q2 - user: "Ok USA o goal merge feito" - Assumptions (Q1, Q2 confirmadas `y`), AD-026, AD-027, AD-028, AD-029

## Differences from the source

| Source shows | Product shows | Confirmed |
| --- | --- | --- |
| `docs/frontend.md` T3 "Almoxarifado (ordens e lotes)" | ordens, lotes, receitas e ações de estoque ficam no **PCP** | y - AD-006 |
| `docs/idea.md` schema MES em SQLite | Postgres com schemas `app` e `mes` e `game_id` em toda chave | y - AD-013 |
| `docs/idea.md` parada com status simples por turno | status acumulado do turno com limiares 15m/60m/3% (AD-016), somado agora ao `live_status` por tick de 15 min | y - AD-016, AD-026 |
| `docs/frontend.md` T1 com botão único `Run shift` | relógio contínuo de 15 min (`Play/Pause`, `1x/5x`, `+15m`, `+1h`, `Finish shift`) mantendo o modo simples | y - AD-026 |
| `docs/idea.md` receitas/velocidade fixas | `mes.skus` + `mes.sku_bom` editáveis no PCP | y - AD-027 |
| `AD-011` lotes automáticos FIFO somente leitura | alocação manual, troca, segregação e recebimento de lotes com fallback FIFO | y - AD-028 |
| `docs/idea.md` parada só de máquina | telemetria imutável (`symptom`/`class`) + apontamento do operador (`operator_reason`/`operator_note`) | y - AD-029 |

## Sources

- `docs/idea.md` - binding - domínio da fábrica de biscoitos (2 linhas, 3 estações, 4 materiais, 3 SKUs, cenário 1, schema MES)
- `docs/frontend.md` - binding - modo simples primeiro (§1.3, §5), inventário T0/T1/T2/T3/T4 (§2.2), estados (§2.3), i18n `en`/`pt-BR` (§4.5), contrato OpenAPI (§4.4), acessibilidade e critério de pronto (§7)
- `web/DESIGN.md` - binding - tokens, contraste WCAG AA, paleta neutra ISA-101 e componentes do modo simples
- `.specs/STATE.md` (AD-001 a AD-024) - decisões arquiteturais ativas
- `.specs/features/base/plan.md` - referência da feature já entregue (critérios e contratos preservados)
