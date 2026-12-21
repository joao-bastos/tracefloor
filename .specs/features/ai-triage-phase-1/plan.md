# AI Triage Phase 1

**Approved**: 2026-12-21 - user: "2, Gemini me da uma cota de teste gratuita vamos começar com ele O resto segue o recomendado. Já vai implementando"
**Settled mid-build:** none
**Review:** <escrito quando a revisão for enviada, na última fatia>
**Fix pass:** <escrito quando a passada de correção for feita>
**Break the plan:** round 1 - critical: 1, high: 4 - (C1) sem ritmo, os dez casos batem no limite por minuto da camada gratuita e o placar nunca sai: critérios 22 e 23; (H1) o servidor do Gemini pode recusar prazo menor que 10 s, e o fim da triagem viraria `llm_unavailable`: critério 24, a confirmar com chamada real; (H2) modelo sem preço na tabela furava o teto de US$ 1: critério 25; (H3) nesta fase o incidente cai sempre no mesmo turno, então "turnos diferentes" não é possível: critérios 18 e 20 e `## Differences from the source`; (H4) o guardrail não via ID em minúsculas e barrava "LOT-FILM family": critério 9 e o que ele não promete

> O João aprovou as recomendações Q1–Q9 e mandou construir antes de ler este texto completo. O que
> foi escrito depois da resposta dele está em `## Assumptions` e no pull request da S1.

## Problem

Quando um turno abre um incidente, o TraceFloor mostra a estação e o sintoma, e para aí. Quem joga precisa cruzar paradas, métricas, consumo e lotes sozinho para achar a causa, e o João não tem onde praticar os conceitos da Fase 1 de estudo (uso de ferramentas, saída estruturada, custo por triagem). Não há medida: nenhuma triagem existe ainda.

Quando isto entrar: pede-se a triagem de um incidente pela API e volta um dossiê validado, em que todo ID citado existe naquela partida; e um comando roda dez casos e diz quantos a IA acertou, com quantos tokens.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| a IA ler `app` ou receber `level_id` | as ferramentas rodam com o papel `mes_reader`, que só tem `SELECT` em `mes` (door 1); a conversa é montada só com o `incident_id` | 5, 6 |
| uma ferramenta gravar no banco | transação `READ ONLY` e papel sem `INSERT`/`UPDATE`/`DELETE` (door 1) | 5 |
| uma ferramenta devolver dados de outra partida | o `game_id` vem do servidor, nunca do modelo, e filtra toda consulta | 7 |
| um ID inventado chegar ao dossiê | o guardrail procura no `mes` da partida todo ID dos campos e todo ID bem formado nos textos, antes de gravar; texto livre como "film lot 0099" não é reconhecido | 9 |
| um laço de chamadas sem fim | no máximo 10 chamadas de ferramenta e 60 s por triagem | 10, 11 |
| o SDK do provedor fora do adaptador (AD-001) | teste que lê os imports de todo arquivo Python fora de `ai/llm/` | 13 |
| a chave no repositório ou nos logs | a chave só é lida do ambiente, dentro do adaptador; erro do provedor vira código, sem o texto original na resposta nem no log | 16 |
| gastar mais que o combinado nos evals | o custo soma antes de cada caso e a rodada para no teto de US$ 1; sem preço conhecido, a rodada nem começa | 21, 25 |

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| `gemini-3.5-flash-lite` é estável e tem camada gratuita; pago custa US$ 0,30 / US$ 2,50 por milhão de tokens de entrada / saída, e o raciocínio conta como saída | doc | https://ai.google.dev/gemini-api/docs/pricing, lido em 2026-12-21 (linha do Flash-Lite lida em resumo; reconferir na S2) |
| na camada gratuita, o conteúdo enviado é usado para melhorar os produtos do Google: só dados sintéticos podem ir | doc | mesma página, lida em 2026-12-21 |
| os limites gratuitos valem por projeto e só aparecem no AI Studio; passar do limite devolve erro de limite. O número do projeto do João é lido no AI Studio antes da S3 (critério 22) | doc | https://ai.google.dev/gemini-api/docs/rate-limits, lido em 2026-12-21 |
| o Gemini devolve assinaturas de raciocínio junto da chamada de ferramenta, e elas precisam voltar exatamente como vieram | doc | https://ai.google.dev/gemini-api/docs/thought-signatures, lido em 2026-12-21; confirmado com chamada real na S2 |
| o servidor pode recusar prazo menor que 10 s; relatos em github.com/googleapis/python-genai#1330. O plano não depende disso: com menos de 10 s a triagem termina (critério 24) | doc | relato de usuários, lido em 2026-12-21; confirmado com chamada real na S2 |
| a chave vem de `GEMINI_API_KEY` ou `GOOGLE_API_KEY`; se as duas existem, vale a segunda | doc | https://ai.google.dev/gemini-api/docs/api-key, lido em 2026-12-21 |

