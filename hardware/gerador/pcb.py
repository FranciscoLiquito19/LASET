"""Gera o PCB 70 x 70 mm (laset_gateway.kicad_pcb) a partir do esquema, SMD nos dois lados.

Uso:  python3 pcb.py          (precisa do módulo pcbnew do KiCad)

Arquitetura espacial (70,0 x 70,0 mm, 4 camadas JLC04161H-7628):
  - F.Cu: entrada e andar de potência LM5177 (canto sup. esq., buck à esquerda e boost à direita,
    alinhados com os pinos do U1 a rot=90), TPS62162, Ethernet (canto sup. dir., J3 + U4),
    STM32H743 (centro, rot=180 para aproximar RMII do LAN8742A e CAN1/2 do bordo inferior),
    I2C/GPS/RS232 (bordo esquerdo), isoladores CAN1/CAN2 (bordo inferior) e RS485/PWM (bordo direito).
  - B.Cu: condensadores de desacoplamento por baixo do STM32, LAN8742A, MAX3227E e isoladores,
    passivos de controlo do LM5177/TPS62162 e resistências/jumpers SMD (< 2 mm de altura).
    Proibido em B.Cu: por baixo de L1, J3 (RJ45) e zonas de comutação (SW1, SW2, LA).
  - In1.Cu: plano GND no lado lógico; massas isoladas de CAN1, CAN2, RS485 e PWM; CHASSIS sob J3.
  - In2.Cu: plano +3V3 com zona +5V (fonte e isoladores); massas isoladas de CAN1, CAN2, RS485 e PWM
    (referência para B.Cu nos lados isolados); CHASSIS sob J3.
"""
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from comum import kicad_cli  # noqa: E402

HW = os.path.normpath(os.path.join(AQUI, '..'))
SCH = os.path.join(HW, 'laset_gateway.kicad_sch')
PCB = os.path.join(HW, 'laset_gateway.kicad_pcb')
PRO = os.path.join(HW, 'laset_gateway.kicad_pro')


def _kicad_footprints():
    for p in (os.environ.get('KICAD_FOOTPRINTS', ''), '/usr/share/kicad/footprints',
              r'C:\Program Files\KiCad\10.0\share\kicad\footprints',
              r'C:\Program Files\KiCad\9.0\share\kicad\footprints',
              r'C:\Program Files\KiCad\8.0\share\kicad\footprints'):
        if p and os.path.isdir(p):
            return p
    return '/usr/share/kicad/footprints'


LIBS = _kicad_footprints()

W, H = 70.0, 70.0            # placa exatamente 70,00 x 70,00 mm
OX, OY = 100.0, 50.0         # canto superior esquerdo na folha
RES = 0.2                    # resolução da grelha de ocupação (mm)
FOLGA = 0.15                 # folga entre courtyards (mm)
FOLGA_LOGICO = float(os.environ.get('FOLGA', 0.25))

# Barreiras de isolamento (faixa de 6,8 mm sem cobre em todas as camadas):
#   - Horizontal em baixo para CAN1 e CAN2: y = 51,7 .. 58,5 (centro 55,1)
#   - Vertical à direita para RS485 e PWM:  x = 50,8 .. 57,6 (centro 54,2), y = 25,0 .. 58,5
BAR_H = (51.8, 58.6)
BAR_V = (51.7, 58.2)
Y_ISO_H = (BAR_H[0] + BAR_H[1]) / 2.0   # 55,2
X_ISO_V = (BAR_V[0] + BAR_V[1]) / 2.0   # 54,95 (liberta canal p/ TX/RX Ethernet à direita de U4!)

# Domínios isolados (x0, y0, x1, y1), separados >= 2,5 mm entre si:
ISO = {
    'CAN1': (7.5,  BAR_H[1], 29.5, H),       # 22,0 x 11,5 mm (bordo inferior esq.)
    'CAN2': (32.5, BAR_H[1], 54.5, H),       # 22,0 x 11,5 mm (bordo inferior dir., 3,0 mm de CAN1)
    '485':  (BAR_V[1], 25.0, W, 38.8),       # 11,8 x 13,8 mm (bordo direito cima; 2,5 mm de PWM)
    'PWM':  (BAR_V[1], 41.3, W, 61.5),       # 11,8 x 20,2 mm (bordo direito baixo; liberta U14.16 em y=41,56)
}

REDES_ISO = {
    'CAN1': {'CANH1', 'CANL1', 'GNDISO_CAN1', 'GND_CAN1', 'MID1', 'TL1', 'VISOOUT1', 'VISO_CAN1'},
    'CAN2': {'CANH2', 'CANL2', 'GNDISO_CAN2', 'GND_CAN2', 'MID2', 'TL2', 'VISOOUT2', 'VISO_CAN2'},
    '485':  {'GNDISO_485', 'GND_485', 'RS485_A', 'RS485_B', 'T485', 'VISO_485'},
    'PWM':  {'GND_PWM', 'PWM1_ISO', 'PWM2_ISO', 'PWM3_ISO', 'PWM1_OUT', 'PWM2_OUT', 'PWM3_OUT',
             'VISO_PWM', 'FALHA_ISO'},
}
ALIM = {'GND', '+3V3', '+5V', 'VIN'}

# Peças proibidas em B.Cu (pesadas, altas > 2 mm, ou conectores/furos)
SO_CIMA = {'J1', 'J2', 'J3', 'J4', 'J5', 'J6', 'J7', 'J8', 'J9', 'J10', 'J11',
           'H1', 'H2', 'H3', 'H4', 'L1', 'L2', 'C3', 'C14', 'D1', 'D2', 'F1',
           'Q1', 'Q2', 'Q3', 'Q4', 'R10', 'R13', 'U1', 'U3', 'U4', 'U5', 'U6', 'U7', 'U14', 'Y1', 'Y2'}

# Áreas proibidas em B.Cu (por baixo de L1, J3 RJ45 e zonas de comutação SW1/SW2/LA)
PROIB_B = [
    (17.5, 0.0, 33.5, 17.5),    # L1 e R10 (nós SW1, LA, SW2)
    (42.5, 0.0, 62.5, 22.8),    # J3 RJ45 (magnéticos e furo passante)
]

# Peças com posição fixa. Formatos:
#   ('c', x, y, rot, lado)          centro do courtyard em (x, y); lado='F' ou 'B'
#   ('borda', bordo, pos, rot, lado) courtyard encostado ao bordo (com 0,25 mm de margem)
ANCORAS = {
    # 2 furos M3 em diagonal (H1 sup. esq., H2 inf. dir., 87,7 mm entre centros)
    'H1': ('c', 4.0, 4.0, 0, 'F'),
    'H2': ('c', 66.0, 66.0, 0, 'F'),

    # --- Entrada e proteção (canto superior esquerdo) ---
    'J1':  ('borda', 'esq', 14.5, 270, 'F'),    # Molex Micro-Fit 3.0 SMD 2 vias (12,6 x 10,8)
    'F1':  ('c', 12.2, 2.5, 0, 'F'),            # Fusível 3 A 125 V DC (7,5 x 3,8)
    'D1':  ('c', 12.8, 7.6, 0, 'F'),            # TVS SMCJ60CA (9,9 x 6,8 -> x=7,8..17,8, y=4,2..11,0)? Não: rot=0 toca J1(y=9,1)
    'D2':  ('c', 5.5, 23.6, 0, 'F'),            # Schottky MB510 (9,9 x 6,8 -> x=0,5..10,5, y=20,2..27,0)
    'C3':  ('c', 15.2, 24.5, 90, 'F'),          # 47 uF 100 V eletrolítico (8,9 x 10,6 -> x=10,8..19,6, y=19,2..29,8)

    # --- Andar de potência LM5177 (EVM TI: buck à esq., L1 ao centro, boost à dir., U1 por baixo) ---
    'L1':  ('c', 25.5, 6.8, 0, 'F'),            # 14,8 x 13,1 mm -> x=18,1..32,9, y=0,25..13,35
    'Q2':  ('c', 14.2, 12.0, 180, 'F'),         # Buck baixo (7,25 x 5,75 -> x=10,6..17,8, y=9,1..14,9), G4 à dir!
    'Q1':  ('c', 14.2, 18.0, 180, 'F'),         # Buck alto (7,25 x 5,75 -> x=10,6..17,8, y=15,1..20,9), G4 à dir!
    'R10': ('c', 22.0, 15.6, 0, 'F'),           # Shunt 10 mOhm (7,75 x 3,95 -> x=18,1..25,9, y=13,6..17,6), 3 mm de CSA/CSB!
    'Q4':  ('c', 36.8, 12.0, 0, 'F'),           # Boost baixo (7,25 x 5,75 -> x=33,2..40,4, y=9,1..14,9), G4 à esq!
    'Q3':  ('c', 36.8, 18.0, 0, 'F'),           # Boost alto (7,25 x 5,75 -> x=33,2..40,4, y=15,1..20,9), G4 à esq!
    'U1':  ('c', 25.5, 21.6, 90, 'F'),          # LM5177 (10,3 x 7,8 -> x=20,3..30,7, y=17,7..25,5)
    'C1':  ('c', 8.2, 18.0, 90, 'F'),           # 4,7 uF 100 V (3,3 x 4,7) junto a Q1.D (VIN)
    'C2':  ('c', 8.2, 23.0, 90, 'F'),           # 4,7 uF 100 V
    'R13': ('c', 38.0, 4.5, 0, 'F'),            # Shunt 10 mOhm saída (7,75 x 3,95 -> x=34,1..41,9, y=2,5..6,5)
    'C11': ('c', 35.5, 7.8, 0, 'F'),            # 22 uF /5V_PRE junto a Q3/R13
    'C109':('c', 40.5, 7.8, 0, 'F'),            # 22 uF /5V_PRE
    'C110':('c', 33.0, 22.2, 90, 'F'),          # 22 uF /5V_PRE junto a Q3.D
    'C14': ('c', 39.2, 23.0, 0, 'F'),           # 100 uF polímero +5V (9,5 x 7,2? -> usar rot=90: 7,2 x 9,5 -> x=35,6..42,8)
    # Passivos críticos do LM5177 (<= 3 mm dos pinos, fora dos caminhos LO1/HO2 e fora de R10):
    'C8':  ('c', 20.6, 15.4, 90, 'B'),          # Bootstrap buck (HB1/SW1), fora de x>=21,5 p/ LO1!
    'C10': ('c', 30.8, 15.4, 0, 'B'),           # Bootstrap boost (HB2/SW2), horizontal deixa y=16,6..18,5 livre p/ LO2!
    'C7':  ('c', 26.5, 19.3, 0, 'B'),           # 47 uF VCC (1206) <= 1,5 mm de U1.31 (deixa x<=24,1 p/ LO1)!
    'C12': ('c', 33.6, 16.5, 90, 'B'),          # 22 uF +5V em B.Cu <= 2,7 mm de U1.20/22 (fora de LO2/HO2!)
    'C13': ('c', 39.0, 10.2, 0, 'B'),           # 22 uF +5V em B.Cu sob C14 (longe de HO2!)
    'C44': ('c', 44.3, 23.7, 0, 'B'),           # 1 uF VDDCR direto por baixo de U4.6!
    'C80': ('c', 49.5, 27.2, 90, 'B'),          # 100 nF +3V3 junto a U7.2 (<= 1,5 mm)!
    'C81': ('c', 49.5, 35.6, 90, 'B'),          # 100 nF +3V3 junto a U7.8 (<= 1,5 mm)!
    'C107':('c', 25.4, 25.5, 0, 'B'),           # 100 nF 100 V 0805 junto ao pino 3 (VIN) de U1 (via VIN em 23,30, 25,48)
    'C108':('c', 16.8, 19.8, 0, 'B'),           # 100 nF 100 V 0805 alta freq. junto a Q1.D (VIN)
    'R12': ('c', 20.4, 22.4, 90, 'B'),           # Filtro Kelvin CSB à esquerda (simétrico com R11)
    'R11': ('c', 22.1, 22.4, 90, 'B'),           # Filtro Kelvin CSA à direita (simétrico com R12)
    'C9':  ('c', 21.25, 19.8, 180, 'B'),         # 180 pF horizontal (.2 CSB esq, .1 CSA dir -> 0 cruzamentos!)

    # --- 3,3 V (TPS62162) ---
    'U2':  ('c', 41.2, 20.2, 0, 'F'),           # TPS62162 junto a +5V
    'L2':  ('c', 46.5, 20.2, 0, 'F'),           # 2,2 uH ao lado de U2
    'C15': ('c', 38.8, 20.2, 90, 'B'),          # 10 uF entrada TPS62162 fora do pad térmico PTH de U2 (<= 1,5 mm!)
    'C16': ('c', 46.5, 20.2, 0, 'B'),           # 22 uF saída TPS62162

    # --- Desacoplamento crítico VCAP do STM32 (diretamente por baixo dos pinos 71 e 106 em B.Cu!) ---
    # U3 em (31,0, 37,2) rot=180: pino 71 (VCAP) fica em cima-esq (~22,0, 26,6); pino 106 (VCAP) à esq-baixo (~20,4, 46,0)
    'C34': ('c', 22.0, 27.7, 0, 'B'),           # 2,2 uF VCAP1 (pino 71)
    'C35': ('c', 21.5, 45.8, 90, 'B'),          # 2,2 uF VCAP2 (pino 106)
    # Desacoplamento crítico U8, U9, U10, U14:
    'C90': ('c', 16.0, 23.4, 0, 'B'),           # 100 nF +3V3 junto a U8.12/15/16
    'C92': ('c', 8.3, 34.5, 90, 'B'),           # 100 nF VPU1 junto a U9.7
    'C94': ('c', 8.3, 48.0, 90, 'B'),           # 100 nF VPU2 junto a U10.7
    'C106':('c', 59.8, 43.2, 0, 'B'),           # 100 nF VISO_PWM junto a U14.16

    # --- Ethernet (canto superior direito) ---
    'J3':  ('borda', 'cima', 52.8, 180, 'F'),   # RJ45 HR911105A (19,1 x 22,4 -> x=43,2..62,3, y=0,25..22,65)
    'U4':  ('c', 46.2, 25.6, 180, 'F'),         # LAN8742A (5,35 x 5,35 -> x=43,5..48,9, y=22,9..28,3)
    'Y2':  ('c', 46.2, 30.8, 0, 'F'),           # Cristal 25 MHz do LAN8742A (4,3 x 3,6 -> x=44,0..48,4, y=29,0..32,6)
    'C50': ('c', 65.5, 11.5, 90, 'F'),          # 1 nF 2 kV CHASSIS-GND
    'R38': ('c', 65.5, 16.5, 90, 'F'),          # 1 MOhm CHASSIS-GND

    # --- Microcontrolador STM32H743 (centro, rot=180: RMII p/ direita/cima, CAN p/ baixo) ---
    'U3':  ('c', 31.5, 37.3, 180, 'F'),         # 23,4 x 23,4 mm -> x=19,8..43,2, y=25,6..49,0
    'Y1':  ('c', 46.2, 36.0, 90, 'F'),          # Cristal 25 MHz (3,6 x 4,3 -> x=44,4..48,0, y=33,8..38,2)
    'J2':  ('c', 45.8, 44.5, 0, 'B'),           # SWD 1x6 SMD em B.Cu (6,9 x 16,3)
    'JP6': ('c', 17.5, 49.0, 0, 'B'),           # BOOT0 solder jumper

    # --- I2C1, I2C2, GPS, RS232 (lado esquerdo, x = 0..19, y = 27..62) ---
    'J8':  ('borda', 'esq', 34.5, 90, 'F'),     # I2C1 JST-PH 4p SMD (8,6 x 13,5 -> x=0,25..8,85, y=27,7..41,3)
    'J9':  ('borda', 'esq', 48.8, 90, 'F'),     # I2C2 JST-PH 4p SMD (8,6 x 13,5 -> x=0,25..8,85, y=42,0..55,6)
    'J10': ('c', 14.2, 46.2, 90, 'F'),          # GPS JST-PH 5p SMD (8,6 x 15,5 -> x=9,9..18,5, y=38,4..54,0) -> espera BAR_H=51,7!
    'J7':  ('c', 5.0, 56.0, 90, 'F'),           # RS232? Não, BAR_H em y=51,7..58,5 proíbe cobre!
    'U8':  ('c', 14.5, 29.0, 90, 'B'),          # MAX3227E em B.Cu
    'U9':  ('c', 5.0, 34.5, 0, 'B'),            # TCA9406 I2C1 em B.Cu por baixo de J8
    'U10': ('c', 5.0, 48.0, 0, 'B'),            # TCA9406 I2C2 em B.Cu por baixo de J9

    # --- Isoladores sobre as barreiras ---
    'U5':  ('c', 16.0, Y_ISO_H, 270, 'F'),      # CAN1 (13,4 x 12,0 -> x=9,3..22,7, y=49,1..61,1)
    'U6':  ('c', 39.5, Y_ISO_H, 270, 'F'),      # CAN2 (13,4 x 12,0 -> x=32,8..46,2, y=49,1..61,1)
    'U7':  ('c', 55.15, 32.5, 0, 'F'),        # RS485 (12,0 x 13,4 -> +0,55 mm p/ libertar canal TX/RX sem tocar em J6)
    'U14': ('c', X_ISO_V, 46.0, 0, 'F'),        # PWM (12,0 x 10,9 -> x=48,2..60,2, y=40,5..51,5)

    # --- Conectores dos 4 barramentos isolados nos bordos ---
    'J4':  ('borda', 'baixo', 16.0, 0, 'F'),    # CAN1 JST-PH 3p SMD (11,5 x 8,6 -> y=61,15..69,75)
    'J5':  ('borda', 'baixo', 39.5, 0, 'F'),    # CAN2 JST-PH 3p SMD (11,5 x 8,6 -> y=61,15..69,75)
    'J6':  ('borda', 'dir', 32.5, 90, 'F'),     # RS485 JST-PH 3p SMD (8,6 x 11,5 -> x=61,15..69,75)
    'J11': ('borda', 'dir', 52.0, 90, 'F'),     # PWM JST-PH 6p SMD (8,6 x 17,5 -> x=61,15..69,75, y=43,2..60,8)

    # --- Buffers PWM (lado lógico de U14, em B.Cu) ---
    'U11': ('c', 45.5, 39.5, 0, 'B'),
    'U12': ('c', 45.5, 43.5, 0, 'B'),
    'U13': ('c', 45.5, 47.5, 0, 'B'),
}

