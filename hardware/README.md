# Hardware do gateway LASET

Projeto KiCad do gateway multiprotocolo. O esquema é **gerado por código** a partir de
`gerador/`: cada folha é um ficheiro Python com os componentes, os valores e a rede de
cada pino. Assim cada alteração fica revista em PR, como o relatório.

## Abrir o projeto (esquema e placa)

1. Abrir `laset_gateway.kicad_pro` no KiCad (8 ou 9). Se perguntar se quer atualizar o
   formato dos ficheiros, aceitar: o gerador escreve no formato do KiCad 6/7.
2. No editor de esquemas, a folha raiz mostra uma caixa por folha. Duplo clique entra
   na folha.
3. As ligações são feitas por **etiquetas** (texto junto a cada pino) e por símbolos de
   alimentação (GND, +5V, +3V3). Dois pinos com a mesma etiqueta estão ligados.
   Etiquetas com forma de seta são globais e ligam entre folhas.

## Verificar

1. `python3 -I gerador/verificar.py` (precisa do `kicad-cli`): exporta a netlist e falha se
   houver redes com um só pino ou sinais globais que não saem da folha onde nascem.
   Apanha etiquetas mal escritas e pinos esquecidos.
2. No KiCad: `Inspecionar > Verificador de regras elétricas > Executar ERC`. Os pinos sem
   ligação devem ser só os marcados com cruz (NC do LM5177, HO1_LL/HO2_LL, GPIO livres do
   MCU, LEDs do RJ45, sinais auxiliares dos transceivers). Qualquer outro erro deve ser
   reportado. O ERC não corre na linha de comandos do KiCad 7; no 8 ou 9:
   `kicad-cli sch erc laset_gateway.kicad_sch`.

## Regenerar depois de mudar o código

```sh
cd hardware/gerador
python3 -I gerar.py
python3 -I verificar.py
kicad-cli sch export pdf -o ../laset_gateway.pdf ../laset_gateway.kicad_sch
```

O Anexo A do relatório lê este PDF diretamente; basta recompilar o relatório.

O `gerar.py` recusa referências repetidas entre folhas. Não editar à mão os
`.kicad_sch` gerados: as alterações perdem-se na próxima geração. Arrumar a posição dos
componentes na interface é seguro só depois de congelarmos o gerador (fase de layout).

## Placa de circuito impresso (`laset_gateway.kicad_pcb`)

A placa foi refeita a **70,00 × 70,00 mm** (4 camadas `JLC04161H-7628`, 1,6 mm), com **componentes SMD nos dois lados** (`F.Cu` e `B.Cu`), mantendo o RJ45 com magnéticos integrados (`HR911105A`) em furo passante como única exceção justificada (os equivalentes SMD têm menor resistência mecânica ao esforço do cabo e custo muito superior; a confirmar com o docente).

### Plano de disposição e áreas por lado

![Plano de disposição 70 × 70 mm](plano_70x70.svg)

| Lado | Peças (sem fiduciais) | Área de courtyards | Ocupação (de 4900 mm²) | Conteúdo principal |
|---|---:|---:|---:|---|
| `F.Cu` (cima) | 49 | 3847,8 mm² | 78,5 % | Conectores (`J1–J11`), `U1–U7`, `U14`, `L1`, `L2`, `Q1–Q4`, `C3`, `C14`, `D1`, `D2`, `F1`, cristais `Y1`/`Y2`, 2 furos M3 em diagonal (`H1`, `H2`) |
| `B.Cu` (baixo) | 168 | 1158,7 mm² | 23,6 % | Desacoplamento sob os CIs, passivos SMD ≤ 2 mm (`C1/C2`, `C7/C8/C10/C107/C108`, `C11/C109–C111`), `U8–U13`, jumpers de solda `JP1–JP6` |
| **Total** | **217** (+ 6 fiduciais) | **5006,5 mm²** | — | Nada em `B.Cu` sob `L1`, `J3` nem zonas de comutação |

- **Furos de fixação:** dois furos M3 em diagonal (`H1` em `(4, 4)` mm e `H2` em `(66, 66)` mm, 87,7 mm entre centros), libertando o canto superior direito para o `J3` (RJ45) e o canto inferior esquerdo para o `J7` (RS232).
- **Fiduciais:** 3 por lado (`FID1–FID3` em `F.Cu`, `FID4–FID6` em `B.Cu`, `board-only`, fora da BOM).
- **Empilhamento e impedância (`JLC04161H-7628`):** cobre exterior 35 µm (1 oz), pré-impregnado 7628 de 0,2104 mm ($\varepsilon_r = 4,4$), núcleo 1,065 mm ($\varepsilon_r = 4,43$), interior 15,2 µm (0,5 oz). Par diferencial Ethernet de **100 Ω** em microstrip (`F.Cu` sobre `In1` GND): **largura 0,22 mm, espaçamento 0,18 mm**.
- **Lados isolados:** `CAN1` e `CAN2` no bordo inferior, `RS485` e `PWM` no bordo direito, separados do lado lógico por faixas de 6,8 mm sem cobre em todas as camadas e separados entre si por ≥ 3,0 mm. Sob cada lado isolado, **tanto `In1` como `In2`** têm a massa isolada respetiva (referência para `F.Cu` e `B.Cu`).

