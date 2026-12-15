# TraceFloor — Front-end

> **Status:** proposta para revisão do João (13/12/2026). Ainda não é SPEC.
> **Base:** `docs/idea.md` e o método do artigo do Akita, "Estamos no Futuro: Carros voam e não temos mais que fazer HTML/CSS" (AkitaOnRails, 16/10/2026).
> **Decisões já tomadas pelo João (13/12/2026):** front em **React** (Vite + Tailwind, TypeScript); o sistema **não depende de nenhum provedor de LLM** ("plug and play e não deve ser refém de nenhum provedor de IA"); a interface tem **base em inglês com tradução para pt-BR** ("Quero que seja base em inglês com tradução possível pra pt br"), com i18n desde a primeira fatia (seção 4.5); o simulador é **gamificado e fácil de usar**, com a metáfora da **fábrica-diorama** e referência de estilo em joaobastos.dev (seção 1); a implementação começa pelo **modo simples** e o diorama vem por cima dele (seção 5). Isto substitui a linha "HTML/CSS leve" e a linha "API Claude ou Gemini" do `idea.md`.

---

## 0. O método em uma página

O que o artigo faz, na ordem, e como cada passo vira trabalho no TraceFloor:

| # | Passo do Akita | No TraceFloor |
|---|---|---|
| 1 | Dar ao gerador uma **metáfora concreta**, um **público** e um **objetivo de comunicação** (estilo genérico gera o visual genérico de sempre: fundo escuro, gradiente roxo, cards arredondados). | Seção 1: metáfora "fábrica-diorama", escolhida pelo João entre três; a sala de controle virou o modo simples. |
| 2 | Gerar **direções visuais no Google Stitch**, várias rodadas: descartar, aproveitar partes, misturar, recomeçar. "Código é barato", nenhuma versão merece apego. | Seção 3: prompts prontos para colar. Limite de 3 rodadas, porque visual é 30% do esforço. |
| 3 | Exportar o **`DESIGN.md`** do Stitch, que outros agentes seguem. | Seção 4: onde o arquivo fica, como vira tokens do Tailwind e a regra para os agentes. |
| 4 | **Implementar com Claude Code / Codex** no repo real: componentes, responsividade, testes. | Seção 5: fatias de implementação no fluxo `tlc-spec-lean`. |
| 5 | **Estender para todas as telas e estados**: vazio, erro, carregando, mobile, claro e escuro. | Seção 2: inventário de telas × estados. |
| 6 | **Revisão por personas** em sessões isoladas, que navegam sem ler código, com evidência visível e classificação **bug / uso / gosto**; menor mudança possível, nada de redesign geral. | Seção 6: quatro personas com prompt pronto. |
| 7 | **Consolidar** numa sessão separada: juntar repetições, descartar gosto, conferir contra código e docs. O consolidador aponta frase errada, mas não inventa a certa. | Seção 6.3: prompt do consolidador. |
| 8 | Testes tradicionais para o resto: links, contraste, overflow, estados de erro, **axe-core até zero violações sérias**. Corrigir e re-verificar. | Seção 7: critério de pronto. |

Limites que o próprio Akita reconhece e valem aqui: personas simuladas não substituem gente de verdade, compartilham os vieses do modelo e tendem a concordar com o prompt. O relatório delas é **hipótese**, não veredito. Quando der, um engenheiro de MES de verdade olhando 10 minutos vale mais que as quatro personas.

---

## 1. Metáfora

### 1.1 Escolhida: a fábrica-diorama

**Decisão do João (13/12/2026):** o simulador é **gamificado e fácil de usar**, mesmo sendo sobre MES. Entre as três opções propostas (fábrica-diorama, FactoryOS, Plant Quest), ele escolheu a fábrica-diorama.

**Imagem:** a fábrica de biscoitos como uma **maquete de brinquedo** vista de cima e um pouco de lado, numa colina ilustrada. As duas linhas são esteiras; os biscoitos andam de estação em estação; o céu muda com o turno (manhã no T1, tarde no T2, noite no T3). Quando uma estação para, a máquina solta fumaça e acende uma luz. Aí entra o **inspetor**, um mascote pequeno que é o rosto do agente de triagem: ele aparece numa **caixa de diálogo de jogo retrô**, investiga, e entrega uma **ficha de caso**. Quem joga decide o que fazer, e no turno seguinte vê o efeito na maquete.

**Referência de estilo:** o site joaobastos.dev (de outra pessoa, homônima do João). O que vem dele é o **jeito**, não o conteúdo:
- paisagem ilustrada plana (colinas, céu, sol), **contorno preto grosso** e **sombra dura deslocada** em cartões e botões;
- cores vivas (laranja, amarelo, azul, verde-água) sobre fundo creme;
- fonte pixelada só em títulos e números grandes, monoespaçada nos dados;
- mascote com caixa de diálogo de jogo retrô e opções de ação;
- **conquistas** que aparecem como aviso ("Achievement unlocked");
- seletor PT/EN visível, som opcional com mudo;
- uma saída para quem quer o simples ("Boring mode").

O que **não** vem de lá: desktop de sistema operacional, janelas, cachorro, textos, piadas, nomes. O TraceFloor tem o próprio mascote e a própria piada, que é a fábrica.

**Por que esta funciona para o TraceFloor:**
- **Jogável de verdade:** rodar turno vira o centro da tela, e a maquete mostra a consequência de cada decisão, que é o laço do `idea.md` (turno → incidente → triagem → decisão → turno seguinte).
- **A tese do projeto vira personagem:** o inspetor investiga e mostra evidência; quem assina a decisão é o jogador. A ficha separa o que o inspetor escreveu do que o humano decidiu.
- **Conquistas medem o que importa:** elas premiam exatamente o que os evals cobram (acertar a causa, não culpar máquina por queda de energia, admitir evidência insuficiente, zero ID inventado). O jogo ensina o critério de qualidade sem palestra.
- **O lado sério continua lá:** o **modo simples** (ver 1.3) mostra os mesmos dados no formato de painel industrial, para engenheiro de MES e para leitor de tela.

### 1.2 O inspetor (mascote)

