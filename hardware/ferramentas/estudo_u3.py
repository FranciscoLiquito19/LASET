"""estudo_u3.py entrada saida : ESTUDO do interior do U3 (não é para a placa real; grava só a saída).

Parte da saída do estudo_u1.py (vias do U1, PG_5V em B.Cu com via em (132,5; 128,55)) e:
  1. põe as vias de dentro da fila de cima do U3 (duas filas, y 128,55 e 129,35; geometria
     verificada: folga >= regra + 0,02 mm, 0,8 mm entre centros = 0,5 mm entre furos);
  2. procura o lugar das vias de alimentação dos outros três lados (para dentro, no plano certo);
  3. põe o C22, o C28 (pinos 27/28) e o C34 (VCAP 48) em B.Cu junto às suas vias, fora da faixa
     debaixo da fila de pinos (y 126,45-128,3);
  4. leva as 4 PWM em B.Cu até vias junto aos pads do U14.
"""
import math
import os
import sys
import pcbnew
from rotear import Roteador

mm, MM = pcbnew.FromMM, pcbnew.ToMM
src = open('colocar_b.py', encoding='utf-8').read().split('for arg in sys.argv[3:]:')[0]
exec(src)            # b, livre(), obstaculos(), bb(), dbox(), PROIBIDO
FP = b.FindFootprintByReference
F, B = pcbnew.F_Cu, pcbnew.B_Cu
In1, In2 = pcbnew.In1_Cu, pcbnew.In2_Cu
# o corpo do U3 deixa de ser proibido para as peças de desacoplamento; a faixa debaixo dos pinos continua
PROIBIDO[:] = [z for z in PROIBIDO if z != (127.0, 128.0, 141.0, 142.0)]
PROIBIDO.append((127.0, 126.45, 141.0, 128.3))
R = Roteador(b, folga=0.15)
U3 = FP('U3')


def pad(ref, n):
    p = [q for q in FP(ref).Pads() if q.GetNumber() == str(n)][0]
    return MM(p.GetPosition().x), MM(p.GetPosition().y)


def comp(c):
    return sum(math.dist(a, z) for a, z in zip(c, c[1:]))


# ---------------------------------------------------------------- 1. fila de cima, vias de dentro
A, BF, IN = 128.55, 129.35, 128.125
px = lambda n: 140.0 - 0.5 * (n - 26)
VIAS_CIMA = [('+3V3', 50, 127.95, BF), ('GND', 49, 128.5, A), ('VCAP', 48, 129.05, BF), ('PWM_FALHA', 46, 130.0, A),
             ('PWM3', 44, 131.0, A), ('PWM2', 42, 131.95, BF), ('PG_5V', 41, 132.5, A), ('PWM1', 40, 133.05, BF),
             ('ETH_TX_EN', 30, 138.0, A), ('+3V3', 28, 139.0, A), ('GND', 27, 139.55, BF)]
TABELA = []
VIA = {}
for rede, n, x, y in VIAS_CIMA:
    if rede != 'PG_5V':                                   # a do PG_5V já vem do estudo_u1
        R.via(rede, x, y)
        R.pista(rede, [(px(n), IN), (x, y)] if y == A else [(px(n), IN), (x, A), (x, y)], 0.15, F)
    VIA[n] = (x, y)
    TABELA.append((f'U3.{n}', rede, x, y, 'fila de cima (fixa)'))

# ---------------------------------------------------------------- 2. alimentação dos outros lados
LADOS = {  # pino: (rede, plano)
    6: ('+3V3', (In2, '+3V3')), 10: ('GND', (In1, 'GND')), 11: ('+3V3', (In2, '+3V3')),
    19: ('GND', (In1, 'GND')), 20: ('GND', (In1, 'GND')), 22: ('VDDA', None), 21: ('VDDA', None),
    98: ('VCAP', None), 99: ('GND', (In1, 'GND')), 100: ('+3V3', (In2, '+3V3')),
    73: ('+3V3', (In2, '+3V3')), 74: ('GND', (In1, 'GND')), 75: ('+3V3', (In2, '+3V3'))}
