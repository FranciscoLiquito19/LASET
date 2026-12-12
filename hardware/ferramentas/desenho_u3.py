"""desenho_u3.py entrada saida : DESENHO À MÃO do interior do U3 (estudo; não é para a placa real).

Parte da saída do estudo_u1.py. Ordem (decidida com o avaliador, 12/12/2026):
  1. caminho fixo das PWM1-3 pelo meio do U3 e da PWM_FALHA por fora (coordenadas explícitas);
  2. reserva dos lugares das vias dos sinais do U3 que têm peça do outro lado (cristais, I2C1_PWR,
     ETH, BOOT0...): passam a ser obstáculos para tudo o que vem a seguir;
  3. peças que mudam: C35, C27, C72, R74, R91, C32, FB1 (lista do avaliador);
  4. vias de alimentação do U3 (fila de cima fixas; as outras procuradas, sem tocar nas reservas).
"""
import math
import sys
import pcbnew
from rotear import Roteador
import lugares_vias as LV

mm, MM = pcbnew.FromMM, pcbnew.ToMM
src = open('colocar_b.py', encoding='utf-8').read().split('for arg in sys.argv[3:]:')[0]
exec(src)            # b, livre(), obstaculos(), bb(), dbox(), PROIBIDO
FP = b.FindFootprintByReference
F, B = pcbnew.F_Cu, pcbnew.B_Cu
In1, In2 = pcbnew.In1_Cu, pcbnew.In2_Cu
PROIBIDO[:] = [z for z in PROIBIDO if z != (127.0, 128.0, 141.0, 142.0)]
W_PWM = 0.2
MUDA = []                                  # (peça, de, para)
RES = []                                   # reservas (x, y)


def pad(ref, n):
    p = [q for q in FP(ref).Pads() if q.GetNumber() == str(n)][0]
    return MM(p.GetPosition().x), MM(p.GetPosition().y)


def comp(c):
    return sum(math.dist(a, z) for a, z in zip(c, c[1:]))


def novo_R():
    r = Roteador(b, folga=0.15)
    for x, y in RES:
        r.vias.append((x, y, 0.3, -1))
        for L in (F, B):
            r.obst[L].append(('c', (x, y, 0.3), -1, (x - .3, y - .3, x + .3, y + .3)))
    return r


def onde(ref):
    f = FP(ref)
    return f'{"B" if f.IsFlipped() else "F"} ({MM(f.GetPosition().x):.2f}; {MM(f.GetPosition().y):.2f}) r{f.GetOrientationDegrees():.0f}'


R = novo_R()
# ---------------------------------------------------------------- 0. vias da fila de cima (fixas)
A, BF, IN = 128.55, 129.35, 128.125
px = lambda n: 140.0 - 0.5 * (n - 26)
VIAS_CIMA = [('+3V3', 50, 127.95, BF), ('GND', 49, 128.5, A), ('VCAP', 48, 129.05, BF), ('PWM_FALHA', 46, 130.0, A),
             ('PWM3', 44, 131.0, A), ('PWM2', 42, 131.95, BF), ('PG_5V', 41, 132.5, A), ('PWM1', 40, 133.05, BF),
             ('ETH_TX_EN', 30, 138.0, A), ('+3V3', 28, 139.0, A), ('GND', 27, 139.55, BF)]
VIA = {}
TAB_VIAS = []
for rede, n, x, y in VIAS_CIMA:
    if rede != 'PG_5V':
        R.via(rede, x, y)
        R.pista(rede, [(px(n), IN), (x, y)] if y == A else [(px(n), IN), (x, A), (x, y)], 0.15, F)
    VIA[n] = (x, y)
    TAB_VIAS.append((f'U3.{n}', rede, x, y, 'fila de cima'))

# ---------------------------------------------------------------- 1. peças que saem do caminho
for ref in ('C35', 'C27', 'C72', 'R74', 'R91', 'C32', 'FB1'):
    MUDA.append([ref, onde(ref), None])
    FP(ref).SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
R = novo_R()

