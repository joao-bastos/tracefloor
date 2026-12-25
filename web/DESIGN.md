---
version: alpha
name: TraceFloor — Plain view
description: >
  Tokens do modo simples (Plain view) do TraceFloor, tirados das telas que ficaram no
  Stitch (projeto "TraceFloor", 17113643033031670340) e revisados contra a marca e o
  ISA-101. Tokens são normativos; a prosa diz como aplicar.
scope: base   # cobre T0, T1, PCP e seus estados no tema claro. Ver "Pendente" no fim.

colors:
  # Superfícies
  background: "#F6F1E4"        # creme da marca, fundo da página
  surface: "#FFFDF7"           # cartões, inputs, tabelas
  surface-sunken: "#EDE8DB"    # faixa de cabeçalho de tabela, caixa de KPI, chip neutro
  surface-muted: "#E7E2D5"     # badge de status OK, controle desabilitado
  # Traço e sombra
  outline: "#1A1A1A"           # borda grossa de cartão, botão e input
  outline-soft: "#8A7266"      # borda de caixa de estação normal e separadores fortes
  divider: "#DDC1B3"           # linhas de tabela e separadores leves (decorativo)
  shadow: "#1A1A1A"            # sombra dura deslocada
  # Texto
  text-primary: "#1A1A1A"
  text-secondary: "#564238"
  text-muted: "#6B5E55"
  text-disabled: "#8A8178"     # só com o controle também marcado como desabilitado
  # Ação e foco
  action-primary: "#E8772E"    # preenchimento do botão primário (texto sempre text-primary)
  action-primary-hover: "#D4661F"
  focus-ring: "#2F6FDB"
  # Status (modo simples: só o anormal tem cor)
  status-ok-bg: "#E7E2D5"
  status-ok-text: "#564238"
  status-alert: "#F5C542"      # preenchimento do badge ALERT
  status-alert-bg: "#FDF0C4"   # fundo da caixa da estação em ALERT
  status-alert-text: "#5C4300"
  status-alert-border: "#B88A00"
  status-stopped: "#D6402B"    # preenchimento do badge STOPPED e borda da caixa
  status-stopped-bg: "#FBE3DE"
  status-stopped-text: "#8C1D0E"
  status-idle-border: "#8A7266"     # "No order": borda tracejada, sem cor
  status-notstarted-border: "#8A7266" # "Not started": borda tracejada, sem cor
  # Erro de formulário e de API usam a família stopped
  error-text: "#B02A17"

typography:
  headline-lg: { fontFamily: Space Grotesk, fontSize: 32px, fontWeight: 700, lineHeight: 40px }
  headline-lg-mobile: { fontFamily: Space Grotesk, fontSize: 26px, fontWeight: 700, lineHeight: 34px }
  headline-md: { fontFamily: Space Grotesk, fontSize: 24px, fontWeight: 700, lineHeight: 32px }
  headline-sm: { fontFamily: Space Grotesk, fontSize: 20px, fontWeight: 700, lineHeight: 28px }
  title-lg: { fontFamily: Space Grotesk, fontSize: 18px, fontWeight: 700, lineHeight: 24px }
  title-md: { fontFamily: DM Sans, fontSize: 16px, fontWeight: 600, lineHeight: 24px }
  body-lg: { fontFamily: DM Sans, fontSize: 16px, fontWeight: 400, lineHeight: 24px }
  body-md: { fontFamily: DM Sans, fontSize: 14px, fontWeight: 400, lineHeight: 20px }
  body-sm: { fontFamily: DM Sans, fontSize: 12px, fontWeight: 400, lineHeight: 16px }
  label-lg: { fontFamily: JetBrains Mono, fontSize: 14px, fontWeight: 500, lineHeight: 20px }
  label-md: { fontFamily: JetBrains Mono, fontSize: 12px, fontWeight: 500, lineHeight: 16px }
  label-sm: { fontFamily: JetBrains Mono, fontSize: 11px, fontWeight: 500, lineHeight: 14px }
  number-lg: { fontFamily: JetBrains Mono, fontSize: 24px, fontWeight: 700, lineHeight: 32px, fontVariantNumeric: tabular-nums }

rounded:
  DEFAULT: 4px
  none: 0px

spacing:
  space-xs: 0.25rem
  space-sm: 0.5rem
  space-md: 1rem
  space-lg: 1.5rem
  space-xl: 2rem
  gutter: 1rem
  margin-desktop: 1.5rem
  margin-mobile: 1rem

