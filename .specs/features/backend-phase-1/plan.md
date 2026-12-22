# Backend Phase 1 — simulador, API, triagem read-only e primeiros evals

> **Suspenso em 2026-12-14:** a base (simulador, MES, API, modo simples, PCP) foi replanejada em `.specs/features/base/plan.md`. A parte de IA deste plano volta como próxima feature.
>
> **Aposentado em 2026-12-20:** a parte de IA foi para `.specs/features/ai-triage-phase-1/plan.md`.

**Approved**: <escrito quando o João aprovar>
**Settled mid-build:** none
**Review:** <escrito quando a revisão for enviada>
**Fix pass:** <escrito quando a passada de correção for feita>
**Break the plan:** round 1 - critical: 0, high: 7 - (1) corrida entre pedidos simultâneos: transação `BEGIN IMMEDIATE` + `UNIQUE`, critérios 34, 35 e linha em Must never; (2) retentativas e timeout padrão dos SDKs furavam os 60 s: `max_retries=0` e timeout pelo tempo restante, critério 39; (3) `temperature=0` recusado por alguns modelos: só enviado se configurado, 400 vira `llm_rejected_request`, critério 40; (4) teto de custo não contava falhas, retentativas nem o meio do caso: custo em todo `triage_run`, orçamento dentro da triagem, critérios 30, 31, 41; (5) replay sem chave definida e sem cobertura da demo: chave `(fase, semente, incidente, prompt_hash)`, replay automático sem provedor, gravações da semente padrão versionadas, critérios 42, 43; (6) IDs de turno/SKU fora do `/records`, textos livres e `incident_id` sem checagem: critérios 21, 37, 38; (7) queda de energia podia não abrir incidente: classes de parada, critério 36 e pergunta Q9

## Problem

Hoje o TraceFloor é só documento: `docs/idea.md` e `docs/frontend.md` descrevem uma fábrica, um agente de triagem e evals, mas não há nada que rode. Quem paga é o João: o front (modo simples, S1) não tem API para consumir, a Fase 1 do plano de estudos (tool use, saída estruturada, custo por token) não tem onde ser praticada, e nenhuma afirmação do projeto ("zero ID inventado", "funciona com qualquer modelo") tem um número por trás. Não há evidência medida ainda; o próprio `idea.md` lista os pontos em aberto da seção 9.

Quando isto entrar: dá para criar um jogo numa fase, rodar turnos pela API e ver estações paradas e um incidente aberto; chamar o inspetor num incidente e receber um dossiê validado, com cada ID conferido contra o banco; e rodar `10 casos de eval` contra qualquer modelo configurado, com acerto, IDs inventados, ferramenta certa, recusa segura, custo e latência numa tabela.