### Conectores e jumpers SMD (decisões)

| Ref. | Função | Componente SMD escolhido | Notas |
|---|---|---|---|
| `J1` | Entrada 5–60 V | Molex Micro-Fit 3.0 `0436500210` (2 vias, passo 3,0 mm) | 8,5 A, 600 V AC/DC, SMD com patilhas mecânicas (`MP` em NC) |
| `J2` | SWD (CN4 NUCLEO) | Barra 1×6 SMD 2,54 mm (`PinHeader_1x06_P2.54mm_Vertical_SMD`) | Mantém ordem 1 VDD, 2 SWCLK, 3 GND, 4 SWDIO, 5 NRST, 6 SWO |
| `J3` | Ethernet 10/100 | HanRun `HR911105A` (furo passante — **exceção**) | Magnéticos + LED integrados; manter THT por robustez mecânica e disponibilidade (confirmar com docente) |
| `J4`, `J5` | CAN FD 1 e 2 | JST-PH SMD 3 vias (`B3B-PH-SM4-TB`) | 1 CANH, 2 CANL, 3 GND isolada |
| `J6` | RS485 | JST-PH SMD 3 vias (`B3B-PH-SM4-TB`) | 1 A, 2 B, 3 GND isolada |
| `J7` | RS232 | JST-PH SMD 4 vias (`B4B-PH-SM4-TB`) | 1 TX (→ DE-9 pino 2), 2 RX (→ DE-9 pino 3), 3 GND (→ DE-9 pino 5), 4 reserva (NC) |
| `J8`, `J9` | I2C 1 e 2 | JST-PH SMD 4 vias (`B4B-PH-SM4-TB`) | 1 VPU, 2 SDA, 3 SCL, 4 GND |
| `J10` | GPS | JST-PH SMD 5 vias (`B5B-PH-SM4-TB`) | 1 +3V3, 2 GND, 3 TXD, 4 RXD, 5 PPS |
| `J11` | PWM isolado | JST-PH SMD 6 vias (`B6B-PH-SM4-TB`) | 1–3 PWM1–3, 4 FALHA, 5 VISO, 6 GND isolada |
| `JP1–JP3`, `JP6` | Terminações e BOOT0 | Pontes de solda SMD 2 pads (`SolderJumper-2_P1.3mm_Open`) | Abertas de origem; altura 0 mm |
| `JP4`, `JP5` | Seleção VPU I2C | Pontes de solda SMD 3 pads (`SolderJumper-3_P1.3mm_Bridged12`) | 1–2 fechado (3,3 V) de origem; cortar e soldar 2–3 para 5 V |

### Pipeline de geração (70 × 70 mm)

```sh
cd hardware/gerador
python3 pcb.py         # placa 70x70, disposição 2 lados, planos, regras e plano_70x70.svg
python3 pilha.py       # empilhamento JLC04161H-7628
python3 potencia.py    # andar de potência LM5177 + TPS62162 (0 mm em In2)
python3 criticos.py    # pares Ethernet 100 Ohm, REF_CLK, cristais Y1/Y2, CAN/RS485, SWD
python3 finalizar.py   # fanout para planos, encaminhamento A* geral, limpeza DRC e costura
python3 serigrafia.py  # F.SilkS + B.SilkS, nomes dos conectores e marca pino 1
python3 auditoria.py   # verificação completa da secção 6
```

### Auditoria (`auditoria.py`): antes (100 × 100 mm) vs depois (70 × 70 mm)

| Medida | Placa 100 × 100 (30/11) | Placa 70 × 70 (atual) | Objetivo |
|---|---|---|---|
| Dimensões / lados | 100 × 100 mm, só F.Cu | **70,00 × 70,00 mm, F.Cu + B.Cu** | 70 × 70 mm, 2 lados, SMD |
| DRC (`clearance`, curtos, courtyards, furos) | 0 | **0** | 0 |
| Ligações em falta (`unconnected_items`) | 0 (após fecho manual) | 146 (em curso; 353 fechadas por script) | 0 |
| `HO1` (comando buck alto) | 52 mm (49 em B.Cu) | **6,25 mm, 0 vias** | ≤ 10 mm, ≤ 2 vias |
| `SW1 / SW2 / LA / VIN` em `In2` | 70 mm (SW1 10, LA 30, VIN 30) | **0,00 mm** | 0 mm |
| Desacoplamento dos CIs (pinos fora de spec) | > 10 pinos (VCAP 9 mm, VDD 8–17 mm, VIN 31 mm) | **0 pinos fora de spec** (todos ≤ 2 mm; U1 ≤ 3 mm) | 0 pinos fora de spec |
| `ETH_REF_CLK` (50 MHz) | 67 mm, 4 vias, sem série | **7,31 mm total** (5,97 + 1,34 mm com `R94` 33 Ω), 1 via | curto, com série, ≤ 2 vias |
| Vias de massa de potência (`Q2, Q4, C1, C2, C11, C109, C110`) | 1–3 vias | **Q2: 5, Q4: 8, C2: 7, C11: 11, C109: 8, C110: 11**, C1: 3 | ≥ 4 vias |
| Planos nos lados isolados | só `In1` (`In2` vazia) | **`In1` e `In2` com massa isolada** | `In1` e `In2` |

