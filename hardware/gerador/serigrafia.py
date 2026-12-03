"""Arruma a serigrafia dos dois lados (F.SilkS e B.SilkS): referências, nomes dos conectores e pino 1.

Uso:  python3 serigrafia.py      (no fim, depois do encaminhamento)
"""
import os
import sys

import numpy as np
import pcbnew

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcb import PCB, OX, OY, W, H  # noqa: E402

ALTURA = 0.8          # mm (mínimo do .kicad_pro)
ESPESSURA = 0.12
FOLGA = 0.18          # mm entre a serigrafia e os pads
MARGEM_BORDO = 1.30   # evita avisos silk_edge_clearance

NOMES = {
    'J1': 'VIN 5-60V', 'J2': 'SWD', 'J3': 'ETH', 'J4': 'CAN1', 'J5': 'CAN2', 'J6': 'RS485',
    'J7': 'RS232', 'J8': 'I2C1', 'J9': 'I2C2', 'J10': 'GPS', 'J11': 'PWM',
}
GRANDES = ('U', 'J', 'L1', 'Y')


def mm(v):
    return pcbnew.FromMM(float(v))


def caixa(bb, m=0.0):
    return (pcbnew.ToMM(bb.GetX()) - m, pcbnew.ToMM(bb.GetY()) - m,
            pcbnew.ToMM(bb.GetRight()) + m, pcbnew.ToMM(bb.GetBottom()) + m)


class Ocupacao:
    def __init__(self):
        self.r = np.zeros((0, 4))

    def add(self, c):
        self.r = np.vstack([self.r, c])

    def livre(self, c):
        if not len(self.r):
            return True
        r = self.r
        return not np.any((r[:, 0] < c[2]) & (r[:, 2] > c[0]) & (r[:, 1] < c[3]) & (r[:, 3] > c[1]))


def obstaculos(b, lado_b=False):
    o = Ocupacao()
    lc = pcbnew.B_Cu if lado_b else pcbnew.F_Cu
    lm = pcbnew.B_Mask if lado_b else pcbnew.F_Mask
    ls = pcbnew.B_SilkS if lado_b else pcbnew.F_SilkS
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.IsOnLayer(lc) or p.IsOnLayer(lm):
                o.add(caixa(p.GetBoundingBox(), FOLGA))
        for g in f.GraphicalItems():
            if g.GetLayer() == ls:
                if not hasattr(g, 'IsVisible') or g.IsVisible():
                    o.add(caixa(g.GetBoundingBox(), 0.1))
    return o


def dentro(c):
    x0, y0 = OX + MARGEM_BORDO, OY + MARGEM_BORDO
    x1, y1 = OX + W - MARGEM_BORDO, OY + H - MARGEM_BORDO
    return c[0] >= x0 and c[1] >= y0 and c[2] <= x1 and c[3] <= y1


def candidatos(f, larg, alt, grande, lado_b=False):
    cy = pcbnew.B_CrtYd if lado_b else pcbnew.F_CrtYd
    f.BuildCourtyardCaches()
    crt = f.GetCourtyard(cy)
    bb = crt.BBox() if crt.OutlineCount() else f.GetBoundingBox(False, False)
    x0, y0, x1, y1 = caixa(bb)
    cx, cy_ = (x0 + x1) / 2, (y0 + y1) / 2
    out = []
    if grande:
        out += [(cx, cy_, 0), (cx, cy_, 90)]
    g = 0.18
    for ang in (0, 90):
        tw, th = (larg, alt) if ang == 0 else (alt, larg)
        for s in np.linspace(-1, 1, 7):
            out.append((cx + s * (x1 - x0) / 2, y0 - g - th / 2, ang))
            out.append((cx + s * (x1 - x0) / 2, y1 + g + th / 2, ang))
            out.append((x0 - g - tw / 2, cy_ + s * (y1 - y0) / 2, ang))
            out.append((x1 + g + tw / 2, cy_ + s * (y1 - y0) / 2, ang))
        for d in (0.6, 1.2):
            out.append((cx, y0 - g - th / 2 - d, ang))
            out.append((cx, y1 + g + th / 2 + d, ang))
            out.append((x0 - g - tw / 2 - d, cy_, ang))
            out.append((x1 + g + tw / 2 + d, cy_, ang))
    out.sort(key=lambda c: (c[0] - cx) ** 2 + (c[1] - cy_) ** 2 + (0 if c[2] == 0 else 0.05))
    return out


