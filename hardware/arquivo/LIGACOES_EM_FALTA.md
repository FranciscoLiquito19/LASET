# Ligações em falta na placa de 70 × 70 mm

> **Concluído a 8/12/2026.** Todas as ligações estão feitas na placa de 6 camadas, que é
> agora a `hardware/laset_gateway.kicad_pcb`. Este guia fica como registo da placa de 4
> camadas (guardada em [`placa_4camadas/`](placa_4camadas/)).

Estado a 7/12/2026 (branch `pcb-compacta`, já no formato do KiCad 10): faltam **22
ligações**; os 4 afastamentos que havia (pista XO junto ao Y2) acabaram com o footprint do
cristal do KiCad 10. O resto está encaminhado e verificado pelos scripts. Este guia é para
acabar à mão no KiCad 10, com o router interativo.

![Mapa das ligações em falta](ligacoes_em_falta.png)

O mapa mostra cada ligação a magenta, com o número da tabela.

## Antes de começar

- **Não correr `rotear.py` nem `pcb.py`:** refazem a placa de raiz e perdem-se as pistas.
- Abrir `hardware/laset_gateway.kicad_pro` no **KiCad 10** (os ficheiros já estão no formato
  dele; o KiCad 9 e anteriores não os abrem). Não é preciso "Atualizar footprints a partir
  da biblioteca": já foi feito, e o DRC não deve mostrar avisos de biblioteca.
- `Inspecionar > Verificador de Regras de Desenho`, com "Preencher todas as zonas antes de
  executar o DRC" ativo, e `Executar DRC`: cada ligação aparece no separador "Itens
  desconectados" e um clique leva lá. A janela pode ficar aberta ao lado.
- `Rotear > Configurações do Roteador Interativo...`: modo **Contornar** (não mexe em nada
  do que já existe). Passar a **Empurrar** só nas ligações em que o guia o diz (ex. 19).
- As larguras e vias vêm das classes de redes: na barra de cima deixar "Pista: use a
  largura netclass" e "Via: use os tamanhos netclass".
- Vista (painel `Aparência` à direita): em `Camadas` esconder a camada `GND` (In1, o plano
  cheio de GND tapa tudo) e as Fab e Courtyard; em `Objetos`, `Zonas` com opacidade
  perto de 25 %; em baixo, "Camadas inativas: Dim", para só a camada ativa ficar viva.

## Teclas

| Tecla | Ação |
|---|---|
| `X` | começar uma pista no pad ou na pista por baixo do cursor |
| `V` | durante a pista: põe uma via e muda de camada |
| `/` | muda a forma do canto (45° antes ou depois) |
| `Backspace` | desfaz o último troço |
| `D` | arrastar uma pista (empurra as outras) |
| `PgUp` / `PgDn` | camada F.Cu / B.Cu (In2 é a camada `PWR`) |
| `B` | voltar a encher as zonas |
| `Esc` | acaba a pista (os troços já clicados ficam) |
| `Ctrl+Z` | desfaz |
| `Ctrl+F` | procura uma peça pela referência (ex. U3) |

## Regras a respeitar

- **As pistas bloqueadas não se mexem** (cadeado): portas dos MOSFET, bootstrap, ligações
  Kelvin, pares Ethernet, RMII e saídas do STM32. O router não as empurra.
- **In2 (`PWR`) só para sinais lentos** (GPIO, I2C, UART, PWM, NRST). Nunca VIN, SW1, SW2,
  +5V, Ethernet, RMII, CAN, RS485 nem portas.
- **GND e +3V3 ligam por via:** uma via de GND desce ao plano de In1 e uma de +3V3 ao plano
  de In2. Não é preciso levar pista até ao sítio que o DRC aponta.
- **Vias fora dos pads** (regra do DRC) e 0,4 mm ao contorno da placa.

## As 22 ligações

Coordenadas como o KiCad as mostra (mm). "Fácil": uma via ou uma pista curta. "Média":
é preciso empurrar pistas vizinhas. "Longa": mais de 10 mm.

