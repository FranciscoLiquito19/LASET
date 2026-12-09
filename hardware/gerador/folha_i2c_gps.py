"""Folha 6: dois barramentos I2C a 3,3 V com alimentação comutada, e o recetor GPS.

I2C direto do MCU, sem tradutores de nível (pedido do docente): sensores de 3,3 V.
Três fichas JST-PH de 4 vias (3V3, SDA, SCL, GND): uma no I2C1 (J8) e duas no I2C2
(J9 e J12). Os 3,3 V de cada barramento passam por um MOSFET de canal P (AO3401A,
interruptor do lado alto): o MCU liga e desliga os sensores de cada barramento.
  Porta com 10k para a fonte (3,3 V): desligado enquanto o pino do MCU estiver em alta
  impedância (reset, arranque). O MCU põe o pino a 0 (por 1k) para ligar: V_GS = -3,0 V.
  Pull-ups de 2,2k nas linhas, para os 3,3 V comutados: com os sensores desligados não há
  corrente das linhas para dentro de um sensor sem alimentação.

GPS: conector JST-PH de 5 vias para um módulo com UART e PPS (mensagens NMEA pela UART;
o PPS dá o segundo exato). O PPS segue por 100 Ohm para PA0 (TIM2_CH1, captura do flanco).
Resistências de 33 Ohm em série nas linhas UART limitam correntes se o módulo for ligado
com a placa desligada.
"""
from hw import Folha
from comum import R, C, R0603, C0603, C1206, SOT23, jst_ph, conn_mp


def i2c(f, n, y, fichas):
    vs = f'/I2C{n}_3V3'
    sda, scl, g = f'I2C{n}_SDA', f'I2C{n}_SCL', f'/I2C{n}_G'
    r = 50 + 10 * n
    f.comp(f'Q{4 + n}', 'Transistor_FET:AO3401A', 'AO3401A', 150, y, {'S': '+3V3', 'G': g, 'D': vs}, SOT23)
    f.comp(f'R{r + 3}', R, '10k', 125, y - 15, {1: '+3V3', 2: g}, R0603)
    f.comp(f'R{r + 4}', R, '1k', 110, y, {1: f'I2C{n}_PWR', 2: g}, R0603)
    f.comp(f'C{90 + 2 * n}', C, '100 nF', 185, y + 10, {1: vs, 2: 'GND'}, C0603)
    f.comp(f'C{91 + 2 * n}', C, '1 uF', 197, y + 10, {1: vs, 2: 'GND'}, C0603)
    f.comp(f'R{r + 1}', R, '2,2k', 215, y - 15, {1: vs, 2: scl}, R0603)
    f.comp(f'R{r + 2}', R, '2,2k', 227, y - 15, {1: vs, 2: sda}, R0603)
    f.comp(f'D{6 + n}', 'Power_Protection:PRTR5V0U2X', 'PRTR5V0U2X', 260, y - 10, {
        'GND': 'GND', 'I/O1': sda, 'I/O2': scl, 'VCC': vs})
    for i, j in enumerate(fichas):
        f.comp(j, conn_mp(4), f'I2C{n} (3V3, SDA, SCL, GND)', 335, y - 10 + 25 * i, {
            1: vs, 2: sda, 3: scl, 4: 'GND'}, jst_ph(4), nc=('MP',))
    # PWR_FLAG: os 3,3 V comutados saem do dreno do MOSFET (pino passivo)
    f.flag(vs, 395, 25 + 15 * n)


def folha():
    f = Folha('I2C e GPS', 'i2c_gps.kicad_sch', notas=[
        'Dois I2C a 3,3 V direto do MCU; 3 fichas (I2C1: J8; I2C2: J9 e J12) com 3,3 V ligados por MOSFET P (comando do MCU).',
        'GPS: UART7 (mensagens NMEA) e PPS em TIM2_CH1 (RF16, DP14).',
    ])
    i2c(f, 1, 70, ['J8'])
    i2c(f, 2, 140, ['J9', 'J12'])

    f.comp('J10', conn_mp(5), 'GPS (3V3, GND, TX, RX, PPS)', 335, 230, {
        1: '+3V3', 2: 'GND', 3: '/GPS_TXD', 4: '/GPS_RXD', 5: '/GPS_PPS_IN'}, jst_ph(5), nc=('MP',))
    f.comp('R80', R, '33', 200, 230, {1: '/GPS_TXD', 2: 'GPS_RX'}, R0603)
    f.comp('R81', R, '33', 225, 230, {1: 'GPS_TX', 2: '/GPS_RXD'}, R0603)
    f.comp('R82', R, '100', 250, 230, {1: '/GPS_PPS_IN', 2: 'GPS_PPS'}, R0603)
    f.comp('D9', 'Power_Protection:ESDA6V1-5SC6', 'ESDA6V1-5SC6', 200, 260, {
        'IO1': '/GPS_TXD', 'GND': 'GND', 'IO2': '/GPS_RXD', 'IO3': '/GPS_PPS_IN'}, nc=('IO4', 'IO5'))
    f.comp('TP9', 'Connector:TestPoint', 'PPS', 250, 260, {1: 'GPS_PPS'}, 'TestPoint:TestPoint_Pad_D1.5mm')
    f.comp('C96', C, '10 uF', 290, 245, {1: '+3V3', 2: 'GND'}, C1206)
    return f
