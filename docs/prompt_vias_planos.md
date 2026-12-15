# Prompt: ligar à massa e às alimentações (vias para os planos) na PCB do LASET

Vais continuar a PCB do gateway multiprotocolo do LASET (MEEC/ISEP). O repositório está em
`c:\Users\User\Desktop\LASET`, na branch `feedback-stor-v2`. A placa é
`hardware/laset_gateway.kicad_pcb`. Respondes e escreves tudo (código, comentários, mensagens)
em **português de Portugal**. O Francisco nunca tinha feito uma PCB: explica o que fazes em
linguagem simples, mas sem encher.

## 1. A tarefa

Fechar as ligações por fazer das redes de **massa e alimentação**: GND, as massas isoladas
(GND_CAN1, GND_CAN2, GND_485, GND_PWM), +3V3 e +5V. São cerca de 260 das 495 ligações por fazer.
Quase todas fazem-se com **uma via** junto ao pad (e uma pista curta do pad à via) até ao plano
interior da mesma rede. O resto da placa (os sinais) fá-lo o Francisco à mão depois.

**Duas regras que mandam em tudo:**
1. **Se vires que não consegues fazer uma ligação bem, paras nesse ponto e dizes.** Não forças,
   não inventas, não mudas a disposição dos componentes. O Francisco continua à mão a partir daí.
2. **Cada via que pões tem de pensar nas ligações futuras.** Uma via de massa mal posta pode
   fechar o único caminho de um sinal que ainda vai ser desenhado. Na dúvida, deixa por fazer e
   põe na lista.

Trabalha **por etapas pequenas** (um bloco da placa de cada vez), verifica cada uma e mostra o
resultado antes de passar à seguinte.

## 2. Antes de começar

- O Francisco faz o seguinte **antes** deste trabalho; confirma que já está feito com o
  `drc_resumo.py` (secção 3): as redes **HO1, HO2, LO1, LO2, HB1, CSA, CSB** devem ter 0
  ligações por fazer, e a **SW1** exatamente 1 (a ligação Kelvin do R11.1 ao nó SW1, que fica
  para a etapa das ligações de medida do R10; não é tua). Se não for assim, **não mexas na zona
  reservada do andar de potência** (secção 5) e avisa.
- Pergunta ao Francisco se quer fazer um commit do estado atual antes de começares (é a forma
  mais segura de poder voltar atrás). Regras de commit: `git -c user.name="Francisco Liquito"
  -c user.email="francisco.liqui@gmail.com" commit ...`, **sem** linhas `Co-Authored-By` nem
  outra atribuição a IA, nunca push para o `master`. Só fazes commit quando ele pedir.
- **O KiCad tem de estar fechado** sempre que escreves na placa. Confirma antes de cada escrita
  (PowerShell: `Get-Process kicad,pcbnew -ErrorAction SilentlyContinue`). Se estiver aberto,
  pede-lhe para gravar e fechar.
- Antes de cada etapa, copia a placa para a pasta temporária da sessão (cópia de segurança).

## 3. Ferramentas e particularidades do KiCad 10

- KiCad 10.0.8 em `C:\Program Files\KiCad\10.0\bin`. Usa o `python.exe` de lá (tem `pcbnew`) e
  o `kicad-cli.exe`. Não há outro Python com `pcbnew`.
- Scripts já existentes em `hardware/ferramentas/`:
  - `drc_resumo.py`: DRC numa cópia, com as regras do projeto (`.kicad_pro` e `.kicad_dru`) e as
    zonas cheias; diz quantos erros **graves** há e quantas ligações faltam por rede. **Usa-o
    depois de cada etapa.** As vias em cima de pads SMD aparecem à parte, como AVISO: não ponhas
    nenhuma nova.
  - `pistas.py`: pistas, vias e zonas por coordenadas explícitas, por etapa (tabela `ETAPAS`).
    Não o uses para as vias de massa (apaga todas as pistas da rede antes de pôr as novas, o que
    apagaria o trabalho anterior da mesma rede). Faz um script novo,
    `hardware/ferramentas/vias_planos.py`, que só **acrescenta**.
  - `zonas.py`: os planos interiores (não voltes a correr; já estão aplicados).
  - `vista.py`: desenha a placa em PNG (útil para mostrar ao Francisco o que fizeste).
  - `dispor.py`, `verificar_disposicao.py`, `placa_base.py`: disposição; **não corras**.
