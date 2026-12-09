"""Folha 7: três saídas PWM isoladas a 3,3 V (ADuM6401), RF15 e DP12.

ADuM6401 (Analog Devices): três canais no sentido MCU -> carga e um de retorno.
  VDD1 e VDDL ligados à mesma fonte (3,3 V), como exige a folha de características.
  VSEL a GNDISO -> VISO = 3,3 V (modo 3,3 V -> 3,3 V da tabela de níveis de potência,
  132 mW). As saídas PWM ficam a 3,3 V, como pedido pelo docente.
  10 uF + 100 nF em cada lado. Sem alimentação do lado primário, as saídas isoladas
  ficam no nível baixo.
Com o isolador a 3,3 V, o MCU liga diretamente às entradas (já não há buffers de 5 V) e o
canal de retorno (falha) chega a PE15 (TIM1_BKIN) diretamente.
"""
from hw import Folha
from comum import R, C, R0603, C0603, C1206, jst_ph, conn_mp, desacoplamento


def folha():
    f = Folha('PWM isolado', 'pwm.kicad_sch', notas=[
        'Três PWM isolados a 5 kV, a 3,3 V (RF15). Saídas a nível baixo até existir configuração válida (firmware) e sem alimentação primária (isolador).',
        'VISO (3,3 V) no conector serve só para lógica/opto da carga: o ADuM6401 dá 132 mW em 3,3 V -> 3,3 V, partilhados com o lado isolado.',
    ])
    # Pull-downs: durante o reset os pinos do MCU estão em alta impedância; assim as saídas
    # isoladas ficam a 0 até o firmware configurar o temporizador.
    for k in range(3):
        f.comp(f'R{91 + k}', R, '10k', 40 + 12 * k, 240, {1: f'PWM{k + 1}', 2: 'GND'}, R0603)
    gi, viso = '/GND_PWM', '/VISO_PWM'
    f.comp('U14', 'laset:ADuM6401', 'ADuM6401ARWZ', 190, 120, {
        'VDD1': '+3V3', 'VDDL': '+3V3', 'GND1': 'GND',
        'VIA': 'PWM1', 'VIB': 'PWM2', 'VIC': 'PWM3', 'VOD': 'PWM_FALHA',
        'VISO': viso, 'VSEL': gi, 'GNDISO': gi,
        'VOA': '/PWM1_ISO', 'VOB': '/PWM2_ISO', 'VOC': '/PWM3_ISO', 'VID': '/FALHA_ISO'})
    desacoplamento(f, ['C103', 'C104'], ['10 uF', '100 nF'], '+3V3', 'GND', 130, 170)
    desacoplamento(f, ['C105', 'C106'], ['10 uF', '100 nF'], viso, gi, 240, 170)

    # Lado isolado
    for k in range(3):
        f.comp(f'R{87 + k}', R, '47', 250 + 14 * k, 120, {1: f'/PWM{k + 1}_ISO', 2: f'/PWM{k + 1}_OUT'}, R0603)
    f.comp('R90', R, '10k', 292, 120, {1: viso, 2: '/FALHA_ISO'}, R0603)
    f.comp('D10', 'Power_Protection:ESDA6V1-5SC6', 'ESDA6V1-5SC6', 300, 165, {
        'IO1': '/PWM1_OUT', 'GND': gi, 'IO2': '/PWM2_OUT', 'IO3': '/PWM3_OUT', 'IO4': '/FALHA_ISO'}, nc=('IO5',))
    for k in range(3):
        f.comp(f'TP{5 + k}', 'Connector:TestPoint', f'PWM{k + 1}', 300 + 10 * k, 75, {1: f'/PWM{k + 1}_OUT'}, 'TestPoint:TestPoint_Pad_D1.5mm')
    f.comp('TP8', 'Connector:TestPoint', 'GND_PWM', 330, 75, {1: gi}, 'TestPoint:TestPoint_Pad_D1.5mm')
    f.comp('J11', conn_mp(6), 'PWM isolado (PWM1-3, FALHA, VISO, GND_ISO)', 335, 120, {
        1: '/PWM1_OUT', 2: '/PWM2_OUT', 3: '/PWM3_OUT', 4: '/FALHA_ISO', 5: viso, 6: gi}, jst_ph(6), nc=('MP',))
    # PWR_FLAG: redes alimentadas por ferrite, resistência ou regulador interno (ERC)
    f.flag('/GND_PWM', 395, 40)
    return f
