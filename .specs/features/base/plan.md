# Base — simulador, MES em Postgres, API e modo simples (sem IA)

**Approved**: 2026-12-15 - user: "Aprovo"
**Settled mid-build:** 2026-12-15 - user: "agora temos design" (`web/DESIGN.md`, exportado do Stitch); 2026-12-15 - user: "Sim, mostrar as 5" (a T0 mostra as 5 fases, 4 bloqueadas; critérios 1, 3 e 14); 2026-12-15 - user: "ja vamo adiantar as conexões com o supabase e com a vercel de uma vez" / "pode trocar" (SQLite vira Postgres, AD-013: door 5, Must never, critérios 2, 3, 10, 13 e 39; a rodada de quebra foi feita sobre o desenho com SQLite); 2026-12-18 - user: "Aprovo as mudanças na Surface como estão no plan.md" (S2: `cancellable` nas ordens, `unit` nos lotes, `skus` no estado do jogo, `GET /orders` sem as canceladas, `quantity` aceita qualquer número; AD-019)
**Review:** sent at f644103
**Fix pass:** done - the PCP at 390 px follows `web/DESIGN.md` (the three `differs` rows): one tab per line shows its queue, each order is a card, the lots are a list; the table stays from 768 px up
**Break the plan:** round 1 - critical: 1, high: 5 - (C1) ordens carregadas só até o turno 3 deixavam o turno 4 sem produção e sem incidente: ordens carregadas cobrem os turnos 1–4 e não podem ser canceladas, linha `idle` entra na S1, critérios 8, 32, Q2; (H1) defeito preso ao turno ou ao lote: o `jam_seal` só acontece em linha que consome `LOT-FILM-0042`, FILM consumido em rolos por turno, nova linha em Must never, critérios 8, 33, 38; (H2) `hash()` do Python muda por processo: semente por SHA-256 e teste entre processos, critério 4; (H3) abrir o SQLite cria arquivo vazio e dá 500: `game_id` validado, abertura `mode=rw`, criação em arquivo temporário renomeado, critérios 10, 39; (H4) cancelar sem rota e com corrida: rota de cancelamento em `BEGIN IMMEDIATE`, critério 36; (H5) não há CI: as checagens entram em `npm run lint`, que roda antes de cada commit, critérios 25, 26

## Problem

Hoje o TraceFloor é só documento: `docs/idea.md` e `docs/frontend.md` descrevem uma fábrica de biscoitos com 2 linhas, turnos, ordens, lotes e um painel de caixinhas, mas nada roda. Quem paga é o João: a parte de IA (tool use, evals, guardrails) precisa de dados de MES de verdade para consultar e de um jogo que gere incidentes, e sem essa base qualquer passo de IA seria feito em cima de nada que ele entenda. Não há evidência medida; a fonte não dá números.

Quando isto entrar: o João abre o app, escolhe a fase do lote de filme defeituoso, roda turnos pelo botão e vê as 6 estações mudarem de status, o OEE e o refugo de cada linha, e o incidente abrir no turno 4; e no PCP ele planeja as ordens dos turnos seguintes e vê a produção segui-las. Tudo em inglês ou pt-BR, no desktop e no celular, com cada regra coberta por teste.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| dois pedidos simultâneos corrompem um jogo (turno duplicado, ID repetido, turno além do último, ordem cancelada que já produziu) | avanço de turno, criação e cancelamento de ordem em transação que trava a linha do jogo (`SELECT ... FOR UPDATE`) antes de ler qualquer coisa; chaves primárias `(game_id, id)` | 12, 31, 36 |
| o mesmo jogo (fase + semente + mesmas ações) dá resultados diferentes — os evals da próxima feature dependem disso | o motor sorteia só com um `random.Random` semeado pelo SHA-256 de fase, semente e turno, nunca com `hash()` (que muda por processo); nenhuma leitura de relógio ou de `random` global no motor; teste compara jogos rodados em dois processos | 4, 30 |
| dados de um jogo aparecem em outro, ou um ID errado cria um jogo vazio | `game_id` em toda chave primária e estrangeira do MES (door 5): o banco recusa uma linha que aponte para outro jogo; `game_id` validado (`^[a-f0-9]{12}$`) antes da consulta; jogo novo gravado numa transação só | 10, 39 |
| os dados do MES contradizem a causa plantada (sintoma numa linha que não usou o lote ruim) — os gabaritos dos evals dependem disso | o `jam_seal` da fase é gerado pelo consumo de `LOT-FILM-0042`, nunca pelo número do turno; teste confere que toda parada `jam_seal` tem consumo desse lote na mesma linha e turno | 38 |
| um número de OEE errado ou impossível na tela (divisão por zero, OEE > 1) | fórmula numa função pura testada; `planned_time = 0` dá `null`; `performance` limitada a 1 | 6 |
| uma ordem inválida entra no plano (SKU ou linha inexistente, quantidade ≤ 0) ou muda um turno que já rodou | validação na camada `sim/` antes de gravar; ordens só entram no fim da fila da linha e só afetam turnos futuros | 27, 28, 29 |

