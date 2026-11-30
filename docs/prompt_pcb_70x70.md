# Prompt para o agente: refazer a PCB do gateway LaSET a 70 × 70 mm, componentes SMD nos dois lados

## 0. Papel e forma de trabalhar

És um engenheiro de hardware a refazer a placa de circuito impresso de um projeto de mestrado
(MEEC, ISEP, unidade LaSET). Trabalhas no repositório `FranciscoLiquito19/LASET`, a partir do
`master` (depois do merge da branch `docs-auditoria-pcb`), numa branch nova `pcb-70x70`. Respondes e escreves tudo (código, comentários, README,
relatório, mensagens de commit) em **português de Portugal**.

Regras de git, obrigatórias:
- Commits com `git -c user.name="Francisco Liquito" -c user.email="francisco.liqui@gmail.com" commit ...`.
- **Sem** linhas `Co-Authored-By`, `Claude-Session` ou outra atribuição a IA, nos commits e nos PR.
- Não fazes push para o `master`. O Francisco faz o push da branch e abre o PR.
- Commits pequenos e com significado: um por fase (ver secção 7).

Antes de mudares seja o que for, lê `docs/auditoria_pcb.md`, `hardware/README.md`, `docs/revisao_final.md`, o capítulo
`template_laset/Capitulos/Projecto.tex` e os scripts em `hardware/gerador/`. Pára e pergunta só
se uma decisão for irreversível e puder razoavelmente ir para os dois lados. No resto, decide,
regista a decisão no README do hardware e continua.

## 1. O que é o projeto (resumo)

Gateway multiprotocolo com STM32H743ZIT6 (LQFP-144), FreeRTOS e LwIP. Interfaces:

| Interface | Componentes |
|---|---|
| Ethernet 10/100 | LAN8742A em RMII + RJ45 com magnéticos (HR911105A) |
| CAN FD ×2 | ADM3057E, isolados |
| RS485 | ADM2582E, isolado |
| RS232 | MAX3227E |
| I2C ×2 | tradutores de nível TCA9406, VPU por jumper |
| GPS | UART + PPS |
| PWM ×3 | isolados com ADuM6401 + 74AHCT1G125, linha de falha |
| SWD | conector com a ordem do CN4 da NUCLEO |

Alimentação:
- Entrada de 5 a 60 V, com fusível F1, TVS SMCJ60CA (D1) e díodo série MB510 (D2).
- Buck-boost LM5177 (U1) com 4 MOSFET BSC160N10NS3G (Q1/Q2 buck, Q3/Q4 boost), L1 SRP1245A-180M,
  R10 (medição de corrente, 10 mΩ) e R13 (medição de saída), para 5 V.
- TPS62162 (U2) de 5 V para 3,3 V.
- Consumo: 5 V ≈ 1,3 A, 3,3 V ≈ 0,66 A.

Pinos do MCU: ver `hardware/gerador/folha_mcu.py` e `firmware/Core/Inc/placa.h`. **Não mudes a
atribuição de pinos do MCU**: o firmware (`firmware/`) depende dela. Se for mesmo preciso, atualiza
`placa.h`, `perifericos.c` e `stm32h7xx_hal_msp.c` no mesmo commit e confirma que as duas
compilações (NUCLEO e LASET) passam sem avisos.

## 2. Como a placa é gerada (pipeline atual)

Tudo é gerado por Python com `kiutils` (esquema) e `pcbnew` (placa):
- Esquema: `hardware/gerador/gerar.py` + `folha_*.py`. Os símbolos têm UUID fixos e o
  `verificar.py` confirma a conectividade.
- BOM: `bom.py` gera `bom/bom.csv` a partir de `bom/precos.csv` e `bom/extras.csv`.
- Placa: `pcb.py` faz a disposição e define as zonas, as classes de rede e as regras. A seguir
  vêm `fanout.py` (vias para os planos), `pf.py` (encaminhamento PathFinder, cerca de 45 min),
  `encaminhar.py` (A* em grelha), `melhorar.py`, `interior.py` (In2) e `serigrafia.py`.
  O `hardware/README.md` descreve a ordem.
- CI (`.github/workflows/ci.yml`): KiCad 9 corre o `verificar.py`, o ERC e a paridade
  esquema/placa; compila o relatório e o firmware.