> **Nota sobre a placa antiga (100 × 100 mm):** o histórico de scripts (`pf.py`, `encaminhar.py`, `melhorar.py`, `interior.py`) mantém-se em `hardware/gerador/` como referência. A secção seguinte documenta a arquitetura elétrica de cada folha do esquema.
máscara de solda, 0,13 mm chegam até 100 V (IPC-2221B, B4). O `interior.py` usa o mesmo
afastamento na grelha.

O `interior.py` usa a camada In2 (plano de 3,3 V) para sinais lentos: cada pista em In2
recorta o plano. Não podem ir para In2 as classes HV e P5V (nós de comutação e potência), a
classe ETH (pares) nem o REF_CLK, a não ser por exceção explícita. As vias de saída são de
0,5/0,2 mm (anel de 0,15 mm) com pelo menos 0,8 mm entre centros. Estão em In2: GPS_TX
(35 mm), GPS_RX (27 mm), CAN1_TX (27 mm), I2C_OE (19 mm), RS485_TX (7 mm) e RBIAS (4 mm),
todos lentos (UART, CAN a 1 Mbit/s no máximo, níveis estáticos). Com a pilha JLC04161H-7628
(`pilha.py`), In2 fica a 0,21 mm de B.Cu e a 1,07 mm de In1: a referência destas pistas é o
plano de 3,3 V à volta e o cobre de B.Cu, não o plano de massa.

Vias e pads (`vias_pad.py`, 26/11): uma via não tapada dentro de um pad, ou encostada a ele,
puxa a solda para o furo e a junta fica fraca. Os encaminhadores deixaram 90 assim; 78 foram
mudadas para o sítio livre mais perto (fora do pad, 0,1 mm de folga) com uma pista curta, 7
delas com 0,5/0,2 mm para caber. Ficam 11 sem lugar, mesmo com pistas em L e 5 mm de busca
(`EM_L=1 REDUZIR=1`): VCC do LM5177, os VISOOUT e o RS485 do lado isolado do U7, CANH1 no D4,
VDDCR no C44, PWM_FALHA no R86 e o +3V3 do U6. Na encomenda, pedir vias cheias e tapadas
("Epoxy Filled & Capped"), que resolve estas 11 sem mexer na placa. Uma via perto de um pad
sem lhe tocar fica tapada pela máscara (é o normal no KiCad) e não conta. As vias dos pads
térmicos (Q1 a Q4) ficam, como é normal.

Desacoplamento em B.Cu (`baixo.py`, 26/11): os condensadores que estavam longe do pino
passaram para a face de baixo, por baixo dele, com uma via de 0,6/0,3 mm ao pino e outra ao
plano de massa: C34 e C35 (VCAP do STM32) de 8,3 e 7,2 mm para 1,5 e 1,0 mm; C61, C62 e C63
(U5) de 6,7, 9,2 e 11,5 mm para 2,5, 1,5 e 1,0 mm. São as únicas 5 peças em B.Cu, o que
obriga à montagem Standard da JLCPCB (duas faces).

O `serigrafia.py` corre uma vez, no fim: põe cada referência (1,0 mm de altura e 0,15 mm de
traço, o que a JLCPCB recomenda) no sítio livre mais perto da peça, sem tocar em pads,
noutras linhas nem no bordo, e esconde as que não cabem (36 na placa atual, passivos em zonas
apertadas). Acrescenta o nome de cada conector
(VIN, ETH, SWD, RS232, I2C1, I2C2, GPS, CAN1, CAN2, RS485, PWM) e desloca o bloco de texto
LASET se tocar em alguma peça. Recusa correr numa placa que já tenha os nomes.

Visualização 3D: `python3 vista3d.py` gera as texturas das duas faces e a lista de
componentes para `3d/index.html` (three.js; abre-se com `python3 -m http.server` na pasta
`3d`). Os footprints têm os modelos 3D do KiCad (o do LM5177 usa o do TSSOP-38), por isso
no KiCad basta `Ver > Visualizador 3D` (Alt+3); se o KiCad 9 não encontrar os modelos,
`Ferramentas > Atualizar footprints a partir da biblioteca` corrige o caminho.

