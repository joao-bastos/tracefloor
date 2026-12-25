verified_sha: 54dc369ec08f907d5641532c5fa37669678fac74
fix_pass_sha: 225b7f5f8357e94c54e839fe5a42ed1156facbcd

## Verdict

**Changes requested.** A base da feature está sólida — preferências globais com fallback seguro no `localStorage`, alternância Diorama ↔ Modo simples no lugar preservando estado de formulário, tema claro/escuro com zero cor hex fora de `theme.css` e zero violações `serious`/`critical` no `@axe-core/playwright` em todas as 5 telas (`T0`, `T1`, `PCP`, `T2`, `T4`) em `1440 px` e `390 px` (`en` e `pt-BR`), abas mobile L1/L2 com replicação de incidentes entre linhas, regras puras `shift_stars` / `plant_shift_stars` / `plant_oee` ponderado por `planned_time` em `sim/rules.py` sempre exibidas com o OEE real ao lado, `prefers-reduced-motion` + `data-motion="reduced"` zerando animações CSS, singleton de `AudioContext` sem criação enquanto mudo e degradação silenciosa sem Web Audio API, mantendo o `ai/` S1 congelado intocado. Porém, 5 defeitos comportamentais/visuais concretos foram confirmados por probes e capturas do app em execução e precisam de correção antes do merge.

**Ambiente e dados usados na revisão:**
- App iniciado em banco descartável via `uv run python -m tests.database 8125` (encerrado ao final; Postgres local `127.0.0.1:54422/postgres` e jogos salvos intactos).
- `.specs/features/diorama-ui/captures/` não existe nesta feature (sem capturas de design vinculantes para tabela de inventário). Todas as 5 telas (`T0`, `T1`, `PCP`, `T2`, `T4`) foram exercitadas em Chromium via Playwright em `1440×900` e `390×844`, claro e escuro, Diorama e Modo simples, `en` e `pt-BR`, com inspeção visual dos screenshots gerados.
- Probes descartáveis mantidos em `/Users/joaobastos/.gemini/antigravity/brain/15bd0429-7b88-49d4-94d4-6f62533b8002/scratch/diorama-review-probes/` (`probe_api_and_contrast.py`, `probe_ui.mjs`, `probe_cues_and_finished.mjs` e screenshots em `screens/`).

## Findings

1. **Fumaça e luzes de status continuam animando entre turnos (`!shift_in_progress`) e com o jogo encerrado (`status === 'finished'`) (critério 8(1))**
   - Em `web/src/components/FactoryDiorama.tsx:283-284` e `web/src/components/FactoryDiorama.tsx:379`, as classes `.diorama-smoke` e `.diorama-lamp` são aplicadas sempre que `cue.smoke` / `cue.lamp !== 'none'`, sem restringir a animação a `game.shift_in_progress && game.status !== 'finished'`. O critério 8(1) exige que, quando `game.status === 'finished'` ou `!game.shift_in_progress`, as estações exibam reforço **estático** do status acumulado (`stopped`/`alert`).
   - **Probes (`probe_ui.mjs` Probe 2 + `probe_cues_and_finished.mjs` Probe B):**
     - *Input 1:* `film_lot_defect` (`seed=42`), 4 chamadas a `POST /shifts` (`shift_in_progress=false`, `status="running"`, `L1-FLOW=stopped`, `L2-FLOW=alert`), abertura de `/games/{id}` e leitura de `getComputedStyle(el).animationName` em `.diorama-smoke` e `.diorama-lamp`.
     - *Output 1:* `.diorama-smoke` com `animationName="diorama-smoke-rise"` (`1.4s`); dois `.diorama-lamp` com `animationName="diorama-lamp-pulse"` (`0.9s`).
     - *Input 2:* `film_lot_defect` (`seed=42`) com ordens extras em `L1`, `auto_replenish=false` e lotes de `DOUGH` segregados antes do turno 6, `POST /shifts` até `status="finished"` (`shift_in_progress=false`, `L1-FORM=stopped`).
     - *Output 2:* `.diorama-smoke` com `animationName="diorama-smoke-rise"` (`1.4s`) e `.diorama-lamp` com `animationName="diorama-lamp-pulse"` (`0.9s`).