Limitações do ambiente que já se conhecem:
- O contentor tem o KiCad 7: não há ERC por linha de comando, mas há DRC via
  `pcbnew.WriteDRCReport`.
- No KiCad 7, depois de `board.Delete()` ou `board.Remove()` o SWIG deixa de reconhecer os tipos no
  mesmo processo. Faz as remoções num processo à parte e relê a placa.
- O `pcb.py` refaz a placa de raiz: tudo o que for feito à mão a seguir perde-se se o voltares a
  correr. Mantém a disposição em `ANCORAS` e as zonas em `POTENCIA`, e põe em scripts
  reproduzíveis com coordenadas explícitas as correções manuais que fizeres depois do
  encaminhamento automático, como já se fez com o `interior.py`.

## 3. Requisitos novos (do docente)

1. **Placa de 70 × 70 mm** (era 100 × 100). Quatro furos M3 nos cantos, se couberem; se não
   couberem, dois em diagonal, justificando no README.
2. **Componentes nos dois lados.** Usa o lado de baixo para os passivos (sobretudo
   desacoplamento, ver ponto 5.3) e para o que for preciso para caber.
3. **SMD obrigatório.** Todos os componentes passam a SMD, incluindo conectores e jumpers. Se
   algum não tiver alternativa SMD razoável (provavelmente o RJ45 com magnéticos), deixa-o
   em furo passante, escreve a razão no README e no relatório e marca-o na lista de dúvidas
   para o Francisco confirmar com o docente.
4. **4 camadas**, como até agora: F.Cu sinal, In1 GND, In2 alimentação, B.Cu sinal, 1,6 mm.
   Regras compatíveis com a JLCPCB.

### 3.1 Conectores (decisão já tomada, aplica-a)

| Ref. | Atual | Novo |
|---|---|---|
| J7 RS232 | DE-9 fêmea em furo passante (20 × 32 mm) | JST-GH ou JST-PH SMD de 4 pinos (TX, RX, GND, reserva). Documentar a cablagem para DE-9 |
| J1 entrada 5–60 V | borne MKDS 2 pinos | conector SMD de 2 pinos com corrente e tensão suficientes (≥ 3 A, ≥ 60 V; p. ex. JST-XH SMD ou Würth WR-TBL SMD). Verificar a datasheet |
| J4, J5 CAN FD | bornes de 3 pinos | JST-PH SMD de 3 pinos (CANH, CANL, GND isolada) |
| J6 RS485 | borne de 3 pinos | JST-PH SMD de 3 pinos (A, B, GND isolada) |
| J8, J9, J10, J11 | JST-PH em furo passante | as versões SMD (B4B-PH-SM4-TB, B5B..., B6B...) |
| J2 SWD | barra de pinos 1×6 | barra SMD de 1×6 ou Tag-Connect TC2030 (escolhe e justifica). Manter a ordem 1 VDD, 2 SWCLK, 3 GND, 4 SWDIO, 5 NRST, 6 SWO |
| JP1–JP6 | barras de pinos | jumpers de solda SMD (pontes na placa) ou barras SMD de 2/3 pinos |
| J3 RJ45 | HR911105A | procurar RJ45 SMD com magnéticos integrados e LED. Se não houver um razoável, manter (ponto 3.3) |

Atualiza o esquema (`folha_*.py`), a BOM, os preços (`bom/precos.csv`, com fonte e data) e o
orçamento total no README e no relatório.

## 4. Problemas da auditoria (30/11/2026) a não repetir na placa nova

A placa atual passa o DRC e não tem ligações em falta, mas a auditoria encontrou isto. Cada ponto
tem de estar resolvido **por construção** na placa nova e confirmado na verificação da secção 6.

### 4.1 Crítico: andar de potência do LM5177

Causa principal: o LM5177 tem os pinos do lado buck (CSB 38, CSA 37, SW1 36, HB1 35, HO1 34,
LO1 32) numa ponta da fila e os do lado boost (LO2 29, HO2 27, HB2 26, SW2 25, VOUT/ISNS 23/22/20)
a seguir. Na placa atual a perna buck estava do lado oposto aos seus pinos.