- **Quem é:** um robozinho do tamanho de um biscoito recheado, com capacete de segurança e lupa. Nome provisório: **Crumb** (decisão do João, seção 8).
- **O que faz:** é a cara do agente de triagem. Aparece quando há incidente, anda até a estação, "lê" os registros (a animação acompanha as chamadas reais de ferramenta) e entrega a ficha.
- **Regra de honestidade:** o mascote nunca inventa tom de certeza. A fala dele vem do dossiê: com confiança baixa ele diz que não tem certeza; em `insufficient_evidence` ele diz que não dá para afirmar e o que faltou. Nada de texto de efeito que contradiga os dados.
- **Opções da caixa de diálogo:** `INVESTIGATE` · `EVIDENCE` · `SOPs` · `DECIDE` (em pt-BR: `INVESTIGAR` · `EVIDÊNCIAS` · `SOPs` · `DECIDIR`).
- **Desenho próprio:** nada de personagem conhecido nem de bicho de estimação parecido com o da referência.

### 1.3 Modo simples (o painel sério)

A metáfora anterior, a **sala de controle**, vira o modo simples. Um botão na barra de cima alterna entre **Diorama** e **Plain view**, e a escolha fica guardada.

**É construído primeiro** (decisão do João, 13/12/2026: "simples primeiro"). O laço inteiro do jogo funciona no modo simples antes de existir a maquete; o diorama entra depois, como uma camada visual sobre as mesmas rotas, dados e ações.
- Mostra os mesmos dados: sinótico das 2 linhas × 3 estações em caixas, status por ícone + texto + cor, OEE, refugo, ordens, lotes, ficha e decisão.
- Segue o princípio de HMI de alto desempenho (linha da ISA-101): tons neutros no normal, cor só no anormal.
- É também o **caminho acessível**: tudo que a maquete faz, o modo simples faz com tabelas e botões comuns.
- Sem mascote, sem animação, sem som. As conquistas continuam sendo registradas, só não pulam na tela.

### 1.4 Gamificação, com limite

| Elemento | Como aparece | Regra |
|---|---|---|
| Rodar turno | Botão grande; o céu passa para o próximo turno; os biscoitos andam; contador de produção sobe. | Animação curta (até ~2 s), pulável com qualquer tecla; desligada com movimento reduzido. |
| Estrelas do turno | 1 a 3 estrelas por turno, por faixas de OEE e refugo. | O número real fica sempre ao lado das estrelas. Nunca só estrela. |
| Conquistas | Aviso no canto + galeria. Exemplos: *First shift*; *Bad film caught* (cenário 1 resolvido); *Not the machine's fault* (cenário 4 sem culpar máquina); *Knew when to say "I don't know"* (aceitou um `insufficient_evidence` correto); *Clean record* (10 triagens com zero ID inventado); *Night owl* (T3 com 3 estrelas). | Cada conquista corresponde a uma regra verificável no backend, não a clique. |
| Cenários | Os 5 cenários plantados do `idea.md` aparecem como **fases** com nome e dificuldade. | O cenário é o mesmo dos evals (mesma semente). |
| Placar | Estrelas, OEE, acurácia e custo do inspetor, decisões que seguiram ou contrariaram a ficha. | Custo sempre em US$ com o número real. |
| Som | Clique, apito de parada, "ding" de conquista. | **Desligado por padrão**, botão de mudo sempre visível. |
| Humor | Um bilhete na parede da fábrica com o recado do turno (ex.: "Shift notes: film lot looks shiny. Too shiny."). | Só decoração; nunca dá pista falsa sobre o cenário. |

---

## 2. Telas e estados

### 2.1 Público e objetivo de comunicação

- **Quem abre:** recrutador técnico ou hiring manager (5 minutos, decide se chama para entrevista); engenheiro de MES (quer ver se o domínio está certo); gerente de planta (quer decidir o que fazer com um lote).
- **O que precisa entender em 10 segundos:** "é um joguinho de fábrica que eu rodo turno a turno; quando algo quebra, o inspetor investiga com evidência real e eu decido".
- **Primeira ação:** escolher a fase 1 e clicar **Run shift**.

### 2.2 Inventário de telas

| # | Tela | No diorama | No modo simples | Ações |
|---|---|---|---|---|
| T0 | **Entrada** | Tela de abertura curta: a colina, a fábrica, o nome TraceFloor, "Pick a level" com as 5 fases, seletor EN/PT-BR e o link "Plain view". Pulável com qualquer tecla. | Lista das fases. | Escolher fase; começar do zero; ir para o modo simples. |
| T1 | **Fábrica** — tela principal | Maquete com as 2 linhas × 3 estações (`Forming / Feeding → Flowpack Wrapper → Inspection / Case Packer`). Cada máquina tem uma plaquinha com status (ícone + texto), OEE e refugo. Céu do turno, contador de produção, estrelas do turno, botão **Run shift**, bilhete de turno. | Sinótico em caixas, como na versão sala de controle. | Rodar turno; tocar numa máquina; chamar o inspetor. |
| T2 | **Máquina** (cartão ao tocar) | Cartão creme com contorno grosso saindo da máquina: eventos de parada do turno, lotes em uso, Disponibilidade × Performance × Qualidade, histórico curto. | Painel lateral com as mesmas tabelas. | Abrir lote; abrir evento. |
| T3 | **Almoxarifado** (ordens e lotes) | Prateleiras com caixas dos lotes `DOUGH`, `FILL`, `FILM`, `BOX` (etiqueta com ID, status liberado/em uso/segregado); quadro de ordens por SKU (`SKU-CHOC`, `SKU-MOR`, `SKU-BAUN`). | Tabelas de ordens e lotes. | Criar ordem; alocar lotes. |
| T4 | **Rastreio de lote** | Um "fio" que sai da caixa do lote e liga as ordens, linhas e turnos que o consumiram, com os eventos ligados. | Grafo simples ou tabela de genealogia. | Navegar para ordem, máquina ou evento. |
| T5 | **Inspetor investigando** | O inspetor anda até a máquina; a caixa de diálogo mostra cada ferramenta chamada de verdade (`get_line_downtime`, `trace_material_lot`, busca em SOP) e quantos registros voltaram. | Log de chamadas de ferramenta. | Cancelar. |
| T6 | **Ficha de caso** (dossiê) | Cartão grande estilo ficha com carimbo (`DIAGNOSED` ou `INSUFFICIENT EVIDENCE`); causas com barra de confiança; evidências como **etiquetas de ID clicáveis**; citações de SOP; ações recomendadas; rodapé técnico (modelo configurado sem marca de fornecedor, tokens, custo, latência, chamadas, resultado dos guardrails). | A mesma ficha em layout sóbrio. | Abrir evidência; abrir SOP; decidir. |
| T7 | **Sua jogada** (decisão humana) | Cartas de escolha: *Segregate lot* · *Adjust per SOP* · *Field check* · *No action*; justificativa obrigatória; carimbo "Signed by you". No turno seguinte, a maquete mostra o efeito e a ficha ganha o resultado. | Formulário de decisão. | Assinar decisão. |
| T8 | **Placar** | Quadro de estrelas por turno, OEE, acurácia e custo do inspetor, decisões que seguiram ou contrariaram a ficha. | Gráfico e tabela. | Filtrar por turno. |
| T9 | **Conquistas** | Galeria com as conquistas e como se ganha cada uma. | Lista. | — |
| T10 | **Evals** ("bancada de testes") | Tabela casos × modelos, com cara de prancheta: acerto de causa, IDs inventados (meta zero), ferramenta certa, recusa segura, custo, latência. | Tabela. | Abrir caso; abrir execução. |
| T11 | **SOPs** ("manual da fábrica") | Leitor dos SOPs sintéticos com âncora por seção; a citação de uma ficha abre aqui, com a seção destacada. | Igual. | Copiar link de seção. |
| T12 | **Como funciona** | Tela curta para quem chega pelo portfólio: o laço do jogo, a arquitetura em um diagrama, aviso de dados 100% sintéticos, link do repositório. | Igual. | Começar pela fase 1. |
| T13 | **Configuração** | Idioma, tema, som, movimento, modo (diorama/simples), adaptador e modelo de LLM ativos (só leitura; chaves no backend), semente, reset. | Igual. | Trocar; resetar. |

