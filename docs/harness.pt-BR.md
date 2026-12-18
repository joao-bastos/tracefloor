# O harness de desenvolvimento

**Versão 1.2, 18/12/2026.** English: [harness.md](harness.md). Os dois arquivos dizem a mesma
coisa; mude os dois juntos.

O harness é tudo o que fica em volta do agente de código para ele entregar uma fatia inteira com
pouca supervisão: o que ele lê, o que confere o trabalho dele, o que o impede de errar e o que prova
o resultado para o João sem depender da máquina dele. A meta: o João aprova um plano e um pull
request, e intervém no máximo uma vez no meio.

**Orientar, depois garantir.** O `AGENTS.md` diz ao agente o que fazer. Hooks e CI conferem que foi
feito, porque uma instrução pode ser esquecida e um programa que roda sempre, não.

## O ciclo de entrega

```mermaid
flowchart LR
    A[João aprova o plano] --> B[Agente constrói a fatia<br/>no próprio worktree]
    B --> C{Agente tenta encerrar}
    C -->|make check vermelho| B
    C -->|verde| D[make verify, commit,<br/>push, abre o PR]
    D --> E{CI no GitHub}
    E -->|vermelho| B
    E -->|verde| F[João lê o PR<br/>e aprova o merge]
```

| Etapa | Quem age | O que dá segurança |
| --- | --- | --- |
| Plano | João aprova | A skill `tlc-spec-lean`: critérios escritos antes do código |
| Construção | Agente | O `AGENTS.md`: o mapa, as regras, o que ele pode decidir |
| Encerrar a vez | Claude Code | O hook de encerramento roda o `make check` |
| Entrega | Agente | O `make verify` e o modelo de PR |
| Prova | GitHub | O CI roda o `make verify` numa máquina limpa |
| Merge | João | Uma regra de permissão pede o ok dele na tela |
| Limpeza | GitHub, o app, um hook | A branch, o worktree e a branch local somem sozinhos |

## Parte 1: o contrato e as checagens

### `AGENTS.md`

O único arquivo que todo agente de código lê; o `CLAUDE.md` só o importa (AD-015). Ele traz:

- **Um mapa:** qual pasta guarda o quê, e que o `STATE.md` vale mais que os documentos antigos.
- **Comandos:** qual rodar e quando.
- **Nunca quebrar:** as regras que toda mudança precisa manter: turnos determinísticos, `game_id`
  em toda chave, tipos da API gerados, códigos em vez de textos, uma IA que nunca vê a resposta.
- **O que você pode fazer:** três colunas. *Faça* (branch, código, testes, commit, push da branch,
  abrir PR); *decida e registre* (nomes, estrutura, escolhas reversíveis, dependências de
  desenvolvimento, ajustes na Surface aprovada); *pare e pergunte* (critérios aprovados e portas
  sem volta, nuvem, deploy, dinheiro, dependências do app, segredos, merge).
- **Ajustes na Surface são revisados no PR, não no meio da construção.** No piloto do S2, o agente
  mudou cinco detalhes da API aprovada sem perguntar antes. O João escolheu manter o trabalho
  fluindo: o agente ajusta a Surface enquanto constrói e lista cada mudança, com antes e depois, no
  PR. O João aprova junto com o merge, e o que ele recusar é desfeito antes. O custo é retrabalho
  quando ele recusa; no começo, com mudanças pequenas, sai mais barato que parar no meio.
- **Quando travar:** três tentativas falhas no mesmo erro, então para e explica. As perguntas vêm
  todas juntas.
- **Pronto significa:** cinco condições que um PR cumpre antes de o João ser chamado para o merge.

### `make check` e `make verify`

Os dois únicos comandos de checagem. Os documentos, o hook e o CI chamam esses dois, então a lista
de checagens mora num lugar só, o `Makefile` (AD-015).

| Comando | Roda | Tempo | Precisa de |
| --- | --- | --- | --- |
| `make check` | AD duplicado, lint e formatação do ruff, testes das regras, lint do front (ESLint, tokens do tema, tipos da API contra a API), checagem de tipos e build, testes unitários do front | uns 4 s | nada |
| `make verify` | o `make check`, todos os testes Python num banco descartável, testes de navegador em desktop e celular | uns 51 s | Docker, ou um banco em `TEST_DATABASE_URL` |
| `make setup` | `uv sync`, `npm ci`, o navegador do Playwright | uns 2 s com cache | internet |
| `make tidy` | apaga as branches locais que já entraram na `main` | uns 1 s | internet |

