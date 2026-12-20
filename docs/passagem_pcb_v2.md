# Passagem de contexto: PCB v2 (para continuar noutro PC ou noutro chat)

Última atualização: 20/12/2026. Ramo `feedback-stor-v2`.

## 1. Como trabalhamos

- **O Francisco nunca tinha feito uma PCB.** Guia-o passo a passo, em português de Portugal,
  com etapas pequenas («sem dar passos maiores que a perna»).
- **Pensa sempre nas ligações futuras** antes de pôr cobre. Se uma solução tapa trabalho que vem
  depois, para e diz. Se for melhor voltar atrás e mudar componentes, diz.
- **Se não conseguires fazer uma coisa bem, para.** Ele faz à mão com as coordenadas que lhe deres.
- **Verifica antes de afirmar.** Valida sempre numa cópia (DRC com as zonas cheias) antes de
  gravar na placa.
- **Medir antes de decidir (desde 13/12/2026).** Qualquer mudança de disposição ou de pinos é
  primeiro simulada numa cópia, com a **prova da placa inteira** (a seguir). Só se propõe ao Francisco com uma
  tabela de números.
  Isto acabou com o avança-e-recua dos dias anteriores.
- **Prova da placa inteira (desde 15/12/2026, em vez do `auditoria.py` 5 vezes).** É uma cópia da placa com
  **todas** as ligações feitas. Serve só para provar que o plano não impede o resto: contém todo o cobre do plano
  e tem de dar 0 graves e 0 por fazer. Mede-se com as mesmas ferramentas (regras 5b, 5c, 8 e anel). **Nunca vai
  para a placa real.** A última está em `hardware/_copias/plano_u6/final2/prova_placa_toda.kicad_pcb`. Só
  é preciso repeti-la quando o plano acrescenta cobre ou move peças.
- **Dois chats, dois papéis** (decisão do Francisco, 11/12/2026):
  - **Executor:** faz as etapas por script. Segue `docs/prompt_vias_planos.md`. Mostra sempre a
    proposta (imagem, DRC, prova da placa inteira) antes de aplicar.
  - **Avaliador:** verifica cada proposta e cada placa aplicada no próprio ficheiro, não só no
    relatório. Corre as medições. Diz ao Francisco o que responder ao executor.
- **Regras fixas:**
  - KiCad **fechado** antes de escrever na placa ou no esquema:
    `Get-Process kicad,pcbnew,eeschema`.
  - Antes de gravar, cópia de segurança em `hardware/_copias/` (fora do git).
  - **Nunca correr `hardware/gerador/`.** Repõe a versão antiga, com o H743.
  - O esquema está **aprovado pelo professor**. Mudar uma pegada é aceitável (o campo está
    escondido e o PDF não muda), mas **não se mudam ligações sem o OK dele**. A troca de pinos
    das PWM (13/12) teve esse OK.
  - No KiCad, nunca usar *Update PCB from Schematic* com «Replace footprints». Repõe as 0603.
    Para passar pegadas para o esquema, usar *Schematic Editor → Tools → Edit Symbol Fields*,
    com «Group symbols» desligado.
  - Commits e push só quando o Francisco pedir, nunca para `master`, com
    `git -c user.name="Francisco Liquito" -c user.email="<email dele>" commit ...`, **sem**
    linhas de coautoria de IA.
  - pcbnew: `board.Delete(item)` (o `Remove` dá segfault). Vias:
    `PCB_VIA.GetWidth(pcbnew.F_Cu)`. O DRC numa cópia precisa do `.kicad_pro` e do `.kicad_dru` ao
    lado, com o mesmo nome da placa.
  - O firmware fica para depois (port para o H563: o que falta está no fim da secção 5). Stocks e preços ficam para o fim.

## 2. Ferramentas (em `hardware/ferramentas/`, com o Python do KiCad)

Python: `"C:\Program Files\KiCad\10.0\bin\python.exe"` (KiCad 10.0.8). Correr dentro de
`hardware/ferramentas/`.

| Script | Para quê |
|---|---|
| `drc_resumo.py placa [REDES…]` | DRC com as zonas cheias, numa cópia, com o `.kicad_pro` e o `.kicad_dru`. Mostra os erros graves, os avisos (vias em cima de pads SMD) e as ligações por fazer por rede. Usar só o fim do nome da rede: `SW1`, não `/Alimentação/SW1`. |
| **`auditoria.py placa [prefixo]`** | **Auditoria global de encaminhamento** (45–95 s). Encaminha todas as ligações em grelha de 0,3 mm com congestão negociada e diz onde há sobrecarga: `prefixo.txt` (zonas sobrecarregadas, com redes e peças por perto; pinos de plano sem caminho) e `prefixo.png`. Mede as **células em conflito** (menos é melhor), mas a mesma placa varia entre cerca de 35 e 66: **uma corrida só não prova nada**. **Já não é a verificação de cada passo** (15/12/2026): usa-se a prova da placa inteira (secção 1). Fica para comparar disposições. `ITER=20` no ambiente dá mais iterações. **Exagera os ganhos**: confirmar com o Freerouting antes de mexer no esquema. |
| **`freerouting_teste.sh placa pasta [passagens]`** | (Git Bash) Freerouting numa cópia: DSN remendado → encaminhamento → importa → DRC → **o que fica por ligar, por rede**. 30–40 min. Precisa do `freerouting-cli` v2.6.0 (ver o cabeçalho do script). Comparar placas pelo nº na paragem e pelos **sinais** que falham (potência e planos falham sempre). |
| **`largura_5v.py placa [outra…]`** | Largura útil dos planos +5V e +3V3 na In2, da saída do U1 e do U2 às cargas. Limites nas regras 5b e 5c (secção 3). **O DRC não avisa disto**: correr depois de cada etapa. Só leitura. |
| `medir_u7.py placa` | Comprimento das ligações do C81 e do C80 aos pinos 8 e 9 do U7, de centro a centro, e distância destas peças ao cobre isolado. Só leitura. |
| **`isolamento.py placa`** | Distância entre os lados isolados (CAN1, CAN2, RS485, PWM) e o resto (regra 8, secção 3), em três listas: SUP (mesma face), INT (mesma camada interior) e ENT (camadas diferentes, medido na horizontal). **O DRC não avisa disto**: correr depois de cada etapa. Não conta os pads sem ligação. Só leitura. |
| **`anel.py placa [limite]`** | Parte do anel de cada via de massa ou alimentação que assenta no plano da sua rede (mínimo 75 %, secção 3). Só conta o pedaço principal do plano, não as ilhas soltas. Nas vias abaixo do limite, diz se chegam ao plano por pista. **O DRC não avisa disto**: correr depois de cada etapa. Só leitura. |
| **`compara_bom.py`** | Compara o `bom.csv` e o `lcsc.csv` com a placa: referência, valor, pegada e quantidade. Correr sempre que a placa ou a lista mudem. Só leitura. |
| `folgas_u3.py placa` | Mede o canal U3/U6 e a coluna U3/U7 (folgas e lugares de via). |
| `variante1_u6.py entrada saida` | **Já aplicado** (variante 1, secção 4): desce o U6, os passivos, a barreira CAN2 e o bordo do plano GND. Não correr outra vez. |
| `variante1_3v3.py entrada saida` | **Já aplicado**, a seguir ao anterior: vias e pistas +3V3 do U6 e os dois recortes na região +5V da In2. |
| `trocar_pinos_pwm.py` | Já aplicado (troca das PWM no esquema). Fica como registo. |
| `acrescentar_pecas.py pasta` | **Já aplicado, não correr outra vez**: C112, C113, C114, FB7, R96 e U1.22/U1.23 no esquema. O valor novo da FB6 e da FB7 foi posto depois, à parte. |
| `lugares_vias.py antes depois U3 [U4…]` | Diz se uma alteração tirou lugar às vias dos sinais junto aos pinos de um CI. Um pino com via da mesma rede a ≤ 2 mm conta como «já tem via». |
| `verificar_disposicao.py` | Distâncias dos condensadores de desacoplamento e courtyards. |
| `vias_planos.py`, `planos_vias/*.json` | Executor: vias de massa e alimentação por etapas. |
| `fase_a.py`, `colocar_b.py` | Executor: fase A. Em modo `prova`, repõe as vias de prova numa cópia. |
| `rotear.py`, `u1_ligar.py` | Executor: roteador em grelha (A*) para ligações curtas; `u1_ligar.py entrada saida` fecha os pinos 13–19 do U1 (lê o `colocar_b.py`). |
| `estudo_u1.py`, `estudo_u3.py`, `desenho_u3.py` | Estudos do executor (U1 e interior do U3). Só leitura. |
| `pistas.py` | Etapas com coordenadas explícitas (pistas de porta, bloco HB1/SW1/CSA/CSB). |
| `dispor.py` | Tabelas das posições (FIXAS). **Não correr sobre a placa**; só se atualizam as tabelas. |

