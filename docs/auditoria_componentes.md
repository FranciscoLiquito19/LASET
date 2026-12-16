# Auditoria de componentes em falta no esquema

15/12/2026. Feita sobre o esquema v2 (`hardware/laset_gateway.kicad_sch`) e a placa do commit `8714896`.

**Método:** lista de ligações exportada do KiCad, lida pino a pino nos 9 circuitos integrados e
comparada com o texto e as figuras dos datasheets. Na placa, mediu-se a distância em linha reta de cada
pino de alimentação ao condensador mais próximo.

## 1. Peças em falta (acrescentar)

**Aplicado a 15/12/2026** no esquema e na placa, as quatro. A coluna «Hoje» descreve o estado anterior.

| Peça nova | Onde | O que o datasheet diz | Hoje |
|---|---|---|---|
| C112, 100 nF | U7 (ADM2582E), entre os pinos 2 e 1 | 100 nF + 10 nF entre os pinos 2 e 1 (tabela 10 e figura 35) | nada; o 100 nF mais próximo está a 4,9 mm e é do U4 |
| C113, 10 nF | U7, entre os pinos 2 e 1 | idem | nada |
| FB7, ferrite | U7, entre o VISOOUT (12) e o VISOIN (19) | o VISOIN liga ao VISOOUT através da ferrite L1 (p. 17 e figura 35) | ligação direta (`VISO_485`); só existe a ferrite da massa (FB6) |
| C114, 100 nF | U14 (ADuM6401), entre os pinos 1 e 2 | 100 nF + 10 µF nos pinos 1 e 2, a menos de 2 mm, e mais um condensador nos pinos 7 e 8 (figura 27) | só o C103 (10 µF) no pino 1; o C104 (100 nF) está no pino 7 |

Com a FB7, a rede `VISO_485` divide-se em duas: C82 e C83 ficam do lado do pino 12; C84 e C85 ficam do
lado do pino 19. É o que os dois ADM3057E já têm.

## 2. Ligação a corrigir

**Aplicado a 15/12/2026** no esquema e na placa: U1.22 e U1.23 estão em GND e a R13 ficou.

**U1 (LM5177), pinos 22 (ISNSN) e 23 (ISNSP).** O IMONOUT está ligado ao VCC, o que desliga o medidor de
corrente de saída. Nesse caso, o datasheet manda ligar o ISNSN à massa (tabela 4-1, repetido na linha do
ISNSP). No esquema, estão ligados à R13 (+5V e 5V_PRE). Sem o medidor, a R13 não serve para nada, mas
também não prejudica.

Proposta: pinos 22 e 23 a GND; a R13 fica. Tem de se decidir antes da etapa do U1. A proteção contra
curto-circuito não depende disto: usa a R10 (CSA/CSB).

## 3. Recomendações (decidir; a placa funciona sem elas)