A S1 não toca em nenhum provedor. O comportamento do Gemini é confirmado com uma chamada real no começo da S2, antes de escrever o adaptador.

## Shape

Reaproveita o `GameStore` para conectar, achar e travar a partida, e o formato de erro da `api/`. As regras que mudam o resultado (limites do laço, validação do dossiê, checagem de IDs e, na S3, a nota) ficam em `ai/`, cobertas pelo pytest sem rede.

1. `POST /api/games/{game_id}/incidents/{incident_id}/triage` -> `api/main.py` (exists) - traduz e chama a triagem
2. `ai/triage.py` (new) - confere que partida e incidente existem, monta a conversa e conduz o laço
3. `ai/llm/` (door 3) - a porta `LLMClient`: recebe conversa e ferramentas, devolve chamadas de ferramenta e tokens
4. `ai/tools.py` (new) - valida os argumentos e lê o `mes` com o papel `mes_reader` (door 1)
5. `ai/dossier.py` (door 2) - valida o dossiê que o modelo entrega pela ferramenta `submit_dossier`
6. `ai/ids.py` (new) - confere no `mes` da partida todo ID citado
7. `ai/triage.py` (new) - trava a partida e grava a rodada, certa ou falha, em `ai.triage_runs` (door 1)
8. out: `201` com o dossiê, ou erro com código estável