## 3. Estado da placa (`hardware/laset_gateway.kicad_pcb`)

- 70 × 70 mm, 4 camadas: F.Cu, In1 = GND, In2 = +3V3 com uma região de +5V, B.Cu.
- MCU U3 = STM32H563VIT6 (LQFP100).
- DRC: **0 erros graves, 0 avisos, 0 ligações por fazer.** 213 peças,
  2154 pistas e 417 vias. ERC: só o erro antigo dos dois VCAP do U3. Paridade com o esquema: 0 diferenças. Corredor +5V («coluna esquerda» do `largura_5v.py`): 1,69 mm.
- **Feito:**
  - disposição, planos, andar de potência;
  - pistas de porta HO1, HO2, LO1 e LO2, e bloco HB1/SW1/CSA/CSB;
  - etapa 1 das vias: massas dos domínios isolados;
  - fase A: R3–R8 e C4–C6 em 0402 junto ao U1; D3 e R21; R34–R37 e C41 junto ao U4;
    corredor RXD1/RXD0/CRS_DV/MDIO e PG_5V; pares RX e TX até ao J3;
  - **troca de pinos das PWM** (13/12, com OK do professor), no esquema e na placa:

    | Rede | Pino novo | Função |
    |---|---|---|
    | PWM1 | PE6 (5) | TIM15_CH2 |
    | PWM2 | PE5 (4) | TIM15_CH1 |
    | PWM_FALHA | PE3 (2) | TIM15_BKIN (paragem por hardware de PWM1/PWM2) |
    | PWM3 | PB7 (93) | TIM4_CH2 (parado por firmware, de preferência na interrupção do break do TIM15) |
    | CAN1_SILENT | PC12 (80) | |
    | CAN2_SILENT | PB4 (90) | |
    | I2C1_PWR | PA8 (67) | |
    | I2C2_PWR | PA9 (68) | |

    Pinos livres: 3, 40, 42, 44, 46. Antes estavam em TIM1 (PE9/11/13/15), na fila de cima do
    U3, e as PWM tinham de atravessar o U3 até ao U14. Agora saem do canto junto ao U14.
  - **variante 1** (13/12, com OK do avaliador), com três correções ao plano inicial:
    - U6, C70 a C77, FB4 e FB5 descem 2 mm. O C71 e o C72 faltavam na lista; ficam a 2,4 e 1,0 mm
      dos pinos do U6. O canal U3/U6 passa de 0,85 para 2,85 mm e já cabe lá uma via.
    - O plano GND da In1 desce com o U6, até à barreira (y 148,4). Sem isso, os pinos GND do U6 e
      o C70.2 ficavam sem massa por baixo, e o DRC não avisa.
    - +3V3 do U6 (solução «B2»): dois recortes na região +5V da In2 e duas vias, em
      (135,2; 145,85) para o U6.4 e o C72.1 (desde a zona do U6, em (135,2; 145,97)) e em (129,2; 145,85) para o C73.1.
    - Posições atuais: barreira CAN2 (126,3; 148,4)–(139,7; 155,7) e domínio CAN2
      (126,0; 155,8)–(139,0; 169,7).
  - **bloco Ethernet + RS485** (15/12, com OK do avaliador):
    - 13 sinais: ETH_TXD0, ETH_TXD1, ETH_TX_EN, ETH_MDC, ETH_MDIO, ETH_REF_CLK, REF_CLK_PHY,
      ETH_NRST, RS485_DE, RS485_TX, RS485_RX, OSC_IN e OSC_OUT;
    - ligações curtas do U1: FB, COMP, CZ, SS, RT, SLOPE e CFG;
    - VDDA, VCAP, NRST e OSC32;
    - vias GND e +3V3 do U3, do U4, do U7 e dos seus condensadores, incluindo o C27.1;
    - J3.3 (+3V3), com um pequeno desvio da pista RXP.
    - Condensadores do U7: o C81 (100 nF) e o C80 (10 uF) passaram para a faixa entre o U7 e o U14.
      O datasheet do ADM2582E pede ≤ 10 mm aos pinos 8 e 9; o C81 ficou a 12,3 mm (antes 18,9) e o
      C80 a 19,4 mm, de centro a centro. Foi aceite assim: **não é preciso mover o Y1**.
    - Peças movidas (centro em mm; F = cima, B = baixo):

      | Peça | Antes | Agora |
      |---|---|---|
      | C20 | B (139,675; 135,225) 90° | B (139,05; 135,465) 90° |
      | C21 | B (139,925; 131,975) 90° | B (139,425; 132,225) 90° |
      | C29 | B (142,45; 131,0) 0° | B (142,45; 131,1) 0° |
      | C30 | B (142,45; 129,25) 0° | B (142,45; 129,35) 0° |
      | C33 | B (142,95; 127,5) 0° | B (142,95; 127,45) 0° |
      | C36 | B (144,925; 132,725) 90° | B (144,675; 132,725) 90° |
      | C37 | B (142,45; 133,5) 0° | B (143,875; 139,975) −90° |
      | C38 | B (143,875; 139,975) −90° | B (137,54; 135,5) −90° |
      | C80 | B (140,375; 125,055) 180° | B (148,0; 140,7) 0° |
      | C81 | B (146,375; 140,675) 0° | **F** (146,25; 140,45) 0° |
      | FB1 | B (137,387; 131,25) 0° | B (137,188; 131,25) 0° |
      | R33 | B (137,1; 133,0) 0° | B (136,82; 133,0) 0° |
      | R64 | B (137,675; 136,675) 90° | **F** (123,3; 136,3) 180° |
      | R74 | B (141,675; 146,075) −90° | **F** (123,3; 138,1) 180° |
      | Y1 | B (142,775; 136,35) 0° | B (142,775; 136,35) 180° |

    - A placa anterior está em `hardware/_copias/antes_bloco_eth/`. A cópia
      `bloco_eth/avaliador/prova_u7_b_placa_toda.kicad_pcb` só prova que a placa inteira fecha
      (0 por ligar): **nunca vai para a placa real**.
  - **peças em falta e isolamento do RS485** (15/12, com OK do professor e do avaliador), no esquema e
    na placa. O porquê está em `docs/auditoria_componentes.md`:
    - Peças novas (centro em mm):

      | Peça | Posição | Para quê |
      |---|---|---|
      | C112, 100 nF 0402 | F (142,75; 127,69) 90° | U7, pinos 2 e 1 (4,3 mm de pista no total) |
      | C113, 10 nF 0402 | F (141,75; 127,69) 90° | U7, pinos 2 e 1 (6,3 mm) |
      | C114, 100 nF 0402 | F (143,11; 144,19) −90° | U14, pinos 1 e 2 (0,81 mm entre bordos) |
      | FB7, ferrite 0603 | B (157,15; 133,6) 90° | entre a VISOOUT_485 (U7.12) e a VISO_485 (U7.19) |
      | R96, 330 Ω 0603 | F (156,9; 144,25) −90° | carga mínima do U14, entre VISO_PWM e GND_PWM |

    - FB6 e FB7: Murata BLM18HE152SN1D (1,5 kΩ a 100 MHz). Os planos GND_485 (In1 e In2) estão abertos
      por baixo das duas.
    - U1.22 e U1.23 passaram para GND, ligados em F.Cu ao pad exposto do U1. A R13 fica.
    - Peças movidas: R35 de B (154,2; 125,45) 0° para B (152,99; 125,31) 180°; J12 de F (105,5; 160,5)
      para F (105,5; 160,75), com a mesma rotação (90°).
    - Par TXP/TXN novo, quase todo em B.Cu, com a R34 e a R35 diretamente nas pistas: 14,97 e
      16,40 mm, 2 vias cada, diferença de 1,43 mm. Saiu da faixa y 125,4–125,8, junto ao U7.20.
    - Bordos dos planos: o de cima dos GND_485 (In1 e In2) passou de y 126,3 para 127,4; o de baixo do
      GND (In1) e do +3V3 (In2), por cima do U7, passou de y 123,8 para 124,9.
    - Para abrir lugar ao C112 e ao C113, foram desviados no canto do U7 o ETH_MDC, o ETH_MDIO, o
      ETH_TX_EN, o ETH_TXD0 (agora com 2 vias), o ETH_TXD1, o ETH_NRST e o REF_CLK_PHY.
    - Os ficheiros anteriores estão em `hardware/_copias/antes_pecas_em_falta/`.
  - **andar do U1 (LM5177)** (15/12, com OK do avaliador):
    - ligações feitas: VIN, VCC, HB2, SW1, SW2, LA, EN, o +5V do U1.20 (vem do C13) e as massas do U1 e das
      peças de potência, com vias;
    - VCC, pino 31 ao C7: 4,4 mm de pista, 0,5 mm de largura (0,3 à saída do pino), 1 via. HB2 ao C10: 2,8 mm.
      SW2 ao C10: 3,9 mm;
    - SW1 do U1.36 e do C8: entra por baixo com 2 vias na fonte do Q1, junto à HO1;
    - medida da R10 (Kelvin): as R11 e R12 ficam por baixo da R10, ligadas ao bordo de dentro dos pads. Dois
      recortes no cobre de cima isolam as tomadas. O par CSA/CSB segue junto até ao C9, ao pé dos pinos, e só
      se separa cerca de 2 mm à volta de um furo do pad exposto. Fica a ≥ 0,2 mm de tudo, exceto SW1, LA,
      HB1, HO1 e o próprio par;
    - peças movidas (todas em B.Cu, centro em mm):

      | Peça | Antes | Agora |
      |---|---|---|
      | C7 | (132,475; 122,363) 0° | (133,75; 115,265) −90° |
      | C9 | (127,475; 116,638) 180° | (128,3; 119,3) 180° |
      | C10 | (135,275; 116,638) 0° | (136,375; 114,3) 0° |
      | R1 | (128,425; 124,113) 0° | (127,1; 124,113) 0° |
      | R2 | (127,5; 121,538) 90° | (127,7; 121,538) 90° |
      | R11 | (128,175; 118,388) 0° | (121,575; 111,5) 0° |
      | R12 | (124,925; 118,388) 0° | (125,075; 111,5) 0° |

    - aceite assim pelo avaliador: C12 e C13 com 2 vias GND cada; C7 com 1 via, mais os furos do pad exposto;
      C107 sem via própria (liga a esses furos); C2 partilha as vias do Q2; as 3 do C109 ficam a mais de
      1,5 mm do pad; R7.1 continua ligado ao plano +5V pela via (135,3; 124,4);
    - a placa anterior está em `hardware/_copias/antes_u1/`.
  - **rearranjo do U2 (TPS62162)** (15/12, com OK do avaliador):
    - L2 à direita do U2 e C16 por cima dele. Distâncias de bordo a bordo: U2.7 à L2, 2,17 mm; L2 ao C16, 1,04 mm;
      C16 (massa) ao U2.1, 1,47 mm;
    - SW3 em zona de 5,5 mm² com ≥ 1,05 mm de largura; L2 ao C16 com 1,54 mm;
    - saída +3V3: zona em B.Cu de 2,25 mm até 4 vias por baixo do U3, onde já há plano +3V3 (por baixo do U2 a
      In2 é +5V);
    - VOS do C16 ao U2.6: 5,2 mm em B.Cu, sem vias, fora da L2 e a 0,31 mm da zona SW3;
    - C15 e C16 com 3 vias GND cada. A massa do C16 volta ao U2 pelas vias e pela In1, porque a pista +5V está no
      meio. O contorno da região +5V da In2 foi alargado em (108,85; 140,85)–(109,6; 142,6), para as duas vias de
      entrada assentarem bem no plano;
    - os condensadores do U5 ficaram ligados ao U5. Falta levar o +3V3 do U5.4 ao plano;
    - a NRST foi desviada em B.Cu, entre o J2 e a via (113,1; 135,9), para dar lugar ao C16;
    - peças movidas (centro em mm; F = cima, B = baixo):

      | Peça | Antes | Agora |
      |---|---|---|
      | L2 | B (116,55; 134,325) 90° | B (117,14; 140,1) 90° |
      | C16 | B (118,025; 129,25) 0° | B (111,5; 139,8) 180° |
      | R14 | B (110,975; 145,4) 0° | B (110,6; 145,4) 0° |
      | C60 | B (119,675; 143,875) 90° | B (121,15; 145,25) 0° |
      | C61 | B (122,7; 145,35) 0° | **F** (120,74; 142,59) 90° |
      | C62 | B (117,405; 144,575) 90° | B (117,37; 145,35) 180° |
      | C63 | B (115,655; 144,575) 90° | **F** (119,28; 142,59) 90° |
      | TP2 | B (112,3; 139,5) | B (115,3; 133,5) |
      | TP4 | B (117,7; 139,5) | B (118,3; 133,5) |

    - a placa anterior está em `hardware/_copias/antes_u2/`.
  - **ligações aos planos** (15/12, com OK do avaliador):
    - 93 vias e 139 troços de pista novos. Vias por rede: GND 57, +3V3 24, +5V 5, GND_CAN1 2, GND_CAN2 2, GND_485 2 e
      GND_PWM 1. Nenhuma peça mudou de sítio e nenhuma pista ou via antiga foi mexida;
    - +3V3, +5V e massas isoladas: nada por fazer. Na GND ficaram de fora só o C71.2 e o C72.2, feitos depois
      com a zona do U6;
    - larguras nos planos: coluna esquerda +5V 2,32 mm; tira +5V de baixo 1,11 mm; +3V3 sem mudança. Todas as vias de
      plano têm ≥ 75 % do anel no plano, exceto duas de +3V3, em (118,40; 143,87) e (123,50; 130,20): ficam dentro da
      região +5V e só passam de uma face para a outra. Chegam ao plano por pista (10,5 e 2,4 mm);
    - aceite assim pelo avaliador: vias GND partilhadas por C70 e C73, por C114 e C31, e as que já existiam; C7, C80,
      C105, C109 e C16 (≥ 10 µF) com menos de 2 vias próximas; pistas +3V3 finas da R9 (0,15 mm), do U5.4 e da R14
      (0,25 mm);
    - a placa anterior está em `hardware/_copias/antes_planos/`.
  - **zona do U6** (15/12, com OK do avaliador):
    - o C71 e o C72 passaram para F.Cu, junto aos pinos do U6, cada um com a sua via de massa ao lado;
    - peças movidas (centro em mm; F = cima, B = baixo):

      | Peça | Antes | Agora | Porquê |
      |---|---|---|---|
      | C70 | B (134,7; 147,1) 180° | B (134,53; 147,22) 180° | dar lugar às 3 pistas de baixo |
      | C71 | B (133,175; 144,075) 90° | **F** (136,95; 145,13) 0° | 0,72 mm ao U6.3 e ao U6.2, de bordo a bordo (antes 2,45 ao U6.3) |
      | C72 | B (134,905; 144,075) 90° | **F** (133,99; 145,14) 180° | 0,71 mm ao U6.4 (antes 1,02) |

    - vias novas: +5V em (136,255; 145,955), para o C71, o U6.3 e o C70; GND em (132,41; 145,4), para o C72 e o C70. A via
      +3V3 do U6.4 desceu para (135,2; 145,97);
    - 16 redes encaminhadas de ponta a ponta: CAN1 e CAN2 (TX, RX e SILENT), LED, RS232_RX, RS232_TX, PWM2, PWM3,
      PWM_FALHA, BOOT0, SWCLK, I2C1_SCL e I2C1_SDA. Pistas de 0,15 mm, com 0,2 mm onde a folga deixa;
    - o CAN2_TX passa por baixo do CAN2_RX e do CAN2_SILENT. RS232_RX, RS232_TX e LED passam em B.Cu, entre a ETH_NRST e o C70;
    - retoques finais: PWM2 a 0,255 mm da via OSC32_OUT; LED a ≥ 2,5 mm, na horizontal, dos planos GND_PWM;
    - aceite assim pelo avaliador: C70 com 1 só via +5V (entre o C71.1 e o U6.3 não cabe outra); via GND (137,6; 144,3)
      partilhada por C71, C35 e C27; as 3 pistas de baixo a 0,175–0,178 mm umas das outras;
    - a placa anterior está em `hardware/_copias/antes_u6/`.
  - **RS485 e recuo junto ao J12** (16/12, com OK do avaliador):
    - lado isolado do RS485 ligado: RS485_A, RS485_B, T485 (terminação) e GNDISO_485, 13 ligações; 53 troços e 10 vias novas;
    - a via de massa do D6.3 passou de (167,51; 129,85) para (164,78; 129,5). O FB6.2 deixou a via (155,71; 133,49) e usa as
      duas que já existiam por cima dele;
    - os planos GND_CAN1 (In1 e In2) recuaram de x 109,6 para x 111,3, entre y 154,9 e 166,8, por causa dos pads do J12.
      O `isolamento.py` passou de 7 / 0 / 41 para 7 / 0 / 33 pares (SUP / INT / ENT);
    - larguras dos planos e `anel.py` sem mudança;
    - aceite assim pelo avaliador: RS485_A e RS485_B passam por cima das aberturas da FB6 e da FB7; o JP3.2 fica entre o
      conector e o díodo; do conector ao U7, o RS485_A tem 11,1 mm e o RS485_B 18,8 mm (diferença de 7,7 mm). O RS485_A vai a
      direito em B.Cu, sem o desvio que igualava os comprimentos;
    - a placa anterior está em `hardware/_copias/antes_isolados/`.
  - **correções dos datasheets e últimas ligações** (16/12, com OK do avaliador; a R97 com OK do professor). **A placa fica sem
    ligações por fazer:**
    - no esquema: R97 nova (499 Ω 1 %, 0402) entre o U4.4 (XO) e o Y2.3 (rede nova XO_Y); pegadas do Y1 e do Y2 de
      2,5 × 2,0 mm; R30 e C45 em 0402;
    - peças movidas (centro em mm; F = cima, B = baixo):

      | Peça | Antes | Agora |
      |---|---|---|
      | R97 | – | F (147,75; 119,34) 90° |
      | R30 | B (138,912; 115,9) | F (150,28; 119,7) 90° |
      | C45 | B (139,05; 118,438) | F (145,91; 119,05) 180° |
      | C40 | B (149,05; 119,688) 90° | B (148,4; 119,7) 90° |
      | C47 | B (148,9; 114,625) | F (149,45; 114,3) 0° |
      | Y2 | F (147,8; 116,5) | F (147,9; 116,6) 0° |
      | C64 | B (120,945; 156,375) | B (119,85; 156,2) 90° |
      | C65 | B (117,92; 156,4) | F (120,305; 156,75) 180° |
      | C66 | B (117,91; 154,65) | F (116,5; 156,75) 180° |
      | C67 | B (114,61; 154,65) | B (115,7; 156,1) 180° |
      | FB2 | B (117,907; 158,15) | B (117,95; 156,9) 90° |
      | FB3 | B (114,638; 156,4) | B (122,04; 158,45) −90° |
      | C74 | B (137,445; 158,375) | B (136,35; 158,2) 90° |
      | C75 | B (134,42; 158,4) | F (136,805; 158,75) 180° |
      | C76 | B (134,41; 156,65) | F (133,0; 158,75) 180° |
      | C77 | B (131,11; 156,65) | B (132,2; 158,1) 180° |
      | FB4 | B (134,407; 160,15) | B (134,45; 158,9) 90° |
      | FB5 | B (131,137; 158,4) | B (138,54; 160,45) −90° |
      | C105 | 0° | mesmo sítio, 180° |
      | C106 | B (154,925; 146,305) | F (156,17; 144,19) −90° |
      | R96 | F (156,9; 144,25) | B (156,0; 148,0) 180° |

    - C65, C66, C75 e C76: 1,6 mm de pista ao todo, sem vias (pedido: ≤ 2 mm). RBIAS com 1,7 mm. OSC_IN com 8,6 mm
      (passa à volta do Y1);
    - CAN1, CAN2, PWM e os restantes sinais (GPIO, GPS, I2C, RS232, SWDIO, PG) ligados. GPIO a ≥ 1 mm e GPS a ≥ 0,5 mm dos nós
      ruidosos do U1;
    - VIN_RAW em x = 108,9: 0,8 mm de largura entre as duas vias, para ficar a 0,303 mm do I2C1_G e a 0,325 mm do GPIO6;
    - aberturas da FB6 e da FB7 nos planos alargadas 0,25 mm, menos o lado de cima da FB6 (regra 10);
    - aceite assim pelo avaliador: U14.8 com 2 vias; U14.2 sem via própria; C20, C21 e C33 e pinos 10 e 27 do U3 sem via GND
      mais perto; D8 ligado ao J12 por um ramal, e não no caminho do barramento; coluna +5V com 1,69 mm (era 2,32) e +3V3 à
      direita do U3 com 1,63 mm (era 1,88);
    - a placa e as folhas anteriores estão em `hardware/_copias/antes_datasheets/`.
