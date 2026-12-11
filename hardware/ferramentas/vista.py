"""Desenha a placa (courtyards, pads e referências) em PNG, um lado de cada vez.

Uso: python.exe vista.py placa.kicad_pcb saida_prefixo
Escreve <prefixo>_cima.png e <prefixo>_baixo.png. O lado de baixo é visto através da
placa (mesmas coordenadas do lado de cima), com as peças de cima a cinzento claro.
"""
import sys
import pcbnew
from PIL import Image, ImageDraw, ImageFont

K = 13            # pixels por mm
X0, Y0, L = 100, 100, 70
M = 30
CORES = {'Alime': (230, 120, 40), 'Micro': (60, 160, 60), 'Ether': (50, 110, 200),
         'CAN F': (200, 170, 0), 'RS485': (150, 80, 190), 'PWM i': (220, 70, 140),
         'I2C e': (0, 160, 160)}


def px(x, y):
    return (M + (x - X0) * K, M + (y - Y0) * K)


def desenhar(b, lado, saida, extra=()):
    img = Image.new('RGB', (L * K + 2 * M, L * K + 2 * M), 'white')
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype('arial.ttf', 11)
        fg = ImageFont.truetype('arialbd.ttf', 16)
    except OSError:
        f = fg = ImageFont.load_default()
    d.rectangle([px(X0, Y0), px(X0 + L, Y0 + L)], fill=(235, 245, 235), outline='black', width=2)
    for x1, y1, x2, y2, cor in extra:
        d.rectangle([px(x1, y1), px(x2, y2)], outline=cor, width=2)
    camada = pcbnew.F_CrtYd if lado == 'F' else pcbnew.B_CrtYd
    outra = pcbnew.B_CrtYd if lado == 'F' else pcbnew.F_CrtYd
    fps = list(b.GetFootprints())
    for fp in fps:                      # o outro lado, ténue
        cy = fp.GetCourtyard(outra)
        if cy.OutlineCount():
            bb = cy.BBox()
            d.rectangle([px(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())),
                         px(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))], outline=(205, 205, 205))
    for fp in fps:
        cy = fp.GetCourtyard(camada)
        if not cy.OutlineCount():
            continue
        bb = cy.BBox()
        x1, y1 = pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())
        x2, y2 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
        if x2 < X0 - 5 or y2 < Y0 - 5 or x1 > X0 + L + 5 or y1 > Y0 + L + 5:
            continue
        cor = CORES.get(fp.GetSheetname().strip('/')[:5], (90, 90, 90))
        d.rectangle([px(x1, y1), px(x2, y2)], outline=cor, width=2)
        for pd in fp.Pads():
            if not pd.IsOnLayer(pcbnew.F_Cu if lado == 'F' else pcbnew.B_Cu):
                continue
            bp = pd.GetBoundingBox()
            d.rectangle([px(pcbnew.ToMM(bp.GetX()), pcbnew.ToMM(bp.GetY())),
                         px(pcbnew.ToMM(bp.GetRight()), pcbnew.ToMM(bp.GetBottom()))],
                        fill=tuple(int(c * 0.55 + 255 * 0.45) for c in cor))
        ref = fp.GetReference()
        cx, cyy = px((x1 + x2) / 2, (y1 + y2) / 2)
        fonte = fg if (x2 - x1) * (y2 - y1) > 60 else f
        w = d.textlength(ref, font=fonte)
        d.text((cx - w / 2, cyy - 7), ref, fill='black', font=fonte)
    for i in range(0, L + 1, 10):        # régua
        d.text(px(X0 + i, Y0 - 2.1), str(X0 + i), fill='gray', font=f)
        d.text(px(X0 - 2.2, Y0 + i), str(Y0 + i), fill='gray', font=f)
    d.text((M, 5), 'CIMA (F.Cu)' if lado == 'F' else 'BAIXO (B.Cu), visto de cima através da placa',
           fill='black', font=fg)
    img.save(saida)


CORES_REDE = {'GND': (120, 170, 120), '+3V3': (230, 160, 90), '+5V': (220, 80, 80)}


def desenhar_zonas(b, camada, saida):
    img = Image.new('RGB', (L * K + 2 * M, L * K + 2 * M), 'white')
    d = ImageDraw.Draw(img)
    try:
        f = ImageFont.truetype('arialbd.ttf', 14)
    except OSError:
        f = ImageFont.load_default()
    d.rectangle([px(X0, Y0), px(X0 + L, Y0 + L)], fill=(250, 250, 250), outline='black', width=2)
    legenda = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            if z.GetLayerSet().Contains(camada):
                bb = z.GetBoundingBox()
                d.rectangle([px(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())),
                             px(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))], outline='red', width=2)
            continue
        if not z.GetLayerSet().Contains(camada):
            continue
        n = z.GetNetname().split('/')[-1]
        cor = CORES_REDE.get(n, (110, 140, 220))
        legenda[n] = cor
        ps = z.GetFilledPolysList(camada)
        for i in range(ps.OutlineCount()):
            pts = [px(pcbnew.ToMM(ps.Outline(i).CPoint(j).x), pcbnew.ToMM(ps.Outline(i).CPoint(j).y))
                   for j in range(ps.Outline(i).PointCount())]
            if len(pts) > 2:
                d.polygon(pts, fill=cor)
            for h in range(ps.HoleCount(i)):
                hp = [px(pcbnew.ToMM(ps.Hole(i, h).CPoint(j).x), pcbnew.ToMM(ps.Hole(i, h).CPoint(j).y))
                      for j in range(ps.Hole(i, h).PointCount())]
                if len(hp) > 2:
                    d.polygon(hp, fill=(250, 250, 250))
    for fp in b.GetFootprints():      # contorno das peças de cima, para orientação
        cy = fp.GetCourtyard(pcbnew.F_CrtYd)
        if cy.OutlineCount() and fp.GetBoundingBox().GetArea() > pcbnew.FromMM(1) * pcbnew.FromMM(30):
            bb = cy.BBox()
            d.rectangle([px(pcbnew.ToMM(bb.GetX()), pcbnew.ToMM(bb.GetY())),
                         px(pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom()))], outline=(60, 60, 60))
            d.text(px(pcbnew.ToMM(bb.GetX()) + 0.3, pcbnew.ToMM(bb.GetY()) + 0.2), fp.GetReference(), fill='black')
    d.text((M, 5), b.GetLayerName(camada) + ': ' + ', '.join(legenda) + '  (vermelho: faixas sem cobre)', fill='black', font=f)
    img.save(saida)


if __name__ == '__main__':
    b = pcbnew.LoadBoard(sys.argv[1])
    desenhar(b, 'F', sys.argv[2] + '_cima.png')
    desenhar(b, 'B', sys.argv[2] + '_baixo.png')
    if b.GetAreaCount():
        desenhar_zonas(b, pcbnew.In1_Cu, sys.argv[2] + '_in1.png')
        desenhar_zonas(b, pcbnew.In2_Cu, sys.argv[2] + '_in2.png')
