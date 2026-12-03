# Passagem de testemunho — PCB 70 × 70 mm (branch `pcb-70x70`)

**Data:** 3 de dezembro de 2026  
**Branch:** `pcb-70x70` (baseada no `master` com `docs/auditoria_pcb.md`)  
**Objetivo final:** cumprir a 100 % todos os critérios da secção 3 do plano de correção (`prompt_pcb_70x70_correcao.md`), todos medidos automaticamente por `hardware/gerador/auditoria.py`, gerados de raiz pelo pipeline de scripts (`pcb.py → pilha.py → potencia.py → criticos.py → finalizar.py → serigrafia.py → auditoria.py`).

---

## 1. Onde ficámos (estado atual)

### Commits já fechados na branch
- `34d71ad` — **Passo 1:** reequilíbrio de componentes entre `F.Cu` e `B.Cu`.
- `6e97866` — **Passo 2:** andar de potência completo (`potencia.py`, HO/LO ≤ 10 mm, HB2 ligado, 0 mm em `In2`).
- `fbcc4d8` — **Correção KiCad 10:** eliminação de todas as chamadas `GetWidth()` sem argumento de camada sobre `PCB_VIA` (que disparavam assert de debug no KiCad 10 no Windows).
- `68aea18` — **Passo 3:** sinais críticos bloqueados (`locked=True`) e `auditoria.py` completo (medição de acoplamento de pares diferenciais, ΔL, vias, plano de referência e critérios da secção 10).
- **Commit atual (WIP do Passo 4):**
  - `pcb.py`: corrigida iteração não-determinística sobre `set()` (`for r in sorted(colocados)`) que fazia `TP4` saltar entre execuções; reposicionados `R34..R37`, `C43`, `C49`, `C36`, `TP4`, `R30` em `B.Cu`; zona `CHASSIS` em ligação sólida (`solida=True`, 0 erros `starved_thermal` em `J3.SH`).
  - `potencia.py`: ponte bloqueada `F.Cu` `U1.22 ↔ U1.20` (`+5V`).
  - `criticos.py`: desbloqueados todos os pads do `U3` (`0 / 144` pads encurralados após recolocar a via de `ETH_MDIO` e ajustar `U4.ETH_CRS_DV`, `C32`/`C41`, `T485`/`RS485_A`, `U7.14`, `CHASSIS`, `J11.MP`, `NRST` bloqueado). O pipeline `pcb.py → pilha.py → potencia.py → criticos.py` já passa com **0 avisos** e **0 violações DRC**.
  - `router.py` e `finalizar.py`: corrigido bug IEEE-754 em `_paint_rect_on` (pads de passo 0,5 mm do `U3`), dilatação circular exata nas vias (`via_ok`), reconstrução rápida em memória (`refresh_unlocked`), proteção `BUS` (eliminou 100 % das violações DRC em `Ronda 1` e `Ronda 2`), deteção de ilhas desconexas em zonas `In1/In2` (`polys.Subset`) e guarda mútua exata `B.Cu (sinais) ↔ In2_Cu` (`ref_guard`).
  - `serigrafia.py`: margem do bordo aumentada (`1,30 mm` / limpeza a `1,25 mm`) para limpar `silk_edge_clearance`.

### Medições exatas do `auditoria.py` no estado atual (`hardware/laset_gateway.kicad_pcb`)

> **10 de 13 critérios da secção 10 já estão `[OK]`**; ligações em falta baixaram de **146 → 64**; **0 violações** de `clearance`, `shorting_items`, `courtyards_overlap`, `hole_clearance` ou `tracks_crossing`.