- **Regras que ficam a valer nas etapas seguintes:**
  - **1.** Sinais Ethernet rápidos a ≥ 0,5 mm (objetivo 0,8) dos pads e pistas FB, COMP, CZ, SS, RT,
    SLOPE e CFG do U1, na mesma camada. O pior caso hoje é o ETH_TXD0, a 0,61 mm do R7.2.
  - **2.** Nenhum dos 13 sinais do bloco na zona do U1: x 115–140,2 e y 105–124,6.
  - **3.** Em B.Cu, nada por baixo do Y1, (140,65; 134,57)–(144,9; 138,12), nem do Y3,
    (140,5; 138,47)–(142,85; 142,53), exceto as redes do próprio cristal, GND e +3V3.
  - **4.** OSC_IN e OSC_OUT ≤ 10 mm (hoje 8,6 e 6,7).
  - **5.** Sem vias de outras redes nos recortes +3V3 da In2 nem na tira +5V de baixo (coordenadas na
    secção 4 do `prompt_vias_planos.md`).
  - **5b.** Corredor +5V da saída do U1 até à coluna da esquerda ≥ 1,5 mm, medido com
    `largura_5v.py`. O DRC não avisa disto. As vias do resto da placa estreitam-no: na prova da placa
    inteira mede 1,84 mm com o plano do U1 e 2,36 mm com a versão aplicada, por isso **mede-se depois de
    cada etapa**. Com as ligações aos planos: 2,32 mm na placa e 1,81 mm na prova. **Com tudo ligado (16/12): 1,69 mm.** A ferramenta anterior a 15/12/2026 media mal (tratava os furos do plano como falhas no
    cobre): os valores antigos, como 0,38 mm, não servem.
  - **5c.** Plano +3V3 da In2 ≥ 0,55 mm em todos os caminhos medidos por `largura_5v.py`, da saída do U2 até à
    coluna esquerda, ao U4, à direita do U3 e ao U6 (hoje 0,55 / 0,55 / 1,63 / 0,98 mm). Os pontos apertados são
    perto de (146,3; 124,4) e (145,9; 112,5), e já existiam antes do U2. A tira +5V de baixo tem de ficar
    ≥ 0,6 mm (hoje 1,06). O DRC não avisa.
  - **6.** Vias fora dos pads SMD e a > 2 mm dos pinos do U1, exceto as redes do próprio U1.
  - **7.** Potência com a largura da classe, ou 0,5 mm em troços curtos. Exceção aceite: pistas +3V3
    finas junto aos pinos do U3, do U4 e do U7.
  - **8.** Lados isolados (CAN1, CAN2, RS485 e PWM) a ≥ 2,5 mm do resto em todas as camadas, medido com
    `isolamento.py` depois de cada etapa. O DRC não avisa disto. **Os 2,5 mm valem também entre
    camadas diferentes, medidos na horizontal** (lista ENT). Exceções aceites: o canto U7/J3, com 2,22 mm na mesma camada
    (1,86 mm aos pads sem ligação J3.1 e J3.2) e 1,21 mm entre camadas (U7.20 à R35.1); e os pares entre dois lados
    isolados (J11.1 aos planos GND_485, 2,31 mm).
  - **9.** CSA, CSB, SW1, SW2, HB, HO e LO a ≥ 4 mm de FB, COMP, SS, RT, SLOPE e CFG, na mesma camada. O
    mínimo hoje é 4,25 mm, entre pinos do próprio U1 (SLOPE–SW2 e CFG–HB2). Nas pistas CSA/CSB, o mínimo é
    4,39 mm, da CSB à CFG.
  - **10.** Sem planos por baixo nem ao lado das ferrites dos conversores isolados (FB2 a FB7), e ≤ 2 mm de pista, ao todo,
    entre os condensadores e os pinos VISOIN e VISOOUT dos ADM3057E (U5 e U6). Razões e páginas dos datasheets em
    `auditoria_datasheets.md`. As aberturas In1 e In2 têm 0,25 mm de margem à volta do courtyard de cada ferrite. **Exceção
    aceite:** o lado de cima da abertura da FB6 (y 131,64) fica rente ao courtyard, sem os 0,25 mm, porque alargá-lo cortava
    o cobre à volta da via GND_485 (155,70; 131,40).
  - **Anel das vias de plano:** ≥ 75 % do anel no pedaço principal do plano da sua rede, medido com `anel.py` depois
    de cada etapa. Uma via abaixo disto só se aceita se chegar ao plano por pista. O DRC não avisa.