def colocar(texto, cands, ocup):
    for x, y, ang in cands:
        texto.SetTextAngle(pcbnew.EDA_ANGLE(ang, pcbnew.DEGREES_T))
        texto.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        c = caixa(texto.GetBoundingBox(), 0.06)
        if dentro(c) and ocup.livre(c):
            ocup.add(c)
            return True
    return False


def limpar_serigrafia_bordo(b):
    """Move linhas gráficas de serigrafia demasiado perto do bordo (< 1,25 mm) para Fab."""
    x0, y0 = OX + 1.25, OY + 1.25
    x1, y1 = OX + W - 1.25, OY + H - 1.25
    for f in b.GetFootprints():
        for g in f.GraphicalItems():
            if g.GetLayer() in (pcbnew.F_SilkS, pcbnew.B_SilkS):
                bb = g.GetBoundingBox()
                gx0, gy0 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())
                gx1, gy1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
                if gx0 < x0 or gy0 < y0 or gx1 > x1 or gy1 > y1:
                    if hasattr(g, 'SetLayer'):
                        g.SetLayer(pcbnew.F_Fab if g.GetLayer() == pcbnew.F_SilkS else pcbnew.B_Fab)


def main():
    b = pcbnew.LoadBoard(PCB)
    limpar_serigrafia_bordo(b)
    ocup_f = obstaculos(b, lado_b=False)
    ocup_b = obstaculos(b, lado_b=True)
    fps = sorted(b.GetFootprints(), key=lambda f: (not f.GetReference().startswith(GRANDES),
                                                   -f.GetBoundingBox(False, False).GetArea()))
    for f in fps:
        f.Reference().SetVisible(False)
        f.Value().SetVisible(False)

    # Nomes dos conectores e marca de pino 1 em F.SilkS
    for f in fps:
        ref = f.GetReference()
        if ref not in NOMES:
            continue
        t = pcbnew.PCB_TEXT(b)
        t.SetText(NOMES[ref])
        t.SetLayer(pcbnew.F_SilkS)
        t.SetTextSize(pcbnew.VECTOR2I(mm(0.9), mm(0.9)))
        t.SetTextThickness(mm(0.14))
        larg = pcbnew.ToMM(t.GetBoundingBox().GetWidth()) or len(NOMES[ref]) * 0.8
        if colocar(t, candidatos(f, larg, 0.9, False, False), ocup_f):
            b.Add(t)
        for p in f.Pads():
            if p.GetNumber() == '1':
                px, py = pcbnew.ToMM(p.GetPosition().x), pcbnew.ToMM(p.GetPosition().y)
                t1 = pcbnew.PCB_TEXT(b)
                t1.SetText('1')
                t1.SetLayer(pcbnew.F_SilkS)
                t1.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
                t1.SetTextThickness(mm(0.12))
                c1 = [(px + dx, py + dy, 0) for dx, dy in ((0, -1.6), (0, 1.6), (-1.6, 0), (1.6, 0), (-1.4, -1.4), (1.4, 1.4))]
                if colocar(t1, c1, ocup_f):
                    b.Add(t1)
                break

    vis_f, vis_b, esc = 0, 0, []
    for f in fps:
        ref = f.GetReference()
        if ref.startswith(('H', 'FID')):
            continue
        lado_b = f.GetLayer() == pcbnew.B_Cu
        ocup = ocup_b if lado_b else ocup_f
        r = f.Reference()
        r.SetVisible(True)
        r.SetLayer(pcbnew.B_SilkS if lado_b else pcbnew.F_SilkS)
        r.SetTextSize(pcbnew.VECTOR2I(mm(ALTURA), mm(ALTURA)))
        r.SetTextThickness(mm(ESPESSURA))
        r.SetKeepUpright(True)
        if lado_b:
            r.SetMirrored(True)
        larg = max(len(ref) * ALTURA * 0.7, 1.2)
        if colocar(r, candidatos(f, larg, ALTURA, ref.startswith(GRANDES), lado_b), ocup):
            if lado_b:
                vis_b += 1
            else:
                vis_f += 1
        else:
            r.SetVisible(False)
            esc.append(ref)

    pcbnew.SaveBoard(PCB, b)
    print(f'serigrafia: {vis_f} em F.SilkS, {vis_b} em B.SilkS, {len(esc)} escondidas')


if __name__ == '__main__':
    main()
