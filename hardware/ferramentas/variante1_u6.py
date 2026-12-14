"""Variante 1 (1b): desce 2 mm (y+) o U6, os seus passivos (C70 a C77, FB4 e FB5), o topo do
domínio CAN2 e o bordo do plano GND da In1 por cima da barreira.
Uso: python variante1_u6.py <placa_entrada> <placa_saida>   (KiCad fechado; cópia de segurança antes)"""
import sys, pcbnew
D = 2.0
b = pcbnew.LoadBoard(sys.argv[1]); fm = pcbnew.FromMM; mm = pcbnew.ToMM
for r in ('U6', 'C70', 'C71', 'C72', 'C73', 'C74', 'C75', 'C76', 'C77', 'FB4', 'FB5'):
    b.FindFootprintByReference(r).Move(pcbnew.VECTOR2I(0, fm(D)))
for t in b.GetTracks():
    if t.GetNetname().endswith('GND_CAN2') and 125.5 < mm(t.GetStart().x) < 140.5 and 154 < mm(t.GetStart().y) < 158:
        t.Move(pcbnew.VECTOR2I(0, fm(D)))
def mudar(z, f):
    o = z.Outline()
    pts = [(mm(o.CVertex(i).x), mm(o.CVertex(i).y)) for i in range(o.TotalVertices())]
    pts = f(pts)
    s = pcbnew.SHAPE_POLY_SET(); s.NewOutline()
    for x, y in pts: s.Append(fm(x), fm(y))
    s.thisown = 0; z.SetOutline(s)
for z in b.Zones():
    n = z.GetZoneName()
    if n == 'auto:isolamento 2':
        mudar(z, lambda P: [(x, y + D) for x, y in P])
    elif n in ('auto:In1 GND_CAN2', 'auto:In2 GND_CAN2'):
        mudar(z, lambda P: [(x, y + D if abs(y - 153.8) < 0.01 else y) for x, y in P])
    elif n == 'auto:In1 GND':      # o plano GND acompanha o U6 até à barreira (senão os pinos GND ficam sem massa)
        mudar(z, lambda P: [(x, y + D) if (round(x, 3), round(y, 3)) in ((126.3, 146.4), (139.7, 146.4)) else (x, y) for x, y in P])
    elif n == 'auto:In2 +5V':
        def f(P):
            Q = []
            for x, y in P:
                if (x, y) == (140.5, 146.3): Q.append((140.5, 146.3 + D))
                elif (x, y) == (124.9, 146.3): Q += [(124.9, 146.3 + D), (124.9, 146.3)]
                else: Q.append((x, y))
            return Q
        mudar(z, f)
b.Save(sys.argv[2]); print('variante 1 gravada')