# ---------------------------------------------------------------- 1. caminho fixo das PWM e da PWM_FALHA (B.Cu)
CAM = {
    'PWM1': [(133.05, 129.35), (134.6, 129.35), (137.1, 131.85), (137.1, 134.0), (136.72, 134.38), (136.72, 141.35),
             (138.0, 142.63), (138.0, 144.97), (140.3, 144.97), (141.42, 146.09), (143.27, 146.09)],
    'PWM2': [(131.95, 129.35), (131.95, 129.9), (133.65, 131.6), (133.65, 135.6), (134.415, 136.365), (134.415, 139.8),
             (137.62, 143.005), (137.62, 145.35), (140.1, 145.35), (142.12, 147.37), (143.27, 147.37)],
    'PWM3': [(131.0, 128.55), (131.0, 130.3), (133.29, 132.59), (133.29, 136.0), (134.055, 136.765), (134.055, 140.1),
             (137.24, 143.285), (137.24, 145.73), (139.9, 145.73), (142.8, 148.63), (143.22, 148.63)],
    'PWM_FALHA': [(130.0, 128.55), (130.0, 130.0), (124.9, 130.0), (124.9, 146.27), (139.9, 146.27), (142.6, 148.97),
                  (142.6, 149.91), (143.27, 149.91)],
}
U14 = {'PWM1': 3, 'PWM2': 4, 'PWM3': 5, 'PWM_FALHA': 6}
for rede, pts in CAM.items():
    R.pista(rede, pts, W_PWM, B)
    v = pts[-1]
    R.via(rede, *v)
    q = [q for q in FP('U14').Pads() if q.GetNumber() == str(U14[rede])][0]
    R.pista(rede, [v, (MM(q.GetPosition().x), v[1])], W_PWM, F)
R = novo_R()

# ---------------------------------------------------------------- 2. reserva das vias dos sinais (lugares_vias)
obst = LV.obstaculos(b)
u3 = FP('U3')
zona = u3.GetCourtyard(pcbnew.F_CrtYd).BBox(); zona.Inflate(mm(1.0))
cx, cy = MM(u3.GetPosition().x), MM(u3.GetPosition().y)
SINAIS = []
for p in u3.Pads():
    n = p.GetNetname()
    if not n or n.startswith('unconnected') or n.split('/')[-1] in ('GND', '+3V3', '+5V', 'VDDA', 'VCAP'):
        continue
    perto = [q for fp in b.GetFootprints() if fp.GetReference() != 'U3' for q in fp.Pads()
             if q.GetNetname() == n and q.IsOnLayer(B) and not q.IsOnLayer(F) and zona.Contains(q.GetPosition())]
    if not perto:
        continue
    x, y = MM(p.GetPosition().x), MM(p.GetPosition().y)
    if any(t == 'c' and m == n and math.hypot(d[0] - x, d[1] - y) <= LV.JA_TEM for t, d, m in obst):
        continue
    dx, dy = cx - x, cy - y
    ix, iy = (x + math.copysign(0.75, dx), y) if abs(dx) > abs(dy) else (x, y + math.copysign(0.75, dy))
    melhor = None
    k = int(LV.ALCANCE / LV.PASSO)
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            vx, vy = ix + i * LV.PASSO, iy + j * LV.PASSO
            d = math.hypot(vx - ix, vy - iy)
            if d < 0.45 or d > LV.ALCANCE or (melhor and d >= melhor[0]):
                continue
            if LV.livre(vx, vy, n, obst) and all(math.hypot(vx - a, vy - c) >= 0.8 for a, c in RES):
                melhor = (d, vx, vy)
    if melhor:
        RES.append((melhor[1], melhor[2]))
        obst.append(('c', (melhor[1], melhor[2], 0.3), '__reserva__'))
        SINAIS.append((f'U3.{p.GetNumber()}', n.split('/')[-1], melhor[1], melhor[2], melhor[0]))
    else:
        SINAIS.append((f'U3.{p.GetNumber()}', n.split('/')[-1], None, None, None))
R = novo_R()

# ---------------------------------------------------------------- 3. peças que mudam
FORA_PEQ = []