Freerouting (testado em 25/11 na placa anterior, versão 1.9.0 sem janela e 2.1.0, Java 21): não fecha
nenhuma das 16. Com as pistas atuais fixas só acrescenta cobre redundante; a refazer todo o
encaminhamento de sinal (cobre de `pcb.py` e `fanout.py` fixo) volta às mesmas 16; com o
afastamento da classe HV reduzido a 0,15 mm chega a 14, mas com 13 violações de 0,6 mm
fora do LM5177, e depois de limpas ficam 19. O `encaminhar.py` com `JANELA=25` e o
`melhorar.py` com `LIMITE=4000000` também não baixam das 16. O RXP nem tem caminho com
só o cobre de base: as vias de fanout à volta do LAN8742A fecham a saída.

Variáveis do `pf.py`: `ITERACOES`, `HIST` (custo de histórico por conflito) e `CRESCE`
(fator de subida do custo de ocupação por iteração). Mover o STM32 2 mm para baixo e
alargar os corredores do LM5177 foi experimentado e deu 19 ligações em falta, pior que a
disposição atual.

O `pf.py` (PathFinder) encaminha todas as ligações ao mesmo tempo: o cobre das outras
redes não bloqueia, custa, e o custo das zonas disputadas sobe a cada iteração até as
redes se afastarem. Foi o que mais reduziu as ligações em falta.

O `encaminhar.py` demora 10 a 20 minutos. Encaminha primeiro as redes críticas (Ethernet,
comando dos MOSFET, CAN), das mais longas para as mais curtas, e depois o resto. Procura cada ligação em falta numa grelha de
0,1 mm nas duas camadas exteriores, com afastamentos pela classe de cada rede, sem
passar pelas zonas de potência nem pela faixa de isolamento, e retira as rotas que o
DRC do KiCad acusar. Variáveis opcionais: `JANELA` (mm à volta das pontas), `LIMITE`
(nós por procura) e `RONDAS`.

Precisam do módulo `pcbnew` (vem com o KiCad; no Windows correr com o Python do KiCad,
"KiCad Command Prompt"). **Só se correm enquanto a placa não tiver pistas desenhadas à
mão**: refazem o ficheiro. A partir do momento em que se começa a encaminhar no KiCad,
as alterações ao esquema passam para a placa com `Ferramentas > Atualizar PCB a partir
do esquema` (F8); os símbolos têm UUIDs fixos, por isso o F8 reconhece todas as peças.

| Item | Valor |
|---|---|
| Dimensões | 100 × 100 mm (escalão mais barato da JLCPCB), furos M3 nos cantos |
| Camadas | F.Cu sinal, In1 `GND`, In2 `PWR` (3,3 V, com zonas de 5 V), B.Cu sinal; 1,6 mm |
| Regras mínimas | pista 0,15 mm, afastamento 0,15 mm, via 0,5/0,2 mm (as vias térmicas dos footprints são de 0,2 a 0,25 mm), cobre ao bordo 0,5 mm |
| Classes | `HV` (VIN e nós de comutação): pista 1,5 mm, afastamento 0,6 mm (IPC-2221B, 60 V); `P5V`: 1,0 mm; `BUS` (CAN e RS485): 0,4 mm; `ETH`: 0,25 mm |
| Regras próprias (`.kicad_dru`) | dentro do LM5177, dos MOSFET, dos díodos e do conector de entrada vale o passo do fabricante em vez dos 0,6 mm |

Disposição (Figura 5.2 do relatório):

- Conectores nos bordos: entrada (J1) e RJ45 (J3) em cima, DE-9 (J7) à esquerda, I2C e
  GPS (J8 a J10) à direita, CAN FD (J4, J5), RS485 (J6) e PWM (J11) em baixo.
- Fonte em cima, à esquerda do RJ45. Desde 25/11 (revisão independente) o andar de potência
  está espelhado para cada perna ficar do lado dos seus pinos no LM5177: a entrada (J1) está
  em cima ao centro e a corrente corre da direita para a esquerda, J1 → F1 → D1 → D2 →
  C1 a C3 e C108 → perna buck Q1/Q2 (à esquerda do LM5177, junto a HO1, LO1, HB1 e SW1) →
  R10 → L1 → perna boost Q3/Q4 (à direita, junto a HO2, LO2, HB2 e SW2) → C11, C109, C110
  → R13 → +5 V. Os bootstrap C8 e C10 e o VCC (C7) estão junto aos pinos. O TPS62162 (U2,
  L2) subiu para a esquerda, alimentado pelo plano de 5 V em In2.
- Desacoplamento: cada condensador fica junto ao circuito integrado a que pertence no
  esquema (o mais próximo na folha), e é colocado logo a seguir a esse CI, antes dos outros
  passivos.
- Isolamento: faixa de 6,8 mm sem cobre (todas as camadas, área `isolamento`) por baixo
  dos quatro isoladores, com o lado lógico em cima; os quatro lados isolados estão
  separados por 2,5 mm e cada um tem a sua massa em In1.
- Blindagem do RJ45: zona `CHASSIS` em In1 e In2 a 2 mm da massa; liga à massa só por
  C50 (1 nF 2 kV) e R38 (1 MΩ).
