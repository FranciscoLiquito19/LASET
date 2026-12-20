"""Confirma que os pinos do firmware são os da PCB (STM32H563VIT6, esquema v2).

Uso:  python3 -I firmware/testes/pinos.py      (corre na CI, sem o KiCad)

1. Lê a tabela de pinos de Core/Inc/placa.h para a PCB (PLACA_LASET): para cada sinal,
   <REDE>_PORTA, <REDE>_PINO e, se existir, <REDE>_AF.
2. Lê as redes dos pads do U3 em hardware/laset_gateway.kicad_pcb (a placa tem paridade
   com o esquema: o DRC da CI confirma-o).
3. Erro se um sinal do firmware estiver num pino que na placa liga a outra rede, ou se a
   função alternativa não for a que a ST indica para esse pino e sinal (tabela FUNCOES,
   tirada do STM32_open_pin_data da ST para o STM32H563VITx).
4. Aviso para os pinos de sinal da placa que o firmware não usa.
"""
import os
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
RAIZ = os.path.normpath(os.path.join(AQUI, '..', '..'))
PLACA = os.path.join(RAIZ, 'firmware', 'Core', 'Inc', 'placa.h')
PCB = os.path.join(RAIZ, 'hardware', 'laset_gateway.kicad_pcb')
MCU = 'U3'

# rede -> sinal do periférico que essa rede tem de usar
SINAL = {
    'CAN1_RX': 'FDCAN1_RX', 'CAN1_TX': 'FDCAN1_TX', 'CAN2_RX': 'FDCAN2_RX', 'CAN2_TX': 'FDCAN2_TX',
    'RS232_TX': 'USART6_TX', 'RS232_RX': 'USART6_RX',
    'RS485_TX': 'USART2_TX', 'RS485_RX': 'USART2_RX', 'RS485_DE': 'USART2_DE',
    'GPS_TX': 'UART7_TX', 'GPS_RX': 'UART7_RX', 'GPS_PPS': 'TIM2_CH1',
    'I2C1_SCL': 'I2C1_SCL', 'I2C1_SDA': 'I2C1_SDA', 'I2C2_SCL': 'I2C2_SCL', 'I2C2_SDA': 'I2C2_SDA',
    'PWM1': 'TIM15_CH2', 'PWM2': 'TIM15_CH1', 'PWM_FALHA': 'TIM15_BKIN', 'PWM3': 'TIM4_CH2',
    'ETH_REF_CLK': 'ETH_RMII_REF_CLK', 'ETH_MDIO': 'ETH_MDIO', 'ETH_MDC': 'ETH_MDC',
    'ETH_CRS_DV': 'ETH_RMII_CRS_DV', 'ETH_RXD0': 'ETH_RMII_RXD0', 'ETH_RXD1': 'ETH_RMII_RXD1',
    'ETH_TX_EN': 'ETH_RMII_TX_EN', 'ETH_TXD0': 'ETH_RMII_TXD0', 'ETH_TXD1': 'ETH_RMII_TXD1',
}
# (pino, sinal) -> função alternativa, do STM32_open_pin_data (GPIO-STM32H56x_gpio_v1_0)
FUNCOES = {
    ('PD0', 'FDCAN1_RX'): 'GPIO_AF9_FDCAN1', ('PD1', 'FDCAN1_TX'): 'GPIO_AF9_FDCAN1',
    ('PB5', 'FDCAN2_RX'): 'GPIO_AF9_FDCAN2', ('PB6', 'FDCAN2_TX'): 'GPIO_AF9_FDCAN2',
    ('PC6', 'USART6_TX'): 'GPIO_AF7_USART6', ('PC7', 'USART6_RX'): 'GPIO_AF7_USART6',
    ('PD4', 'USART2_DE'): 'GPIO_AF7_USART2', ('PD5', 'USART2_TX'): 'GPIO_AF7_USART2',
    ('PD6', 'USART2_RX'): 'GPIO_AF7_USART2',
    ('PE7', 'UART7_RX'): 'GPIO_AF7_UART7', ('PE8', 'UART7_TX'): 'GPIO_AF7_UART7',
    ('PB8', 'I2C1_SCL'): 'GPIO_AF4_I2C1', ('PB9', 'I2C1_SDA'): 'GPIO_AF4_I2C1',
    ('PB10', 'I2C2_SCL'): 'GPIO_AF4_I2C2', ('PB12', 'I2C2_SDA'): 'GPIO_AF4_I2C2',
    ('PE5', 'TIM15_CH1'): 'GPIO_AF4_TIM15', ('PE6', 'TIM15_CH2'): 'GPIO_AF4_TIM15',
    ('PE3', 'TIM15_BKIN'): 'GPIO_AF4_TIM15', ('PB7', 'TIM4_CH2'): 'GPIO_AF2_TIM4',
    ('PA0', 'TIM2_CH1'): 'GPIO_AF1_TIM2',
    ('PA1', 'ETH_RMII_REF_CLK'): 'GPIO_AF11_ETH', ('PA2', 'ETH_MDIO'): 'GPIO_AF11_ETH',
    ('PA7', 'ETH_RMII_CRS_DV'): 'GPIO_AF11_ETH', ('PC1', 'ETH_MDC'): 'GPIO_AF11_ETH',
    ('PC4', 'ETH_RMII_RXD0'): 'GPIO_AF11_ETH', ('PC5', 'ETH_RMII_RXD1'): 'GPIO_AF11_ETH',
    ('PA5', 'ETH_RMII_TX_EN'): 'GPIO_AF11_ETH', ('PB15', 'ETH_RMII_TXD1'): 'GPIO_AF11_ETH',
    ('PC10', 'ETH_RMII_TXD0'): 'GPIO_AF11_ETH',
}
# redes do MCU que o firmware não configura (depuração, relógios, alimentação, reset)
SEM_FIRMWARE = {'OSC_IN', 'OSC_OUT', 'OSC32_IN', 'OSC32_OUT', 'NRST', 'BOOT0', 'SWDIO', 'SWCLK',
                'VCAP', 'VDDA', 'GND', '+3V3'}