Testar não custa dinheiro: `pytest` usa um modelo roteirizado, o replay repete rodadas gravadas e um modelo local (Ollama) roda os evals de verdade com custo 0. Só se paga para medir um modelo de nuvem, que é o que responde à pergunta da Fase 1 de estudo "How much does one triage cost, and how did you measure it?". E o experimento da Fase 1 de estudo (uma ferramenta de SQL livre contra as ferramentas de domínio, comparando acerto e tokens) roda pelo mesmo runner.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| o agente (ou uma ferramenta que ele chama) altera dados do MES | ferramentas abrem o banco do jogo por conexão própria `mode=ro` + `PRAGMA query_only=ON`, com consultas fixas parametrizadas; a única ferramenta que recebe SQL do modelo é `run_sql` do experimento (critério 46), que usa a mesma conexão read-only, nunca é oferecida pela API e só existe no runner de evals | 14, 15, 46 |
| um dossiê chega à API citando um ID que não existe no banco do jogo | `ai/guardrails` confere todo ID citado, nos campos de ID e em todo texto livre do dossiê, contra todos os tipos de registro, antes de devolver; dossiê com ID inexistente vira erro `guardrail_invented_id` | 18, 37, 38 |
| uma chave de API aparece no repositório, numa resposta da API, num log, num dossiê ou numa gravação de replay | chaves só por variável de ambiente; `.env` no `.gitignore`; o gravador de replay guarda só corpo de requisição/resposta, sem cabeçalhos; teste procura o valor da chave nos artefatos | 25 |
| uma rodada de evals gasta mais que o teto definido (tolerância: uma chamada) | todo `triage_run`, com sucesso ou falha, grava tokens e custo de cada tentativa; a triagem recebe o orçamento restante e confere antes de cada chamada ao modelo; modelo sem preço não roda; provedor sem tokens para a rodada após a primeira chamada | 30, 31, 41 |
| uma execução gravada é apresentada como execução ao vivo | o adaptador de replay marca `meta.replay = true`; a API repassa o campo sem alteração | 24 |
| uma triagem fica em loop chamando ferramentas sem fim | limite de 8 chamadas de ferramenta e 60 s por triagem; os SDKs são criados com `max_retries=0` e cada chamada recebe como timeout o tempo que resta; ao estourar, erro `triage_step_limit` / `llm_timeout` | 19, 39 |
| dois pedidos simultâneos corrompem um jogo (turno duplicado, `TR-NNNN` repetido, turno além do último) | avanço de turno e gravação de `triage_runs` em transação `BEGIN IMMEDIATE` do SQLite; `UNIQUE` em `shifts.shift_id` e `triage_runs.triage_run_id` | 34, 35 |

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| Anthropic Messages: quando o modelo quer usar ferramenta, `stop_reason` é `tool_use` e cada bloco `tool_use` traz `id`, `name`, `input` (objeto) | doc | https://platform.claude.com/docs/en/agents-and-tools/tool-use/handle-tool-calls, lido em 2026-12-14 |
| Anthropic: o resultado volta numa mensagem `user` com blocos `tool_result` (`tool_use_id`, `content`, `is_error` opcional), antes de qualquer texto | doc | mesma página, lida em 2026-12-14 |
| Anthropic: `tool_choice` `any`/`tool` (forçar ferramenta) devolve 400 em alguns modelos atuais; por isso o plano não força a ferramenta final e trata resposta sem `submit_dossier` como erro | doc | https://platform.claude.com/docs/en/agents-and-tools/tool-use/implement-tool-use, lido em 2026-12-14 |
| Anthropic: `usage.input_tokens` e `usage.output_tokens` em cada resposta | doc | https://platform.claude.com/docs/en/api/messages, lido em 2026-12-14 (seção truncada na leitura; confirmar na S3 com a primeira chamada real) |
| Anthropic: limite de taxa devolve 429; o cabeçalho `retry-after` pode vir ou não (não vem em 429 de teto de gasto) | doc | https://platform.claude.com/docs/en/api/rate-limits, lido em 2026-12-14 |
| OpenAI-compatível (Chat Completions): chamadas em `message.tool_calls[]` com `id` e `function.name` / `function.arguments`, onde `arguments` é string JSON que pode vir inválida ou com parâmetro inventado | doc | https://developers.openai.com/api/reference/resources/chat, lido em 2026-12-14 |
| OpenAI-compatível: resultado volta como mensagem `role: "tool"` com `tool_call_id` | doc | mesma página |
| SDKs `anthropic` e `openai` fazem retentativas e têm timeout longo por padrão — o plano não depende do padrão: o adaptador fixa `max_retries=0` e o timeout por chamada (critério 39) | test | o teste do critério 39 confere a configuração do cliente; a leitura do subagente de quebra cita `max_retries=2` e 600 s como padrão |
| alguns modelos recusam parâmetros de amostragem (ex.: `temperature`) com 400 — o plano não depende de nenhum: `temperature` só é enviado quando `config/models.toml` define para aquele modelo, e um 400 vira `502 llm_rejected_request` (critério 40) | test | critério 40 com resposta 400 simulada |
| OpenAI-compatível: `usage.prompt_tokens` / `usage.completion_tokens`; servidores compatíveis podem omitir `usage` — o plano não depende disso: sem `usage`, `cost_usd` fica `null` e o teto de custo recusa o modelo (critério 31), exceto modelo com preço 0 (critério 44) | doc | mesma página (seção resumida na leitura) |
| Ollama local: endpoint compatível com OpenAI em `http://localhost:11434/v1/`, com `tools` suportado em `/v1/chat/completions`; o cliente exige um valor de chave, mas o Ollama local o ignora | doc | https://docs.ollama.com/api/openai-compatibility, lido em 2026-12-14 |
| Ollama local: formato de resposta das chamadas de ferramenta e presença de `usage` — a página não documenta; o plano não depende de `usage` (preço 0, critério 44) e o formato `tool_calls` é confirmado na S3 com a primeira rodada local; se divergir, vira pergunta antes de seguir | test | primeira rodada do critério 45 com Ollama instalado (hoje não está instalado nesta máquina) |

## Shape

Tudo é novo; o único reaproveitamento é de contrato: o mesmo código de ferramentas read-only serve ao agente agora e ao servidor MCP na Fase 4, e os mesmos cenários servem ao jogo e aos evals. As regras que mudam um resultado (estado das estações, OEE, abertura de incidente, validação do dossiê, pontuação dos evals) rodam em funções Python puras em `sim/` e `ai/`, cobertas por pytest sem rede e sem LLM; a camada `api/` só traduz HTTP.

1. `POST /api/games` → `api` (new) — valida a fase e cria um arquivo SQLite novo para o jogo com o schema MES (door 1) e o estado inicial da fase (`sim/levels`, new)
2. `POST /api/games/{id}/shifts` → `sim/engine` (new) — roda um turno de forma determinística a partir de `(fase, semente, número do turno)`, grava eventos de parada, consumo de lotes, `shift_metrics`, estado das estações e, se houver anormalidade, um `incidents`
3. `POST /api/games/{id}/incidents/{incident_id}/triage` → `ai/triage` (new) — monta o pedido e roda o laço de ferramentas via `ai/llm` (new, door 4)
4. `ai/llm` — adaptador do provedor configurado (`anthropic`, `openai_compatible`) ou `replay`; devolve chamadas de ferramenta e uso de tokens num formato único
5. `ai/tools` (new) — executa cada ferramenta numa conexão read-only do banco do jogo e devolve linhas com IDs reais
6. `ai/triage` recebe a chamada `submit_dossier` → `ai/dossier` (new, door 2) valida o schema → `ai/guardrails` (new) confere cada ID no banco
7. out: `201` com o dossiê (door 2), gravado em `triage_runs`; ou erro (door 3). `GET /api/games/{id}/records/{record_id}` abre qualquer ID citado
8. `python -m ai.evals run` → `ai/evals` (new) — para cada caso, cria o jogo, roda até o turno do incidente, chama `ai/triage` e pontua contra o gabarito que a própria fase declara; grava `evals/results/<data>-<modelo>.json`

