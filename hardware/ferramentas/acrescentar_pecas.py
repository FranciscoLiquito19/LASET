"""Acrescenta ao esquema as peças em falta e corrige o U1 (docs/auditoria_componentes.md, aprovado a
15/12/2026). Clona blocos que já existem nas folhas, com o mesmo estilo (fio curto e etiqueta).

  serie.kicad_sch        C112 (100 nF) e C113 (10 nF), 0402: +3V3 / GND, para os pinos 2 e 1 do U7
                         FB7 (ferrite 0603): VISOOUT_485 / VISO_485
                         marca PWR_FLAG na VISO_485 (só para o ERC)
                         VISO_485 -> VISOOUT_485 no U7.12, no C82.1 e no C83.1
  pwm.kicad_sch          C114 (100 nF, 0402): +3V3 / GND, para os pinos 1 e 2 do U14
                         R96 (330, 0603): VISO_PWM / GND_PWM
  alimentacao.kicad_sch  U1.22 (ISNSN) e U1.23 (ISNSP) -> GND

Os UUID são fixos (uuid5), por isso o script dá sempre o mesmo resultado. Não corre duas vezes sobre
as mesmas folhas. Uso (KiCad fechado): python acrescentar_pecas.py pasta_do_projeto
"""
import glob
import os
import re
import sys
import uuid

from trocar_pinos_pwm import bloco, n

ESPACO = uuid.UUID('6f0c2a52-6f0e-5b0c-9a55-1a5e7c0de112')


def u(chave):
    return str(uuid.uuid5(ESPACO, chave))


def parar(msg):
    raise SystemExit('ERRO, nada gravado: ' + msg)


class Folha:
    def __init__(self, pasta, nome):
        self.nome = nome
        self.caminho = os.path.join(pasta, nome + '.kicad_sch')
        t = open(self.caminho, encoding='utf-8', newline='').read()
        self.crlf = '\r\n' in t
        self.t = t.replace('\r\n', '\n')

    def achar(self, padrao):
        """(início, fim) do único bloco de topo que casa com o padrão."""
        r = [m.start() + 1 for m in re.finditer(r'\n\t' + padrao, self.t)]
        if len(r) != 1:
            parar(f'{self.nome}: esperava 1 x {padrao!r}, encontrei {len(r)}')
        return r[0], bloco(self.t, r[0] + 1)

    def simbolo(self, ref):
        m = re.search(rf'\n\t\t\(property "Reference" "{re.escape(ref)}"', self.t)
        if not m:
            parar(f'{self.nome}: falta {ref}')
        i = self.t.rindex('\n\t(symbol\n', 0, m.start()) + 1
        return self.t[i:bloco(self.t, i + 1)]

    def inserir(self, tipo, novo):
        i = self.t.index(f'\n\t({tipo}') + 1
        self.t = self.t[:i] + novo + '\n' + self.t[i:]

    def clonar(self, origem, ref, x, y, valor=None, pegada=None):
        """Copia o símbolo 'origem' para (x, y) com outra referência; as propriedades andam com ele."""
        s = self.simbolo(origem)
        x0, y0 = map(float, re.search(r'\n\t\t\(at (\S+) (\S+) \S+\)', s).groups())
        s = re.sub(r'\(at (\S+) (\S+) (\S+)\)', lambda m: '(at {} {} {})'.format(
            n(round(float(m[1]) - x0 + x, 3)), n(round(float(m[2]) - y0 + y, 3)), m[3]), s)
        s = s.replace(f'"{origem}"', f'"{ref}"')
        if valor:
            s = re.sub(r'(\(property "Value" )"[^"]*"', rf'\1"{valor}"', s)
        if pegada:
            s = re.sub(r'(\(property "Footprint" )"[^"]*"', rf'\1"{pegada}"', s)
        k = iter(range(99))
        s = re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{u(ref + str(next(k)))}")', s)
        self.inserir('symbol\n', s)

    def fio(self, chave, x1, y1, x2, y2):
        self.inserir('wire', f'\t(wire\n\t\t(pts\n\t\t\t(xy {n(x1)} {n(y1)}) (xy {n(x2)} {n(y2)})\n\t\t)\n'
                     f'\t\t(stroke\n\t\t\t(width 0)\n\t\t\t(type default)\n\t\t)\n\t\t(uuid "{u(chave)}")\n\t)')

    def etiqueta(self, chave, nome, x, y, rot):
        just = 'left' if rot in (0, 90) else 'right'
        self.inserir('label', f'\t(label "{nome}"\n\t\t(at {n(x)} {n(y)} {rot})\n\t\t(effects\n\t\t\t(font\n'
                     f'\t\t\t\t(size 1.27 1.27)\n\t\t\t)\n\t\t\t(justify {just})\n\t\t)\n\t\t(uuid "{u(chave)}")\n\t)')

    def renomear(self, velho, novo, x, y):
        i, f = self.achar(rf'\(label "{velho}"\n\t\t\(at {n(x)} {n(y)} ')
        self.t = self.t[:i] + self.t[i:f].replace(f'"{velho}"', f'"{novo}"', 1) + self.t[f:]

    def texto(self):
        if self.t.count('(') != self.t.count(')') and self.saldo != self.t.count('(') - self.t.count(')'):
            parar(self.nome + ': parênteses desequilibrados')
        return self.t.replace('\n', '\r\n') if self.crlf else self.t


