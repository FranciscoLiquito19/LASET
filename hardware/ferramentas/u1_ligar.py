"""u1_ligar.py entrada saida : fecha as ligações curtas dos pinos 13-19 do LM5177 (U1).
Em cima: leque dos pinos até às vias (CFG, SLOPE, RT, SS, COMP, FB) e CZ entre R6 e C5.
Em baixo: cada passivo é posto junto à sua via só onde a pista de baixo chega (A*), depois as vias
de GND de cada peça e a via de +5V do R7 (no plano de +5V do In2, longe do SW1 e do SW2)."""
import math
import sys
import pcbnew
from rotear import Roteador

mm, MM = pcbnew.FromMM, pcbnew.ToMM
src = open('colocar_b.py', encoding='utf-8').read().split('for arg in sys.argv[3:]:')[0]
exec(src)            # b (placa de entrada), livre(), obstaculos(), bb(), dbox(), PROIBIDO
FP = b.FindFootprintByReference


def pad(ref, n):
    p = [q for q in FP(ref).Pads() if q.GetNumber() == n][0]
    return MM(p.GetPosition().x), MM(p.GetPosition().y)


R = Roteador(b)
F, B = pcbnew.F_Cu, pcbnew.B_Cu
# ---------------------------------------------------------------- em cima: leque e vias
VIAS = {'CFG': (133.4, 124.8), 'SLOPE': (134.2, 125.75), 'RT': (135.35, 125.75), 'SS': (136.05, 125.0),
        'COMP': (137.0, 123.7), 'FB': (138.2, 123.65)}
import os
# REDES: as que se fazem agora (opção 2: CFG SLOPE RT). As outras ficam RESERVADAS: a via e o leque
# contam como obstáculos (rede fictícia -1), mas não vão para a placa.
REDES = os.environ.get('REDES', 'CFG SLOPE RT SS COMP FB CZ').split()
LEQUE = {'CFG': [(134.5, 122.8), (134.5, 123.6), (133.7, 124.4), VIAS['CFG']],
         'SLOPE': [(135.0, 122.8), (135.0, 124.1), (134.2, 124.9), VIAS['SLOPE']],
         'RT': [(135.5, 122.8), (135.5, 125.6), VIAS['RT']],
         'SS': [(136.0, 122.8), (136.0, 124.95), VIAS['SS']],
         'COMP': [(137.0, 122.8), (137.0, 124.4)],
         'FB': [(137.5, 122.8), (137.5, 123.15), (138.0, 123.65), VIAS['FB']]}
RESERVA = []                       # (x, y, r) das vias reservadas, para o colocar_b.livre
for n, pts in LEQUE.items():
    if n in REDES:
        R.pista(n, pts, 0.2, F)
        if n in VIAS:
            R.via(n, *VIAS[n])
    else:
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            g = (x1, y1, x2, y2, 0.1)
            R.obst[F].append(('s', g, -1, (min(x1, x2) - .1, min(y1, y2) - .1, max(x1, x2) + .1, max(y1, y2) + .1)))
        if n in VIAS:
            x, y = VIAS[n]
            R.vias.append((x, y, 0.3, -1)); RESERVA.append((x, y, 0.3))
            for L in (F, B):
                R.obst[L].append(('c', (x, y, 0.3), -1, (x - .3, y - .3, x + .3, y + .3)))
if 'CZ' in REDES:
    R.pista('CZ', [pad('R6', '2'), pad('C5', '1')], 0.2, F)

# ---------------------------------------------------------------- em baixo: peças junto às vias, com pista
# (peça, pad do sinal, rede, ponto de chegada) por ordem
REDE_DE = {'C6': 'COMP', 'R8': 'FB', 'R7': 'FB', 'R5': 'RT', 'C4': 'SS', 'R3': 'CFG', 'R4': 'SLOPE'}
ORDEM = [r for r in os.environ.get('ORDEM', 'R8 R7 C4 C6 R5 R3 R4').split() if REDE_DE[r] in REDES]
TAB = {'C6': ('1', 'COMP', VIAS['COMP']), 'R8': ('1', 'FB', VIAS['FB']), 'R7': ('2', 'FB', None),
       'R5': ('1', 'RT', VIAS['RT']), 'C4': ('1', 'SS', VIAS['SS']),
       'R3': ('1', 'CFG', VIAS['CFG']), 'R4': ('1', 'SLOPE', VIAS['SLOPE'])}