- **Auditoria «datasheet contra placa»** (16/12): `docs/auditoria_datasheets.md`. Tem 7 correções obrigatórias (cristais Y1 e Y2,
  R97 nova, R30, C45, condensadores e ferrites dos CAN, C106). **Aplicadas a 16/12/2026** na placa e no esquema.
- **Pendentes pequenos:**
  - **Espaçadores ≥ 10 mm** por baixo da placa: o J13 está em B.Cu e tem 6,6 mm de altura, ou 8,6 mm com a ficha.
  - **Firmware:** não desligar o Auto-MDIX do U4 (LAN8742A). Os pares de transmissão e receção chegam trocados ao J3 e só
    funciona com ele ligado, como vem por omissão.
  - **Compras:** lista acertada com a placa a 16/12/2026 (secção 5, ponto 10). Falta decidir o U3, o U8 e o U14, que estão sem stock.
- **Não aplicado:** a fase B e o desenho do interior do U3 em `desenho_u3.py`. O bloco resolveu de
  outra forma as ligações curtas do U1 e as vias de alimentação do U3; o estudo fica só como registo.

## 4. Auditoria de 13/12/2026 (porque se decidiu o que se decidiu)

**Auditoria** (células em conflito) e **Freerouting** (estratégia normal, mesmo cobre fixo):