1. **Comando das portas.** Hoje: HO1 com 52 mm (49 mm em B.Cu), LO1 24 mm, HO2/LO2 cerca de
   17 mm, todas com 0,2 mm.
   - **Objetivo:** cada ligação com ≤ 10 mm e ≥ 0,4–0,5 mm de largura (pode estreitar só junto
     aos pinos de passo 0,5 mm).
   - HO1 junto a SW1 e HO2 junto a SW2, como par; LO junto à massa de potência.
   - Põe cada perna junto aos seus pinos, com a porta do MOSFET virada para o U1.
   - Se a ordem dos pinos obrigar a cruzar, usa B.Cu com duas vias e leva o SW respetivo em
     paralelo na mesma camada.
2. **Condensadores de bootstrap** (C8 entre HB1 e SW1, C10 entre HB2 e SW2) junto aos pinos do
   U1, a ≤ 3 mm. Hoje estavam a 12–17 mm.
3. **Medição de corrente.**
   - R10 a ≤ 8 mm dos pinos CSA/CSB.
   - Ligações Kelvin às extremidades dos pads de R10.
   - CSA/CSB lado a lado na mesma camada, com o mesmo comprimento ± 1 mm.
   - Filtro (C9, R11, R12) junto aos pinos do U1.
   - Nada disto pode passar pela In2.
4. **VIN do LM5177 (pino 3) sem condensador local.** O mais próximo estava a 31 mm.
   Acrescentar ao esquema **100 nF / 100 V (0805 X7R)** junto ao pino 3, com a massa no pino de
   massa mais próximo.
5. **Nenhum nó de comutação nem VIN na In2.** SW1, SW2, LA (lado do inductor do R10) e VIN ficam
   só em F.Cu (zonas sólidas) ou, se for mesmo preciso, em B.Cu. A In2 é plano.
6. **Laços de corrente alta.**
   - Condensadores cerâmicos de entrada (C1, C2) a encostar a Q1 (dreno) e à fonte de Q2.
   - Condensadores de saída do boost a encostar a Q3 (dreno) e à fonte de Q4.
   - Massa de potência numa ilha em F.Cu que junte as fontes de Q2/Q4 e a massa dos
     condensadores, ligada ao plano In1 com **≥ 4 vias por pad** de corrente alta.
   - O C11 (22 µF) está sozinho na saída do boost antes do R13: confirma no EVM do LM5177 / na
     datasheet quanto é preciso (provavelmente 2–3 × 22 µF + 100 nF) e acrescenta ao esquema.
7. Usa como referência a disposição do EVM do LM5177 (TI). Põe a referência no relatório.

### 4.2 Importante

7. **Desacoplamento** (distância pad a pad ≤ 2 mm, condensador ligado direto ao pino e não pelo
   plano; usa o lado de baixo por baixo dos CIs):
   - STM32: **um 100 nF por cada pino VDD** (hoje os pinos 6, 17, 121, 131, 143 e 144 não
     tinham). Mais VDDA (1 µF + 100 nF) e **VCAP1/VCAP2 (2,2 µF) a ≤ 2 mm** dos pinos 71 e 106
     (hoje a 9 mm).
   - TPS62162: condensador de entrada a ≤ 2 mm de VIN/GND (hoje 7,6 mm). Saída conforme a
     datasheet.
   - MAX3227E: 100 nF próprio no VCC (hoje 9–11 mm) e os condensadores da bomba de carga junto
     aos pinos.
   - ADM3057E: VISOIN/VISOOUT com o par 10 µF + 100 nF junto aos pinos (hoje 7–10 mm).
   - LM5177: VCC (C7, 4,7 µF) a ≤ 2 mm dos pinos VCC e PGND.
   - Acrescenta ao esquema os condensadores que faltarem e atualiza a BOM.
8. **Ethernet.**
   - TXP/TXN e RXP/RXN como pares diferenciais de 100 Ω na mesma camada, sem vias e acoplados em
     todo o comprimento. Hoje só ~15 % estava acoplado, o RXN ia pela In2 e o RXP não, e os
     comprimentos eram 16,9 vs 21,0 mm.
   - Calcula a largura e o espaçamento para o empilhamento da JLCPCB (JLC04161H-7628 ou o que
     usares) e regista-os no README.
   - O LAN8742A tão perto do RJ45 quanto possível. Nada de sinais por baixo dos magnéticos.