PECAS = [(r,) + TAB[r] for r in ORDEM]
for ref, *_ in PECAS:
    FP(ref).SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
R0 = R
R = Roteador(b)          # outra vez, sem as peças que vão ser postas
for L in (F, B):
    R.obst[L] += [o for o in R0.obst[L] if o[2] == -1]
R.vias += [v for v in R0.vias if v[3] == -1]


PROIB = [(127.9, 123.1, 134.3, 124.35),     # tira por baixo dos pinos 1-13 do U1 (VIN, EN, VCC, PG_5V)
         (127.0, 128.0, 141.0, 142.0),      # faixa + corpo do U3 (fase B)
         (137.5, 125.6, 149.0, 129.0)]      # caminho de baixo do TX_EN (fase B)
GND_PAD = {'C6': '2', 'R8': '2', 'R5': '2', 'C4': '2', 'R3': '2', 'R4': '2'}
GND_MAX = float(os.environ.get('GND_MAX', '1.5'))   # pista de GND mais comprida aceite (mm)


def procurar_gnd(p, camada, maxlen=GND_MAX, tentativas=25):
    """via de GND livre a <= maxlen do pad, com pista <= maxlen. Devolve (via, caminho) ou None."""
    extra = []
    for _ in range(tentativas):
        v = R.via_livre('GND', p, maxlen, PROIB + extra)
        if not v:
            return None
        cam = R.ligar('GND', p, v, camada, 0.25, margem=1.0, desenhar=False)
        if cam and sum(math.dist(a, c) for a, c in zip(cam, cam[1:])) <= maxlen:
            return v, cam
        extra.append((v[0] - 0.01, v[1] - 0.01, v[0] + 0.01, v[1] + 0.01))
    return None


def temp_pista(rede, pts, largura, camada):
    """pista só no Roteador (não na placa), para a procura seguinte a contar com ela"""
    n = R.b.GetNetsByName()[R._nome(rede)].GetNetCode()
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        w = largura / 2
        R.obst[camada].append(('s', (x1, y1, x2, y2, w), n, (min(x1, x2) - w, min(y1, y2) - w, max(x1, x2) + w, max(y1, y2) + w)))


GND_FEITO = set()


LIMS = {'R3': 4.0, 'R4': 4.0, 'R5': 4.0, 'C4': 5.0, 'R7': 3.0}


def tentar(ref, num, rede, alvo, lim=3.0):
    lim = LIMS.get(ref, lim)
    f = FP(ref)
    obs = obstaculos(ref)
    obs[2].extend(((x - r, y - r, x + r, y + r), -1, 'c', (x, y, r)) for x, y, r in RESERVA)
    cands = []
    n = int(lim / 0.1)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            for rot in (0, 90, 180, 270):
                x, y = alvo[0] + i * 0.1, alvo[1] + j * 0.1
                f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
                p = [q for q in f.Pads() if q.GetNumber() == num][0]
                d = dbox(bb(p), (alvo[0], alvo[1], alvo[0], alvo[1]))
                if d <= lim:
                    cands.append((d, x, y, rot))
    cands.sort()
    for d, x, y, rot in cands[:12000]:
        f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        if not livre(f, obs):
            continue
        for p in f.Pads():
            R._pad(p, B)
        cam = R.ligar(rede, alvo, pad(ref, num), B, 0.2, margem=2.5, desenhar=False)
        if cam and ref in GND_PAD:
            nB = len(R.obst[B])
            temp_pista(rede, cam, 0.2, B)
            g = procurar_gnd(pad(ref, GND_PAD[ref]), B)
            del R.obst[B][nB:]
            if not g:
                cam = None
        if cam:
            R.pista(rede, cam, 0.2, B)
            if ref in GND_PAD:
                v, gc = g
                R.via('GND', *v); R.pista('GND', gc, 0.25, B); GND_FEITO.add(ref)
                print(f'{ref}.{GND_PAD[ref]} GND: via em ({v[0]:.2f},{v[1]:.2f}), pista {sum(math.dist(a, c) for a, c in zip(gc, gc[1:])):.2f} mm')
            comp = sum(math.dist(a, c) for a, c in zip(cam, cam[1:]))
            print(f'{ref}: ({x:.2f},{y:.2f}) rot {rot}, pista de baixo {comp:.2f} mm')
            return True
        R.obst[B] = [o for o in R.obst[B] if not (o[0] == 'r' and o[1] in [(MM(q.GetBoundingBox().GetX()), MM(q.GetBoundingBox().GetY()),
                                                                             MM(q.GetBoundingBox().GetRight()), MM(q.GetBoundingBox().GetBottom())) for q in f.Pads()])]
    f.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
    print(f'{ref}: SEM LUGAR com pista')
    return False


