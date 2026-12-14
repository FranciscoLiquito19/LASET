"""+3V3 junto ao U6, depois da variante 1 (solução B2): liga U6.4, C72.1 e C73.1 ao plano +3V3.

Estes pads ficam sobre a região +5V da In2. Dois recortes nessa região deixam o plano +3V3 descer
até duas vias, no canal entre o U3 e o U6:
  - via (135,20; 145,85): U6.4 (pista em F.Cu) e C72.1 (pista em B.Cu); recorte x 134,45-135,95;
  - via (129,20; 145,85): C73.1 (pista em B.Cu); recorte x 128,45-129,95.
Os recortes vão de y 143,9 a 146,55; por baixo deles a região +5V continua inteira.

Uso (python do KiCad, KiCad fechado, uma só vez por placa):
  python variante1_3v3.py <placa_entrada> <placa_saida>
Corre-se depois do variante1_u6.py. No fim, encher as zonas com kicad-cli pcb drc --refill-zones --save-board."""
import sys
import pcbnew

fm, mm = pcbnew.FromMM, pcbnew.ToMM
F, B = pcbnew.F_Cu, pcbnew.B_Cu
REDE = '+3V3'
VIAS = [(135.2, 145.85), (129.2, 145.85)]
PISTAS = [   # camada, largura, pontos
    (F, 0.3, [(135.2, 145.85), (134.95, 146.6)]),                                      # U6.4
    (B, 0.4, [(135.2, 145.85), (134.95, 144.95)]),                                     # C72.1
    (B, 0.4, [(131.41, 147.35), (129.65, 147.35), (129.2, 146.9), (129.2, 145.85)]),   # C73.1
]
RECORTES = [(128.45, 129.95), (134.45, 135.95)]
TOPO, FUNDO = 143.9, 146.55


def V(p):
    return pcbnew.VECTOR2I(fm(p[0]), fm(p[1]))


def main(entrada, saida):
    b = pcbnew.LoadBoard(entrada)
    zona = [z for z in b.Zones() if z.GetZoneName() == 'auto:In2 +5V'][0]
    o = zona.Outline()
    pts = [(round(mm(o.CVertex(i).x), 3), round(mm(o.CVertex(i).y), 3)) for i in range(o.TotalVertices())]
    i = pts.index((124.9, TOPO))
    if pts[i + 1] != (140.5, TOPO) or (140.5, 148.3) not in pts:
        sys.exit('A região +5V não está como a variante1_u6.py a deixa (ou os recortes já lá estão). Nada gravado.')
    pts[i + 1:i + 1] = [p for x1, x2 in RECORTES for p in ((x1, TOPO), (x1, FUNDO), (x2, FUNDO), (x2, TOPO))]
    s = pcbnew.SHAPE_POLY_SET()
    s.NewOutline()
    for p in pts:
        s.Append(V(p))
    s.thisown = 0
    zona.SetOutline(s)

    rede = b.FindNet(REDE)
    for p in VIAS:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(V(p)); v.SetWidth(fm(0.6)); v.SetDrill(fm(0.3)); v.SetNet(rede)
        b.Add(v)
    for camada, largura, caminho in PISTAS:
        for p, q in zip(caminho, caminho[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(V(p)); t.SetEnd(V(q)); t.SetWidth(fm(largura)); t.SetLayer(camada); t.SetNet(rede)
            b.Add(t)
    b.Save(saida)
    print('+3V3 do U6 (B2) gravado')


if __name__ == '__main__':
    main(*sys.argv[1:3])