| Ponto | O que o datasheet diz | Hoje |
|---|---|---|
| Carga mínima do U14 | 10 mA no VISO; com menos pode haver ruído e, em alguns casos, dados errados | só os 10 kΩ da R90 (0,3 mA) e o que se ligar ao J11. Uma resistência de 330 Ω entre VISO_PWM e GND_PWM resolve (33 mW). **Aplicado a 15/12/2026**: R96 |
| Ferrite na alimentação analógica do U4 (LAN8742A) | a figura 3-23 mostra uma, antes do VDD1A, do VDD2A, das 49,9 Ω e dos magnéticos; a figura 3-21 não a mostra | não há |
| Valor da FB6 e da FB7 | cerca de 2 kΩ entre 100 MHz e 1 GHz | a FB6 era de 600 Ω a 100 MHz. **Aplicado a 15/12/2026**: FB6 e FB7 são a Murata BLM18HE152SN1D, 1,5 kΩ a 100 MHz e a 1 GHz, 500 mA ([datasheet](https://docs.rs-online.com/b59e/A700000008507985.pdf)) |
| Valor da FB2 à FB5 (CAN) | cerca de 2 kΩ entre 100 MHz e 1 GHz (p. 25); a placa de avaliação usa 1,8 kΩ e também a BLM18HE152SN1D (UG-1372) | eram de 600 Ω a 100 MHz. **Aplicado a 16/12/2026**: BLM18HE152SN1D, como a FB6 e a FB7 |
| Capacidade de costura do U7 | necessária para a classe B de emissões (figura 35) | não há; já estava registado como risco em `auditoria_pcb.md` |

## 4. Condensadores que existem mas estão longe do pino

Não é preciso mudar o esquema. Corrigir na etapa de cada zona, se houver espaço.

| Pino | Condensador | Distância | Etapa |
|---|---|---|---|
| U1.31 (VCC, alimenta as portas dos MOSFET) | C7, 47 µF | 3,3 mm (antes 5,8) | U1, feita a 15/12/2026 |
| U2 (TPS62162): pinos 7 (SW), 6 (VOS) e 1 (PGND) | L2, 2,2 µH, e C16, 22 µF | de bordo a bordo: L2 a 2,2 mm do pino 7; C16 a 2,7 mm do pino 6 e a 1,5 mm do pino 1 (antes, ao centro: 8,4, 14,9 e 14,7 mm) | U2, feita a 15/12/2026 |
| U4.6 (VDDCR) | C45, 470 pF (o C44, 1 µF, está a 2,0 mm) | 7,7 mm | Ethernet |
| U6.3 (VCC) | C71, 100 nF (o C70, 10 µF, está a 0,2 mm) | 2,2 mm (antes 3,9) | U6, feita a 15/12/2026 |
| U6.4 (VIO) | C72, 100 nF / C73, 10 nF | 2,2 (antes 2,5) / 3,5 mm | U6, feita a 15/12/2026 |
| U5.19 e U6.19 (VISOOUT) | C65 e C75, 220 nF | longe: em B.Cu, com vias dos dois lados | CAN, por fazer |
| U5.16 e U6.16 (VISOIN) | C66 e C76, 100 nF | longe: em B.Cu, com vias dos dois lados | CAN, por fazer |

O datasheet do ADM3057E (p. 25) exige no máximo 2 mm de pista, ao todo, entre os condensadores de baixa ESR e os
pinos VCC, VIO, VISOIN e VISOOUT. O guia UG-1372 (p. 3) manda também não ter planos por baixo nem ao lado das
ferrites, e ligar os dois pinos GNDISO (18 e 20) entre si do lado do chip, antes da ferrite.

## 5. Verificado e sem faltas

- **U3 (STM32H563):** 100 nF por pino, 4,7 µF geral, 2 × 2,2 µF no VCAP (um por pino), VDDA e VREF+ com
  1 µF + 100 nF, VBAT e VDDUSB ligados a +3V3, NRST com 100 nF, BOOT0 com 10 kΩ.
- **U2 (TPS62162):** 10 µF à entrada, 22 µF à saída, 2,2 µH, FB à massa, PG com 10 kΩ.
- **U1 (LM5177), resto:** VIN, VCC, HB1, HB2, CSA/CSB, COMP, SS, RT, SLOPE, CFG, EN, SYNC, MODE, DTRK e BIAS.
- **U4 (LAN8742A), resto:** VDDCR com 1 µF + 470 pF, 100 nF por pino, RBIAS de 12,1 kΩ, 4 × 49,9 Ω,
  tomadas centrais com 100 nF. O REGOFF pode ficar solto.
- **U8 (MAX3227E):** 4 × 100 nF na bomba de carga e 100 nF no VCC.
- **U5 e U6 (ADM3057E):** VCC 10 µF + 100 nF, VIO e VISOIN 100 nF + 10 nF, VISOOUT 10 µF + 220 nF,
  duas ferrites em cada. Confirmado no datasheet (Rev. D, p. 15 e 25) a 16/12/2026.

## 6. O que esta auditoria não cobre

- Valores de projeto já calculados no `hardware/README.md` (compensação, rampa, bobina): não foram refeitos.
- Datasheets do RJ45 (J3), dos cristais, das proteções (D4 a D10) e dos MOSFET: não foram lidos.
- O estado dos pinos TXD e SILENT do U5 e do U6 enquanto o microcontrolador arranca.

## 7. Fontes

- ADM2582E, Rev. G: <https://www.fdi.ucm.es/profesor/mendias/TFE/recursos/PMOD/ADM2582E_2587E.pdf>
- ADM3055E/ADM3057E, Rev. D: <https://www.analog.com/media/en/technical-documentation/data-sheets/adm3055e-adm3057e.pdf>
- Guia da placa EVAL-ADM3055EEBZ, UG-1372, Rev. A: <https://www.analog.com/media/en/technical-documentation/user-guides/EVAL-ADM3055EEBZ-UG-1372.pdf>
- ADuM6401, Rev. A: <https://docs.rs-online.com/9d5c/0900766b812d72ac.pdf>
- LM5177, SNVSBU4F: <https://www.ti.com/lit/ds/symlink/lm5177.pdf>
- TPS62162: <https://www.ti.com/lit/ds/symlink/tps62162.pdf>
- LAN8742A, DS00001989A: <https://ww1.microchip.com/downloads/en/DeviceDoc/DS_LAN8742_00001989A.pdf>
- STM32H563, DS14258 Rev 6, e AN5711 Rev 5: <https://www.st.com/resource/en/datasheet/stm32h563vi.pdf>
- MAX3227E: a folha lida foi a da versão da TI, com os mesmos pinos: <https://www.ti.com/lit/ds/symlink/max3227e.pdf>