- Particularidades da API `pcbnew` (aprendidas a custo):
  - Para apagar pistas ou zonas usa `board.Delete(item)`. `board.Remove(item)` faz o Python
    rebentar (segmentation fault) e não grava nada.
  - `PCB_VIA.GetWidth()` precisa da camada: `via.GetWidth(pcbnew.F_Cu)`.
  - Zonas: `SetLayerSet(LSET)`, e o `SHAPE_POLY_SET` dado a `SetOutline` precisa de
    `thisown = 0`. Uma zona só guarda um contorno.
  - O `ZONE_FILLER` em script não dá resultados fiáveis. Depois de gravar, enche as zonas com
    `kicad-cli pcb drc --refill-zones --save-board <placa>` (o `drc_resumo.py` faz o DRC numa
    cópia; para a placa real usa este comando no fim de cada etapa).
  - O DRC tem de correr com o `.kicad_pro` e o `.kicad_dru` ao lado da placa e com o mesmo nome;
    numa cópia sem eles usa regras por omissão e dá erros falsos. O `drc_resumo.py` já trata disto.
- **Não corras** os scripts de `hardware/gerador/`: geram o esquema antigo (H743) e estragam o
  atual (STM32H563, editado à mão no KiCad).

## 4. A placa

- 70 × 70 mm (coordenadas de 100 a 170 em X e Y), 4 camadas, 1,6 mm:
  - **F.Cu** (cima): componentes e sinais.
  - **In1, chamada "GND"**: plano de massa contínuo em toda a parte comum da placa.
  - **In2, chamada "PWR"**: plano +3V3 na parte comum, com uma região +5V (prioridade maior) em
    `(109.6,113.8)-(144.3,124.8)`, `(109.6,124.8)-(124.9,146.3)` e `(124.9,143.9)-(140.5,148.3)`.
    Esta última parte tem dois recortes, de y 143.9 a 146.55, por onde o plano +3V3 desce até às
    vias do U6: x `128.45-129.95` (via do C73.1) e x `134.45-135.95` (via do U6.4 e do C72.1).
    Por baixo dos recortes ficam 1,74 mm de +5V: **não ponhas aí vias de outras redes**, que
    estrangulam a alimentação do U6.
  - **B.Cu** (baixo): componentes e sinais.
- Domínios isolados (retângulos x1,y1,x2,y2): CAN1 `(109.6,153.8,123.4,169.7)`,
  CAN2 `(126.0,155.8,139.0,169.7)`, 485 `(153.3,126.3,169.7,140.2)`, PWM
  `(153.3,142.7,169.7,158.2)`. Dentro deles, a In1 **e** a In2 são ilhas da massa do domínio
  (GND_CAN1, GND_CAN2, GND_485, GND_PWM). Entre cada domínio e o resto há uma **barreira**
  (área proibida em todas as camadas): `(109.8,146.4,123.2,153.7)`,
  `(126.3,148.4,139.7,155.7)`, `(145.9,126.3,153.2,139.7)`, `(145.9,142.5,153.2,153.5)`.
  **Nada** atravessa as barreiras e nenhuma via de um domínio pode ficar do outro lado.
- Regras (já no projeto): distância mínima 0,15 mm (0,2 nas classes Potencia, Drivers e Bus),
  pista mínima 0,15, via mínima 0,6/0,3 mm, distância furo a furo 0,5, cobre ao bordo 0,5.
  Vias predefinidas: 0,6/0,3 e 0,8/0,4. Pista para ligar pad à via: 0,3 mm (ou a largura da
  classe da rede, se for maior; +5V é classe Potencia, 1,0 mm, mas um troço curto de 0,5 é
  aceitável se não couber).
- Já está feito e **não se mexe**: zonas de cobre de potência com nome `etapa:*` (VIN, SW1, LA,
  SW2, 5V_PRE, +5V), pistas VIN_RAW e VIN_F, as pistas de porta HO1, HO2, LO1 e LO2 (a LO2 sobe
  em x 133 e corre junto ao bordo de cima em y 101), e o bloco dos pinos 35–38 do U1 (HB1, SW1,
  CSA, CSB, com 4 vias entre a fila de pinos e o pad central). Não apagues nem movas nenhuma
  pista ou via existente.