def por(ref, ligs, ancora, lim=3.0, lado=B, rots=(0, 90, 180, 270), maxlig=2.5):
    """lugar livre perto da âncora; cada (pad, rede, alvo) liga ao alvo por pista na camada da peça,
    ou (alvo None, rede GND/+3V3) a uma via própria para o plano a <= 1 mm."""
    global R
    f = FP(ref)
    if (lado == B) != f.IsFlipped():
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    obs = obstaculos(ref)
    obs[2].extend(((x - .3, y - .3, x + .3, y + .3), -1, 'c', (x, y, .3)) for x, y in RES)
    cands = []
    k = int(lim / 0.1)
    for i in range(-k, k + 1):
        for j in range(-k, k + 1):
            d = math.hypot(i * .1, j * .1)
            if d <= lim:
                for rot in rots:
                    cands.append((d, ancora[0] + i * .1, ancora[1] + j * .1, rot))
    cands.sort()
    for d, x, y, rot in cands:
        f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        if lado == B and not livre(f, obs):
            continue
        if lado == F and not livre_f(f):
            continue
        n0 = {L: len(R.obst[L]) for L in (F, B)}
        for q in f.Pads():
            R._pad(q, lado)
        cams, novas, ok = [], [], True
        for num, rede, alvo in ligs:
            p0 = pad(ref, num)
            c = R.ligar(rede, p0, alvo, lado, 0.25, margem=1.0, desenhar=False) if alvo else None
            if c and comp(c) > maxlig:
                c = None
            if not c and alvo is None and rede in ('GND', '+3V3'):
                pl = (In1, 'GND') if rede == 'GND' else (In2, '+3V3')
                v = R.via_livre(rede, p0, 1.0, FORA_PEQ, plano=pl)
                if v and all(math.dist(v, w) >= 0.8 for w in novas):
                    c = R.ligar(rede, p0, v, lado, 0.25, margem=0.6, desenhar=False)
                    if c:
                        novas.append(v)
                        nc = b.GetNetsByName()[R._nome(rede)].GetNetCode()
                        R.vias.append((v[0], v[1], .3, nc))
                        for L in (F, B):
                            R.obst[L].append(('c', (v[0], v[1], .3), nc, (v[0] - .3, v[1] - .3, v[0] + .3, v[1] + .3)))
            if not c and alvo is None and rede not in ('GND', '+3V3'):
                c = [p0]                                    # sinal sem destino ainda: só o lugar
            if not c:
                ok = False; break
            cams.append((rede, c))
            if len(c) > 1:
                nc = b.GetNetsByName()[R._nome(rede)].GetNetCode()
                for (x1, y1), (x2, y2) in zip(c, c[1:]):
                    R.obst[lado].append(('s', (x1, y1, x2, y2, .125), nc, (min(x1, x2) - .13, min(y1, y2) - .13, max(x1, x2) + .13, max(y1, y2) + .13)))
        for L in (F, B):
            del R.obst[L][n0[L]:]
        R.vias = [v for v in R.vias if (v[0], v[1]) not in novas]
        if ok:
            for rede, c in cams:
                if len(c) > 1:
                    R.pista(rede, c, 0.25, lado)
                if c[-1] in novas:
                    R.via(rede, *c[-1])
            R = novo_R()
            return True
    f.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
    return False


def livre_f(f):
    """peça em F.Cu: pátio sem tocar noutros pátios de F, pads a >= 0,2 de cobre de F de outras redes."""
    c = f.GetCourtyard(pcbnew.F_CrtYd).BBox()
    cb = (MM(c.GetX()), MM(c.GetY()), MM(c.GetRight()), MM(c.GetBottom()))
    for g in b.GetFootprints():
        if g.GetReference() == f.GetReference() or g.IsFlipped():
            continue
        o = g.GetCourtyard(pcbnew.F_CrtYd).BBox()
        ob = (MM(o.GetX()), MM(o.GetY()), MM(o.GetRight()), MM(o.GetBottom()))
        if cb[0] < ob[2] + .05 and ob[0] < cb[2] + .05 and cb[1] < ob[3] + .05 and ob[1] < cb[3] + .05:
            return False
    if any(cb[0] < z[2] and z[0] < cb[2] and cb[1] < z[3] and z[1] < cb[3] for z in PROIBIDO):
        return False
    for q in f.Pads():
        r = q.GetBoundingBox(); x0, y0 = MM(r.GetCenter().x), MM(r.GetCenter().y)
        if R.folga_ponto(x0, y0, F, q.GetNetCode(), max(MM(r.GetWidth()), MM(r.GetHeight())) / 2) < 0.2:
            return False
    return True


PECAS = [  # (peça, ligações, âncora, lado, rotações)
    ('C35', [('1', 'VCAP', None), ('2', 'GND', None)], (139.4, 143.25), B, (90, 270)),
    ('C27', [('1', '+3V3', None), ('2', 'GND', None)], (140.6, 144.5), F, (0, 90, 180, 270)),
    ('C32', [('1', 'VDDA', None), ('2', 'GND', None)], (138.3, 130.6), B, (0, 90, 180, 270)),
    ('FB1', [('2', 'VDDA', None), ('1', '+3V3', None)], (138.0, 131.0), B, (0, 90, 180, 270)),
    ('C72', [('1', '+3V3', None), ('2', 'GND', None)], (134.9, 143.6), B, (0, 90, 180, 270)),
    ('R91', [('1', 'PWM1', (143.27, 146.09)), ('2', 'GND', None)], (141.6, 145.2), F, (0, 90, 180, 270)),
    ('R74', [('1', 'I2C2_PWR', None), ('2', 'I2C2_G', None)], (141.68, 146.07), B, (0, 90, 180, 270)),
]
for ref, ligs, anc, lado, rots in PECAS:
    ok = por(ref, ligs, anc, lim=4.0, lado=lado, rots=rots)
    for m in MUDA:
        if m[0] == ref:
            m[2] = onde(ref) if ok else 'SEM LUGAR'