Os testes nunca tocam nos jogos salvos do João: cada execução cria um banco descartável e o apaga no
fim.

## Parte 2: travas automáticas

Todas moram no `.claude/settings.json` e no `Makefile` (AD-017).

### O hook de encerramento

O `.claude/hooks/stop_check.py` roda sempre que o agente tenta encerrar a vez dele.

1. Se o código é o mesmo da última vez verde, ele sai na hora (uns 0,05 s). Uma conversa que não
   muda nada nunca espera.
2. Senão, roda o `make check` na cópia em que o agente trabalha, worktree incluído.
3. **Verde:** o agente encerra. **Vermelho:** o encerramento é barrado e o fim da saída do erro
   volta para o agente, que continua trabalhando.
4. Depois de três encerramentos barrados seguidos, ele deixa o agente encerrar e mostra um aviso ao
   João. Enquanto o código não muda, os encerramentos seguintes só avisam, sem barrar.

Detalhes que importam:

- "O mesmo código" é um hash do commit, das mudanças não commitadas e dos arquivos novos. O estado
  fica dentro de `.git/`, um por worktree, e nunca é commitado.
- A conta de três segue a sequência de encerramentos barrados, não o código. Contar pelo código
  zeraria a cada correção, e o agente poderia ficar preso para sempre.
- Roda no `python3` do sistema (3.9 no macOS), só com a biblioteca padrão. O ruff ignora `.claude/`,
  porque formatar para Python 3.14 quebra o arquivo.
- O Claude Code também solta o agente depois de 8 bloqueios, mas essa conta zera sempre que o agente
  usa uma ferramenta, então não é um limite de verdade.

### Regras de permissão

Regras no `.claude/settings.json` que o Claude Code confere antes de rodar um comando.

| Regra | Comandos |
| --- | --- |
| **Pede o ok do João** | `gh pr merge`, `git push` para a `main`, qualquer comando `vercel`, `supabase link`, `supabase db push`, `supabase db reset`, `supabase migration repair`, qualquer comando `supabase` com `--remote` ou `--linked` |
| **Recusa** | push forçado: `git push --force`, `-f`, `--force-with-lease` |

Elas olham o texto do comando, então `git -C . push` ou um script passam por fora. São uma rede de
segurança embaixo da tabela do `AGENTS.md`, não uma substituta. Uma regra de pedir ok aparece mesmo
no modo automático (confirmado em 17/12/2026 com `gh pr merge --help`).

### Números de decisão duplicados

O `make decisions`, parte do `make check`, falha quando duas linhas do `.specs/STATE.md` têm o
mesmo número de AD. Existe porque duas conversas já escolheram o mesmo próximo número no mesmo dia.

### Worktrees e `make setup`

Uma conversa que altera arquivos trabalha no próprio worktree do Git, então duas conversas nunca
dividem uma branch. Um worktree novo não tem dependências: o `make check` falha com
`eslint: command not found` até o `make setup` rodar.

### Limpeza depois do merge

Um worktree ocupa uns 320 MB, 258 MB só de dependências do front, e cada fatia cria uma branch nova.
Ninguém precisa lembrar de limpar:

| O quê | Quem apaga | Quando |
| --- | --- | --- |
| A branch no GitHub | O GitHub: "Automatically delete head branches" está ligado | No merge |
| O worktree | O app do Claude: "Arquivar automaticamente após merge ou fechamento do PR" está ligado. Ele arquiva a conversa, e o worktree volta para a reserva do app, que o reaproveita ou apaga | Quando o PR entra |
| A branch local | O `make tidy`, que um hook `SessionStart` do `.claude/settings.json` roda sempre que uma conversa começa | Na conversa seguinte |

O `make tidy` usa `git branch -d`, que recusa uma branch que não entrou na `main`, e pula uma branch
ainda aberta num worktree. Trabalho que nunca chegou na `main` nunca é apagado. Arquivos que o Git
ignora, como um `.env`, somem com o worktree arquivado: não guarde lá nada que o `make setup` não
consiga refazer.

