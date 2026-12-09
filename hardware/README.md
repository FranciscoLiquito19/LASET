# Hardware do gateway LASET

Projeto KiCad do gateway multiprotocolo. O esquema é **gerado por código** a partir de
`gerador/`: cada folha é um ficheiro Python com os componentes, os valores e a rede de
cada pino. Assim cada alteração fica revista em PR, como o relatório.

## O que está nesta pasta

| | |
|---|---|
| `laset_gateway.kicad_pro` | **o projeto: abrir este no KiCad 10** |
| `laset_gateway.kicad_sch` + `alimentacao`, `can`, `ethernet`, `i2c_gps`, `mcu`, `pwm`, `serie` `.kicad_sch` | esquema (folha raiz e 7 folhas), gerado pelo `gerador/` |
| `laset_gateway.kicad_pcb` | placa de 6 camadas, encaminhada, DRC limpo |
| `laset_gateway.kicad_dru` | regras próprias do DRC |
| `laset_gateway.pdf`, `laset_gateway_pcb.pdf` | esquema e placa em PDF (vão para o relatório) |
| `fabrico/` | Gerbers, posições, BOM da JLCPCB e como encomendar |
| `bom/` | lista de material |
| `lib/` | símbolos e footprints próprios do projeto |
| `3d/` | modelos 3D |
| `gerador/` | scripts que geram o esquema, a placa e os ficheiros de fabrico |
| `ARRANQUE.md` | primeiro arranque da placa montada |
| `arquivo/` | coisas antigas, só para consulta: placa de 4 camadas e o guia das ligações em falta |

## Abrir o projeto (esquema e placa)