border:
  width-strong: 2px
  width-hairline: 1px
  style-placeholder: dashed

elevation:
  shadow-rest: 4px 4px 0 {colors.shadow}
  shadow-pressed: 2px 2px 0 {colors.shadow}
  press-offset: 2px

motion:
  duration-press: 100ms
  duration-max: 200ms
  easing: ease-out
  reduced-motion: none   # com prefers-reduced-motion: sem translate nem transição

breakpoints:
  mobile: 390px
  desktop: 1440px

components:
  button-primary:
    backgroundColor: "{colors.action-primary}"
    textColor: "{colors.text-primary}"
    border: "{border.width-strong} solid {colors.outline}"
    rounded: "{rounded.DEFAULT}"
    shadow: "{elevation.shadow-rest}"
    typography: "{typography.title-md}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text-primary}"
    border: "{border.width-strong} solid {colors.outline}"
    rounded: "{rounded.DEFAULT}"
    shadow: "{elevation.shadow-rest}"
  card:
    backgroundColor: "{colors.surface}"
    border: "{border.width-strong} solid {colors.outline}"
    rounded: "{rounded.DEFAULT}"
    shadow: "{elevation.shadow-rest}"
    padding: "{spacing.space-md}"
  input:
    backgroundColor: "{colors.surface}"
    border: "{border.width-strong} solid {colors.outline}"
    rounded: "{rounded.DEFAULT}"
    focus: "2px solid {colors.focus-ring}, offset 2px"
    error: "borda {colors.status-stopped}, mensagem em {colors.error-text} abaixo do campo"
  status-badge:
    typography: "{typography.label-sm}"
    rounded: "{rounded.DEFAULT}"
    variants:
      ok: { backgroundColor: "{colors.status-ok-bg}", textColor: "{colors.status-ok-text}", icon: check_circle }
      alert: { backgroundColor: "{colors.status-alert}", textColor: "{colors.text-primary}", icon: warning }
      stopped: { backgroundColor: "{colors.status-stopped}", textColor: "#FFFFFF", icon: cancel }
      idle: { backgroundColor: "{colors.surface}", textColor: "{colors.text-secondary}", border: dashed, icon: pause_circle, label: "No order" }
      not-started: { backgroundColor: "{colors.surface}", textColor: "{colors.text-muted}", border: dashed, icon: schedule, label: "Not started" }
  id-tag:
    typography: "{typography.label-md}"
    backgroundColor: "{colors.surface-sunken}"
    border: "{border.width-hairline} solid {colors.outline-soft}"
    whiteSpace: nowrap
  plain-station-box:
    order: [id-tag, status-badge, name, downtime]
    normal: { backgroundColor: "{colors.surface}", border: "{border.width-strong} solid {colors.outline-soft}" }
    alert: { backgroundColor: "{colors.status-alert-bg}", border: "{border.width-strong} solid {colors.status-alert-border}", textColor: "{colors.status-alert-text}" }
    stopped: { backgroundColor: "{colors.status-stopped-bg}", border: "{border.width-strong} solid {colors.status-stopped}", textColor: "{colors.status-stopped-text}" }
    idle: { border: "{border.width-strong} dashed {colors.status-idle-border}" }
  kpi-tile:
    backgroundColor: "{colors.surface-sunken}"
    border: "{border.width-strong} solid {colors.outline}"
    value: "{typography.number-lg}"
    valueColor: "{colors.text-primary}"   # nunca colorido: o número não é status
  level-card:
    base: card
    locked: { textColor: "{colors.text-muted}", icon: lock, background: "{colors.surface-sunken}" }
  banner:
    base: card
    error: { backgroundColor: "{colors.status-stopped-bg}", textColor: "{colors.status-stopped-text}", icon: error }
    info: { backgroundColor: "{colors.surface-sunken}", textColor: "{colors.text-primary}", icon: info }
  chip-neutral:
    backgroundColor: "{colors.surface-sunken}"
    textColor: "{colors.text-secondary}"
    border: "{border.width-hairline} solid {colors.outline-soft}"
---

# TraceFloor — Plain view

## Overview

O TraceFloor é um mini-MES jogável de uma fábrica fictícia de biscoito recheado: 2 linhas
(L1, L2) × 3 estações (Forming / Feeding → Flowpack Wrapper → Inspection / Case Packer).
O modo simples (Plain view) é o caminho acessível e o primeiro a existir: tem os mesmos
dados e ações que o diorama terá.