| Critério (`auditoria.py` secção 10) | Estado atual | Objetivo |
|---|---|---|
| `DRC críticos == 0` | **FALHA** (`1 via_dangling` — `finalizar.py` foi interrompido antes da limpeza final e de `serigrafia.py`; 0 erros de clearance/curto/courtyard/furos; `20 silk_edge_clearance` ainda por limpar com `serigrafia.py`) | 0 |
| `unconnected_items == 0` | **FALHA** (**64** em falta; era 146) | **0** |
| `HO1/LO1/HO2/LO2 ≤ 10 mm, w ≥ 0,40, ≤ 2 vias` | **OK** (`HO1 9,49`, `LO1 8,83`, `HO2 9,96`, `LO2 9,86 mm`; `w_fora_U1 ≥ 0,40 mm`; 2 vias cada) | OK |
| `C8/C10/C7/C107 ≤ 3 mm dos pinos U1` | **OK** (`max = 2,92 mm`) | ≤ 3,0 mm |
| `CSA/CSB diff ≤ 1 mm e 0 mm In2` | **OK** (`diff = 0,45 mm`, `In2 = 0,00 mm`) | OK |
| `SW1/SW2/LA/VIN em In2 == 0 mm` | **OK** (`0,00 mm`) | 0,00 mm |
| `Desacoplamento acima do limite == 0` | **OK** (`0` pinos fora do limite) | 0 |
| `ETH_TX ≥ 90 %, diff ≤ 0,5 mm, 0 vias` | **OK** (`acop = 90,2 %`, `diff = 0,13 mm`, `0/0 vias`) | OK |
| `ETH_RX ≥ 90 %, diff ≤ 0,5 mm, 0 vias` | **OK** (`acop = 90,2 %`, `diff = 0,14 mm`, `0/0 vias`) | OK |
| `CAN1/CAN2 F.Cu + RS485 sobre planos iso.` | **OK** (`fora = 0,00 mm` nos 3 barramentos) | OK |
| `REF_CLK ≤ 2 vias e 0 mm In2` | **OK** (`5,80 mm` total, `2 vias`, `0,00 mm In2`) | OK |
| `Sinais sem referência == 0` | **FALHA** (**1 rede**: `/RS485 e RS232/C1N` com `2,95 mm`) | 0 redes |
| `Vias GND potência ≥ 4` | **OK** (`Q2: 5, Q4: 5, C1: 4, C2: 7, C11: 5, C109: 8, C110: 4`) | ≥ 4 |

**Ocupação atual:** `F.Cu` 39 peças (`3796,3 mm²`, `77,5 %`, justificada pelos componentes obrigatórios no topo), `B.Cu` 178 peças (`1210,2 mm²`, `24,7 %`).

---

## 2. Como correr o pipeline (KiCad 10)

No Windows (PowerShell):
```powershell
$env:PYTHONUNBUFFERED = "1"
$PY = "C:\Program Files\KiCad\10.0\bin\python.exe"
& $PY hardware\gerador\pcb.py
& $PY hardware\gerador\pilha.py
& $PY hardware\gerador\potencia.py
& $PY hardware\gerador\criticos.py
& $PY hardware\gerador\finalizar.py
& $PY hardware\gerador\serigrafia.py
& $PY hardware\gerador\auditoria.py
```

Em Linux (com KiCad 10 do `ppa:kicad/kicad-10.0-releases`): substituir `& $PY` por `python3`.

> **Regra KiCad 10:** nunca chamar `v.GetWidth()` sem camada sobre objetos `PCB_VIA` (dispara assert no Windows). Usar sempre `t.Type() == pcbnew.PCB_VIA_T` e `t.GetWidth(pcbnew.F_Cu)`. Confirmar sempre antes de cada commit com:
> `git grep -n "GetWidth()" -- "hardware/gerador/*.py"` (só pode aparecer em `PCB_TRACK`, `GetBoundingBox()`, etc., nunca em vias).

---

## 3. O que falta fazer — passo a passo

### PASSO 4 (em curso) — Fechar de `64` para `0` ligações em falta e fazer commit

Acabámos de correr um diagnóstico flood-fill/BFS completo sobre o `hard_grid` (só peças + pistas bloqueadas de `potencia.py`/`criticos.py`) para todos os 64 pares em falta. **O problema está 100 % diagnosticado** e divide-se em 4 correções cirúrgicas:

#### 4.1 Corrigir os 4 pequenos bloqueios físicos em `hardware/gerador/criticos.py`
O flood-fill mostrou que **apenas 4 pontos** estavam realmente encurralados no `hard_grid` pós-`criticos.py`:

1. **`/Ethernet/XO` (`U4.4 (45.3, 23.0) F.Cu → C47.1 (48.6, 17.7) B.Cu`) — `reach = 1` célula em `U4.4`:**
   - `criticos.py` ligou `U4.4 → Y2.1`, fechando a saída de `U4.4`, mas deixou `C47.1` por ligar.
   - **Solução:** ligar `Y2.1 → C47.1` diretamente em `criticos.py` (`locked=True`), logo a seguir a `U4.4 → Y2.1`.
2. **`/RS485 e RS232/GNDISO_485` (`U7.14 → v_giso (61.2, 34.7) B.Cu`, `C82.2 (62.3, 36.8)`, `C83.2 (60.9, 28.0)`, `FB6.1 (65.5, 28.7)`) — `v_giso` tinha `reach = 10` e `FB6.1` tinha `reach = 300` em `B.Cu`:**
   - `RS485_A` + `T485` em `criticos.py` formam um anel em `B.Cu` à volta destes pads.
   - **Solução:** encaminhar a rede `GNDISO_485` completa (`U7.14 → v_giso → C82.2 → C83.2 → FB6.1` e `U7.11 → C82.2`) em `criticos.py` (`locked=True`) **antes** ou coordenada com `RS485_A (v_a18 → v_a13)`.
3. **`+3V3` em `v_u4_9 (42.23, 26.74)` (`reach = 135`) e bolso `Y2.4 (44.7, 30.8) / C20.2 (41.8, 31.6) / C20.1 (41.8, 33.2)`:**
   - Verificar se `v_u4_9` cai fora do cobre preenchido `+3V3` em `In2_Cu` (por proximidade à ilha `+5V` em `y ≤ 25,5` e às vias `RMII`) e deslocá-lo ~0,4 mm se necessário.
   - No bolso entre `U3` e `Y2`, `Y2.4`/`C20.2` (`GND`) tinham 26 posições livres de via e `C20.1` (`+3V3`) tinha 14 posições livres de via, mas `fanout_planos(max_r=1.10)` não as alcançou antes de a `Ronda 1` ocupar o espaço. Colocar 1 via `GND` e 1 via `+3V3` nesse bolso em `criticos.py` (ou aumentar o pré-fanout para `max_r=1.65`).
4. **Alimentação `+5V` entre `U1.20` e as duas ilhas `+5V` em `In2_Cu`:**
   - `pcb.py` define **duas zonas `+5V` desconexas** em `In2_Cu`: norte `(35.5, 2.0, 42.5, 25.5)` e sul `(15.0, 46.5, 51.7, 51.8)`.
   - Encaminhar em `criticos.py` (ou `potencia.py`) com `locked=True`:
     - `U1.20 (31.3, 18.7) → ilha +5V norte` (p.ex. `C13.1` ou uma via dentro de `x ∈ [36, 42], y ∈ [2, 25]`);
     - uma pista `+5V` (`w = 0,25–0,35 mm`) a unir a ilha `+5V` norte (`U2.2` / via a sul de `U2`) à ilha `+5V` sul (`U11.5`/`U14.1` / via em `y ≈ 47–48`).

#### 4.2 Destrancar a autoestrada `In2_Cu` em `hardware/gerador/finalizar.py`
- **Bug identificado em `_make_in2_protect_fn` (`finalizar.py` linhas ~695–700):** estava a pintar `-2` em `In2_Cu` à volta das fronteiras das duas ilhas `+5V` (`(15.0, 46.5, 51.7, 51.8)` e `(35.5, 2.0, 42.5, 25.5)`). Isso, somado ao `hard_ref_guard` dos 8 sinais `RMII` em `y = 25..40`, criava uma **parede vertical de norte a sul em `In2_Cu`**, bloqueando sinais longos oeste↔este (`SWCLK`, `SWDIO`, `RS485_TX/RX/DE`, `PWM1`, `PG_5V`).
- **Porque pode ser removido em segurança:** uma pista em `In2_Cu` tem plano de referência em **`In1_Cu` (`GND` sólido e contínuo)**, não em `In2_Cu`! Logo pode cruzar a fronteira `+3V3`/`+5V` em `In2_Cu` com **0 mm de perda de referência**. O `ZONE_FILLER` recorta `0,25 mm` normalmente e o novo `pares_em_falta` (com `polys.Subset`) já deteta automaticamente se algum plano ficar partido em ilhas.
- Verificar também o único sinal que acusou perda de referência (`/RS485 e RS232/C1N`: `2,95 mm` em `B.Cu`): confirmar onde atravessa fenda em `In2_Cu` (provavelmente borda de zona `+5V` ou ilha) e encaminhá-lo por `F.Cu` ou dentro da zona `+3V3`.