| Placa | Auditoria (1 corrida) | Freerouting (por ligar) | Sinais que falham no Freerouting |
|---|---|---|---|
| Antes da troca das PWM | 53 | 45 | — |
| Antes da variante 1 | 40 | 38 (3 corridas) | 12: ETH ×4, RS485 ×4, CAN1_RX, RS232_TX, CAN2_SILENT, I2C1_SDA |
| Variante 1 (primeira versão) | 23–27 | 33 (incompleta) | não analisados: a corrida não gravou as pistas |
| Variante 1 aplicada (com C71/C72, GND e +3V3) | ver abaixo | 34 | 10: ETH ×4, RS485 ×4, REF_CLK_PHY, OSC_IN |
| Variante 1 + H1 (GPIO na fila de cima) | 8 | 32 | 10: ETH ×5, RS485 ×3, OSC_IN, GPIO4 |

A corrida da variante 1 sozinha foi interrompida na passagem 29 de 30; 33 é o melhor valor até aí.
Fica quase igual à variante 1 + H1 (32), o que aponta para que o ganho venha da variante 1 e não
da troca dos GPIO.

**Os valores da auditoria nesta tabela são de uma só corrida e não servem para comparar placas.**
Medida depois com 5 corridas por placa (células em conflito):

| Placa | 5 corridas | Mediana | Soma no canal U3/U6 |
|---|---|---|---|
| Antes da variante 1 | 35, 37, 37, 51, 66 | 37 | 42 |
| Variante 1, sem o +3V3 | 29, 29, 31, 48, 57 | 31 | 0 |
| Variante 1 com o +3V3 (B2) | 24, 28, 33, 41, 49 | 33 | 1 (fora da zona mexida) |