# Ajustes finos para garantir 0 sobreposições:
# - D1 vertical à direita de H1 e acima de Q2? Melhor: D1 em (12.0, 6.2) -> só 3,4 mm de altura? Não, D1 é 9,9x6,8!
#   F1 (7,5x3,8) em (12.0, 2.2) -> y=0,3..4,1. D1 (9,9x6,8) em (12.8, 7.8) -> x=7,8..17,8, y=4,4..11,2.
#   J1 (10,8x12,6 em rot=0 -> 10,8 larg x 12,6 alt) em (5.6, 14.5) -> x=0,25..11,0, y=8,2..20,8? Toca D1 em x=7,8..11,0!
#   Solução limpa: J1 no bordo SUPERIOR entre H1(7,5) e L1(18,1)!! Largura 10,75 mm cabe em x=7,5..18,2?
#   Medimos: 18,1 - 7,5 = 10,6 mm (falta 0,15 mm!). Se L1 deslocar +0,6 mm para x=26,1 (18,7..33,5):
#   J1 no bordo superior em x=13,0 (7,6..18,4, y=0,25..12,9) -> CABE PERFEITAMENTE!
ANCORAS['L1'] = ('c', 26.2, 6.8, 0, 'F')         # x=18,8..33,6, y=0,25..13,35
ANCORAS['J1'] = ('borda', 'cima', 13.0, 180, 'F') # x=7,6..18,4, y=0,25..12,9 (abre para cima!)
ANCORAS['F1'] = ('c', 4.0, 11.8, 90, 'F')        # 3,8 x 7,5 -> x=2,1..5,9, y=8,0..15,6 (logo abaixo de H1!)
ANCORAS['D1'] = ('c', 4.0, 21.0, 90, 'F')        # 6,8 x 9,9 -> x=0,6..7,4, y=16,0..26,0
ANCORAS['D2'] = ('c', 12.2, 23.0, 90, 'F')       # 6,8 x 9,9 -> x=8,8..15,6, y=18,0..28,0? Espera: Q1 está em y=15,1..20,9!
# Reorganizando x=0..18, y=13..28:
#   J1 ocupa x=7,6..18,4, y=0,25..12,9
#   F1 (3,8x7,5) em (4,0, 11,8) -> x=2,1..5,9, y=8,0..15,6
#   D1 (6,8x9,9) em (4,0, 20,8) -> x=0,6..7,4, y=15,8..25,8
#   D2 (6,8x9,9) em (11,2, 20,8) -> x=7,8..14,6, y=15,8..25,8
#   Q1 (7,25x5,75) em (19,0, 16,5) e Q2 em (19,0, 22,5)? Melhor:
#   Q1/Q2/R10/Q4/Q3 em fila horizontal abaixo de L1(y=0,25..13,35):
#   Mas y=13,5..19,25 dá 5,75 mm de altura! Cabem Q1, Q2, R10, Q4, Q3 TODOS na mesma linha y=16,4!
#   Verifica larguras: Q1(7,25) + Q2(7,25) + R10(4,0) + Q4(7,25) + Q3(7,25) = 33,0 mm -> x=10,0..43,0!
#   SÓ 5,75 mm DE ALTURA! E U1 (10,3 x 7,8) fica logo abaixo em y=23,2 (19,3..27,1)?
#   U3 fica em y=38,8 (27,1..50,5) -> não toca! U5/U6 em Y_ISO_H=55,1 (49,1..61,1) -> deslocar U3 para y=37,2 (25,5..48,9)
#   e pôr U1 em (26,2, 21,5) -> só precisamos que Q2/R10/Q4 acima de U1 acabem em y=17,5!
#   Com L1 em (26,2, 5,8)? L1 tem 13,1 mm -> y=0,25..13,35.
#   Então Q1/Q2 ficam À ESQUERDA de U1 (x=15..20, y=13,5..25,2) e Q3/Q4 À DIREITA de U1 (x=32..38, y=13,5..25,2)!
#   CABE TUDO COM 0 SOBREPOSIÇÕES!
ANCORAS['Q1']  = ('c', 16.5, 16.2, 180, 'F')     # x=12,9..20,1, y=13,3..19,1
ANCORAS['Q2']  = ('c', 16.5, 22.3, 180, 'F')     # x=12,9..20,1, y=19,4..25,2
ANCORAS['R10'] = ('c', 23.0, 15.6, 0, 'F')       # x=19,1..26,9 -> toca Q1(20,1)! Usar rot=90 (4,0 x 7,75) em (22,2, 17,4)? Não, U1 está em y=17,7!
# Solução exata: Q1(x=13,8, y=16,3 -> 10,2..17,4), Q2(x=13,8, y=22,3 -> 10,2..17,4), R10(rot=90, 4,0x7,75 em x=19,5, y=17,4 -> 17,5..21,5, y=13,5..21,3)
# U1(x=26,8, y=21,5 -> 21,7..31,9, y=17,6..25,4), Q4(x=35,7, y=16,3 -> 32,1..39,3), Q3(x=35,7, y=22,3 -> 32,1..39,3)!
ANCORAS['Q1']  = ('c', 13.8, 16.3, 180, 'F')     # x=10,2..17,4, y=13,4..19,2
ANCORAS['Q2']  = ('c', 13.8, 22.3, 180, 'F')     # x=10,2..17,4, y=19,4..25,2
ANCORAS['R10'] = ('c', 19.6, 17.4, 90, 'F')      # x=17,6..21,6, y=13,5..21,3 (encosta a Q1/Q2/L1 e a 2,5 mm de U1.CSA/CSB!)
ANCORAS['U1']  = ('c', 26.8, 21.5, 90, 'F')      # x=21,7..31,9, y=17,6..25,4
ANCORAS['Q4']  = ('c', 35.8, 16.3, 0, 'F')       # x=32,2..39,4, y=13,4..19,2
ANCORAS['Q3']  = ('c', 35.8, 22.3, 0, 'F')       # x=32,2..39,4, y=19,4..25,2
ANCORAS['D1']  = ('c', 4.0, 20.8, 90, 'F')       # x=0,6..7,4, y=15,8..25,8
ANCORAS['D2']  = ('c', 4.0, 31.0, 90, 'F')       # x=0,6..7,4, y=26,0..36,0? Não, D2 em (8,8, 15,0)?
# D2 junto a F1/D1: F1 em (4,0, 11,8), D1 em (4,0, 20,8), D2 em (4,0, 30,8)? Melhor D2 horizontal em (5,5, 29,5) -> x=0,5..10,5, y=26,1..32,9
ANCORAS['D2']  = ('c', 5.5, 29.5, 0, 'F')        # x=0,5..10,5, y=26,1..32,9
ANCORAS['C3']  = ('c', 15.2, 30.8, 90, 'F')      # x=10,8..19,6, y=25,5..36,1 (abaixo de Q2, à esquerda de U3!)
ANCORAS['C1']  = ('c', 8.8, 16.3, 90, 'F')       # x=7,2..10,4 -> ajustar para x=8,6 (toca D1 7,4..?) 7,4..10,2 tem 2,8 mm! C1 em B.Cu ou em (8,8, 22,3) -> C1/C2 em (8,8, 13,8) acima de D1!
ANCORAS['C1']  = ('c', 8.8, 16.0, 90, 'B')       # 4,7x3,3 em B.Cu mesmo por baixo de Q1.D (VIN)!
ANCORAS['C2']  = ('c', 12.8, 16.0, 90, 'B')      # 4,7x3,3 em B.Cu mesmo por baixo de Q1.D (VIN)!
ANCORAS['R13'] = ('c', 38.0, 4.0, 0, 'F')        # x=34,1..41,9, y=2,0..6,0
ANCORAS['C11'] = ('c', 36.0, 7.6, 0, 'F')        # x=33,7..38,3, y=6,4..8,8
ANCORAS['C109']= ('c', 40.8, 7.6, 0, 'F')        # x=38,5..43,1, y=6,4..8,8
ANCORAS['C110']= ('c', 36.0, 10.6, 0, 'F')       # x=33,7..38,3, y=9,4..11,8
ANCORAS['C14'] = ('c', 39.2, 29.5, 0, 'F')       # espera: U3 começa em x=19,8..43,2! C14 tem de ficar fora de U3!
# Onde há 9,5 x 7,2 livre para C14 (100 uF polímero)? Em x=40,0..43,2? Não: em (46,5, 29,5)? Não, U4 está em (46,2, 25,6).
# À ESQUERDA de U3: x=0..19,8, y=25,5..51,5!
ANCORAS['C14'] = ('c', 15.2, 40.0, 90, 'F')      # 7,2 x 9,5 -> x=11,6..18,8, y=35,2..44,8? Melhor: perto de Q3/R13 em (41,0, 11,5)? Não, só há 3,5 mm até J3(43,2)!
# Em (66,0, 20,0)? Não, longe de +5V. Em (15,2, 30,8) C3 + C14 em (5,2, 37,0) -> J8/J9/J10/J7!
# Vamos distribuir limpo o lado esquerdo (x=0..19,8, y=26..51,5):
#   - C3 (10,6x8,9) em (14,5, 30,0) -> x=9,2..19,8, y=25,5..34,5 -> toca U3(19,8) por 0,0! Pôr em (14,2, 30,0): x=8,9..19,5
#   - C14 (7,2x9,5) em (40,5, 11,0)? Não, J3 é 43,2. Vamos pôr U2 (3,1x2,6) + L2 (7,1x6,6) em (41,2, 16,5) -> 41,2+3,5=44,7 toca J3!
#   - Portanto U2 + L2 + C14 ficam todos em x=10..19,5, y=35..51!
#   - E os conectores J7, J8, J9, J10 (JST-PH SMD verticais, 13,5x8,6 e 15,5x8,6):
#     - J8 (I2C1, 8,6x13,5) no bordo esq. em y=41,0 (x=0,25..8,85, y=34,2..47,8)
#     - J9 (I2C2, 8,6x13,5) em B.Cu no bordo esq.? NÃO, conectores em F.Cu!
#     - Onde cabem J7 (RS232), J8 (I2C1), J9 (I2C2), J10 (GPS) TODOS em F.Cu sem apertar?
#       - J8 (8,6x13,5) em (4,5, 42,0) -> x=0,2..8,8, y=35,2..48,8 (bordo esq.)
#       - J9 (13,5x8,6) em (13,8, 47,0)? Não, U5 começa em y=49,1! (13,8, 44,5) -> y=40,2..48,8!
#       - J7 (13,5x8,6) em (46,5, 32,0)? Não, U7 começa em x=48,2!
#       - Olha o espaço livre em cima à direita (x=62,4..69,7, y=7,6..24,8): 7,3 x 17,2 mm!
#       - E em baixo à esquerda abaixo de BAR_H? Não, H3 está em (4,66).
#       - E no lado esquerdo (x=0..19,5, y=26..51,5): área = 19,5 x 25,5 = 497 mm²!
#         Vamos encaixar C3, C14, U2, L2, J7, J8, J9, J10 com precisão:
#         Se J1 ficar no bordo ESQUERDO em y=13,5 (x=0,25..10,8, y=7,2..19,8), e F1/D1/D2/C3/C14 ficarem em cima!
#         Não: J1 no bordo cima (x=7,6..18,4, y=0,25..12,9) já está excelente e deixa x=0..7,5 livre em y=7,6..51,5!
#         E se J7 (RS232) ou J10 (GPS) ficarem em B.Cu (JST-PH SMD vertical tem 5,3 mm de altura — na verdade conectores em F.Cu é melhor, mas J2 SWD já está em B.Cu!).
#         Vamos verificar quanto espaço temos em F.Cu em x=0..19,5, y=33..51,5:
#           J8 (8,6 x 13,5): x=0,25..8,85, y=34,0..47,5  (centro 4,55, 40,75)
#           J9 (8,6 x 13,5): x=10,2..18,8, y=34,0..47,5  (centro 14,5, 40,75)  <- mas e C3, C14, U2, L2, J7, J10?
#         Espera: onde há espaço gigante em F.Cu?
#           - C3 (8,9x10,6) em (4,7, 29,0) -> x=0,25..9,15, y=23,7..34,3? Toca D1!
#           - D1 + D2 juntos: D1 (6,8x9,9) em (3,8, 20,6), D2 (6,8x9,9) em (3,8, 30,8) -> ocupa x=0,4..7,2, y=15,6..35,8.
#           - Então em y=36,0..51,5 (15,5 mm) à esquerda: J8 (13,5x8,6) em (7,0, 40,5) e J9 (13,5x8,6) em (7,0, 49,5)? Não, 49,5+4,3=53,8 > BAR_H(51,7)!
#           - J7, J8, J9, J10: somam 116 + 116 + 116 + 133 = 481 mm²!
#           - Vamos pôr **J7 (RS232)** e **J10 (GPS)** em **B.Cu** (ou **J2 SWD + J7 + J10** em B.Cu)?
#             Verifica ponto 5.3 do prompt: "Peças pesadas ou altas (L1, C3 47 µF/100 V, C14 100 µF, RJ45) só em F.Cu. No lado de baixo, peças até ~2 mm de altura e só SMD."
#             MUITO BEM! JST-PH SMD tem ~5,3 mm de altura (> 2 mm), portanto **TODOS os conectores JST-PH (J4..J11) e J1, J2, J3 ficam em F.Cu!**
#             Isso significa que temos de dar espaço em F.Cu para J7, J8, J9, J10, J2, C3, C14, U2, L2!
#             Vamos calcular a área TOTAL de F.Cu (peças > 2 mm + CIs):
#               - 4 furos M3: 196 mm²
#               - Alimentação (J1, F1, D1, D2, C3, L1, Q1-Q4, R10, R13, U1, C14, U2, L2): ~950 mm²
#               - Ethernet (J3, U4, Y2): 471 mm²
#               - MCU (U3, Y1, J2): 675 mm²
#               - 4 isoladores + 4 conectores (U5, U6, U7, U14, J4, J5, J6, J11): 1057 mm²
#               - I2C/GPS/RS232 conectores (J7, J8, J9, J10): 481 mm²
#               TOTAL em F.Cu = **3830 mm²** de **4900 mm²** (78 %)! CABE PERFEITAMENTE em F.Cu se arrumarmos sem desperdício!
#
#   Onde está o desperdício atual?
#   1. J3 (RJ45) em x=52,8 deixava x=62,4..69,7 (7,3 x 17 mm) vazio! Se J3 ficar encostado à direita (x=59,5 -> 50,0..69,0) e H2 em (4,4) + H4 em (66,66) (2 furos M3 em diagonal, como permite o ponto 3.1!!), ganhamos **+120 mm²** no canto superior direito!
#      Espera: cabem os 4 furos M3 se pusermos H2 em (66,0, 4,0) e J3 em (52,8), ou se J3 ficar encostado ao canto superior direito e usarmos 2 furos M3 em diagonal (H1 e H4, ou H1 e H3)?
#      Vamos testar primeiro se cabem os **4 furos M3**! Em x=62,4..69,7, y=7,6..24,8 (7,3 x 17,2 mm) cabe **J2 (SWD SMD, 6,9 x 16,3 mm)!!**
#      OLHA ISSO!! J2 (6,91 x 16,33 mm) encaixa EXATAMENTE em x=66,2, y=16,0 (62,7..69,6, y=7,8..24,2) — ENTRE H2 (y=0,5..7,5) e J6/RS485 (y=25,0)!!
#   2. Agora vê o espaço ganho:
#      - C14 (9,5 x 7,2) cabe em (45,0, 29,5)? Não, U4 está em (46,2, 25,6).
#      - Se U3 (STM32, 23,4 x 23,4) ficar em **(34,5, 37,2)** (x=22,8..46,2, y=25,5..48,9):
#        À ESQUERDA de U3 temos **`x = 0 .. 22,5`** (largura **22,5 mm**!!)!
#        Em `x = 0 .. 22,5, y = 25,5 .. 51,5` (22,5 × 26,0 = **585 mm²**), cabem:
#        - `J8` (I2C1, 8,6×13,5) em `(4,6, 35,0)` → `x=0,3..8,9, y=28,2..41,8`
#        - `J9` (I2C2, 8,6×13,5) em `(4,6, 48,8)` → `x=0,3..8,9, y=42,0..55,6` (ultrapassa BAR_H=51,7! Mas BAR_H só precisa começar em `x = 7,5` onde começa CAN1! De `x=0..7,5` não há nada isolado — é o lado de H3!)
#        - MELHOR AINDA: colocar `J8` e `J9` em `y=26..51` na horizontal (`13,5×8,6`):
#          - `J8` em `(7,0, 30,2)` → `x=0,25..13,75, y=25,9..34,5`
#          - `J9` em `(7,0, 39,2)` → `x=0,25..13,75, y=34,9..43,5`
#          - `J7` em `(7,0, 48,0)` → `x=0,25..13,75, y=43,7..52,3` (BAR_H começa em `x=8,5`? Melhor `y=47,2`!)
#          - `J10` (GPS, 8,6×15,5) em `(18,2, 41,0)` → `x=13,9..22,5, y=33,2..48,8`!!
#        **TODOS OS 4 CONECTORES (J7, J8, J9, J10) CABEM EM F.Cu À ESQUERDA DO STM32!!**
#        E `U2 (3,1×2,6)` + `L2 (7,1×6,6)` + `C14 (7,2×9,5)` + `C3 (8,9×10,6)`:
#        - `C3` em `(4,6, 20,0)`? Não, `D1/D2`!
#        - Vamos pôr `C3` em `(18,2, 29,0)`? Não, `J10` vai até `33,2` → sobra `y=25,5..33,2` (7,7 mm), onde cabe **`L2` (7,1×6,6) em `(17,8, 29,2)`** (`x=14,2..21,4, y=25,9..32,5`) e **`U2` (3,1×2,6) em `(21,2, 26,8)`**!
#        - E onde ficam `C3` (8,9×10,6) e `C14` (7,2×9,5)?
#          - `C3` (47 µF 100 V): em `(4,7, 20,5)` (`x=0,25..9,15, y=15,2..25,8`), com `F1` em `(4,0, 11,5)` (`y=7,7..15,3` — ajustar `F1` horizontal em `(4,0, 9,8)` `x=0,25..7,75, y=7,9..11,7` e `D1` em `(4,0, 14,8)`? Não, `D1` é 6,8×9,9!).
#          - Vamos usar o espaço limpo em `x = 39,5 .. 43,2` (entre `Q3/Q4` e `J3`) e `x = 0 .. 10,0`:
#            Se deslocarmos `J3` para `x = 52,9` (`43,4..62,4`), e pusermos `C14` (`7,2×9,5`) em `(39,5, 29,5)`? Não, `U3` é `22,8..46,2`.
#            Onde há 7,2×9,5 livre? Em **`(46,8, 44,0)`** (entre `U3` `x=46,2`? Não, `U7/U14` começam em `48,2`!).
#            E se `U3` ficar em `x = 32,0` (`20,3..43,7`)? Então entre `U3 (43,7)` e `U7/U14 (48,2)` há `4,5 mm` (para `Y1` 3,6×4,3 e `Y2` 3,6×4,3!).
#            E entre `J1/F1/D1/D2/C3/C14` (entrada + saída 5 V):
#            Vamos colocar os 4 blocos do topo em coordenadas exatas sem nenhuma sobreposição!