FORA = [(0, 0, 200, 128.3), (0, 141.7, 200, 200), (0, 0, 127.3, 200), (140.7, 0, 200, 200)]   # só por dentro dos pinos
JUNTOS = {20: 19, 21: 22}            # pino que partilha a via do vizinho da mesma rede
FALTA_ALIM = []
for n, (rede, plano) in LADOS.items():
    q = [q for q in U3.Pads() if q.GetNumber() == str(n)][0]
    r = q.GetBoundingBox()
    x1, y1, x2, y2 = MM(r.GetX()), MM(r.GetY()), MM(r.GetRight()), MM(r.GetBottom())
    if x1 > 140:   ponta, dentro = (x1, (y1 + y2) / 2), (-1, 0)       # lado direito
    elif x2 < 128: ponta, dentro = (x2, (y1 + y2) / 2), (1, 0)        # lado esquerdo
    else:          ponta, dentro = ((x1 + x2) / 2, y1), (0, -1)       # fila de baixo
    if n in JUNTOS and JUNTOS[n] in VIA:
        v = VIA[JUNTOS[n]]
        c = R.ligar(rede, ponta, v, F, 0.15, margem=0.8, desenhar=False)
        if c:
            R.pista(rede, c, 0.15, F); VIA[n] = v
            TABELA.append((f'U3.{n}', rede, v[0], v[1], f'partilha a via do U3.{JUNTOS[n]}'))
            continue
    perto = (ponta[0] + 0.55 * dentro[0], ponta[1] + 0.55 * dentro[1])
    feito = False
    proib = list(FORA)
    for _ in range(30):
        v = R.via_livre(rede, perto, 2.0, proib, plano=plano)
        if not v:
            break
        c = R.ligar(rede, ponta, v, F, 0.15, margem=0.8, desenhar=False)
        if c and comp(c) <= 2.5:
            R.via(rede, *v); R.pista(rede, c, 0.15, F); VIA[n] = v
            TABELA.append((f'U3.{n}', rede, v[0], v[1], f'pista {comp(c):.2f} mm'))
            feito = True
            break
        proib.append((v[0] - .01, v[1] - .01, v[0] + .01, v[1] + .01))
    if not feito:
        for m, w in sorted(VIA.items(), key=lambda kv: math.dist(kv[1], ponta)):
            if LADOS.get(m, ('',))[0] == rede and math.dist(w, ponta) < 3.0:
                c = R.ligar(rede, ponta, w, F, 0.15, margem=0.8, desenhar=False)
                if c and comp(c) <= 2.5:
                    R.pista(rede, c, 0.15, F); VIA[n] = w
                    TABELA.append((f'U3.{n}', rede, w[0], w[1], f'partilha a via do U3.{m} (F.Cu {comp(c):.2f} mm)'))
                    feito = True
                    break
    if not feito:
        FALTA_ALIM.append(n); TABELA.append((f'U3.{n}', rede, None, None, 'SEM LUGAR'))

# ---------------------------------------------------------------- 3. desacoplamento da fila de cima
DESAC = [('C34', [('1', 'VCAP', VIA[48]), ('2', 'GND', VIA[49])]),
         ('C22', [('1', '+3V3', VIA[28]), ('2', 'GND', VIA[27])]),
         ('C28', [('1', '+3V3', VIA[28]), ('2', 'GND', VIA[27])]),
         ('C32', [('1', 'VDDA', VIA[22]), ('2', 'GND', None)]),
         ('FB1', [('2', 'VDDA', VIA[22]), ('1', '+3V3', None)])]
for ref, *_ in DESAC:
    FP(ref).SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
R = Roteador(b, folga=0.15)                              # reconstrói sem as 3 peças (vias e pistas já estão na placa)


FORA_PEQ = [(0, 0, 200, 128.3)]                       # vias próprias: fora da faixa debaixo da fila de cima