## Parte 3: CI e o pull request

### CI

O `.github/workflows/ci.yml` roda o `make verify` em cada pull request e em cada push na `main`
(AD-018).

- Uma máquina Ubuntu limpa, com um serviço `postgres:17` comum ao lado, a mesma versão principal que
  a Supabase roda no local. Sem Supabase e sem Docker dentro do job. Funciona porque os testes
  aplicam as migrações sozinhos e as migrações usam só SQL padrão.
- Sem segredos, com um token que só lê. Nunca toca no banco da nuvem nem na Vercel.
- Um push novo na mesma branch cancela o run que ficou velho.
- Numa falha, o relatório HTML do Playwright, com o rastro de cada teste de navegador que falhou,
  fica anexado ao run por 7 dias.
- Gratuito: o GitHub Actions não cobra de repositório público.
- Uns 2 minutos. Na primeira prova, uma regra quebrada de propósito deixou o CI vermelho em 54 s,
  com os dois testes que falharam nomeados no log.

**Ele avisa, não bloqueia.** Um run vermelho põe um ❌ no PR, e o botão de merge continua liberado.

### O modelo de pull request

O `.github/pull_request_template.md` abre cada PR com as seções do "Pronto significa": o que mudou,
as mudanças na Surface aprovada (antes e depois), qual teste prova cada critério, como testar, o que o João precisa entender e uma pergunta para ele.
O `gh pr create --body-file` pula o modelo, então o `AGENTS.md` manda o agente seguir as seções.

## O que ficou de fora, de propósito

| Não tem | Por quê | Quando entra |
| --- | --- | --- |
| Proteção da `main` | Ainda sem usuários: a velocidade ganha, e um merge ruim se desfaz com um revert | Quando o app for mostrado a alguém. O CI já existe, então é uma configuração do GitHub |
| Hook do Git que recusa commit na `main` | Também barraria o João, e o agente já usa branches | Junto com a proteção da `main` |
| `make verify` no hook de encerramento | 51 s a cada vez é atrito; ele roda antes de cada PR e no CI | Não planejado |
| Dois `make verify` ao mesmo tempo | Usam as mesmas portas, 8123 e 5199, então um falha | Se começar a atrapalhar |
| Preview por PR | Mexe na conta da Vercel | Decisão separada |
| Pedido de ok na tela sempre que a API muda | O João prefere revisar as mudanças na Surface no PR | Se uma mudança recusada um dia custar retrabalho de verdade |
| Auto-fix do CI, merge automático, agentes em paralelo | O ciclo básico precisa se provar antes | Depois do piloto do S2 |

## Como mudar o harness

- Mude `docs/harness.md` e `docs/harness.pt-BR.md` juntos e suba a versão: o número menor para uma
  peça nova ou alterada, o maior quando o próprio ciclo muda.
- Uma escolha que trabalhos futuros precisam seguir vai para o `.specs/STATE.md` como um AD novo.
- Prove cada trava quebrando-a de propósito, e diga no PR o que a prova mostrou.

## Histórico

| Versão | Data | Mudança | PR |
| --- | --- | --- | --- |
| 1.2 | 18/12/2026 | Ajustes na Surface revisados no PR, com seção própria no modelo | [#7](https://github.com/joao-bastos/tracefloor/pull/7) |
| 1.1 | 18/12/2026 | Limpeza depois do merge: `make tidy`, o hook, as configurações do GitHub e do app | [#6](https://github.com/joao-bastos/tracefloor/pull/6) |
| 1.0 | 18/12/2026 | Este documento | [#4](https://github.com/joao-bastos/tracefloor/pull/4) |
| — | 18/12/2026 | CI em cada PR e na `main`, modelo de PR (parte 3) | [#3](https://github.com/joao-bastos/tracefloor/pull/3) |
| — | 17/12/2026 | Hook de encerramento, regras de permissão, checagem de AD, `make setup` (parte 2) | [#2](https://github.com/joao-bastos/tracefloor/pull/2) |
| — | 17/12/2026 | `AGENTS.md`, `make check`, `make verify` (parte 1) | [#1](https://github.com/joao-bastos/tracefloor/pull/1) |