### 2.3 Estados que cada tela precisa ter

| Estado | Onde aparece | Como deve ser |
|---|---|---|
| **Vazio** | T0/T1 no primeiro acesso, T3, T8, T9, T10 | Nunca tela em branco. Fábrica vazia mostra as máquinas desligadas e "Pick a level". Conquistas vazias mostram as conquistas bloqueadas com a regra de cada uma. Evals vazios mostram o comando para rodar a suíte. |
| **Carregando** | Rodar turno, inspetor investigando, evals | Progresso real (turno avançando máquina a máquina; ferramenta por ferramenta). Skeleton só onde não há progresso real. |
| **Erro** | T5/T6 principalmente | O inspetor aparece com cara de "problema técnico" e a mensagem diz qual: provedor de LLM fora ou sem chave; tempo esgotado; saída rejeitada pelo schema; **ID inventado bloqueado pelo guardrail** (mostrar qual e que foi barrado, como coisa boa); backend fora. Sempre com o próximo passo. O tom brincalhão nunca esconde o erro. |
| **Evidência insuficiente** | T6 | **Não é erro e não é derrota.** Carimbo próprio, o que foi consultado e o que faltou; vale a conquista *Knew when to say "I don't know"* quando o gabarito confirma. |
| **Causa externa** | T6 | Ficha aponta a causa externa (queda de energia, parada planejada) com evidência; nenhuma máquina ou lote culpado. |
| **Mobile (390 px)** | Todas | A maquete mostra **uma linha por vez** (abas Line 1 / Line 2), com a esteira de cima para baixo. Fichas e cartas em uma coluna; **Run shift** fixo no rodapé, ao alcance do polegar. |
| **Claro / escuro** | Todas | Claro é a colina de dia; escuro é a mesma fábrica à noite (superfícies escuras, contornos claros). O céu do turno continua indicando T1/T2/T3 nos dois temas. Contraste AA nos dois. |
| **Movimento reduzido** | T0, T1, T5, T7 | Com `prefers-reduced-motion` (ou a opção em T13): sem biscoito andando, sem inspetor caminhando, sem fumaça animada. Estados mudam na hora, com texto. |
| **Som** | Todas | Desligado por padrão; o botão de mudo nunca some. |
| **Daltonismo** | Todas com status | Status por ícone + texto + cor; fumaça/luz da máquina são reforço, não a informação. |
| **Idioma (en / pt-BR)** | Todas | Inglês é o padrão; pt-BR por escolha ou pelo idioma do navegador. Textos em português são mais longos: nenhum rótulo pode cortar em 390 px. Números, datas e horas seguem o idioma (71.4% / 71,4%); custo da IA sempre em US$. |
| **Modo simples** | Todas | Cada tela tem a versão simples com os mesmos dados e ações. |

---

## 3. Prompts prontos para o Stitch

**Antes de colar:**
- Os prompts estão em inglês porque a interface tem base em inglês (decisão do João, 13/12/2026). A tradução para pt-BR entra na implementação (seção 4.5), não no Stitch; o glossário da seção 3.6 é a semente do arquivo de tradução.
- Se o Stitch aceitar imagem de referência, use um print da tela inicial de joaobastos.dev **como referência de estilo**, e diga isso no prompt. Não peça para copiar o site.
- Rodada 1: prompts 3.1 (fábrica) e 3.2 (mascote). Escolha, misture ou descarte.
- Rodada 2: prompts 3.3 a 3.5 sobre a direção vencedora.
- Rodada 3 (se precisar): ajustes pontuais e o export do `DESIGN.md` (3.7).
- Pare na terceira rodada. Visual é 30% do esforço.

### 3.1 Direção principal: a fábrica-diorama (T1)

