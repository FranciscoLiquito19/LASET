"""Zonas de cobre do andar de potência em F.Cu (depois do encaminhamento).

Uso:  python3 potencia.py

O encaminhamento automático liga o andar de potência com pistas da classe HV (0,8 mm);
aqui cada nó de corrente alta ganha uma zona em F.Cu à volta dos seus pads: VIN (entrada
dos condensadores e dreno de Q1), SW1 (fontes de Q1, dreno de Q2), SW2 (dreno de Q4,
fontes de Q3), 5V_PRE (dreno de Q3 e condensadores de saída) e GND (fontes de Q2 e Q4 e
massa dos condensadores). Cada zona é o invólucro convexo dos pads da rede no andar de
potência, alargado 0,6 mm; o enchimento do KiCad respeita os afastamentos às pistas e
pads das outras redes, e a prioridade decide quem fica com o cobre onde as zonas se tocam.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew, caixa_vertices, retirar  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)
from shapely.geometry import MultiPoint, box

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import pcb as P  # noqa: E402

# rede -> (prioridade, refs cujos pads entram na zona)
NOS = {
    '/Alimentação/SW1': (6, {'Q1', 'Q2'}),
    '/Alimentação/SW2': (6, {'Q3', 'Q4'}),
    'VIN': (5, {'Q1', 'C1', 'C2', 'C108'}),
    '/Alimentação/5V_PRE': (5, {'Q3', 'C11', 'C109', 'C111', 'R13'}),
    'GND': (4, {'Q2', 'Q4', 'C1', 'C2', 'C108', 'C11', 'C109', 'C111'}),
}


def mm(v):
    return pcbnew.ToMM(v)


def main():
    b = pcbnew.LoadBoard(P.PCB)
    for z in list(b.Zones()):
        if z.GetZoneName().startswith('potencia'):
            retirar(b, z)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    nets = b.GetNetsByName()
    u1 = caixa_vertices(fps['U1'].GetCourtyard(pcbnew.F_CrtYd))
    zona_u1 = box(mm(u1.GetX()), mm(u1.GetY()), mm(u1.GetRight()), mm(u1.GetBottom())).buffer(0.2)
    for rede, (prio, refs) in NOS.items():
        pts = []
        for r in refs:
            for p in fps[r].Pads():
                if p.GetNetname() == rede and p.IsOnLayer(pcbnew.F_Cu):
                    bb = p.GetBoundingBox()
                    pts += [(mm(bb.GetX()), mm(bb.GetY())), (mm(bb.GetRight()), mm(bb.GetBottom())),
                            (mm(bb.GetX()), mm(bb.GetBottom())), (mm(bb.GetRight()), mm(bb.GetY()))]
        if len(pts) < 3:
            continue
        pol = MultiPoint(pts).convex_hull.buffer(0.6, join_style=2).difference(zona_u1)
        if pol.geom_type == 'MultiPolygon':
            pol = max(pol.geoms, key=lambda g: g.area)
        z = pcbnew.ZONE(b)
        z.SetLayer(pcbnew.F_Cu)
        z.SetNet(nets[rede])
        z.SetZoneName('potencia ' + P.curto(rede))
        z.SetAssignedPriority(prio)
        z.SetMinThickness(pcbnew.FromMM(0.25))
        z.SetLocalClearance(pcbnew.FromMM(0.25))
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
        o = z.Outline()
        o.NewOutline()
        for x, y in list(pol.exterior.coords)[:-1]:
            o.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
        b.Add(z)
    pcbnew.SaveBoard(P.PCB, b)
    b = pcbnew.LoadBoard(P.PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(P.PCB, b)
    print('potencia: zonas de VIN, SW1, SW2, 5V_PRE e GND em F.Cu')


if __name__ == '__main__':
    main()