2. **Alarme sonoro é suprimido quando uma estação escala de `alert` para `stopped` no mesmo turno (critério 13)**
   - Em `web/src/pages/Factory.tsx:53-68`, `syncGame` coloca `alert` e `stopped` no mesmo `Set<string>` (`prevAbnormal`). Como em ticks contínuos de 15 min uma máquina normalmente passa por `ok → alert → stopped` (15 min → 60 min de parada), na entrada em `stopped` o `station_id` já consta em `prevAbnormal`, impedindo `playAlert(soundOn)`.
   - **Probe (`probe_ui.mjs` Probe 5):**
     - *Input:* `film_lot_defect` (`seed=42`), 3 turnos concluídos, `sound="on"` com `AudioContext` instrumentado, avanços de `+1h` no turno 4 observando as transições de `L1-FLOW`.
     - *Output:* em `ok → alert`, osciladores disparados `[{"freqs":[520]},{"freqs":[440]},{"freqs":[330]}]` (clique + alerta); em `alert → stopped`, disparado apenas `[{"freqs":[520]}]` (somente clique, sem som de alerta).

3. **Maquete SVG da T1 ignora `cue.haltedKind` e `visual.haltedStationId`, deixando estações em `maintenance`, `setup` e `starved` sem indicador próprio na ilustração (critério 8(3))**
   - `web/src/lib/dioramaState.ts:57-75` calcula `cue.haltedKind` (`maintenance`, `setup`, `starved`, `paused`, `stopped`, `idle`) e `computeLineVisual` devolve `haltedStationId`, mas `web/src/components/FactoryDiorama.tsx:276-384` não renderiza nenhum dos dois. Em `maintenance` ou `setup` (parada planejada com `status === 'ok'`), a máquina afetada no SVG aparece com lâmpada cinza neutra e nenhum sinal visual — indistinguível de uma estação rodando normalmente.
   - **Probe (`probe_cues_and_finished.mjs` Probe A + screenshot `t1-diorama-real-maintenance.png`):**
     - *Input:* jogo `sandbox` (`seed=42`), `POST /stations/L1-FLOW/maintenance {duration_minutes: 30}` (HTTP `200`), `POST /ticks {steps: 1}` (gerando `L1-FORM:ok/running`, `L1-FLOW:ok/maintenance`, `L1-INSP:ok/running`), abertura de `/games/{id}` e inspeção do SVG da `L1`.
     - *Output:* `L1` com `data-belt-state="maintenance"`, mas no SVG `smokes=0`, `extraCueNodes=0` e todas as 3 máquinas com lâmpada neutra (`var(--color-status-ok-bg)`), sem qualquer marcação de manutenção em `L1-FLOW`.

4. **Ilustração da T0 (`EntryDioramaBanner`) tem o topo cortado em `1440 px` e biscoitos vazam para fora da janela da fábrica (critério 5)**
   - (a) Em `web/src/components/EntryDioramaBanner.tsx:16-22`, o SVG usa `viewBox="0 0 960 220"` com `h-52 w-full` (`1232×208 px` em desktop `1440 px`) e `preserveAspectRatio="xMidYMax slice"`. Como a largura do cartão excede a proporção do `viewBox` (`5.92` vs `4.36`), o `slice` ancorado em `YMax` corta os ~25% superiores da cena: sol, lua, nuvens e a fumaça da chaminé saem fatiados/cortados na borda superior do cartão.
   - (b) Em `web/src/components/EntryDioramaBanner.tsx:138-183`, o grupo `.diorama-cookie-1x` anima `translateX(120px)` sem `<clipPath>` na janela (`x=22..218`): o segundo biscoito (`x=88..108`) alcança `x=208..228`, ultrapassando a moldura da janela em `10 px` sobre a parede.
   - **Probe (`probe_ui.mjs` Probe 4 + screenshots `t0-diorama-light-1440.png` e `t0-diorama-dark-1440.png`):**
     - *Input:* abertura de `/` em `1440×900` nos temas claro e escuro, inspeção geométrica do SVG `[data-testid="entry-diorama"] svg`.
     - *Output:* `hasClipPath=false`, `windowRight=218`, `maxCookieRightAtEnd=228`; nos screenshots, sol (claro), lua (escuro), nuvens e fumaça da chaminé aparecem cortados pela borda superior do cartão.