def sem_blocos_nucleo(texto):
    """Fica com o que o pré-processador veria para PLACA_LASET (só trata os blocos
    #if defined(PLACA_NUCLEO) ... #else ... #endif usados em placa.h)."""
    saida, pilha = [], []
    for linha in texto.splitlines():
        s = linha.strip()
        if s.startswith('#if'):
            pilha.append('PLACA_NUCLEO' not in s)
        elif s.startswith('#else') and pilha:
            pilha[-1] = not pilha[-1]
        elif s.startswith('#endif') and pilha:
            pilha.pop()
        elif all(pilha):
            saida.append(linha)
    return '\n'.join(saida)


def tabela_firmware():
    texto = sem_blocos_nucleo(open(PLACA, encoding='utf-8').read())
    defs = dict(re.findall(r'^\s*#define\s+(\w+)\s+(\S+)', texto, re.M))
    sinais = {}
    for nome, porta in defs.items():
        m = re.fullmatch(r'(\w+)_PORTA', nome)
        if not m or not re.fullmatch(r'GPIO[A-I]', porta):
            continue
        rede = m.group(1)
        pino = defs.get(rede + '_PINO', '')
        n = re.fullmatch(r'GPIO_PIN_(\d+)', pino)
        if not n:
            sys.exit(f'placa.h: {rede}_PORTA sem {rede}_PINO válido')
        sinais[rede] = (f'P{porta[-1]}{n.group(1)}', defs.get(rede + '_AF'))
    return sinais


def redes_mcu():
    """pino (p. ex. PE3) -> rede, a partir dos pads do U3 na placa."""
    texto = open(PCB, encoding='utf-8').read()
    i = texto.find(f'(property "Reference" "{MCU}"')
    if i < 0:
        sys.exit(f'{MCU} não encontrado em {PCB}')
    ini = texto.rfind('(footprint ', 0, i)
    fim = texto.find('\n\t(footprint ', i)
    bloco = texto[ini:fim if fim > 0 else len(texto)]
    redes = {}
    for pad in re.finditer(r'\(pad "(\d+)".*?\(net (?:\d+ )?"([^"]*)"\).*?\(pinfunction "([^"]*)"\)',
                           bloco, re.S):
        funcao, rede = pad.group(3), pad.group(2)
        m = re.match(r'(P[A-I]\d+)', funcao)
        if m:
            redes[m.group(1)] = rede.split('/')[-1]
    if len(redes) < 50:
        sys.exit(f'só {len(redes)} pinos de GPIO lidos do {MCU}: o formato do ficheiro mudou?')
    return redes


def main():
    fw = tabela_firmware()
    placa = redes_mcu()
    erros, usados = [], set()
    for rede, (pino, af) in sorted(fw.items()):
        usados.add(pino)
        real = placa.get(pino)
        if real != rede:
            erros.append(f'{rede}: o firmware usa {pino}, que na placa liga a {real or "nada"}')
        if rede in SINAL:
            esperado = FUNCOES.get((pino, SINAL[rede]))
            if esperado is None:
                erros.append(f'{rede}: {pino} não tem a função {SINAL[rede]} no STM32H563')
            elif af != esperado:
                erros.append(f'{rede}: função alternativa {af}, devia ser {esperado}')
        elif af is not None:
            erros.append(f'{rede}: tem {rede}_AF mas não está na tabela SINAL deste teste')
    for rede in SINAL:
        if rede not in fw:
            erros.append(f'{rede}: sinal da placa sem pino em placa.h')
    avisos = [f'{p} ({r}) não é usado pelo firmware' for p, r in sorted(placa.items())
              if p not in usados and r not in SEM_FIRMWARE and not r.startswith('unconnected')]
    for a in avisos:
        print('aviso:', a)
    for e in erros:
        print('ERRO:', e)
    print(f'{len(fw)} sinais do firmware conferidos com o {MCU}: {len(erros)} erros, {len(avisos)} avisos')
    return 1 if erros else 0


if __name__ == '__main__':
    sys.exit(main())