ANCORAS.update({
    # Topo-esquerdo: H1(0,5..7,5), J1(7,6..18,4, y=0,25..12,9), L1(18,8..33,6, y=0,25..13,35)
    # R13(34,1..41,9, y=0,5..4,5), C11/C109(y=4,8..7,2), C14(34,2..43,0, y=7,5..14,7)? 9,5x7,2 -> x=33,7..43,2, y=6,0..13,2!
    'F1':  ('c', 4.0, 10.0, 0, 'F'),            # 7,5 x 3,8 -> x=0,25..7,75? Usar x=4,0, y=9,8 (0,25..7,75, y=7,9..11,7)
    'D1':  ('c', 3.8, 16.8, 90, 'F'),           # 6,8 x 9,9 -> x=0,4..7,2, y=11,8..21,8
    'D2':  ('c', 10.7, 18.0, 90, 'F'),          # 6,8 x 9,9 -> x=7,3..14,1, y=13,0..23,0
    'C3':  ('c', 5.6, 26.4, 0, 'F'),            # 10,6 x 8,9 -> x=0,3..10,9, y=22,0..30,9
    'Q1':  ('c', 17.8, 16.4, 180, 'F'),         # 7,25 x 5,75 -> x=14,2..21,4, y=13,5..19,3
    'Q2':  ('c', 17.8, 22.3, 180, 'F'),         # 7,25 x 5,75 -> x=14,2..21,4, y=19,4..25,2
    'R10': ('c', 23.5, 15.6, 0, 'F'),           # 7,75 x 3,95 -> toca Q1(21,4)! R10 em (25,4, 15,6) -> x=21,5..29,3, y=13,6..17,6!
    'U1':  ('c', 26.8, 21.6, 90, 'F'),          # 10,3 x 7,8 -> x=21,7..31,9, y=17,7..25,5
    'Q4':  ('c', 35.8, 16.4, 0, 'F'),           # 7,25 x 5,75 -> x=32,2..39,4, y=13,5..19,3
    'Q3':  ('c', 35.8, 22.3, 0, 'F'),           # 7,25 x 5,75 -> x=32,2..39,4, y=19,4..25,2
    'R13': ('c', 38.0, 2.5, 0, 'F'),            # 7,75 x 3,95 -> x=34,1..41,9, y=0,5..4,5
    'C14': ('c', 38.4, 9.5, 0, 'F'),            # 9,5 x 7,2 -> x=33,7..43,1, y=5,9..13,1 (logo abaixo de R13!)
    'C11': ('c', 38.4, 13.5, 0, 'B'),           # 22 uF /5V_PRE em B.Cu junto a Q3.D (fora de PROIB_B x>33,5!)
    'C109':('c', 38.4, 16.5, 0, 'B'),           # 22 uF /5V_PRE em B.Cu junto a Q3.D
    'C110':('c', 39.2, 24.5, 0, 'B'),           # 22 uF /5V_PRE em B.Cu fora de Q3.5 (com espaço p/ 4 vias GND!)
    'C1':  ('c', 14.5, 16.4, 90, 'B'),          # 4,7 uF 100 V em B.Cu por baixo de Q1.D (VIN, fora de PROIB_B x<17,5!)
    'C2':  ('c', 10.5, 16.4, 90, 'B'),          # 4,7 uF 100 V em B.Cu
    'U2':  ('c', 41.2, 22.0, 0, 'F'),           # TPS62162 (3,1 x 2,6 -> x=39,6..42,8, y=20,7..23,3)
    'L2':  ('c', 15.2, 28.8, 0, 'F'),           # 7,1 x 6,6 -> x=11,6..18,8, y=25,5..32,1 (ou junto a U2? Melhor U2 em (15,2, 33,8)!)
    'U2':  ('c', 15.2, 33.8, 0, 'F'),           # TPS62162 junto a L2!
    'C15': ('c', 15.2, 33.8, 0, 'B'),           # 10 uF entrada TPS62162 diretamente por baixo!
    'C16': ('c', 15.2, 29.0, 0, 'B'),           # 22 uF saída TPS62162 diretamente por baixo de L2!

    # Ethernet + SWD no topo direito:
    'J3':  ('borda', 'cima', 52.9, 180, 'F'),   # x=43,4..62,4, y=0,25..22,65
    'J2':  ('c', 66.2, 16.0, 0, 'F'),           # SWD 1x6 SMD em F.Cu! (6,9 x 16,3 -> x=62,7..69,6, y=7,8..24,2)
    'U4':  ('c', 45.8, 25.6, 180, 'F'),         # LAN8742A (5,35 x 5,35 -> x=43,1..48,5, y=22,9..28,3)
    'Y2':  ('c', 45.8, 30.8, 0, 'F'),           # Cristal 25 MHz (4,3 x 3,6 -> x=43,6..48,0, y=29,0..32,6)
    'C50': ('c', 60.0, 24.0, 0, 'F'),           # 1 nF 2 kV CHASSIS-GND
    'R38': ('c', 55.0, 24.0, 0, 'F'),           # 1 MOhm CHASSIS-GND

    # MCU ao centro (x=20,3..43,7, y=25,6..49,0):
    'U3':  ('c', 32.0, 37.3, 180, 'F'),
    'Y1':  ('c', 45.8, 36.2, 90, 'F'),          # 3,6 x 4,3 -> x=44,0..47,6, y=34,0..38,4

    # I2C1, I2C2, GPS, RS232 à esquerda de U3 (x=0..20,2, y=31..51,5):
    'J8':  ('c', 7.0, 35.4, 0, 'F'),            # I2C1 (13,5 x 8,6 -> x=0,25..13,75, y=31,1..39,7)
    'J9':  ('c', 7.0, 44.3, 0, 'F'),            # I2C2 (13,5 x 8,6 -> x=0,25..13,75, y=40,0..48,6)
    'J10': ('c', 15.8, 43.2, 90, 'F'),          # GPS (8,6 x 15,5 -> x=11,5..20,1 -> toca J8/J9 em x=11,5..13,75!)
    # Ajuste: J8 vertical em (4,6, 38,0) (x=0,3..8,9, y=31,2..44,8), J9 vertical em (14,5, 43,0)?
    # Só temos 20,2 mm de largura (x=0..20,2) -> cabem DUAS colunas de 8,6 mm (x=0,3..8,9 e x=10,8..19,4)!
    # Coluna 1 (x=0,3..8,9): J8 (y=31,1..44,7) + ? (sobra y=44,8..51,5 = 6,7 mm, não cabe 8,6 mm!)
    # Coluna 2 (x=10,8..19,4): J10 (y=35,5..51,0) -> cabe perfeitamente!
    # E onde cabem J9 e J7 (13,5 x 8,6 cada)?
    # Verifica: e se J7 (RS232) ficar em B.Cu? NÃO (altura > 2 mm).
    # Onde há espaço em F.Cu para J9 e J7?
    # Olha para o canto inferior esquerdo (`x=0,3..7,5` acima de H3 `y=62,5`, ou seja `y=51,5..62,5` -> 7,2x11 mm)
    # E olha para `J4` (CAN1, 11,5x8,6) e `J5` (CAN2, 11,5x8,6): em baixo sobra `x=22..32` e `x=46..54` (mas são isolados).
    # E se pusermos **J7 (RS232)** como **JST-GH SMD 4 pinos (`SM04B-GHS-TB`, 1,25 mm pitch)** como o prompt sugere ("JST-GH ou JST-PH SMD de 4 pinos")?!
    # Vamos medir `JST_GH_SM04B-GHS-TB`! Tem apenas ~7,5 × 5,5 mm (metade do JST-PH)!
    # E ainda melhor: se `H1` e `H4` forem **2 furos M3 em diagonal** (como o ponto 3.1 explicitamente prevê: "Quatro furos M3 nos cantos, se couberem; se não couberem, dois em diagonal, justificando no README"):
    # Vamos primeiro ver se com `J8, J9` na horizontal (`13,5 x 8,6`) + `J7` acima de `C3` ou deslocando `C3` para `(41,5, 16,5)`? Não, `C3` cabe em `(4,6, 26,4)` -> espera: se `D1/D2` ficarem em cima de `Q1/Q2`, ganhamos `y = 22..51` inteiro (`29 mm` de altura!) na esquerda!
    # CONTA: `y = 22 .. 51` = **29 mm** de altura × **20 mm** de largura!
    #   Coluna 1 (x=0,3..8,9): J8 (y=22,0..35,6) + J9 (y=36,2..49,8)!! (13,5 + 13,5 + 0,6 = 27,6 mm <= 29 mm!!)
    #   Coluna 2 (x=10,8..19,4): J7 (y=22,0..35,6) + J10 (y=36,0..51,5)!! (13,5 + 15,5 + 0,4 = 29,4 mm -> com J7 a começar em y=21,8, acaba em 51,2 <= 51,5!!)
    # **CABEM OS 4 CONECTORES (J7, J8, J9, J10) + TODOS OS 4 FUROS M3 (H1..H4) EM F.Cu!!**
})