- As peças principais têm posição fixa (`ANCORAS` em `pcb.py`); os passivos são postos
  automaticamente o mais perto possível do pino a que ligam (o desacoplamento junto ao
  pino de alimentação do circuito integrado), sem sobreposição e no seu domínio.

Estado (26/11): 212 componentes colocados (5 em B.Cu), andar de potência espelhado e ligado por
zonas em F.Cu, encaminhamento completo, serigrafia arrumada, DRC sem violações de cobre, de
courtyard nem de serigrafia, pilha JLC04161H-7628 definida. Comprimentos no andar de potência:
HO1 19 mm (era 52), LO1 17, HO2 22, LO2 19, HB1 6, HB2 10. Vias: 357 de 0,6/0,3 mm e 97 de
0,5/0,2 mm; nenhum par de furos de redes diferentes a menos de 0,5 mm (regra da JLCPCB). Os
pads expostos do LM5177 e do LAN8742A, o pino 3 do J2 e o pino 1 do JP6 ligam aos planos sem
alívio térmico. Falta:

1. Rever o encaminhamento, que foi todo feito por programa: comando das portas dos MOSFET e
   o seu retorno, CSA/CSB, os pares Ethernet (TXP e TXN têm vias), REF_CLK (40 mm, 4 vias)
   e as 8 vias que ainda tocam em pads (U7: 5, U5.19, U6.19, D4.1; a lista sai de
   `LISTAR=1 python3 gerador/vias_pad.py`). O DRC avisa (regra "Via fora dos pads SMD")
   e os encaminhadores já não põem vias novas em pads. Para as tirar é preciso afastar à
   mão as peças à volta do U7 (C82 a C85, D6, R45).
2. Na encomenda: pilha JLC04161H-7628, vias "Epoxy Filled & Capped" e montagem Standard
   (duas faces; as 5 peças de baixo). O footprint do LM5177
   confere com o desenho DCP0038 da TI (pads 1,475 × 0,3 mm a ±2,86 mm contra 1,5 × 0,3 a
   ±2,9; pad exposto 2,9 × 4,7 mm igual); a pasta no pad exposto cobre 64 % e passa por cima
   de 4 das 6 vias térmicas, que a TI pede cheias, tapadas ou com a pasta afastada.
3. Correr o DRC no KiCad (`Inspecionar > Verificador de regras de desenho`) e gerar os
   ficheiros de fabrico com `python3 -I gerador/fabrico.py`: escreve em `hardware/fabrico/`
   o zip dos Gerbers e da furação para a JLCPCB e as posições para a montagem (CPL, origem
   no canto inferior esquerdo); `python3 -I gerador/jlcpcb.py` escreve lá a lista de material
   com os códigos LCSC (tabela em `bom/lcsc.csv`). Os ficheiros ficam no repositório e têm
   de ser gerados de novo sempre que a placa muda. Os passos da encomenda estão em
   `fabrico/ENCOMENDA.md`; os do primeiro arranque da placa, em `ARRANQUE.md`. Na montagem da JLCPCB, confirmar a
   rotação de cada peça polarizada na pré-visualização: as bibliotecas do KiCad e da JLCPCB
   nem sempre usam a mesma orientação de referência.

### Ligações em falta

Nenhuma: o DRC dá 0 ligações em falta e 0 violações de cobre. Os ficheiros de fabrico
saem com `python3 -I gerador/fabrico.py`.

## Bibliotecas do projeto

- `lib/laset.kicad_sym`: LM5177 e ADuM6401 (não existem nas bibliotecas do KiCad).
- `lib/laset.pretty`: footprint HTSSOP-38 do LM5177 com pad exposto de 2,90 × 4,70 mm
  (abertura do stencil do exemplo da TI) e vias térmicas. **Confirmar com o desenho DCP0038
  antes do fabrico.**

## Folha 1: Alimentação (`alimentacao.kicad_sch`)

Percurso: J1 (entrada 5 a 60 V) → F1 (fusível 3 A, 125 V DC) → D1 (TVS) → D2 (Schottky contra
inversão) → **U1 LM5177** (buck-boost, 5 V) → **U2 TPS62162** (3,3 V).

