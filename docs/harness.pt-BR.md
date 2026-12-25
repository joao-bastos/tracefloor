# O harness de desenvolvimento

**Versão 2.0, 24/12/2026.** English: [harness.md](harness.md). Os dois arquivos dizem a mesma
coisa; mude os dois juntos.

O harness é tudo o que fica em volta do agente de código para ele entregar uma feature inteira com
pouca supervisão: o que ele lê, o que confere o trabalho dele, o que o impede de errar e o que prova
o resultado para o João sem depender da máquina dele. A meta: o João aprova **um plano por
feature**; depois disso o agente constrói todas as fatias verticais em sequência, verifica tudo,
roda a revisão por subagente novo e a passada de correção, abre o PR, espera o CI ficar verde e faz
o merge automaticamente através de portões programáticos — só parando para decisões que realmente
precisam de um humano.

**Orientar, depois garantir.** O `AGENTS.md` diz ao agente o que fazer. Hooks e CI conferem que foi
feito, porque uma instrução pode ser esquecida e um programa que roda sempre, não.

## O ciclo de entrega

```mermaid
flowchart LR
    A[João aprova o plan.md] --> B[Agente constrói S1..Sn<br/>1 commit por fatia em 1 worktree]
    B --> C{Agente tenta encerrar}
    C -->|make check vermelho| B
    C -->|verde| D[Revisão por subagente novo<br/>+ fix pass + make verify]
    D --> E[Abre PR + espera CI]
    E -->|CI vermelho| B
    E -->|CI verde| F{Portão de merge<br/>guard_command.py}
    F -->|barrado| B
    F -->|tudo verde| G[gh pr merge --squash<br/>+ resumo de aprendizado]
```

| Etapa | Quem age | O que dá segurança |
| --- | --- | --- |
| Plano | João aprova | A skill `tlc-spec-lean`: critérios escritos antes do código, já quebrados por um subagente novo |
| Construção | Agente | O `AGENTS.md`: o mapa, as regras, 1 commit verificado por fatia vertical (`check_commit.py`) |
| Encerrar a vez | Antigravity e Claude Code | O hook de encerramento roda o `make check` (`.agents/hooks/stop_check.py`, `.claude/hooks/stop_check.py`) |
| Revisão | Subagente novo + Agente | Revisão `tlc-spec-lean` + passada de correção registradas no `plan.md` antes do merge |
| Entrega | Agente | `make verify`, modelo de PR, `docs/conceitos.md` |
| Prova | GitHub | O CI roda o `make verify` numa máquina limpa |
| Merge | Agente (com portão) | Portão programático em `.agents/hooks/guard_command.py` (AD-025) + regra de branch no GitHub |
| Limpeza | GitHub, o app, um hook | A branch, o worktree e a branch local somem sozinhos |

## Parte 1: o contrato e as checagens

### `AGENTS.md`

O único arquivo que todo agente de código lê; o `CLAUDE.md` só o importa (AD-015). Ele traz:

- **Um mapa:** qual pasta guarda o quê, e que o `STATE.md` vale mais que os documentos antigos.
- **Comandos:** qual rodar e quando.
- **Nunca quebrar:** as regras que toda mudança precisa manter: turnos determinísticos, `game_id`
  em toda chave, tipos da API gerados, códigos em vez de textos, uma IA que nunca vê a resposta.
- **O que você pode fazer:** três colunas. *Faça* (branch, código, testes, commitar cada fatia,
  push da branch, abrir PR, esperar o CI verde e fazer merge quando o portão passar); *decida e
  registre* (nomes, estrutura, escolhas reversíveis, dependências de desenvolvimento, ajustes na
  Surface aprovada); *pare e pergunte* (aprovar o `plan.md` inicial de uma feature, mudar critérios
  aprovados ou portas sem volta, nuvem, deploy, dinheiro, dependências do app, segredos).
- **1 PR por feature, 1 commit por fatia (AD-025).** Depois que o `plan.md` é aprovado, o agente
  percorre `S1 → S2 → ... → Sn` sem pausar entre fatias. Cada fatia vertical ganha seu commit
  verificado, seguido pela revisão `tlc-spec-lean` por subagente novo e passada de correção antes do
  merge.
- **Quando travar:** três tentativas falhas no mesmo erro (local ou no CI), então para e explica. As
  perguntas vêm todas juntas.
