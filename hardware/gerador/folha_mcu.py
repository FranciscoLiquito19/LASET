"""Folha 2: microcontrolador STM32H563VIT6 (LQFP-100).

O STM32H563 é o mais pequeno da ST com Ethernet e dois CAN FD (os F4/F7 só têm CAN
clássico e os G4 não têm Ethernet). Substitui o STM32H743ZIT6 (LQFP-144) a pedido do
docente: menos pinos e menos desempenho, que este gateway não precisa.

Atribuição de pinos (funções alternativas do símbolo MCU_ST_STM32H5:STM32H563VITx do
KiCad 10, tiradas da folha de características da ST):

  Ethernet RMII  PA1 REF_CLK, PA2 MDIO, PC1 MDC, PA7 CRS_DV, PC4 RXD0, PC5 RXD1,
                 PA5 TX_EN, PC10 TXD0, PB15 TXD1; reset do PHY em PD7 (GPIO próprio)
  FDCAN1         PD0 RX, PD1 TX          SILENT do transceiver: PE3
  FDCAN2         PB5 RX, PB6 TX          SILENT do transceiver: PE4
  RS485 (USART2) PD5 TX, PD6 RX, PD4 DE (controlo automático do emissor)
  RS232 (USART6) PC6 TX, PC7 RX
  GPS (UART7)    PE8 TX, PE7 RX; PPS em PA0 = TIM2_CH1 (temporizador de 32 bits)
  I2C1           PB8 SCL, PB9 SDA; alimentação dos sensores ligada por PE5
  I2C2           PB10 SCL, PB12 SDA; alimentação dos sensores ligada por PE6
  PWM (TIM1)     PE9 CH1, PE11 CH2, PE13 CH3; PE15 = TIM1_BKIN (falha isolada)
  SWD            PA13 SWDIO, PA14 SWCLK (sem SWO nem 3,3 V no conector)
  GPIO livres    PD12 a PD15 (TIM4_CH1 a CH4), PC8 e PC9 (TIM8_CH3 e CH4): entradas de
                 trigger (captura) ou saídas, no conector J13
  Relógios       HSE 25 MHz em PH0/PH1; LSE 32,768 kHz em PC14/PC15 (RTC)
  Estado         PB0 LED; PE10 PG_5V; PE12 PG_3V3

Alimentação segundo a nota de aplicação AN5711 da ST (figura 6, esquema com LDO, e a
nota da pág. 11): 100 nF por pino VDD + 4,7 uF; VCAP com 2,2 uF em cada um dos dois
pinos; VDDA e VREF+ com 1 uF + 100 nF cada; VBAT ligado a VDD com 100 nF (sem pilha);
VDDUSB a 3,3 V com 100 nF + 1 uF.
"""
from hw import Folha, simbolo, pinos
from comum import (R, C, FB, R0603, C0603, C0805, FB0603, LED0603, XTAL3225, JP2, JP2_SIM, jst_ph, conn_mp,
                   desacoplamento)

MCU = 'MCU_ST_STM32H5:STM32H563VITx'
SWD_SMD = 'Connector_PinHeader_2.54mm:PinHeader_1x04_P2.54mm_Vertical_SMD_Pin1Left'
XTAL_LSE = 'Crystal:Crystal_SMD_3215-2Pin_3.2x1.5mm'

PINOS = {
    # alimentação
    'VDD': '+3V3', 'VDDUSB': '+3V3', 'VBAT': '+3V3', 'VSS': 'GND', 'VSSA': 'GND', 'VREF-': 'GND',
    'VDDA': '/VDDA', 'VREF+': '/VDDA', 'VCAP': '/VCAP', 'NRST': '/NRST', 'BOOT0': '/BOOT0',
    'PH0': '/OSC_IN', 'PH1': '/OSC_OUT', 'PC14': '/OSC32_IN', 'PC15': '/OSC32_OUT',
    # Ethernet RMII
    'PA1': 'ETH_REF_CLK', 'PA2': 'ETH_MDIO', 'PC1': 'ETH_MDC', 'PA7': 'ETH_CRS_DV',
    'PC4': 'ETH_RXD0', 'PC5': 'ETH_RXD1', 'PA5': 'ETH_TX_EN', 'PC10': 'ETH_TXD0', 'PB15': 'ETH_TXD1',
    'PD7': 'ETH_NRST',
    # CAN FD
    'PD0': 'CAN1_RX', 'PD1': 'CAN1_TX', 'PE3': 'CAN1_SILENT',
    'PB5': 'CAN2_RX', 'PB6': 'CAN2_TX', 'PE4': 'CAN2_SILENT',
    # série
    'PD5': 'RS485_TX', 'PD6': 'RS485_RX', 'PD4': 'RS485_DE',
    'PC6': 'RS232_TX', 'PC7': 'RS232_RX',
    # GPS
    'PE8': 'GPS_TX', 'PE7': 'GPS_RX', 'PA0': 'GPS_PPS',
    # I2C e alimentação dos sensores
    'PB8': 'I2C1_SCL', 'PB9': 'I2C1_SDA', 'PB10': 'I2C2_SCL', 'PB12': 'I2C2_SDA',
    'PE5': 'I2C1_PWR', 'PE6': 'I2C2_PWR',
    # PWM
    'PE9': 'PWM1', 'PE11': 'PWM2', 'PE13': 'PWM3', 'PE15': 'PWM_FALHA',
    # GPIO livres para triggers
    'PD12': '/GPIO1', 'PD13': '/GPIO2', 'PD14': '/GPIO3', 'PD15': '/GPIO4', 'PC8': '/GPIO5', 'PC9': '/GPIO6',
    # depuração e estado
    'PA13(JTMS': '/SWDIO', 'PA14(JTCK': '/SWCLK', 'PB0': '/LED',
    'PE10': 'PG_5V', 'PE12': 'PG_3V3',
}