POSTAS = set()
for ref, num, rede, alvo in PECAS:
    if alvo is None:                     # R7: o FB liga ao pad FB do R8
        alvo = pad('R8', '1')
    if tentar(ref, num, rede, alvo):
        POSTAS.add(ref)
if 'CZ' in REDES:
    POSTAS.add('C5')

# ---------------------------------------------------------------- GND de cada peça e +5V do R7
for ref, num, camada in (('C6', '2', B), ('R8', '2', B), ('R5', '2', B), ('C4', '2', B), ('R3', '2', B),
                         ('R4', '2', B), ('C5', '2', F)):
    if ref not in POSTAS or ref in GND_FEITO:
        continue
    p = pad(ref, num)
    feito = False
    for raio in (1.5, 2.5, 3.5):
        v = R.via_livre('GND', p, raio, PROIB)
        while v:
            cam = R.ligar('GND', p, v, camada, 0.25, margem=1.5, desenhar=False)
            if cam:
                R.via('GND', *v); R.pista('GND', cam, 0.25, camada)
                print(f'{ref}.{num} GND: via em ({v[0]:.2f},{v[1]:.2f}), pista {sum(math.dist(a, c) for a, c in zip(cam, cam[1:])):.2f} mm')
                feito = True
                break
            PROIB.append((v[0] - 0.01, v[1] - 0.01, v[0] + 0.01, v[1] + 0.01))
            v = R.via_livre('GND', p, raio, PROIB)
        if feito:
            break
    if not feito:
        print(f'{ref}.{num} GND: sem via')

if 'R7' not in POSTAS:
    pcbnew.SaveBoard(sys.argv[2], b); print('gravado', sys.argv[2]); sys.exit()
p = pad('R7', '1')
sw = [(MM(q.GetPosition().x), MM(q.GetPosition().y)) for fp in b.GetFootprints() for q in fp.Pads()
      if str(q.GetNetname()).split('/')[-1] in ('SW1', 'SW2')]
feito = False
for raio in (1.5, 2.5, 3.5):
    v = R.via_livre('+5V', p, raio, PROIB, plano=(pcbnew.In2_Cu, '+5V'), longe_de=sw, d_longe=4.0)
    while v and not feito:
        cam = R.ligar('+5V', p, v, B, 0.25, margem=1.5, desenhar=False)
        if cam:
            R.via('+5V', *v); R.pista('+5V', cam, 0.25, B)
            dsw = min(math.dist(v, s) for s in sw)
            print(f'R7.1 +5V: via em ({v[0]:.2f},{v[1]:.2f}) no plano +5V do In2, a {dsw:.1f} mm do pad SW mais perto')
            feito = True
        else:
            PROIB.append((v[0] - 0.01, v[1] - 0.01, v[0] + 0.01, v[1] + 0.01))
            v = R.via_livre('+5V', p, raio, PROIB, plano=(pcbnew.In2_Cu, '+5V'), longe_de=sw, d_longe=4.0)
    if feito:
        break
if not feito:
    print('R7.1 +5V: sem via')
pcbnew.SaveBoard(sys.argv[2], b)
print('gravado', sys.argv[2])