```mermaid
sequenceDiagram
    participant C as Cliente
    participant API as api/main.py
    participant T as ai/triage.py
    participant L as ai/llm
    participant F as ai/tools.py
    participant DB as Postgres
    C->>API: 1. POST triage
    API->>T: 2. partida e incidente
    loop até 10 ferramentas ou 60 s
        T->>L: 3. conversa + ferramentas
        L-->>T: chamadas de ferramenta
        T->>F: 4. executar
        F->>DB: SELECT em mes, como mes_reader
        F-->>T: linhas com IDs reais
    end
    L-->>T: 5. submit_dossier
    T->>DB: 6. todo ID existe em mes?
    T->>DB: 7. grava ai.triage_runs
    API-->>C: 8. 201 dossiê ou erro
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | nada muda de sentido; termos novos: triagem, dossiê |
| stored data | nada a migrar; a tabela nova começa vazia |
| readers | nenhum: a tela vem depois |
| shared code | `create_app` ganha o parâmetro opcional `llm` - quem chama: `api/main.py`, `tests/database.py`, `tests/test_api.py`; nenhum precisa mudar |

```mermaid
erDiagram
    games ||--|{ incidents : "tem"
    incidents ||--o{ triage_runs : "triado por"
```

New: `ai.triage_runs`. One-way constraints: chave `(game_id, run_id)` e chave estrangeira para `mes.incidents` (door 1).

```mermaid
stateDiagram-v2
    [*] --> completed : dossiê válido e todos os IDs existem
    [*] --> failed : limite, tempo, provedor, formato ou ID inventado
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `POST /api/games/{game_id}/incidents/{incident_id}/triage` | - | `run_id`, `incident_id`, `status`, `causes`, `recommended_actions`, `missing_evidence`, `meta` (`model`, `tool_calls`, `input_tokens`, `output_tokens`, `latency_ms`) | `201`, `404 game_not_found`, `404 incident_not_found`, `502 dossier_missing`, `502 dossier_invalid`, `502 invented_id`, `502 tool_call_limit`, `502 llm_unavailable`, `503 llm_not_configured`, `503 llm_rate_limited`, `503 database_unavailable`, `504 triage_timeout` | anyone |

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Schema `ai` e papel de leitura | `ai.triage_runs`, `PRIMARY KEY (game_id, run_id)`, `run_id` = `TR-0001`; papel `mes_reader` `NOLOGIN`, com `SELECT` só em `mes`, assumido por `SET LOCAL ROLE` em cada transação de ferramenta; o papel vale para o servidor inteiro, então a migração aceita que ele já exista | guardar em `mes`: a IA leria os próprios dossiês antigos como se fossem fatos da fábrica. Usuário com login próprio: mais uma senha para guardar, sem ganho, porque o modelo nunca escreve SQL |
| 2. Contrato do dossiê (AD-004) | `status`: `diagnosed` / `insufficient_evidence`; `causes[]` (0 a 3): `category` (`material_lot`, `equipment`, `changeover`, `external`), `cause_id` (o registro culpado, ou `null`), `summary`, `confidence` 0 a 1, `evidence_ids[]` (1 ou mais); `recommended_actions[]`: `action` (`segregate_lot`, `adjust_equipment`, `field_check`, `no_action`), `target_id`, `rationale`; `missing_evidence[]` | sem `cause_id`, a causa ficaria só no texto e o eval não teria um campo para conferir |
| 3. Porta do modelo (AD-001) | `LLMClient.complete(system, messages, tools, timeout) -> ModelTurn`; `ModelTurn.raw` leva a resposta original do provedor de volta, e só o adaptador olha dentro | LiteLLM: esconde o formato de uso de ferramentas, que é o que a Fase 1 de estudo quer praticar |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Pedir a triagem e receber um dossiê validado (P1)

Com um modelo falso, sem rede e sem custo, a triagem percorre as ferramentas de verdade e devolve um dossiê conferido, ou um erro claro.

**Acceptance Criteria**

1. WHEN a triagem de um incidente termina com um dossiê válido THEN the system SHALL devolver `201` com o dossiê e `meta`, com cada ferramenta chamada, seus argumentos e o número de linhas que voltaram
2. WHEN uma triagem termina, certa ou falha, THEN the system SHALL gravar uma linha em `ai.triage_runs` com `run_id` sequencial na partida
   - duas triagens do mesmo incidente ao mesmo tempo → `TR-0001` e `TR-0002`
3. IF a partida ou o incidente não existe THEN the system SHALL devolver `404 game_not_found` ou `404 incident_not_found` sem chamar o modelo
   - incidente de outra partida → `404 incident_not_found`
4. IF nenhum modelo está configurado THEN the system SHALL devolver `503 llm_not_configured` e não gravar nada
5. The papel `mes_reader` SHALL ler `mes` e receber recusa do banco ao ler `app.games` ou `ai.triage_runs` e ao gravar em `mes`
6. The conversa enviada ao modelo SHALL não conter `level_id`, semente nem `game_id`, em nenhuma mensagem nem resultado de ferramenta
7. The ferramentas SHALL devolver só registros da partida pedida
   - duas partidas com a mesma fase → a leitura de uma não traz linhas da outra
8. IF uma ferramenta recebe nome desconhecido, argumento inválido ou ID que não existe THEN the system SHALL devolver o erro ao modelo como resultado, sem derrubar a triagem, e contar a chamada
9. IF o dossiê cita um ID que não existe no `mes` da partida, em campo ou em texto, THEN the system SHALL devolver `502 invented_id` com os IDs em `details.invented_ids` e gravar a rodada como falha
   - `LOT-FILM-0099` em `evidence_ids` → recusado; `LOT-FILM-0099` só dentro de `summary` → recusado; `lot-film-0099` em `summary` → recusado; `LOT-FILM-0042` → aceito; "LOT-FILM family" em `summary` → não é ID, aceito
10. IF o modelo pede a 11ª chamada de ferramenta de dados THEN the system SHALL não executá-la e devolver `502 tool_call_limit`
    - 10 chamadas e depois `submit_dossier` → aceito; 11 chamadas numa resposta só → 10 executadas e erro
11. IF a triagem passa de 60 s THEN the system SHALL devolver `504 triage_timeout`, e cada chamada ao modelo SHALL receber só o tempo que resta
12. IF o modelo responde sem chamar ferramenta THEN the system SHALL devolver `502 dossier_missing`; IF o dossiê foge do contrato THEN `502 dossier_invalid`
    - `diagnosed` sem causa → inválido; `insufficient_evidence` sem `missing_evidence` → inválido; confiança 1,2 → inválido
13. The código fora de `ai/llm/` SHALL não importar SDK de provedor de IA

### S2: A triagem com o Gemini de verdade (P1)

O mesmo pedido, agora respondido por um modelo real, trocável por configuração.

**Acceptance Criteria**

14. WHERE `TRACEFLOOR_LLM_MODEL` e a chave do Gemini estão no ambiente the system SHALL rodar a triagem com esse modelo e devolver as assinaturas de raciocínio como vieram
15. IF o provedor recusa por limite de uso THEN the system SHALL devolver `503 llm_rate_limited`; IF falha por outro motivo THEN `502 llm_unavailable`; e SHALL não repetir a chamada sozinho
16. The chave SHALL não aparecer em resposta, log nem na linha gravada, mesmo quando o erro do provedor a contém
17. The `meta` SHALL trazer os tokens de entrada e de saída, com o raciocínio contado na saída, e `cost_usd` pela tabela de preços do modelo
24. IF restam menos de 10 s para uma chamada ao Gemini THEN the system SHALL encerrar com `504 triage_timeout` sem chamá-lo

### S3: Dez casos e um placar (P1)

Um comando mostra quantas investigações a IA acerta.

**Acceptance Criteria**

18. WHEN `python -m ai.evals` roda THEN the system SHALL criar dez partidas de `film_lot_defect` com sementes diferentes, cinco triadas logo depois do turno 4 e cinco depois do turno 6, triar os incidentes e imprimir acertos, IDs inventados, chamadas, tokens e custo por caso e no total
19. The nota SHALL ser dada por código: acerto quando a causa de maior confiança tem `cause_id` = `LOT-FILM-0042`; causa certa em segundo lugar → erro; triagem que falhou → erro
20. The resultado SHALL avisar que todos os casos têm a mesma causa, o mesmo turno, as mesmas estações e o mesmo sintoma, e quantos acertos teria quem sempre culpasse o filme
21. IF o custo somado chega a US$ 1 THEN the system SHALL parar antes do próximo caso e marcar os que faltam como não rodados
22. The comando SHALL espaçar os pedidos abaixo do limite por minuto configurado, sem que a espera conte nos 60 s da triagem; IF ainda assim o provedor recusa por limite THEN SHALL esperar um minuto e repetir o caso uma vez
23. IF a segunda tentativa também é recusada THEN the system SHALL parar, guardar os casos prontos e continuar deles na próxima execução, sem contar os que faltam como erro
25. IF o modelo configurado não tem preço na tabela THEN the system SHALL recusar a rodada antes do primeiro caso

## Out of scope

| Excluded | Why |
| --- | --- |
| tela do inspetor e da ficha | Q1: só backend |
| triagem automática no fim do turno | Q3: só quando alguém pede |
| replay sem chave (AD-005) | Fase 2 do plano de estudos; os dossiês guardados preparam isso |
| segunda fase jogável | Q4: antes da Fase 2 |
| IA avaliando a resposta de outra IA | Q5: nota por regras fixas |
| SOPs e citações | Fase 3, com o RAG |
| ligar a IA na nuvem | custa e fica aberto a quem acessa; sem chave lá, a rota responde `llm_not_configured` |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| modelo inicial | `gemini-3.5-flash-lite` | user: "Gemini me da uma cota de teste gratuita vamos começar com ele"; estável, gratuito e o mais barato da geração | y |
| limites do laço | 10 ferramentas de dados; `submit_dossier` não conta | Q6 | y |

**Open questions:** Q10 dependência `google-genai` na aplicação (blocks S2); Q11 tempo máximo de 60 s por triagem, que entrou no plano depois da resposta (open); Q12 evals sem variar o turno, porque a fase não permite (open).

## Answers

- Começar este plano e aposentar o `backend-phase-1`: "Sim" (2026-12-20) - Assumptions
- Q9 o ID `L1`: "O nome da linha pode ser l1 o id pode ser único. Não precisa ser string pode ser número tbm o que vc achar melhor. No TrakSYS lineid é int" - AD-022
- Q2 provedor: "2, Gemini me da uma cota de teste gratuita vamos começar com ele" - AD-023, critérios 14-17
- Q1, Q3-Q8: "O resto segue o recomendado. Já vai implementando" - Q1 Out of scope; Q3 critério 1; Q4 critérios 18 e 20; Q5 critérios 9 e 19; Q6 critérios 10 e 21; Q7 AD-024; Q8 critérios 5, 6, 7, 9, 10, 11, 13, 16

## Differences from the source

| Source shows | Product shows | Confirmed |
| --- | --- | --- |
| Q4: dez casos com "sementes e turnos diferentes" | só as sementes variam: nesta fase o filme ruim sempre chega no turno 4 (`tests/test_engine.py`, `test_the_planted_problem`). Cinco casos são triados com dois turnos a mais de registros | n - Q12 |

O contrato do dossiê cumpre as decisões do `STATE.md`; o que `docs/frontend.md` desenha para a tela está em Out of scope

## Sources

- `.specs/STATE.md` AD-001 a AD-004, AD-009, AD-012, AD-013 - binding - limites do desenho
- `~/www/carreira/plano_estudos_ia.md` Fase 1 (fora do repositório) - binding - conceitos e exercícios
- `.specs/features/backend-phase-1/plan.md` - non-binding - aposentado; ideias aproveitadas
