"""Gera o circuito do Falstad (CircuitJS) do interruptor de alimentação do sensor I2C.

Dois circuitos iguais, comandados pelo mesmo pino do MCU (PE5, onda quadrada de 5 Hz):
à esquerda sem R65 (o dreno do Q5 fica a flutuar quando o MOSFET desliga), à direita
com R65 = 10k a GND. Em cada um há um interruptor "sensor" (carga de 3,3 mA) e um
interruptor "SDA a 0" (o firmware a forçar SDA a nível baixo). Escreve
i2c_alimentacao.txt (Ficheiro > Abrir no Falstad) e imprime o URL direto.

Uso: python3 -I gerar_falstad.py
"""
import os
import urllib.parse

AQUI = os.path.dirname(os.path.abspath(__file__))
VDD = 3.3


def bloco(dx, com_pulldown, titulo):
    e = []
    a = lambda s: e.append(s)
    X = lambda x: x + dx
    a(f'x {X(16)} 0 {X(300)} 0 4 14 {titulo.replace(" ", chr(92) + "s")}')
    # +3V3 e fonte do Q5 (AO3401A, canal P: fonte em cima, dreno em baixo)
    a(f'R {X(160)} 48 {X(160)} 16 0 0 40 {VDD} 0 0 0.5')
    a(f'w {X(96)} 48 {X(160)} 48 0')
    a(f'w {X(160)} 48 {X(160)} 96 0')
    a(f'f {X(128)} 112 {X(160)} 112 1 0.9 5')        # Vth = 0,9 V, ~0,1 ohm ligado
    # porta: R63 10k a 3V3 (desligado no reset) e R64 1k ao pino do MCU
    a(f'r {X(96)} 48 {X(96)} 112 0 10000')
    a(f'w {X(96)} 112 {X(128)} 112 0')
    a(f'r {X(32)} 112 {X(96)} 112 0 1000')
    # PE5: 0 V liga o sensor, 3,3 V desliga (quadrada de 5 Hz: 100 ms em cada estado)
    a(f'R {X(32)} 112 {X(32)} 176 0 2 5 {VDD/2} {VDD/2} 0 0.5')
    a(f'x {X(0)} 200 {X(80)} 200 4 10 PE5\\s(MCU)')
    # dreno = I2C1_3V3: C92 100 nF e C93 1 uF
    a(f'w {X(160)} 128 {X(160)} 176 0')
    a(f'c {X(160)} 176 {X(160)} 240 0 1e-7 0')
    a(f'g {X(160)} 240 {X(160)} 256 0')
    a(f'w {X(160)} 176 {X(224)} 176 0')
    a(f'c {X(224)} 176 {X(224)} 240 0 1e-6 0')
    a(f'g {X(224)} 240 {X(224)} 256 0')
    a(f'w {X(224)} 176 {X(208)} 176 0')
    a(f'x {X(168)} 168 {X(260)} 168 4 10 I2C1_3V3')
    # sensor ligável (1 kohm ~ 3,3 mA), interruptor aberto
    a(f'w {X(208)} 176 {X(256)} 176 0')
    a(f's {X(256)} 176 {X(256)} 224 0 1 false')
    a(f'r {X(256)} 224 {X(256)} 272 0 1000')
    a(f'g {X(256)} 272 {X(256)} 288 0')
    a(f'x {X(232)} 304 {X(300)} 304 4 10 sensor')
    # pull-up R62 2,2k para SDA, capacidade do barramento 100 pF, SDA a 0 pelo firmware
    a(f'w {X(256)} 176 {X(320)} 176 0')
    a(f'r {X(320)} 176 {X(320)} 240 0 2200')
    a(f'c {X(320)} 240 {X(320)} 304 0 1e-10 0')
    a(f'g {X(320)} 304 {X(320)} 320 0')
    a(f'w {X(320)} 240 {X(368)} 240 0')
    a(f's {X(368)} 240 {X(368)} 288 0 1 false')
    a(f'g {X(368)} 288 {X(368)} 304 0')
    a(f'x {X(328)} 232 {X(400)} 232 4 10 SDA')
    a(f'x {X(336)} 320 {X(420)} 320 4 10 SDA\\sa\\s0')
    if com_pulldown:
        a(f'w {X(208)} 176 {X(208)} 144 0')
        a(f'w {X(208)} 144 {X(416)} 144 0')
        a(f'r {X(416)} 144 {X(416)} 208 0 10000')
        a(f'g {X(416)} 208 {X(416)} 224 0')
        a(f'x {X(400)} 240 {X(460)} 240 4 10 R65')
    return e


def main():
    linhas = ['$ 1 5e-5 10.2 50 5 50 5e-5']
    linhas += bloco(0, False, 'Sem R65: I2C1_3V3 fica a flutuar')
    linhas += bloco(520, True, 'Com R65 10k: I2C1_3V3 desce a 0 V')
    txt = '\n'.join(linhas) + '\n'
    with open(os.path.join(AQUI, 'i2c_alimentacao.txt'), 'w', encoding='utf-8', newline='\n') as f:
        f.write(txt)
    print('https://www.falstad.com/circuit/circuitjs.html?cct=' + urllib.parse.quote(txt))


if __name__ == '__main__':
    main()
