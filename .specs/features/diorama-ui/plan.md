# Diorama ilustrado, animações, tema escuro e som (`diorama-ui`)

**Approved**: 2026-12-25 - user: "Segue o recomendado"
**Settled mid-build:** none
**Review**: sent at 54dc369
**Fix pass**: done - corrigidos todos os 5 findings da revisão: (1) fumaça e lâmpadas em `FactoryDiorama.tsx` ficam estáticas quando `!shift_in_progress`, `status === 'finished'` ou `line.paused`; (2) `detectSoundTransition` em `dioramaState.ts` dispara `playAlert` também na escalada `alert → stopped` (sem repetir em `stopped` estável); (3) SVG da T1 renderiza marcadores próprios (`data-station-cue`) e lâmpada coerente para `maintenance`, `setup`, `starved` e `paused` + biscoitos cobrindo toda a esteira com `<clipPath>`; (4) `EntryDioramaBanner.tsx` usa `viewBox="0 0 1200 220"` com `xMidYMid meet` (zero corte no topo em 1440 px) e `<clipPath>` na janela da fábrica; (5) `SkyIcon` usa `<path>` real de lua crescente em vez de círculo recortado em `--color-sky-t3` + testes de regressão em `dioramaState.test.ts` e `diorama.spec.ts` e conceito #15 em `docs/conceitos.md`
**Break the plan:** round 1 - critical: 1, high: 6 - (C1) padrão `view: "diorama"` + abas L1/L2 no mobile quebraria os testes E2E existentes de Modo simples: os 6 specs E2E antigos passam a iniciar explicitamente em `plain` via `localStorage` mantendo 100% da regressão de Modo simples sem alterar asserções, enquanto `diorama.spec.ts` testa a 1ª visita em `diorama` em 1440/390 px (Changes underneath, critérios 2, 3, 17); (H1) `GameOut` não tinha OEE consolidado da planta e `round(mean)` usava arredondamento banker's: adicionados `GameOut.plant_oee` ponderado por `planned_time` e `sim/rules.py#plant_shift_stars` com arredondamento half-up explícito `floor(mean + 0.5)` (Surface, Landing door 2, critérios 6, 10); (H2) `.btn-primary` e badge `ALERT` usavam `text-text-primary` e falhariam contraste AA no tema escuro + sombras fixas `#1a1a1a`: adicionados `--color-action-primary-on`, `--color-status-alert-on` e `--color-shadow` em `theme.css` / `DESIGN.md` (Landing door 1, critérios 1, 15); (H3) `live_status` ficava `'running'` após pausa imediata ou fim de turno/jogo e conflituava com `status === 'alert'`: definida tabela explícita de precedência visual `(game.status, shift_in_progress, line.paused, live_status, status)` em `web/src/lib/dioramaState.ts` testada no Vitest (critério 8); (H4) até 50 `open_incidents` no Sandbox empilhariam bolhas e incidentes em duas linhas sumiriam na aba L2 mobile: teto de 1 bolha por linha (incidente aberto mais recente daquela linha, com contador `+N` se houver mais) replicada em cada linha afetada (critérios 9, 12); (H5) Web Audio API após `fetch`/`setTimeout` ficava suspensa pós-reload ou exauria contextos em `Play 5x`: singleton `AudioContext` desbloqueado sincronicamente no clique do usuário (`unlockAudio()`) e disparo apenas em transições de estado (Must never, critérios 13, 14); (H6) `tracefloor.motion` não tinha `data-motion` em `<html>` nem controle na UI: adicionados `data-motion="system|reduced"` em `<html>` e botão de movimento reduzido na `TopBar` (Landing door 1, critérios 2, 4, 8)

## Problem

Hoje o simulador MES do TraceFloor funciona completo apenas no **modo simples** (`Plain view`) e no **tema claro**: a T0 Entrada e a T1 Fábrica exibem apenas caixas retangulares estáticas, sem representação visual das esteiras, dos biscoitos circulando, do céu mudando entre os turnos `T1`/`T2`/`T3`, de fumaça ou luzes de parada, de estrelas do turno, de tema escuro (noite) nem de retorno sonoro opcional. Quem paga é o João (no portfólio e no aprendizado visual do MES) e quem visita o projeto (recrutadores técnicos e engenheiros de MES), porque os primeiros 10 segundos na tela ainda não entregam a metáfora de fábrica-diorama gamificada definida em `docs/frontend.md` §1.1. Não há evidência medida; a fonte é o pedido direto do João e `docs/frontend.md`.