- **Pronto significa:** sete condições cumpridas antes do merge, encerrando com um resumo de
  aprendizado para o João e entradas novas no `docs/conceitos.md`.

### `make check` e `make verify`

Os dois únicos comandos de checagem. Os documentos, os hooks e o CI chamam esses dois, então a lista
de checagens mora num lugar só, o `Makefile` (AD-015).

| Comando | Roda | Tempo | Precisa de |
| --- | --- | --- | --- |
| `make check` | AD duplicado, lint e formatação do ruff, testes das regras, lint do front (ESLint, tokens do tema, tipos da API contra a API), checagem de tipos e build, testes unitários do front | uns 4 s | nada |
| `make verify` | o `make check`, todos os testes Python num banco descartável (incluindo `tests/test_harness.py`), testes de navegador em desktop e celular | uns 51 s | Docker, ou um banco em `TEST_DATABASE_URL` |
| `make setup` | `uv sync`, `npm ci`, o navegador do Playwright | uns 2 s com cache | internet |
| `make tidy` | apaga as branches locais que já entraram na `main` | uns 1 s | internet |

Os testes nunca tocam nos jogos salvos do João: cada execução cria um banco descartável e o apaga no
fim.

## Parte 2: travas automáticas (Antigravity + Claude Code)

Todas as travas valem **nos dois harnesses** — Antigravity (`.agents/hooks.json`) e Claude Code
(`.claude/settings.json`), compartilhando `.agents/hooks/guard_command.py` (AD-017, AD-025).

### O hook de encerramento

- Claude Code: `.claude/hooks/stop_check.py`
- Antigravity: `.agents/hooks/stop_check.py`

Os dois rodam sempre que o agente tenta encerrar a vez dele:

1. Se o código é o mesmo da última vez verde, sai na hora (uns 0,05 s). Uma conversa que não muda
   nada nunca espera.
2. Senão, roda o `make check` na cópia em que o agente trabalha, worktree incluído.
3. **Verde:** o agente encerra. **Vermelho:** o encerramento é barrado (`decision: "block"` no
   Claude Code, `decision: "continue"` no Antigravity) e o fim da saída do erro volta para o agente,
   que continua trabalhando.
4. Depois de três encerramentos barrados seguidos, solta o agente para nunca entrar em loop
   infinito.

Detalhes que importam:

- "O mesmo código" é um hash do commit, das mudanças não commitadas e dos arquivos novos. O estado
  fica dentro de `.git/`, um por worktree, e nunca é commitado.
- Os dois scripts rodam no `python3` do sistema (3.9 no macOS), só com a biblioteca padrão. O ruff
  ignora `.agents/` e `.claude/`, porque formatar para Python 3.14 quebraria o Python 3.9.

### Guardrail de comandos e portão programático de merge

O `.agents/hooks/guard_command.py` roda em `PreToolUse` antes de comandos de terminal (`run_command`
no Antigravity, `Bash` no Claude Code). O `.claude/settings.json` também mantém regras estáticas
como camada extra.

| Regra | Comandos | Comportamento |
| --- | --- | --- |
| **Recusa (`deny`)** | Push forçado (`--force`, `-f`, `--force-with-lease`), push direto para `main` (`HEAD:main`, `main`, ou `git push` estando na `main`), `gh pr merge --admin` | Sempre barrado |
| **Pede o ok do João (`ask`)** | Qualquer comando `vercel` / `npx vercel`; `supabase link`, `db push`, `db reset`, `migration repair`, ou qualquer `supabase` com `--remote` ou `--linked` | Pergunta ao João na tela |
| **Portão de merge (`allow` / `deny`)** | `gh pr merge` | Liberado **apenas** se: (1) estiver numa branch fora da `main` com árvore limpa; (2) PR estiver `OPEN` apontando para `main`; (3) todos os checks do CI tiverem terminado com `SUCCESS`, incluindo `verify`; (4) se o PR alterar código do app (`sim/`, `ai/`, `api/`, `web/`, `supabase/`) junto de um `.specs/features/*/plan.md` aprovado, tanto `**Review**: sent at ...` quanto `**Fix pass**: done` estiverem preenchidos |

### Números de decisão duplicados