#### 4.3 Acelerar `_astar_core` (`router.py`) e tornar o Rip-Up monotónico (`finalizar.py`)
- **Descoberta do BFS completo:** **TODOS** os sinais longos (`RS485_TX`, `RS485_RX`, `RS485_DE`, `SWCLK`, `SWDIO`, `PWM1`, `PG_5V`, `+5V`) deram `BFS_CONNECTED = True` e `A*_300k = True` no `hard_grid`! Eles falhavam no `finalizar.py` porque:
  1. `_astar_core` em Python puro usa `dict` de tuplos `(li, x, y)` + indexação booleana NumPy por célula (~15k nós/s), forçando `max_nodes = 40k..90k` (que se esgota a contornar `U3`/`RMII`). **Aceleração simples em Python puro (5–10×):** pré-converter `obs.tobytes()` / `via_ok.tobytes()`, usar arrays planos 1D indexados por `idx = (li * bh + y) * bw + x` (`best = [INF] * N`, `prev = [-1] * N`) e distância octile sem `math.hypot`. Com isto, `max_nodes = 250_000` corre em ~1–2 s por sinal!
  2. `_ciclo_ripup` derrubava até 6 redes por par (chegou a apagar 870–1041 segmentos numa iteração), pelo que oscilava entre 71 e 66 ligações sem convergir. **Substituir por *Transactional Micro-Ripup*:** para cada par em falta, limitar a `max_nets=2` (depois `3`), guardar os segmentos/vias das vítimas antes de os apagar, tentar re-encaminhar imediatamente as vítimas em memória, e **fazer rollback instantâneo** se o número líquido de ligações em falta não diminuir (ou empatar com swap controlado). Assim `unconnected_items` desce estritamente até **0**!

#### 4.4 Verificação e commit do Passo 4
- Correr o pipeline completo **de raiz**: `pcb.py → pilha.py → potencia.py → criticos.py → finalizar.py → serigrafia.py → auditoria.py`.
- Confirmar **13/13 `[OK]`** em `auditoria.py`, **`unconnected_items == 0`**, **`silk_edge_clearance == 0`**, **`DRC críticos == 0`**, **`Sinais sem referência == 0`**, e 0 `GetWidth()` sobre vias.
- Commit dedicado do Passo 4 (sem atribuição a IA):
  `git -c user.name="Francisco Liquito" -c user.email="francisco.liqui@gmail.com" commit -m "Passo 4: encaminhamento completo (0 ligações em falta e DRC limpo)"`

---

### PASSO 5 — Verificar e corrigir C7, R10 e J1 (esquema, BOM e placa) + commit

Já fizemos toda a pesquisa técnica em datasheets e bibliotecas do KiCad 10; falta aplicar, regenerar e revalidar:

1. **C7 (`VCC` do LM5177):**
   - Na datasheet do LM5177 (`SNVSBU4F`, secção de `VCC`/`BIAS`), a capacidade efetiva mínima exigida no pino `VCC` é **10 µF** (TI usa tipicamente 22–47 µF nominais em designs de referência/EVM devido à perda por polarização DC de condensadores cerâmicos).
   - O valor atual `47 uF 10 V X5R (VCC)` em 1206 dá ~18 µF efetivos a 5 V (cumpre com folga sem sobrecarregar o regulador interno no arranque).
   - **Ação:** atualizar o comentário no cabeçalho de `hardware/gerador/folha_alimentacao.py` citando explicitamente a secção `VCC`/`BIAS` da `SNVSBU4F` (mínimo efetivo 10 µF, efeito de DC bias e arranque do LDO interno).