## External behavior

None - nada fora da máquina é chamado: sem IA, sem serviço externo; o app roda local para um jogador.

## Shape

Reaproveita os nomes e o schema MES do `docs/idea.md` §5 e os mesmos dados servem ao jogo agora e às ferramentas read-only da IA depois. As regras que mudam um resultado (status das estações, OEE, abertura de incidente, fila de ordens, consumo de lotes) rodam em funções Python puras em `sim/`, cobertas por `pytest`; `api/` só traduz HTTP e `web/` só mostra e traduz.

1. `GET /api/levels`, `POST /api/games` → `api` (new) — valida a fase e grava o jogo no Postgres (door 5) com o schema MES (door 1) e o estado inicial da fase, vindo de `sim/levels` (new)
2. `POST /api/games/{id}/shifts` → `sim/engine` (new) — roda um turno a partir de `(fase, semente, número do turno)` e das ordens da fila de cada linha; grava paradas, consumo de lotes, `shift_metrics`, status das estações e, se houver anormalidade, um `incidents`
3. `POST /api/games/{id}/orders` → `sim/pcp` (new) — valida e põe a ordem no fim da fila da linha
4. out: estado do jogo (contrato na `## Surface`, door 3 para erros); `web` (new) lê pelo cliente TypeScript gerado do OpenAPI (door 4) e mostra T0 Entrada, T1 Fábrica (modo simples) e PCP