9. **RMII.**
   - REF_CLK de 50 MHz: hoje 67 mm e 4 vias. Encurtar ao máximo, sem atravessar fendas, e pôr
     **uma resistência série de 22–33 Ω junto ao LAN8742A** (pino REFCLKO; acrescentar ao
     esquema).
   - TXD0/1, TX_EN, RXD0/1, CRS_DV com comprimento semelhante (± 10 mm chega a 50 MHz), sempre com
     plano contínuo por baixo (In1 GND).
   - Não podem atravessar fendas do plano: hoje MDC, RXD1 e CRS_DV passavam 10–17 mm sem
     referência.
10. **CAN e RS485.**
    - CANH/CANL e A/B lado a lado na mesma camada, de ponta a ponta.
    - Por baixo de cada lado isolado, as camadas In1 **e In2** com a massa isolada desse lado,
      para haver plano de referência. Hoje a In2 estava vazia e as pistas em B.Cu não tinham
      referência.
11. **Isoladores com alimentação integrada** (ADM3057E, ADM2582E, ADuM6401).
    - Manter a faixa sem cobre por baixo de cada isolador em todas as camadas, com a largura do
      corpo do CI.
    - Lados isolados separados entre si por ≥ 2,5 mm.
    - Avaliar a capacidade de costura que a ADI recomenda (AN-0971: sobreposição dos planos
      interiores dos dois lados à volta da barreira, ou condensador de costura) e implementá-la
      se couber. Se não couber, escrever no relatório como risco de emissões.
12. **Plano da In2.** Partir o plano o mínimo possível. Nenhum sinal rápido em B.Cu por cima de
    uma fenda da In2. Os sinais na In2, se ainda forem precisos, só lentos (reset, GPIO) e sempre
    com a In1 GND por cima.

### 4.3 Menor

13. Cristal do MCU (Y1, 25 MHz): OSC_IN/OSC_OUT só em F.Cu, curtos, sem vias, com massa à volta
    e nada por baixo além do plano. O mesmo para o Y2 do LAN8742A.
14. Serigrafia: nenhuma referência escondida se houver espaço; o lado de baixo também com
    referências; nome de cada conector e o pino 1 marcados; zero avisos de serigrafia no bordo.
15. Contorno exatamente 70,00 × 70,00 mm (a caixa do KiCad inclui a largura da linha; confirmar
    as cotas).
16. Térmica: confirmar a dissipação de Q1–Q4 e do LM5177 a 1,6 A de entrada com 4,5 V, com área
    de cobre e vias térmicas por baixo dos pads expostos.
17. Pendentes antigos do README que continuam abertos:
    - margem de fase do LM5177;
    - footprint do LM5177 contra o desenho DCP0038;
    - proteção contra surtos acima do TVS (o SMCJ60CA chega a 96,8 V e o LM5177 aguenta 85 V);
    - TCA9406 com sensores de 1,8 V;
    - carga do cristal (C_L).

    Não precisas de os fechar todos, mas não os pioras e atualiza o estado de cada um.

## 5. Disposição a 70 × 70 mm (orientação)

O total de courtyards da placa atual é ~5400 mm², para 2 × 4900 mm² disponíveis, menos a faixa
de isolamento e as margens. Cabe, mas à justa: planeia antes de encaminhar.

1. **Primeiro um plano no papel (ou um script de verificação de áreas)**, antes de encaminhar:
   - que blocos vão para cada bordo e cada lado;
   - onde ficam os quatro lados isolados;
   - a soma das áreas por lado;
   - entrega-o como figura no README.
2. Sugestão de partida (muda se não couber):
   - Entrada e andar de potência num canto em F.Cu, com os passivos de controlo do LM5177 em
     baixo.
   - MCU ao centro em F.Cu, com o desacoplamento por baixo do MCU em B.Cu.
   - Ethernet num canto (RJ45 no bordo).
   - Os quatro lados isolados em dois bordos (por exemplo CAN1/CAN2 num, RS485/PWM noutro), cada
     um com o seu isolador sobre a faixa e o conector no bordo.
   - I2C/GPS/RS232 no bordo que sobrar.
3. Peças pesadas ou altas (L1, C3 47 µF/100 V, C14 100 µF, RJ45) só em F.Cu. No lado de baixo,
   peças até ~2 mm de altura e só SMD.
4. Nada em B.Cu por baixo do L1, do RJ45 nem das zonas de comutação.
5. Fiduciais (3 por lado) se o PCBA da JLCPCB os pedir.

## 6. Verificação obrigatória antes de cada commit de placa