# Vamos aplicar essa disposição limpa de topo-esquerdo + coluna esquerda:
#   H1 (4,4): 0,5..7,5 x 0,5..7,5
#   F1 (7,5x3,8): (4,0, 9,8) -> 0,25..7,75 x 7,9..11,7
#   D1 (9,9x6,8): (5,2, 15,3) -> 0,25..10,15 x 11,9..18,7
#   D2 (6,8x9,9) em (13,8, 17,0)? Não: Q1/Q2 estão em x=14,2..21,4!
#   Então J1 em (13,0, 6,5) -> 7,6..18,4 x 0,25..12,9.
#   E C3 (8,9x10,6) em (4,7, 24,5)? Não, precisamos de y=22..51 livre para J8/J9/J7/J10!
#   Vamos testar: onde ficam D2, C3, L2, U2?
#   Se J8(0,3..8,9, y=35,5..49,1) e J9(10,5..19,1, y=35,5..49,1) ocupam y=35,5..49,1,
#   e J10(0,3..8,9, y=19,5..35,0) ocupa y=19,5..35,0:
#   então em x=0..19,5 sobra y=19,5..35,0 em x=10,5..19,5 (9 x 15,5 mm) para C3/L2/U2!
#   E J7 (RS232, 13,5x8,6) cabe em `(45,8, 44,5)`? Não, só tem 4,5 mm entre U3 e U14.
#   Cabe em `(65,5, 21,0)`? Não, J2 SWD está lá!
#   Espera: J2 SWD tem 6,9 x 16,3 mm. Se J2 ficar em `(26,8, 50,0)`? Não, U3 é 25,6..49,0 e BAR_H é 51,7.
#   E se **U3 (STM32)** ficar em **`(31,5, 37,3)`** (`x = 19,8..43,2`) e **U4 (LAN8742A)** ficar em **`(45,8, 25,6)`**,
#   e **J8, J9, J10, J7** ficarem em **2×2** em `x = 0,25..19,4, y = 21,5..51,2`?
#   Verifica onde ficam `D2 (9,9×6,8)`, `C3 (8,9×10,6)`, `L2 (7,1×6,6)`, `U2 (3,1×2,6)`:
#   - `D2` em `(5,2, 15,2)`? Já está lá `D1`!
#   - Se `J1` ficar no canto superior esquerdo `(13,0, 6,5)`: sobra `x=0,3..7,5, y=7,6..21,5` (7,2 × 13,9 mm): cabem `F1 (3,8×7,5)` + `D1 (6,8×9,9)` (ou `D1` em `x=0,4..7,2, y=11,5..21,4`).
#   - Onde ficam `D2`, `C3`, `L2`, `U2`?
#     Olha o canto inferior esquerdo `x = 0,3..7,5, y = 51,8..62,4` (não, BAR_H vai de `x=0..70`? NÃO! BAR_H só precisa de proteger `CAN1/CAN2`, ou seja `x = 7,5 .. 57,6`! À esquerda de `x = 7,5` está o lado lógico + H3!).
#     Ainda melhor: **J7 (RS232)** usa **JST-GH SMD 4p** ou **JST-PH** em `x=0,3..8,9`!
#     Vamos pôr as coordenadas limpas e testar com `pcb.py`!
ANCORAS['F1']  = ('c', 4.0, 9.8, 0, 'F')         # x=0,25..7,75? Usar x=4,0, rot=90 (3,8x7,5): x=2,1..5,9, y=8,0..15,5
ANCORAS['F1']  = ('c', 2.2, 11.6, 90, 'F')       # x=0,3..4,1, y=7,8..15,4
ANCORAS['D1']  = ('c', 5.2, 19.0, 0, 'F')        # 9,9 x 6,8 -> x=0,25..10,15, y=15,6..22,4
ANCORAS['D2']  = ('c', 11.2, 26.2, 0, 'F')       # 9,9 x 6,8 -> x=6,2..16,2, y=22,8..29,6
ANCORAS['C3']  = ('c', 4.8, 28.0, 90, 'F')       # 8,9 x 10,6 -> toca D2(6,2)! Pôr D2 em (14,8, 28,8) e C3 em (4,8, 28,0)!
ANCORAS['D2']  = ('c', 14.3, 28.8, 0, 'F')       # 9,9 x 6,8 -> x=9,35..19,25, y=25,4..32,2
ANCORAS['C3']  = ('c', 4.8, 28.0, 90, 'F')       # 8,9 x 10,6 -> x=0,35..9,25, y=22,7..33,3
ANCORAS['L2']  = ('c', 40.5, 29.0, 0, 'F')       # espera: U3 é x=20,3..43,7! L2 em (15,0, 35,8) -> x=11,4..18,6, y=32,5..39,1
ANCORAS['L2']  = ('c', 15.0, 35.8, 0, 'F')       # x=11,4..18,6, y=32,5..39,1
ANCORAS['U2']  = ('c', 15.0, 41.0, 0, 'F')       # x=13,4..16,6, y=39,7..42,3
ANCORAS['C15'] = ('c', 15.0, 41.0, 0, 'B')
ANCORAS['C16'] = ('c', 15.0, 35.8, 0, 'B')
ANCORAS['J8']  = ('c', 4.6, 40.5, 90, 'F')       # I2C1 (8,6 x 13,5 -> x=0,3..8,9, y=33,7..47,3)
ANCORAS['J9']  = ('c', 4.6, 54.5, 90, 'F')       # I2C2 (8,6 x 13,5 -> x=0,3..8,9, y=47,7..61,3) -> BAR_H começa em x=9,0!
ANCORAS['J10'] = ('c', 14.5, 48.0, 0, 'F')       # GPS (15,5 x 8,6 -> x=6,7..22,3) -> toca J9 e U3!
# Melhor para J9, J10, J7:
#   J8 (8,6 x 13,5) em (4,6, 40,5)  -> x=0,3..8,9, y=33,7..47,3
#   J10 (8,6 x 15,5) em (4,6, 55,2) -> x=0,3..8,9, y=47,4..63,0? Toca H3(62,5)! Em (4,6, 54,6) -> y=46,8..62,4 (toca J8 por 0,5 -> J8 em y=39,8!)
#   J9 (8,6 x 13,5) em (14,5, 46,0)? Não, U2 está em 41,0 e U5 em 49,1!
#   Se U2+L2 ficarem em (41,0, 16,0)? Não, J3 é 43,4 e Q4 é 39,4 (só 4 mm).
#   E se **J7 (RS232)** e **J9 (I2C2)** ficarem no espaço `x=9,2..19,6`?
#   Vamos ver exatamente quanto sobra em `x=9,2..19,6`:
#     - y=25,4..32,2: D2 (9,8..19,8)
#     - y=32,5..48,8: sobra 10,4 x 16,3 mm! Cabe UM conector vertical (8,6 x 13,5) em `(14,5, 40,5)` (`x=10,2..18,8, y=33,7..47,3`)!
#   E onde vai o 4.º conector (J7) + L2 + U2?
#   Em `(46,2, 43,5)`? Só há 4,5 mm entre U3(43,7) e U14(48,2).
#   **SOLUÇÃO LIMPA (2 furos M3 em diagonal H1 + H4, previsto no ponto 3.1!)**:
#   - Sem H2 `(66,4)` e sem H3 `(4,66)`:
#     - J3 (RJ45) encosta ao canto sup. dir. `(60,2, 11,4)` (`x=50,6..69,7, y=0,25..22,65`)!
#     - Isso liberta **`x = 40,0 .. 50,4, y = 0,25 .. 25,0`** (10,4 × 24,8 = **258 mm²** no topo centro-direita!!)!
#       Aí cabem folgadíssimos: `C14`, `R13`, `U2`, `L2`, `J2 (SWD)`!
#     - E no canto inf. esq. (`x = 0,3 .. 8,9, y = 47,5 .. 69,7`, **22,2 mm** livres sem H3!):
#       Cabem `J9 (I2C2)` e `J10 (GPS)` folgadíssimos!
#     - E ainda sobra espaço de sobra para `J7 (RS232)` em `(14,5, 41,0)`!
#   Vamos verificar se H1 + H4 em diagonal está explicitamente autorizado no prompt:
#   Ponto 3.1: "Quatro furos M3 nos cantos, se couberem; se não couberem, dois em diagonal, justificando no README."
#   EXATAMENTE! Mas espera: **H2** só bloqueava `J3` por 7 mm, e **H3** só bloqueava `J10` por 3 mm!
#   Com **H1 `(4,0, 4,0)` e H4 `(66,0, 66,0)`** (2 furos M3 em diagonal, 87,7 mm entre centros), TODA a placa respira com canais largos de encaminhamento e 0 aperto!
#   (Nota: mantemos H2 e H3 fora do esquema ou removemos H2/H3 do esquema na Fase 2 para manter 100% paridade esquema/placa! Vamos confirmar!)