def condensador(f, ref, x, y, valor, modelo, pwr):
    """Condensador entre +3V3 e GND, igual ao modelo (símbolos de alimentação incluídos)."""
    mais, gnd, p_mais, p_gnd = pwr
    f.clonar(modelo, ref, x, y, valor, 'Capacitor_SMD:C_0402_1005Metric')
    f.clonar(mais, p_mais, x, y - 6.35)
    f.clonar(gnd, p_gnd, x, y + 6.35)
    f.fio(ref + 'a', x, y - 3.81, x, y - 6.35)
    f.fio(ref + 'b', x, y + 3.81, x, y + 6.35)


def entre_etiquetas(f, ref, x, y, modelo, n1, n2, valor=None):
    f.clonar(modelo, ref, x, y, valor)
    f.fio(ref + 'a', x, y - 3.81, x, y - 6.35)
    f.fio(ref + 'b', x, y + 3.81, x, y + 6.35)
    f.etiqueta(ref + 'ea', n1, x, y - 6.35, 90)
    f.etiqueta(ref + 'eb', n2, x, y + 6.35, 270)


def main(pasta):
    tudo = ''.join(open(f, encoding='utf-8').read() for f in glob.glob(os.path.join(pasta, '*.kicad_sch')))
    for r in ('C112', 'C113', 'C114', 'FB7', 'R96'):
        if f'"Reference" "{r}"' in tudo:
            parar(f'{r} já existe: o script já correu')
    prox = max(map(int, re.findall(r'"#PWR(\d+)"', tudo))) + 1
    flg = max(map(int, re.findall(r'"#FLG(\d+)"', tudo))) + 1
    pwr = [f'#PWR{prox + i}' for i in range(6)]
    serie, pwm, alim = (Folha(pasta, x) for x in ('serie', 'pwm', 'alimentacao'))
    for f in (serie, pwm, alim):
        f.saldo = f.t.count('(') - f.t.count(')')

    for x, y in ((187.96, 64.77), (39.37, 83.82), (52.07, 83.82)):          # U7.12, C82.1, C83.1
        serie.renomear('VISO_485', 'VISOOUT_485', x, y)
    condensador(serie, 'C112', 64.77, 49.53, '100 nF', 'C81', ('#PWR149', '#PWR147', pwr[0], pwr[1]))
    condensador(serie, 'C113', 77.47, 49.53, '10 nF', 'C81', ('#PWR149', '#PWR147', pwr[2], pwr[3]))
    entre_etiquetas(serie, 'FB7', 139.7, 110.49, 'FB6', 'VISOOUT_485', 'VISO_485')

    # com a ferrite, o ERC deixa de ver uma fonte no U7.19 (VISOIN): marca PWR_FLAG, como nas outras redes da folha
    serie.clonar('#FLG012', f'#FLG{flg:03d}', 354.33, 39.37)
    serie.fio('flg', 354.33, 39.37, 354.33, 41.91)
    serie.etiqueta('flge', 'VISO_485', 354.33, 41.91, 270)

    condensador(pwm, 'C114', 154.94, 170.18, '100 nF', 'C104', ('#PWR144', '#PWR142', pwr[4], pwr[5]))
    entre_etiquetas(pwm, 'R96', 264.16, 170.18, 'R90', 'VISO_PWM', 'GND_PWM', '330')

    # U1.23: a etiqueta local 5V_PRE passa a etiqueta global GND, copiada da do U1.1; U1.22: +5V -> GND
    i, f = alim.achar(r'\(global_label "\+5V"\n\t\t\(shape \w+\)\n\t\t\(at 187.96 152.4 0\)')
    gnd = alim.t[i:f].replace('"+5V"', '"GND"', 1)
    alim.t = alim.t[:i] + gnd + alim.t[f:]
    i, f = alim.achar(r'\(label "5V_PRE"\n\t\t\(at 187.96 149.86 0\)')
    alim.t = alim.t[:i] + alim.t[f + 1:]
    k = iter(range(9))
    alim.inserir('global_label', re.sub(r'\(uuid "[^"]+"\)', lambda m: f'(uuid "{u("U1.23" + str(next(k)))}")',
                                        gnd.replace(' 152.4 ', ' 149.86 ')))

    saida = [(f.caminho, f.texto()) for f in (serie, pwm, alim)]             # só grava se tudo correu bem
    for c, t in saida:
        open(c, 'w', encoding='utf-8', newline='').write(t)
        print('feito:', c)


if __name__ == '__main__':
    main(sys.argv[1])