| # | Rede | x / y | O que falta ligar | Como | Dificuldade |
|---|---|---|---|---|---|
| 1 | +3V3 | 161,7 / 77,5 | C42 pino 1 (B) e uma via a 0,8 mm | Pista curta em B.Cu do pad à via. | Fácil |
| 2 | +3V3 | 123,0 / 97,3 | pista e via a 1,1 mm (B) | Ligar a via à pista em B.Cu. | Fácil |
| 3 | +3V3 | 151,5 / 72,4 | via e pista em F a 2,8 mm | Pista em F.Cu, ao lado do C21. | Fácil |
| 4 | +3V3 | 163,0 / 84,4 | U4 pino 9 (F) | Via nova encostada ao pino 9 (desce ao plano de +3V3 em In2), em vez de ir até à via que o DRC aponta. | Média |
| 5 | +5V | 106,3 / 99,3 | U5 pino 3 (B) e pista de +5V a 3,7 mm | Pista em B.Cu (classe P5V, 0,6 mm). | Fácil |
| 6 | CANH1 | 111,0 / 112,9 | D4 pino 1 e U5 pino 14 (B), 4,3 mm | O pad 2 do D4 está no caminho: dar a volta pela esquerda, ou rodar o D4 para -90° (os pinos 1 e 2 ficam por baixo dos pinos 14 e 13 do U5) e refazer as duas. | Média |
| 7 | CANL2 | 127,8 / 109,7 | JP2 pino 2 (F) e U6 pino 13 (B), 1,1 mm | Via junto ao pino 13 do U6. | Fácil |
| 8 | VCAP | 153,7 / 88,2 | U3 pino 71 e a pista do pino 106, 19 mm | Os dois VCAP do STM32 estão unidos no esquema: pista de 0,3 mm em F.Cu ou B.Cu à volta do MCU. | Longa |
| 9 | RS485_A | 139,4 / 111,2 | D6 pino 1 e U7 pino 13 (B), 5 mm | Classe BUS (0,3 mm, 0,2 mm de afastamento); empurrar o que estiver entre os dois. | Média |
| 10 | GND | 122,6 / 76,4 | U1 pino 10 (F) | Pista curta em F.Cu do pino 10 a direito **para cima**, até ao pad exposto do U1 (GND, 0,7 mm). Por baixo do pino não cabe via: estão lá as pistas de VCC. Testado: 21 em falta, sem erros novos. | Fácil |
| 11 | GND | 153,7 / 78,2 | U3 pino 51 (B) | Via junto ao pino; lado direito do MCU, apertado. | Média |
| 12 | GND | 152,5 / 81,8 | Y2 pino 4 (F) | Via junto ao pad. | Fácil |
| 13 | GND | 155,8 / 81,5 | C44 pino 2 (F) | Via junto ao pad. | Fácil |
| 14 | GND | 149,0 / 76,2 | R60 pino 2 (F) | Via junto ao pad. | Fácil |
| 15 | GND | 134,8 / 90,7 | U3 pino 107 (B) | Via junto ao pino. | Fácil |
| 16 | GPS_TX | 119,4 / 87,1 | R81 pino 1 (F) e U3 pino 59 (B), 35 mm | Sinal lento: pode ir por In2 (PWR) na maior parte do caminho. | Longa |
| 17 | I2C2_SDA | 153,7 / 87,8 | U3 pino 70 (B) e a pista em In2, 10 mm | Via a partir do pino e seguir por In2 ou B.Cu. | Média |
| 18 | NRST | 162,7 / 80,5 | U4 pino 15 (F) e a pista de NRST em In2, 21 mm | Sinal lento: via perto do U4 e In2 até à pista que já existe. | Longa |
| 19 | PG_3V3 | 140,3 / 62,4 | U2 pino 8 (B) e a pista de PG_3V3, 6 mm | Empurrar o SW3 e as pistas de +5V à volta do U2 (classe P5V, 0,2 mm). | Média |
| 20 | PG_5V | 121,1 / 76,4 | U1 pino 7 (F) e R9 pino 2 (B), 5,4 mm | Via logo abaixo do pino 7 e seguir em B.Cu. | Fácil |
| 21 | VIN | 115,3 / 74,5 | C108 pino 1 e R1 pino 1 (F), 3,7 mm | Classe HV (0,8 mm); junto às peças de potência o afastamento é 0,15 mm. | Média |
| 22 | VIN | 139,8 / 55,0 | tronco de VIN: pista em B junto ao C3 e pista em F, 30 mm | Passar de B.Cu para F.Cu com 2 vias de 0,6/0,3 mm lado a lado (1,6 A); é a entrada de potência, pista de 0,8 mm. | Média |

Sugestão de ordem: primeiro as fáceis (10 a 15, 20, 7, 1, 2, 3, 5), depois as médias e por
fim as longas (16, 18, 8).

Se o DRC mostrar uma 23.ª ligação, `CAN2_RX` entre dois restos de pista em B.Cu, em
(144,6 / 89,5) e (131,1 / 91,8): no KiCad 10.0.6 usado nos scripts não aparece, mas
apareceu num relatório de outro PC. Liga-se com uma pista de cerca de 14 mm (sinal lento:
pode ir por In2, a camada `PWR`).

## No fim

1. `B` para encher todas as zonas.
2. DRC: 0 erros e 0 ligações em falta.
3. `Ferramentas > Limpar Pistas e Vias…` só com "Apagar pistas desconectadas numa
   extremidade" e "Exclua as vias conectadas em apenas uma camada", para os restos do
   encaminhamento automático; voltar a correr o DRC.
4. Gravar, commit e push no `pcb-compacta`, e avisar: corro a auditoria e o kicad-happy e
   gero os Gerbers, as posições, a BOM da JLCPCB e o PDF da placa.