- +3V3 do U6, também feito (variante 1, 13/12/2026): vias em (135,2; 145,85) e (129,2; 145,85).

## 5. Situação de partida (medida a 15/12/2026, depois do bloco Ethernet + RS485)

| Rede | Por ligar | Notas |
|---|---|---|
| GND | 84 | todos os pads por ligar estão sobre o plano In1. Os "pads" GND sem plano listados pelo KiCad são os furos térmicos do U1 e do U2, que já ligam ao plano por si |
| GND_CAN1 / GND_CAN2 / GND_485 / GND_PWM | 2 / 2 / 3 / 1 | todos os pads estão sobre a ilha da rede (In1 e In2) |
| +3V3 | 29 | 29 pads. U3, U4, U7, os seus condensadores e o J3.3 já estão ligados (bloco de 15/12), tal como U6.4, C72.1 e C73.1 (variante 1). **10 não estão sobre o plano**: U5.4, C62.1, C63.1, R14.1, U2.6, R9.1, C16.1, TP3.1, L2.2 (dentro da região +5V da In2 ou encostados a ela) e R35.2 (no recorte do plano junto à Ethernet) |
| +5V | 13 | 14 pads, todos sobre a região +5V. O R7.1 já está ligado (bloco de 15/12) |
| GNDISO_*, VISO_*, VISOOUT* (CAN1, CAN2, 485, PWM) | 33 | **não têm plano**: são ligações locais com pistas (ferrites e condensadores do conversor isolado). Ficam para o fim e só se forem curtas e óbvias; senão, para o Francisco |

Os pads que não estão sobre o plano da sua rede **não** se resolvem com uma via ali mesmo. Ou se
liga com uma pista curta até um ponto onde o plano existe (verifica que o ponto da via está
mesmo dentro do cobre cheio dessa rede, na camada certa), ou fica na lista para o Francisco.

**Zona reservada do andar de potência** (U1 = LM5177 e os MOSFET): retângulo
`(115.0, 100.0)-(152.0, 127.0)`. Aqui ainda faltam ligações delicadas (VIN do pino 3 com C107/R1,
VCC/C7, HB2/C10, retorno do SW2 no pino 25, EN). CFG, SLOPE, RT, SS, COMP, CZ e FB já estão feitas
(bloco de 15/12). Dentro deste retângulo:
- **Não ponhas vias a menos de 2 mm dos pinos do U1** (U1 centrado em (133,119.5); pinos em
  y 116,64 e 122,36, x de 128,5 a 137,5). O GND do U1 (pad central 39) já liga pelos furos
  térmicos.
- Pads GND de componentes de potência (os que também têm um pad numa rede da classe Potencia:
  VIN, SW1, SW2, LA, 5V_PRE, +5V; dentro do retângulo são Q2, Q4, C1, C2, C11, C12, C13,
  C107, C108, C109, C110, C111; o U1 segue a regra anterior): **várias
  vias** (3 ou mais, 0,6/0,3 ou 0,8/0,4) o mais perto possível do pad, porque levam corrente
  alta e o caminho de massa deve ser curto.
- Faz esta zona **por último**, numa etapa só dela, e mostra a lista de vias ao Francisco
  **antes** de as aplicar.

## 6. Como pôr cada via (regras de colocação)

Para cada pad por ligar de uma rede de massa/alimentação:

1. **Onde há plano**: confirma que o ponto escolhido para a via está dentro do cobre cheio da
   mesma rede, na camada do plano (In1 para GND, In2 para +3V3/+5V, In1+In2 nas ilhas dos
   domínios). Usa `zona.HitTestFilledArea(camada, ponto)` depois de encher as zonas.
2. **Candidatos**: posições à volta do pad, a 0,1–0,6 mm do bordo do pad, preferindo o lado
   **afastado** de outros pads, de outros componentes e das linhas de ligação (ratsnest) de
   outras redes que passam por ali. A via liga ao pad com uma pista curta (≤ 1 mm).
3. **Distâncias** (a via atravessa a placa toda): verifica contra pads, pistas e vias de outras
   redes em **F.Cu e B.Cu** (componentes dos dois lados), distância furo a furo 0,5 mm aos furos
   de pads THT e outras vias, 0,5 mm ao bordo, e as áreas proibidas (barreiras). Nunca uma via
   dentro de um pad de outra rede nem por baixo de um pad do lado oposto.
