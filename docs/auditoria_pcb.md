# Auditoria da PCB (30 de novembro de 2026)

Placa auditada: `hardware/laset_gateway.kicad_pcb` no commit `fcdb030` (100 × 100 mm, 4 camadas,
encaminhamento todo por programa). Medições feitas com o `pcbnew` do KiCad 7 (DRC, comprimentos
por rede e por camada, distâncias pad a pad e plano de referência amostrado a 0,5 mm).

**Conclusão:** a placa está toda ligada (0 ligações em falta) e passa o DRC; só ficam 24 avisos
de serigrafia junto ao bordo. Mas o andar de potência e vários pontos de integridade de sinal não
estão prontos para fabrico. Entretanto o docente pediu uma placa de **70 × 70 mm, com
componentes SMD nos dois lados**, por isso a placa vai ser refeita de raiz e esta auditoria
serve de lista do que **não** se pode repetir. O prompt para essa refação está em
[`prompt_pcb_70x70.md`](prompt_pcb_70x70.md).

## O que está bem

- 4 camadas: F.Cu sinal, In1 GND (uma só área contínua), In2 3,3 V / 5 V, B.Cu sinal.
- 204 componentes, 0 ligações em falta, DRC sem violações de afastamento, courtyard ou furos.
- Faixa de isolamento sem cobre em todas as camadas; lados isolados separados por 2,5 mm.
- Proteções ESD junto aos conectores; regras dentro das mínimas da JLCPCB.

## Crítico: andar de potência do LM5177

Causa principal: no LM5177 os pinos do buck (CSB, CSA, SW1, HB1, HO1, LO1) ficam numa ponta da
fila e os do boost a seguir. Na placa, a perna buck (Q1/Q2) estava do lado oposto, com a porta
virada para fora.

| # | Problema | Medido | Objetivo |
|---|---|---|---|
| 1 | Comando das portas | HO1 52 mm (49 em B.Cu), LO1 24 mm, HO2/LO2 ≈ 17 mm, todos 0,2 mm | ≤ 10 mm, ≥ 0,4 mm, com o retorno (SW ou massa) ao lado |
| 2 | Condensadores de bootstrap C8/C10 | 12–17 mm do U1, HB1 por vias | ≤ 3 mm dos pinos HB/SW |
| 3 | Medição de corrente | R10 a ~15 mm do U1; CSA 22 mm e CSB 15 mm por caminhos diferentes; ligações ao R10 pela In2 | par na mesma camada, Kelvin no R10, filtro junto ao U1 |
| 4 | Pino VIN do LM5177 | condensador mais próximo a 31 mm; 30 mm de pista na In2 | 100 nF / 100 V junto ao pino |
| 5 | Nós de comutação na In2 | SW1 (10 mm), LA (30 mm) e VIN (30 mm) no plano de 3,3 V | nenhum |
| 6 | Retornos de alta corrente | condensadores de entrada/saída com 1 via de 0,3 mm; Q2/Q4 com 3; só 1 × 22 µF na saída do boost | ≥ 4 vias por pad, ilha de massa em F.Cu; capacidade de saída conforme o EVM |

## Importante

| # | Problema | Medido |
|---|---|---|
| 7 | Desacoplamento | TPS62162 com a entrada a 7,6 mm; STM32 VDD 6, 17, 121, 131, 143/144 sem 100 nF próprio (8–17 mm); VCAP a ~9 mm; MAX3227E sem 100 nF local; VISO dos ADM3057E a 7–10 mm |
| 8 | Pares Ethernet | ~15 % acoplados; RXN pela In2 e RXP não (16,9 vs 21,0 mm); TXN com 3 vias |
| 9 | RMII | REF_CLK de 50 MHz com ~67 mm e 4 vias, sem resistência série; MDC, RXD1 e CRS_DV com 10–17 mm sobre fendas da In2 |
| 10 | CAN e RS485 | CANH/CANL e A/B em camadas diferentes; In2 vazia por baixo dos lados isolados (B.Cu sem referência) |
| 11 | Isoladores com alimentação integrada | sem capacidade de costura entre os lados (AN-0971 da ADI): risco de emissões |

## Menor

- Cristal do MCU: OSC_OUT com 2 vias e um troço em B.Cu.
- 13 referências de serigrafia escondidas e 24 avisos de serigrafia no bordo.
- A caixa do contorno mede 100,1 mm (inclui a largura da linha): confirmar as cotas.

Não verificados: dissipação térmica, impedância do empilhamento, footprint do LM5177 contra o
desenho DCP0038 (já pendente no README do hardware).

## Ferramentas de apoio

- ProtoFlow (protoflow.ai): ferramenta de desenho com IA, gratuita e que lê KiCad, mas muito
  recente (2026) e sem avaliações independentes. Não serve como revisão principal.
- Para a placa nova: DRC do KiCad com as regras da JLCPCB, DFM gratuito da JLCPCB sobre os Gerbers,
  comparação com os layouts de referência (EVM do LM5177, LAN8742A) e um script de auditoria
  que meça os pontos acima (pedido no prompt).
