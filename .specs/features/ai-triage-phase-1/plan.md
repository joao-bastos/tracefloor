# AI Triage Phase 1

> **Rascunho.** Ainda não é o plano: guarda as perguntas e as respostas do João. Problema, critérios
> e desenho são escritos quando as perguntas abertas forem respondidas.
> Substitui a parte de IA de `.specs/features/backend-phase-1/plan.md`.

**Approved**: <escrito quando o João aprovar>

## Perguntas

| Q | Pergunta | Recomendação | Estado |
| --- | --- | --- | --- |
| Q1 | Escopo da Fase 1 | só backend: endpoint da triagem, comando de evals e tipos do dossiê gerados; sem tela | open |
| Q2 | Provedor do primeiro adaptador | Anthropic, com modelo barato e definido por configuração, mais um adaptador falso para os testes | open |
| Q3 | Quando a triagem roda | só quando alguém pede, um incidente por vez | open |
| Q4 | Evals com uma fase só | dez casos de `film_lot_defect` com sementes e turnos diferentes, com a limitação escrita: a causa é sempre a mesma; segunda fase antes da Fase 2 | open |
| Q5 | Como o eval dá nota | regras fixas no código: aponta `LOT-FILM-0042` e todo ID citado existe no `mes` da partida | open |
| Q6 | Limites de custo | 10 chamadas de ferramenta por triagem e US$ 1 por rodada de evals | open |
| Q7 | Onde guardar os dossiês | schema novo `ai`, com `game_id` na chave | open |
| Q8 | O que nunca pode acontecer | a IA ler `app` ou receber `level_id`; ID inventado no dossiê; SDK do provedor fora do adaptador; chave no repositório ou nos logs; ferramenta gravar no banco; laço de chamadas sem fim | open |
| Q9 | O ID `L1` não passa no formato da AD-009 | aceitar `L` seguido de número | answered - AD-022 |

## Answers

- 2026-12-20, sobre começar este plano e aposentar o `backend-phase-1` - user: "Sim"
- 2026-12-21, sobre Q9 - user: "O nome da linha pode ser l1 o id pode ser único. Não precisa ser string pode ser número tbm o que vc achar melhor. No TrakSYS lineid é int" → AD-022: o formato foi delegado; o ID continua `L1`, em texto.
