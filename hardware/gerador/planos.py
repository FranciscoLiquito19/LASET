"""Vias de ligação aos planos (fanout) antes do encaminhamento automático.

Uso:  python3 planos.py        (depois de pcb.py)

O Freerouting só liga um pad SMD a um plano interior se houver uma via; não as cria
sozinho. Aqui, cada pad das redes de plano (GND em In1, +3V3 em In2 e as massas de cada
lado isolado, que têm plano em In1 e In2) recebe uma via a 0,4-1,6 mm do bordo do pad,
no primeiro sítio livre (afastamento a todo o cobre de outras redes nas duas faces, aos
furos, ao bordo e às áreas proibidas), e uma pista curta até ela. Os pads grandes do
andar de potência (fontes dos MOSFET, condensadores de entrada e saída, díodos) recebem
várias vias, porque é por elas que a corrente volta pelo plano de massa.
As vias e as pistas ficam bloqueadas, para o Freerouting as manter.
"""
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)
from shapely.geometry import LineString, Point, Polygon, box
from shapely.strtree import STRtree

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import pcb as P  # noqa: E402

VIA_D, VIA_F = 0.5, 0.25
AFAST = 0.18                 # afastamento ao cobre de outras redes (mm), classe de 0,15 mm
AFAST_MEIO = 0.23            # junto às classes de 0,2 mm (BUS: CAN e RS485; P5V: +5V e SW3)
AFAST_HV = 0.5               # junto a cobre das redes HV (VIN, SW1, SW2, LA)


def afast(rede):
    rede = rede or ''
    c = P.curto(rede)
    if c in ('VIN', 'SW1', 'SW2', 'LA') or c.startswith('VIN_'):
        return AFAST_HV
    if c in ('+5V', 'SW3') or rede.startswith('/CAN FD/CAN') or c.startswith('RS485_'):
        return AFAST_MEIO
    return AFAST
PLANOS = {'GND', '+3V3', '/CAN FD/GND_CAN1', '/CAN FD/GND_CAN2', '/RS485 e RS232/GND_485',
          '/PWM isolado/GND_PWM'}
# pads com corrente alta: n.º de vias pedido por referência (os restantes levam 1)
MUITAS = {'Q2': 3, 'Q4': 3, 'C1': 3, 'C2': 3, 'C108': 2, 'C11': 3, 'C109': 3, 'C110': 2, 'C111': 2,
          'C12': 2, 'C13': 2, 'C14': 2, 'C3': 3, 'D1': 3, 'J1': 3, 'U1': 2, 'C7': 2, 'C15': 2, 'C16': 2,
          'U2': 2}


def mm(v):
    return pcbnew.ToMM(v)


def loc(p):
    return mm(p.x) - P.OX, mm(p.y) - P.OY


def lado(pad):
    """Camada de cobre de um pad SMD (GetLayer() dá F.Cu também nas peças viradas)."""
    return pcbnew.B_Cu if pad.IsOnLayer(pcbnew.B_Cu) and not pad.IsOnLayer(pcbnew.F_Cu) else pcbnew.F_Cu


def forma_pad(pad):
    bb = pad.GetBoundingBox()
    return box(mm(bb.GetX()) - P.OX, mm(bb.GetY()) - P.OY, mm(bb.GetRight()) - P.OX, mm(bb.GetBottom()) - P.OY)


