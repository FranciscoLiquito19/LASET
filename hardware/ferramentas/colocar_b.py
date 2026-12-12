"""colocar_b.py placa saida REF:pad:x,y[:lim] ...
Procura, em baixo, o lugar livre mais perto do alvo para o pad indicado de cada peça (pela
ordem dada) e grava. Livre = courtyard sem tocar noutras (folga 0,05), pads a >= 0,2 de pads,
vias e pistas de outras redes, fora da faixa/corpo do U3, das barreiras e do bordo."""
import math
import sys
import pcbnew

mm, MM = pcbnew.FromMM, pcbnew.ToMM
b = pcbnew.LoadBoard(sys.argv[1])
PROIBIDO = [(127.0, 128.0, 141.0, 142.0),                        # faixa + corpo do U3
            (151.0, 99.4, 169.0, 121.0),                         # por baixo do corpo do RJ45
            (109.8, 146.4, 123.2, 153.7), (126.3, 146.4, 139.7, 153.7),
            (145.9, 126.3, 153.2, 139.7), (145.9, 142.5, 153.2, 153.5),
            (153.3, 126.3, 169.7, 140.2), (138.7, 120.3, 142.3, 123.9)]   # domínio 485, zona +5V de baixo


def caixa_cy(f):
    c = f.GetCourtyard(pcbnew.B_CrtYd if f.IsFlipped() else pcbnew.F_CrtYd)
    bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False)
    return (MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))


def bb(o):
    r = o.GetBoundingBox()
    return (MM(r.GetX()), MM(r.GetY()), MM(r.GetRight()), MM(r.GetBottom()))


def dbox(a, c):
    return math.hypot(max(c[0] - a[2], a[0] - c[2], 0), max(c[1] - a[3], a[1] - c[3], 0))


def obstaculos(excluir):
    cys, pads, cobre = [], [], []
    for f in b.GetFootprints():
        if f.GetReference() == excluir:
            continue
        if f.IsFlipped():
            cys.append(caixa_cy(f))
        for p in f.Pads():
            if p.IsOnLayer(pcbnew.B_Cu):
                pads.append((bb(p), p.GetNetCode()))
    for t in b.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            x, y, r = MM(t.GetPosition().x), MM(t.GetPosition().y), MM(t.GetWidth(pcbnew.F_Cu)) / 2
            cobre.append(((x - r, y - r, x + r, y + r), t.GetNetCode(), 'c', (x, y, r)))
        elif t.GetLayer() == pcbnew.B_Cu:
            cobre.append((bb(t), t.GetNetCode(), 's', (MM(t.GetStart().x), MM(t.GetStart().y),
                                                       MM(t.GetEnd().x), MM(t.GetEnd().y), MM(t.GetWidth()) / 2)))
    return cys, pads, cobre


def dseg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def livre(f, obs):
    cys, pads, cobre = obs
    c = caixa_cy(f)
    if c[0] < 100.5 or c[1] < 100.5 or c[2] > 169.5 or c[3] > 169.5:
        return False
    if any(c[0] < o[2] + 0.05 and o[0] < c[2] + 0.05 and c[1] < o[3] + 0.05 and o[1] < c[3] + 0.05 for o in cys):
        return False
    if any(c[0] < z[2] and z[0] < c[2] and c[1] < z[3] and z[1] < c[3] for z in PROIBIDO):
        return False
    for p in f.Pads():
        pb = bb(p); n = p.GetNetCode()
        if any(dbox(pb, o) < 0.2 for o, m in pads):
            return False
        for o, m, tipo, g in cobre:
            if dbox(pb, o) > 0.6:
                continue
            if tipo == 'c':
                d = dbox(pb, (g[0], g[1], g[0], g[1])) - g[2]
                if d < (0.2 if m != n else 0.1):           # nem a mesma rede: nada de via meio no pad
                    return False
            elif m != n:
                cx, cy = (pb[0] + pb[2]) / 2, (pb[1] + pb[3]) / 2
                if dseg(cx, cy, *g[:4]) - g[4] - max(pb[2] - pb[0], pb[3] - pb[1]) / 2 < 0.2:
                    return False
    return True


for arg in sys.argv[3:]:
    f0 = b.FindFootprintByReference(arg.split(':')[0]); f0.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
for arg in sys.argv[3:]:
    ref, num, alvo, *lim = arg.split(':')
    ax, ay = map(float, alvo.split(','))
    lim = float(lim[0]) if lim else 3.0
    f = b.FindFootprintByReference(ref)
    if not f.IsFlipped():
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    obs = obstaculos(ref)
    melhor = None
    passo, n = 0.05, int(lim / 0.05)
    for i in range(-n, n + 1):
        for j in range(-n, n + 1):
            for rot in (0, 90, 180, 270):
                f.SetOrientationDegrees(rot)
                f.SetPosition(pcbnew.VECTOR2I(mm(ax + i * passo), mm(ay + j * passo)))
                p = [q for q in f.Pads() if q.GetNumber() == num][0]
                d = dbox(bb(p), (ax, ay, ax, ay))
                if d > lim or (melhor and d >= melhor[0]):
                    continue
                if livre(f, obs):
                    melhor = (d, rot, ax + i * passo, ay + j * passo)
    if melhor:
        d, rot, x, y = melhor
        f.SetOrientationDegrees(rot); f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        print(f"{ref}: ({x:.2f},{y:.2f}) rot {rot}  pad {num} a {d:.2f} mm do alvo")
    else:
        f.SetPosition(pcbnew.VECTOR2I(mm(60), mm(60)))
        print(f"{ref}: SEM LUGAR a <= {lim} mm de ({ax},{ay})")
pcbnew.SaveBoard(sys.argv[2], b)