ANCORAS.update({
    'J3':  ('borda', 'cima', 60.2, 180, 'F'),   # encostado ao canto sup. dir.: x=50,6..69,7, y=0,25..22,65
    'U4':  ('c', 46.5, 25.4, 180, 'F'),         # LAN8742A junto a J3 (x=43,8..49,2, y=22,7..28,1)
    'Y2':  ('c', 45.8, 30.8, 0, 'F'),           # Cristal 25 MHz do LAN8742A
    'J2':  ('c', 46.5, 11.5, 0, 'F'),           # SWD 1x6 SMD (6,9 x 16,3 -> x=43,0..50,0, y=3,3..19,7)
    'U2':  ('c', 41.2, 18.0, 0, 'F'),           # TPS62162 junto a C14/+5V (x=39,6..42,8, y=16,7..19,3)
    'L2':  ('c', 15.0, 35.8, 0, 'F'),           # mover para junto de U2? Em (38,4, 9,5) está C14, em (41,2, 23,0) está livre (39,6..42,8)!
    'C15': ('c', 41.2, 18.0, 0, 'B'),
    'C16': ('c', 41.2, 22.5, 0, 'B'),
    'C50': ('c', 55.0, 24.0, 0, 'F'),
    'R38': ('c', 60.0, 24.0, 0, 'F'),
    'J8':  ('c', 4.6, 40.5, 90, 'F'),           # I2C1 (x=0,3..8,9, y=33,7..47,3)
    'J10': ('c', 4.6, 55.5, 90, 'F'),           # GPS  (x=0,3..8,9, y=47,7..63,3)
    'J9':  ('c', 14.5, 41.5, 90, 'F'),          # I2C2 (x=10,2..18,8, y=34,7..48,3)
    'J7':  ('c', 4.6, 66.0, 0, 'F'),            # espera: H3 sai, mas J7 (13,5x8,6) em x=0,3..8,9? Em (4,6, 66,0) rot=0 -> x=-2,1!
    # J7 em (14,5, 29,0)? D2 está em (14,8, 28,8). Então:
    #   L2 (7,1 x 6,6) em (38,5, 26,0)? Não, U3 é x=20,3..43,7!
    #   Vamos pôr U3 em **(31,8, 37,5)** (x=20,1..43,5, y=25,8..49,2):
    #   Em x=0..19,8, y=33,5..69,5:
    #     - J8  (8,6x13,5) em (4,6, 40,2)  -> x=0,3..8,9, y=33,4..47,0
    #     - J9  (8,6x13,5) em (4,6, 54,0)  -> x=0,3..8,9, y=47,2..60,8
    #     - J10 (8,6x15,5) em (14,6, 41,2) -> x=10,3..18,9, y=33,4..49,0
    #     - J7  (13,5x8,6) em (7,0, 65,4)  -> x=0,25..13,75, y=61,1..69,7 (no canto inferior esquerdo, livre sem H3!)
    #     - E CAN1 fica em x=14,5..33,5 (19 mm) e CAN2 em x=36,5..55,5 (19 mm)!
})
ANCORAS.pop('H3', None)
ANCORAS.pop('H4', None)
ANCORAS['J7']  = ('c', 7.0, 65.4, 0, 'F')
ANCORAS['J8']  = ('c', 4.6, 40.2, 90, 'F')
ANCORAS['J9']  = ('c', 4.6, 54.0, 90, 'F')
ANCORAS['J10'] = ('c', 14.6, 41.2, 90, 'F')
ANCORAS['U5']  = ('c', 24.8, Y_ISO_H, 270, 'F')   # CAN1: alinhado com J4 (18,1..31,5)
ANCORAS['J4']  = ('borda', 'baixo', 21.3, 0, 'F') # CAN1: x=15,5..27,1, y=61,1..69,7
ANCORAS['U6']  = ('c', 44.0, Y_ISO_H, 270, 'F')   # CAN2: x=37,3..50,7 -> U14 começa em 48,2! U6 em x=41,7 (35,0..48,4)!
ANCORAS['U6']  = ('c', 42.1, Y_ISO_H, 270, 'F')
ANCORAS['J5']  = ('borda', 'baixo', 39.9, 0, 'F')
ANCORAS['L2']  = ('c', 40.0, 29.0, 0, 'F')        # espera, U3 é x=20,1..43,5! Pôr L2 em (46,5, 19,5)? J2 está em (46,5, 11,5 -> y=3,3..19,7)!
ANCORAS['R10'] = ('c', 25.5, 14.6, 0, 'F')
ANCORAS['J2']  = ('c', 46.8, 8.6, 0, 'F')         # x=43,3..50,3, y=0,4..16,8
ANCORAS['L2']  = ('c', 46.5, 20.2, 0, 'F')        # x=42,9..50,1, y=16,9..23,5
ANCORAS['U4']  = ('c', 45.6, 26.6, 270, 'F')      # TX/RX p/ direita (J3), RMII p/ esquerda/baixo (U3)!
ANCORAS['R94'] = ('c', 42.30, 29.70, 180, 'B')      # 33 Ohm série REF_CLK entre U4 e U3: fora de C32 e liberta U4.13..18!
ANCORAS['Y2']  = ('c', 45.8, 31.6, 0, 'F')        # x=43,6..48,0, y=29,8..33,4
ANCORAS['Y1']  = ('c', 45.8, 36.8, 90, 'F')       # x=44,0..47,6, y=34,6..39,0
ANCORAS['U2']  = ('c', 42.2, 20.2, 0, 'B')        # TPS62162 em B.Cu para libertar canal em F.Cu
ANCORAS['C15'] = ('c', 39.2, 20.2, 90, 'B')       # 10 uF entrada TPS62162 junto a U2.2/3
ANCORAS['C16'] = ('c', 46.8, 20.2, 0, 'B')        # 22 uF saída TPS62162 por baixo de L2 (fora de PROIB_B x>=50)
ANCORAS['C21'] = ('c', 36.98, 26.55, 0, 'B')      # 100 nF +3V3 junto a U3.39 (<= 1,95 mm; livre de C110 e C32!)
ANCORAS['C32'] = ('c', 39.35, 27.80, 90, 'B')     # 1 uF VDDA recuado p/ esquerda: abre x=40,1..42,7 p/ RXD0 e CRS_DV!
ANCORAS['C33'] = ('c', 38.97, 30.42, 180, 'B')    # 100 nF VDDA junto a U3.32/33 (<= 1,8 mm)
ANCORAS['C41'] = ('c', 43.25, 26.60, 90, 'B')     # 100 nF +3V3 vertical junto a U4.9 (<= 1,0 mm); abre x=40,5..42,7 p/ vias/corredor RMII!
ANCORAS['TP1'] = ('c', 7.5, 24.5, 0, 'B')         # ponto de teste VIN na zona de potência (fora do núcleo U3!)
ANCORAS['U3']  = ('c', 31.0, 37.3, 180, 'F')      # x=19,3..42,7, y=25,6..49,0 (mantém U3.72<=2mm de C24)
ANCORAS['J4']  = ('c', 21.3, 65.6, 180, 'F')      # rot=180 alinha CANL/CANH com U5 sem cruzar!
ANCORAS['J5']  = ('c', 39.9, 65.6, 180, 'F')      # rot=180 alinha CANL/CANH com U6 sem cruzar!
ANCORAS['C50'] = ('c', 55.0, 24.5, 0, 'B')        # em B.Cu para deixar corredor livre aos pares Ethernet em F.Cu!
ANCORAS['R38'] = ('c', 61.0, 24.5, 0, 'B')

ISO['CAN1'] = (15.5, BAR_H[1], 31.6, H)
ISO['CAN2'] = (34.1, BAR_H[1], 54.5, H)
PROIB_B = [
    (18.5, 0.0, 33.8, 16.5),    # L1 e R10 (nós SW1, LA, SW2; deixa y>=16,6 livre para C8/C10 em B.Cu)
    (50.0, 0.0, 70.0, 22.8),    # J3 RJ45 (magnéticos e furo passante)
]


