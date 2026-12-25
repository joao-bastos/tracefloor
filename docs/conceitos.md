# Conceitos aplicados no TraceFloor

Um caderno do que já está no código. Cada conceito explica a ideia com palavras simples e mostra
onde e como o TraceFloor a aplica, com o teste que falha se ela quebrar.

**Regra do arquivo:** um conceito só entra aqui quando já está aplicado no `main` e o João sabe
explicá-lo. O pull request que aplica um conceito novo acrescenta a entrada dele. O que ainda é
plano fica no plano de estudos, não aqui.

## Índice

| # | Conceito | Onde está no código | Decisão |
| --- | --- | --- | --- |
| 1 | [Determinismo com gerador semeado](#1-determinismo-com-gerador-semeado) | `sim/engine.py` | AGENTS.md |
| 2 | [Regras puras, longe do banco e da tela](#2-regras-puras-longe-do-banco-e-da-tela) | `sim/rules.py` | AD-016, AD-019 |
| 3 | [Isolamento por `game_id` nas chaves](#3-isolamento-por-game_id-nas-chaves) | `supabase/migrations/` | AD-013 |
| 4 | [Separar o gabarito dos dados](#4-separar-o-gabarito-dos-dados) | `sim/levels.py`, schemas `app` e `mes`, papel `mes_reader` | AD-012, AD-024 |
| 5 | [Transação, trava e foto consistente](#5-transação-trava-e-foto-consistente) | `sim/store.py` | AD-013 |
| 6 | [Contrato tipado e tipos gerados](#6-contrato-tipado-e-tipos-gerados) | `api/models.py`, `web/src/api/schema.ts` | AD-004, AD-010 |
| 7 | [Códigos estáveis, tradução na tela](#7-códigos-estáveis-tradução-na-tela) | `api/errors.py`, `web/src/locales/` | AD-002, AD-003 |
| 8 | [Harness do agente de código](#8-harness-do-agente-de-código) | `AGENTS.md`, `.agents/`, `.claude/`, `Makefile`, CI | AD-015, AD-017, AD-018, AD-025 |
| 9 | [Porta do modelo e adaptadores](#9-porta-do-modelo-e-adaptadores) | `ai/llm/` | AD-001 |
| 10 | [O laço do agente e o uso de ferramentas](#10-o-laço-do-agente-e-o-uso-de-ferramentas) | `ai/triage.py`, `ai/tools.py` | plano da IA, critérios 8, 10 e 11 |
| 11 | [Saída estruturada como contrato](#11-saída-estruturada-como-contrato) | `ai/dossier.py` | AD-004 |
| 12 | [ID tipado como guardrail](#12-id-tipado-como-guardrail) | `ai/ids.py` | AD-009, AD-022 |
| 13 | [Simulação contínua sem estado em memória](#13-simulação-contínua-sem-estado-em-memória) | `sim/engine.py`, `supabase/migrations/` | AD-026 |
| 14 | [Telemetria imutável vs. apontamento humano](#14-telemetria-imutável-vs-apontamento-humano) | `sim/operations.py`, `mes.downtime_events` | AD-029 |
| 15 | [Tokens semânticos e visualização intercambiável](#15-tokens-semânticos-e-visualização-intercambiável) | `web/src/styles/theme.css`, `web/src/lib/preferences.tsx`, `FactoryDiorama.tsx` | AD-030, AD-031 |

Cada entrada segue o mesmo formato: **O que é**, **Como está no TraceFloor**, **Prova**, e
**Por que importa para a IA**, quando importa.

---

## 1. Determinismo com gerador semeado

**O que é.** Um programa determinístico dá sempre a mesma saída para a mesma entrada. Um jogo com
sorte pode ser determinístico se toda a sorte sair de um gerador de números aleatórios iniciado com
uma *semente* (seed): a mesma semente produz a mesma sequência de números.

**Como está no TraceFloor.**
- Cada turno cria o seu gerador a partir de `fase | semente | número do turno`
  ([sim/engine.py:59](../sim/engine.py#L59)). Usa SHA-256, e não `hash()`, porque o Python embaralha
  o `hash()` de textos de um jeito diferente em cada processo.
- Cada linha ganha um gerador próprio, tirado do gerador do turno
  ([sim/engine.py:88](../sim/engine.py#L88)). Assim, a ordem planejada numa linha não muda a sorte
  da outra.
- O motor não lê o relógio nem o `random` global. Só o `game_id` é aleatório de verdade
  ([sim/store.py:52](../sim/store.py#L52)), e ele não influencia o turno.

**Prova.** [tests/test_engine.py:55](../tests/test_engine.py#L55) joga a mesma semente duas vezes e
compara; [tests/test_engine.py:61](../tests/test_engine.py#L61) repete a partida em outro processo
Python, que é onde o `hash()` falharia.

**Por que importa para a IA.** Um eval precisa de cenários que se repetem: se a fábrica mudasse a
cada execução, uma nota melhor poderia ser só sorte. O replay sem chave (AD-005) depende da mesma
ideia.

## 2. Regras puras, longe do banco e da tela

**O que é.** Uma função pura recebe dados e devolve um resultado, sem ler banco, relógio ou rede.
Ela é a parte mais fácil de testar e de entender, então é onde as regras do domínio devem morar.

**Como está no TraceFloor.**
- [sim/rules.py](../sim/rules.py) guarda todo limite e fórmula que o jogo mostra: o status da estação
  ([sim/rules.py:39](../sim/rules.py#L39)), parada a partir de 60 min, alerta a partir de 15 min ou
  3% de refugo (AD-016); e o OEE ([sim/rules.py:51](../sim/rules.py#L51)), que é disponibilidade ×
  performance × qualidade. Um fator sem base vira `None`, não zero.
- A `api/` só traduz HTTP, e o `web/` só mostra. Quando a tela precisa saber se uma ação é permitida,
  o `sim/` decide e manda um booleano, como o `cancellable` de uma ordem
  ([sim/pcp.py:119](../sim/pcp.py#L119), AD-019). A tela nunca recalcula a regra.

**Prova.** [tests/test_rules.py](../tests/test_rules.py) roda em segundos, sem banco, dentro do
`make check`: status ([linha 23](../tests/test_rules.py#L23)), OEE
([linha 31](../tests/test_rules.py#L31)) e sintoma dominante
([linha 44](../tests/test_rules.py#L44)).

**Por que importa para a IA.** O agente vai citar status e OEE. Se a regra morasse em dois lugares,
ele poderia ler um número que a tela mostra diferente.

## 3. Isolamento por `game_id` nas chaves

**O que é.** Quando muitos "inquilinos" dividem um banco (aqui, partidas), cada linha precisa dizer
a quem pertence. Colocar o dono **dentro da chave primária e das chaves estrangeiras** faz o próprio
banco recusar uma ligação entre donos diferentes, em vez de confiar que toda consulta lembre o
filtro.

**Como está no TraceFloor.**
- Todas as partidas vivem num Postgres só (AD-013: Supabase na nuvem, Docker local). Toda tabela de
  `mes` tem `game_id` na chave, por exemplo `PRIMARY KEY (game_id, order_id)` e
  `FOREIGN KEY (game_id, line_id) REFERENCES mes.lines`
  ([supabase/migrations/20261215000000_base.sql](../supabase/migrations/20261215000000_base.sql)).
- No código, toda consulta do turno recebe o `game_id` como primeiro parâmetro
  ([sim/engine.py, método `_all`](../sim/engine.py)).

**Prova.** [tests/test_engine.py:251](../tests/test_engine.py#L251) tenta gravar uma linha que aponta
para outra partida, e o banco recusa; [tests/test_engine.py:261](../tests/test_engine.py#L261) joga
duas partidas e mostra que uma não muda a outra.

## 4. Separar o gabarito dos dados

**O que é.** Em um teste de investigação, quem investiga não pode ter acesso à resposta. Se tiver, o
teste mede leitura, não raciocínio. No ML isso se chama *vazamento* (leakage).

**Como está no TraceFloor.**
- A causa plantada mora só no código: `defective_film_lot` em
  [sim/levels.py:30](../sim/levels.py#L30), e nunca vai para o banco.
- O banco tem dois schemas ([migração, linhas 1 a 10](../supabase/migrations/20261215000000_base.sql)):
  `app`, com o que o jogo precisa para rodar (inclui `app.games.level_id`, que entrega a causa, por
  exemplo `film_lot_defect`); e `mes`, com o que uma fábrica real teria: turnos, paradas, lotes,
  consumo, incidentes.
- As ferramentas do agente leem com o papel `mes_reader`
  ([ai/tools.py](../ai/tools.py), função `mes_reader`). Um *papel* é um conjunto de permissões do
  Postgres. Este só pode ler `mes`: se uma consulta tentar `app.games`, quem recusa é o banco, não o
  nosso código. É o *princípio do menor privilégio*.
- O que a IA produz vai para um terceiro schema, `ai`. Se ficasse em `mes`, ela leria as próprias
  conclusões antigas como se fossem fatos da fábrica (AD-024).

**Prova.** Em [tests/test_triage.py](../tests/test_triage.py),
`test_the_tools_role_cannot_read_the_answer` tenta ler `app.games` e o banco recusa;
`test_the_model_never_sees_the_answer` procura o nome da fase e o `game_id` em tudo o que o modelo
recebeu.

**Por que importa para a IA.** Sem essa trava, uma nota alta no eval poderia ser só a IA lendo a
resposta.

## 5. Transação, trava e foto consistente

**O que é.**
- **Transação:** um conjunto de escritas que entra inteiro ou não entra.
- **Trava de linha (`SELECT ... FOR UPDATE`):** quem chega depois espera o primeiro terminar.
- **Isolamento `REPEATABLE READ`:** todas as leituras de uma transação veem o mesmo momento do banco,
  mesmo que alguém grave no meio.

**Como está no TraceFloor.**
- Uma conexão é uma transação: grava tudo no fim ou desfaz tudo no erro
  ([sim/store.py:58](../sim/store.py#L58)).
- Quem muda uma partida (turno, plano de ordem, cancelamento) trava a linha dela antes de ler o
  resto ([sim/store.py:74](../sim/store.py#L74)), então dois cliques em "rodar turno" não viram dois
  turnos 3.
- Quem só lê usa `REPEATABLE READ, READ ONLY` ([sim/store.py:80](../sim/store.py#L80)), então a tela
  nunca mistura métricas de um turno com incidentes do seguinte.

**Prova.** [tests/test_api.py:109](../tests/test_api.py#L109) dispara turnos ao mesmo tempo;
[tests/test_engine.py:237](../tests/test_engine.py#L237) quebra o turno no meio e confere que nada
mudou.

## 6. Contrato tipado e tipos gerados

**O que é.** Um contrato diz o formato exato do que entra e sai de uma API. Escrito uma vez, numa
linguagem que valida dados, ele vira documentação (OpenAPI) e gera os tipos do outro lado. Tipo
escrito à mão em dois lugares diverge sem avisar.

**Como está no TraceFloor.**
- Os modelos Pydantic em [api/models.py](../api/models.py) definem cada entrada e saída. O FastAPI
  publica o OpenAPI a partir deles.
- [web/scripts/api-types.mjs](../web/scripts/api-types.mjs) gera
  [web/src/api/schema.ts](../web/src/api/schema.ts) a partir desse OpenAPI (`npm --prefix web run
  gen:api`). Ninguém edita esse arquivo à mão.
- `check:api` roda no lint, dentro do `make check`, e falha se o arquivo commitado não bate com a
  API (AD-010).

**Prova.** O próprio `make check`: mude um campo em `api/models.py` sem rodar `gen:api` e ele fica
vermelho.

**Por que importa para a IA.** A saída do agente, o dossiê, vai ser um modelo Pydantic do mesmo jeito
(AD-004). É isso que transforma o texto do modelo em dado que o código valida.

## 7. Códigos estáveis, tradução na tela

**O que é.** A API devolve códigos que não mudam (`stopped`, `game_not_found`), nunca frases. A tela
traduz. Assim, mudar um texto ou adicionar um idioma não quebra quem consome a API.

**Como está no TraceFloor.**
- Todo erro sai no formato `{"error": {"code", "message", "details"}}`, e cada exceção do domínio tem
  um código fixo ([api/errors.py:28](../api/errors.py#L28)). Um erro inesperado vira `internal_error`
  sem mostrar detalhes ao usuário.
- O web traduz cada código em `en` e `pt-BR` ([web/src/locales/](../web/src/locales/)).

**Prova.** [web/src/locales/locales.test.ts](../web/src/locales/locales.test.ts) exige as mesmas
chaves e variáveis nos dois idiomas; [tests/test_api.py:123](../tests/test_api.py#L123) confere que
um erro inesperado não vaza detalhes.

**Por que importa para a IA.** O texto que o agente escreve fica em inglês (AD-002); o que a tela
traduz são só os códigos estruturados do dossiê.

## 8. Harness do agente de código

**O que é.** O *harness* é tudo em volta de um agente que o guia, confere e para: instruções, comandos
de checagem, travas automáticas e revisão. Ele existe porque um agente diz "pronto" com confiança
mesmo quando não está.

**Como está no TraceFloor.** Explicado em detalhe em [docs/harness.pt-BR.md](harness.pt-BR.md).
Em resumo:
- [AGENTS.md](../AGENTS.md) é o contrato de todo agente: o que ele pode fazer, o que registra e onde
  para e pergunta (AD-015).
- `make check` (segundos, sem banco) e `make verify` (tudo, com banco e navegador) são as únicas
  checagens, no [Makefile](../Makefile).
- Hooks em [.agents/hooks.json](../.agents/hooks.json) (Antigravity) e `.claude/settings.json`
  (Claude Code) rodam `make check` quando o agente tenta terminar e barram comandos perigosos ou
  merges sem CI verde e revisão registrada (AD-017, AD-025).
- O CI roda `make verify` em todo pull request contra um `postgres:17` limpo
  ([.github/workflows/ci.yml](../.github/workflows/ci.yml), AD-018).

**Prova.** [tests/test_harness.py](../tests/test_harness.py) tenta quebrar cada trava de propósito
(force-push, push na `main`, comando de nuvem, merge com árvore suja, CI vermelho/pendente ou sem
revisão) e confere que o portão bloqueia tudo e só libera quando tudo está verde.

**Por que importa para a IA.** É a mesma ideia que o agente de triagem vai precisar: ferramentas
limitadas, checagens automáticas da saída e um ponto onde ele para e chama uma pessoa.

## 9. Porta do modelo e adaptadores

**O que é.** Uma *porta* é o formato que o nosso código define para falar com algo de fora. Um
*adaptador* traduz esse formato para um fornecedor. Trocar de fornecedor vira escrever outro
adaptador, sem mexer no resto.

**Como está no TraceFloor.**
- A porta é o `LLMClient`, em [ai/llm/\_\_init\_\_.py](../ai/llm/__init__.py): recebe a conversa, as
  ferramentas e o tempo que resta, e devolve um `ModelTurn` (texto, chamadas de ferramenta, tokens).
- O campo `raw` do `ModelTurn` guarda a resposta original do provedor. Alguns modelos exigem recebê-la
  de volta intacta; a triagem carrega o campo sem olhar dentro.
- Hoje só existe o modelo falso dos testes ([tests/fake_llm.py](../tests/fake_llm.py)). O laço já
  funciona inteiro com ele, sem rede e sem custo.

**Prova.** `test_only_the_adapters_know_a_provider`, em
[tests/test_ai_rules.py](../tests/test_ai_rules.py), lê os imports de cada arquivo e falha se um SDK
de provedor aparecer fora de `ai/llm/`.

**Por que importa para a IA.** Modelos mudam de preço, de limite e de nome. Com a porta, dá para
comparar dois deles no mesmo eval.

## 10. O laço do agente e o uso de ferramentas

**O que é.** Um modelo de linguagem só produz texto: ele não consulta banco nenhum. No *uso de
ferramentas* (tool use), ele responde "quero chamar `get_incident` com `INC-0001`"; o **nosso** código
executa e devolve o resultado; ele decide o próximo passo. Repetir isso até o fim é o *laço do agente*.

**Como está no TraceFloor.**
- O laço é a função `_investigate`, em [ai/triage.py](../ai/triage.py). Cada volta manda a conversa
  inteira de novo, porque o modelo não guarda memória entre chamadas. Por isso os tokens de entrada
  crescem a cada passo.
- As seis ferramentas de [ai/tools.py](../ai/tools.py) respondem perguntas da fábrica, como "que lotes
  este turno usou?". O modelo nunca escreve SQL, e o `game_id` é posto pelo servidor.
- Uma chamada errada volta como resultado com `error`, para o modelo corrigir, sem derrubar a triagem.
- O laço sempre termina: no máximo 10 chamadas de ferramenta e 60 segundos.

**Prova.** Em [tests/test_triage.py](../tests/test_triage.py): `test_ten_tool_calls_are_allowed` e
`test_the_eleventh_tool_call_stops_it` cercam o limite; `test_a_wrong_call_goes_back_to_the_model`
testa os erros.

**Para ver acontecendo:** `uv run python -m tests.demo_triage` mostra cada pedido e cada resposta.

## 11. Saída estruturada como contrato

**O que é.** Em vez de pedir um texto e tentar interpretá-lo, damos ao modelo um formato exato e
validamos o que volta. O que não segue o formato é recusado.

**Como está no TraceFloor.**
- O `Dossier`, em [ai/dossier.py](../ai/dossier.py), é um modelo Pydantic com três usos: vira o formato
  da ferramenta `submit_dossier`, valida a resposta do modelo e define a resposta da API. Um só lugar,
  sem divergência.
- Há regras que o formato sozinho não cobre: `diagnosed` exige uma causa, e `insufficient_evidence`
  exige dizer o que faltou.
- `cause_id` guarda o registro culpado num campo próprio, para o eval conferir sem interpretar texto.

**Prova.** `test_a_dossier_outside_the_contract`, em
[tests/test_ai_rules.py](../tests/test_ai_rules.py), com um exemplo para cada regra.

**Por que importa para a IA.** Formato válido não é resposta certa: o modelo pode errar a causa num
JSON perfeito. Por isso ainda existem o guardrail de IDs e os evals.

## 12. ID tipado como guardrail

**O que é.** Um *guardrail* é uma checagem em código sobre o que o modelo produz. Modelos inventam
identificadores que parecem reais (alucinação). Se o formato do ID já diz de que tabela ele é, dá para
conferir cada um.

**Como está no TraceFloor.**
- [ai/ids.py](../ai/ids.py) liga cada formato a uma tabela: `LOT-FILM-0042` só pode ser lote, `L1` só
  pode ser linha. Um número solto, como `1`, não diria nada, e um inventado quase sempre existiria.
- O guardrail confere os campos de ID e também os IDs escritos no meio dos textos. Se um não existe na
  partida, o dossiê inteiro é recusado com `invented_id`, e a rodada fica gravada como falha.
- O limite dele: "o lote de filme 99", escrito por extenso, não é reconhecido. E um ID que existe pode
  estar citado no lugar errado; isso quem mede é o eval.

**Prova.** `test_an_invented_id_is_blocked`, em [tests/test_triage.py](../tests/test_triage.py), põe
`LOT-FILM-0099` em cada lugar possível do dossiê.

## 13. Simulação contínua sem estado em memória

**O que é.** Numa API *stateless* (como funções serverless), cada requisição pode cair num servidor
novo, sem memória da chamada anterior. Para simular o tempo correndo aos poucos (ticks de 15 min)
sem depender de memória RAM, todo pedaço de estado em andamento precisa ir para o banco.

**Como está no TraceFloor.**
- O motor tem uma única função de tick de 15 minutos (`TICK_MINUTES = 15`, 32 ticks por turno de
  480 min) em [sim/engine.py](../sim/engine.py), com gerador semeado por `(fase, semente, turno,
  linha, tick)`.
- O que atravessa um tick (parada ativa, setup em andamento, rolo de filme montado e tempo ideal
  acumulado) fica persistido em `mes.lines` e `mes.shift_metrics`
  ([20261225000000_mes_continuous.sql](../supabase/migrations/20261225000000_mes_continuous.sql),
  AD-026). Assim, `32 × +15m`, `8 × +1h` e `1 × Rodar turno` produzem o mesmo resultado bit a bit.
- Dentro de um único pedido, `_Shift` mantém um buffer em memória e grava em lote no `flush()`
  dentro da mesma transação `FOR UPDATE`, unindo velocidade com atomicidade.

**Prova.** `test_step_size_invariance_determinism`, em [tests/test_ticks.py](../tests/test_ticks.py),
avança três partidas com a mesma semente em passos de 15 min, 1h e turno inteiro (inclusive entre
processos com `PYTHONHASHSEED` diferentes) e compara todas as tabelas do MES.

**Por que importa para a IA.** O agente vai investigar incidentes gerados tanto no modo turno a
turno quanto no relógio contínuo do Sandbox 24h; a invariância por passo garante que os dados do
MES não mudam conforme o ritmo em que o operador clicou.

## 14. Telemetria imutável vs. apontamento humano

**O que é.** Numa fábrica real (e num sistema auditável), o dado bruto que a máquina registrou nunca
é apagado nem sobrescrito quando um humano interpreta o evento: o registro da máquina fica intacto
e o apontamento humano vai para colunas próprias.

**Como está no TraceFloor.**
- `mes.downtime_events` mantém `class` (`planned`/`unplanned`) e `symptom` (ex.: `jam_seal`)
  imutáveis como telemetria da máquina.
- Quando o operador classifica uma parada na tela T2 Máquina (`PATCH /downtime/{event_id}` em
  [sim/operations.py](../sim/operations.py)), o sistema grava apenas `operator_reason` (catálogo
  fechado de 9 códigos), `operator_note` (até 200 caracteres) e `classified_at_shift`
  ([20261225000200_mes_operations.sql](../supabase/migrations/20261225000200_mes_operations.sql),
  AD-029).

**Prova.** `test_classify_downtime_preserves_telemetry`, em
[tests/test_operations.py](../tests/test_operations.py), classifica uma parada e confere que
`symptom` e `class` permanecem idênticos ao registro original.

**Por que importa para a IA.** Em cenários futuros de triagem, um operador pode apontar um motivo
errado (ex.: marcar `mechanical_failure` num defeito de filme); como a telemetria não foi
sobrescrita, o agente consegue confrontar o apontamento humano com os dados brutos da máquina.

## 15. Tokens semânticos e visualização intercambiável

**O que é.** Quando toda cor mora em variáveis com significado (*tokens semânticos*, como
`surface`, `action-primary-on`, `sky-t1`) e nenhuma regra de negócio vive nos componentes visuais,
dá para trocar tema (claro/escuro) e estilo inteiro (Diorama/Modo simples) sem duplicar rotas,
chamadas de API nem lógica.

**Como está no TraceFloor.**
- Todas as cores do tema claro, do tema escuro (`:root[data-theme='dark']`) e do diorama vivem
  exclusivamente em [web/src/styles/theme.css](../web/src/styles/theme.css) e são documentadas em
  [web/DESIGN.md](../web/DESIGN.md) (AD-030). O script `check:theme` falha o build se qualquer cor
  hex aparecer fora desse arquivo.
- A maquete SVG animada ([FactoryDiorama.tsx](../web/src/components/FactoryDiorama.tsx)) e o Modo
  simples ([LineCard.tsx](../web/src/components/LineCard.tsx)) consomem exatamente o mesmo
  `GameOut`, incluindo `stars` e `plant_oee` calculados em [sim/rules.py](../sim/rules.py) (AD-031).
- Animações CSS respeitam tanto `prefers-reduced-motion` do sistema quanto `data-motion="reduced"`
  no `<html>`, e os efeitos sonoros usam Web Audio API nativa mudo por padrão
  ([sound.ts](../web/src/lib/sound.ts)).

**Prova.** [web/e2e/diorama.spec.ts](../web/e2e/diorama.spec.ts) alterna Diorama ↔ Modo simples e
Claro ↔ Escuro em desktop (`1440 px`) e mobile (`390 px`), `en` e `pt-BR`, validando contraste WCAG
AA com `@axe-core/playwright`; [web/src/lib/dioramaState.test.ts](../web/src/lib/dioramaState.test.ts)
e [tests/test_rules.py](../tests/test_rules.py) provam o estado visual da esteira e as estrelas.