```mermaid
flowchart LR
    W[web - new: T0, T1 modo simples, PCP] -->|1. POST /games| API[api - new]
    W -->|2. POST /shifts| API
    W -->|3. POST /orders| API
    API --> LV[sim/levels - new]
    API --> ENG[sim/engine - new]
    API --> PCP[sim/pcp - new]
    LV -->|cria| DB[(Postgres - door 5)]
    ENG -->|grava turno| DB
    PCP -->|grava ordem| DB
    API -->|4. estado do jogo / erro| W
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | termos novos: `fase` (cenário plantado + semente + número de turnos), `incidente` (turno com estação anormal), `PCP` (onde se planejam ordens, AD-006) — ninguém ramifica sobre eles hoje |
| stored data | nada a migrar: não existe banco |
| readers | a próxima feature (ferramentas read-only e triagem) vai ler este schema; fora desta feature |
| shared code | S2: a barra de cima (`TopBar`) ganha as abas Factory / PCP dentro de um jogo; `sim/store.find_game` fica público para `sim/pcp`; o que o jogador pode fazer com um registro vem do `sim/` (AD-019) |

```mermaid
erDiagram
    lines ||--|{ stations : "tem 3"
    skus ||--o{ production_orders : "produz"
    lines ||--o{ production_orders : "fila da linha"
    shifts ||--|{ shift_metrics : "por linha"
    lines ||--o{ shift_metrics : ""
    production_orders ||--o{ material_consumption : "consome"
    material_lots ||--o{ material_consumption : "consumido em"
    shifts ||--o{ material_consumption : "no turno"
    stations ||--o{ downtime_events : "para"
    shifts ||--o{ downtime_events : "durante"
    shifts ||--o{ incidents : "abre"
    shifts ||--|{ station_metrics : "por estação"
    stations ||--o{ station_metrics : ""
    incidents ||--|{ incident_stations : "envolve"
    stations ||--o{ incident_stations : ""
```

New: todas as entidades acima, num banco Postgres, com `game_id` em todas. One-way constraints: formato dos IDs (door 1), códigos de status (AD-003), chaves primárias `(game_id, id)`.

```mermaid
stateDiagram-v2
    [*] --> running : POST /games
    running --> running : POST /shifts (turno < último)
    running --> finished : POST /shifts roda o último turno
    state "Ordem" as O {
        [*] --> planned : POST /orders ou fase
        planned --> running : turno começa a produzi-la
        running --> completed : produzido ≥ quantidade
        planned --> cancelled : POST .../cancel, só ordem criada no PCP (Q4)
    }
```

Estação, por turno: `null` antes do primeiro turno, depois `ok` / `alert` / `stopped`, ou `idle` quando a linha não tem ordem no turno, recalculado no fim de cada turno só com o que aconteceu nele (critério 5). Paradas têm classe: `unplanned` (falha, emperramento) conta para status e incidente; `planned` (parada programada) não conta e sai do tempo planejado. Incidente: `open` ao ser criado; fechar entra com a decisão humana, numa feature posterior.

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /api/levels` | — | `[{level_id, available, shifts, difficulty}]` (`shifts` e `difficulty` `null` na fase bloqueada) | `200` | anyone (app local, sem login) |
| `POST /api/games` | `{level_id, seed?}` | estado do jogo | `201`, `422 level_not_found`, `422 level_not_available`, `422 invalid_request` | anyone |
| `GET /api/games/{game_id}` | — | estado do jogo | `200`, `404 game_not_found` | anyone |
| `POST /api/games/{game_id}/shifts` | — | estado do jogo depois do turno | `200`, `404 game_not_found`, `409 game_finished` | anyone |
| `GET /api/games/{game_id}/orders` | — | `[{order_id, sku_id, line_id, quantity, produced, status, position, cancellable}]`, por linha e posição, sem as `cancelled` (AD-019) | `200`, `404 game_not_found` | anyone |
| `POST /api/games/{game_id}/orders` | `{sku_id, line_id, quantity}` | ordem criada | `201`, `404 game_not_found`, `409 game_finished`, `422 sku_not_found`, `422 line_not_found`, `422 invalid_quantity` | anyone |
| `POST /api/games/{game_id}/orders/{order_id}/cancel` | — | ordem cancelada | `200`, `404 game_not_found`, `404 order_not_found`, `409 order_not_cancellable` | anyone |
| `GET /api/games/{game_id}/lots` | — | `[{lot_id, material, status, quantity, remaining, unit}]`, em ordem de chegada | `200`, `404 game_not_found` | anyone |

Estado do jogo: `{game_id, level_id, seed, status, shift_count, shifts_run, day, shift, last_shift_id, lines: [{line_id, oee, availability, performance, quality, scrap_rate, produced, stations: [{station_id, kind, status, downtime_min, symptom}]}], skus, open_incidents: [{incident_id, shift_id, station_ids, symptom}]}`. Erro sempre `{"error": {"code", "message", "details"}}` (door 3). `POST /orders` aceita qualquer número em `quantity` (`StrictInt | StrictFloat`) para que `0`, `-5` e `1.5` cheguem ao `sim/` e voltem como `422 invalid_quantity`; texto ou booleano é `422 invalid_request`. A PCP é a rota `/games/<game_id>/pcp`, aberta pelas abas Factory / PCP da barra de cima.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Formato dos IDs (AD-009; front, IA, evals e gabaritos vão depender dele) | `L1`; `L1-FORM` / `L1-FLOW` / `L1-INSP`; turno `D002-T1`; SKU `SKU-CHOC` / `SKU-MOR` / `SKU-BAUN`; `SM-D002-T1-L1`; `PO-0031`; `LOT-FILM-0042` (`DOUGH`, `FILL`, `FILM`, `BOX`); `DT-0117`; `INC-0009`; regex única `^[A-Z][A-Z0-9]*(-[A-Z0-9]+)+$` | inteiros autoincremento — um `42` de lote e um `42` de ordem ficam iguais, e a IA não saberia em que tabela procurar |
| 2. Formato de erro da API (AD-003) | `{"error": {"code": "<snake_case>", "message": "<en>", "details": {}}}`, inclusive para erro de validação do FastAPI | `{"detail": ...}` padrão do FastAPI — sem código estável para o front traduzir |
| 3. Contratos da API (AD-010) | modelos Pydantic expostos no OpenAPI; `web/src/api/schema.ts` gerado com `openapi-typescript`; `npm run check:api` falha se o arquivo gerado estiver desatualizado | tipos escritos à mão no front — divergem do back em silêncio |
| 4. Stack (AD-007) | Python 3.14 por `uv` (`pyproject.toml`, `.python-version` = `3.14`), FastAPI, `pytest`, `ruff`; front em `web/` com React + Vite + TypeScript + Tailwind v4 + react-i18next + TanStack Query, Vitest e Playwright + `@axe-core/playwright`; Node 24 LTS fixado em `.nvmrc` (Q6) | Python 3.12 (só correções de segurança); Node 20 do sistema (fora de suporte) |
| 5. Um banco Postgres para todos os jogos (AD-013, substitui a AD-008) | `DATABASE_URL`; schema `app` (tabela `games`, com a fase) e schema `mes` (tabelas do MES), fora do `public`; chaves `(game_id, id)`; migrações em `supabase/migrations/`; local e testes com `supabase db start` (Docker ligado) | um arquivo SQLite por jogo — a Vercel não guarda arquivos entre execuções (https://vercel.com/docs/functions/runtimes, lido em 2026-12-15) |
| 6. Layout do repositório | `sim/`, `api/`, `web/` na raiz (e `ai/` depois), como `docs/idea.md` §5; comandos: `uv run pytest`, `uv run ruff check`, `npm --prefix web run test`, `npm --prefix web run build`, `npm --prefix web run lint`, `npm --prefix web run e2e` | um pacote só misturando simulador e API — a IA vai importar `sim/` sem HTTP |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Escolher a fase e rodar turnos no modo simples (P1)

O João abre o app, começa a fase `film_lot_defect`, roda turnos e vê status, OEE, refugo e o incidente do turno 4.

**Acceptance Criteria**

1. WHEN `GET /api/levels` é chamado THEN o sistema SHALL devolver `200` com as 5 fases na ordem `film_lot_defect`, `changeover_micro_stops`, `dough_moisture`, `external_power_outage`, `inconclusive_data`; só a primeira com `available: true`, `shifts: 6`, `difficulty: 1`, e as outras com `available: false` e os dois campos `null`
2. WHEN `POST /api/games` recebe `{"level_id": "film_lot_defect"}` THEN o sistema SHALL devolver `201` com `game_id` de 12 caracteres hexadecimais, `status: "running"`, `day: 1`, `shift: null`, 2 linhas × 3 estações com `status: null`, `open_incidents: []`, e gravar o jogo no banco
   - sem `seed` → semente padrão da fase; `seed: 7` → 7; `seed: "x"` → `422 invalid_request`
3. IF `level_id` não existe THEN o sistema SHALL devolver `422 level_not_found` e não criar jogo; fase bloqueada → `422 level_not_available`, também sem jogo
4. WHEN dois jogos com a mesma fase e semente rodam os mesmos turnos com as mesmas ordens THEN o sistema SHALL produzir conteúdo idêntico em todas as tabelas do MES
   - mesma semente → idênticos, inclusive com os dois jogos rodados em processos Python diferentes; sementes 1 e 2 → produção diferente, e o problema plantado acontece no turno 4 nas duas
5. WHEN um turno termina THEN o sistema SHALL definir o status de cada estação só pelo que aconteceu nesse turno: `idle` se a linha não teve ordem (critério 32), senão `stopped` se a parada `unplanned` somar ≥ 60 min, senão `alert` se somar ≥ 15 min ou o refugo da estação for ≥ 3%, senão `ok`
   - 59 min → `alert`; 60 min → `stopped`; 0 min e refugo 3,0% → `alert`; 0 min e 2,9% → `ok`; parada `planned` de 120 min e nada mais → `ok`
6. The sistema SHALL calcular por linha e turno `availability = run_time / planned_time`, `performance = min(1, ideal_cycle_time × total_count / run_time)`, `quality = good_count / total_count`, `oee = availability × performance × quality`, arredondados a 4 casas, com parada `planned` fora de `planned_time`
   - 480 min planejados, 48 de parada `unplanned`, ideal 100 pacotes/min, 38 880 produzidos, 36 936 bons → `0.7695`; `planned_time` = 0 ou `total_count` = 0 → o indicador afetado e o OEE `null`, nunca erro
7. WHEN um turno termina com pelo menos uma estação `alert` ou `stopped` THEN o sistema SHALL abrir um único incidente `INC-NNNN` para esse turno, com todas as estações anormais e o sintoma dominante (`symptom`, código como `jam_seal`)
8. WHEN a fase `film_lot_defect` roda só com as ordens carregadas THEN os turnos 1 a 3 SHALL terminar com as 6 estações `ok` e sem incidente, e o turno 4 SHALL ter `L1-FLOW` e `L2-FLOW` em `alert` ou `stopped` com `jam_seal`, num só incidente, porque as duas linhas consomem `LOT-FILM-0042` nesse turno
   - vale para a semente padrão e para as sementes 1 e 2; sem abrir o PCP
9. The sistema SHALL gravar em `material_consumption` cada consumo de lote com ordem, linha, turno e quantidade, de modo que uma consulta pelo lote plantado devolva as ordens das duas linhas
10. IF o `game_id` não existe ou não tem o formato THEN as rotas de jogo SHALL devolver `404 game_not_found` sem criar jogo; dois jogos criados SHALL ter estados independentes, e o banco SHALL recusar uma linha de um jogo que aponte para registro de outro
    - `GET /api/games/abc` → 404; `GET /api/games/..%2Fetc` → 404
11. IF `POST /shifts` é chamado num jogo `finished` THEN o sistema SHALL devolver `409 game_finished` e não alterar o banco; o turno 6 SHALL deixar o jogo `finished`
12. WHEN dois `POST /shifts` chegam ao mesmo jogo ao mesmo tempo THEN o sistema SHALL processá-los um depois do outro, cada um avançando exatamente um turno
    - jogo no turno 5 de 6, dois pedidos juntos → um devolve o turno 6, o outro `409 game_finished`
13. The sistema SHALL emitir todo erro no formato da door 2, inclusive erro de validação do FastAPI (`422 invalid_request`) e erro inesperado (`500 internal_error`, sem stack trace na resposta); banco fora do ar → `503 database_unavailable`
14. WHEN o João abre o app sem jogo THEN o sistema SHALL mostrar a T0 Entrada com as 5 fases: a liberada com nome traduzido, turnos, dificuldade e o botão `Start`; as bloqueadas com nome, cadeado e sem botão; e o contador "1 / 5 available"; nunca uma tela em branco
15. WHEN o João usa `Start` numa fase THEN o sistema SHALL criar o jogo, ir para `/games/<game_id>` e mostrar a T1 Fábrica no modo simples: 2 linhas × 3 estações em caixas, cada uma com ícone + texto + cor de status (cor só no anormal, tons neutros no normal, "Not started" antes do primeiro turno), OEE, A × P × Q e refugo por linha, e `Day 1 · Shift —`
16. WHEN o João usa `Run shift` THEN o botão SHALL ficar desabilitado com indicação de progresso até a resposta, e a T1 SHALL mostrar o turno novo, os status, os números e o contador de dia/turno atualizados
17. WHILE há incidente aberto the T1 SHALL mostrar o painel de incidentes com ID, turno, estações e sintoma traduzido (`jam_seal` → "Seal jam" / "Emperramento na selagem")
18. WHEN o jogo fica `finished` THEN `Run shift` SHALL ficar desabilitado com a mensagem "Level complete" / "Fase concluída"
19. WHEN o João recarrega `/games/<game_id>` THEN o sistema SHALL mostrar o mesmo jogo no mesmo turno; `game_id` inexistente → mensagem "Game not found" com o caminho de volta à T0
20. IF a API não responde ou devolve erro THEN a tela SHALL mostrar a mensagem traduzida do `error.code` e a ação `Try again`, sem perder o que já estava na tela
21. The interface SHALL ter o seletor EN / PT-BR na barra de cima; a escolha fica no `localStorage`, muda o `<html lang>` e formata números com `Intl` (71.4% em `en`, 71,4% em `pt-BR`); padrão: idioma do navegador, senão `en`
22. The T0 e a T1 SHALL funcionar em 1440 px e 390 px sem rolagem horizontal; em 390 px `Run shift` fica fixo no rodapé e as linhas aparecem uma abaixo da outra
23. The teste Playwright SHALL rodar `@axe-core/playwright` na T0 e na T1 (antes e depois do turno 4), em `en` e `pt-BR`, com zero violações `serious` ou `critical`
24. The front SHALL ter todo texto visível em `t('chave')`: o lint `i18next/no-literal-string` passa e um teste confere que `en` e `pt-BR` têm as mesmas chaves
25. The front SHALL usar só o cliente gerado do OpenAPI (door 3), e `npm --prefix web run lint` SHALL falhar se `schema.ts` estiver desatualizado
26. The tema SHALL vir de `web/src/styles/theme.css`, traduzido dos tokens de `web/DESIGN.md` exportado do Stitch (Q5), e `npm --prefix web run lint` SHALL falhar com cor hex fora desse arquivo
38. The sistema SHALL gerar `jam_seal` na Flowpack de uma linha só no turno em que ela consome `LOT-FILM-0042`; nenhum outro lote FILM gera `jam_seal`
    - teste: para toda parada `jam_seal`, existe consumo de `LOT-FILM-0042` na mesma linha e turno
39. IF o processo cai durante `POST /api/games` THEN nenhum jogo incompleto SHALL ficar no banco: o jogo é gravado numa transação só

### S2: Planejar ordens no PCP (P1)

No PCP o João vê a fila de ordens de cada linha e os lotes, planeja ordens para os turnos seguintes e vê a produção segui-las.

**Acceptance Criteria**

27. WHEN `POST /orders` recebe `{sku_id, line_id, quantity}` válido num jogo `running` THEN o sistema SHALL criar `PO-NNNN` em `planned`, no fim da fila da linha, e devolver `201`
    - `quantity` 0, negativa ou não inteira → `422 invalid_quantity`; `SKU-XYZ` → `422 sku_not_found`; `L9` → `422 line_not_found`; jogo `finished` → `409 game_finished`
28. WHEN um turno roda THEN o motor SHALL produzir as ordens da fila de cada linha em ordem, passando para a próxima quando a atual atinge a quantidade, e marcar `running` / `completed`
    - ordem de 20 000 e capacidade de ~38 000 no turno → completa e a sobra vai para a próxima; quantidade maior que o turno → continua `running` no turno seguinte
29. The sistema SHALL NOT alterar turnos já rodados ao criar uma ordem: só os turnos seguintes produzem a ordem nova
30. WHEN dois jogos com a mesma semente recebem as mesmas ordens nos mesmos momentos THEN os resultados SHALL ser idênticos (critério 4 com ordens)
31. WHEN duas ordens são criadas ao mesmo tempo no mesmo jogo THEN o sistema SHALL gravar as duas com IDs e posições diferentes
32. WHEN a fase começa THEN as ordens carregadas SHALL cobrir os turnos 1 a 4 de cada linha e não podem ser canceladas (Q2); uma linha sem ordem no turno SHALL ficar parada sem abrir incidente, com esse tempo fora de `planned_time` e as estações em `idle` ("No order" / "Sem ordem")
    - entra na S1: sem PCP, os turnos 5 e 6 rodam com as duas linhas `idle`
33. WHEN um turno consome material THEN o sistema SHALL tirar os lotes liberados de cada material em ordem de chegada (FIFO, Q3), e `GET /lots` SHALL mostrar `released` / `in_use` / `consumed` e o saldo; FILM é consumido em rolos: cada linha que produz no turno usa um rolo do lote FILM liberado mais antigo, e cada lote FILM da fase tem 2 rolos
    - fase `film_lot_defect`: `LOT-FILM-0039` a `0041` nos turnos 1 a 3, `LOT-FILM-0042` nas duas linhas no turno 4
34. WHEN o João abre o PCP pela barra de cima THEN o sistema SHALL mostrar a fila de ordens por linha (ID, SKU, quantidade, produzido, status) e a tabela de lotes, com estado vazio "No orders planned" / "Nenhuma ordem planejada"
35. WHEN o João preenche SKU, linha e quantidade e usa `Plan order` THEN o sistema SHALL mostrar a ordem nova no fim da fila daquela linha; erro de validação → mensagem traduzida junto do campo, sem perder o que foi digitado
36. WHEN o João usa `Cancel` numa ordem `planned` criada no PCP THEN `POST .../orders/{order_id}/cancel` SHALL marcá-la `cancelled` e tirá-la da fila, com a mesma trava do avanço de turno; ordem carregada pela fase, `running`, `completed` ou `cancelled` → `409 order_not_cancellable`, e a tela não mostra `Cancel` para ela (Q4)
    - cancelamento e `POST /shifts` juntos na mesma ordem → ou ela é cancelada antes do turno e não produz, ou o turno a produz e o cancelamento recebe `409`
37. The PCP SHALL atender os critérios 20 a 24 (erro, idioma, 1440/390, axe, i18n)

## Out of scope

| Excluded | Why |
| --- | --- |
| Qualquer IA: ferramentas read-only, triagem, dossiê, modelo local ou pago, evals | user: "por enquanto nao quero nem olhama nem modelo pago primeiro vamos estruturar a base"; próxima feature |
| Outras fases (queda de energia, dados inconclusivos, cenários 2, 3 e 5) | base com um cenário jogável; as outras aparecem bloqueadas na T0 e entram com a IA, que precisa delas para os evals |
| T2 Máquina, T4 Rastreio de lote, placar, conquistas | `docs/frontend.md` S3/S4; os dados já ficam gravados (critério 9) |
| Decisão humana e fechar incidente | depende do dossiê da IA |
| Diorama, mascote, tema escuro, som, animação | `docs/frontend.md` S5/S6: modo simples primeiro |
| Editar uma ordem planejada | cancelar e criar outra cobre o caso (Q4) |
| Docker, deploy, autenticação | app local, um jogador |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| O que entra na base | simulador + schema MES + API + modo simples (T0, T1) + PCP; nada de IA | recomendação aceita | y |
| Como o João participa | uma fatia por vez; ao fim de cada uma, explicação do que foi feito, por que e onde está no código; a próxima só começa quando o João disser que entendeu; regras de domínio são dele | recomendação aceita; objetivo de aprendizado | y |
| Front junto desde a S1 | T0 + T1 no modo simples na S1 | recomendação aceita | y |
| PCP | fase começa com ordens e lotes carregados; criar ordens é a S2 | recomendação aceita; nome "PCP" do João (AD-006) | y |
| Stack | Python 3.14 + `uv` + FastAPI + Postgres (Supabase na nuvem, Docker no Mac) | user: "Sim, 3.14"; "pode trocar" | y |
| Regras do jogo | uma fase (`film_lot_defect`), 6 turnos, problema no turno 4, `stopped` ≥ 60 min, `alert` ≥ 15 min ou refugo ≥ 3%, um incidente automático por turno anormal | recomendação aceita | y |
| Ordens da fase e linha sem ordem | ordens carregadas cobrem turnos 1–4 e não podem ser canceladas; nos turnos 5–6 o João planeja no PCP; linha sem ordem fica `idle`, fora do tempo planejado, sem incidente | garante o incidente do turno 4 sem depender do PCP e dá sentido ao PCP depois dele; falta de demanda não é perda de OEE | y |
| Alocação de lotes | automática, FIFO por material (FILM em rolos, 2 por lote), só leitura no PCP; alocação manual depois | garante que o cenário plantado aconteça e que o defeito venha do lote; diverge do `idea.md` ("aloca lotes") | y |
| Cancelar ordem | só ordem `planned` criada no PCP pode ser cancelada; sem edição | o mínimo para corrigir um erro de planejamento | y |
| Tema visual | o design é feito no Stitch do João antes do front da S1; `web/DESIGN.md` exportado e revisado (`docs/frontend.md` §4.2) entra antes da tela; o modo simples segue ISA-101 (neutro no normal, cor só no anormal) | user: "vamos fazer o design no meu stitch. o mcp já está conectado" | y |
| Node | Node 24 LTS fixado em `.nvmrc`; o João instala (o Python 3.14 o `uv` baixa sozinho) | o Node 20 instalado está fora de suporte | y |
| CI | nenhuma por enquanto: as checagens rodam em `uv run pytest`, `uv run ruff check` e `npm --prefix web run lint` antes de cada commit | CI exige push, que precisa do seu ok; entra quando o repositório for publicado | y - consequência do fluxo do tlc-spec-lean |

**Open questions:** none - all resolved or logged above.

## Answers

- Escopo e participação - user: "só fiquei em duvida na 5, as outras pode serguir recomendações, ja existe uma versão de python 3.13 mas nao sei pq vc preferiu a 3.12. ela é mais estavel?" - Assumptions (base, participação, front na S1, PCP, regras do jogo); criteria 1–8, 32
- Stack - user: "Sim, 3.14" - Landing door 4, AD-007
- PCP e IA - user: "o "pcp" é o nome do local de planejamento de ordens etc. por enquanto nao quero nem olhama nem modelo pago primeiro vamos estruturar a base. se não a gente naão avança." - AD-006, criteria 34–36, Out of scope (IA)
- Q5 tema - user: "vamos fazer o design no meu stitch. o mcp já está conectado" - criterion 26, Assumptions (tema visual); sem diferença do `docs/frontend.md`
- Q1, Q2, Q3, Q4, Q6 (must never, ordens da fase, lotes FIFO, cancelar ordem, Node 24) - user: "Sigo as recomendações" - Must never (6 linhas como estão), criteria 32, 33, 36, 38, AD-011, Landing door 4
- Objetivo - user: "O MAIOR OBJETIVO DESSE PROJETO É EU APRENDER OS CONCEITOS DE IA E TER UMA APLICAÇÃO QUE EU ENTENDA. DE NADA ADIANTAR EU TE DELEGAR ALGO QUE EU NAO SAIBA O QUE ESTOU FAZENDO NEM COMO FOI APLICADO NO MEU PROJETO" / "não é porque eu to fazendo pra aprender que eu vou fazer mal feito." - Assumptions (participação)

## Differences from the source

| Source shows | Product shows | Confirmed |
| --- | --- | --- |
| `docs/idea.md`: schema MES em SQLite, Postgres opcional no futuro | Postgres desde a base | y - AD-013 |
| `docs/frontend.md` T3 "Almoxarifado (ordens e lotes)" | ordens são planejadas no **PCP**; lotes aparecem no PCP como tabela | y - AD-006 |
| `docs/idea.md` §3 item 1: "O usuário cria ordens de produção, aloca lotes de material" | lotes alocados automaticamente por FIFO na base | y - AD-011 |

## Sources

- `docs/idea.md` - binding - fábrica, SKUs, linhas, estações, materiais, cenário 1, schema MES inicial, arquitetura
- `docs/frontend.md` - binding - modo simples primeiro, T0/T1/T3, estados (§2.3), i18n (§4.5), contrato via OpenAPI (§4.4), critério de pronto (§7)
- `web/DESIGN.md` (2026-12-15) - binding - tokens e componentes do modo simples; os prints ficam no Stitch e são inspiração de layout (`docs/frontend.md` §8 item 4)
- `.specs/STATE.md` AD-001 a AD-013
- `.specs/features/backend-phase-1/plan.md` - non-binding - plano anterior, suspenso; a parte de IA volta na próxima feature