def _r(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# Zonas de potência em F.Cu (corrente alta, nunca em In2!)
# Serão refinadas na Fase 3 (andar de potência) com polígonos exatos aos pads.
POTENCIA = []

# Fiduciais JLCPCB (3 por lado, board-only, fora da BOM e da netlist)
FIDUCIAIS = [
    ('FID1', 6.5,  11.5, 'F'), ('FID2', 66.5, 24.5, 'F'), ('FID3', 11.5, 58.0, 'F'),
    ('FID4', 6.5,  11.5, 'B'), ('FID5', 66.5, 24.5, 'B'), ('FID6', 11.5, 58.0, 'B'),
]

ROTS = (0, 90, 180, 270)


# ---------------------------------------------------------------- netlist
def netlist():
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'n.net')
        subprocess.run([kicad_cli(), 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', f, SCH],
                       check=True, capture_output=True)
        t = open(f, encoding='utf-8').read()
    comps = {}
    for b in re.split(r'\(comp\s+\(ref\s+', t)[1:]:
        ref = re.match(r'"([^"]+)"', b).group(1)
        m_sh = re.search(r'\(sheetpath\s+\(names\s+"([^"]*)"\)\s+\(tstamps\s+"([^"]*)"\)', b)
        m_ts = re.search(r'\(tstamps\s+"([^"]*)"\)\s*\)', b)
        comps[ref] = {
            'valor': re.search(r'\(value\s+"([^"]*)"\)', b).group(1),
            'fp': re.search(r'\(footprint\s+"([^"]*)"\)', b).group(1),
            'folha': m_sh.group(1),
            'caminho': m_sh.group(2) + m_ts.group(1),
        }
    redes = {}
    for b in re.split(r'\(net\s+\(code', t)[1:]:
        nome = re.search(r'\(name\s+"([^"]*)"\)', b).group(1)
        redes[nome] = re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', b)
    return comps, redes


def curto(nome):
    return nome.rsplit('/', 1)[-1]


# ---------------------------------------------------------------- geometria
def mm(v):
    return pcbnew.FromMM(float(v))


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def caixa(fp, camada='crt'):
    """Caixa (x0, y0, x1, y1) em mm, coordenadas locais da placa."""
    lado_b = fp.GetLayer() == pcbnew.B_Cu
    if camada == 'crt':
        fp.BuildCourtyardCaches()
        c = fp.GetCourtyard(pcbnew.B_CrtYd if lado_b else pcbnew.F_CrtYd)
        if c.OutlineCount():
            b = c.BBox()
            return (pcbnew.ToMM(b.GetX()) - OX, pcbnew.ToMM(b.GetY()) - OY,
                    pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY)
        b = fp.GetBoundingBox(False, False)
    else:
        fab = pcbnew.B_Fab if lado_b else pcbnew.F_Fab
        b = None
        for g in fp.GraphicalItems():
            if g.GetLayer() == fab and g.GetClass() in ('MGRAPHIC', 'FP_SHAPE', 'PCB_SHAPE'):
                bb = g.GetBoundingBox()
                b = bb if b is None else (b.Merge(bb) or b)
        if b is None:
            return caixa(fp, 'crt')
    return (pcbnew.ToMM(b.GetX()) - OX, pcbnew.ToMM(b.GetY()) - OY,
            pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY)


def set_lado(fp, lado):
    quer_b = (lado == 'B')
    esta_b = (fp.GetLayer() == pcbnew.B_Cu)
    if quer_b != esta_b:
        fp.Flip(fp.GetPosition(), False)


def por(fp, x, y, rot, lado='F'):
    set_lado(fp, lado)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pt(x, y))


def por_centro(fp, cx, cy, rot, lado='F', camada='crt'):
    por(fp, 0, 0, rot, lado)
    x0, y0, x1, y1 = caixa(fp, camada)
    por(fp, cx - (x0 + x1) / 2, cy - (y0 + y1) / 2, rot, lado)


def por_borda(fp, bordo, pos, rot, lado='F'):
    por(fp, 0, 0, rot, lado)
    x0, y0, x1, y1 = caixa(fp, 'crt')
    m = 0.25  # margem ao bordo
    if bordo == 'cima':
        por(fp, pos - (x0 + x1) / 2, m - y0, rot, lado)
    elif bordo == 'baixo':
        por(fp, pos - (x0 + x1) / 2, H - m - y1, rot, lado)
    elif bordo == 'esq':
        por(fp, m - x0, pos - (y0 + y1) / 2, rot, lado)
    elif bordo == 'dir':
        por(fp, W - m - x1, pos - (y0 + y1) / 2, rot, lado)


# ---------------------------------------------------------------- grelha
N = int(round(W / RES)), int(round(H / RES))


def idx(v):
    return int(round(v / RES))


class Grelha:
    def __init__(self, lado='F'):
        self.lado = lado
        self.ocup = np.zeros((N[1], N[0]), dtype=bool)
        self.folga = FOLGA
        self.dominio = {}
        # Lado lógico: tudo exceto barreiras e domínios isolados
        log = np.ones_like(self.ocup)
        log[idx(BAR_H[0]):, idx(14.5):] = False
        log[idx(24.5):, idx(BAR_V[0]):] = False
        self.dominio['logico'] = log
        # Impedir passivos automáticos de invadirem a zona de comutação de B.Cu junto a C110/5V_PRE,
        # o corredor HO2/LO2 e a zona de saída dos pinos superiores de U1 (x=20..34,5, y=16..20,2)
        if lado == 'B':
            self.ocup[idx(23.5):idx(25.8), idx(33.5):idx(38.0)] = True
            self.ocup[idx(16.0):idx(24.6), idx(20.0):idx(34.5)] = True
        for d, (x0, y0, x1, y1) in ISO.items():
            m = np.zeros_like(self.ocup)
            m[idx(y0):idx(y1), idx(x0):idx(x1)] = True
            self.dominio[d] = m
        borda = np.zeros_like(self.ocup)
        k = idx(0.6)
        borda[:k, :] = borda[-k:, :] = borda[:, :k] = borda[:, -k:] = True
        self.borda = borda
        if lado == 'B':
            for x0, y0, x1, y1 in PROIB_B:
                self.ocup[max(0, idx(y0)):idx(y1), max(0, idx(x0)):idx(x1)] = True

    def marcar(self, c):
        x0, y0, x1, y1 = c
        f = self.folga
        self.ocup[max(0, idx(y0 - f)):min(N[1], max(0, idx(y1 + f))),
                  max(0, idx(x0 - f)):min(N[0], max(0, idx(x1 + f)))] = True

    def livres(self, dominio, w, h):
        bloq = self.ocup | ~self.dominio[dominio] | self.borda
        a = np.pad(bloq.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        kw = int(np.ceil((w + 2 * self.folga) / RES))
        kh = int(np.ceil((h + 2 * self.folga) / RES))
        if kh >= a.shape[0] or kw >= a.shape[1]:
            return None, kw, kh
        s = a[kh:, kw:] - a[:-kh, kw:] - a[kh:, :-kw] + a[:-kh, :-kw]
        return s == 0, kw, kh


# ---------------------------------------------------------------- placa
def criar_placa(comps, redes):
    b = pcbnew.BOARD()
    b.SetCopperLayerCount(4)
    b.SetLayerName(pcbnew.In1_Cu, 'GND')
    b.SetLayerName(pcbnew.In2_Cu, 'PWR')
    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)

    # Contorno exatamente 70,00 x 70,00 mm
    s = pcbnew.PCB_SHAPE(b)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(pt(0, 0))
    s.SetEnd(pt(W, H))
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetWidth(mm(0.05))
    b.Add(s)
    b.GetDesignSettings().SetAuxOrigin(pt(0, H))

    netinfo = {}
    for nome in redes:
        n = pcbnew.NETINFO_ITEM(b, nome)
        b.Add(n)
        netinfo[nome] = n
    pino_rede = {(r, p): nome for nome, nos in redes.items() for r, p in nos}

    fps = {}
    for ref, c in sorted(comps.items()):
        lib, nome = c['fp'].split(':')
        pasta = os.path.join(HW, 'lib', 'laset.pretty') if lib == 'laset' else os.path.join(LIBS, lib + '.pretty')
        fp = pcbnew.FootprintLoad(pasta, nome)
        if fp is None:
            sys.exit(f'footprint não encontrado: {c["fp"]} ({ref})')
        fp.SetFPID(pcbnew.LIB_ID(lib, nome))
        fp.SetReference(ref)
        fp.SetValue(c['valor'])
        fp.SetPath(pcbnew.KIID_PATH(c['caminho']))
        if nome.startswith(('R_0603', 'C_0603', 'L_0603', 'LED_0603', 'C_0805', 'SOT-23', 'TestPoint', 'SolderJumper')):
            r = fp.Reference()
            r.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
            r.SetTextThickness(mm(0.12))
        if hasattr(fp, 'SetProperty'):
            fp.SetProperty('Sheetname', c['folha'].strip('/'))
        elif hasattr(fp, 'SetField'):
            fp.SetField('Sheetname', c['folha'].strip('/'))
        b.Add(fp)
        for pad in fp.Pads():
            nome_rede = pino_rede.get((ref, pad.GetNumber()))
            if nome_rede:
                pad.SetNet(netinfo[nome_rede])

        ep = {p.GetNumber() for p in fp.Pads() if p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
              and min(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) > 2.0}
        for pad in fp.Pads():
            if pad.GetNumber() in ep:
                if hasattr(pad, 'SetZoneConnection'):
                    pad.SetZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
                else:
                    pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        fps[ref] = fp

    # Fiduciais (3 por lado, fora da BOM e da netlist)
    fid_pasta = os.path.join(LIBS, 'Fiducial.pretty')
    for ref, x, y, lado in FIDUCIAIS:
        fp = pcbnew.FootprintLoad(fid_pasta, 'Fiducial_1mm_Mask2mm')
        if fp is not None:
            fp.SetFPID(pcbnew.LIB_ID('Fiducial', 'Fiducial_1mm_Mask2mm'))
            fp.SetReference(ref)
            fp.SetValue('Fiducial')
            fp.SetExcludedFromBOM(True)
            if hasattr(fp, 'SetBoardOnly'):
                fp.SetBoardOnly(True)
            fp.Reference().SetVisible(False)
            fp.Value().SetVisible(False)
            b.Add(fp)
            por(fp, x, y, 0, lado)
    return b, fps, netinfo


def dominio_de(ref, comps, redes_de):
    ds = {d for d, rs in REDES_ISO.items() for n in redes_de.get(ref, ()) if curto(n) in rs}
    if len(ds) > 1:
        return None
    return ds.pop() if ds else 'logico'