Quando isto entrar: o João abre a T0 Entrada e a T1 Fábrica numa **maquete-diorama SVG ilustrada e animada** (colina, céu mudando entre `T1`/`T2`/`T3`, duas esteiras com biscoitos andando conforme o relógio contínuo de 15 min, fumaça e luz nas paradas, estrelas do turno sempre ao lado do OEE real e bilhete decorativo de turno), alterna a qualquer momento entre **Diorama** e **Modo simples** (mantendo 100% dos mesmos dados, rotas e ações), troca entre **tema claro (dia)** e **tema escuro (noite)** com contraste WCAG AA em todas as telas (`T0`, `T1`, `PCP`, `T2`, `T4`), ativa/desativa **som opcional** (desligado por padrão) e **movimento reduzido** (`prefers-reduced-motion` + botão na barra superior) — preservando integralmente o motor MES e o `ai/` S1 congelado na `main`.

## Must never

| Must never | Mechanism | Criterion |
| --- | --- | --- |
| quebrar ou esconder qualquer dado, rota ou ação já existente no Modo simples (`Plain view`) ou no `ai/` S1 congelado | o Diorama é estritamente uma camada de apresentação sobre as mesmas rotas, queries e mutações do `web/src/api/client.ts`; `Plain view` mantém os mesmos componentes, `data-testid` e ações; `ai/` não é tocado; os 6 specs E2E existentes iniciam em `plain` via `localStorage` para manter 100% da regressão de Modo simples enquanto `diorama.spec.ts` testa a 1ª visita em `diorama` | 3, 15, 17, 18, 19 |
| introduzir cor hex solta fora de `web/src/styles/theme.css`, texto literal fora de `t('...')` ou falha de contraste WCAG AA (claro ou escuro) | `npm --prefix web run check:theme` bloqueia qualquer cor hex fora de `theme.css`; tokens dedicados `--color-action-primary-on` e `--color-status-alert-on` mantêm contraste AA em botões primários e badges `ALERT` no tema escuro; `eslint-plugin-i18next` bloqueia textos fixos; `web/e2e/diorama.spec.ts` roda `@axe-core/playwright` em claro e escuro, diorama e simples, `en` e `pt-BR`, desktop `1440 px` e mobile `390 px` com zero violações `serious`/`critical` | 1, 15, 16, 17 |
| comunicar status apenas por cor ou animação (ou esconder máquinas de leitores de tela usando `<canvas>`) | a maquete usa SVG semântico + controles `<Link>` acessíveis com `aria-label`, `data-testid`, `data-status`, `data-live-status` e `StatusBadge` (ícone + texto + cor); fumaça e luzes são apenas reforço decorativo (`aria-hidden`) | 7, 8, 9, 17 |
| violar `prefers-reduced-motion`, bloquear cliques durante animações, tocar som sem consentimento ou vazar `AudioContext` em `Play 5x` | CSS condiciona animações a `prefers-reduced-motion: no-preference` e `:root:not([data-motion="reduced"])`; nenhuma animação trava cliques; som inicia `off`, usa um único `AudioContext` singleton desbloqueado sincronicamente em gestos do usuário (`unlockAudio()`), dispara apenas em transições de estado e ignora falhas se Web Audio API estiver indisponível | 2, 4, 8, 13, 14 |
| exibir estrelas do turno sem o OEE real ao lado ou duplicar faixas de cálculo de estrelas/OEE da planta no TypeScript | `sim/rules.py#shift_stars`, `plant_shift_stars` e `plant_oee` (ponderado por `planned_time`) rodam no backend (AD-019) e são expostos em `LineOut.stars`, `GameOut.shift_stars` e `GameOut.plant_oee`; `StarRating` sempre renderiza o OEE real vindo da API ao lado das estrelas | 6, 10 |
| vazar ou contradizer o gabarito de cenários plantados no bilhete decorativo de turno | `ShiftNote` escolhe frases puramente decorativas e neutras em `en`/`pt-BR` indexadas apenas por `(day, shift)` — nunca lê `level_id` nem menciona lote específico | 11 |

## External behavior

None - nada fora da máquina é chamado: o diorama usa SVG/CSS locais e a Web Audio API nativa do navegador (com degradação segura se indisponível), sem CDNs de mídia, sem fontes remotas extras e sem chamadas de LLM (`ai/` permanece congelado).

## Shape

Reutiliza integralmente o motor MES (`sim/`), os endpoints REST (`api/main.py`) e o cliente tipado (`web/src/api/client.ts`) já entregues em `mes-simulator`, adicionando apenas as funções puras de estrelas e OEE consolidado em `sim/rules.py` e uma camada visual intercambiável em `web/`. As regras que decidem valores exibidos (`shift_stars`, `plant_shift_stars`, `plant_oee`) rodam em `sim/rules.py` (testadas sem banco em `tests/test_rules.py`), e a função pura de estado visual da esteira (`dioramaState.ts`) roda testada no Vitest.