2. **R10 (`10 mΩ` sensor de corrente `R_CS`):**
   - **Descoberta confirmada (Vishay Dale):** a série `WSL1206` padrão é de **0,25 W** (a versão `WSL1206...18` é 0,5 W e a **`WSLP1206`** é **1,0 W**).
   - **Cálculo no pior caso boost** (`V_in = 4,5 V`, `V_out = 5 V`, `I_out = 1,3 A`, rendimento 90 %):
     - $I_{\mathrm{in}} \approx \frac{5 \times 1,3}{4,5 \times 0,9} = 1,60\text{ A}$, $D \approx 0,19$, $\Delta I_L = \frac{4,5 \times 0,19}{18\,\mu\text{H} \times 400\text{ kHz}} \approx 0,12\text{ A}$, $I_{\mathrm{pk}} \approx 1,66\text{ A}$, $P_{\mathrm{nom}} \approx 1,61^2 \times 0,010 = 0,026\text{ W}$.
     - Porém, no **limite de corrente do LM5177** ($I_{\mathrm{lim}} = 50\text{ mV} / 10\text{ m}\Omega = 5\text{ A}$), a dissipação é $5^2 \times 0,010 = \mathbf{0,25\text{ W}}$ — **100 % da potência nominal da `WSL1206` padrão (sem margem!)**.
   - **Ação:**
     - Trocar `R10` em `folha_alimentacao.py` para `10 mOhm 1 W (R_CS, WSLP1206R0100FEA)` (margem 4× mesmo a 5 A contínuos) e documentar o cálculo no cabeçalho.
     - **Corrigir `hardware/gerador/bom.py` e `hardware/bom/precos.csv`:** atualmente `bom.py` mapeava `R10` (1206) para a chave genérica `R 1206` (`Yageo RC1206` a `0,03 €`!). Criar chave dedicada `R 1206 shunt` → `Vishay;WSLP1206R0100FEA (10 mOhm 1 W)` com preço atualizado (consultar DigiKey/Mouser ou estimativa ~0,55 €) e verificar `hardware/bom/lcsc.csv`.
3. **J1 (`Molex Micro-Fit 3.0` entrada 5–60 V):**
   - **Descoberta confirmada nos `.kicad_mod` do KiCad 10:**
     - `Molex_Micro-Fit_3.0_43650-0210_1x02-1MP_P3.00mm_Horizontal` tem **2 pinos `MP` em furo passante (`thru_hole`, broca 2,41 mm — clipes metálicos press-fit)**!
     - **`Molex_Micro-Fit_3.0_43650-0212_1x02-1MP_P3.00mm_Horizontal`** (`0436500212`) é a variante **100 % SMD com patilhas soldadas à superfície (`solder tabs`, `pad MP smd rect 3,43 × 1,65 mm` a `x = ±5,385 mm`)**!
   - **Ação:**
     - Atualizar `MOLEX_2P_SMD` em `hardware/gerador/comum.py` para `Connector_Molex:Molex_Micro-Fit_3.0_43650-0212_1x02-1MP_P3.00mm_Horizontal`.
     - Atualizar referência e preço em `hardware/bom/precos.csv` (`0436500212`), `hardware/README.md`, `docs/revisao_final.md` e `Projecto.tex`.
     - **Atenção na PCB (`pcb.py`):** as patilhas SMD do `43650-0212` são mais largas (`±7,10 mm` vs `±5,00 mm` no `0210`) — confirmar que não colidem com o furo M3 `H1` em `(4, 4)` nem com `F1`; se preciso deslocar `J1` +2 mm para a direita em `ANCORAS`.
4. **Regenerar tudo e validar:**
   - `python3 hardware/gerador/gerar.py`
   - `python3 hardware/gerador/verificar.py`
   - `python3 hardware/gerador/bom.py`
   - `python3 firmware/testes/pinos.py`
   - `kicad-cli sch erc --format report --severity-error hardware/laset_gateway.kicad_sch` (só o erro aceite dos `VCAP`)
   - Pipeline completo da PCB de raiz (`pcb.py → ... → auditoria.py`) até **13/13 `[OK]`** e **0 ligações em falta**.
   - Commit dedicado do Passo 5.