O `make decisions`, parte do `make check`, falha quando duas linhas do `.specs/STATE.md` têm o
mesmo número de AD. Existe porque duas conversas já escolheram o mesmo próximo número no mesmo dia.

### Worktrees e `make setup`

Uma conversa que altera arquivos trabalha no próprio worktree do Git, então duas conversas nunca
dividem uma branch. Um worktree novo não tem dependências: o `make check` falha com
`eslint: command not found` até o `make setup` rodar.

### Limpeza depois do merge

| O quê | Quem apaga | Quando |
| --- | --- | --- |
| A branch no GitHub | O GitHub: "Automatically delete head branches" está ligado | No merge |
| O worktree | O auto-arquivamento do app do Claude, ou `git worktree remove` após o merge | Quando o PR entra |
| A branch local | O `make tidy`, rodado pelos hooks `SessionStart` em `.agents/hooks.json` e `.claude/settings.json` | Na conversa seguinte |

## Parte 3: CI e o pull request

### CI

O `.github/workflows/ci.yml` roda o `make verify` em cada pull request e em cada push na `main`
(AD-018).

- Máquina Ubuntu limpa + serviço `postgres:17` via `TEST_DATABASE_URL`, sem segredos, token só
  leitura, uns 2 minutos.
- Um push novo na mesma branch cancela o run que ficou velho.
- Numa falha, o relatório HTML do Playwright fica anexado por 7 dias.
- **Ruleset recomendado no GitHub para a `main`:** exigir que o check `verify` passe e bloquear push
  direto / force-push na `main`, reforçando o `.agents/hooks/guard_command.py` no servidor.

### O modelo de pull request

O `.github/pull_request_template.md` abre cada PR com as seções do "Pronto significa": o que mudou,
as mudanças na Surface aprovada (antes e depois), qual teste prova cada critério, como testar, o que
o João precisa entender e uma pergunta ou nota para ele.

## O que ficou de fora, de propósito

| Não tem | Por quê | Quando entra |
| --- | --- | --- |
| `make verify` no hook de encerramento | 51 s a cada vez é atrito; ele roda antes de cada PR e no CI | Não planejado |
| Dois `make verify` ao mesmo tempo | Usam as mesmas portas, 8123 e 5199, então um falha | Se começar a atrapalhar |
| Preview por PR | Mexe na conta da Vercel | Decisão separada |
| Merge automático sem CI verde | Um merge ruim quebraria a `main` para a próxima feature | Nunca |

## Como mudar o harness

- Mude `docs/harness.md` e `docs/harness.pt-BR.md` juntos e suba a versão: o número menor para uma
  peça nova ou alterada, o maior quando o próprio ciclo muda.
- Uma escolha que trabalhos futuros precisam seguir vai para o `.specs/STATE.md` como um AD novo.
- Prove cada trava quebrando-a de propósito (automatizado em `tests/test_harness.py`), e diga no PR
  o que a prova mostrou.

## Histórico

| Versão | Data | Mudança | PR |
| --- | --- | --- | --- |
| 2.0 | 24/12/2026 | Ciclo autônomo por feature (1 PR/feature, 1 commit/fatia), portão programático de merge (`guard_command.py`), hooks no Antigravity (`.agents/hooks.json`), suíte de testes do harness (AD-025) | — |
| 1.2 | 18/12/2026 | Ajustes na Surface revisados no PR, com seção própria no modelo | [#7](https://github.com/joao-bastos/tracefloor/pull/7) |
| 1.1 | 18/12/2026 | Limpeza depois do merge: `make tidy`, o hook, as configurações do GitHub e do app | [#6](https://github.com/joao-bastos/tracefloor/pull/6) |
| 1.0 | 18/12/2026 | Este documento | [#4](https://github.com/joao-bastos/tracefloor/pull/4) |
| — | 18/12/2026 | CI em cada PR e na `main`, modelo de PR (parte 3) | [#3](https://github.com/joao-bastos/tracefloor/pull/3) |
| — | 17/12/2026 | Hook de encerramento, regras de permissão, checagem de AD, `make setup` (parte 2) | [#2](https://github.com/joao-bastos/tracefloor/pull/2) |
| — | 17/12/2026 | `AGENTS.md`, `make check`, `make verify` (parte 1) | [#1](https://github.com/joao-bastos/tracefloor/pull/1) |