def folha():
    f = Folha('Microcontrolador', 'mcu.kicad_sch', notas=[
        'STM32H563VIT6 (LQFP-100). Atribuição de pinos no cabeçalho de gerador/folha_mcu.py; os GPIO livres ficam marcados como não ligados.',
        'Desacoplamento segundo a AN5711 da ST (figura 6): 100 nF por VDD + 4,7 uF; 2,2 uF em cada VCAP; 1 uF + 100 nF em VDDA e VREF+.',
        'HSE 25 MHz (C_L 10 pF) e LSE 32,768 kHz (C_L 7 pF): ajustar os condensadores de carga à C_L do cristal escolhido.',
    ])
    nomes = {p.name for p in pinos(simbolo(MCU))}
    for k in PINOS:
        assert k in nomes, k
    f.comp('U3', MCU, 'STM32H563VIT6', 210, 150, PINOS, nc_resto=True)

    # VDD (5 pinos): 100 nF por pino + 4,7 uF; VBAT e VDDUSB, também a 3,3 V
    refs = ['C20', 'C21', 'C22', 'C23', 'C24', 'C25', 'C26', 'C27', 'C28']
    vals = ['100 nF'] * 5 + ['4,7 uF', '100 nF', '100 nF', '1 uF']
    desacoplamento(f, refs, vals, '+3V3', 'GND', 25, 50)

    # VDDA e VREF+ (mesma rede) filtrados por ferrite
    f.comp('FB1', FB, '600R', 40, 80, {1: '+3V3', 2: '/VDDA'}, FB0603)
    desacoplamento(f, ['C32', 'C33', 'C29', 'C30'], ['1 uF', '100 nF', '1 uF', '100 nF'], '/VDDA', 'GND', 55, 80)

    # Regulador interno (VCAP): 2,2 uF em cada um dos dois pinos (AN5711, pág. 11)
    f.comp('C34', C, '2,2 uF', 40, 105, {1: '/VCAP', 2: 'GND'}, C0805)
    f.comp('C35', C, '2,2 uF', 55, 105, {1: '/VCAP', 2: 'GND'}, C0805)

    # Reset e arranque
    f.comp('C36', C, '100 nF', 40, 130, {1: '/NRST', 2: 'GND'}, C0603)
    f.comp('R20', R, '10k', 55, 130, {1: '/BOOT0', 2: 'GND'}, R0603)
    f.comp('JP6', JP2_SIM, 'BOOT0', 70, 145, {1: '+3V3', 2: '/BOOT0'}, JP2)

    # Oscilador HSE
    f.comp('Y1', 'Device:Crystal_GND24', '25 MHz (C_L 10 pF)', 60, 165, {1: '/OSC_IN', 3: '/OSC_OUT', 2: 'GND', 4: 'GND'}, XTAL3225)
    f.comp('C37', C, '15 pF', 40, 180, {1: '/OSC_IN', 2: 'GND'}, C0603)
    f.comp('C38', C, '15 pF', 80, 180, {1: '/OSC_OUT', 2: 'GND'}, C0603)

    # Oscilador LSE (RTC): cristal de 32,768 kHz de C_L baixa, como a ST recomenda para o LSE
    f.comp('Y3', 'Device:Crystal', '32,768 kHz (C_L 7 pF)', 60, 205, {1: '/OSC32_IN', 2: '/OSC32_OUT'}, XTAL_LSE)
    f.comp('C39', C, '10 pF', 40, 220, {1: '/OSC32_IN', 2: 'GND'}, C0603)
    f.comp('C31', C, '10 pF', 80, 220, {1: '/OSC32_OUT', 2: 'GND'}, C0603)

    # SWD: só SWCLK, SWDIO, NRST e GND (o ST-LINK não precisa de 3,3 V nem de SWO)
    f.comp('J2', 'Connector_Generic:Conn_01x04', 'SWD (SWCLK, GND, SWDIO, NRST)', 340, 60, {
        1: '/SWCLK', 2: 'GND', 3: '/SWDIO', 4: '/NRST'}, SWD_SMD)

    # GPIO livres para triggers de entrada (ou saídas), com 3,3 V e GND
    f.comp('J13', conn_mp(8), 'GPIO (3V3, GPIO1-6, GND)', 340, 100, {
        1: '+3V3', 2: '/GPIO1', 3: '/GPIO2', 4: '/GPIO3', 5: '/GPIO4', 6: '/GPIO5', 7: '/GPIO6', 8: 'GND'},
        jst_ph(8), nc=('MP',))

    # LED de estado
    f.comp('R21', R, '1k', 330, 150, {1: '/LED', 2: '/LED_A'}, R0603)
    f.comp('D3', 'Device:LED', 'Verde', 345, 150, {2: '/LED_A', 1: 'GND'}, LED0603)
    # PWR_FLAG: redes alimentadas por ferrite, resistência ou regulador interno (ERC)
    f.flag('/VDDA', 395, 40)
    return f
