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

## 5. Não verificado

- Os encaixes dos conectores JST e Molex, do fusível e das bobinas L1 e L2: usam as pegadas da biblioteca do KiCad
  com o nome da peça, mas não se abriram os desenhos.
- O datasheet do NX3215SA lido só lista as versões de 9 e 12,5 pF; a nossa é a de 7 pF.
- Datasheets do D1, do D2 e do D3: só se confirmou no esquema e na placa que o cátodo do D2 está do lado da placa.
- A queda de capacidade dos condensadores com a tensão.
- As medidas da pegada dos MOSFET contra o desenho da Infineon (só os pinos).
