# Auditoria «datasheet contra placa»

16/12/2026. Feita sobre a placa do commit `c9c49a0` e, nos lados isolados, sobre o plano
`hardware/_copias/plano_isolados/final/`.

Completa a `auditoria_componentes.md`, que só procurava peças em falta. Aqui verificou-se, em cada peça, se os
pinos e as medidas são os do fabricante e se as distâncias e os planos cumprem o que ele pede.

**Método:** texto e figuras dos datasheets. Na placa mediu-se o caminho real de cobre (pistas e vias) de cada
pino de alimentação ao condensador, e não a distância em linha reta.

## 1. Corrigir (obrigatório)

| N.º | Peça | O que o fabricante pede | O que temos | Correção | Estado |
|---|---|---|---|---|---|
| 1 | Y1 e Y2, cristais de 25 MHz | A peça comprada (CTS 425F22A025M0000) mede 2,5 × 2,0 mm (p. 3) | Pegada de 3,2 × 2,5 mm | Pegada `Crystal_SMD_2520-4Pin_2.5x2.0mm`. Mesma ordem de pinos | Aplicada a 16/12/2026 |
| 2 | Y2 com o U4 (LAN8742A) | Com um cristal de menos de 300 µW, uma resistência de 500 Ω (495 a 505) em série com o XTAL2 (secção 5.7.2, figura 5-8). O nosso aguenta 200 µW | Não existe | Peça nova: 499 Ω 1 %, 0402, entre o U4.4 e o Y2.3 | Aplicada a 16/12/2026 |
| 3 | R30, 12,1 kΩ no RBIAS (U4.24) | É a referência interna do U4 (nó sensível) | A 11,5 mm em linha reta e 24 mm de pista na prova, a 2 mm do SW2 do conversor de 5 V | Passar para junto do U4.24 | Aplicada a 16/12/2026 |
| 4 | C65, C66, C75 e C76 (U5 e U6, ADM3057E) | ≤ 2 mm de pista, ao todo, aos pinos VISOOUT e VISOIN (p. 25) | 5 a 11 mm, com vias | Passar para F.Cu, junto aos pinos | Aplicada a 16/12/2026 |
| 5 | FB2 a FB5 | Sem planos por baixo nem ao lado (UG-1372, p. 3) | Planos por baixo | Abrir os planos | Aplicada a 16/12/2026 |
| 6 | C106, 100 nF do U14.16 (ADuM6401) | O mais perto possível dos pinos 15 e 16 | Na outra face, depois do condensador de 10 µF | Passar para F.Cu, junto aos pinos; a R96 cede o lugar | Aplicada a 16/12/2026 |
| 7 | C45, 470 pF no VDDCR (U4.6) | Junto ao pino | 7,7 mm | Passar para junto do U4.6 | Aplicada a 16/12/2026 |

## 2. Melhorar, se couber

| Peça | O que se pede | O que temos |
|---|---|---|
| U14, pinos 2, 8, 9 e 10 | várias vias de massa nos pinos 8 e 9, para arrefecer | U14.2 sem via própria; 1 via no pino 8; 1 via para os pinos 9 e 10 |
| U3: C20, C21, C23, C33 e C34 | condensador ligado à massa por pista curta e larga (AN5711, 9.3) | via GND a 3,8 / 3,5 / 5,4 / 2,5 / 2,5 mm |
| U3: pinos GND 10 e 27 | o mesmo | via a 2,8 e 2,9 mm |

## 3. Aceite

- **LO1 e LO2** (portas dos MOSFET de baixo) com 21,9 e 30,6 mm. O LM5177 pede «o mais curto possível», sem limite.
  Têm plano GND por baixo em todo o caminho. A ver no osciloscópio quando a placa for montada.
- **U7 (ADM2582E):** todos os condensadores pequenos dentro dos 10 mm pedidos.
- **U8 (MAX3227E):** 100 nF chegam, porque a tensão de 3,3 V está acima de 3,15 V (tabela 3).
- **Capacidade de costura** entre lados isolados (AN-0971): não há; continua registada como risco de emissões.
- **J3:** os pares de transmissão e de receção estão trocados em relação a uma placa de rede normal. Funciona porque
  o U4 tem Auto-MDIX, ligado por omissão. **O firmware não o pode desligar.**
- **Y3 (32 kHz):** pode precisar do nível de excitação «médio alto» ou superior no firmware.

## 4. Pinos e medidas confirmados

| Peça | Verificado |
|---|---|
| J3, JXD6-0001NL | pinos 3 a 8, ordem dos contactos, pads, furos e blindagem |
| Q1 a Q4, BSC070N10LS5 | S 1 a 3, G 4, D 5 a 8 |
| Q5 e Q6, AO3401A | G 1, S 2, D 3 |
| D4 e D5 (NUP2105L), D6 (SM712) | linhas em 1 e 2, massa em 3 |
| D7 e D8, PRTR5V0U2X | GND 1, sinais 2 e 3, VCC 4 |
| D9 e D10, ESDA6V1-5SC6 | GND 2, sinais nos outros |
| U8 (MAX3227E) e U14 (ADuM6401) | todos os pinos |
| Y3 (NX3215SA) | pinos e pads |

### Peças conferidas a 16/12/2026 (ponto 8 da `passagem_pcb_v2.md`)

Pads, contorno, altura, pino 1 e polaridade, medidos na placa e comparados com o desenho do fabricante. Nas peças em B.Cu
contou-se com o espelho. Medidas em mm; páginas do PDF.