---

### PASSO 6 — Documentação, relatório LaTeX, Anexo A e testes finais + commit

1. **Atualizar documentação com valores reais pós-Passo 5:**
   - Corrigir todas as tabelas "antes vs depois" segundo `docs/auditoria_pcb.md` (100 × 100 mm, 0 ligações em falta, HO1 52 mm / LO1 24 mm / HO2-LO2 ≈ 17 mm, CSA 22 / CSB 15 mm, REF_CLK ≈ 67 mm e 4 vias, SW1 10 / LA 30 / VIN 30 mm em In2, 28 pinos de alimentação fora do objetivo — nunca "100 × 90 mm" nem "HO1 64–70 mm").
   - Atualizar:
     - `README.md` (remover "a refazer a 70 × 70 mm", atualizar referência de KiCad 9 → KiCad 10).
     - `hardware/README.md` (secção "Abrir o projeto" → **KiCad 10**, tabela `auditoria.py` final com **0 ligações em falta**, atualizar J1/R10/C7 e áreas por lado). Confirmar `.github/workflows/ci.yml` (já está com `ppa:kicad/kicad-10.0-releases`).
     - `docs/revisao_final.md` (remover "restam 146 ligações por fechar", atualizar totais da BOM e estado final).
     - `template_laset/Capitulos/Projecto.tex` (Secção 5.2 BOM/preços atualizados após R10 e J1; Secção 5.3 estado final da PCB com 0 ligações em falta e tabela/valores medidos).
2. **Exportar PDFs para o Anexo A:**
   - Esquema: `kicad-cli sch export pdf -o hardware/laset_gateway.pdf hardware/laset_gateway.kicad_sch`
   - Placa (`hardware/laset_gateway_pcb.pdf`, 4 camadas + `F.SilkS`/`B.SilkS` + `Edge.Cuts`, usado pela Figura 5.2 e pelo `AnexoA.tex`). Ver como foi gerado no commit `11468f0` (`git show 11468f0 --stat` ou script de exportação).
3. **Compilar o relatório LaTeX:**
   ```sh
   cd template_laset
   latexmk -pdf -outdir=build -interaction=nonstopmode -halt-on-error -file-line-error Modelo_LaSET.tex
   ```
   - Confirmar **0 erros**, **0 referências/citações indefinidas** no `.log`, e registar o número final de páginas de `template_laset/build/Modelo_LaSET.pdf` (remover eventuais auxiliares fora de `build/`).
4. **Correr todos os testes e compilações locais:**
   - `python3 hardware/gerador/verificar.py`
   - `python3 firmware/testes/pinos.py`
   - `python3 firmware/ferramentas/laset_pc.py autoteste`
   - `kicad-cli sch erc --format report --severity-error hardware/laset_gateway.kicad_sch`
   - `kicad-cli pcb drc --schematic-parity --format report hardware/laset_gateway.kicad_pcb`
   - `git grep -n "GetWidth()" -- "hardware/gerador/*.py"`
   - Testes PC C/C++ em `firmware/testes` (`cmake -B build && cmake --build build && ./build/teste_modulos && ./build/teste_robustez`)
   - Compilação do firmware para `PLACA=NUCLEO` e `PLACA=LASET` (`cmake` + `arm-none-eabi-gcc`, 0 avisos). *(Nota: no Windows do Francisco não estavam instalados `cmake` nem `arm-none-eabi-gcc`; correr em Linux/WSL ou após instalar.)*
5. **Commit dedicado do Passo 6** (sem `.vscode/settings.json`, `KiCad/` ou ficheiros `.lck`).
6. **Pontos a levar ao docente (secção 4 do prompt):**
   - RJ45 `HR911105A` em furo passante (única exceção THT por robustez mecânica e disponibilidade);
   - Dois furos M3 em diagonal (`H1`, `H2`) em vez de quatro (os outros dois cantos ficam ocupados por `J3` e `J7`);
   - Conectores SMD escolhidos (`Molex Micro-Fit 3.0 0436500212` em J1, `JST-PH SMD` em J4–J11, barra SMD 1×6 em J2, pontes de solda em JP1–JP6).