As medianas estão dentro do ruído; o que prova o ganho é a soma no canal. Estas corridas foram
feitas antes de se baixar o plano GND da In1, que não muda o espaço nas camadas de fora.

**Freerouting na placa com a variante 1 aplicada** (1 corrida, 14/12/2026, cerca de 60 min; saída em
`hardware/_copias/freerouting_variante1/`): a estratégia normal parou em 34 ligações por fazer
(antes da variante 1: 38; a mesma placa varia ±3). A melhor das 7 estratégias (`no-fanout`) parou em
28, e o DRC da placa importada conta 31:

- **10 de sinais:** ETH_MDC, ETH_MDIO, ETH_TX_EN, ETH_TXD0, REF_CLK_PHY (R94.1 → U4.14), RS485_DE ×2,
  RS485_TX, RS485_RX e OSC_IN.
- **21 de potência e planos:** +3V3 ×5, +5V ×4, VCC ×4, VIN ×2, LA ×2, SW2, SW3, 5V_PRE e SLOPE.

CAN2_SILENT, CAN1_RX, RS232_TX e I2C1_SDA falhavam antes e agora passam. OSC_IN e REF_CLK_PHY não
falhavam antes. É a base para a etapa da Ethernet e do RS485. As pistas do Freerouting têm 22 erros
de DRC (sobretudo furos demasiado próximos): não se importam sem rever.

Variantes rejeitadas: H2 (GPIO junto ao SW1) e H3 (GPIO intercalados com a Ethernet, 33).

**Decisões (Francisco, 13/12/2026):**
1. **Variante 1: aplicada a 13/12.** Desce o U6, C70–C77, FB4 e FB5 2 mm. Também desloca as pistas
   GND_CAN2 de cima e a área «auto:isolamento 2», baixa o topo de «auto:In1/In2 GND_CAN2» de
   153,8 para 155,8 e estende a região +5V da In2 com (124,9; 146,3)–(140,5; 148,3). Alarga o
   canal U3/U6 (era de 0,85 mm), onde falhava o CAN2_SILENT. Só disposição: o esquema não muda.
   As correções feitas ao aplicar estão na secção 3.
2. **H1 (mudar os GPIO de pino): não.** Na placa antes da variante 1 nenhum GPIO falhava. A diferença no
   Freerouting é de 12 para 10 sinais, dentro do ruído. Não compensa mexer outra vez no esquema.
3. **O difícil vai primeiro e à mão:**
   - o canto da Ethernet do U3: ETH_MDC, ETH_MDIO, ETH_TX_EN, ETH_TXD0, ETH_NRST;
   - a coluna U3/U7: RS485_DE, RS485_TX, RS485_RX.

   Falham em todas as variantes, e não há pinos alternativos: o RMII TXD0 só existe em PB12 e
   PC10, o TXD1 só em PB15, e o USART2 não tem outra opção útil no LQFP100.
4. O andar de potência do U1 (VIN, VCC, SW1–3, HB2, 5V_PRE, RT, LA) e as vias para os planos
   +3V3 e +5V fazem-se à mão ou por script, nunca pelo Freerouting.

**Aviso para o professor (não bloqueia):** o J13 (GPIO) está em B.Cu por baixo do L1. Os GPIO
passam pelo andar de potência para lá chegar. Com a In1 (GND) a blindar e sinais lentos, é
aceitável.

## 5. A seguir

1. ~~Aplicar a variante 1.~~ Feito a 13/12/2026 (secção 3).
2. ~~Plano para os sinais difíceis (Ethernet e RS485, secção 4, ponto 3).~~ Feito e aplicado a
   15/12/2026 (secção 3).
3. ~~Ligações aos planos (`prompt_vias_planos.md`).~~ Feito e aplicado a 15/12/2026 (secção 3). A massa do C71 e do C72 ficou
   feita com a zona do U6.
4. ~~Zona do U6.~~ Feito e aplicado a 15/12/2026 (secção 3).
5. **Lados isolados.** ~~RS485 e recuo dos planos GND_CAN1 junto ao J12.~~ Feito e aplicado a 16/12/2026 (secção 3). ~~CAN1, CAN2 e
   PWM, com as correções da `auditoria_datasheets.md`.~~ Feito e aplicado a 16/12/2026 (secção 3).
6. ~~Restantes sinais.~~ Feito e aplicado a 16/12/2026: 0 ligações por fazer.
7. ~~Ligações Kelvin do R10, resto do LM5177.~~ Feito a 15/12/2026 (secção 3).

**A partir daqui, a placa tem todas as ligações feitas. Próximos passos, por esta ordem:**

8. ~~Acabar a auditoria das peças.~~ Feito a 16/12/2026, com OK do avaliador: nenhuma pegada está errada. As peças e os datasheets
   estão na `auditoria_datasheets.md`, secção 4. Mudou o seguinte:
   - **C3:** de 47 µF para **22 µF / 100 V** no esquema e na placa (só o valor, com OK do professor). A 100 V, a série FK não tem
     47 µF em 8 mm, e uma peça de 10 mm não cabe entre o C1 e o C14. Panasonic EEE-FK2A220P, com a EEEFK2A220L como alternativa.
   - **C14:** Panasonic 16SVPC100M (100 µF, 16 V). **L2:** Bourns SRN6045TA-2R2Y, com a Sunlord SWPA6045S2R2NT como alternativa.
     Só mudou o `bom.csv`.
   - Os ficheiros anteriores estão em `hardware/_copias/antes_c3/`.