5. **Lua crescente em `SkyIcon` no tema escuro durante `T1` e `T2` usa recorte `--color-sky-t3` visível sobre o fundo do céu (critério 7)**
   - Em `web/src/components/FactoryDiorama.tsx:433-447`, o segundo `<circle>` que forma o crescente da lua usa `fill="var(--color-sky-t3)"` (`#111829`) fixo mesmo quando `theme === 'dark'` e o cabeçalho usa `bg-sky-t1` (`#233852`) ou `bg-sky-t2` (`#423128`), criando um círculo azul-escuro deslocado sobre o céu marrom/azul.
   - **Probe (`probe_ui.mjs` Probe 4 + screenshots `t1-diorama-dark-T2-1440.png` e `t1-diorama-dark-ptbr-390.png`):**
     - *Input:* `film_lot_defect` (`seed=42`) no turno `T2` com tema escuro, inspeção de `getComputedStyle` do cabeçalho e do segundo círculo de `SkyIcon`.
     - *Output:* `headerBg="#423128"` vs `moonCutoutFill="#111829"`, visível como disco azul-marinho sobre o céu da tarde.

## Notes

- `web/src/components/FactoryDiorama.tsx:17,250-272`: `COOKIE_OFFSETS` termina em `54 + 342 = 396` (`538` no fim de `translateX(120px)`), deixando o trecho direito da esteira (`x=538..696`, até `INSP` em `x=560`) sempre vazio durante a animação.
- `web/src/lib/dioramaState.ts:115-123` + `web/src/locales/{en,pt-BR}/common.json`: o bilhete `diorama.note.n3` ("Night crew rule..." / "Regra do turno da noite...") cai em `Day 2 · T1` (turno da manhã), e `diorama.note.n5` menciona temperatura da selagem no `Day 2 · T3` de `film_lot_defect` (vale deixá-las neutras quanto a turno e sintoma, alinhado a `docs/frontend.md` §1.4).
- `web/DESIGN.md:27,97,125`: o front matter YAML ainda cita `text-primary` em `button-primary` e `status-badge.variants.alert` em vez de `action-primary-on` e `status-alert-on` (a atualização ficou apenas na seção em prosa ao final).
- `web/src/components/TopBar.tsx:44-96`: os botões de ícone (tema, movimento, som) trocam o verbo do `aria-label` ao mesmo tempo em que usam `aria-pressed` ("Mute sound" + `aria-pressed="true"`), o que pode soar ambíguo em leitores de tela.
- `web/src/components/FactoryDiorama.tsx:86-106`: as abas mobile `role="tablist"` / `role="tab"` não ligam `aria-controls` a `role="tabpanel"` nem tratam setas `ArrowLeft`/`ArrowRight`.
- `web/src/styles/theme.css:48-49`: no tema claro, `--color-star-filled` (`#e09f1f`) sobre `--color-surface` (`#fffdf7`) dá `2,26:1` (mitigado no componente pelo contorno `text-outline` de `17,1:1` e pelo texto OEE ao lado).
- `web/src/pages/Factory.tsx:216-231`: o seletor de velocidade `1x`/`5x` não chama `unlockAudio`/`playClick` quando `sound === 'on'`, diferente dos demais controles da barra de relógio.