# ---------------------------------------------------------------- 4. vias de alimentação dos outros lados
LADOS = {6: ('+3V3', (In2, '+3V3')), 10: ('GND', (In1, 'GND')), 11: ('+3V3', (In2, '+3V3')),
         19: ('GND', (In1, 'GND')), 20: ('GND', (In1, 'GND')), 22: ('VDDA', None), 21: ('VDDA', None),
         98: ('VCAP', None), 99: ('GND', (In1, 'GND')), 100: ('+3V3', (In2, '+3V3')),
         73: ('+3V3', (In2, '+3V3')), 74: ('GND', (In1, 'GND')), 75: ('+3V3', (In2, '+3V3'))}
FORA = [(0, 0, 200, 128.3), (0, 141.7, 200, 200), (0, 0, 127.3, 200), (140.7, 0, 200, 200)]
JUNTOS = {20: 19, 21: 22}
FALTA = []
for n, (rede, plano) in LADOS.items():
    q = [q for q in u3.Pads() if q.GetNumber() == str(n)][0]
    r = q.GetBoundingBox()
    x1, y1, x2, y2 = MM(r.GetX()), MM(r.GetY()), MM(r.GetRight()), MM(r.GetBottom())
    if x1 > 140:   ponta, dentro = (x1, (y1 + y2) / 2), (-1, 0)
    elif x2 < 128: ponta, dentro = (x2, (y1 + y2) / 2), (1, 0)
    else:          ponta, dentro = ((x1 + x2) / 2, y1), (0, -1)
    feito = False
    if n in JUNTOS and JUNTOS[n] in VIA:
        v = VIA[JUNTOS[n]]
        c = R.ligar(rede, ponta, v, F, 0.15, margem=0.8, desenhar=False)
        if c:
            R.pista(rede, c, 0.15, F); VIA[n] = v; feito = True
            TAB_VIAS.append((f'U3.{n}', rede, v[0], v[1], f'partilha a via do U3.{JUNTOS[n]}'))
    perto = (ponta[0] + 0.55 * dentro[0], ponta[1] + 0.55 * dentro[1])
    proib = list(FORA)
    for _ in range(40):
        if feito:
            break
        v = R.via_livre(rede, perto, 2.0, proib, plano=plano)
        if not v:
            break
        c = R.ligar(rede, ponta, v, F, 0.15, margem=0.8, desenhar=False)
        if c and comp(c) <= 2.5:
            R.via(rede, *v); R.pista(rede, c, 0.15, F); VIA[n] = v; feito = True
            TAB_VIAS.append((f'U3.{n}', rede, v[0], v[1], f'pista {comp(c):.2f} mm'))
        else:
            proib.append((v[0] - .01, v[1] - .01, v[0] + .01, v[1] + .01))
    if not feito:
        for m, w in sorted(VIA.items(), key=lambda kv: math.dist(kv[1], ponta)):
            if LADOS.get(m, ('',))[0] == rede and math.dist(w, ponta) < 3.0:
                c = R.ligar(rede, ponta, w, F, 0.15, margem=0.8, desenhar=False)
                if c and comp(c) <= 2.5:
                    R.pista(rede, c, 0.15, F); VIA[n] = w; feito = True
                    TAB_VIAS.append((f'U3.{n}', rede, w[0], w[1], f'partilha a via do U3.{m}'))
                    break
    if not feito:
        FALTA.append(n); TABELA = TAB_VIAS.append((f'U3.{n}', rede, None, None, 'SEM LUGAR'))
    R = novo_R()

# ---------------------------------------------------------------- resumo
print('RESERVAS (vias dos sinais, postas antes de tudo):')
for s in SINAIS:
    print(f'  {s[0]:7s} {s[1]:12s} ' + (f'({s[2]:.2f}; {s[3]:.2f}) a {s[4]:.2f} mm' if s[2] is not None else 'SEM LUGAR'))
print('PEÇAS QUE MUDAM:')
for m in MUDA:
    print(f'  {m[0]:5s} {m[1]}  ->  {m[2]}')
print('VIAS DO U3:')
for t in TAB_VIAS:
    print(f'  {t[0]:7s} {t[1]:10s} ' + (f'({t[2]:.2f}; {t[3]:.2f})' if t[2] is not None else '   -   ') + f'  {t[4]}')
print('alimentação sem via:', FALTA or 'nenhuma')
for rede, pts in CAM.items():
    print(f'{rede}: {comp(pts):.1f} mm em B.Cu')
pcbnew.SaveBoard(sys.argv[2], b)
print('gravado', sys.argv[2])