def por(ref, ligs, lim=2.6):
    f = FP(ref)
    obs = obstaculos(ref)
    alvos = [t[2] for t in ligs if t[2]]
    ax = sum(a[0] for a in alvos) / len(alvos); ay = sum(a[1] for a in alvos) / len(alvos)
    cands = []
    k = int(lim / 0.1)
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            for rot in (0, 90, 180, 270):
                x, y = ax + i * .1, ay + j * .1
                if math.hypot(x - ax, y - ay) <= lim:
                    cands.append((math.hypot(x - ax, y - ay), x, y, rot))
    cands.sort()
    for d, x, y, rot in cands:
        f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        if not livre(f, obs):
            continue
        n0 = len(R.obst[B])
        for q in f.Pads():
            R._pad(q, B)
        cams, novas, ok = [], [], True
        for num, rede, alvo in ligs:
            p0 = pad(ref, num)
            c = R.ligar(rede, p0, alvo, B, 0.3, margem=1.0, desenhar=False) if alvo else None
            if not c or comp(c) > 2.5:
                c = None
                if rede in ('GND', '+3V3'):                  # via própria para o plano, junto ao pad
                    pl = (In1, 'GND') if rede == 'GND' else (In2, '+3V3')
                    v = R.via_livre(rede, p0, 1.0, FORA_PEQ, plano=pl)
                    if v and all(math.dist(v, w) >= 0.8 for w in novas):
                        c = R.ligar(rede, p0, v, B, 0.3, margem=0.6, desenhar=False)
                        if c:
                            novas.append(v)
            if not c:
                ok = False; break
            cams.append((rede, c))
            nc = b.GetNetsByName()[R._nome(rede)].GetNetCode()
            for (x1, y1), (x2, y2) in zip(c, c[1:]):
                R.obst[B].append(('s', (x1, y1, x2, y2, .15), nc, (min(x1, x2) - .15, min(y1, y2) - .15, max(x1, x2) + .15, max(y1, y2) + .15)))
            if novas and c[-1] == novas[-1]:                   # a via nova também é obstáculo para a pista seguinte
                vx, vy = novas[-1]
                R.obst[B].append(('c', (vx, vy, .3), nc, (vx - .3, vy - .3, vx + .3, vy + .3)))
        del R.obst[B][n0:]
        if ok:
            for q in f.Pads():
                R._pad(q, B)
            for rede, c in cams:
                R.pista(rede, c, 0.3, B)
                if c[-1] in novas:
                    R.via(rede, *c[-1])
            print(f'{ref}: ({x:.2f},{y:.2f}) rot {rot} | ' + ', '.join(f'{rd} {comp(c):.2f} mm' for rd, c in cams))
            return True
    f.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
    print(f'{ref}: SEM LUGAR')
    return False


SEM_DESAC = [r for r, ligs in DESAC if not por(r, ligs)]

# ---------------------------------------------------------------- 4. PWM até ao U14
PWM = [('PWM_FALHA', 46, 6), ('PWM3', 44, 5), ('PWM2', 42, 4), ('PWM1', 40, 3)]     # de fora para dentro da curva
_T = {r: (r, n3, n14) for r, n3, n14 in PWM}
PWM = [_T[r] for r in os.environ.get('ORDEM_PWM', 'PWM_FALHA PWM3 PWM2 PWM1').split()]
PWM_RES = []
VIA_U14 = {}
for _r in ['R91'] + os.environ.get('TIRAR', '').split():
    FP(_r).SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
R = Roteador(b, folga=0.15)
# as PWM não passam pelo lado direito do U3 (cristais Y1/Y3, pinos 3-13): só pelo meio
R.keepout.append((138.6, 128.0, 146.0, 143.6))
for rede, n3, n14 in PWM:
    q = [q for q in FP('U14').Pads() if q.GetNumber() == str(n14)][0]
    r = q.GetBoundingBox(); yc = MM(r.GetCenter().y); xe = MM(r.GetX())
    feito, proib = False, [(143.5, 0, 200, 200), (0, 0, 139.0, 200)]
    for _ in range(25):
        v = R.via_livre(rede, (xe - 0.55, yc), 1.2, proib)
        if not v:
            break
        sf = R.ligar(rede, v, (xe + 0.3, yc), F, 0.2, margem=0.6, desenhar=False)
        c = R.ligar(rede, VIA[n3], v, B, 0.2, margem=2.0, desenhar=False) if sf else None
        if c:
            R.pista(rede, c, 0.2, B); R.via(rede, *v); R.pista(rede, sf, 0.2, F); VIA_U14[rede] = v
            PWM_RES.append((rede, f'B.Cu {comp(c):.1f} mm, via ({v[0]:.2f},{v[1]:.2f}), F.Cu {comp(sf):.1f} mm até U14.{n14}', c))
            feito = True
            break
        proib.append((v[0] - .01, v[1] - .01, v[0] + .01, v[1] + .01))
    if not feito:
        PWM_RES.append((rede, f'NÃO PASSA (via junto ao U14.{n14} ou caminho em B.Cu)'))

if 'PWM1' in VIA_U14:
    if not por('R91', [('1', 'PWM1', VIA_U14['PWM1']), ('2', 'GND', None)], lim=3.0):
        SEM_DESAC.append('R91')
print('\nVIAS DO U3:')
for t in TABELA:
    print(f'  {t[0]:7s} {t[1]:10s} ' + (f'({t[2]:.2f}; {t[3]:.2f})' if t[2] is not None else '   -   ') + f'  {t[4]}')
print('alimentação sem via:', FALTA_ALIM or 'nenhuma')
print('desacoplamento sem lugar:', SEM_DESAC or 'nenhum')
print('PWM:')
for r_ in PWM_RES:
    print('  ', r_[0], '-', r_[1])
    if len(r_) > 2:
        print('      ', ' '.join(f'({x:.2f},{y:.2f})' for x, y in r_[2]))
pcbnew.SaveBoard(sys.argv[2], b)
print('gravado', sys.argv[2])