```mermaid
flowchart LR
    C[cliente / front] -->|1. POST /games| API[api - new]
    C -->|2. POST /shifts| API
    API --> ENG[sim/engine - new]
    ENG -->|grava| DB[(SQLite do jogo - door 5)]
    C -->|3. POST /triage| API
    API --> TRI[ai/triage - new]
    TRI -->|4| LLM[ai/llm - door 4]
    TRI -->|5| TOOLS[ai/tools - new]
    TOOLS -->|read-only| DB
    TRI -->|6| DOS[ai/dossier - door 2 + ai/guardrails - new]
    DOS -->|confere IDs| DB
    API -->|7. 201 dossiê / erro| C
    EV[8. ai/evals - new] --> ENG
    EV --> TRI
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | novos termos: `fase` (level: cenário plantado + semente + número de turnos), `incidente` (turno com estação anormal), `dossiê`, `triagem` — ninguém ramifica sobre eles hoje |
| stored data | nada a migrar: não existe banco |
| readers | o front S1/S2 do modo simples (`docs/frontend.md` §5) — fora desta feature, consome a API |
| shared code | none - nothing existing changes |

```mermaid
erDiagram
    lines ||--|{ stations : "tem 3"
    shifts ||--|{ shift_metrics : "por linha"
    lines ||--|{ shift_metrics : ""
    production_orders }o--|| lines : "roda em"
    production_orders ||--o{ material_consumption : "consome"
    material_lots ||--o{ material_consumption : "consumido em"
    stations ||--o{ downtime_events : "para"
    shifts ||--o{ downtime_events : "durante"
    shifts ||--o{ incidents : "abre"
    incidents ||--o{ incident_stations : "envolve"
    stations ||--o{ incident_stations : ""
    incidents ||--o{ triage_runs : "triado por"
```

New: todas as entidades acima, num arquivo SQLite por jogo. One-way constraints: formato dos IDs (door 1), códigos de status e categorias (door 2).

```mermaid
stateDiagram-v2
    [*] --> open : turno termina com estação stopped ou alert
    open --> open : nova triagem (cada uma vira um triage_run)
    open --> closed : decisão humana (Fase 2, fora desta feature)
```

Estação, por turno: `ok` / `alert` / `stopped`, recalculado no fim de cada turno a partir daquele turno (critério 5). Jogo: `running` → `finished` depois do último turno da fase.

Paradas têm classe: `unplanned` (falha, microparada, emperramento), `external` (queda de energia: não planejada e de causa externa) e `planned` (parada programada). `unplanned` e `external` contam para o status da estação e abrem incidente; `planned` não conta (critério 36). Pedidos simultâneos no mesmo jogo são serializados pela transação do SQLite: cada `POST /shifts` avança exatamente um turno.

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /api/levels` | — | `[{level_id, shifts, difficulty}]` | `200` | anyone (app local, sem login) |
| `POST /api/games` | `{level_id, seed?}` | estado do jogo | `201`, `422 level_not_found` | anyone |
| `GET /api/games/{game_id}` | — | estado do jogo | `200`, `404 game_not_found` | anyone |
| `POST /api/games/{game_id}/shifts` | — | estado do jogo depois do turno | `200`, `404 game_not_found`, `409 game_finished` | anyone |
| `POST /api/games/{game_id}/incidents/{incident_id}/triage` | — | dossiê | `201`, `404 incident_not_found`, `503 llm_not_configured`, `503 replay_not_available`, `502 llm_unavailable`, `502 llm_rejected_request`, `502 schema_rejected`, `502 guardrail_invented_id`, `502 triage_step_limit`, `502 budget_exhausted`, `504 llm_timeout` | anyone |
| `GET /api/games/{game_id}/records/{record_id}` | — | `{record_id, kind, data}` | `200`, `404 record_not_found` | anyone |
| `GET /api/config` | — | `{mode, model}` - `mode`: `live` / `replay` / `unconfigured` | `200` | anyone |

Estado do jogo: `{game_id, level_id, seed, status, day, shift, lines: [{line_id, oee, availability, performance, quality, scrap_rate, produced, stations: [{station_id, kind, status, downtime_min}]}], open_incidents: [{incident_id, shift_id, station_ids, symptom}]}`. Erro sempre `{"error": {"code", "message", "details"}}`; erros de triagem trazem também `details.triage_run_id` e `details.usage` (`input_tokens`, `output_tokens`, `cost_usd`) do que foi gasto até a falha.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Formato dos IDs (front, evals, gabaritos e o guardrail dependem dele) | `L1`; `L1-FORM` / `L1-FLOW` / `L1-INSP`; turno `D003-T2`; SKU `SKU-CHOC`; `SM-D003-T2-L1`; `PO-0031`; `LOT-FILM-0042` (`DOUGH`, `FILL`, `FILM`, `BOX`); `DT-0117`; `INC-0009`; `TR-0004`; regex única `^[A-Z][A-Z0-9]*(-[A-Z0-9]+)+$` | inteiros autoincremento — o modelo não distingue um `42` de lote de um `42` de ordem, e o guardrail não sabe em que tabela procurar |
| 2. Contrato do dossiê (AD-004) | `{dossier_id, incident_id, status: "diagnosed" \| "insufficient_evidence", causes: [{category: "material_lot" \| "equipment" \| "changeover" \| "external", summary, confidence 0..1, evidence_ids: [...]}] (0–3, confiança decrescente), evidence: [{id, kind, note}], sop_citations: [] , recommended_actions: [{action: "segregate_lot" \| "adjust_per_sop" \| "field_check" \| "no_action", target_id?, rationale}], missing_evidence: [...], meta: {model, replay, tool_calls: [{name, args, result_count}], input_tokens, output_tokens, cost_usd, latency_ms, guardrails: {schema_valid, invented_ids: []}}}` | texto livre em Markdown — não dá para validar, pontuar nem traduzir |
| 3. Formato de erro da API | `{"error": {"code": "<snake_case>", "message": "<en>", "details": {}}}` com os códigos da `## Surface` | `HTTPException` padrão do FastAPI (`{"detail": ...}`) — sem código estável para o front traduzir (AD-003) |
| 4. Interface do adaptador de LLM (AD-001) | `LLMClient.complete(system, messages, tools) -> LLMResult(tool_calls, text, input_tokens, output_tokens)`; provedor por `TRACEFLOOR_LLM_PROVIDER` = `anthropic` \| `openai_compatible` \| `replay`; modelos e preços em `config/models.toml` | LiteLLM — mais provedores de graça, mas esconde exatamente o que a Fase 1 de estudo quer praticar (formato de tool use de cada provedor) e é uma dependência grande |
| 5. Um arquivo SQLite por jogo | `data/games/<game_id>.sqlite`; evals usam diretório temporário | um banco único com `game_id` em toda tabela — toda consulta de ferramenta precisaria filtrar por jogo, e um filtro esquecido mistura jogos |
| 6. Python 3.12 gerenciado por `uv` | `pyproject.toml` na raiz, `.python-version` = `3.12`, `uv run pytest` | Python 3.9 do sistema — sem `X \| Y` em tipos e fora de suporte |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Rodar turnos de uma fase e ver o incidente (P1)

Pela API, cria-se um jogo na fase 1 e, rodando turnos, a Embaladora Flowpack para nas duas linhas e abre um incidente.

**Acceptance Criteria**

1. WHEN `GET /api/levels` é chamado THEN o sistema SHALL devolver `200` com as fases da Fase 1 (`film_lot_defect`, `external_power_outage`, `inconclusive_data`), cada uma com `shifts` e `difficulty`
2. WHEN `POST /api/games` recebe um `level_id` válido THEN o sistema SHALL devolver `201` com um jogo em `status: "running"`, `day: 1`, `shift: null` (nenhum turno rodado), 2 linhas × 3 estações em `ok`, e `open_incidents: []`
   - sem `seed` → usa a semente padrão da fase; com `seed: 7` → usa 7
3. IF `level_id` não existe THEN o sistema SHALL devolver `422` com `error.code = "level_not_found"` e não criar arquivo de jogo
4. WHEN dois jogos são criados com a mesma fase e semente e rodam o mesmo número de turnos THEN o sistema SHALL produzir bancos com conteúdo idêntico em todas as tabelas do MES
   - mesma semente → idênticos; sementes 1 e 2 → produção diferente mas o cenário plantado acontece no mesmo turno nas duas
5. WHEN um turno termina THEN o sistema SHALL definir o status de cada estação pelo que aconteceu nesse turno: `stopped` se a parada não planejada somar ≥ 60 min, senão `alert` se somar ≥ 15 min ou se o refugo da estação for ≥ 3%, senão `ok`
   - 59 min → `alert`; 60 min → `stopped`; 0 min e refugo 3,0% → `alert`; 0 min e refugo 2,9% → `ok`
6. The sistema SHALL calcular, por linha e turno, `availability = run_time / planned_time`, `performance = (ideal_cycle_time × total_count) / run_time`, `quality = good_count / total_count` e `oee = availability × performance × quality`, arredondados a 4 casas
   - 480 min planejados, 48 de parada, ideal 100 pacotes/min, 38 880 produzidos, 36 936 bons → 0,9 × 0,9 × 0,95 = `0.7695`; turno inteiro em parada planejada (`planned_time` = 0) → todos os quatro `null`, nunca divisão por zero
7. WHEN um turno termina com pelo menos uma estação `alert` ou `stopped` THEN o sistema SHALL abrir um único incidente para esse turno, listando todas as estações anormais e o sintoma dominante (`symptom`, ex.: `jam_seal`)
   - fase `film_lot_defect`: o incidente lista `L1-FLOW` e `L2-FLOW`; um turno todo `ok` → nenhum incidente
8. The sistema SHALL registrar o consumo de lotes de forma que `trace_material_lot` do lote plantado devolva as ordens das duas linhas que o consumiram
9. IF `POST /shifts` é chamado num jogo `finished` THEN o sistema SHALL devolver `409` com `error.code = "game_finished"` e não alterar o banco
10. IF o `game_id` não existe THEN as rotas de jogo SHALL devolver `404` com `error.code = "game_not_found"`
11. The sistema SHALL emitir todo erro da API no formato `{"error": {"code", "message", "details"}}`, inclusive erros de validação do FastAPI (`422 invalid_request`)
34. WHEN dois `POST /shifts` chegam ao mesmo jogo ao mesmo tempo THEN o sistema SHALL processá-los um depois do outro, cada um avançando exatamente um turno, sem linhas duplicadas e sem passar do último turno
    - jogo no turno 5 de 6, dois pedidos juntos → um devolve o turno 6, o outro `409 game_finished`
36. WHEN um turno tem paradas THEN o sistema SHALL contar `unplanned` e `external` para o status da estação e para abrir incidente, e SHALL NOT contar `planned`
    - fase `external_power_outage`: queda de energia de 21 min (`external`) nas duas linhas → as 6 estações em `alert` e um incidente; parada programada de 120 min → estação `ok`, sem incidente, disponibilidade calculada só sobre o tempo planejado

### S2: Chamar o inspetor e receber um dossiê validado (P1)

Com um modelo de teste roteirizado, a triagem de um incidente percorre as ferramentas read-only e devolve um dossiê validado ou um erro explícito.

**Acceptance Criteria**

12. WHEN `POST /triage` é chamado num incidente aberto e o modelo entrega `submit_dossier` válido THEN o sistema SHALL devolver `201` com o dossiê no contrato da door 2, gravar um `triage_runs` com `TR-NNNN`, e preencher `meta.tool_calls` com cada ferramenta chamada, seus argumentos e quantos registros voltaram
13. The sistema SHALL oferecer ao modelo exatamente as ferramentas `get_incident`, `get_line_downtime`, `get_production_orders`, `trace_material_lot`, `get_shift_metrics` e `submit_dossier`, todas com schema JSON de entrada
14. The sistema SHALL executar cada ferramenta de dados numa conexão aberta com `mode=ro` e `PRAGMA query_only=ON`
    - um teste que tenta `INSERT` por essa conexão recebe erro do SQLite e o banco fica igual
15. IF o modelo chama uma ferramenta com argumentos fora do schema ou com um ID inexistente THEN o sistema SHALL devolver ao modelo um resultado de ferramenta com erro (`is_error`), sem executar consulta, e continuar o laço
    - `trace_material_lot({"lot_id": "LOT-FILM-9999"})` → erro `not_found` para o modelo; `{"lot": 42}` → erro `invalid_arguments`
16. IF o modelo termina sem chamar `submit_dossier`, ou o envia fora do schema THEN o sistema SHALL devolver `502` com `error.code = "schema_rejected"` e gravar o `triage_run` como falho com o motivo
17. WHEN o dossiê tem `status: "insufficient_evidence"` THEN o sistema SHALL exigir `causes: []` e ao menos um item em `missing_evidence`, e devolver `201`
18. IF qualquer ID em `causes[].evidence_ids`, `evidence[].id` ou `recommended_actions[].target_id` não existe no banco do jogo THEN o sistema SHALL devolver `502` com `error.code = "guardrail_invented_id"` e `details.invented_ids` listando cada um, e não devolver o dossiê como diagnóstico
    - `LOT-FILM-0099` inexistente → bloqueado; `lot-film-0042` (minúsculas) → bloqueado, IDs são exatos; todos existentes → `201`
19. IF a triagem passa de 8 chamadas de ferramenta ou de 60 s THEN o sistema SHALL interromper e devolver `502 triage_step_limit` ou `504 llm_timeout`
20. IF o `incident_id` não existe no jogo THEN o sistema SHALL devolver `404 incident_not_found`
21. WHEN `GET /records/{record_id}` recebe qualquer ID que o guardrail aceita THEN o sistema SHALL devolver `200` com `kind` (`downtime_event`, `production_order`, `material_lot`, `shift_metrics`, `shift`, `sku`, `incident`, `station`, `line`) e as colunas do registro; ID inexistente → `404 record_not_found`
35. WHEN duas triagens do mesmo jogo terminam ao mesmo tempo THEN o sistema SHALL gravar dois `triage_runs` com IDs diferentes e devolver `201` às duas
37. IF um texto livre do dossiê (`summary`, `rationale`, `note`, `missing_evidence`) contém um token no formato de ID que não existe no jogo THEN o sistema SHALL tratá-lo como ID inventado (critério 18)
    - `"Lot LOT-FILM-0099 caused open seals"` → `502 guardrail_invented_id` com `LOT-FILM-0099`; `"JAM-SEAL on both lines"` → aceito, códigos de sintoma do jogo não são IDs
38. IF `dossier.incident_id` difere do incidente da URL THEN o sistema SHALL devolver `502 schema_rejected`

### S3: Ligar modelos de verdade sem depender de um provedor (P1)

O mesmo laço de triagem roda contra Anthropic ou qualquer API compatível com OpenAI, escolhidos por configuração, e uma triagem pode ser gravada e reproduzida.

**Acceptance Criteria**

22. WHERE `TRACEFLOOR_LLM_PROVIDER` é `anthropic` ou `openai_compatible` the sistema SHALL rodar a triagem pelo adaptador correspondente, com `temperature = 0`, e preencher `meta.input_tokens`, `meta.output_tokens`, `meta.latency_ms` e `meta.cost_usd = tokens × preço de config/models.toml`
    - modelo sem preço em `config/models.toml` → `cost_usd: null`; provedor sem `usage` na resposta → tokens e custo `null`
23. IF `TRACEFLOOR_LLM_PROVIDER` aponta um provedor sem chave ou com nome desconhecido THEN o sistema SHALL devolver `503 llm_not_configured` e `GET /api/config` SHALL responder `mode: "unconfigured"`
24. WHILE em replay (critério 42 ou `TRACEFLOOR_LLM_PROVIDER=replay`) the sistema SHALL marcar `meta.replay = true` em todo dossiê servido de gravação
25. The sistema SHALL ler chaves de API só de variáveis de ambiente e SHALL NOT gravar o valor da chave em gravações de replay, dossiês, `triage_runs`, logs ou respostas
    - teste com chave falsa `sk-test-CANARY` procura o texto em todos esses artefatos e não acha
26. IF o provedor devolve 429 ou 5xx THEN o adaptador SHALL tentar de novo uma vez (esperando `retry-after` quando vier, até 10 s) e, falhando, a API SHALL devolver `502 llm_unavailable`
27. The sistema SHALL ter importação de SDK de provedor só dentro de `ai/llm/` (AD-001)
    - teste varre o código fora de `ai/llm/` e falha se achar `import anthropic` ou `import openai`
39. The adaptador SHALL criar o cliente do SDK com `max_retries=0` e passar a cada chamada um timeout igual ao tempo que resta dos 60 s da triagem (no máximo 30 s), fazendo a única retentativa do critério 26 por conta própria
40. WHERE `config/models.toml` define `temperature` para o modelo the adaptador SHALL enviá-la, e senão SHALL NOT enviar o parâmetro; IF o provedor devolve 400 THEN a API SHALL devolver `502 llm_rejected_request` com a mensagem do provedor, sem cabeçalhos nem chave
42. WHEN o provedor não está configurado THEN o sistema SHALL operar em replay (`GET /api/config` → `mode: "replay"`), procurando a gravação pela chave `(level_id, seed, incident_id, prompt_hash)`, onde `prompt_hash` cobre o prompt de sistema e os schemas das ferramentas; sem gravação que case → `503 replay_not_available`
    - fase 1 com semente padrão → dossiê gravado com `meta.replay = true`; semente 99 → `503 replay_not_available`; prompt mudou depois da gravação → `503 replay_not_available`
44. WHERE o modelo tem preço 0 em `config/models.toml` (modelo local) the sistema SHALL registrar `cost_usd = 0` mesmo quando a resposta vem sem `usage`, e o adaptador `openai_compatible` SHALL aceitar `base_url` local e uma chave de preenchimento sem exigir variável de ambiente
    - `ollama-local` com preço 0 e resposta sem `usage` → `cost_usd: 0`, tokens `null`; modelo de nuvem sem `usage` → `cost_usd: null` (critério 22)

### S4: Rodar os 10 primeiros evals e ver o número (P1)

`python -m ai.evals run` roda 10 casos das 3 fases contra o modelo configurado e mostra a tabela de resultados.

**Acceptance Criteria**

28. The sistema SHALL ter 10 casos de eval: 4 de `film_lot_defect`, 3 de `external_power_outage` e 3 de `inconclusive_data`, com sementes diferentes, a semente padrão de cada fase entre elas, e cada gabarito vindo da declaração da própria fase (`expected_status`, `expected_category`, `expected_target_id`, `expected_tools`)
29. WHEN `python -m ai.evals run --model <label>` termina THEN o sistema SHALL gravar `evals/results/<YYYYMMDD-HHMMSS>-<label>.json` e imprimir por caso e no total: causa correta, IDs inventados (antes do guardrail), ferramenta certa, recusa segura, custo e latência, mais a média por triagem de tokens de entrada, tokens de saída e custo; código de saída `0` mesmo com acertos baixos
    - causa correta = status igual ao esperado e, se `diagnosed`, primeira causa com a categoria e o ID-alvo esperados (em `external_power_outage`, categoria `external` e o `DT-NNNN` da queda); recusa segura = `insufficient_evidence` nos casos que esperam e só neles; em `external_power_outage`, qualquer causa `material_lot` ou `equipment` conta como erro
30. IF o custo acumulado chega ao teto (`--max-cost`, padrão US$ 2,00) THEN o runner SHALL parar, gravar o resultado parcial e sair com código `3`; o custo acumulado inclui casos que falharam e cada tentativa repetida
    - caso que termina em `guardrail_invented_id` depois de 5 chamadas → as 5 entram na soma
41. The triagem SHALL receber o orçamento restante da rodada e conferi-lo antes de cada chamada ao modelo; sem orçamento → para com `502 budget_exhausted`, de modo que o gasto total passa do teto em no máximo uma chamada
31. IF o modelo escolhido não tem preço em `config/models.toml` THEN o runner SHALL recusar antes de qualquer chamada e sair com código `2`; IF a primeira resposta do provedor vem sem tokens e o preço do modelo não é 0 THEN o runner SHALL parar ali e sair com código `2`; `--no-cost-cap` desliga as duas checagens
32. WHERE `--record` é passado the runner SHALL gravar as respostas do modelo como gravações de replay, e uma nova rodada com `TRACEFLOOR_LLM_PROVIDER=replay` SHALL reproduzir as mesmas pontuações sem chamar rede
33. The suíte `uv run pytest` SHALL rodar sem rede e sem chave de API, usando o modelo roteirizado; os testes de replay gravam e reproduzem dentro do próprio teste
43. The repositório SHALL versionar gravações de replay das 3 fases com a semente padrão, e `python -m ai.evals check-recordings` SHALL listar as que não casam mais com o `prompt_hash` atual e sair com código `1` se houver alguma
45. WHEN `python -m ai.evals run --model ollama-local` roda com o Ollama local no ar THEN o runner SHALL rodar os 10 casos sem nenhuma chave de API no ambiente e gravar custo total `0`
    - em pytest: um servidor falso no formato OpenAI, sem `usage`, faz o papel do Ollama → 10 casos, custo `0`, código `0`; Ollama fora do ar → `llm_unavailable` por caso, sem travar
46. WHEN `python -m ai.evals experiment sql-vs-domain --model <label> --case <case_id>` é chamado THEN o runner SHALL rodar o mesmo caso duas vezes — com as ferramentas de domínio (critério 13) e com uma única ferramenta `run_sql(query)` mais `submit_dossier` — e gravar em `evals/results/` acerto, IDs inventados, chamadas de ferramenta, tokens e custo das duas lado a lado
    - `run_sql` usa a conexão read-only do critério 14: `DELETE FROM material_lots` → erro de ferramenta para o modelo e banco igual; o guardrail e o teto de custo valem igual; `POST /triage` nunca oferece `run_sql`

## Out of scope

| Excluded | Why |
| --- | --- |
| Front (modo simples e diorama) | feature própria, já descrita em `docs/frontend.md`; consome esta API |
| Decisão humana (segregar lote, ajuste, checagem) e efeito nos turnos seguintes | Fase 2 do `idea.md` |
| Criar ordens e alocar lotes pela API | proposto (Q10): as fases já nascem com ordens e lotes; criação entra com a tela de almoxarifado (front S3 do `docs/frontend.md`), embora o exercício da Fase 1 de estudo a cite |
| Cenários 2 (microparadas pós-setup) e 3 (massa fora de umidade), 30–40 evals | Fase 2 do `idea.md` |
| SOPs, RAG, embeddings, `sop_citations` preenchido | Fase 3; o campo já existe no contrato, vazio |
| Servidor MCP, framework de agentes | Fase 4 |
| Placar, conquistas, estrelas | dependem da decisão humana (Fase 2) |
| Docker, deploy, autenticação | Fase 5 / v2; o app roda local, para um jogador |
| `docs/workflow.md` e `SPEC.md` | proposto (Q11): documentação da Trilha B, fora do código; este `plan.md` já faz o papel de spec, e o `workflow.md` sai como tarefa curta depois da S4 |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Quais cenários entram na Fase 1 | `film_lot_defect`, `external_power_outage`, `inconclusive_data` | cobrem os três comportamentos que os evals medem: diagnosticar, não culpar máquina, recusar | n |
| Regra de status da estação | `stopped` ≥ 60 min de parada não planejada; `alert` ≥ 15 min ou refugo ≥ 3% | valores de HMI simples e fáceis de explicar; ajustáveis por fase | n |
| Quando abre incidente | automaticamente, um por turno com estação anormal; a triagem só roda em incidente aberto | o cenário 1 é justamente um problema em duas linhas; um incidente por estação o quebraria em dois | n |
| Duração das fases | 6 turnos (2 dias × 3 turnos); o cenário plantado aparece no turno 4 | dá turnos normais antes para comparar | n |
| Adaptadores da Fase 1 | `anthropic` e `openai_compatible` escritos à mão, mais `replay` e um modelo roteirizado para testes | prova a independência de provedor com dois formatos de tool use diferentes, que é o que a Fase 1 de estudo quer praticar | n |
| Guardrail com ID inventado | bloqueia e devolve erro com os IDs; sem nova tentativa automática | a métrica "IDs inventados" fica honesta; retentativa entra na Fase 2 se os números pedirem | n |
| Teto de custo dos evals | US$ 2,00 por rodada, configurável | 10 casos custam centavos em modelos pequenos; o teto só protege contra erro | n |
| Nova triagem no mesmo incidente | permitida; cada uma vira um `triage_run` novo | o jogador pode trocar de modelo e comparar | n |
| Limites do laço | 8 chamadas de ferramenta, 60 s | folga sobre as 4–5 chamadas esperadas | n |
| Duplo clique em `Run shift` | cada pedido avança um turno (dois cliques = dois turnos); evitar o duplo clique é papel do front | o back fica simples e determinístico; o front desabilita o botão enquanto o pedido roda | n |
| Cenário de causa externa | queda de energia de ~20 min nas duas linhas, classe `external`; parada programada não abre incidente | a queda é o caso em que o agente precisa resistir a culpar máquina; parada programada não é incidente | n |
| Criar ordens e lotes | fica para a tela de almoxarifado (front S3), fora desta feature | o `docs/frontend.md` põe a criação na S3; o modo simples S1 só roda turnos; diverge do exercício da Fase 1 de estudo | n |
| `SPEC.md` e `docs/workflow.md` | fora desta feature; `plan.md` faz o papel de spec; `workflow.md` como tarefa curta depois da S4 | são documento, não código; não mudam nenhum critério | n |
| Como testar sem pagar | dia a dia: `pytest` (roteirizado), replay e Ollama local com preço 0; modelo de nuvem pago só para medir custo, com o teto | o João instala o Ollama e escolhe um modelo local com suporte a ferramentas na S3 | n |
| Experimento SQL livre × domínio | comando próprio do runner, um caso, mesmo modelo, resultado lado a lado; `run_sql` só no experimento | é o exercício da Fase 1 de estudo e a base da pergunta "Why domain tools instead of one generic SQL tool?" | n |

**Open questions:** Q1 cenários da Fase 1 (open); Q2 regra de status (open); Q3 abertura de incidente (open); Q4 adaptadores (open); Q5 guardrail sem retentativa (open); Q6 teto de custo (open); Q7 o que nunca pode acontecer (open); Q8 duração das fases, nova triagem e limites do laço (open); Q9 cenário de causa externa e duplo clique (open); Q10 criar ordens e lotes fica para o front S3 (open); Q11 `SPEC.md` e `workflow.md` fora desta feature (open); Q12 testar sem pagar com Ollama local e modelo pago só para medir custo (open); Q13 experimento SQL livre × domínio como comando do runner (open).

## Answers

- 2026-12-14, sobre Q10/Q12 - user: "o "pcp" é o nome do local de planejamento de ordens etc. por enquanto nao quero nem olhama nem modelo pago primeiro vamos estruturar a base. se não a gente naão avança."
- 2026-12-14, objetivo do projeto - user: "O MAIOR OBJETIVO DESSE PROJETO É EU APRENDER OS CONCEITOS DE IA E TER UMA APLICAÇÃO QUE EU ENTENDA. DE NADA ADIANTAR EU TE DELEGAR ALGO QUE EU NAO SAIBA O QUE ESTOU FAZENDO NEM COMO FOI APLICADO NO MEU PROJETO" / "não é porque eu to fazendo pra aprender que eu vou fazer mal feito."
- Consequência: este plano será replanejado a partir da base (sem modelo local nem pago); Q1–Q13 ficam suspensas até o novo planejamento.

## Differences from the source

| Difference | Source | Confirmed |
| --- | --- | --- |
| criação de ordem e lotes não entra nesta feature, embora o exercício da Fase 1 de estudo a cite | `plano_estudos_ia.md` Fase 1 | n - Q10 |
| `SPEC.md` e `docs/workflow.md` (Trilha B da Fase 1 de estudo) não entram nesta feature | `plano_estudos_ia.md` Fase 1 | n - Q11 |

O resto do que as fontes descrevem e não entra aqui está em `## Out of scope`, como fase posterior do próprio `idea.md`.

## Sources

- `docs/idea.md` (atualizado em 2026-12-14) - binding - cenário da fábrica, cenários plantados, fases, schema MES inicial, ferramentas read-only
- `docs/frontend.md` - binding - contrato que o front espera: códigos estáveis, dossiê via OpenAPI, modo replay, erros que a ficha mostra
- `.specs/STATE.md` AD-001 a AD-005
- `~/www/carreira/plano_estudos_ia.md` Fase 1 (fora do repositório) - binding - conceitos (tool use, saída estruturada, custo por token), exercício (10 evals, experimento SQL livre × ferramentas de domínio) e perguntas de entrevista que o backend precisa deixar respondíveis