```text
Design a desktop web app (1440px wide) called TraceFloor.

What it is: a playable mini-MES (manufacturing execution system) for a fictional sandwich-cookie factory, plus an AI incident inspector whose every claim is backed by real, checkable evidence. All data is synthetic. It is a portfolio project: it must be fun and friendly, but credible to manufacturing engineers.

Metaphor: the factory as a toy diorama, seen from above and slightly to the side, sitting on an illustrated green hill under a sky that changes with the shift (T1 morning, T2 afternoon, T3 night). Two production lines are conveyor belts; cookies travel between machines. When a machine stops it puffs smoke and a light turns on.

Visual style: flat illustration with thick black outlines and hard offset shadows on cards and buttons; warm cream surfaces; bright orange, yellow, blue and teal accents; a pixel font only for big numbers and titles, a monospace font for data and IDs, a friendly sans for labels. Cozy, playful, tidy. (If a reference image is attached, use it for style only, do not copy its layout or content.)

Audience: technical recruiters and MES engineers evaluating the project in a few minutes, and a plant manager deciding what to do with a suspicious material lot.

Communication goal: within 10 seconds a visitor understands "this is a little factory game I run shift by shift; when something breaks, an inspector investigates with real evidence and I make the call".

Main screen content:
- Top bar: TraceFloor logo, "Level 1 · Defective film lot", Day 3 · Shift T2, three stars for the current shift (2 filled), plant OEE 71.4%, inspector accuracy 8/10, inspector cost $0.37, a toggle "Diorama / Plain view", EN/PT-BR switch, sound on/off.
- The diorama: Line 1 and Line 2, each with three machines in order: "Forming / Feeding" → "Flowpack Wrapper" → "Inspection / Case Packer". Each machine has a small sign with status (OK, ALERT or STOPPED, always icon + text + color), OEE % and scrap %.
- Line 1 Flowpack Wrapper is STOPPED (smoke, red light); Line 2 Flowpack Wrapper is ALERT (yellow light); everything else OK.
- A big primary button "Run shift" at the bottom center, and a production counter "12,480 packs".
- An incident bubble over the stopped machine: "INC-0009 · Open seals on 2 lines" with a button "Call the inspector".
- A small paper note pinned near the factory: "Shift notes: film lot looks shiny. Too shiny."

Avoid: operating-system desktop or windows, dark purple gradients, glassmorphism, generic SaaS dashboard look, realistic 3D, stock illustrations, emoji, any existing game or cartoon character.
```

### 3.2 O inspetor (rodada 1)

```text
For TraceFloor (same visual style: flat illustration, thick black outlines, hard offset shadows, cream, orange, yellow, blue, teal), design a character sheet for the mascot that represents the AI incident inspector:

- A small round robot about the size of a sandwich cookie, with a yellow safety helmet and a magnifying glass. Friendly, curious, a bit serious when working. Original design, not resembling any existing character.
- Poses: idle, walking, reading records (with a small clipboard), "found something", "not sure", "can't conclude" (shrugging with an empty clipboard), "technical problem" (small spark).
- A retro game-style dialog box anchored to the mascot, with the line "Open seals on two lines. Let me check the film lot." and four options: INVESTIGATE · EVIDENCE · SOPs · DECIDE.
- An achievement toast in the same style: "Achievement unlocked · Bad film caught".
```

### 3.3 Investigação, ficha de caso e sua jogada (T5, T6, T7)

```text
Using the chosen TraceFloor diorama style and the inspector mascot, design three states of the incident flow for INC-0009 (desktop, 1440px):

1. Investigating: the inspector stands by Line 1 Flowpack Wrapper; its dialog box shows the real read-only tool calls arriving one by one: get_line_downtime(line=L1, shift=T2) → 3 events; trace_material_lot(LOT-FILM-0042) → 2 orders; search_sops("open seal") → 2 sections. A cancel button.

2. Case file (the AI dossier) as a large cream card with thick outline, like a paper case file:
   - Stamp: "DIAGNOSED · confidence 0.82". Also a variant with the stamp "INSUFFICIENT EVIDENCE", which must look like a respectable correct outcome, not a failure.
   - Probable causes with confidence bars: #1 "Defective film lot LOT-FILM-0042 causing open seals (JAM-SEAL) on both lines" 0.82; #2 "Sealing jaw temperature drift after flavor changeover" 0.11.
   - Evidence as clickable ID tags in monospace: DT-0117, DT-0119, LOT-FILM-0042 (consumed by PO-0031 on Line 1 and PO-0033 on Line 2), SM-T2-L1, SM-T2-L2.
   - SOP citations: "SOP-04 Flowpack sealing §3.2" and "SOP-07 Lot segregation §2", clickable.
   - Recommended actions, labeled as the inspector's recommendations.
   - Technical footer: model "configured model" (no vendor logo), 4 tool calls, 3,214 tokens, $0.04, 6.1 s, "guardrails passed: schema valid, 0 invented IDs".

3. "Your move" (human decision): four choice cards — Segregate lot LOT-FILM-0042 · Adjust equipment per SOP · Request field check · No action — a required justification field and a button "Sign decision" that leaves a "Signed by you" stamp. The human part must look clearly different from the inspector's part.
```

### 3.4 Almoxarifado, rastreio, placar, conquistas e evals (T3, T4, T8, T9, T10)

```text
Using the chosen TraceFloor diorama style, design five desktop screens:

1. Warehouse (orders & lots): shelves with labeled boxes for material lots of four types (DOUGH, FILL, FILM, BOX) with status released / in use / segregated, and an order board per SKU (SKU-CHOC, SKU-MOR, SKU-BAUN). Actions "New order" and "Allocate lots".

2. Lot trace for LOT-FILM-0042: a string runs from the lot's box to the orders that consumed it (PO-0031 on Line 1, PO-0033 on Line 2), the shifts and the downtime events linked to it. Every node is a clickable ID tag.

3. Scoreboard: stars per shift with the real numbers beside them (OEE with availability, performance and quality), inspector accuracy, inspector cost per shift, safe refusals count, and how many human decisions followed or overrode the case file.

4. Achievements gallery: unlocked and locked badges, each with how to earn it (First shift; Bad film caught; Not the machine's fault; Knew when to say "I don't know"; Clean record: 10 triages with 0 invented IDs; Night owl).

5. Evals ("test bench"): a clipboard-style table of eval cases (rows) × models (columns), because the system works with any LLM. Per cell: root cause correct, invented IDs (target 0), right tool, safe refusal when expected, cost, latency. Neutral model names "Model A", "Model B"; no vendor logos.
```

### 3.5 Mobile, tema escuro, modo simples e estados (rodada 2)