O visual é plano, arrumado e amigável, nunca brilhante: papel creme, traço preto grosso,
sombra dura. A leitura segue o ISA-101 (IHM de alto desempenho): **no estado normal tudo é
neutro; cor só aparece no estado anormal**, para que um problema salte aos olhos sem
competir com nada.

Fonte das decisões: telas mantidas no Stitch (T0 Entry, T1 Factory "Factory Synoptic",
PCP, os estados de T1, Game not found e as versões de 390 px), `docs/frontend.md` §1–§3 e
`.specs/features/base/plan.md`.

## Colors

- **Fundo e superfícies:** `background` creme na página; `surface` (quase branco) em tudo
  que é cartão, input ou tabela; `surface-sunken` para cabeçalhos de tabela, caixa de KPI e
  chips neutros.
- **Traço:** `outline` (#1A1A1A) em cartões, botões e inputs. As caixas de estação no
  estado normal usam `outline-soft`, para que o traço preto fique reservado às unidades
  de interface (cartões e controles) e a estação anormal se destaque pela cor.
- **Ação:** `action-primary` (laranja da marca) só no botão primário de cada tela (Run
  shift, Start level, Plan order). O texto do botão laranja é sempre `text-primary`:
  branco sobre laranja dá 2,95:1 e reprova no AA.
- **Status:** OK é neutro (badge cinza-creme). ALERT é âmbar, STOPPED é vermelho.
  "No order" e "Not started" não têm cor: são borda tracejada e texto secundário.
- **Foco:** `focus-ring` (azul da marca) é só para o anel de foco. Não use o azul como cor
  de texto sobre o creme: dá 4,22:1 e reprova para texto normal. Link é texto
  `text-primary` sublinhado.

### Contraste verificado (WCAG 2.x)

| Par | Razão | Uso |
|---|---|---|
| text-primary / background | 15,4 | texto |
| text-secondary / background | 8,3 | texto |
| text-muted / surface-sunken | 5,1 | texto |
| text-primary / action-primary | 5,9 | rótulo do botão primário |
| text-primary / status-alert | 10,7 | badge ALERT |
| #FFFFFF / status-stopped | 4,54 | badge STOPPED (texto em negrito) |
| status-stopped-text / status-stopped-bg | 7,5 | texto na caixa STOPPED |
| status-alert-text / status-alert-bg | 8,2 | texto na caixa ALERT |
| error-text / surface | 6,5 | mensagem de validação |
| focus-ring / background | 4,2 | anel de foco (mínimo 3:1) |
| status-alert-border / surface | 3,1 | borda da caixa ALERT (mínimo 3:1) |
| text-disabled / surface-sunken | 3,1 | só em controle desabilitado (isento do AA) |

### Correções sobre o que o Stitch gerou

O Stitch derivou uma paleta tonal do Material a partir das cores da marca, e as telas usam
esses tons. Três pontos foram corrigidos aqui e valem sobre os prints:

1. **ALERT saiu laranja** (a mesma família do botão primário). Isso faz ação e alarme
   parecerem a mesma coisa; ALERT passa a ser âmbar (`status-alert`).
2. **STOPPED saiu no vermelho padrão do Material** (#BA1A1A); passa a ser o vermelho da
   marca `status-stopped` (#D6402B).
3. **Traço e fundo saíram em tons derivados** (#1D1C14 e #FEF9EC); passam a ser os da
   marca, `outline` #1A1A1A e `background` #F6F1E4.

## Typography

- **Space Grotesk** para títulos (`headline-*`, `title-lg`).
- **DM Sans** para rótulos e texto corrido (`body-*`, `title-md`).
- **JetBrains Mono** para números e IDs (`label-*`, `number-lg`), sempre com
  `tabular-nums`, para que as colunas de números alinhem.
- IDs (`L1-FLOW`, `D002-T1`, `PO-0031`, `LOT-FILM-0042`, `INC-0001`, `SKU-CHOC`) nunca
  quebram linha (`white-space: nowrap`).
- O texto em pt-BR é cerca de 30% mais longo: rótulos quebram linha, nunca são cortados
  com reticências.

## Layout

- Desktop de referência: 1440 px, conteúdo com largura máxima de 80 rem e margens
  `margin-desktop`.
- Mobile de referência: 390 px, sem rolagem horizontal, margens `margin-mobile`.
  - T1: linhas empilhadas, estações uma abaixo da outra, Run shift fixo no rodapé.
  - PCP: abas por linha, ordens em cartões, lotes em lista.
- Gutter de 1 rem entre colunas; padding de cartão `space-md`.

## Elevation & Depth

Profundidade é só traço e sombra dura: `shadow-rest` (4 px, sem desfoque). Ao pressionar,
o botão desloca `press-offset` nos dois eixos e a sombra cai para `shadow-pressed`. Sem
gradiente, sem vidro fosco, sem sombra suave.

## Shapes

Um raio só: `rounded.DEFAULT` (4 px) em cartões, botões, inputs, badges e chips.

## Motion

Só o "afundar" do botão (`duration-press`). Nenhuma animação passa de `duration-max`.
Com `prefers-reduced-motion: reduce`, o botão muda só a sombra, sem deslocar, e não há
transição.

## Voice & Content

- Interface em inglês primeiro, traduzida para pt-BR pelo glossário de
  `docs/frontend.md` §3.6. Todo texto visível vem de `t('chave')`.
- Frases curtas e factuais. O estado vazio diz o que fazer a seguir ("No open incidents.
  Run a shift to see what happens.").
- Erro de API mostra a frase humana, o código da API (`backend_unavailable`) e uma ação
  (Try again).

## Components

- **StatusBadge:** sempre ícone + texto + cor. Variantes ok, alert, stopped, idle
  ("No order") e not-started ("Not started").
- **IdTag:** ID em mono, fundo afundado, sem quebra de linha.
- **PlainStationBox:** de cima para baixo, IdTag, StatusBadge, nome da estação e minutos
  parados com o sintoma. A cor de fundo e de borda só muda em ALERT ou STOPPED.
- **KpiTile:** OEE grande em mono preto, decomposição A × P × Q embaixo, Scrap e Produced.
  O número nunca recebe cor de status.
- **LevelCard (T0):** fase liberada com botão; fase bloqueada com cadeado, texto muted e
  o contador "1 / 5 available" no topo da lista.
- **Banner:** erro (família stopped, com código e "Try again") e informação (neutro,
  ex.: "Level complete").
- **Card, Button, Input, ChipNeutral:** como nos tokens.

## Do's and Don'ts

- **Faça:** status sempre com ícone + texto + cor; nunca só cor.
- **Faça:** deixe o normal neutro; a cor é o alarme.
- **Faça:** mostre o motivo de um botão desabilitado em texto visível ou tooltip
  acessível.
- **Faça:** mantenha os mesmos dados e ações do diorama.
- **Não faça:** laranja fora do botão primário; azul como cor de texto; número de KPI
  colorido.
- **Não faça:** gradiente, vidro fosco, 3D realista, ilustração de banco, emoji, logo de
  fornecedor de LLM, mascote ou animação no modo simples.
- **Não faça:** cor hex solta em componente; use as classes geradas de
  `src/styles/theme.css`.

## Pendente

Fora do escopo até a retomada da frente de IA:

- Tokens e componentes de IA (`inspector.content`, `human.decision`, `evidence.id`, `InspectorDialog`, `ToolCallLine`, `CaseFileStamp`, `EvidenceItem`, `SopCitation`, `ChoiceCard`, `SignedStamp`, `AchievementToast`, `ScoreTile`, `EvalCell`).
- Prints e HTML das telas futuras em `web/design/stitch/`.

## Diorama e Tema Escuro (AD-030)

Entram em `web/src/styles/theme.css`:
- **Foreground dedicado sobre preenchimento:** `--color-action-primary-on` e `--color-status-alert-on` mantêm texto escuro de alto contraste (≥ 5,9:1 e ≥ 10,7:1) tanto no tema claro quanto no tema escuro.
- **Tema escuro (`:root[data-theme="dark"]`):** superfícies noturnas (`#14171F`, `#1D222E`, `#262C3B`), traço creme (`#E8E0D0`), sombra dura (`--color-shadow: #090B10`) e variantes de status com contraste WCAG AA verificado.
- **Tokens do diorama:** `--color-sky-t1` / `t2` / `t3` (manhã, tarde, noite), `--color-hill` / `hill-shade`, `--color-belt` / `belt-stripe`, `--color-cookie` / `cookie-cream`, `--color-factory-wall` / `roof` / `window-lit`, `--color-smoke`, `--color-star-filled` / `star-empty` e `--color-note-bg` / `note-text`.
- **Movimento reduzido:** animações CSS do diorama só rodam quando `@media (prefers-reduced-motion: no-preference)` e `:root:not([data-motion="reduced"])`.