1. Abrir `laset_gateway.kicad_pro` no **KiCad 10**. Os ficheiros (esquema, placa e
   bibliotecas do projeto) estão no formato do KiCad 10: o KiCad 9 e anteriores não os abrem.
   Ver [KiCad 10](#kicad-10) mais abaixo.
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
   reportado. Na linha de comandos: `kicad-cli sch erc laset_gateway.kicad_sch`. No KiCad
   10.0.8 dá só o erro aceite dos dois VCAP do STM32H563 (ver [Ainda por fechar](#ainda-por-fechar)).

## Regenerar depois de mudar o código

```sh
cd hardware/gerador
python3 -I gerar.py
python3 -I verificar.py
kicad-cli sch export pdf -o ../laset_gateway.pdf ../laset_gateway.kicad_sch
```

Precisa do `kicad-cli` do KiCad 10 no PATH (no Windows, abrir a "KiCad 10.0 Command Prompt")
e do `kiutils` 1.4.8 (`pip install kiutils==1.4.8`). As bibliotecas do KiCad são lidas de
`/usr/share/kicad/symbols` e `/usr/share/kicad/footprints`; noutro sítio (no Windows,
`C:\Program Files\KiCad\10.0\share\kicad\...`) indicar `KICAD10_SYMBOL_DIR` e
`KICAD10_FOOTPRINT_DIR`. O `gerar.py` escreve as folhas e no fim passa-as para o formato do
KiCad 10 (`kicad10.py`, ver [KiCad 10](#kicad-10)).

O Anexo A do relatório lê este PDF diretamente; basta recompilar o relatório.

O `gerar.py` recusa referências repetidas entre folhas. Não editar à mão os
`.kicad_sch` gerados: as alterações perdem-se na próxima geração. Arrumar a posição dos
componentes na interface é seguro só depois de congelarmos o gerador (fase de layout).

## Placa de circuito impresso (`laset_gateway.kicad_pcb`)

Placa compacta de **70 × 70 mm** (era 100 × 100 mm; a 66 × 66 mm as peças cabem mas o encaminhamento não fecha), **6 camadas**, **só peças SMD, nas duas
faces** (branch `pcb-compacta`). A placa de 100 × 100 mm e o seu historial ficam no branch
`antes-gemini`; a auditoria dessa placa está em [`docs/auditoria_pcb.md`](../docs/auditoria_pcb.md).

A placa passou de 4 para 6 camadas a 8/12/2026: com 4 camadas ficavam 13 ligações por fazer
que não cabiam sem mudar peças de sítio. As duas camadas novas (In3 e In4) levam só essas
ligações; a disposição, as faces, In1 e In2 ficaram como estavam. A placa de 4 camadas
(com 5 das ligações já feitas à mão) está guardada em [`arquivo/placa_4camadas/`](arquivo/placa_4camadas/).
Os scripts do `gerador` continuam a gerar a placa de 4 camadas: **não os correr sobre
esta placa**, refazem-na de raiz.

### Gerar e encaminhar

Tudo é gerado por código a partir do esquema (precisa do `pcbnew` do KiCad 10,
de Java 17 e do [Freerouting](https://github.com/freerouting/freerouting) 1.9.0, que não está
no repositório: indicar o `.jar` em `FREEROUTING`):

```sh
cd hardware/gerador
FREEROUTING=/caminho/freerouting-1.9.0.jar python3 rotear.py 25
```

O `rotear.py` corre, por ordem:

| Script | O que faz |
|---|---|
| `pcb.py` + `disposicao.py` | placa, regras, classes de redes, planos e disposição nas duas faces: as peças principais têm posição fixa (`disposicao.py`); as restantes vão para o sítio livre mais perto dos pinos a que ligam, na face que dá a ligação mais curta (uma via conta como 1,5 mm) |
| `pilha.py` | empilhamento JLC04161H-7628 e acabamento ENIG no ficheiro da placa |
| `portas.py` | pré-encaminhamento por A* (grelha de 0,05 mm, duas faces, vias fora dos pads) do que o Freerouting não sabe fazer: comando das portas dos MOSFET (sai do pino com 0,25 mm e passa a 0,4 mm), bootstrap, CSA/CSB com Kelvin no R10, VCC do LM5177, nó SW3 e os pares Ethernet do PHY ao RJ45 |
| `fechar.py pre` | ligações curtas do LAN8742A (cristal, RBIAS, nINTSEL, VDDCR) e RMII até ao MCU, com o mesmo A*, antes do resto lhes fechar as saídas dos pinos |
| `fechar.py leque` | uma via de saída para cada pino de sinal do STM32H743 (LQFP-144 em B.Cu), num anel de 2,35 mm à volta do pátio que a disposição deixa sem peças; o Freerouting liga depois a partir dessas vias |
| `planos.py` | uma via por pad das redes de plano (GND, +3V3 e as quatro massas isoladas), mais vias nos pads de corrente alta; o Freerouting não liga pads SMD aos planos sozinho |
| `ses.py` | exporta o DSN (sem a área de regra `lm5177`, que sairia como keepout), corre o Freerouting em modo de lote e lê o SES com um leitor próprio (o KiCad 7 só importava sessões a partir do editor) |
| `potencia.py` | zonas de cobre em F.Cu para VIN, SW1, SW2, 5V_PRE e GND no andar de potência |
| `fechar.py` | lê as ligações em falta do DRC e fecha-as com o A* (afastamento da classe de cada rede, 0,4 mm ao bordo, áreas sem cobre respeitadas; um pad sem via para o plano ganha uma pista até uma via dentro do plano) |
| `serigrafia.py` | referências sem sobreposição nas duas faces e nome de cada conector |
| `auditoria.py` | medidas contra os critérios da auditoria (ver abaixo) |

As pistas e vias de `portas.py`, `fechar.py pre`, `fechar.py leque` e `planos.py` ficam
bloqueadas e o Freerouting mantém-nas. Com `PYTHONHASHSEED=0` (o `rotear.py` fixa-a) a disposição automática
repete-se de execução para execução.
Os scripts refazem a placa de raiz: só se correm enquanto não houver pistas desenhadas à mão.
Depois disso, as alterações ao esquema passam para a placa com `Ferramentas > Atualizar PCB a
partir do esquema` (F8).

### Disposição

| | Face de cima (F.Cu) | Face de baixo (B.Cu) |
|---|---|---|
| Bordo de cima | J1 (Micro-Fit, entrada 5-60 V), furo H1, J9 (I2C), RJ45 SMD no canto direito (J3, abre para cima) | F1, D1, D2, C3 (cadeia de entrada) |
| Andar de potência | LM5177 (U1), Q1 a Q4 à volta dele, bootstrap, condensadores de entrada e de saída, R13 | L1, R10, filtro de CSA/CSB |
| Centro | LAN8742A (U4) logo abaixo dos pads do RJ45 e cristal Y2 ao lado de XI/XO, TPS62162 e L2 | STM32H743 (U3) com o desacoplamento, VCAP e cristal Y1 junto aos pinos |
| Bordos laterais | J7 (RS232) e J10 (GPS) à esquerda, J8 (I2C) à direita | J2 (SWD), MAX3227, TCA9406 |
| Bordo de baixo | J4, J5 (CAN FD), J6 (RS485), J11 (PWM) | isoladores U5, U6, U7, U14 sobre a faixa de isolamento; furo H2 na faixa, junto ao U14 |

- **Andar de potência:** a posição dos MOSFET em relação ao LM5177 saiu de uma procura
  exaustiva (grelha de 0,5 mm, 4 rotações por MOSFET): cada pista de porta sobe a direito do
  pino até 3,7 mm acima da fila de potência e segue em linha reta até à porta, sem cruzar as
  outras nem os corpos dos MOSFET; a faixa logo acima dos pinos fica livre para o bootstrap e
  para as saídas de CSA/CSB, SW1/HB1, HB2/SW2 e ISNS. A bobine (L1) e a resistência de
  medição (R10) estão por baixo dos MOSFET, ligadas por vias.
- **Isolamento:** faixa de 6,8 mm sem cobre em todas as camadas (área `isolamento`) por
  baixo dos isoladores; lados isolados separados entre si por 1,9 mm. Cada lado isolado tem a
  sua massa em In1 **e** em In2, como referência para F.Cu e B.Cu.
- **Ethernet:** os pares estão trocados no RJ45 (TX do PHY nos pinos RD do conector, RX nos
  TD, polaridades mantidas). Com o HP Auto-MDIX do LAN8742A, ligado por omissão e que o
  firmware não desliga, é o mesmo que um cabo cruzado e liga com qualquer cabo; os dois canais
  do JXD6-0001NL e as terminações são iguais. Assim os quatro sinais saem do PHY pela mesma
  ordem dos pads do conector, em F.Cu, sem cruzamentos nem vias.
- **Planos:** In1 GND contínuo no lado lógico. In2 é misto: plano de +3,3 V com algumas
  pistas de sinais lentos (GPIO, I2C, UART, PWM), porque só com F.Cu e B.Cu as filas de
  pinos do LQFP-144 não saem. Potência (HV, P5V), Ethernet, RMII, CAN/RS485 e portas ficam
  só nas faces (`use_layer` no DSN e no A* do `fechar.py`); nenhum nó de comutação passa em
  In1 ou In2. O +5 V vai por pistas largas (classe P5V, 0,6 mm). As redes de plano (GND,
  +3V3, massas isoladas) estão na classe `PLANO`, que o Freerouting ignora: ligam por vias.
- **Conectores SMD:** Micro-Fit 3.0 vertical com patilhas soldadas (J1), JST PH vertical
  BxB-PH-SM4-TB (J4 a J11; J7 de 3 vias com cabo adaptador para DE-9), barra SMD 1x6 de
  2,54 mm na ordem do CN4 da NUCLEO (J2), RJ45 Pulse JXD6-0001NL com magnéticos e Auto-MDIX
  (J3; os pinos de guia são furos sem cobre), pontes de solda JP1 a JP6.

| Item | Valor |
|---|---|
| Dimensões | 70 × 70 mm, 6 camadas (F.Cu, In1 GND, In2 +3V3/sinais lentos, In3, In4, B.Cu), 1,6 mm, ENIG; pilha de 6 camadas da JLCPCB por escolher (ver `fabrico/ENCOMENDA.md`) |
| Regras mínimas | pista 0,15 mm, afastamento 0,15 mm, via 0,5/0,25 mm, cobre ao bordo 0,4 mm |
| Classes | `HV` (VIN, nós de comutação): 0,8 mm / 0,5 mm (IPC-2221B B2, 60 V, com máscara); `P5V`: 0,6 mm; `GATE`: 0,4 mm; `BUS` (CAN, RS485): 0,3 mm; `ETH`: 0,22 mm; `RMII`: 0,2 mm; `PLANO` (GND, +3V3, massas isoladas): 0,3 mm |
| Regras próprias (`.kicad_dru`) | dentro do LM5177, dos MOSFET, dos díodos e do conector de entrada vale o passo do fabricante; vias proibidas em pads SMD (erro) |

### Estado (9/12/2026): placa por refazer

O esquema mudou a 9/12/2026 com a revisão do docente (STM32H563 em LQFP-100, I2C a 3,3 V
com 3 fichas e alimentação comutada, PWM a 3,3 V, cristal de 32,768 kHz, reset próprio do
PHY, SWD de 4 pinos, conector de GPIO). **A placa abaixo é a anterior a estas alterações e
já não corresponde ao esquema**: tem de ser refeita. O docente também pediu um desenho
mais limpo, por isso a próxima placa deve ser colocada e encaminhada à mão no KiCad, sem os
scripts de encaminhamento automático.

### Estado anterior (8/12/2026)

Placa de 70 × 70 mm, 6 camadas, **todas as ligações feitas** (2703 segmentos de pista, 505
vias). DRC no KiCad 10.0.8 com o `.kicad_dru` do projeto: **0 erros, 0 ligações por fazer**.
Ficam 29 avisos, nenhum impede o fabrico: 7 pontas de pista soltas (PWM3, GPS_PPS, PG_5V,
GPS_RX, CAN2_SILENT, I2C2_SCL, SWDIO; tirá-las desliga uma ligação, por isso ficam) e 22
footprints que não são iguais à cópia da biblioteca (vieram do Cherry Blossom com os pads
refeitos). A comparação com o esquema dá o mesmo que a placa de 4 camadas (os pads de
fixação de J1, J4, J5 e J6 sem rede). Os ficheiros de `fabrico/` (Gerbers com as 6 camadas
de cobre e posições) e o PDF da placa (`laset_gateway_pcb.pdf`) foram gerados de novo a
partir desta placa.

Antes de encomendar: escolher a pilha de 6 camadas e confirmar a impedância dos pares
Ethernet (ver `fabrico/ENCOMENDA.md`).

A tabela seguinte é da placa de 4 camadas (antes das ligações feitas à mão):

| Critério (`auditoria.py`) | Resultado |
|---|---|
| Portas HO1/LO1/HO2/LO2 ≤ 10 mm, ≥ 0,4 mm, sem vias | 6,8 a 8,0 mm, 0,4 mm, 0 vias |
| Bootstrap, VCC e VIN do LM5177 ≤ 3 mm | 1,96 a 2,58 mm |
| Nós de comutação e VIN em In2 | 0 mm |
| Par Ethernet TX / RX | 9,6/10,8 mm e 10,9/13,4 mm, 1 via por linha (pede ≤ 1 mm de diferença) |
| REF_CLK ≤ 30 mm | 31,1 mm, 1 via |
| CSA/CSB, diferença ≤ 2 mm | 9,2 / 16,8 mm |
| Desacoplamento ≤ 4 mm (+1 mm na outra face) | 11 pinos entre 4,0 e 5,8 mm (VDD do STM32 e dois buffers) |

As 22 ligações que faltavam na placa de 4 camadas (guia antigo em
[`arquivo/LIGACOES_EM_FALTA.md`](arquivo/LIGACOES_EM_FALTA.md)) estão todas feitas: 5 à mão na placa de 4
camadas e as restantes em In3 e In4.

## Bibliotecas do projeto

- `lib/laset.kicad_sym`: LM5177 e ADuM6401 (não existem nas bibliotecas do KiCad).
- `lib/laset.pretty`: footprint HTSSOP-38 do LM5177 com pad exposto de 2,90 × 4,70 mm
  (abertura do stencil do exemplo da TI) e vias térmicas. **Confirmar com o desenho DCP0038
  antes do fabrico.**
- `lib/laset.pretty`: cópias dos footprints do KiCad 7 do TPS62162 (WSON-8 2 × 2 mm, U2) e
  dos TCA9406 (VSSOP-8, U9 e U10). No KiCad 10 os pads destes dois footprints mudaram (VSSOP-8 de
  0,8 para 1,25 mm de comprimento, WSON-8 de 0,5 para 0,6 mm, e no WSON também o pad exposto
  e as vias térmicas) e a placa está encaminhada sobre os antigos. Os modelos 3D apontam para os do KiCad 10.

## KiCad 10

O projeto passou do KiCad 7 para o KiCad 10 (testado no 10.0.6) em 7/12/2026:

- **Esquema:** o `kiutils` só escreve o formato do KiCad 7, por isso o `gerar.py` escreve as
  folhas nesse formato (com as referências guardadas em cada folha) e o `kicad10.py` passa-as
  para o formato do KiCad 10 com o `kicad-cli sch upgrade`. Os símbolos guardados no esquema
  são o texto exato da biblioteca do KiCad 10 (o `kiutils` perdia o `(hide yes)` dos campos
  e dos nomes dos pinos). Os símbolos estão na grelha de 1,27 mm (o ERC acusava 1191 pontas
  fora da grelha). A netlist é igual à de antes, pino a pino.
- **Placa:** `gerador/atualizar_footprints.py` faz o mesmo que "Atualizar footprints a partir
  da biblioteca" e "Atualizar PCB a partir do esquema", mas só troca um footprint se os pads
  de cobre ficarem iguais ao nanómetro. Trocou 187 footprints (26 já eram iguais); pistas,
  vias, zonas e posições ficaram iguais. Os pinos sem ligação têm a rede
  `unconnected-(...)` do esquema, exceto as patilhas MP dos conectores (dois pads com o mesmo
  número), que ficam sem rede para o DRC não pedir uma pista entre elas: são os 18 avisos de
  paridade que sobram.
- **Scripts:** importam o `pcbnew` por `pcbnew10.py`, que trata o que mudou e fazia os
  scripts ir abaixo: o iterador do SWIG 4.3 (`board.Tracks()` falhava com
  "'SwigPyIterator' object has no attribute 'next'"), objetos tirados da placa que o Python
  apagava cedo demais (`retirar()`), o `WriteDRCReport()` que fora do editor dá segfault
  (`relatorio_drc()` corre o `kicad-cli pcb drc` numa cópia) e a caixa do courtyard (no
  KiCad 10 a `BBox()` conta a espessura da linha). Outras mudanças tratadas nos scripts:
  `SetLocalZoneConnection`, `SetDoNotAllowZoneFills`, `EDA_UNITS_MM`,
  `Flip(..., FLIP_DIRECTION_LEFT_RIGHT)`, `PCB_VIA.GetWidth(camada)`, `SetSheetname`,
  `SetOutline()` que fica com o polígono, classes de redes no formato 5 do `.kicad_pro`
  (o `SaveBoard` reescreve o projeto), netlist com um bloco por linha, ficheiros com tabs,
  SVG do `kicad-cli` com a origem no contorno da placa.
- **Regerar a placa:** o `rotear.py` corre do zero até ao fim no KiCad 10.0.6 (testado com
  3 passagens do Freerouting). A disposição já não sai exatamente igual à placa encaminhada
  (os courtyards das bibliotecas mudaram e os símbolos mexeram até 0,64 mm). Com pistas
  feitas à mão, a placa só se altera no editor.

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

**STM32H563VIT6 (LQFP-100)**, no lugar do STM32H743ZIT6 (LQFP-144), a pedido do docente
(9/12/2026): o H7 era desempenho a mais e pinos a mais. O STM32H563 é o mais pequeno da ST
com Ethernet e dois CAN FD (os F4/F7 só têm CAN clássico e os G4 não têm Ethernet).

Alimentação segundo a nota de aplicação AN5711 da ST (figura 6, esquema com LDO, e a nota
da pág. 11): 5 × 100 nF (um por VDD) + 4,7 µF, 2,2 µF em cada um dos dois VCAP, VDDA e VREF+
filtrados por ferrite com 1 µF + 100 nF cada, VBAT ligado a VDD com 100 nF, VDDUSB a 3,3 V
com 100 nF + 1 µF. Cristal de 25 MHz (HSE) e **cristal de 32,768 kHz (LSE, para o RTC)**,
BOOT0 a GND com ponte de solda (JP6) para entrar no bootloader, LED de estado.
**SWD com 4 pinos** (1 SWCLK, 2 GND, 3 SWDIO, 4 NRST), sem 3,3 V nem SWO. **Conector
J13 com 6 GPIO livres** (mais 3,3 V e GND) para triggers de entrada ou outras funções.

Atribuição de pinos (funções alternativas do símbolo do KiCad 10 para o STM32H563VITx):

| Função | Pinos |
|---|---|
| Ethernet RMII | PA1 REF_CLK, PA2 MDIO, PC1 MDC, PA7 CRS_DV, PC4/PC5 RXD0/1, PA5 TX_EN, PC10 TXD0, PB15 TXD1; reset do PHY em PD7 |
| FDCAN1 / FDCAN2 | PD0/PD1 e PB5/PB6; SILENT dos transceivers em PE3/PE4 |
| RS485 (USART2) | PD5 TX, PD6 RX, PD4 DE (emissor controlado pelo periférico) |
| RS232 (USART6) | PC6 TX, PC7 RX |
| GPS (UART7) | PE8 TX, PE7 RX; PPS em PA0 = TIM2_CH1 (32 bits) |
| I2C1 / I2C2 | PB8/PB9 e PB10/PB12 (SCL/SDA); alimentação dos sensores em PE5 / PE6 |
| PWM (TIM1) | PE9, PE11, PE13; falha em PE15 = TIM1_BKIN |
| GPIO livres (J13) | PD12 a PD15 (TIM4_CH1 a CH4), PC8 e PC9 (TIM8_CH3 e CH4) |
| Estado | PB0 LED, PE10 PG_5V, PE12 PG_3V3 |

## Folha 3: Ethernet (`ethernet.kicad_sch`)

LAN8742A com cristal de 25 MHz a gerar os 50 MHz do RMII (REFCLKO, nINTSEL a GND),
regulador interno ligado (REGOFF a GND), endereço 0 e autonegociação pelas resistências
internas. Linhas com 49,9 Ω para 3,3 V; RJ45 SMD Pulse JXD6-0001NL com magnéticos (Auto-MDIX) e derivações
centrais a 3,3 V, com os pares TX e RX trocados no conector (Auto-MDIX, ver a disposição da
placa). Blindagem para GND por 1 nF 2 kV ∥ 1 MΩ. **Reset (nRST) próprio**, num GPIO do MCU
(PD7) com 10 kΩ a 3,3 V, independente do NRST do MCU.

## Folha 4: CAN FD (`can.kicad_sch`)

Dois ADM3057E: VCC 5 V, VIO 3,3 V, RS a GND2 (alta velocidade, para os 8 Mbit/s), STBY e
AUXIN a GND, SILENT ao MCU (escuta sem ACK). VISOOUT→VISOIN e GNDISO→GND2 por ferrite,
como pede a folha de características. NUP2105L nas linhas, terminação dividida
2 × 62 Ω + 4,7 nF ativada por ponte de solda, conector JST PH SMD de 3 vias (CANH, CANL, GND isolada).

## Folha 5: RS485 e RS232 (`serie.kicad_sch`)

ADM2582E a 3,3 V em meio-duplex (A–Y, B–Z: a saída do emissor liga à entrada do recetor no
próprio integrado, por isso RS485_A aparece nos pinos 13 e 18), DE ao USART2, ~RE a GND (lê o próprio eco),
VISOOUT ligado a VISOIN, SM712, terminação de 120 Ω por ponte de solda, JST PH SMD de 3 vias. MAX3227E sempre ligado
(FORCEON e ~FORCEOFF a 3,3 V) e JST PH SMD de 3 vias (1 TXD, 2 RXD, 3 GND) com cabo adaptador para DE-9 fêmea como DCE (1 → 2 = para o PC, 2 → 3 = do PC, 3 → 5 = GND).

## Folha 6: I2C e GPS (`i2c_gps.kicad_sch`)

Dois barramentos I2C **a 3,3 V, direto do MCU** (sem tradutores de nível, a pedido do
docente). **Três fichas JST-PH de 4 vias** (3V3, SDA, SCL, GND): J8 no I2C1, J9 e J12 no
I2C2. Os 3,3 V de cada barramento passam por um **MOSFET de canal P (AO3401A)** em
interruptor do lado alto, comandado pelo MCU (PE5 e PE6): porta com 10 kΩ para a fonte
(sensores desligados enquanto o pino do MCU está em alta impedância) e 1 kΩ em série do
MCU; com o pino a 0, V_GS = −3,0 V. Pull-ups de 2,2 kΩ para os 3,3 V comutados, para não
alimentar um sensor desligado pelas linhas. PRTR5V0U2X em cada barramento. Conector GPS
JST-PH de 5 vias (3V3, GND, TX, RX, PPS) para um módulo com mensagens NMEA pela UART e PPS,
com resistências em série e ESDA6V1-5SC6.

## Pontos de teste e mecânica

TP1–TP4: VIN, 5 V, 3,3 V e GND. TP5–TP8: as três saídas PWM e a massa isolada. TP9: PPS.
Dois furos M3 (H1 no canto de cima à esquerda, H2 na faixa de isolamento junto ao bordo direito).

## Folha 7: PWM isolado (`pwm.kicad_sch`)

**PWM a 3,3 V** (pedido do docente). ADuM6401 com VDD1 = VDDL = 3,3 V e VSEL a GNDISO
(VISO = 3,3 V; modo 3,3 V → 3,3 V da tabela de níveis de potência da folha de
características, 132 mW). O MCU liga diretamente às entradas do isolador (já não há
buffers de 5 V) e a falha volta diretamente ao TIM1_BKIN. Pull-downs de 10 kΩ nos PWM,
saídas com 47 Ω, entrada de falha com pull-up para VISO, ESDA6V1-5SC6 no lado isolado e
conector JST-PH de 6 vias.

## Lista de material

`python3 -I gerador/bom.py` lê o esquema e escreve `bom/bom.csv` (abre no Excel), com
referências, quantidades, fabricante, referência do fabricante, preço unitário e subtotal.
Os preços estão em `bom/precos.csv`: os dos circuitos integrados e semicondutores foram
consultados (fonte e data em cada linha); os dos passivos e conectores são estimativas e
estão marcados como tal.

O que não está no esquema (NUCLEO-H563ZI, recetor GPS com PPS, fabrico da PCB, fichas e
contactos JST, cabos para os ensaios) está em `bom/extras.csv` e entra no mesmo ficheiro.

| Parte | Total (09/12/2026) |
|---|---|
| Componentes da placa (92,77 € consultados + 18,53 € estimados) | 111,30 € |
| Fora do esquema (75,66 € consultados + 180,80 € estimados) | 256,46 € |
| **Projeto completo** | **367,76 €** |

A subida em relação à placa de 100 × 100 mm vem da montagem: com peças nas duas faces a
JLCPCB só faz montagem Standard (preparação, dois stencils e taxas das peças Extended),
estimada em 120 €; o fabrico de 5 placas de 70 × 70 mm com ENIG está estimado em 25 €. O
envio e os cabos são estimativas. O JXD6-0001NL também está na LCSC (C5359047);
os restantes foram vistos na DigiKey, na RS ou no capítulo de Projeto.

## Consumo por barramento

Valores máximos das folhas de características, salvo onde diz estimativa. Serve para
validar a corrente de 2 A usada na compensação do LM5177 e o limite de 1 A do TPS62162.

| Barramento | Carga | Corrente |
|---|---|---|
| 3,3 V | STM32H563 a 250 MHz com periféricos (estimativa) | 150 mA |
| 3,3 V | ADM2582E a 16 Mbit/s com 54 Ω (máx.) | 230 mA |
| 3,3 V | LAN8742A, MAX3227E, LED (estimativa) | 70 mA |
| 3,3 V | ADuM6401 a 3,3 V → 3,3 V com VISO à carga máxima (estimativa) | 150 mA |
| 3,3 V | Sensores I2C, três fichas (estimativa) | 100 mA |
| 3,3 V | Módulo GPS (estimativa) | 50 mA |
| **3,3 V** | **Total (TPS62162: 1 A)** | **≈ 0,75 A** |
| 5 V | 2 × ADM3057E, dominante em falha (máx. 260 mA cada) | 520 mA |
| 5 V | 3,3 V através do TPS62162 (2,5 W / 90 %) | ≈ 550 mA |
| **5 V** | **Total (pior caso)** | **≈ 1,1 A** |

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
  um erro aceite: os dois pinos VCAP do STM32H563 são saídas de alimentação ligadas entre
  si, como a ST pede para o LQFP144 (2 × 2,2 µF e os VCAP unidos); o KiCad acusa duas
  saídas de alimentação na mesma rede.
- **Placa nova de 70 × 70 mm, SMD nos dois lados** (pedido do docente): refazer a disposição e
  o encaminhamento segundo `docs/prompt_pcb_70x70.md`, corrigindo os pontos de
  `docs/auditoria_pcb.md` (andar de potência do LM5177, desacoplamento, pares Ethernet, RMII,
  CAN/RS485). Os conectores passam a SMD; o RJ45 com magnéticos pode ficar em furo passante
  se não houver alternativa (confirmar com o docente).