```text
Adapt the TraceFloor screens to:

1. Mobile, 390px wide: the diorama shows one line at a time with tabs "Line 1 / Line 2", the conveyor running top to bottom. "Run shift" is pinned to a bottom bar within thumb reach. The case file and the choice cards stack in one column.

2. Dark theme: the same factory at night (dark surfaces, light outlines, warm window lights), same meaning of colors, WCAG AA contrast.

3. Plain view: the same main screen without illustration, mascot or animation: a clean synoptic of 2 lines × 3 stations as boxes, neutral greys when normal and color only for abnormal states, status as icon + text + color, numbers in monospace. It must feel like a serious industrial HMI that still belongs to the same brand.

4. States:
   - First visit: machines switched off and a "Pick a level" card with 5 levels: Defective film lot · Micro-stops after changeover · Dough out of moisture spec · External cause (power outage) · Inconclusive data.
   - Running a shift: sky moving to the next shift, cookies on the belts, counter rising.
   - Errors in the case file, with the inspector in a "technical problem" pose: LLM provider unavailable; no model configured; output rejected by schema; "Guardrail blocked invented ID LOT-FILM-0099". Each with what the user can do next.
   - External cause result: "Power outage 02:10–02:31, no machine or lot at fault".

Keep status as icon + text + color everywhere. No animation that hides content.
```

### 3.6 Glossário en → pt-BR (semente de `locales/pt-BR`)

Termos de chão de fábrica seguem o uso em plantas brasileiras; siglas do domínio (OEE, SOP, MES, IDs) não se traduzem.

| en (base) | pt-BR |
|---|---|
| Run shift | Rodar turno |
| Call the inspector | Chamar o inspetor |
| Case file | Ficha de caso |
| Your move | Sua jogada |
| Sign decision · Signed by you | Assinar decisão · Assinado por você |
| Segregate lot | Segregar lote |
| Request field check | Pedir checagem em campo |
| Insufficient evidence | Evidência insuficiente |
| Diagnosed | Diagnosticado |
| Pick a level · Level | Escolha uma fase · Fase |
| Achievement unlocked | Conquista desbloqueada |
| Warehouse | Almoxarifado |
| Lot trace | Rastreio de lote |
| Scoreboard | Placar |
| Test bench | Bancada de testes |
| Plain view | Modo simples |
| Shift notes | Recado do turno |
| Forming / Feeding · Flowpack Wrapper · Inspection / Case Packer | Formação / Alimentação · Embaladora Flowpack · Inspeção / Encaixotadora |
| OK · ALERT · STOPPED | OK · ALERTA · PARADA |
| Scrap | Refugo |
| Shift T1 / T2 / T3 | Turno T1 / T2 / T3 |

### 3.7 Export do `DESIGN.md` (última rodada)

```text
Generate the DESIGN.md for the TraceFloor design system from the screens we kept.

Requirements:
- Semantic color tokens: background, surface (cream), outline (thick black), shadow (hard offset), text (primary, secondary, muted), sky.t1, sky.t2, sky.t3, status.ok, status.alert, status.stopped, inspector.content, human.decision, evidence.id, focus.ring. Values for both light (day) and dark (night) themes, and a neutral set for Plain view.
- Typography tokens: pixel display font (big numbers and titles only), monospace (data, IDs), sans (labels and body).
- Spacing, radius, outline width, shadow offset and motion tokens. Motion must have a reduced-motion rule and a max duration.
- Components: MachineSign, StatusBadge, IdTag, IncidentBubble, InspectorDialog, ToolCallLine, CaseFileStamp, EvidenceItem, SopCitation, ChoiceCard, SignedStamp, StarRating, AchievementToast, LevelCard, PlainStationBox, ScoreTile, EvalCell.
- Do's and Don'ts: status never by color alone; real numbers always next to stars; inspector content and human decisions always visually distinct; the mascot never sounds more certain than the data; no vendor logos for LLMs; Plain view has the same data and actions as the diorama.
- The UI is English-first and will be translated to Brazilian Portuguese, which runs about 30% longer: components must tolerate longer labels without truncation or overflow.
```

Do Stitch, guarde: o `DESIGN.md`, o código/print de cada tela que ficou e a ficha do mascote.

---

## 4. Como o `DESIGN.md` entra no repo

### 4.1 Onde fica

```text
web/                      # app React (Vite + Tailwind + TypeScript)
├── DESIGN.md             # export do Stitch, revisado: tokens são normativos
├── design/
│   └── stitch/           # código e prints das telas que ficaram (referência)
│       ├── t1-fabrica-dia.png
│       ├── t6-ficha-de-caso.png
│       ├── inspetor-ficha-do-mascote.png
│       └── ...
└── src/
    └── styles/theme.css  # tokens do DESIGN.md traduzidos para o @theme do Tailwind
```

O `DESIGN.md` fica dentro de `web/` porque a especificação do formato resolve as referências `@arquivo` a partir da pasta do próprio `DESIGN.md`, e assim os prints em `web/design/stitch/` podem ser referenciados.

O formato (especificação aberta do Google Labs): front matter + prosa em Markdown + blocos YAML de tokens (`colors`, `typography`, `rounded`, `spacing`, `motion`, `components`), seções na ordem Overview, Colors, Typography, Layout, Elevation & Depth, Shapes, Motion, Voice & Content, Components, Do's and Don'ts. **Tokens são o valor normativo; a prosa diz como aplicar.**

### 4.2 Revisão do export antes de commitar

Um agente (sessão nova) faz esta checagem e o João aprova:
1. Existem tokens semânticos de status, inspetor, decisão humana, céu por turno e foco, para claro (dia) **e** escuro (noite), mais o conjunto neutro do modo simples. Se o Stitch exportou só um tema, o agente completa o que faltar.
2. Os pares texto/fundo passam AA (4,5:1 para texto normal, 3:1 para texto grande e ícones).
3. Não sobrou cor "bonita" sem uso; cada cor tem um papel.
4. Os componentes listados existem e batem com o inventário da seção 2.

### 4.3 Regra para os agentes

Colar no `AGENTS.md` (ou `CLAUDE.md`) do repo:

```markdown
## Front-end (web/)

- Antes de criar ou mudar qualquer tela em web/, leia web/DESIGN.md inteiro.
- Os tokens do DESIGN.md são normativos. Use as classes geradas de src/styles/theme.css; nunca escreva cor, fonte ou espaçamento soltos em componente.
- Status de estação é sempre ícone + texto + cor. No modo simples, cor só para estado anormal.
- Conteúdo da IA e decisão humana são sempre visualmente distintos.
- O front não conhece provedor de LLM: não importa SDK de IA, não mostra logo de fornecedor; o nome do modelo vem da API como dado.
- Nenhum texto fixo em componente: todo texto visível vem de `t('chave')` (react-i18next). Chave nova entra em `en` e em `pt-BR` no mesmo commit. Número, data e hora via `Intl`, no idioma ativo.
- Os prints em web/design/stitch/ são inspiração de layout, não contrato pixel a pixel (a menos que docs/frontend.md diga o contrário).
- Toda tela tem a versão diorama e a versão modo simples (Plain view), com os mesmos dados e ações. O modo simples é o caminho acessível.
- O inspetor (mascote) só fala o que o dossiê sustenta: com confiança baixa ou insufficient_evidence, a fala diz isso. Estrelas e conquistas sempre com o número real ao lado ou a regra visível.
- Animação curta, pulável, desligada com prefers-reduced-motion. Som desligado por padrão.
- Toda tela nova precisa dos estados vazio, carregando, erro, mobile 390px e claro/escuro.
```

E uma checagem automática que o CI roda:

```bash
# nenhuma cor hex fora do arquivo de tema
rg -n '#[0-9a-fA-F]{3,8}\b' web/src --glob '!**/theme.css' && exit 1 || true
```

### 4.4 Independência de provedor, do lado do front

- O front fala só com a API do TraceFloor. O contrato do dossiê é o schema Pydantic do backend, exposto no OpenAPI do FastAPI, e os tipos TypeScript são gerados dele (por exemplo com `openapi-typescript`). Se o backend trocar de modelo, o front não muda uma linha.
- A tela mostra `model` como texto vindo da API e nunca condiciona comportamento a ele.
- Os testes de interface rodam contra dossiês gravados (fixtures JSON), sem chamar LLM nenhum. Isso deixa o e2e rápido, de graça e determinístico, como os evals.

### 4.5 Idiomas: inglês como base, pt-BR como tradução

Decisão do João (13/12/2026): "base em inglês com tradução possível pra pt br". A estrutura entra **na S1**, porque retirar texto fixo depois custa mais que nascer traduzível.

```text
web/src/
├── i18n.ts               # configuração do react-i18next
└── locales/
    ├── en/common.json    # base: toda chave nasce aqui
    └── pt-BR/common.json # tradução
```

- **Biblioteca:** `react-i18next` (+ `i18next-browser-languagedetector`). Padrão e fallback: `en`. Ordem de escolha: o que o usuário escolheu (guardado no `localStorage`), depois o idioma do navegador, depois `en`.
- **Troca de idioma:** seletor EN / PT-BR na barra superior, na T0 Entrada e na T13 Configuração. Ao trocar, o `<html lang>` muda junto (o axe confere isso).
- **Chaves por tela**, em inglês legível: `plant.runShift`, `station.status.stopped`, `dossier.stamp.insufficientEvidence`. Separar em vários namespaces (`plant`, `dossier`, `evals`...) só quando `common` passar de umas 300 chaves.
- **Enums do backend são traduzidos no front:** a API devolve códigos estáveis (`status: "stopped"`, `root_cause_category: "material_lot"`, `decision: "segregate_lot"`) e o front os traduz. A API nunca manda rótulo pronto.
- **O que não se traduz:** IDs (`LOT-FILM-0042`), SKUs, nomes de ferramenta (`trace_material_lot`), siglas do domínio (OEE, SOP, MES).
- **Formatação:** `Intl.NumberFormat` e `Intl.DateTimeFormat` com o idioma ativo (71.4% em `en`, 71,4% em `pt-BR`; 24 h nos dois, como em chão de fábrica). Custo da IA sempre em US$, porque é a moeda das APIs.
- **Plural:** pelo mecanismo do i18next (`count`), nunca concatenando string.
- **Texto que a IA escreve** (explicação das causas, ações recomendadas, falas do inspetor que saem do dossiê) é **sempre em inglês** (decisão do João, 13/12/2026). Em pt-BR, a ficha mostra o aviso "Texto da IA em inglês" (chave `dossier.aiTextInEnglish`). Os evals avaliam uma língua só.
- **SOPs sintéticos:** escritos em inglês na v1; a T11 mostra o SOP no idioma em que ele existe. Traduzir SOPs fica fora do escopo até alguém pedir.

---

## 5. Implementação (no fluxo `tlc-spec-lean`)

O repo já usa a skill `tlc-spec-lean`: plano aprovado, fatias verticais, revisão por um subagente novo. O front entra como fatias da mesma forma, cada uma de ponta a ponta (rota da API, regra, teste, tela) e commitada antes da próxima:

| Fatia | O que fecha |
|---|---|
| S1 | T0 Entrada + T1 Fábrica + Rodar turno com a fase 1, **no modo simples**, estados vazio e carregando, desktop e mobile, tema claro, i18n `en` + `pt-BR`. |
| S2 | T5–T7 Inspetor (log de ferramentas), ficha de caso e sua jogada **no modo simples**, com `diagnosed`, `insufficient_evidence` e os erros. Aqui o laço completo já roda. |
| S3 | T3 Almoxarifado + T4 Rastreio de lote, no modo simples. |
| S4 | T8 Placar + T9 Conquistas + T10 Evals, no modo simples. |
| S5 | **Diorama** sobre o que já existe: maquete da T0/T1, mascote na T5–T7, conquistas como aviso, estrelas, animação curta e pulável, alternância Diorama / Plain view. |
| S6 | Diorama nas telas restantes, T11 SOPs, T12 Como funciona, T13 Configuração, tema escuro completo, som, movimento reduzido. |

Por que nessa ordem: o modo simples prova o domínio, os dados e o laço (que é o que o recrutador e o engenheiro de MES vão julgar) com o menor custo, e já é o caminho acessível. O diorama passa a ser só apresentação: não muda rota, dado nem ação, e por isso não quebra o que já foi testado. Os tokens do `DESIGN.md` (inclusive o conjunto neutro do modo simples) já valem desde a S1.