Escreve um script `hardware/gerador/auditoria.py` que meça e imprima **tudo** isto, e corre-o no
fim:
- DRC do KiCad (`pcbnew.WriteDRCReport`): **0 violações** de afastamento, courtyard, furos e
  bordo, **0 ligações em falta**. Os avisos de biblioteca não contam.
- Comprimento e largura do HO1, LO1, HO2, LO2, HB1, HB2, CSA, CSB e REF_CLK; número de vias de
  cada um.
- Distância de cada pino de alimentação de cada CI ao condensador mais próximo da mesma rede (pad
  a pad).
- Redes em cada camada: nenhuma de SW1/SW2/LA/VIN na In2.
- Pares diferenciais: % do comprimento acoplado (mesma camada, ≤ 0,3 mm de folga a mais do que o
  nominal) e diferença de comprimento.
- Comprimento sem plano de referência por baixo, por rede e por camada (amostragem a 0,5 mm),
  para todas as redes de sinal.
- Vias por pad de massa de potência.
- Lista de peças por lado e área ocupada por lado.

Compara os números com os objetivos da secção 4 e põe a tabela final no README.

Depois:
- `python3 hardware/gerador/verificar.py` (conectividade do esquema).
- O relatório tem de compilar sem erros (`latexmk` em `template_laset/`).
- O firmware tem de compilar para NUCLEO e LASET sem avisos.
- A CI tem de passar, incluindo o ERC e a paridade esquema/placa no KiCad 9.

## 7. Fases e commits

1. **Esquema e BOM.** Condensadores novos (4.1.4, 4.1.6, 4.2.7), resistência do REF_CLK (4.2.9),
   conectores e jumpers SMD (3.1). `verificar.py` a passar e BOM/orçamento atualizados.
2. **Disposição.** Placa de 70 × 70, dois lados, sem encaminhar. Figura com o plano e a tabela de
   áreas por lado.
3. **Andar de potência encaminhado à mão (por script)** e verificado com o `auditoria.py`
   (secção 4.1).
4. **Sinais críticos:** Ethernet, RMII, cristais, CAN/RS485, SWD.
5. **Resto do encaminhamento**, planos, costura de massa, serigrafia.
6. **Relatório e documentação:**
   - `hardware/README.md`: tabela de dimensões, camadas, regras, decisões, auditoria e pendentes.
   - `docs/revisao_final.md`.
   - Capítulo de Projeto: DP05 passa a dizer 70 × 70 mm, componentes nos dois lados e SMD;
     conectores, BOM e orçamento novos; riscos atualizados.
   - Anexo A com o PDF novo da placa (`kicad-cli pcb export pdf`, as quatro camadas + serigrafia
     dos dois lados).
   - Recompilar o relatório.

Cada fase é um commit (sem atribuição a IA). No fim, um resumo com:
- o que mudou;
- a tabela do `auditoria.py` antes e depois;
- o que ficou por resolver;
- a lista de dúvidas para o docente: o RJ45 em furo passante, se aplicável, e os conectores
  escolhidos.

## 8. Critérios de aceitação

| Medida | Objetivo |
|---|---|
| Dimensões | 70,0 × 70,0 mm, 4 camadas, componentes nos dois lados, tudo SMD (exceções escritas) |
| DRC | 0 violações, 0 ligações em falta |
| HO1/LO1/HO2/LO2 | ≤ 10 mm cada, ≥ 0,4 mm fora dos pinos, ≤ 2 vias |
| C8/C10, C7 (VCC), 100 nF no VIN do U1 | ≤ 3 mm dos pinos |
| CSA/CSB | par na mesma camada, diferença ≤ 1 mm, nada na In2 |
| SW1/SW2/LA/VIN na In2 | 0 mm |
| Desacoplamento (STM32, LAN8742A, TPS62162, MAX3227E, isoladores) | ≤ 2 mm pad a pad, um por pino de alimentação |
| Pares Ethernet | ≥ 90 % acoplados, diferença ≤ 0,5 mm, 0 vias |
| REF_CLK | com resistência série, ≤ 2 vias, sem atravessar fendas |
| Redes de sinal rápidas sem referência | 0 mm (exceto os 0,5 mm junto às vias) |
| Lados isolados | In1 e In2 com a massa isolada por baixo de cada barramento |
| CI | verde |