| Bloco | Componentes | Como se chegou ao valor |
|---|---|---|
| UVLO | R1 41,2k, R2 20,5k | Eq. 1: 1,25 V × (1 + 41,2/20,5) + 41,2k × 5 µA = 3,97 V no pino VIN (máx. 4,10 V); com a queda do D2 arranca com cerca de 4,8 V à entrada. Desliga a 3,61 V. O valor antigo (53,6k) dava 4,79 V no pino porque a corrente de histerese se soma ao arranque, e a placa não arrancava a 5 V |
| Tensão de saída | R7 40,2k, R8 10k | 1,0 V × (1 + 40,2/10) = 5,02 V |
| Frequência | R5 75k | 400 kHz (Eq. 17 e Tabela 8-3; o texto do exemplo da TI diz 78,7k, que é gralha) |
| Sensor de corrente | R10 10 mΩ, R11/R12 10 Ω, C9 180 pF | Limite 50 mV / 10 mΩ = 5 A típico (3,85 A mínimo) |
| Rampa | R4 90,9k | L / R_CS × 50×10⁶ = 18 µH / 10 mΩ × 50×10⁶ = 90k |
| Bobina | L1 SRP1245A-180M, 18 µH, Isat 11 A, 45 mΩ | Ondulação ≈ 0,63 A no pior caso (60 V → 5 V). Tem footprint na biblioteca do KiCad; o SRP1265A de 15 µH não tem |
| MOSFET | Q1 a Q4 BSC070N10LS5 (100 V, nível lógico, SuperSO8/TDSON-8, Qg 16 nC de 0 a 4,5 V) | O LM5177 tem drivers lógicos alimentados por VCC = 5 V e o patamar de Miller tem de ficar abaixo da tensão mínima de entrada; o BSC160N10NS3 G anterior era de nível normal (RDS(on) só especificado a 6 e 10 V). O mesmo nos quatro para ter uma só referência. Confirmar o patamar de Miller na folha de características |
| Fusível | F1 Littelfuse 0451003.MRL (3 A, 125 V DC, 50 A de corte, NANO2 2410) | O polyfuse MF-MSMF300 anterior era de 6 V: num curto com mais de 6 V à entrada podia ser destruído |
| VCC | C7 47 µF 10 V X5R 1206 | A folha de características pede 10 µF efetivos; a 5 V de polarização um 22 µF 10 V fica perto dos 11 µF e este fica com cerca de 18 µF (o 4,7 µF 0603 original dava cerca de 2 µF) |
| Condensadores extra | C107 100 nF 100 V no pino VIN, C108 100 nF 100 V de alta frequência junto a Q1, C109 e C110 22 µF em 5V_PRE junto a Q3 | Caminho curto para os picos de corrente das duas pernas |
| Compensação | R6 2,0k, C5 56 nF, C6 2,2 nF | f_BW = 4 kHz, abaixo de f_RHPZ/3 (14,5 kHz no modo elevador a 4,5 V e 2 A); contas no cabeçalho de `folha_alimentacao.py` |
| Pinos de modo | MODE e SYNC a VCC, DTRK e BIAS a GND | MODE alto = PWM forçado (frequência fixa, menos ruído). BIAS fica a GND: com 5 V de saída não se chega ao limiar de 6,5 V a partir do qual o VCC passa a vir de BIAS |
| TPS62162 | FB a GND | Versão fixa de 3,3 V: a TI recomenda FB a AGND para melhor dissipação |

**Alteração face ao relatório inicial:** o LM74700-Q1 saiu. Aguenta no máximo 65 V e, com
entrada nominal de 60 V, o TVS de proteção limita acima disso. Passou a ser um Schottky
de 100 V e 5 A em SMC (D2, Panjit MB510): mais simples e robusto, à custa de ~0,6 V de
queda. O STPS5H100 que chegou a ser indicado só existe em DPAK. O capítulo de Projeto
já reflete isto.

## Folha 2: Microcontrolador (`mcu.kicad_sch`)

STM32H743ZIT6, 13 × 100 nF + 4,7 µF no 3,3 V, VDDA filtrado por ferrite, 2 × 2,2 µF nos
VCAP, cristal de 25 MHz, BOOT0 a GND com jumper de solda (JP6) para entrar no bootloader, LED de
estado e conector SWD SMD de 6 pinos a 2,54 mm na mesma ordem do CN4 das NUCLEO (1 VDD,
2 SWCLK, 3 GND, 4 SWDIO, 5 NRST, 6 SWO): programa-se com o ST-LINK de uma NUCLEO e um
cabo direto.
Atribuição de pinos (confirmada nas funções alternativas do STM32H743):

| Função | Pinos |
|---|---|
| Ethernet RMII (igual à NUCLEO-H743ZI) | PA1 REF_CLK, PA2 MDIO, PC1 MDC, PA7 CRS_DV, PC4/PC5 RXD0/1, PG11 TX_EN, PG13 TXD0, PB13 TXD1 |
| FDCAN1 / FDCAN2 | PD0/PD1 e PB5/PB6; SILENT dos transceivers em PG2/PG3 |
| RS232 (USART2) | PD5 TX, PD6 RX |
| RS485 (USART6) | PC6 TX, PC7 RX, PG8 RTS/DE (emissor controlado pelo periférico) |
| GPS (UART7) | PE8 TX, PE7 RX; PPS em PA0 = TIM2_CH1 (32 bits) |
| I2C1 / I2C2 | PB8/PB9 e PB10/PB11 (SCL/SDA) |
| PWM (TIM1) | PE9, PE11, PE13; falha em PE15 = TIM1_BKIN |
| Estado | PB0 LED, PF2 PG_5V, PF3 PG_3V3, PG0 OE dos tradutores I2C |