Sugestões de stack (a confirmar no plano): React + Vite + TypeScript + Tailwind v4 (`@theme` com os tokens), react-i18next (`en` base, `pt-BR`), TanStack Query para a API, a maquete em SVG com elementos acessíveis (cada máquina é um botão com nome), animações com CSS ou Motion respeitando `prefers-reduced-motion` (nada de canvas, que esconde tudo do leitor de tela), o modo simples em CSS Grid, Recharts só no placar, Playwright + `@axe-core/playwright` nos testes.

Prompt para a sessão que implementa (Claude Code, Codex ou outro):

```text
Leia docs/idea.md, docs/frontend.md, web/DESIGN.md e o plano aprovado em .specs/. Implemente a fatia S<n> de ponta a ponta, seguindo os tokens do DESIGN.md e os prints em web/design/stitch/ como referência de layout. Cubra todos os estados da seção 2.3 que se aplicam a esta fatia, em 1440px e 390px, claro e escuro, em en e pt-BR. Todo texto visível sai de t('chave'), com a chave em locales/en e locales/pt-BR. Rode os testes, o build, o lint e o axe da seção 7 antes de commitar.
```

---

## 6. Revisão por personas

### 6.1 Como rodar

- Uma **sessão nova e isolada por persona**. Nenhuma lê o relatório das outras (o Akita prefere sessões independentes a uma "mesa redonda", porque agentes que leem uns aos outros passam a concordar por inércia).
- A persona **navega o app rodando**, com navegador (Playwright MCP ou Chrome), em **desktop 1440 px e mobile 390 px**, **sem ler o código nem os docs internos** antes.
- A app roda com a fase pedida e dossiês gravados, para que todas vejam a mesma coisa.
- Cada achado tem **evidência visível** (print ou texto exato da tela) e é classificado como **bug** (fato errado ou quebrado), **uso** (a pessoa travou ou entendeu errado) ou **gosto** (preferência).
- Cada sugestão é a **menor mudança** que resolve. Nada de redesign.
- Rodar depois de S2 (laço completo no modo simples), de novo depois de S5 (com o diorama) e no fim.

### 6.2 Personas e prompts

Modelo comum (o Akita usa esta estrutura):

```text
Abra [URL] no desktop (1440px) e no mobile (390px).
Você é [perfil], conhece [contexto] e nunca viu este produto.
Seu objetivo é [decisão ou tarefa concreta].
Navegue como essa pessoa. Não leia o código nem documentação interna antes de terminar.

Registre:
1. O que você entendeu nos primeiros 10 segundos.
2. O que você acha que o produto faz, em uma frase.
3. Onde o próximo passo não ficou claro.
4. Promessas contraditórias, absolutas ou difíceis de acreditar.
5. Termos usados sem explicação.
6. Problemas de acessibilidade, toque e responsividade.
7. Se você conseguiu cumprir o objetivo, e o que quase te fez desistir.

Para cada achado: evidência visível (print ou texto exato da tela) e classificação: bug, uso ou gosto.
Proponha a menor mudança que resolve cada problema. Não proponha redesign geral.
```

**P1 — Recrutador técnico / hiring manager**

```text
Abra http://localhost:5173 no desktop (1440px) e no mobile (390px).
Você é hiring manager de uma integradora de MES na Europa, contratando um MES Engineer com interesse em IA. Você conhece o básico de manufatura e de LLMs, avalia uns 30 portfólios por semana e dá no máximo 5 minutos para cada um. Nunca viu este produto.
Seu objetivo é decidir se chama o autor para entrevista e escrever as duas frases que você mandaria para o time técnico sobre o projeto.
Navegue como essa pessoa. Não leia o código nem documentação interna antes de terminar.
[itens 1 a 7 e regras do modelo comum]
Além disso: diga o que te convenceu e o que te fez duvidar de que o autor sabe o que está fazendo, e se o lado de jogo ajudou ou atrapalhou a entender o projeto.
```

**P2 — Engenheiro de MES sênior**

```text
Abra http://localhost:5173 no desktop (1440px) e no mobile (390px).
Você é engenheiro de MES sênior, 12 anos implantando sistemas de execução em fábricas de alimentos. Conhece ISA-95, OEE, genealogia de lotes, paradas e passagem de turno. É cético com IA em chão de fábrica. Nunca viu este produto.
Seu objetivo é escolher a fase "Defective film lot", rodar turnos até o incidente, chamar o inspetor e decidir se você confiaria nessa ficha para segregar o lote numa fábrica real.
Navegue como essa pessoa. Não leia o código nem documentação interna antes de terminar.
[itens 1 a 7 e regras do modelo comum]
Além disso: aponte qualquer termo, cálculo (OEE, refugo) ou fluxo de fábrica que esteja errado ou irreal, confira se cada ID de evidência abre um registro que realmente sustenta a afirmação, use também o Plain view e diga se a gamificação tira a credibilidade em algum ponto.
```

**P3 — Gerente de planta** (roda em pt-BR, para testar a tradução com quem usaria em português)

```text
Abra http://localhost:5173 no desktop (1440px) e no mobile (390px), com o celular como prioridade, com a interface em português (PT-BR).
Você é gerente de uma planta de biscoitos com 3 turnos. Entende produção e custo, não entende de IA nem de software. Está no fim do turno, pelo celular, e nunca viu este produto.
Seu objetivo é, a partir do incidente aberto, decidir se segrega o lote suspeito ou pede checagem em campo, e explicar a decisão ao supervisor do próximo turno.
Navegue como essa pessoa. Não leia o código nem documentação interna antes de terminar.
[itens 1 a 7 e regras do modelo comum]
Além disso: diga se ficou claro o que é recomendação da IA e o que é decisão sua, se o custo da IA te parece aceitável ou assustador, e aponte qualquer termo em português que soe traduzido ou diferente do que se fala numa fábrica brasileira.
```

**P4 — Engenheiro de IA cético (opcional, recomendada)**

