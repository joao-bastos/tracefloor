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
| 4 | [Separar o gabarito dos dados](#4-separar-o-gabarito-dos-dados) | `sim/levels.py`, schemas `app` e `mes` | AD-012 |
| 5 | [Transação, trava e foto consistente](#5-transação-trava-e-foto-consistente) | `sim/store.py` | AD-013 |
| 6 | [Contrato tipado e tipos gerados](#6-contrato-tipado-e-tipos-gerados) | `api/models.py`, `web/src/api/schema.ts` | AD-004, AD-010 |
| 7 | [Códigos estáveis, tradução na tela](#7-códigos-estáveis-tradução-na-tela) | `api/errors.py`, `web/src/locales/` | AD-002, AD-003 |
| 8 | [Harness do agente de código](#8-harness-do-agente-de-código) | `AGENTS.md`, `.claude/`, `Makefile`, CI | AD-015, AD-017, AD-018 |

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
- O agente só poderá ler `mes` (AD-012). Hoje isso é a separação dos schemas; a trava de verdade
  (um usuário do banco sem acesso a `app`) entra com as ferramentas da IA.

**Prova.** Ainda não há teste: ele chega junto com a ferramenta que lê o banco.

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
- Um hook em `.claude/settings.json` roda `make check` quando o agente tenta terminar e o impede
  enquanto está vermelho (AD-017).
- O CI roda `make verify` em todo pull request contra um `postgres:17` limpo
  ([.github/workflows/ci.yml](../.github/workflows/ci.yml), AD-018). Ele avisa, não bloqueia.

**Prova.** Um pull request com teste quebrado fica vermelho no CI; o hook não deixa o agente encerrar
com o `make check` falhando.

**Por que importa para a IA.** É a mesma ideia que o agente de triagem vai precisar: ferramentas
limitadas, checagens automáticas da saída e um ponto onde ele para e chama uma pessoa.