## Folha 3: Ethernet (`ethernet.kicad_sch`)

LAN8742A com cristal de 25 MHz a gerar os 50 MHz do RMII (REFCLKO, nINTSEL a GND),
regulador interno ligado (REGOFF a GND), endereço 0 e autonegociação pelas resistências
internas. Linhas com 49,9 Ω para 3,3 V; RJ45 HR911105A com magnéticos e derivações
centrais a 3,3 V. Blindagem para GND por 1 nF 2 kV ∥ 1 MΩ. Reset partilhado com o MCU.

## Folha 4: CAN FD (`can.kicad_sch`)

Dois ADM3057E: VCC 5 V, VIO 3,3 V, RS a GND2 (alta velocidade, para os 8 Mbit/s), STBY e
AUXIN a GND, SILENT ao MCU (escuta sem ACK). VISOOUT→VISOIN e GNDISO→GND2 por ferrite,
com condensadores de 10 µF (C114/C115) e 100 nF em VISO, como pede a folha de características.
NUP2105L nas linhas, terminação dividida 2 × 62 Ω + 4,7 nF ativada por jumper de solda,
conector JST-PH SMD de 3 vias (CANH, CANL, GND isolada).

## Folha 5: RS485 e RS232 (`serie.kicad_sch`)

ADM2582E a 3,3 V em meio-duplex (A–Y, B–Z), DE ao USART6, ~RE a GND (lê o próprio eco),
VISOOUT ligado a VISOIN, SM712, terminação de 120 Ω por jumper de solda, conector JST-PH SMD
de 3 vias. MAX3227E sempre ligado (FORCEON e ~FORCEOFF a 3,3 V) e conector JST-PH SMD de 4 vias
(1 TX, 2 RX, 3 GND, 4 NC) para cabo adaptador DE-9 fêmea como DCE (2 = para o PC, 3 = do PC, 5 = GND).

## Folha 6: I2C e GPS (`i2c_gps.kicad_sch`)

Dois TCA9406 com VCCA = 3,3 V (MCU) e VCCB à tensão do sensor (VPU), escolhida por
jumper entre 3,3 V e 5 V; a VPU também alimenta o sensor pelo conector. **Sensores
suportados: 3,3 V e 5 V.** Os de 1,8 V ligam-se por um módulo com tradutor próprio. O
TCA9406 aceita VCCA = VCCB (o PCA9306 anterior ficava fora do recomendado com sensores
de 3,3 V). OE dos dois em PG0, com 10 kΩ a GND: os tradutores só ligam depois de o
firmware arrancar. Pull-ups de 2,2 kΩ do lado do MCU e 4,7 kΩ do lado do sensor, em
paralelo com os 10 kΩ internos. PRTR5V0U2X em cada conector I2C. Conector GPS JST-PH de 5 vias (3V3, GND, TX, RX,
PPS) com resistências em série e ESDA6V1-5SC6.

## Pontos de teste e mecânica

TP1–TP4: VIN, 5 V, 3,3 V e GND. TP5–TP8: as três saídas PWM e a massa isolada. TP9: PPS.
Dois furos M3 na diagonal (H1 em `(4, 4)` mm e H2 em `(66, 66)` mm) e 6 fiduciais (`FID1–FID6`).

## Folha 7: PWM isolado (`pwm.kicad_sch`)

Três 74AHCT1G125 a 5 V passam os PWM de 3,3 V para 5 V (o ADuM6401 a 5 V não reconhece
3,3 V como nível alto). ADuM6401 com VDD1 = VDDL = 5 V e VSEL a VISO (5 V isolados).
Saídas com 47 Ω, entrada de falha com pull-up para VISO, que volta ao MCU por um divisor
10k/20k até ao TIM1_BKIN. ESDA6V1-5SC6 no lado isolado e conector JST-PH de 6 vias.

## Lista de material

`python3 -I gerador/bom.py` lê o esquema e escreve `bom/bom.csv` (abre no Excel), com
referências, quantidades, fabricante, referência do fabricante, preço unitário e subtotal.
Os preços estão em `bom/precos.csv`: os dos circuitos integrados e semicondutores foram
consultados (fonte e data em cada linha); os dos passivos e conectores são estimativas e
estão marcados como tal.

O que não está no esquema (NUCLEO-H753ZI, recetor GPS com PPS, fabrico da PCB, fichas e
contactos JST, cabos para os ensaios) está em `bom/extras.csv` e entra no mesmo ficheiro.

| Parte | Total (01/12/2026) |
|---|---|
| Componentes da placa (102,06 € consultados + 18,33 € estimados) | 120,39 € |
| Fora do esquema (87,45 € consultados + 36,20 € estimados) | 123,65 € |
| **Projeto completo** | **244,04 €** |