1. `GET /api/games/{game_id}` / `POST /api/games` / `POST /ticks` / `POST /shifts` -> `sim/store.py#read_state` (exists) -> chama `sim/rules.py#shift_stars`, `plant_shift_stars` e `plant_oee` (door 2), devolvendo `LineOut.stars`, `GameOut.shift_stars` e `GameOut.plant_oee` via `api/models.py` (exists)
2. Navegador abre qualquer rota -> `web/src/lib/preferences.ts` (door 1) lê `localStorage` (`tracefloor.view`, `tracefloor.theme`, `tracefloor.sound`, `tracefloor.motion`) e aplica `data-theme`, `data-view` e `data-motion` em `<html>`
3. `web/src/components/TopBar.tsx` (exists) oferece os alternadores **Diorama / Modo simples**, **Claro / Escuro**, **Movimento reduzido** e **Som** (mudo por padrão), sincronizando `preferences.ts` (door 1) e chamando `sound.ts#unlockAudio` ao ligar o som
4. Em T0 (`Entry.tsx`, exists) e T1 (`Factory.tsx`, exists), quando `view === 'diorama'`, a página renderiza `EntryDioramaBanner` (new) e `FactoryDiorama` (new) — usando `dioramaState.ts` (new), `StarRating` (new) e `ShiftNote` (new); quando `view === 'plain'`, renderiza exatamente o layout ISA-101 atual
5. Em cliques operacionais e transições de resposta da API (novo `alert`/`stopped` ou fechamento de turno), `web/src/lib/sound.ts` (new) desbloqueia sincronicamente o `AudioContext` singleton no clique e sintetiza o efeito via Web Audio API somente se `sound === 'on'`
6. `PCP`, `T2 Máquina` e `T4 Rastreio` (exist) consomem os tokens semânticos de `web/src/styles/theme.css` (door 1, incluindo `-on` e `[data-theme="dark"]`), adaptando para tema escuro e exibindo detalhes visuais coerentes sem alterar tabelas nem ações

```mermaid
sequenceDiagram
    participant U as Usuário
    participant TB as TopBar + preferences (door 1)
    participant T0 as Entry.tsx + EntryDioramaBanner
    participant T1 as Factory.tsx + FactoryDiorama + dioramaState.ts + StarRating + ShiftNote
    participant SND as sound.ts
    participant API as api/main.py + api/models.py
    participant SIM as sim/store.py#read_state + sim/rules.py (door 2)
    U->>TB: 3. Alterna Diorama/Simples, Claro/Escuro, Movimento ou Som
    TB->>SND: 3. unlockAudio() se som ligado
    TB->>T0: 2. Atualiza data-theme, data-view e data-motion
    TB->>T1: 2. Atualiza data-theme, data-view e data-motion
    U->>T1: 4. Clica +15m / Play / Rodar turno
    T1->>SND: 5. unlockAudio() sincronamente no clique (se som ligado)
    T1->>API: 1. POST /ticks ou /shifts
    API->>SIM: 1. read_state -> shift_stars, plant_shift_stars, plant_oee
    SIM-->>API: 1. GameOut (stars, shift_stars, plant_oee)
    API-->>T1: 1. GameOut serializado
    T1->>SND: 5. Sintetiza som somente em transição de estado
    T1-->>U: 4. Atualiza céu, esteiras, fumaça, estrelas e bilhete
```

**Changes underneath**

| Front | What changes |
| --- | --- |
| domain | conceitos novos `shift_stars` (`1..3` ou `null`) e `plant_oee` (OEE ponderado por `planned_time`, AD-031); nenhuma regra MES existente muda de significado |
| stored data | nothing to migrate — zero migration nova de banco; `stars`, `shift_stars` e `plant_oee` são calculados sob demanda em `sim/store.py#read_state` a partir de `mes.shift_metrics`; preferências visuais vivem no `localStorage` |
| readers | `Factory.tsx`, `LineCard.tsx`, `FactoryDiorama.tsx` passam a ler `line.stars`, `game.shift_stars` e `game.plant_oee`; `Entry.tsx`, `Pcp.tsx`, `StationDetail.tsx` e `LotTrace.tsx` reagem a `data-theme`; os 6 specs E2E existentes de Modo simples passam a inicializar `tracefloor.view = 'plain'` via helper compartilhado em `web/e2e/helpers.ts` mantendo 100% das asserções originais de Modo simples |
| shared code | `sim/store.py#read_state` adiciona `stars` por linha, `shift_stars` e `plant_oee` — callers (`grep -rn "read_state" sim/ api/ tests/`): `sim/store.py`, `sim/engine.py`, `sim/operations.py`; `api/models.py#LineOut` e `GameOut` ganham campos aditivos (regenerando `web/src/api/schema.ts`); `web/src/styles/index.css`, `StationBox.tsx` e `StationDetail.tsx` trocam `text-text-primary` em `.btn-primary` e badge `ALERT` por `text-action-primary-on` e `text-status-alert-on` |

