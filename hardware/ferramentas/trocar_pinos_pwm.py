"""Troca de pinos do U3 (STM32H563) para pôr as PWM junto ao U14 (decisão de 12/12/2026,
aprovada pelo professor). Só mexe em etiquetas, fios curtos e marcas de «não ligado» encostados
aos pinos do U3, na folha mcu.kicad_sch.

  PWM1      PE9  (40) -> PE6  (5)  TIM15_CH2
  PWM2      PE11 (42) -> PE5  (4)  TIM15_CH1
  PWM_FALHA PE15 (46) -> PE3  (2)  TIM15_BKIN
  PWM3      PE13 (44) -> PB7  (93) TIM4_CH2 (paragem por firmware)
  CAN1_SILENT PE3 (2) -> PC12 (80)
  CAN2_SILENT PE4 (3) -> PB4  (90)
  I2C1_PWR  PE5  (4)  -> PA8  (67)
  I2C2_PWR  PE6  (5)  -> PA9  (68)
  Ficam «não ligado»: PE4 (3), PE9, PE11, PE13, PE15.

Uso (KiCad fechado): python trocar_pinos_pwm.py caminho/mcu.kicad_sch
"""
import re
import sys
import uuid

ESQ_PINO, ESQ_ETQ = 179.07, 176.53       # lado esquerdo do símbolo: pino e etiqueta
DIR_PINO, DIR_ETQ = 240.03, 242.57       # lado direito

RENOMEAR = {119.38: ('CAN1_SILENT', 'PWM_FALHA'),   # PE3
            124.46: ('I2C1_PWR', 'PWM2'),            # PE5
            127.0: ('I2C2_PWR', 'PWM1')}             # PE6
LIVRES = {121.92: 'CAN2_SILENT', 134.62: 'PWM1', 139.7: 'PWM2',
          144.78: 'PWM3', 149.86: 'PWM_FALHA'}       # PE4, PE9, PE11, PE13, PE15
NOVAS = {149.86: 'PWM3', 203.2: 'CAN1_SILENT', 142.24: 'CAN2_SILENT',
         109.22: 'I2C1_PWR', 111.76: 'I2C2_PWR'}     # PB7, PC12, PB4, PA8, PA9


def n(v):
    return f'{v:g}'


def bloco(txt, ini):
    """Devolve o fim (exclusivo) do bloco que começa em txt[ini] == '('."""
    nivel = 0
    dentro = False
    for i in range(ini, len(txt)):
        c = txt[i]
        if c == '"' and txt[i - 1] != '\\':
            dentro = not dentro
        elif not dentro:
            if c == '(':
                nivel += 1
            elif c == ')':
                nivel -= 1
                if nivel == 0:
                    return i + 1
    raise ValueError('bloco sem fim')


def apagar(txt, padrao, esperado=1):
    achados = [m.start() for m in re.finditer(padrao, txt)]
    if len(achados) != esperado:
        raise SystemExit(f'esperava {esperado} x {padrao!r}, encontrei {len(achados)}')
    for ini in reversed(achados):
        ini = txt.rfind('\n', 0, ini) + 1          # desde o início da linha (tabulação)
        fim = bloco(txt, txt.index('(', ini))
        if txt[fim:fim + 1] == '\n':
            fim += 1
        txt = txt[:ini] + txt[fim:]
    return txt


def inserir_antes(txt, marca, novo):
    i = txt.index('\n\t' + marca) + 1
    return txt[:i] + novo + txt[i:]


def u():
    return str(uuid.uuid4())


def etiqueta(nome, x, y, rot, just):
    return (f'\t(global_label "{nome}"\n\t\t(shape bidirectional)\n\t\t(at {n(x)} {n(y)} {rot})\n'
            f'\t\t(effects\n\t\t\t(font\n\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n'
            f'\t\t(uuid "{u()}")\n\t\t(property "Intersheetrefs" "${{INTERSHEET_REFS}}"\n'
            f'\t\t\t(at {n(x)} {n(y)} 0)\n\t\t\t(hide yes)\n\t\t\t(show_name no)\n'
            f'\t\t\t(do_not_autoplace no)\n\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1.27 1.27)\n'
            f'\t\t\t\t)\n\t\t\t)\n\t\t)\n\t)\n')


def fio(x1, y1, x2, y2):
    return (f'\t(wire\n\t\t(pts\n\t\t\t(xy {n(x1)} {n(y1)}) (xy {n(x2)} {n(y2)})\n\t\t)\n'
            f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{u()}")\n\t)\n')


def nao_ligado(x, y):
    return f'\t(no_connect\n\t\t(at {n(x)} {n(y)})\n\t\t(uuid "{u()}")\n\t)\n'


def main(caminho):
    txt = open(caminho, encoding='utf-8', newline='').read()
    crlf = '\r\n' in txt
    txt = txt.replace('\r\n', '\n')
    saldo = txt.count('(') - txt.count(')')

    # 1. pinos que ficam livres: tirar etiqueta e fio, pôr «não ligado»
    for y, nome in LIVRES.items():
        txt = apagar(txt, rf'\(global_label "{nome}"\s*\(shape \w+\)\s*\(at {n(ESQ_ETQ)} {n(y)} 180\)')
        txt = apagar(txt, rf'\(wire\s*\(pts\s*\(xy {n(ESQ_PINO)} {n(y)}\) \(xy {n(ESQ_ETQ)} {n(y)}\)')
        txt = inserir_antes(txt, '(no_connect', nao_ligado(ESQ_PINO, y))

    # 2. etiquetas que ficam no mesmo pino com outro nome
    for y, (velho, novo) in RENOMEAR.items():
        padrao = rf'\(global_label "{velho}"(\s*\(shape \w+\)\s*\(at {n(ESQ_ETQ)} {n(y)} 180\))'
        txt, k = re.subn(padrao, rf'(global_label "{novo}"\1', txt)
        if k != 1:
            raise SystemExit(f'renomear {velho} em y {y}: {k} ocorrências')

    # 3. pinos novos do lado direito: tirar «não ligado», pôr fio e etiqueta
    for y, nome in NOVAS.items():
        txt = apagar(txt, rf'\(no_connect\s*\(at {n(DIR_PINO)} {n(y)}\)')
        txt = inserir_antes(txt, '(wire', fio(DIR_PINO, y, DIR_ETQ, y))
        txt = inserir_antes(txt, '(global_label', etiqueta(nome, DIR_ETQ, y, 0, 'left'))

    if txt.count('(') - txt.count(')') != saldo:
        raise SystemExit('parênteses desequilibrados: nada gravado')
    if crlf:
        txt = txt.replace('\n', '\r\n')
    open(caminho, 'w', encoding='utf-8', newline='').write(txt)
    print('feito:', caminho)


if __name__ == '__main__':
    main(sys.argv[1])