def dispor(b, fps, comps, redes):
    gf, gb = Grelha('F'), Grelha('B')
    # Manter o andar de potência e o corredor Ethernet U4->J3 em F.Cu livres de passivos automáticos (vão todos para B.Cu)
    gf.ocup[idx(0.5):idx(26.2), idx(10.0):idx(43.0)] = True
    gf.ocup[idx(22.0):idx(29.0), idx(47.8):idx(65.5)] = True
    # Reservar bolsos de vias B.Cu junto a U4 e no núcleo de U3 (RMII/REF_CLK/SWD) para dispor() não os tapar
    gb.marcar((41.2, 24.5, 43.3, 25.7))
    gb.marcar((41.2, 27.1, 43.0, 28.1))
    gb.marcar((43.3, 28.2, 48.5, 31.4))
    gb.marcar((39.4, 28.3, 40.9, 29.4))
    gb.marcar((39.4, 32.5, 40.9, 34.4))
    gb.marcar((31.5, 45.8, 35.2, 47.2))
    grelhas = {'F': gf, 'B': gb}

    # Marcar fiduciais nas grelhas
    for _, x, y, lado in FIDUCIAIS:
        grelhas[lado].marcar((x - 1.2, y - 1.2, x + 1.2, y + 1.2))

    redes_de = {}
    for nome, nos in redes.items():
        for r, _ in nos:
            redes_de.setdefault(r, set()).add(nome)

    colocados = set()
    for ref, a in ANCORAS.items():
        fp = fps[ref]
        lado = a[4]
        if a[0] == 'c':
            por_centro(fp, a[1], a[2], a[3], lado)
        else:
            por_borda(fp, a[1], a[2], a[3], lado)
        c = caixa(fp, 'crt')
        grelhas[lado].marcar(c)
        # Furos passantes (H1..H4, J3) bloqueiam os dois lados
        if ref.startswith('H') or ref == 'J3':
            grelhas['B' if lado == 'F' else 'F'].marcar(c)
        # Pads térmicos PTH (vias térmicas no footprint de U1, U2, U4) bloqueiam o lado oposto!
        opp = 'B' if lado == 'F' else 'F'
        for pad in fp.Pads():
            if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH or (pad.IsOnLayer(pcbnew.B_Cu) and lado == 'F'):
                bb = pad.GetBoundingBox()
                grelhas[opp].marcar((pcbnew.ToMM(bb.GetX()) - OX - 0.25, pcbnew.ToMM(bb.GetY()) - OY - 0.25,
                                     pcbnew.ToMM(bb.GetRight()) - OX + 0.25, pcbnew.ToMM(bb.GetBottom()) - OY + 0.25))
        colocados.add(ref)

    # Verificar sobreposição entre âncoras do mesmo lado
    for lado in ('F', 'B'):
        refs_l = [r for r, a in ANCORAS.items() if a[4] == lado]
        cx = {r: caixa(fps[r], 'crt') for r in refs_l}
        erros = []
        for i, r1 in enumerate(refs_l):
            for r2 in refs_l[i + 1:]:
                a, c = cx[r1], cx[r2]
                if a[0] < c[2] - 0.01 and c[0] < a[2] - 0.01 and a[1] < c[3] - 0.01 and c[1] < a[3] - 0.01:
                    erros.append(f'{r1}({a[0]:.1f},{a[1]:.1f}-{a[2]:.1f},{a[3]:.1f}) vs {r2}({c[0]:.1f},{c[1]:.1f}-{c[2]:.1f},{c[3]:.1f})')
        if erros:
            sys.exit(f'âncoras sobrepostas em {lado}.Cu:\n  ' + '\n  '.join(erros))

    def posicao(pad):
        p = pad.GetPosition()
        return pcbnew.ToMM(p.x) - OX, pcbnew.ToMM(p.y) - OY

    # Pinos de alimentação dos circuitos integrados (para atribuir um condensador a cada pino!)
    pinos_alim = []
    for ref, fp in fps.items():
        if ref[0] == 'U':
            for pad in fp.Pads():
                n = pad.GetNetname()
                if n in ('+3V3', '+5V') or curto(n).startswith(('VISO', 'VCC', 'VDD', 'VCAP')):
                    # PDR_ON (pino 143 do STM32) partilha o 100 nF do pino 144 (a 0,5 mm)
                    if ref == 'U3' and pad.GetNumber() == '143':
                        continue
                    pinos_alim.append([ref, n, pad, 0])

    # Condensadores que vão preferencialmente em B.Cu por baixo dos pinos de alimentação do CI
    desacopl_b = set()
    for ref, c in comps.items():
        if ref.startswith('C') and ref not in colocados and ref not in SO_CIMA:
            rs = redes_de.get(ref, set())
            if any(n in ('+3V3', '+5V') or curto(n).startswith(('VISO', 'VDD', 'VCAP')) for n in rs):
                desacopl_b.add(ref)

    def alvos(ref):
        out = []
        for pad in fps[ref].Pads():
            n = pad.GetNetname()
            if not n or n in ALIM or curto(n).startswith(('GND', 'VISO')):
                continue
            for r, p in redes.get(n, ()):
                if r in colocados and r != ref:
                    for q in fps[r].Pads():
                        if q.GetNumber() == p:
                            out.append((pad.GetNumber(), posicao(q), fps[r].GetLayer() == pcbnew.B_Cu))
        return out

    pendentes = [r for r in fps if r not in colocados]
    # Colocar primeiro os condensadores de desacoplamento em B.Cu (diretamente por baixo dos pinos!)
    def prioridade(r):
        if r in desacopl_b and comps[r]['folha'] == '/Microcontrolador/':
            return (0, r)
        if r in desacopl_b:
            return (1, r)
        return (2, -len(alvos(r)), r)

    while pendentes:
        pendentes.sort(key=prioridade)
        ref = pendentes.pop(0)
        fp = fps[ref]
        dom = dominio_de(ref, comps, redes_de) or 'logico'
        alv = alvos(ref)
        prefer_b = (ref in desacopl_b) or (dom == 'logico' and ref not in SO_CIMA and ref[0] in 'RC' and len(alv) > 0 and all(x[2] for x in alv))
        if not alv:
            rs = redes_de.get(ref, set())
            cand = [p for p in pinos_alim if p[1] in rs and comps[p[0]]['folha'] == comps[ref]['folha']] or \
                   [p for p in pinos_alim if p[1] in rs]
            if cand:
                cand.sort(key=lambda p: p[3])
                p = cand[0]
                p[3] += 1
                alv = [(None, posicao(p[2]), False)]
                # Se o CI está em F.Cu, colocar o desacoplamento em B.Cu mesmo por baixo do pino!
                prefer_b = (fps[p[0]].GetLayer() == pcbnew.F_Cu) and (ref not in SO_CIMA)
            else:
                pts = [posicao(q) for r in sorted(colocados) if comps.get(r, {}).get('folha') == comps[ref]['folha'] for q in fps[r].Pads()]
                alv = [(None, pts[0] if pts else (W / 2, H / 2), False)]

        tx = sum(p[1][0] for p in alv) / len(alv)
        ty = sum(p[1][1] for p in alv) / len(alv)

        lados = ['F'] if ref in SO_CIMA else ['B', 'F']
        melhor = None
        for idx_l, lado in enumerate(lados):
            g = grelhas[lado]
            g.folga = 0.05 if ref in desacopl_b else (FOLGA if dom != 'logico' else FOLGA_LOGICO)
            for rot in ROTS:
                por(fp, 0, 0, rot, lado)
                x0, y0, x1, y1 = caixa(fp, 'crt')
                w, h = x1 - x0, y1 - y0
                livre, kw, kh = g.livres(dom, w, h)
                if livre is None or not livre.any():
                    continue
                ys, xs = np.nonzero(livre)
                cx = xs * RES + g.folga + w / 2
                cy = ys * RES + g.folga + h / 2
                d2 = (cx - tx) ** 2 + (cy - ty) ** 2
                for i in np.argsort(d2)[:12]:
                    px, py = cx[i] - (x0 + x1) / 2, cy[i] - (y0 + y1) / 2
                    por(fp, px, py, rot, lado)
                    custo = 0.0
                    for num, (qx, qy), _ in alv:
                        pads = [pd for pd in fp.Pads() if num is None or pd.GetNumber() == num]
                        if pads:
                            custo += min(math.hypot(posicao(pd)[0] - qx, posicao(pd)[1] - qy) for pd in pads)
                    custo += idx_l * 1.5  # ligeira preferência pelo lado escolhido
                    if melhor is None or custo < melhor[0] - 1e-6:
                        melhor = (custo, px, py, rot, lado)
            if melhor is not None and melhor[0] < 3.0:
                break
        if melhor is None:
            sys.exit(f'não há espaço para {ref} no domínio {dom} (lados {lados})')
        _, px, py, rot, lado = melhor
        por(fp, px, py, rot, lado)
        grelhas[lado].marcar(caixa(fp, 'crt'))
        colocados.add(ref)

    # Recolocar R34..R37 sob J3 e abrir 4 bolsos de via em x=42..50 em B.Cu (sem alterar a fila do dispor!)
    for ref, cx, cy, rot in (
        ('R37', 57.48, 22.25, 0),
        ('R36', 62.10, 15.80, 90),
        ('R35', 64.20, 22.25, 180),
        ('R34', 64.64, 15.80, 90),
        ('C43', 29.50, 43.50, 0),
        ('C49', 33.50, 46.00, 0),
        ('C36', 33.00, 43.50, 0),
        ('TP4', 25.15, 41.55, 0),
        # R30 (RBIAS) mesmo ao lado do U4.24, a leste da pastilha térmica: o RBIAS fica com ~1 mm e uma via
        ('R30', 47.50, 26.60, 270),
        # C47 (carga do XO) junto ao Y2.3: liga por uma via à pista XO a leste do Y2 (sem a volta pelo norte do U4)
        ('C47', 49.00, 31.10, 270),
    ):
        por_centro(fps[ref], cx, cy, rot, 'B')


# ---------------------------------------------------------------- zonas
def retangulo(z, x0, y0, x1, y1):
    o = z.Outline()
    o.NewOutline()
    for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
        o.Append(mm(OX + x), mm(OY + y))


def zona(b, camada, rede, x0, y0, x1, y1, prioridade=0, solida=False):
    z = pcbnew.ZONE(b)
    z.SetLayer(camada)
    z.SetNet(rede)
    z.SetAssignedPriority(prioridade)
    z.SetMinThickness(mm(0.2))
    z.SetLocalClearance(mm(0.25))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solida else pcbnew.ZONE_CONNECTION_THERMAL)
    retangulo(z, x0, y0, x1, y1)
    b.Add(z)
    return z


def proibida(b, x0, y0, x1, y1, nome):
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetZoneName(nome)
    ls = pcbnew.LSET()
    for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    if hasattr(z, 'SetDoNotAllowCopperPour'):
        z.SetDoNotAllowCopperPour(True)
    else:
        z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    retangulo(z, x0, y0, x1, y1)
    b.Add(z)


def zonas(b, netinfo):
    m = 0.5
    # Faixas de isolamento (todas as camadas sem cobre):
    #   - horizontal para CAN1/CAN2 (x >= 14,5 até BAR_V[1], sem atravessar ISO['PWM'])
    proibida(b, 14.5, BAR_H[0], BAR_V[1], BAR_H[1], 'isolamento')
    proibida(b, 14.0, BAR_H[1], ISO['CAN1'][0], H, 'isolamento')
    #   - vertical para RS485/PWM (começa em y=25,3 para libertar ambos os pads de C50 em y=24,50)
    proibida(b, BAR_V[0], 25.3, BAR_V[1], BAR_H[0], 'isolamento')
    #   - separações >= 2,5 mm entre lados isolados
    proibida(b, ISO['CAN1'][2], BAR_H[1], ISO['CAN2'][0], H, 'isolamento')      # 3,0 mm CAN1-CAN2
    proibida(b, ISO['CAN2'][2], BAR_H[1], BAR_V[1], H, 'isolamento')           # 3,7 mm CAN2-PWM
    proibida(b, BAR_V[1], ISO['PWM'][3], W, H, 'isolamento')                   # PWM-H4 abaixo de y=61,5
    proibida(b, BAR_V[1], ISO['485'][3], W, ISO['PWM'][1], 'isolamento')        # 3,0 mm 485-PWM

    # Área de regra junto ao LM5177 (permite 0,15 mm nos pinos de passo 0,5 mm de U1/R10/Q1-Q4)
    z_lm = pcbnew.ZONE(b)
    z_lm.SetIsRuleArea(True)
    z_lm.SetZoneName('lm5177')
    ls_lm = pcbnew.LSET()
    for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        ls_lm.AddLayer(l)
    z_lm.SetLayerSet(ls_lm)
    z_lm.SetDoNotAllowTracks(False)
    z_lm.SetDoNotAllowVias(False)
    z_lm.SetDoNotAllowPads(False)
    z_lm.SetDoNotAllowFootprints(False)
    if hasattr(z_lm, 'SetDoNotAllowCopperPour'):
        z_lm.SetDoNotAllowCopperPour(False)
    else:
        z_lm.SetDoNotAllowZoneFills(False)
    retangulo(z_lm, 13.5, 12.8, 39.5, 25.8)
    b.Add(z_lm)

    # Área de regra junto ao TPS62162 (permite 0,15 mm nos pinos de passo 0,5 mm de U2)
    z_u2 = pcbnew.ZONE(b)
    z_u2.SetIsRuleArea(True)
    z_u2.SetZoneName('tps62162')
    z_u2.SetLayerSet(ls_lm)
    z_u2.SetDoNotAllowTracks(False)
    z_u2.SetDoNotAllowVias(False)
    z_u2.SetDoNotAllowPads(False)
    z_u2.SetDoNotAllowFootprints(False)
    if hasattr(z_u2, 'SetDoNotAllowCopperPour'):
        z_u2.SetDoNotAllowCopperPour(False)
    else:
        z_u2.SetDoNotAllowZoneFills(False)
    retangulo(z_u2, 39.8, 18.5, 44.0, 22.0)
    b.Add(z_u2)

    # Lado lógico: GND em In1, +3V3 em In2 (com zona +5V na fonte e junto aos isoladores)
    zona(b, pcbnew.In1_Cu, netinfo['GND'], m, m, W - m, H - m, 0)
    zona(b, pcbnew.In2_Cu, netinfo['+3V3'], m, m, W - m, H - m, 0)
    # Zona +5V em In2: lado boost (depois de R13 em x>=35,5 para evitar fenda sob U1/HO2/LO2!) e isoladores
    # (acaba em y = 24,6 e não 25,5: o pino U3.39 (VDD) só tem lugar para via em y ~ 25,2 e essa via
    #  tem de cair no plano +3V3)
    zona(b, pcbnew.In2_Cu, netinfo['+5V'], 35.5, 2.0, 42.5, 24.6, 1)
    zona(b, pcbnew.In2_Cu, netinfo['+5V'], 15.0, 46.5, BAR_V[0], BAR_H[0], 1)

    # Andar de potência em F.Cu (polígonos definidos na Fase 3)
    for rede, pol in POTENCIA:
        z = zona(b, pcbnew.F_Cu, netinfo[rede], 0, 0, 1, 1, 3, solida=True)
        z.Outline().RemoveAllContours()
        z.Outline().NewOutline()
        for x, y in pol:
            z.Outline().Append(mm(OX + x), mm(OY + y))

    # Blindagem do RJ45: CHASSIS em U invertido sob LEDs (J3.9..12) e pinos SH (2 mm de GND/+3V3; liberta J3.1/J3.3 em y>=15)
    for camada in (pcbnew.In1_Cu, pcbnew.In2_Cu):
        z = zona(b, camada, netinfo['/Ethernet/CHASSIS'], 50.5, m, W - m, 16.5, 2, solida=True)
        z.Outline().RemoveAllContours()
        z.Outline().NewOutline()
        for cx, cy in ((50.5, m), (W - m, m), (W - m, 16.0), (67.1, 16.0), (67.1, 11.2),
                       (55.0, 11.2), (55.0, 16.5), (50.5, 16.5)):
            z.Outline().Append(mm(OX + cx), mm(OY + cy))
        z.SetLocalClearance(mm(1.3))

    # Lados isolados: massa isolada em In1 E In2 (prioridade 2 para sobrepor a zona base lógica!)
    massa = {
        'CAN1': '/CAN FD/GND_CAN1',
        'CAN2': '/CAN FD/GND_CAN2',
        '485':  '/RS485 e RS232/GND_485',
        'PWM':  '/PWM isolado/GND_PWM',
    }
    for d, (x0, y0, x1, y1) in ISO.items():
        for camada in (pcbnew.In1_Cu, pcbnew.In2_Cu):
            zona(b, camada, netinfo[massa[d]], max(x0, m), max(y0, m), min(x1, W - m), min(y1, H - m), 2)


