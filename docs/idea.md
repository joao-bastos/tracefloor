# TraceFloor — Definição da Ideia (Brainstorming)

> **Status:** Rascunho vivo para brainstorming (ainda não é a especificação final).
> **Aviso:** Fábrica, dados operacionais e SOPs são **100% sintéticos**. O objetivo é modelar um MES realista com rastreabilidade de lotes e aplicar um processo de IA auditável com revisão humana, ferramentas read-only e evals objetivos.

---

## 1. Visão Geral

**TraceFloor** é um **simulador operacional de fábrica (Mini-MES jogável)** acoplado a um fluxo de **triagem de incidentes com IA auditável**, ferramentas **MCP read-only** e uma suíte de **evals com ground truth**.

Princípio central de escopo:
- **Visualização é meio, não fim:** ~30% do esforço no simulador/interface e ~70% em ferramentas de domínio, guardrails, evals, MCP e documentação do workflow.
- **Independente de provedor de IA:** o sistema é *plug and play* e não fica refém de nenhum provedor de LLM (decisão de 13/12/2026). Modelo e provedor são configuração; evals comparam modelos.

**Decisões de 13/12/2026** (detalhes do front em [`docs/frontend.md`](frontend.md)):
- Front em **React** (Vite + Tailwind + TypeScript), no lugar do "HTML/CSS leve".
- Interface com **base em inglês e tradução para pt-BR**; o texto que a IA escreve no dossiê é **sempre em inglês**.
- Simulador **gamificado e fácil de usar**, com a metáfora da **fábrica-diorama** e um **modo simples** (o fluxograma de caixinhas original). O **modo simples é construído primeiro**; o diorama vem depois, por cima, sem mudar rotas, dados nem ações.
- **Modo replay:** sem chave de LLM configurada, a demo roda com dossiês gravados, com rótulo claro na tela.

---

## 2. Cenário da Fábrica (v1)

Manufatura discreta preparada desde o modelo de dados para evoluir para manufatura *batch* na v2:

- **Produto:** fábrica fictícia de **biscoitos recheados** com 3 SKUs:
  - `SKU-CHOC` (chocolate)
  - `SKU-MOR` (morango)
  - `SKU-BAUN` (baunilha)
- **Estrutura fabril:** **2 linhas discretas** operando em **3 turnos**, cada uma com 3 estações em sequência:
  - `Formação / Alimentação` → `Embaladora Flowpack` → `Inspeção / Encaixotadora`
- **Rastreabilidade de materiais:**
  - Lotes de batelada consumidos pelas ordens: `DOUGH` (massa) e `FILL` (recheio)
  - Insumos de embalagem: `FILM` (filme de embalagem) e `BOX` (caixa)
  - O banco já nasce preparado para, na **v2**, plugar um módulo **batch** (masseira, recheio e forno contínuo) gerando os lotes `DOUGH` e `FILL` sem refazer o schema.

---

## 3. Experiência Jogável (Modo Administrador da Fábrica)

Interface gamificada e leve para operar a planta e testar o agente na prática:

1. O usuário cria ordens de produção, aloca lotes de material e avança **turno por turno** (`Rodar Turno`).
2. Acompanha cada estação no **modo simples** (o **fluxograma de caixinhas**: status por ícone + texto + cor para OK / alerta / parada, além de OEE e refugo) ou na **fábrica-diorama** (a mesma tela como maquete gamificada, com mascote inspetor, estrelas e conquistas). Ver `docs/frontend.md`.
3. Quando um incidente dispara, aciona o **agente de triagem**, que consulta dados do MES (e SOPs) via ferramentas read-only e devolve um **dossiê estruturado** (causas prováveis, evidências com IDs reais, citações de SOP e nível de confiança).
4. O usuário toma a **decisão humana** na interface (ex.: segregar lote, ajustar equipamento conforme SOP ou pedir checagem em campo) e observa o impacto no turno seguinte.
5. Um placar acompanha o **OEE da planta** junto com **acurácia e custo da IA**. Conquistas premiam o que os evals cobram (acertar a causa, não culpar máquina por causa externa, aceitar `insufficient_evidence` correto, zero ID inventado), cada uma com regra verificável no backend.

---

## 4. Cenários Realistas Plantados (Jogo + Evals)

Os mesmos cenários determinísticos servem para jogar na interface e para rodar a bateria automatizada de evals com gabarito:

1. **Lote de filme defeituoso multi-linha:** lote `FILM` com problema causando `JAM-SEAL` / selagem aberta em mais de uma linha.
2. **Microparadas pós-setup:** degradação na Flowpack logo após troca de sabor no turno.
3. **Massa fora de umidade:** lote `DOUGH` fora de especificação gerando quebra de biscoitos (ponte natural para o futuro módulo batch).
4. **Falso alarme / causa externa:** queda de energia ou parada planejada — o agente não deve culpar máquina nem lote.
5. **Caso armadilha (evidência insuficiente):** dados inconclusivos — o agente **precisa** recusar chutar e responder `insufficient_evidence`.

---

## 5. Arquitetura Proposta

Desacoplamento explícito para que os evals rodem *headless* em segundos, independentes da UI:

```text
tracefloor/
├── sim/     # Motor discreto determinístico (interativo ou headless) + schema do MES
├── ai/      # Ferramentas read-only, agente de triagem, guardrails, RAG leve, MCP e evals
├── api/     # FastAPI: rotas do jogo e da triagem; contrato do dossiê em Pydantic exposto no OpenAPI
├── web/     # React (Vite + Tailwind + TS): modo simples primeiro, diorama depois (ver docs/frontend.md)
├── sops/    # 8–10 SOPs e guias de troubleshooting sintéticos
└── docs/    # Ideia, frontend.md, SPEC.md, workflow.md e diário de decisões/erros
```