O fabrico assume uma placa de 70 × 70 mm (dentro do escalão até 10 × 10 cm, 5 unidades na
JLCPCB, 4 camadas JLC04161H-7628). O envio, o cabo adaptador JST-PH → DE-9 e os restantes cabos
são estimativas. O HR911105A só aparece na LCSC; os restantes foram vistos na DigiKey, na RS ou
no capítulo de Projeto.

## Consumo por barramento

Valores máximos das folhas de características, salvo onde diz estimativa. Serve para
validar a corrente de 2 A usada na compensação do LM5177 e o limite de 1 A do TPS62162.

| Barramento | Carga | Corrente |
|---|---|---|
| 3,3 V | STM32H743 a 480 MHz (275 µA/MHz sem periféricos, + periféricos; estimativa) | 300 mA |
| 3,3 V | ADM2582E a 16 Mbit/s com 54 Ω (máx.) | 230 mA |
| 3,3 V | LAN8742A, MAX3227E, TCA9406, LED (estimativa) | 80 mA |
| 3,3 V | Módulo GPS (estimativa) | 50 mA |
| **3,3 V** | **Total (TPS62162: 1 A)** | **≈ 0,66 A** |
| 5 V | 2 × ADM3057E, dominante em falha (máx. 260 mA cada) | 520 mA |
| 5 V | ADuM6401 com VISO à carga máxima (máx.) | 290 mA |
| 5 V | 3,3 V através do TPS62162 (2,2 W / 90 %) | ≈ 490 mA |
| **5 V** | **Total (pior caso)** | **≈ 1,3 A** |

Pior caso na entrada: ≈ 1,6 A a 4,5 V (fusível de 3 A, Schottky de 5 A, ≈ 1 W no D2).
A 60 V são ≈ 0,12 A.

## Ainda por fechar

- **Margem de fase do LM5177:** a compensação foi calculada pelas equações da folha de
  características; medir no protótipo (ou simular no WEBENCH) antes de fechar.
- **Footprint do LM5177:** conferido com o desenho DCP0038 (26/11; ver "Placa de circuito
  impresso"). Os restantes valores à volta do LM5177 (RT, divisor, SLOPE, arranque suave,
  UVLO, CFG, MODE, SYNC, DTRK, IMONOUT, VCC) também foram conferidos com a folha.
- **Surtos na entrada:** o LM5177 aguenta 85 V (máximo absoluto). Nenhum TVS com tensão de
  trabalho de 60 V limita abaixo disso à corrente de pico: o SMCJ60CA começa a conduzir a
  66,7 V mas chega a 96,8 V a 15,5 A. Protege contra ESD e transitórios curtos com pouca
  energia. Se for preciso cumprir um ensaio de surto (por exemplo IEC 61000-4-5), é preciso
  um limitador ativo à entrada (surge stopper). Fica como risco no relatório.
- **Cristais:** condensadores de 15 pF assumem C_L = 10 pF, o que bate com os cristais da
  lista (X322525MMB4SI, 10 pF); se se comprar outro, ajustar.
- **D2 a tensões baixas:** no pior caso a 4,5 V passa ≈ 1,6 A e dissipa ≈ 1 W, o que num
  SMC aquece várias dezenas de graus. A 12 V ou mais fica abaixo de 0,3 W. Medir no
  ensaio de alimentação a 5 V (`ARRANQUE.md`).
- **ERC completo:** corre na CI (KiCad 10) em cada PR; ver `.github/workflows/ci.yml`. Fica
  um erro aceite: os dois pinos VCAP do STM32H743 são saídas de alimentação ligadas entre
  si, como a ST pede para o LQFP144 (2 × 2,2 µF e os VCAP unidos); o KiCad acusa duas
  saídas de alimentação na mesma rede.
- **Fecho manual no KiCad (placa 70 × 70 mm):** o posicionamento, os planos, o desacoplamento
  (0 pinos fora de alvo) e 0 violações físicas (`clearance`, `shorting_items`,
  `courtyards_overlap`, `tracks_crossing`, `hole_clearance`) estão fechados. Restam 146 ligações
  por fechar (`unconnected_items`), o retoque final dos pares diferenciais acoplados (Ethernet,
  CAN e RS485) e 3 pistas / 2 vias soltas a terminar no router interativo do KiCad antes de
  gerar Gerbers.
- **Emissões nos isoladores (AN-0971):** não se adicionaram condensadores de costura entre as
  massas isoladas e o GND principal, pelo que se a placa precisar de ensaio formal de emissões
  radiadas poderá ser necessário acrescentar capacidade distribuída ou condensadores Y1.
- **A confirmar com o docente:** manutenção do RJ45 `HR911105A` em THT (única exceção THT na
  placa), escolha dos conectores SMD (`Molex Micro-Fit 3.0 0436500210` em J1, `JST-PH SMD` em
  J4–J11 incluindo RS232 com cabo adaptador DE-9, `PinHeader 1×6 SMD` em J2 e jumpers de solda
  em JP1–JP6) e redução para dois furos M3 na diagonal (`H1` e `H2`).