9. ~~Serigrafia.~~ Feito e aplicado a 16/12/2026, com OK do avaliador. Os avisos passaram de 337 para 3. Só mudou a serigrafia.
   - **Avisos que ficam:** 3 linhas do desenho do J3 (RJ45) junto à borda, porque o conector sai da placa. São aceites.
   - **Marcações:** pino 1 com ponto cheio em todos os conectores e CI, exceto no U2 e no U4 (não cabe; fica o triângulo da
     biblioteca); «+» no C3 e no C14; «K» (cátodo) no D2 e no D3; nome e função dos pinos em cada conector (o J3 só tem o nome). O
     texto do J13 e o nome da placa, «LASET Gateway v2 12/2026», leem-se do lado de baixo.
   - **TX e RX:** no **J10**, «3 TX GPS» e «4 RX GPS» são vistos do módulo GPS: o TX é a saída do módulo e entra na nossa placa. No
     **J7**, «1 TX OUT» e «2 RX IN» são vistos da nossa placa: o pino 1 é saída e o 2 é entrada.
   - **Tamanho do texto:** 1,0 mm, ou 0,8 mm onde não cabia, com traço de 0,15 mm ou mais. A altura mínima no `.kicad_pro` baixou de
     1,0 para 0,8 mm; mais nenhuma regra mudou.
   - **Textos por cima de vias tapadas pela máscara (aceites):** CANL (J4), FALHA (J11), «GPS», «3 TX GPS» e «5 PPS» (J10).
   - **29 referências escondidas na serigrafia por falta de espaço** (continuam na camada Fab). Em cima: C45, C63, C71, C72, C112, C113,
     C114, R30, R97, H1, H2. Em baixo: C4, C15, C20, C25, C32, C38, C39, C44, C87, C92, C95, R2, R4, R20, R33, R36, R62, Y3.
   - A placa e o `.kicad_pro` anteriores estão em `hardware/_copias/antes_serigrafia/`.
10. **Lista de compras.** Feita a 16/12/2026; **falta o OK do avaliador**. Não se mexeu na placa nem no esquema, e nada foi encomendado.
    - **`hardware/bom/bom.csv`:** igual à placa em referência, valor e pegada: 0 diferenças (eram 24). Confirmar com o
      `compara_bom.py`. Todas as peças têm a referência completa.
    - **`hardware/bom/lcsc.csv`:** novo, com código LCSC, stock, preço, quantidade para 2 placas montadas e alternativas, com a data da
      consulta. O antigo ficou em `lcsc_placa_antiga.csv`. O `gerador/jlcpcb.py` já não lê este formato (e não se deve correr).
    - **Sem stock, por decidir** (as trocas são só proposta):
      - **U3** (STM32H563VIT6): nem LCSC, nem DigiKey, nem loja da ST. Proposta: STM32H563VGT6, com os mesmos pinos e 1 MB de Flash
        em vez de 2 MB.
      - **U8** (MAX3227EEAE+): sem stock na LCSC, mas **262 un. na DigiKey** (segunda volta): já não é preciso trocá-lo pelo
        TI TRS3227EIDBR.
      - **U14** (ADuM6401ARWZ): a DigiKey espera 37 un. a 28/12/2026. Proposta: ADUM6401CRWZ, a mesma peça com canais de 25 Mbit/s.
    - **Stock baixo na LCSC, mas há na DigiKey:** C3, J3 e Q1 a Q4. Os cristais Y1 e Y2 não existem na LCSC; também há na DigiKey.
    - **C1 e C2:** Samsung CL32B475KCVZNWE. A 60 V ficam com cerca de 1,3 µF cada. A curva desta referência exata não está publicada;
      o valor vem da CL32B475KCVZW6, da mesma série.
    - **J2:** só serve a barra do tipo B (hanxia TP-ZQ, C42453971). A TP-YQ é espelhada.
    - **Os stocks mudam:** repetir a consulta no dia da encomenda.
    - **Segunda volta (16/12/2026): Mouser, DigiKey e Farnell.** Relatório completo em
      [`docs/compras_lojas_v2.md`](compras_lojas_v2.md); **à espera da resposta do avaliador**. Ficheiros novos:
      `hardware/bom/lojas.csv` (81 originais, 43 propostas, 3 embalagens diferentes e 7 reservas) e
      `hardware/bom/carregar_mouser.csv`, `carregar_digikey.csv` e `carregar_farnell.csv` (para as ferramentas de listas das lojas).
      Com as trocas propostas, a DigiKey cobre tudo exceto o **U3** e o **U7**. A Mouser e a Farnell não abriram à leitura automática:
      no `lojas.csv` estão todas «por confirmar». Custo para 2 placas: cerca de 386 € sem IVA só em peças, ou 419 a 434 € na JLCPCB
      com montagem (sem fabrico nem portes).
    - **Falta fazer, por esta ordem:**
      1. **Resposta do avaliador** ao relatório da segunda volta.
      2. **Decisões do professor** sobre as trocas da tabela «Precisam do professor» (secção 3 do relatório): U3 → VGT6, U14 → CRWZ,
         C1/C2, C7, C14, C15, C50, C107/C108, D2 → SK510C, D7/D8, D9/D10 e Y3 → ABS07.
      3. **Decisões do Francisco** sobre a tabela «O Francisco decide»: J2 (Würth 61000418221), C4, C5, C9, C25/C43, 1 µF, 10 µF 1206,
         10 nF / 4,7 nF, as 15 resistências Yageo, as Panasonic ERJ, R2 e R3.
      4. **Confirmar à mão** (secção 5 do relatório): stock do U3 e do U7 na Mouser e na Farnell (procurar também a VGT6); U14 na
         Mouser e CRWZ na DigiKey; U8 na DigiKey; capacidade à tensão de trabalho de C7, C15, C60 e C107 (Murata no SimSurfing,
         pedir a curva à Yageo); C14 original se der para esperar por 28/12; portes no carrinho de cada loja.
      5. **Carregar as listas** nas ferramentas da DigiKey, Mouser e Farnell (secção 6 do relatório), exportar o resultado e preencher
         os «por confirmar» do `lojas.csv`. **Não passar a lista para o carrinho:** originais e alternativas estão em linhas
         separadas e ficariam compradas a dobrar.
      6. **Escolher entre (a) peças nas lojas e (b) JLCPCB com montagem.** Em (b), a JLCPCB não tem stock de J3, U8, U14 e Y1/Y2.
      7. Depois das decisões: passar as trocas aprovadas para o `bom.csv` (e para o esquema e a placa, se mudar algum valor ou
         pegada), correr o `compara_bom.py` (tem de dar 0 diferenças) e repetir a consulta de stock no dia da encomenda.
11. **Última revisão e Gerbers:** todas as verificações outra vez, PDF do esquema novo (o atual não tem a R97 nem o C3 de 22 µF), Gerbers,
    furação e ficheiro de posições, e vê-los num visualizador antes de encomendar.

**Depois de cada etapa:** `drc_resumo.py`, `largura_5v.py`, `isolamento.py` e `anel.py`, as regras da secção 3 e a
prova da placa inteira (secção 1). Já não se corre o `auditoria.py` 5 vezes.

**Pendentes de documentação:**
- a tabela de pinos de `hardware/README.md` (linha ~300, ainda diz TIM1) e a secção das PWM
  (~341);
- o README do firmware (TIM15 + TIM4);
- confirmar os pinos no CubeMX.