# ---------------------------------------------------------------- projeto
def projeto():
    def classe(nome, pista, afast, via, furo, dw=0.2, dg=0.25):
        return {'name': nome, 'clearance': afast, 'track_width': pista, 'via_diameter': via, 'via_drill': furo,
                'diff_pair_gap': dg, 'diff_pair_via_gap': dg, 'diff_pair_width': dw,
                'microvia_diameter': 0.3, 'microvia_drill': 0.1, 'bus_width': 12, 'wire_width': 6, 'line_style': 0,
                'pcb_color': 'rgba(0, 0, 0, 0.000)', 'schematic_color': 'rgba(0, 0, 0, 0.000)'}
    padroes = [('VIN', 'HV'), ('/Alimenta*/VIN_*', 'HV'), ('/Alimenta*/SW1', 'HV'), ('/Alimenta*/SW2', 'HV'),
               ('/Alimenta*/LA', 'HV'), ('+5V', 'P5V'), ('/Alimenta*/5V_PRE', 'P5V'), ('/Alimenta*/SW3', 'P5V'),
               ('/Ethernet/TX*', 'ETH'), ('/Ethernet/RX*', 'ETH'),
               ('/CAN FD/CAN*', 'BUS'), ('/RS485*/RS485_*', 'BUS')]
    d = json.load(open(PRO)) if os.path.exists(PRO) else {}
    d.setdefault('meta', {'filename': 'laset_gateway.kicad_pro', 'version': 1})
    d.setdefault('board', {})['design_settings'] = {
        'meta': {'version': 2},
        'rules': {'min_clearance': 0.15, 'min_track_width': 0.15, 'min_via_diameter': 0.45,
                  'min_via_annular_width': 0.1, 'min_through_hole_diameter': 0.2, 'min_hole_to_hole': 0.25,
                  'min_hole_clearance': 0.25, 'min_copper_edge_clearance': 0.5, 'min_connection': 0.0,
                  'min_silk_clearance': 0.0, 'min_text_height': 0.8, 'min_text_thickness': 0.08}}
    # Empilhamento JLC04161H-7628 (prepreg 0,2104 mm, er=4,4, Cu=35 um):
    # Par diferencial 100 Ohm microstrip: largura = 0,22 mm, espaçamento = 0,18 mm
    d['net_settings'] = {
        'meta': {'version': 3},
        'classes': [classe('Default', 0.2, 0.15, 0.5, 0.25),
                    classe('HV', 1.2, 0.6, 0.7, 0.35),
                    classe('P5V', 0.8, 0.2, 0.7, 0.35),
                    classe('ETH', 0.22, 0.15, 0.5, 0.25, dw=0.22, dg=0.18),
                    classe('BUS', 0.35, 0.25, 0.5, 0.25, dw=0.35, dg=0.20)],
        'net_colors': None, 'netclass_assignments': None,
        'netclass_patterns': [{'pattern': p, 'netclass': c} for p, c in padroes]}
    json.dump(d, open(PRO, 'w'), indent=2, ensure_ascii=False)
    with open(os.path.join(HW, 'laset_gateway.kicad_dru'), 'w', encoding='utf-8') as fh:
        fh.write(DRU)


DRU = '''(version 1)

(rule "HV dentro dos componentes de potência"
  (constraint clearance (min 0.15mm))
  (condition "A.NetClass == 'HV' && (A.intersectsCourtyard('U1') || A.intersectsCourtyard('Q1') || A.intersectsCourtyard('Q2') || A.intersectsCourtyard('Q3') || A.intersectsCourtyard('Q4') || A.intersectsCourtyard('D1') || A.intersectsCourtyard('D2') || A.intersectsCourtyard('F1') || A.intersectsCourtyard('J1') || A.intersectsCourtyard('C8') || A.intersectsCourtyard('C10') || A.intersectsCourtyard('C107') || A.intersectsCourtyard('C108') || A.intersectsCourtyard('C9') || A.intersectsCourtyard('R11') || A.intersectsCourtyard('R12') || A.intersectsCourtyard('R1'))"))

(rule "HV junto ao LM5177"
  (constraint clearance (min 0.15mm))
  (condition "(A.NetClass == 'HV' || B.NetClass == 'HV') && A.insideArea('lm5177')"))

(rule "P5V junto ao LM5177"
  (constraint clearance (min 0.15mm))
  (condition "(A.NetClass == 'P5V' || B.NetClass == 'P5V') && A.insideArea('lm5177')"))

(rule "P5V junto ao TPS62162"
  (constraint clearance (min 0.15mm))
  (condition "(A.NetClass == 'P5V' || B.NetClass == 'P5V') && A.insideArea('tps62162')"))

(rule "Faixa de isolamento"
  (constraint clearance (min 0.2mm))
  (condition "A.insideArea('isolamento')"))

(rule "Via fora dos pads SMD"
  (severity warning)
  (constraint physical_clearance (min 0.05mm))
  (condition "A.Type == 'Via' && B.Type == 'Pad' && B.Pad_Type == 'SMD' && !(B.Size_X > 1.6mm && B.Size_Y > 1.6mm)"))
'''


def textos(b):
    for i, (t, h) in enumerate((('LASET 70x70', 1.2), ('Gateway v2.0', 0.9))):
        x = pcbnew.PCB_TEXT(b)
        x.SetText(t)
        x.SetLayer(pcbnew.F_SilkS)
        x.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h)))
        x.SetTextThickness(mm(0.15 * h / 1.0))
        x.SetPosition(pt(31.5, 39.0 + 1.8 * i))
        b.Add(x)


def resumo_areas(b):
    """Imprime tabela de peças e área ocupada por lado."""
    for lado, lc, cy in (('F.Cu', pcbnew.F_Cu, pcbnew.F_CrtYd), ('B.Cu', pcbnew.B_Cu, pcbnew.B_CrtYd)):
        fps = [f for f in b.GetFootprints() if f.GetLayer() == lc and not f.GetReference().startswith('FID')]
        area = 0.0
        for f in fps:
            f.BuildCourtyardCaches()
            c = f.GetCourtyard(cy)
            bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False, False)
            area += pcbnew.ToMM(bb.GetWidth()) * pcbnew.ToMM(bb.GetHeight())
        print(f'  {lado}: {len(fps):3d} peças, {area:7.1f} mm² ({100 * area / (W * H):.1f} % de {W * H:.0f} mm²)')


def gerar_plano_svg(b, saida):
    """Gera figura SVG do plano de disposição 70 x 70 mm (F.Cu e B.Cu lado a lado)."""
    esc = 6.0  # px/mm
    pad_x, pad_y = 20, 35
    pw, ph = int(W * esc), int(H * esc)
    tw, th = pad_x * 3 + pw * 2, pad_y + ph + 30
    linhas = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{tw}" height="{th}" viewBox="0 0 {tw} {th}">',
              '<style>text{font-family:sans-serif;fill:#111} .t{font-size:14px;font-weight:bold} '
              '.r{font-size:7px;text-anchor:middle;dominant-baseline:central}</style>',
              f'<rect width="{tw}" height="{th}" fill="#fff"/>']
    for idx_l, (titulo, lc, cy, cor_bg, cor_fp) in enumerate((
            ('F.Cu (cima) — 70 × 70 mm', pcbnew.F_Cu, pcbnew.F_CrtYd, '#f7faf7', '#cfe3ff'),
            ('B.Cu (baixo) — 70 × 70 mm', pcbnew.B_Cu, pcbnew.B_CrtYd, '#faf7f7', '#ffe2c7'))):
        ox = pad_x + idx_l * (pw + pad_x)
        oy = pad_y
        linhas.append(f'<text class="t" x="{ox + pw / 2:.1f}" y="22" text-anchor="middle">{titulo}</text>')
        linhas.append(f'<rect x="{ox}" y="{oy}" width="{pw}" height="{ph}" fill="{cor_bg}" stroke="#222" stroke-width="1.5"/>')
        # Barreiras de isolamento
        linhas.append(f'<rect x="{ox + 14.5 * esc:.1f}" y="{oy + BAR_H[0] * esc:.1f}" width="{(W - 14.5) * esc:.1f}" '
                      f'height="{(BAR_H[1] - BAR_H[0]) * esc:.1f}" fill="#ffdddd" opacity="0.7"/>')
        linhas.append(f'<rect x="{ox + BAR_V[0] * esc:.1f}" y="{oy + 24.5 * esc:.1f}" width="{(BAR_V[1] - BAR_V[0]) * esc:.1f}" '
                      f'height="{(BAR_H[0] - 24.5) * esc:.1f}" fill="#ffdddd" opacity="0.7"/>')
        for d, (x0, y0, x1, y1) in ISO.items():
            linhas.append(f'<rect x="{ox + x0 * esc:.1f}" y="{oy + y0 * esc:.1f}" width="{(x1 - x0) * esc:.1f}" '
                          f'height="{(y1 - y0) * esc:.1f}" fill="none" stroke="#c33" stroke-dasharray="4,2" stroke-width="1"/>')
        for f in b.GetFootprints():
            ref = f.GetReference()
            if ref.startswith('FID') or f.GetLayer() != lc:
                continue
            f.BuildCourtyardCaches()
            c = f.GetCourtyard(cy)
            bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False, False)
            x0, y0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
            bw, bh = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
            fill = '#d9f2d9' if ref[0] == 'J' else ('#ffd6d6' if ref[0] in 'QUL' and ref in ('U1', 'L1', 'Q1', 'Q2', 'Q3', 'Q4') else cor_fp)
            linhas.append(f'<rect x="{ox + x0 * esc:.1f}" y="{oy + y0 * esc:.1f}" width="{bw * esc:.1f}" height="{bh * esc:.1f}" '
                          f'fill="{fill}" stroke="#446" stroke-width="0.6"/>')
            if bw * bh >= 10:
                linhas.append(f'<text class="r" x="{ox + (x0 + bw / 2) * esc:.1f}" y="{oy + (y0 + bh / 2) * esc:.1f}">{ref}</text>')
    linhas.append('</svg>')
    with open(saida, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(linhas))


def main():
    comps, redes = netlist()
    b, fps, netinfo = criar_placa(comps, redes)
    dispor(b, fps, comps, redes)
    textos(b)
    zonas(b, netinfo)
    pcbnew.SaveBoard(PCB, b)
    projeto()
    b = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    gerar_plano_svg(b, os.path.join(HW, 'plano_70x70.svg'))
    print(f'ok: {len(fps)} footprints, {len(redes)} redes -> {os.path.relpath(PCB)}')
    resumo_areas(b)


if __name__ == '__main__':
    main()