```mermaid
erDiagram
    GAME_OUT ||--|{ LINE_OUT : "exposes plant_oee, shift_stars & line.stars"
    LOCAL_STORAGE ||--|| UI_PREFERENCES : "persists view, theme, sound, motion"
```

New: nothing - read only no Postgres (nenhuma tabela nem coluna nova no banco). Preferências de UI ficam no `localStorage` do navegador (door 1).

```mermaid
stateDiagram-v2
    [*] --> DioramaLightMuted : primeira visita (padrão)
    DioramaLightMuted --> PlainView : clique em Modo simples
    PlainView --> DioramaLightMuted : clique em Diorama
    DioramaLightMuted --> DioramaDark : clique em Tema escuro
    DioramaDark --> DioramaLightMuted : clique em Tema claro
    DioramaLightMuted --> ReducedMotion : clique em Movimento reduzido
    ReducedMotion --> DioramaLightMuted : desativa Movimento reduzido
    DioramaLightMuted --> SoundOn : clique em Som (gesto do usuário)
    SoundOn --> DioramaLightMuted : clique em Mudo
```

## Surface

| Route | In | Out | Status | Who |
| --- | --- | --- | --- | --- |
| `GET /api/games/{game_id}` | — | `GameOut` (adiciona `plant_oee`, `shift_stars` e `lines[].stars`, inteiros/float anuláveis) | `200`, `404 game_not_found`, `503 database_unavailable` | anyone |
| `POST /api/games` | `{level_id, seed?}` | `GameOut` (com `plant_oee: null`, `shift_stars: null` e `lines[].stars: null`) | `201`, `422 invalid_request`, `503 database_unavailable` | anyone |
| `POST /api/games/{game_id}/ticks` | `{steps?}` | `GameOut` (com `plant_oee`, `shift_stars` e `lines[].stars` atualizados) | `200`, `404 game_not_found`, `409 game_finished`, `422 invalid_steps`, `503 database_unavailable` | anyone |
| `POST /api/games/{game_id}/shifts` | — | `GameOut` (com `plant_oee`, `shift_stars` e `lines[].stars` atualizados) | `200`, `404 game_not_found`, `409 game_finished`, `503 database_unavailable` | anyone |

Nenhuma rota HTTP nova nem alteração de erro/status. Todas as rotas do front (`/`, `/games/:gameId`, `/games/:gameId/pcp`, `/games/:gameId/stations/:stationId`, `/games/:gameId/lots/:lotId`) permanecem idênticas.

## Landing

| One-way door | Literal shape | Alternative rejected |
| --- | --- | --- |
| 1. Contrato de tema claro/escuro, modo Diorama/Simples e preferências persistidas (futura AD-030) | chaves `localStorage`: `tracefloor.view` (`'diorama' \| 'plain'`), `tracefloor.theme` (`'light' \| 'dark'`), `tracefloor.sound` (`'off' \| 'on'`), `tracefloor.motion` (`'system' \| 'reduced'`); atributos em `<html>`: `data-theme="light\|dark"`, `data-view="diorama\|plain"` e `data-motion="system\|reduced"`; tokens semânticos em `web/src/styles/theme.css` (`--color-action-primary-on`, `--color-status-alert-on`, `--color-shadow`, `--color-sky-t1`, `--color-sky-t2`, `--color-sky-t3`, `--color-hill`, `--color-belt`, `--color-belt-stripe`, `--color-cookie`, `--color-smoke`, `--color-star-filled`, `--color-star-empty`, sombras usando `var(--color-shadow)` e overrides de `[data-theme="dark"]` com contraste WCAG AA) documentados em `web/DESIGN.md` | hardcodar classes `dark:` soltas fora de `theme.css`, reutilizar `text-text-primary` sobre preenchimentos vivos no escuro ou criar rotas separadas `/diorama/...` — quebraria `check:theme`, reprovaria no contraste AA e quebraria links compartilhados entre modos |
| 2. Regra pura de estrelas e OEE consolidado da planta na API (futura AD-031) | `sim/rules.py#shift_stars(oee, scrap_rate)`: `None` se `oee is None`; `3` se `oee >= 0.85` e `(scrap_rate is None or scrap_rate < 0.02)`; `2` se `oee >= 0.70` e `(scrap_rate is None or scrap_rate < 0.04)`; senão `1`. `sim/rules.py#plant_shift_stars(stars_list)`: `None` se vazia, senão `math.floor(sum(s)/len(s) + 0.5)` (half-up determinístico, sem banker's rounding). `sim/rules.py#plant_oee(lines_metrics)`: média de `oee` ponderada por `planned_time` das linhas com `oee is not None` (arredondada a 4 casas, ou `None` se nenhuma linha rodou). Expostos como `LineOut.stars`, `GameOut.shift_stars` e `GameOut.plant_oee` | calcular estrelas ou OEE médio da planta no React ou usar `round()` (banker's rounding assimétrico) — violaria AD-019 e distorceria o OEE quando L1 e L2 rodam tempos planejados diferentes |

