"""Mede a largura útil dos planos +5V e +3V3 na In2, da saída do conversor (U1 e U2) até às cargas (avaliador, 15/12/2026).

Limites (docs/passagem_pcb_v2.md, secção 3): regra 5b, +5V até à coluna esquerda ≥ 1,5 mm; regra 5c, +3V3 ≥ 0,55 mm
em todos os caminhos e tira +5V de baixo ≥ 0,6 mm. O DRC não avisa de nada disto. No +3V3, os pontos apertados são
perto de (146,3;124,4) e (145,9;112,5).

Enche as zonas numa cópia em memória (o ficheiro não é gravado), encolhe a região de w/2 de
cada lado e vê se a saída do conversor continua no mesmo pedaço que cada carga. O número é a maior
largura w que ainda liga. Na placa real com o andar do U1 aplicado dá 2,36 mm na «coluna esquerda».

Corrigido a 15/12/2026. O KiCad guarda os furos do plano como cortes de largura zero até ao bordo. A
versão anterior tratava esses cortes como falhas no cobre quando atravessavam o corredor, e dava valores
baixos demais (por exemplo 0,30 em vez de 2,36 mm). Agora os cortes são juntos (Unfracture) e os furos
contam como furos. Os valores medidos com a versão anterior a 15/12/2026 não servem para comparar.

Uso (python do KiCad):  python largura_5v.py placa.kicad_pcb [outra.kicad_pcb ...]
"""
import sys
import pcbnew

mm, fm = pcbnew.ToMM, pcbnew.FromMM
IN2 = pcbnew.In2_Cu
P = lambda x, y: pcbnew.VECTOR2I(fm(x), fm(y))
# zona, nome da fonte, ponto da fonte, cargas
PLANOS = [
    ('auto:In2 +5V', 'saída do U1', (141.45, 123.3),        # entre as vias +5V (140,5;123,3) e (142,4;123,3)
     {'coluna esquerda (117;135)': (117, 135), 'U2 (113,3;139,5)': (113.3, 139.5),
      'tira de baixo (132;146,2)': (132, 146.2), 'U6 (137,5;146)': (137.5, 146)}),
    ('auto:In2 +3V3', 'saída do U2', (128.15, 137.7),       # entre as 4 vias +3V3 por baixo do U3
     {'coluna esquerda (105;135)': (105, 135), 'U4 (146;118)': (146, 118),
      'direita do U3 (141;132)': (141, 132), 'U6 (129,2;145,5)': (129.2, 145.5)}),
]


def juntos(s, w, a, b):
    q = pcbnew.SHAPE_POLY_SET(s)
    q.Deflate(fm(w / 2), pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS, fm(.005))
    for i in range(q.OutlineCount()):
        o = pcbnew.SHAPE_POLY_SET(); o.AddOutline(q.Outline(i))
        for h in range(q.HoleCount(i)): o.AddHole(q.Hole(i, h))
        if o.Collide(P(*a), fm(w / 2 + .4)) and o.Collide(P(*b), fm(w / 2 + .4)):
            return True
    return False


for placa in sys.argv[1:]:
    b = pcbnew.LoadBoard(placa)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    print(placa)
    for zona, origem, fonte, cargas in PLANOS:
        z = [z for z in b.Zones() if z.GetZoneName() == zona][0]
        s = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(IN2)); s.Unfracture()      # junta os cortes de largura zero até aos furos
        print(f'  {zona[9:]}')
        for nome, pt in cargas.items():
            lo, hi = 0.0, 3.0
            for _ in range(9):
                w = (lo + hi) / 2
                if juntos(s, w, fonte, pt): lo = w
                else: hi = w
            print(f'   {origem} -> {nome:28s} {lo:.2f} mm')