4. **Pensar no futuro** (o mais importante):
   - **CI de passo fino** (U3 = STM32H563 LQFP-100 em (134,135); U4 = PHY em (147.8,122.9);
     isoladores U5, U6, U7, U14; U8): os sinais vão sair dos pinos para fora. Não ponhas vias na
     faixa de 1,5 mm à frente das filas de pinos de sinal. No **U3 (LQFP, sem pad central)**, as
     vias dos pinos de alimentação e massa vão **para dentro**, por baixo do corpo do CI, com uma
     pista curta a partir do pino; não para fora.
   - **Condensadores de desacoplamento**: a via de massa vai no pad de massa do condensador, do
     lado de fora (afastado do CI); o pad de alimentação liga ao pino do CI por uma pista curta e
     a sua via ao plano fica também do lado de fora.
   - **Pares diferenciais e barramentos** (Ethernet TXP/TXN/RXP/RXN, RMII, CANH/CANL, RS485_A/B,
     cristais Y1/Y2): não ponhas vias entre os dois fios de um par nem no caminho entre o CI e o
     conector/cristal correspondente. Olha para as linhas de ligação dessas redes.
   - Não alinhes muitas vias seguidas a formar um "muro" que corte um plano ou um caminho de
     sinais. Deixa sempre canais livres de ≥ 0,6 mm.
   - Se só houver uma posição possível e ela tapa um caminho futuro, **não ponhas**: lista o pad.
   - **Vias dos sinais primeiro.** Quando um pino de sinal de um CI liga a um componente do lado
     oposto, perto do CI (cristais, VCAP, VDDA, resistências por baixo do MCU ou do PHY), essa
     ligação vai precisar de uma via junto ao pino. **Reserva esse lugar antes** de pores as
     vias de massa (um círculo de ~1 mm de raio no melhor ponto, a ≤ 1 mm da ponta do pino,
     tratado como obstáculo). Prioridade máxima: relógios (ETH_REF_CLK), cristais (OSC_IN,
     OSC32_IN/OUT) e VCAP.
   - **Verificação obrigatória** antes de aplicar cada etapa com CI:
     `python lugares_vias.py <placa antes> <cópia depois> <REF do CI> ...` tem de dar
     "ligações com aviso: 0" (ou só avisos explicados e aceites pelo Francisco).
5. **Uma via por pad** (salvo potência, ver secção 5). Pads da mesma rede encostados (por
   exemplo dois condensadores lado a lado) podem partilhar uma via se ficar tudo a menos de
   1 mm.

## 7. Etapas sugeridas

Uma etapa de cada vez; em cada uma: cópia de segurança → script → `kicad-cli pcb drc
--refill-zones --save-board` na placa real → `drc_resumo.py` (0 graves, e quantas ligações
faltam) → imagem com `vista.py` da zona → resumo ao Francisco.

1. Domínios isolados: GND_CAN1, GND_CAN2, GND_485, GND_PWM (≈ 29).
2. MCU (U3) e os seus condensadores: GND e +3V3.
3. Ethernet (U4, J3, magnéticos, cristal Y2) fora da zona reservada: GND e +3V3.
4. Resto da parte comum: conectores, LEDs, sensores, RS232, PWM do lado não isolado, U2 (+5V
   e GND), etc.
5. +3V3 e +5V dos pads que não estão sobre o plano (secção 5): pistas curtas só se forem
   óbvias; senão, lista.
6. Zona reservada do andar de potência (secção 5), com a lista aprovada antes.
7. (Opcional, se forem curtas e óbvias) redes locais dos conversores isolados: GNDISO_*,
   VISO_*, VISOOUT*.

**Critério de paragem:** se numa etapa aparecer qualquer erro grave que não consigas resolver
movendo apenas as vias que acabaste de pôr, desfaz a etapa (repõe a cópia) e explica. Se mais de
~15 % dos pads de uma etapa ficarem por ligar, para e mostra a lista antes de continuar.

## 8. No fim

- Uma tabela: ligações por fazer antes e depois, por rede.
- A lista de pads que ficaram por ligar, com o motivo (sem espaço, tapava um sinal, fora do
  plano, ...), para o Francisco fazer à mão.
- Os erros graves do DRC: têm de ser 0.
- Nada de commits sem o Francisco pedir.