- Nothing else in this change is hard to reverse

## Criteria

### S1: Preferências globais (Diorama/Simples, Claro/Escuro, Movimento, Som), tokens em `DESIGN.md`/`theme.css` e T0 Entrada ilustrada (P1)

O João alterna entre **Diorama** e **Modo simples**, **Claro (dia)** e **Escuro (noite)**, **Movimento reduzido** e **Som** direto na barra superior com persistência em `localStorage`, e vê a T0 Entrada com a ilustração da fábrica na colina no modo Diorama.

**Acceptance Criteria**

1. The sistema SHALL estender `web/DESIGN.md` e `web/src/styles/theme.css` com os tokens do tema escuro (`[data-theme="dark"]`), tokens de texto sobre preenchimento (`--color-action-primary-on`, `--color-status-alert-on`), `--color-shadow` aplicado em `--shadow-rest`/`--shadow-pressed`, e os tokens do diorama (`sky-t1`, `sky-t2`, `sky-t3`, `hill`, `belt`, `belt-stripe`, `cookie`, `smoke`, `star-filled`, `star-empty`), mantendo zero cor hex fora de `web/src/styles/theme.css` (`npm --prefix web run check:theme` verde) e contraste WCAG AA (≥ 4,5:1 texto normal, ≥ 3:1 texto grande/ícones) nos dois temas
2. WHEN o usuário abre o app pela primeira vez (sem chaves em `localStorage`) THEN o sistema SHALL iniciar com `view: "diorama"`, `theme: "light"`, `sound: "off"` e `motion: "system"`, aplicando `data-view`, `data-theme` e `data-motion` no elemento `<html>`
   - recarregar a página preserva as 4 chaves gravadas em `localStorage` (`tracefloor.view`, `tracefloor.theme`, `tracefloor.sound`, `tracefloor.motion`)
   - se `localStorage` contiver valor corrompido/desconhecido, faz fallback seguro para o valor padrão sem lançar erro
3. WHEN o usuário usa o alternador **Diorama / Modo simples** (`Diorama / Plain view`) na `TopBar` THEN o sistema SHALL trocar entre as duas visualizações no lugar sem recarregar a página, sem perder estado de formulário nem posição de rota, mantendo os mesmos dados e ações disponíveis
   - os 6 specs E2E existentes (`play.spec.ts`, `pcp.spec.ts`, `sandbox.spec.ts`, `recipes.spec.ts`, `operations.spec.ts`, `visibility.spec.ts`) inicializam `tracefloor.view = 'plain'` via helper compartilhado e passam integralmente sem alterar nenhuma asserção de Modo simples
4. WHEN o usuário usa os controles **Claro / Escuro** (`Light / Dark`), **Movimento reduzido** (`Reduced motion`) ou **Som** (`Sound off / Sound on`, sempre visível e desligado por padrão) na `TopBar` THEN o sistema SHALL atualizar `data-theme`, `data-motion` ou estado de som imediatamente, persistir no `localStorage` e refletir o estado acessível via `aria-pressed` e rótulo traduzido em `en` e `pt-BR`
5. WHEN o usuário abre a T0 Entrada (`/`) no modo **Diorama** THEN a interface SHALL exibir a ilustração SVG da colina e da fábrica em miniatura acima das opções de jogo (adaptada ao tema claro/escuro), mantendo o cartão **Modo Sandbox 24h** e a lista das 5 fases (`1 / 5 available`); ao alternar para **Modo simples**, a ilustração desaparece mantendo a tela limpa atual

### S2: Maquete SVG animada da T1 Fábrica, céu por turno, estrelas reais e bilhete de turno (P1)

O João acompanha a fábrica viva na T1 no modo Diorama: céu mudando entre T1/T2/T3, duas esteiras com biscoitos andando, fumaça e luz nas paradas, estrelas do turno ao lado do OEE real, bilhete decorativo de turno e abas por linha no celular.

**Acceptance Criteria**

