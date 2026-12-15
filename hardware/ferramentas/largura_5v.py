"""Mede a largura útil do caminho +5V na In2, da saída do U1 até às cargas (avaliador, 15/12/2026).

Enche as zonas numa cópia em memória (o ficheiro não é gravado), encolhe a região +5V de w/2 de
cada lado e vê se a saída do U1 continua no mesmo pedaço que cada carga. O número é a maior
largura w que ainda liga. Na placa real (variante 1) a saída do U1 liga à coluna da esquerda com
cerca de 3,0 mm.

Uso (python do KiCad):  python largura_5v.py placa.kicad_pcb [outra.kicad_pcb ...]
"""
import sys
import pcbnew

mm, fm = pcbnew.ToMM, pcbnew.FromMM
IN2 = pcbnew.In2_Cu
P = lambda x, y: pcbnew.VECTOR2I(fm(x), fm(y))
FONTE = (141.45, 123.3)                     # entre as vias +5V (140,5;123,3) e (142,4;123,3)
CARGAS = {'coluna esquerda (117;135)': (117, 135), 'U2 (113,3;139,5)': (113.3, 139.5),
          'tira de baixo (132;146,2)': (132, 146.2), 'U6 (137,5;146)': (137.5, 146)}


def juntos(s, w, a, b):
    q = pcbnew.SHAPE_POLY_SET(s)
    q.Deflate(fm(w / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, fm(.005))
    for i in range(q.OutlineCount()):
        o = pcbnew.SHAPE_POLY_SET(); o.AddOutline(q.Outline(i))
        if o.Collide(P(*a), fm(w / 2 + .4)) and o.Collide(P(*b), fm(w / 2 + .4)):
            return True
    return False


for placa in sys.argv[1:]:
    b = pcbnew.LoadBoard(placa)
    z = [z for z in b.Zones() if z.GetZoneName() == 'auto:In2 +5V'][0]
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    s = z.GetFilledPolysList(IN2)
    print(placa)
    for nome, pt in CARGAS.items():
        lo, hi = 0.0, 3.0
        for _ in range(9):
            w = (lo + hi) / 2
            if juntos(s, w, FONTE, pt): lo = w
            else: hi = w
        print(f'   saída do U1 -> {nome:28s} {lo:.2f} mm')