Também falta o executor medir os comprimentos e as vias dos pares Ethernet, só leitura:
TX 14,97 / 16,40 mm, com 2 vias cada; RX 11,87 / 13,53 mm (o RXP mudou com o desvio do J3.3), RXP com
3 vias e RXN com 1.

### Firmware: port para o STM32H563 (por fazer; verificado a 20/12/2026)

O firmware (`firmware/`) **ainda é para o STM32H743ZIT6 (LQFP-144)** e não serve para esta placa.
O `CMakeLists.txt`, a HAL, o startup e o `STM32H7_FLASH.ld` são do H7, e os relógios estão a 480 MHz
(o H563 só vai até 250 MHz). Nem compila para o U3. Os módulos sem hardware (encaminhamento, COBS,
CRC, ISO-TP, NMEA, configuração e os testes no PC) não dependem do chip e ficam como estão.

**Pinos: firmware contra a placa atual** (lidos do U3 em `laset_gateway.kicad_pcb` e `mcu.kicad_sch`):

| Função | No firmware | Na placa | Estado |
|---|---|---|---|
| CAN1 / CAN2 RX, TX | PD0/PD1, PB5/PB6 | igual | certo |
| ETH REF_CLK, MDIO, CRS_DV, MDC, RXD0, RXD1 | PA1, PA2, PA7, PC1, PC4, PC5 | igual | certo |
| ETH TX_EN, TXD0, TXD1 | PG11, PG13, PB13 | **PA5, PC10, PB15** | mudar |
| ETH_NRST (reset do U4) | não usado | **PD7** | acrescentar |
| PWM1, PWM2, PWM3 | TIM1: PE9, PE11, PE13 | **TIM15_CH2 PE6, TIM15_CH1 PE5, TIM4_CH2 PB7** | mudar |
| PWM_FALHA | PE15 (TIM1_BKIN) | **PE3 (TIM15_BKIN)** | mudar |
| RS232 | USART2: PD5/PD6 | **PC6/PC7 (USART6)** | trocado |
| RS485 | USART6: PC6/PC7, DE em PG8 | **PD5/PD6, DE em PD4 (USART2)** | trocado |
| GPS | UART7: PE7/PE8 | igual | certo |
| I2C1 SCL, SDA | PB8, PB9 | igual | certo |
| I2C2 SCL, SDA | PB10, PB11 | **PB10, PB12** | mudar |
| I2C1_PWR, I2C2_PWR | PE5, PE6 | **PA8, PA9** | mudar (ver aviso) |
| CAN1_SILENT, CAN2_SILENT | PG2, PG3 | **PC12, PB4** | mudar |
| PG_5V, PG_3V3 | PF2, PF3 | **PE10, PE12** | mudar (o LQFP-100 não tem porta F) |
| LED | PB0 | igual | certo |
| GPIO1–6 | não usados | PD12–PD15, PC8, PC9 | por decidir |

**Aviso:** o último commit do firmware (1e4ec1f, «em curso») liga a alimentação dos sensores I2C em
PE5/PE6. Na placa nova, esses pinos são as saídas PWM2 e PWM1.

**Outras coisas a mudar no port:**
- **Relógios:** cristal de 25 MHz (Y1), PLL para ≤ 250 MHz; recalcular o relógio do FDCAN
  (1 Mbit/s + 8 Mbit/s com BRS) e o prescaler das PWM (TIM15 e TIM4, 50 Hz com 0,5 µs). O PWM3 (TIM4) não
  tem break: pará-lo por firmware na interrupção do break do TIM15.
- **Configuração na flash** (`flash_config.c`): no H5 os setores são de 8 KB, a escrita é de 128 bits e o
  erro de ECC chega por NMI, não por BusFault. Com o **STM32H563VGT6** (proposta por falta de stock), só há
  1 MB e o banco 2 começa em 0x08080000.
- **Memória, cache e MPU:** o H5 não tem as zonas D1/D2/D3 do H7; rever o linker e os buffers da Ethernet.
- **Datasheets:** não desligar o Auto-MDIX do U4 (os pares chegam trocados ao J3); o LSE (Y3, 32,768 kHz)
  pode precisar da excitação «médio alta» ou superior.
- **`firmware/testes/pinos.py`:** ainda compara com `hardware/gerador/folha_mcu.py` (a tabela do H743);
  tem de passar a ler o esquema novo.
- **README do firmware e placa de desenvolvimento:** passar de NUCLEO-H753ZI para NUCLEO-H563ZI e
  confirmar que os pinos acima estão livres nela (consola no VCP).

Ordem sugerida: `placa.h`, `stm32h7xx_hal_msp.c` (→ H5) e `pinos.py` a ler o esquema atual; depois os
relógios, a flash, a memória e a Ethernet; por fim compilar e testar na NUCLEO-H563ZI.

## 6. Montar o ambiente noutro PC

1. KiCad 10.0.x (tem o Python com pcbnew, numpy e PIL).
2. Git Bash (para o `freerouting_teste.sh`).
3. Freerouting: descarregar `freerouting-cli` v2.6.0 (Windows, nativo, sem Java) de
   https://github.com/freerouting/freerouting/releases e extrair para
   `%USERPROFILE%\ferramentas_ext\freerouting\cli\`, ou definir `FREEROUTING` com o caminho do
   `.exe`.
4. `git pull` no ramo `feedback-stor-v2`. A pasta `hardware/_copias/` não está no git: faz uma
   cópia de segurança nova antes de gravar. As ferramentas do avaliador estão em
   `hardware/ferramentas/avaliador/`. Os datasheets estão no ramo **temporário** `datasheets-temp`: descarregá-los para uma
   pasta fora do projeto, com
   `git clone -b datasheets-temp --single-branch https://github.com/FranciscoLiquito19/LASET.git laset-datasheets`.
   Nunca juntar esse ramo aos outros; quando já não fizer falta: `git push origin --delete datasheets-temp`.
5. Teste rápido: `python drc_resumo.py ../laset_gateway.kicad_pcb` deve dar 0 erros graves, 0 avisos e
   0 ligações por fazer. Se der 128, essa cópia do git ainda não tem as correções dos datasheets nem as últimas ligações; se der 141, também não tem o RS485 nem o recuo
   do J12; se der 166, também não tem a zona do U6; se der 256, também não tem as ligações aos planos; se der 278, também não tem o rearranjo do U2; se der 310, também não tem o andar do U1; se der 319, também não tem as peças em falta; se der 451, também não tem o bloco Ethernet + RS485.

## 7. Como começar num chat novo

- **Avaliador:**
  > Lê `docs/passagem_pcb_v2.md` e `docs/prompt_vias_planos.md`. És o avaliador. Corre o
  > `drc_resumo.py`, o `largura_5v.py`, o `isolamento.py` e o `anel.py` na placa para ver o estado real. Depois diz-me em que
  > ponto da secção 5 estamos e o que mando ao executor.
- **Executor:**
  > Lê `docs/prompt_vias_planos.md` e as secções 1–5 de `docs/passagem_pcb_v2.md`. És o
  > executor. Faz o primeiro ponto por fazer da secção 5 numa cópia e mostra-me o DRC, as
  > medições, a prova da placa inteira e uma imagem antes de passar para a placa real. Não
  > reabras as decisões da secção 4. Sem commits.