6. The módulo `sim/rules.py` SHALL expor as funções puras `shift_stars(oee, scrap_rate)`, `plant_shift_stars(stars_list)` e `plant_oee(lines_metrics)`, e `sim/store.py#read_state` SHALL devolver `LineOut.stars`, `GameOut.shift_stars` e `GameOut.plant_oee`, com os limites:
   - `shift_stars(None, None)` → `None`
   - `shift_stars(0.85, 0.019)` → `3`; `shift_stars(0.85, 0.02)` → `2` (fronteira)
   - `shift_stars(0.70, 0.039)` → `2`; `shift_stars(0.69, 0.01)` → `1`; `shift_stars(0.80, 0.04)` → `1` (fronteira)
   - `plant_shift_stars([3, 2])` → `3`; `plant_shift_stars([2, 1])` → `2`; `plant_shift_stars([3, 1])` → `2`; `plant_shift_stars([])` → `None` (half-up determinístico, sem banker's rounding)
   - `plant_oee([(0.90, 300.0), (0.60, 100.0)])` → `0.825`; `plant_oee([])` → `None`
7. WHEN o usuário abre a T1 Fábrica (`/games/:gameId`) no modo **Diorama** THEN a interface SHALL renderizar uma maquete SVG acessível (`FactoryDiorama`) exibindo:
   - céu com cor/elementos (sol/tarde/lua e estrelas) condicionados ao turno atual (`T1` manhã, `T2` tarde, `T3` noite, e visual noturno no tema escuro)
   - as 2 linhas (`L1`, `L2`) como esteiras ilustradas contendo as 3 estações em ordem (`FORM → FLOW → INSP`), cada estação sendo um `<Link>` clicável para `/games/:gameId/stations/:stationId` com `data-testid={station_id}`, `data-status`, `data-live-status` e `StatusBadge` visível (ícone + texto + cor)
   - controles de pausa/retomada por linha (`Pause line` / `Resume line`), relógio contínuo (`Play/Pause`, `1x/5x`, `+15m`, `+1h`, `Finish shift`) e KPIs de OEE/A×P×Q/Refugo/Pacotes bons idênticos ao Modo simples
8. The função pura `web/src/lib/dioramaState.ts` SHALL determinar o estado visual de cada esteira e estação com precedência estrita:
   - (1) se `game.status === 'finished'` ou `!game.shift_in_progress` → esteira parada (`beltRunning = false`); estações exibem reforço estático do status acumulado (`stopped`/`alert`) sem biscoitos em movimento
   - (2) senão se `line.paused` → esteira imediatamente parada (`beltRunning = false`, `lineVisual = 'paused'`) mesmo antes do próximo tick
   - (3) senão se qualquer estação da linha tem `live_status` em `('stopped', 'starved', 'maintenance', 'setup', 'idle')` → esteira parada com o indicador correspondente na estação afetada (fumaça + luz vermelha em `stopped`, falta de material em `starved`, manutenção/setup)
   - (4) senão (`live_status === 'running'`) → biscoitos animam pela esteira (mais rápido em `5x` do que em `1x`), mantendo a luz âmbar acesa na estação se o `status` acumulado for `alert`
   - com `prefers-reduced-motion: reduce` ou `data-motion="reduced"`, nenhuma animação CSS de movimento (biscoitos, fumaça, pulso) roda e os estados mudam instantaneamente
9. WHEN existem incidentes abertos em `GameOut.open_incidents` no modo **Diorama** THEN a maquete SHALL exibir **no máximo 1 bolha de incidente por linha** (o incidente aberto mais recente que envolva alguma estação daquela linha, replicado em cada linha afetada quando um incidente envolve `L1` e `L2`, com contador `+N` se houver mais incidentes abertos naquela linha), clicável para a T2 da estação afetada naquela linha, mantendo o painel completo de **Incidentes abertos** abaixo
10. WHEN `LineOut.stars` ou `GameOut.shift_stars` for não nulo THEN o componente `StarRating` SHALL renderizar 1 a 3 estrelas preenchidas com texto acessível (`aria-label`) e SEMPRE exibir o percentual real vindo da API (`line.oee` ou `game.plant_oee`, formatado via `Intl`) imediatamente ao lado — nunca apenas estrelas
11. WHEN a T1 Fábrica está no modo **Diorama** THEN a tela SHALL exibir um **Bilhete de turno** (`ShiftNote`) decorativo com frase traduzida (`en` / `pt-BR`) selecionada deterministicamente por `(day, shift)` — oculto no Modo simples e sem nunca mencionar `level_id` ou lote específico
12. WHEN o usuário abre a T1 Fábrica no modo **Diorama** em tela mobile (`390 px`) THEN a maquete SHALL exibir **uma linha por vez** controlada por abas acessíveis (`Linha 1` / `Linha 2`, `role="tablist"`), exibindo a bolha de incidente da linha selecionada (inclusive para incidentes em duas linhas como `INC-0001`), com a barra de controles do relógio fixa no rodapé e zero rolagem horizontal (`scrollWidth <= clientWidth`)

### S3: Som sintetizado opcional (Web Audio API), tema escuro completo em PCP / T2 / T4 e matriz E2E (P1)

Todas as telas do app suportam tema claro e escuro com contraste AA, efeitos sonoros sutis opcionais e cobertura automatizada completa de layout, acessibilidade e tradução.

**Acceptance Criteria**

13. WHILE `sound === 'on'`, `web/src/lib/sound.ts` SHALL reutilizar um único `AudioContext` singleton desbloqueado sincronicamente no manipulador de clique do usuário (`unlockAudio()` nos botões de som, `Play`, `+15m`, `+1h`, `Finish shift`, `Run shift`) e SHALL sintetizar sons sutis via Web Audio API nativa exclusivamente em transições de estado (clique tátil, alerta quando uma estação entra em `alert`/`stopped` ou acorde breve quando `shifts_run` incrementa) — nunca na montagem inicial nem repetindo alarme a cada tick; WHILE `sound === 'off'` (padrão), nenhum `AudioContext` é criado
14. IF o navegador não expõe `AudioContext` / `webkitAudioContext` ou bloqueia reprodução automática THEN `web/src/lib/sound.ts` SHALL falhar silenciosamente sem lançar exceção nem afetar o avanço do simulador
15. WHEN o usuário navega para **PCP** (`/games/:gameId/pcp`), **T2 Máquina** (`/games/:gameId/stations/:stationId`) ou **T4 Rastreio de lote** (`/games/:gameId/lots/:lotId`) com `theme === 'dark'` ou `view === 'diorama'` THEN todas as superfícies, tabelas, inputs, badges ISA-101 (`ALERT` com `--color-status-alert-on`), botões primários (`--color-action-primary-on`) e conectores visuais de genealogia SHALL usar exclusivamente tokens de `theme.css` com contraste WCAG AA e zero regressão funcional
16. The chaveamento de idioma (`EN` / `PT-BR`) SHALL cobrir 100% dos novos rótulos do Diorama, tema, movimento reduzido, som, estrelas, bilhete de turno e abas mobile em `web/src/locales/en/common.json` e `web/src/locales/pt-BR/common.json` (passando `web/src/locales/locales.test.ts` e `eslint-plugin-i18next`)
17. The suíte E2E `web/e2e/diorama.spec.ts` SHALL verificar no Chromium com `localStorage` inicial vazio (desktop `1440 px` e mobile `390 px`, `en` e `pt-BR`): abertura padrão em Diorama, alternância Diorama ↔ Modo simples, Claro ↔ Escuro em todas as telas (`T0`, `T1`, `PCP`, `T2`, `T4`), Movimento reduzido + `prefers-reduced-motion`, Som mudo/ligado, estrelas com OEE real ao lado, abas mobile L1/L2 (inclusive `INC-0001` visível nas duas abas), navegação da maquete para T2 e T4, zero rolagem horizontal e zero violações `serious`/`critical` no `@axe-core/playwright` em todos os cenários
18. The comando `make verify` SHALL passar integralmente (incluindo `tests/test_triage.py`, os testes unitários de `dioramaState.ts` e `shift_stars`/`plant_oee` e os 6 specs E2E de Modo simples + `diorama.spec.ts`), sem nenhuma nova dependência de aplicativo em `pyproject.toml` ou `web/package.json`
19. WHEN o usuário alterna para **Modo simples** (`Plain view`) na T1 ou na T0 THEN a página SHALL ocultar a maquete SVG, o bilhete de turno e as animações, mantendo 100% dos cartões, KPIs, botões operacionais e rotas acessíveis

## Out of scope

| Excluded | Why |
| --- | --- |
| Mascote **Crumb**, caixa de diálogo de investigação (T5), ficha de caso (T6) e sua jogada (T7) | Pertencem à retomada da frente de **IA** (`ai-triage`), pois a fala e animações do mascote são dirigidas pelo dossiê real e pelas chamadas de ferramenta |
| Galeria de Conquistas (T9), Placar histórico (T8), Evals (T10), SOPs (T11), Como funciona (T12) e tela dedicada de Configuração (T13) | Conquistas e Placar dependem das métricas da IA (acurácia, custo, recusa segura); os controles essenciais de preferência (Diorama/Simples, Claro/Escuro, Movimento, Som, EN/PT-BR) já ficam acessíveis na `TopBar` |
| Desbloquear as fases 2–5 (`changeover_micro_stops`, `dough_moisture`, `external_power_outage`, `inconclusive_data`) | Fases 2–5 são os gabaritos de evals da retomada de IA |
| Fonte pixelada paga/externa ou arquivos de áudio MP3/WAV no repositório | Mantém zero novas dependências e carregamento 100% offline/instantâneo usando a tipografia já instalada (`Space Grotesk`, `DM Sans`, `JetBrains Mono`) e Web Audio API nativa |
| Renderização em `<canvas>` / WebGL / Three.js | `docs/frontend.md` §5 proíbe `<canvas>` por esconder a maquete de leitores de tela e dificultar acessibilidade por teclado |

## Assumptions

| Assumption | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Modo inicial na primeira visita (Q1) | Abrir em **Diorama** por padrão (`view: "diorama"`), com alternador `Modo simples` / `Plain view` sempre visível na `TopBar`; os 6 specs E2E antigos inicializam `tracefloor.view = 'plain'` para preservar 100% da regressão de Modo simples | Causa impacto imediato nos 10 primeiros segundos para portfólio/recrutadores mantendo o Modo simples a 1 clique e coberto integralmente nos testes | y |
| Conquistas (T9) fora desta feature (Q2) | Deixar o sistema de conquistas (T9) para a frente de IA, evitando criar tabelas/migrations extras agora | Mantém Feature 2 focada 100% na camada visual + estrelas puras + tema escuro + som, com zero migration de banco | y |
| Escopo visual nas telas secundárias (Q3) | Maquete SVG animada completa em T0 e T1; PCP, T2 e T4 ganham tema claro/escuro e visual coerente sem duplicar lógica | Entrega a fábrica viva onde o tempo corre (T0/T1) sem complicar formulários e tabelas densas do PCP/T2/T4 | y |
| Efeitos sonoros via Web Audio API (Q4) | Sintetizar clique, alerta de parada e ding de turno com Web Audio API nativa (singleton desbloqueado no clique), desligado por padrão | Zero dependência nova, zero asset de áudio pesado, funciona offline e degrada com segurança | y |
| Tipografia de títulos e números grandes no Diorama (Q5) | Manter `Space Grotesk` + `JetBrains Mono` já instaladas (zero nova dependência de pacote de fonte) | Preserva legibilidade, peso zero no bundle e contraste AA sem instalar pacote de fonte pixelada | y |
| Regra de `Must never` | Proteger Modo simples + `ai/` S1, tokens/AA em claro e escuro, acessibilidade SVG + status nunca só por cor, `prefers-reduced-motion` + som mudo por padrão, estrelas/OEE no `sim/` sempre com OEE real, e bilhete de turno sem vazar gabarito | Cobre todos os riscos de regressão visual, acessibilidade e domínio | y |

**Open questions:** none - all resolved or logged above.

## Answers

- Pedido inicial - user: "I want to finish the TraceFloor simulator from a manufacturing execution system before applying those techniques... I would like to have the animations, but also I would like to have the order creation, receipt, and products... Only when the context of manufacturing execution system is ready, only after the system is working and playable, we are going to apply the AI techniques." - Problem, Out of scope, criteria 1–19
- D2 (ordem modo simples vs diorama) - user: "Regras MES no modo simples primeiro, depois Diorama e animações por cima" - Problem, Shape, Landing door 1, criteria 3, 5, 7, 8, 19
- D10 (escopo da Feature 2) - user: "2 features antes da IA: (1) MES contínuo + Receitas + Ações + T2/T4 + Sandbox no modo simples; (2) Diorama e animações (fases 2–5 entram ao voltar pra IA)" - Out of scope, criteria 1–19
- Estilo e metáfora (`docs/frontend.md` §1.1, §8) - user: "fábrica-diorama", referência de estilo em `joaobastos.dev`, `en` base + `pt-BR`, modo simples acessível - Problem, Landing door 1, criteria 1–19
- Q1–Q5 + `Must never` + aprovação do plano - user: "Segue o recomendado" - AD-030, AD-031, Must never, Assumptions, Differences from the source, criteria 1–19

## Differences from the source

| Source shows | Product shows | Confirmed |
| --- | --- | --- |
| `docs/frontend.md` §1.1 / §3.1: mascote Crumb, botão "Call the inspector", acurácia/custo da IA e conquistas na T1 | ficam fora da Feature 2 (`Out of scope`) até a retomada da frente de IA; a T1 exibe a maquete MES com relógio contínuo, estrelas + OEE, bolha de incidente abrindo T2 Máquina e bilhete de turno | y - AD-026 |
| `docs/frontend.md` §1.1: fonte pixelada em títulos e números grandes | mantém `Space Grotesk` + `JetBrains Mono` já instaladas sem pacote extra de fonte pixelada | y - AD-030 |

## Sources

- `docs/frontend.md` (§1, §2, §3.1, §3.5, §3.6, §4, §5, §7, §8) - binding - metáfora da fábrica-diorama, céu por turno, esteiras/biscoitos/fumaça, estrelas com número real, bilhete de turno, tema escuro, som mudo por padrão, movimento reduzido, mobile com abas L1/L2, alternador Diorama / Plain view
- `web/DESIGN.md` - binding - tokens do modo simples, regras ISA-101, WCAG AA e seção "Pendente" (tema escuro + tokens do diorama)
- `.specs/STATE.md` (AD-001 a AD-029) - decisões arquiteturais ativas
- `joaobastos.dev` - non-binding - user: "ele parece ter usado react no front e ficou muito legal. ve o que ele usou" / `docs/frontend.md` §1.1 ("referência de estilo: o jeito, não o conteúdo") - inspira ilustração plana, traço preto grosso, sombra dura deslocada e paleta creme/viva
