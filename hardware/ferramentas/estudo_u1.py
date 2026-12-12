"""estudo_u1.py entrada saida : ESTUDO da opção (b) (não é para a placa real; grava só a saída).

Regras do avaliador (12/12/2026):
  - vias do U1 encostadas aos pinos, em duas filas desencontradas (y 123,55 e 124,3);
    nada de vias abaixo de y 124,7 entre x 127,5 e 140,5 (a faixa é dos sinais do U3 em F.Cu);
  - uma só via para o VCC 11+12, posta primeiro;
  - R3-R8 e C4-C6 em B.Cu; o GND deles liga por B.Cu à via do pino GND 17 do U1.
Mudanças de disposição que o estudo assume (para o avaliador aprovar):
  - C7 sobe 0,45 mm (a almofada de GND tapava a fila de vias debaixo dos pinos 11-13);
  - R1 sai de baixo dos pinos 1-4 (é posto pela procura, como os outros passivos);
  - pino 10 (GND) liga ao pad central 39 por F.Cu (sem via: a via ficava sobre a pista VCC de B.Cu);
  - PG_5V deixa de descer a faixa em F.Cu: via em (132,5; 124,3), B.Cu até uma via por dentro
    do U3 em (132,5; 128,55), e daí ao pino 41.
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
PROIBIDO.append((127.0, 126.45, 141.0, 128.0))      # faixa por baixo da fila de cima do U3 (fase B)


def pad(ref, n):
    p = [q for q in FP(ref).Pads() if q.GetNumber() == n][0]
    return MM(p.GetPosition().x), MM(p.GetPosition().y)


def tip(n):                     # ponta (lado de fora) do pino n do U1, fila de baixo
    x, _ = pad('U1', str(n))
    return x, 123.1


# ---------------------------------------------------------------- mudanças de disposição
c7 = FP('C7'); c7.SetPosition(c7.GetPosition() + pcbnew.VECTOR2I(0, mm(-0.45)))
MOVER = os.environ.get('PECAS', 'C6 R6 C5 R8 R7 C4 R5 R4 R3 R1').split()
for r in MOVER:
    f = FP(r)
    if not f.IsFlipped():
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
# PG_5V: tira o troço vertical de F.Cu que atravessa a faixa
for t in list(b.GetTracks()):
    if t.GetClass() != 'PCB_VIA' and str(t.GetNetname()).endswith('PG_5V') and t.GetLayer() == F:
        if abs(MM(t.GetStart().x) - 132.5) < 0.01 and abs(MM(t.GetEnd().x) - 132.5) < 0.01:
            b.Delete(t)

R = Roteador(b, folga=float(os.environ.get("FOLGA", "0.15")))

# ---------------------------------------------------------------- vias do U1 (fila 1 y=123,55; fila 2 y=124,3)
Y1, Y2 = 123.55, 124.3
W = 0.15                                                  # leque com a pista mínima do projeto
VIAS = [  # rede, pino(s), via (fila 2: a pista desce na vertical pela fila 1). Folgas verificadas (+0,014 mm)
    ('VCC', (11,), (133.55, Y1), 0.25),                     # primeiro; o 12 liga ao 11 nos próprios pads
    ('GND', (1,), (128.5, Y1), 0.25),
    ('VIN', (3,), (129.45, Y1), 0.25),
    ('EN', (4,), (130.1, Y2), W),
    ('VCC', (6,), (131.0, Y1), 0.25),
    ('PG_5V', (), (132.5, Y2), W),                          # liga à pista que já vem do pino 7
    ('CFG', (13,), (134.375, Y1), W),
    ('SLOPE', (14,), (134.95, Y2), W),
    ('RT', (15,), (135.55, Y1), W),
    ('SS', (16,), (136.13, Y2), W),
    ('GND', (17,), (136.67, Y1), W),
    ('COMP', (18,), (137.36, Y2), W),
    ('FB', (19,), (137.9, Y1), W),
]
VIA_DE = {}
for rede, pinos, v, w in VIAS:
    R.via(rede, *v)
    VIA_DE.setdefault(rede, v)
    for n in pinos:
        pts = [tip(n)] + ([(v[0], Y1)] if v[1] == Y2 else []) + [v]
        R.pista(rede, pts, w, F)
VIA_DE['GND17'] = (136.67, Y1)
R.pista('VCC', [pad('U1', '11'), pad('U1', '12')], 0.25, F)            # 11 e 12 juntos
R.pista('PG_5V', [(132.5, 124.1), (132.5, Y2)], 0.2, F)
R.pista('GND', [(133.0, 121.62), (133.0, 120.95)], 0.25, F)            # pino 10 -> pad 39
# PG_5V por baixo da faixa
R.pista('PG_5V', [(132.5, Y2), (132.5, 128.55)], 0.2, B)
R.via('PG_5V', 132.5, 128.55)
R.pista('PG_5V', [(132.5, 128.55), pad('U3', '41')], 0.2, F)
# VCC em B.Cu: via 11+12 -> via 6 -> C7.1 ; VIN: via -> C107.1
R.pista('VCC', [(133.55, Y1), (131.0, Y1)], 0.4, B)
R.pista('VCC', [(131.0, Y1), pad('C7', '1')], 0.4, B)
R.pista('VIN', [(129.45, Y1), pad('C107', '1')], 0.3, B)

# ---------------------------------------------------------------- passivos em B.Cu
# peça: (pad do sinal, rede, alvo do sinal, pad GND ou None, outro pad: (pad, rede, alvo))
TAB = {
    'C6': ('1', 'COMP', 'via:COMP', '2', None),
    'R6': ('1', 'COMP', 'via:COMP', None, None),
    'C5': ('1', 'CZ', 'pad:R6:2', '2', None),
    'R8': ('1', 'FB', 'via:FB', '2', None),
    'R7': ('2', 'FB', 'pad:R8:1', None, ('1', '+5V', (140.5, 123.3))),
    'C4': ('1', 'SS', 'via:SS', '2', None),
    'R5': ('1', 'RT', 'via:RT', '2', None),
    'R4': ('1', 'SLOPE', 'via:SLOPE', '2', None),
    'R3': ('1', 'CFG', 'via:CFG', '2', None),
    'R1': ('2', 'EN', 'via:EN', None, ('1', 'VIN', (129.45, Y1))),
}
LIM = float(os.environ.get('LIM', '3.0'))
GND_MAX = float(os.environ.get('GND_MAX', '6.0'))


def alvo(s):
    k = s.split(':')
    return VIA_DE[k[1]] if k[0] == 'via' else pad(k[1], k[2])


def comp(c):
    return sum(math.dist(a, z) for a, z in zip(c, c[1:]))


def obst_temp(rede, pts, w, L):
    n = b.GetNetsByName()[R._nome(rede)].GetNetCode()
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        R.obst[L].append(('s', (x1, y1, x2, y2, w / 2), n, (min(x1, x2) - w / 2, min(y1, y2) - w / 2, max(x1, x2) + w / 2, max(y1, y2) + w / 2)))


def tentar(ref):
    num, rede, a, gnd, outro = TAB[ref]
    A = alvo(a)
    f = FP(ref)
    obs = obstaculos(ref)
    cands = []
    n = int(LIM / 0.1)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            for rot in (0, 90, 180, 270):
                x, y = A[0] + i * 0.1, A[1] + j * 0.1
                f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                p = [q for q in f.Pads() if q.GetNumber() == num][0]
                d = dbox(bb(p), (A[0], A[1], A[0], A[1]))
                if d <= LIM:
                    cands.append((d, x, y, rot))
    cands.sort()
    for d, x, y, rot in cands[:6000]:
        f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        if not livre(f, obs):
            continue
        n0 = {L: len(R.obst[L]) for L in (F, B)}
        for p in f.Pads():
            R._pad(p, B)
        caminhos = []
        c = R.ligar(rede, A, pad(ref, num), B, 0.2, margem=1.5, desenhar=False)
        if c and comp(c) <= 2.5:
            caminhos.append((rede, c, 0.2)); obst_temp(rede, c, 0.2, B)
            if gnd:
                g = R.ligar('GND', pad(ref, gnd), VIA_DE['GND17'], B, 0.25, margem=1.5, desenhar=False)
                if g and comp(g) <= GND_MAX:
                    caminhos.append(('GND', g, 0.25)); obst_temp('GND', g, 0.25, B)
                else:
                    c = None
            if c and outro:
                on, orede, oalvo = outro
                o = R.ligar(orede, pad(ref, on), oalvo, B, 0.3, margem=1.5, desenhar=False)
                if o and comp(o) <= 4.0:
                    caminhos.append((orede, o, 0.3))
                else:
                    c = None
        else:
            c = None
        for L in (F, B):
            del R.obst[L][n0[L]:]
        if c:
            for p in f.Pads():
                R._pad(p, B)
            for rd, cm, w in caminhos:
                R.pista(rd, cm, w, B)
            print(f'{ref}: ({x:.2f},{y:.2f}) rot {rot} | ' + ', '.join(f'{rd} {comp(cm):.2f} mm' for rd, cm, w in caminhos))
            return True
    f.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
    print(f'{ref}: SEM LUGAR')
    return False


FALHAS = [r for r in MOVER if not tentar(r)]
print('peças sem lugar:', FALHAS or 'nenhuma')
pcbnew.SaveBoard(sys.argv[2], b)
print('gravado', sys.argv[2])