def main():
    b = pcbnew.LoadBoard(P.PCB)
    # obstáculos por camada exterior: (forma, rede); as vias atravessam as duas faces
    obst = []
    furos = []
    for fp in b.GetFootprints():
        for pad in fp.Pads():
            g = forma_pad(pad)
            if pad.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                x, y = loc(pad.GetPosition())
                r = max(mm(pad.GetDrillSize().x), mm(pad.GetSize().x)) / 2
                furos.append((Point(x, y).buffer(r), pad.GetNetname() if pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else None))
                continue
            obst.append((g, pad.GetNetname(), lado(pad)))
    proib = []
    for z in b.Zones():
        if z.GetIsRuleArea() and z.GetDoNotAllowVias():
            o = z.Outline().Outline(0)
            proib.append(Polygon([(mm(o.CPoint(i).x) - P.OX, mm(o.CPoint(i).y) - P.OY) for i in range(o.PointCount())]))
    placa = box(0.5, 0.5, P.W - 0.5, P.H - 0.5)

    vias_novas = []           # (Point, rede)
    pistas_novas = []         # (LineString, rede, camada, largura)
    # pistas e vias que já estão na placa (pré-encaminhamento do andar de potência)
    for t in b.GetTracks():
        a = loc(t.GetStart())
        if t.Type() == pcbnew.PCB_VIA_T:
            vias_novas.append((Point(*a), t.GetNetname()))
        else:
            c = loc(t.GetEnd())
            pistas_novas.append((LineString([a, c]), t.GetNetname(), t.GetLayer(), mm(t.GetWidth())))
    n_antes = (len(vias_novas), len(pistas_novas))
    arvore = STRtree([o[0] for o in obst])

    def livre_via(pt_, rede):
        c = pt_.buffer(VIA_D / 2)
        if not placa.contains(c):
            return False
        for pz in proib:
            if pz.intersects(c):
                return False
        cz = pt_.buffer(VIA_D / 2 + AFAST_HV)
        for i in arvore.query(cz):
            g, n, _ = obst[i]
            if n != rede and g.distance(pt_) < VIA_D / 2 + afast(n):
                return False
            if n == rede and g.distance(pt_) < VIA_D / 2 + 0.05:
                return False          # nunca em cima do pad (via em pad puxa a solda)
        for g, n in furos:
            if g.distance(pt_) < VIA_D / 2 + 0.3:
                return False
        for q, n in vias_novas:
            if q.distance(pt_) < VIA_D + (0.25 if n != rede else 0.15):
                return False
        for ls, n, _, w in pistas_novas:
            if n != rede and ls.distance(pt_) < VIA_D / 2 + w / 2 + afast(n):
                return False
        return True

    def livre_pista(ls, rede, camada, w, pad_g):
        zona = ls.buffer(w / 2 + AFAST_HV)
        for i in arvore.query(zona):
            g, n, lay = obst[i]
            if lay != camada:
                continue
            if n != rede and g.distance(ls) < w / 2 + afast(n):
                return False
        for q, n in vias_novas:
            if n != rede and q.distance(ls) < VIA_D / 2 + w / 2 + afast(n):
                return False
        for g, n in furos:
            if n != rede and g.distance(ls) < w / 2 + 0.25:
                return False
        for ls2, n, lay, w2 in pistas_novas:
            if n != rede and lay == camada and ls2.distance(ls) < w / 2 + w2 / 2 + afast(n):
                return False
        return True

    def dominio_ok(rede, x, y):
        if rede in ('GND', '+3V3'):
            return y < P.BARREIRA[0] - 0.4
        d = [k for k, v in P.MASSA_ISO.items() if v == rede][0]
        x0, x1 = P.ISO[d]
        return y > P.BARREIRA[1] + 0.4 and x0 + 0.4 < x < x1 - 0.4

    n_vias = 0
    falhas = []
    pads = []
    for fp in b.GetFootprints():
        ep = {p.GetNumber() for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH}
        for pad in fp.Pads():
            if pad.GetNetname() in PLANOS and pad.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and pad.GetNumber() not in ep:
                pads.append((fp, pad))
    # os pads grandes primeiro (escolhem os melhores sítios)
    pads.sort(key=lambda fpp: -forma_pad(fpp[1]).area)
    for fp, pad in pads:
        rede = pad.GetNetname()
        g = forma_pad(pad)
        cxp, cyp = loc(pad.GetPosition())
        camada = lado(pad)
        quer = MUITAS.get(fp.GetReference(), 1) if g.area > 1.0 else 1
        feitas = 0
        # direção para fora do circuito integrado (do centro do footprint para o pad)
        fx, fy = loc(fp.GetPosition())
        ux_, uy_ = cxp - fx, cyp - fy
        nrm = math.hypot(ux_, uy_) or 1.0
        ux_, uy_ = ux_ / nrm, uy_ / nrm
        x0b, y0b, x1b, y1b = g.bounds
        meia = abs(ux_) * (x1b - x0b) / 2 + abs(uy_) * (y1b - y0b) / 2
        for dist in (0.35, 0.6, 0.9, 1.2, 1.6, 2.0, 2.6, 3.2):
            if feitas >= quer:
                break
            anel = g.buffer(dist + VIA_D / 2).exterior
            n = max(12, int(anel.length / 0.4))
            cand = [anel.interpolate(i / n, normalized=True) for i in range(n)]
            cand.sort(key=lambda q: q.distance(Point(cxp, cyp)))
            # nos pads estreitos (passo fino), primeiro os pontos no eixo para fora
            if max(x1b - x0b, y1b - y0b) > 2 * min(x1b - x0b, y1b - y0b):
                d0 = meia + dist + VIA_D / 2
                eixo = [Point(cxp + ux_ * d0 + vx * k, cyp + uy_ * d0 + vy * k)
                        for k in (0, 0.25, -0.25, 0.5, -0.5) for vx, vy in ((-uy_, ux_),)]
                cand = eixo + cand
            for q in cand:
                if feitas >= quer:
                    break
                if not dominio_ok(rede, q.x, q.y) or not livre_via(q, rede):
                    continue
                w = 0.3 if g.area > 0.6 else 0.2
                ls = LineString([(cxp, cyp), (q.x, q.y)]) if g.distance(q) > 1e-6 else None
                if ls is not None and not livre_pista(ls, rede, camada, w, g):
                    continue
                vias_novas.append((q, rede))
                if ls is not None:
                    pistas_novas.append((ls, rede, camada, w))
                feitas += 1
        if feitas == 0:
            falhas.append(f'{fp.GetReference()}.{pad.GetNumber()} ({rede})')
        n_vias += feitas

    nets = b.GetNetsByName()
    vias_novas = vias_novas[n_antes[0]:]
    pistas_novas = pistas_novas[n_antes[1]:]
    for q, rede in vias_novas:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(P.pt(q.x, q.y))
        v.SetWidth(pcbnew.FromMM(VIA_D))
        v.SetDrill(pcbnew.FromMM(VIA_F))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(nets[rede])
        v.SetLocked(True)
        b.Add(v)
    for ls, rede, camada, w in pistas_novas:
        (x0, y0), (x1, y1) = ls.coords
        if math.hypot(x1 - x0, y1 - y0) < 1e-3:
            continue
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(P.pt(x0, y0))
        t.SetEnd(P.pt(x1, y1))
        t.SetWidth(pcbnew.FromMM(w))
        t.SetLayer(camada)
        t.SetNet(nets[rede])
        t.SetLocked(True)
        b.Add(t)
    pcbnew.SaveBoard(P.PCB, b)
    print(f'planos: {n_vias} vias em {len(pads) - len(falhas)} pads; sem lugar: {len(falhas)}')
    for f in falhas:
        print('  ', f)


if __name__ == '__main__':
    main()