| Peça | Verificado | Datasheet |
|---|---|---|
| J1, Molex 43650-0224 | encaixe e pino 1, conferidos pelo avaliador | [Molex](https://www.molex.com/content/dam/molex/molex-dot-com/products/automated/en-us/salesdrawingpdf/436/43650/436500224_sd.pdf) |
| J4 a J13, JST PH SMD | pads, patilhas, corpo e pino 1 iguais (p. 2 e 4). Altura 6,6, ou 8,6 com a ficha | [JST](https://www.jst-mfg.com/product/pdf/eng/ePH.pdf) |
| F1, 0451003.MRL | pads iguais (p. 4) | [Littelfuse](https://www.alldatasheet.com/datasheet-pdf/download/486319/LITTELFUSE/0451003.MRL.html) |
| L1, SRP1245A-180M | pads iguais (p. 1); altura até 5,0 | [Bourns](https://www.bourns.com/docs/Product-Datasheets/SRP1245A.pdf) |
| L2, SRN6045TA-2R2Y | total 6,5 e largura 5,1 iguais; pads 0,55 mais compridos para dentro (p. 1). Altura até 4,5. A «2R2M» que estava na lista não existe | [Bourns](https://www.bourns.com/docs/Product-Datasheets/SRN6045TA.pdf) |
| L2, alternativa SWPA6045S2R2NT | encaixa na mesma pegada (p. 4) | [Sunlord](https://www.alfatec.de/fileadmin/productfiles/datasheets/sunlord_swpa6045s_series.pdf) |
| C3, EEE-FK2A220P (22 µF, 100 V) | 8,0 × 10,2, 1,30 Ω, 130 mA (p. 5); encaixa em `CP_Elec_8x10`, + em VIN. A EEE-FK2A470P que estava na lista não serve: a 100 V, a série não tem 47 µF em 8 mm | [Panasonic FK](https://docs.rs-online.com/2a16/A700000015346754.pdf), [pads](https://industrial.panasonic.cn/content/data/CP/PDF/Alumi/AL_landP_e.pdf) |
| C3, alternativa EEEFK2A220L | os mesmos valores (p. 2) | [Panasonic FK sem halogéneos](https://industrial.panasonic.com/cdbs/www-data/pdf/RDE0000/RDE0000C1275.pdf) |
| C14, 16SVPC100M (100 µF, 16 V) | 6,3 × 5,9, 24 mΩ, 2,49 A (p. 46 e 47); encaixa em `CP_Elec_6.3x7.7` (p. 25), + em +5V | [Panasonic OS-CON](https://farnell.com/datasheets/4379398.pdf) |
| D1, SMCJ60CA | pads com 3,3 de largura (mínimo 3,3) e 2,5 de comprimento (mínimo 2,4); intervalo de 4,3, 0,1 acima do pedido (p. 5). Aceite. Bidirecional | [Littelfuse](https://www.littelfuse.com/assetdocs/tvs-diodes-smcj-datasheet?assetguid=37388813-0d6d-4329-969b-1aa8b7614ac1) |
| D2, MB510 | pads de 3,3 × 2,5, mais pequenos do que os 3,82 × 3,03 pedidos (p. 3), mas o terminal tem no máximo 3,25 (p. 1). Aceite. Cátodo em VIN | [Panjit](https://www.alldatasheet.com/datasheet-pdf/download/405810/PANJIT/MB510.html) |
| D3, 150060VS75000 | pads a menos de 0,15 do pedido; cátodo (pino 1) em GND (p. 1) | [Würth](https://www.we-online.com/components/products/datasheet/150060VS75000.pdf) |
| Q1 a Q4, BSC070N10LS5 | pads iguais aos do desenho (p. 10 e 11) | `pdf/BSC070N10LS5.PDF`, no ramo `datasheets-temp` |
| Y3, NX3215SA-32.768KHZ-EXS00A-MU00746 | pads iguais (p. 4); 7 pF (p. 2) | [NDK](https://atta.szlcsc.com/upload/public/pdf/source/20220817/AB5650B5E85B83D3B47B006796F464D2.pdf) |

## 5. Não verificado

- **C1 e C2, Samsung CL32B475KCVZNWE (4,7 µF, 100 V, X7R, 1210):** a curva desta referência exata não está publicada. A
  [CL32B475KCVZW6](https://product.samsungsem.com/mlcc/CL32B475KCVZW6.do), da mesma série, perde 72,1 % a 60 V: ficam cerca de 1,3 µF
  em cada um.

### Capacidade à tensão de trabalho (16/12/2026)

Curvas da Samsung a 25 °C, sem contar a tolerância nem a temperatura.

| Peça | Referência | Tensão | Perda | Fica com |
|---|---|---|---|---|
| C1, C2 (4,7 µF) | CL32B475KCVZNWE (curva da KCVZW6) | 60 V | 72,1 % | 1,3 µF |
| C107, C108 (100 nF) | CL10B104KC8NNNC | 60 V | 67,8 % | 32 nF |
| C7 (47 µF) | CL31A476MPHNNNE | 5 V | 61,0 % | 18,3 µF |
| 22 µF, 1206 | CL31B226KPHNNNE | 5 V / 3,3 V | 31,4 % / 15,7 % | 15,1 µF / 18,5 µF |
| 10 µF, 1206 | CL31B106KAHNNNE | 5 V / 3,3 V | 27,3 % / 12,7 % | 7,3 µF / 8,7 µF |
| C15 (10 µF, 0603) | CL10A106MA8NRNC | 5 V | 52,8 % | 4,7 µF |
| C25, C43 (4,7 µF) | CL10A475KO8NNNC | 3,3 V | 30,4 % | 3,3 µF |
