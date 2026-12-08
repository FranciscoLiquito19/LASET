# Encomendar a placa na JLCPCB

Ficheiros desta pasta (gerados a partir do desenho; ver o fim):

| Ficheiro | Para quê |
|---|---|
| `laset_gateway_gerbers.zip` | fazer a placa nua (cobre, máscara, serigrafia, furos) |
| `laset_gateway_bom_jlcpcb.csv` | lista de material com o código LCSC de cada peça, para a montagem |
| `laset_gateway_posicoes.csv` | posição, face e rotação de cada peça, para a montagem |

## 1. Placa

Em jlcpcb.com, "Order now", carregar `laset_gateway_gerbers.zip`. O site lê o tamanho
(70 × 70 mm) e as 6 camadas. Escolher:

| Opção | Valor | Porquê |
|---|---|---|
| Layers | 6 | ordem: F.Cu, In1 (GND), In2 (+3V3 e sinais lentos), In3, In4, B.Cu |
| PCB Thickness | 1,6 mm | |
| Specify Stackup | **a escolher** (pilha de 6 camadas da JLCPCB) | a placa foi desenhada com a pilha de 4 camadas JLC04161H-7628; a espessura do pré-impregnado entre F.Cu e In1 muda na de 6 camadas, e com ela a impedância dos pares Ethernet (0,22 mm em F.Cu). Confirmar a largura no calculador de impedância da JLCPCB para a pilha escolhida antes de encomendar |
| Surface Finish | ENIG | pads planos, melhor para o LQFP-144 e os QFN de passo 0,5 mm |
| Via Covering | Epoxy Filled & Capped | as vias de sinal não tocam em pads (regra do DRC), mas as vias térmicas dos pads expostos (LM5177, LAN8742A, TPS62162) estão dentro do pad e a TI pede-as cheias e tapadas (pode ter custo extra) |
| Outer / Inner Copper | 1 oz / 0,5 oz | valores normais da pilha |
| Quantidade | 5 (mínimo) | |

## 2. Montagem (PCBA)

Ativar "PCB Assembly":

- **PCBA Type: Standard, Assembly Side: Both sides.** A placa tem peças nas duas faces
  (cerca de metade em baixo: o STM32H743, os isoladores, L1, a cadeia de entrada e a
  maior parte dos passivos). A montagem Economic só faz uma face.
- **Edge Rails/Fiducials: Added by JLCPCB.** Os conectores estão no bordo (J1, J3 e os JST
  a menos de 0,5 mm) e a placa não tem marcas fiduciais; com os trilhos a JLCPCB põe as
  fiduciais nos trilhos e a máquina segura a placa sem tocar nas peças.
- **Quantidade montada: 2** chega para os ensaios.
- Carregar `laset_gateway_bom_jlcpcb.csv` como BOM e `laset_gateway_posicoes.csv` como CPL
  (a coluna Layer diz Top ou Bottom).

Na página seguinte o site mostra cada peça com o código LCSC. Confirmar que nenhuma ficou
"out of stock" (o stock muda; foi visto a 26/11/2026). A peça com menos margem é o
MAX3227EEAE+ (U8, 9 unidades em stock).

Depois aparece a pré-visualização da placa com as peças: **verificar a rotação de cada peça
polarizada** (circuitos integrados, díodos, LED, condensadores eletrolíticos, MOSFET). O
ponto ou chanfro do pino 1 da peça tem de coincidir com a marca na placa. As bibliotecas
do KiCad e da JLCPCB nem sempre usam a mesma rotação de referência; quando não coincide,
roda-se a peça ali mesmo, na pré-visualização.

Já não há peças de furo passante: os conectores são todos SMD (JST PH SM4, RJ45 Pulse
JXD6-0001NL) e montam-se na mesma passagem.

## 3. Peças que não estão na JLCPCB

| Ref. | Peça | Onde |
|---|---|---|
| U14 | ADuM6401ARWZ (isolador do PWM) | DigiKey ou Mouser; soldar à mão (SOIC-16 largo, fácil) ou usar "Global Sourcing" da JLCPCB, que a compra e monta |
| J1 | Molex Micro-Fit 3.0 0436500224 (SMD vertical com patilhas) | DigiKey ou Mouser; soldar à mão (na LCSC há o 0436500225, C122425, com o mesmo footprint) |
| J2 | barra SMD 1x6 de 2,54 mm (SWD) | só para depurar; soldar à mão |

Substituições feitas por falta de stock (mesmo footprint e valores equivalentes):

- L2: Sunlord SWPA6045S2R2MT (2,2 µH, 6 × 6 mm) no lugar do Bourns SRN6045TA-2R2M.
  Confirmar que os pads do footprint servem (os dois são 6 × 6 mm).
- Y1, Y2: Yangxing X322525MMB4SI (25 MHz, 10 pF, 3225) no lugar do CTS 425F22A025M0000.
- R41 a R44: 62 Ω 1 % no lugar de 60,4 Ω (124 Ω no total por barramento CAN, dentro
  dos 100 a 130 Ω da norma). Já está assim no esquema.

## Gerar outra vez

Se a placa ou o esquema mudarem, a partir de `hardware/`:

```sh
python3 -I gerador/fabrico.py   # Gerbers e posições
python3 -I gerador/jlcpcb.py    # lista de material com os códigos LCSC
```

Os códigos estão em `hardware/bom/lcsc.csv`; para trocar uma peça basta mudar a linha.