```text
Abra http://localhost:5173 no desktop (1440px).
Você é engenheiro de IA que já viu muito demo de agente que inventa dado. Conhece RAG, tool calling, evals e LLM-as-judge. Nunca viu este produto.
Seu objetivo é decidir se as afirmações de "IA auditável" e "funciona com qualquer modelo" se sustentam pelo que a tela mostra: escolha a fase "Inconclusive data", chame o inspetor, depois abra a bancada de testes (evals).
Navegue como essa pessoa. Não leia o código nem documentação interna antes de terminar.
[itens 1 a 7 e regras do modelo comum]
Além disso: diga se a recusa por evidência insuficiente parece um acerto ou uma falha, se o mascote em algum momento soa mais confiante do que os dados permitem, e se a tabela de evals te convence ou parece maquiada.
```

### 6.3 Consolidação (sessão separada)

```text
Você recebe os relatórios das personas P1 a P4 sobre o front do TraceFloor (anexos). Você não participou de nenhuma sessão.

1. Junte os achados repetidos e conte quantas personas viram cada um.
2. Descarte o que for gosto, a não ser que 3 ou mais personas tenham tropeçado no mesmo ponto.
3. Confira cada achado de bug contra o código (web/, a API) e contra docs/idea.md, docs/frontend.md e o SPEC. Marque: confirmado, não reproduz, ou depende de decisão do produto.
4. Para texto errado na tela: aponte a frase e por que está errada. Não invente a frase certa; liste como pergunta para o João.
5. Agrupe o que sobrou em: posicionamento, ordem da informação, caminho até a primeira ação, confiança.
6. Saída: uma lista priorizada, cada item com evidência, persona(s), classificação, a menor correção e o arquivo provável.
```

Depois: uma sessão implementa as correções aprovadas, e o critério da seção 7 roda de novo.

---

## 7. Critério de pronto

O front está pronto quando **tudo** abaixo passa no CI ou num script reproduzível:

**Telas e estados**
- [ ] As telas T0–T13 existem com os estados da seção 2.3 que se aplicam a cada uma, **no diorama e no modo simples**.
- [ ] Um script Playwright percorre a matriz **telas × estados × {diorama, simples} × {1440, 390} × {claro, escuro} × {en, pt-BR}** e salva os prints em `web/e2e/screens/` (é o material da revisão e do README).
- [ ] As 5 fases (cenários plantados) rodam do início à ficha e à decisão, nos dois tamanhos e nos dois modos.

**Jogo**
- [ ] Cada conquista tem teste que prova a regra no backend (não basta clicar).
- [ ] Estrela nunca aparece sem o número real ao lado.
- [ ] A fala do inspetor sai do dossiê: teste com fixtures de confiança baixa e de `insufficient_evidence` confere que a fala não afirma certeza.
- [ ] Rodar turno com animação leva no máximo ~2 s e é pulável por tecla; com movimento reduzido, zero animação.
- [ ] Som desligado por padrão; mudo sempre visível.

**Acessibilidade**
- [ ] `@axe-core/playwright` em todas as rotas e estados, nos dois temas e nos dois idiomas: **zero violações `serious` ou `critical`** (inclui `html-has-lang` / `valid-lang` acompanhando a troca de idioma).
- [ ] O laço inteiro (escolher fase → rodar turno → chamar o inspetor → assinar decisão) funciona só pelo teclado, com foco visível, no diorama e no modo simples.
- [ ] Status nunca só por cor; ícones têm nome acessível; `prefers-reduced-motion` respeitado; o log de chamadas de ferramenta é anunciado por leitor de tela (`aria-live` educado).

**Responsividade**
- [ ] Em 390 px, nenhuma rota tem rolagem horizontal (`scrollWidth <= clientWidth`, checado no teste).
- [ ] Botões e chips com área de toque de pelo menos 44 × 44 px no mobile.

**Idiomas**
- [ ] Nenhum texto fixo em componente: o lint de i18n (por exemplo `eslint-plugin-i18next`, regra `no-literal-string`) passa sem exceções novas.
- [ ] Teste de chaves: toda chave de `en` existe em `pt-BR` e vice-versa; nenhuma chave aparece crua na tela nos prints.
- [ ] Em `pt-BR` e 390 px, nenhum rótulo cortado nem rolagem horizontal.
- [ ] A troca de idioma não recarrega a página e fica guardada para a próxima visita.

**Contrato e auditabilidade**
- [ ] Todo ID mostrado num dossiê abre um registro que existe (teste e2e com os dossiês gravados).
- [ ] Toda citação de SOP abre a seção certa.
- [ ] Os tipos do dossiê no front são gerados do OpenAPI; o build quebra se o schema mudar sem regenerar.
- [ ] O front não importa nenhum SDK de LLM e não tem nome de fornecedor no código da UI.

**Design system**
- [ ] `web/DESIGN.md` commitado e revisado (seção 4.2); nenhuma cor hex fora de `theme.css`.

**Revisão**
- [ ] Rodada de personas + consolidação feita; nenhum **bug** confirmado em aberto; os itens de **uso** resolvidos ou registrados como decisão.
- [ ] Revisão do `tlc-spec-lean` fechada com a passada de correção.

---

## 8. Decisões que ficam com o João

1. ~~Idioma da UI.~~ **Decidido em 13/12/2026:** base em inglês com tradução para pt-BR (seção 4.5).
2. ~~Metáfora.~~ **Decidido em 13/12/2026:** fábrica-diorama, gamificada, estilo inspirado em joaobastos.dev; a sala de controle virou o modo simples.
3. **Nome do mascote.** Provisório: Crumb. Pode trocar sem custo antes da S5, quando o mascote entra.
4. ~~Prints do Stitch: contrato ou inspiração?~~ **Decidido em 13/12/2026 (João seguiu a recomendação):** tokens do `DESIGN.md` normativos, prints como inspiração de layout, porque o conteúdo real vem do modelo de dados.
5. ~~Modo replay para a demo pública.~~ **Decidido em 13/12/2026 (João seguiu a recomendação):** a demo roda com dossiês gravados quando não houver chave de LLM configurada, para qualquer recrutador abrir sem custo; o rótulo na tela deixa claro que é uma execução gravada.
6. ~~Idioma do texto que a IA escreve no dossiê.~~ **Decidido em 13/12/2026:** sempre em inglês. Na interface em pt-BR, a ficha mostra o aviso "Texto da IA em inglês"; os rótulos estruturados (status, categoria, confiança) continuam traduzidos.
7. ~~Ordem de implementação.~~ **Decidido em 13/12/2026:** modo simples primeiro, diorama por cima depois (seção 5).