### Componentes-chave

- **Schema MES inicial (Postgres):**
  - `lines`, `stations`, `shifts`, `production_orders`, `downtime_events`, `material_lots`, `material_consumption`, `shift_metrics`
- **Ferramentas de domínio read-only (`ai/`):**
  - Exemplos iniciais: `get_line_downtime`, `get_production_orders`, `trace_material_lot` (e busca em SOPs).
  - **Bloqueio estrito de escrita:** o agente nunca executa ações na fábrica; apenas produz recomendações auditáveis para decisão humana.
- **Saída estruturada e guardrails:**
  - Dossiê em JSON (schema validado) + visualização Markdown.
  - Validação de IDs citados contra o banco (zero ID inventado).
  - Recusa segura (`insufficient_evidence`) quando não houver evidência suficiente.
- **RAG leve sobre SOPs (`sops/`):**
  - 8 a 10 procedimentos curtos (selagem Flowpack, encravamento, troca de sabor/setup, segregação de lote, quebra por umidade de massa, etc.).
  - Busca simples (embeddings + biblioteca leve) com **citação obrigatória** de documento e seção, e recusa a citar SOP inexistente.
- **Servidor MCP:**
  - Expõe as mesmas ferramentas read-only do MES e dos SOPs via MCP, permitindo consultas livres ao vivo a partir de clientes como Claude Code / Claude Desktop sem precisar criar um chatbot separado.
- **Evals e observabilidade:**
  - Evolução de ~10 casos iniciais para 30–40 casos + casos cruzando banco MES e SOPs.
  - Métricas avaliadas: acerto de causa raiz, fidelidade de evidências (zero ID inventado), escolha da ferramenta correta, recusa segura (`insufficient_evidence`), além de tokens, custo, latência e chamadas de ferramenta por triagem.

---

## 6. Escopo em Camadas

| Camada | Itens |
|---|---|
| **Núcleo (essencial)** | Motor discreto determinístico, schema MES em Postgres, ferramentas read-only, triagem estruturada com guardrails e recusa segura, suíte de evals com gabarito, servidor MCP |
| **Leve (apoio)** | Modo simples (fluxograma de caixinhas) + loop de decisão humana, RAG leve sobre SOPs com citação obrigatória; depois a fábrica-diorama gamificada por cima |
| **v2 / Futuro (opcional)** | Módulo **batch** (masseira, recheio e forno contínuo gerando `DOUGH`/`FILL`), OPC UA simulado (`asyncua` com `read_live_tags`), deploy público com limite de uso |

---

## 7. Stack Inicial Cogitada

- **Backend & Simulação:** Python, Postgres (Supabase na nuvem, Docker no local), FastAPI, pytest, Docker (`docker compose up`)
- **Frontend:** React + Vite + TypeScript + Tailwind, react-i18next (`en` base, `pt-BR`), tipos do dossiê gerados do OpenAPI. Detalhes em `docs/frontend.md`.
- **IA & Agentes:** camada de LLM **independente de provedor** (adaptadores; modelo e provedor por configuração; embeddings também trocáveis), framework de agentes de mercado na refatoração (ex.: LangGraph ou Agent SDK), SDK de MCP em Python

---

## 8. Fases de Evolução Planejadas

1. **Fase 1 — Fundação jogável + 1º eval:** motor discreto + MES em Postgres + API + modo simples mínimo + agente v1 read-only + 10 casos de eval + `SPEC.md` e `docs/workflow.md`.
2. **Fase 2 — Evals robustos + decisão humana:** completar os 5 tipos de cenário, ampliar para 30–40 evals, fechar o loop de decisão humana na tela, reforçar guardrails e medir evolução de prompt/ferramentas. A fábrica-diorama entra por cima do modo simples quando o laço estiver estável.
3. **Fase 3 — SOPs e RAG leve:** criar 8–10 SOPs sintéticos, busca com citação obrigatória e novos evals cruzando MES + SOP.
4. **Fase 4 — Framework de agentes + MCP:** refatorar o agente para framework de mercado sem regressão nos evals, expor servidor MCP e instrumentar tokens/custo/latência/tool calls.
5. **Fase 5 — Empacotamento e demo:** `docker compose up`, README completo com tabela de resultados dos evals e roteiro de demo.

---

## 9. Pontos em Aberto para Brainstorming

Espaço para discutirmos e refinarmos antes de congelar a especificação:

- [ ] **Mecânica do simulador/jogo:** quão determinístico vs. parametrizável (seeds) deve ser cada turno? Como a decisão humana (segregar lote, ajustar Flowpack, pedir checagem) altera os turnos seguintes?
- [ ] **Critério de disparo de incidente:** o usuário pode acionar triagem em qualquer turno ou só quando alguma estação entra em alerta/parada (ou quando OEE/refugo passa de um limiar)?
- [ ] **Contrato do dossiê de triagem:** quais campos exatos no JSON de saída (ex.: `root_cause_category`, `confidence`, `evidence_ids`, `sop_citations`, `recommended_actions`, `status: diagnosed | insufficient_evidence`)?
- [ ] **Modelo padrão & custo nos evals:** o sistema não depende de provedor (decidido); falta escolher o modelo padrão e como manter a suíte de 30–40 evals rápida e barata de rodar repetidamente.
- [x] ~~**Escopo da interface web.**~~ Decidido em 13/12/2026: React, modo simples primeiro e diorama depois (`docs/frontend.md`).
- [ ] **Definição de "workflow público" (`docs/workflow.md`):** como queremos estruturar o registro de decisões, erros da IA e métricas desde o início?
