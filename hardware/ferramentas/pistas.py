"""Pistas desenhadas por coordenadas explícitas (não é encaminhamento automático).

Cada etapa é uma lista de pistas (camada, x1, y1, x2, y2) e vias (x, y) de uma rede, com
coordenadas escolhidas à mão. Correr uma etapa apaga primeiro as pistas e vias que essa
rede já tenha e desenha as da tabela. Larguras e vias vêm da classe da rede.

Uso (com o KiCad fechado):
  "C:/Program Files/KiCad/10.0/bin/python.exe" pistas.py ../laset_gateway.kicad_pcb etapa [etapa ...]
"""
import sys
import pcbnew

mm = pcbnew.FromMM
CAMADAS = {'F': pcbnew.F_Cu, 'B': pcbnew.B_Cu}

ETAPAS = {
    # Entrada: J1 pino 1 (cima) -> 2 vias -> F1 pad 1 (baixo). 2 vias por causa da corrente
    # (até 1,6 A a 5 V). Vias a 0,6 mm do pad GND do J1; a pista de baixo entra no F1 pela direita.
    'vin_raw': ('VIN_RAW', [
        ('F', 106.6, 117.5, 108.9, 117.5),
        ('F', 108.9, 117.5, 108.9, 116.0),
        ('B', 108.9, 117.5, 108.9, 115.5),
        ('B', 108.9, 115.5, 104.6, 115.5),
    ], [(108.9, 117.5), (108.9, 116.0)]),
    # F1 pad 2 -> D1 (TVS) -> D2 (díodo série), tudo em baixo. Contorna o F1 pad 1 e a VIN_RAW
    # pela esquerda (x = 101,8: 0,75 mm do F1 e 1,3 mm do bordo).
    'vin_f': ('VIN_F', [
        ('B', 104.6, 110.5, 101.8, 110.5),
        ('B', 101.8, 110.5, 101.8, 127.4),
        ('B', 101.8, 127.4, 110.2, 127.4),
        ('B', 110.2, 127.4, 110.2, 124.5),
    ], []),
    # VIN (saída do D2 -> andar buck). Zonas de cobre em vez de pistas: em cima o dreno do Q1,
    # o C1 e o C3; em baixo o D2, o C2, o C108 e o TP1. 5 vias na coluna livre x = 121 entre
    # o Q2 e o Q1, 2 vias ao lado do pad do C3. Retângulos largos: o enchimento afasta-se
    # sozinho dos pads de outras redes (0,3 mm).
    'vin': ('VIN', [], [(121.1, 118.2), (121.1, 119.6), (121.1, 121.0), (121.1, 123.3), (121.1, 124.7),
                       (111.8, 128.8), (113.3, 128.8)],
            [('F', [(120.5, 116.6, 127.3, 126.0), (110.0, 128.0, 114.2, 132.6)]),
             ('B', [(109.2, 118.5, 115.5, 122.0), (115.0, 121.5, 118.6, 127.9), (111.3, 126.3, 115.5, 129.5),
                    (118.3, 121.0, 123.4, 126.2), (120.5, 117.5, 123.3, 121.0), (123.3, 119.4, 124.9, 121.0)])]),
    # SW1 (nó de comutação do buck), em cima: dreno do Q2 + R10 pad 1 + fonte do Q1 (pinos 1-3),
    # ligados por cima dos pinos do Q1 (por baixo do corpo do R10). Fica livre o corredor
    # y 116,0-117,1 entre os pinos do Q1 e o dreno VIN, para o HO1 passar junto ao SW1.
    'sw1': ('SW1', [], [],
            [('F', [(115.6, 109.6, 123.6, 114.8), (122.9, 113.8, 126.4, 115.95), (115.6, 114.8, 120.2, 119.7)])]),
    # LA: R10 pad 2 -> L1 pad 1, em cima, mesmo ao lado (0,5 mm de folga para o SW1)
    'la': ('LA', [], [],
           [('F', [(123.8, 106.0, 129.2, 113.3)])]),
    # SW2 (nó de comutação do boost), em cima: L1 pad 2 + dreno do Q4 + fonte do Q3 (pinos 1-3).
    # Fica livre a faixa y 112-113 para o HO2 ir do U1 à porta do Q3 colado ao SW2.
    'sw2': ('SW2', [], [],
            [('F', [(136.8, 102.1, 145.6, 107.9), (136.8, 107.9, 142.6, 111.5)])]),
    # 5V_PRE: em cima o dreno do Q3, o C11 e o R13 pad 1; 3 vias com pistas curtas de 0,6 mm
    # para os condensadores de baixo (C109, C110, C111), longe do R38 e do C50.
    '5v_pre': ('5V_PRE', [
        ('B', 145.0, 111.75, 145.4, 113.3, 0.6),     # C109 pad 1 -> via
        ('B', 140.2, 114.0, 141.75, 114.0, 0.6),     # via -> C110 pad 1
        ('B', 148.1, 109.5, 149.25, 109.5, 0.6),     # via -> C111 pad 1
    ], [(145.4, 113.3), (140.2, 114.0), (148.1, 109.5)],
        [('F', [(142.95, 107.9, 147.8, 113.0), (147.8, 107.9, 150.6, 110.0), (139.6, 113.0, 145.5, 116.4)])]),
    # +5V à saída do R13: em cima o R13 pad 2, em baixo o C12 e o C13, 2 vias (ligam também à
    # zona +5V da In2).
    '5v': ('+5V', [], [(140.5, 123.3), (142.4, 123.3)],
           [('F', [(139.6, 120.6, 143.4, 123.9)]), ('B', [(138.7, 120.3, 142.3, 123.9)])]),
    # HO2 (solução de referência; o Francisco desenha à mão): U1 pino 27 sobe e vai a direito
    # até à porta do Q3, junto ao SW2. 0,25 mm entre os pinos de passo 0,5 mm, depois 0,4 mm.
    'ho2': ('HO2', [
        ('F', 134.0, 116.64, 134.0, 115.4, 0.25),
        ('F', 134.0, 115.4, 134.0, 112.41),
        ('F', 134.0, 112.41, 141.3, 112.41),
    ], []),
    # HO1 (solução de referência; o Francisco desenha à mão): U1 pino 34 sobe, vai para a
    # esquerda por cima dos pinos 35..38, desce à direita do Q1 pino 1 e passa no corredor
    # y 116,55 entre os pads de fonte (SW1) e o pad de dreno (VIN) até à porta (pino 4).
    'ho1': ('HO1', [
        ('F', 130.5, 116.64, 130.5, 115.4, 0.25),
        ('F', 130.5, 115.4, 130.1, 115.0),
        ('F', 130.1, 115.0, 127.2, 115.0),
        ('F', 127.2, 115.0, 126.8, 115.4),
        ('F', 126.8, 115.4, 126.8, 116.15),
        ('F', 126.8, 116.15, 126.4, 116.55),
        ('F', 126.4, 116.55, 122.59, 116.55),
        ('F', 122.59, 116.55, 122.19, 116.15),
        ('F', 122.19, 116.15, 122.19, 115.5),
    ], []),
    # LO1 (solução de referência; o Francisco desenha à mão): não há caminho por cima. Sai do
    # U1 pino 32 para uma via logo acima da fila de pinos, segue por baixo (B.Cu) em y 114,9,
    # desce em x 120,35 entre o pad GND do C2 e as vias VIN, e volta a cima por uma via
    # junto à porta do Q2 (pino 4). Tudo a 0,2 mm, como o HO1.
    'lo1': ('LO1', [
        ('F', 131.5, 116.64, 131.5, 114.9, 0.2),
        ('B', 131.5, 114.9, 120.75, 114.9, 0.2),
        ('B', 120.75, 114.9, 120.35, 115.3, 0.2),
        ('B', 120.35, 115.3, 120.35, 122.6, 0.2),
        ('F', 120.35, 122.6, 119.81, 122.06, 0.2),
        ('F', 119.81, 122.06, 119.81, 121.3, 0.2),
    ], [(131.5, 114.9), (120.35, 122.6)]),
    # LO2 (solução de referência; o Francisco desenha à mão): U1 pino 29 sobe a direito em
    # x 133 pelo corredor entre as zonas LA e SW2 (passa por baixo do corpo do L1, entre os
    # pads), vai para a direita junto ao bordo de cima (y 101) e desce à porta do Q4 (pino 4).
    # Por baixo (B.Cu) seria mais curto, mas fechava a saída dos 7 sinais do J13.
    'lo2': ('LO2', [
        ('F', 133.0, 116.64, 133.0, 115.4, 0.2),
        ('F', 133.0, 115.4, 133.0, 101.6, 0.3),
        ('F', 133.0, 101.6, 133.6, 101.0, 0.3),
        ('F', 133.6, 101.0, 146.5, 101.0, 0.3),
        ('F', 146.5, 101.0, 147.1, 101.6, 0.3),
        ('F', 147.1, 101.6, 147.1, 102.59, 0.3),
    ], []),
    # Pinos 35..38 do U1 (HB1, SW1, CSA, CSB). Para cima não há saída (HO1 em y 115,1) e os
    # componentes (C8, C9, R11, R12) estão por baixo: cada pino desce para DENTRO do U1 até uma
    # via entre a fila de pinos e o pad central (GND, x >= 130,65), e segue por baixo.
    # Espaço muito apertado (folgas de 0,2 mm): não mexer sem correr o DRC.
    # HB1: pino 35 -> via (130,12;118,1) -> C8.1 (bootstrap).
    'hb1': ('HB1', [
        ('F', 130.0, 116.64, 130.0, 117.98, 0.2),
        ('F', 130.0, 117.98, 130.12, 118.1, 0.2),
        ('B', 130.12, 118.1, 130.0, 117.98, 0.2),
        ('B', 130.0, 117.98, 130.0, 116.64, 0.2),
    ], [(130.12, 118.1)]),
    # SW1 (retorno do driver de cima): pino 36 -> via (129,5;119,5) -> C8.2 por baixo, à volta
    # da via HB1; e para a esquerda, entre a via CSB e o C107/R2, até ao R11.1 (SW1).
    # Atenção: correr esta etapa apaga TODAS as pistas da rede SW1 (as zonas ficam).
    'sw1_drv': ('SW1', [
        ('F', 129.5, 116.64, 129.5, 119.5, 0.2),
        ('B', 129.5, 119.5, 130.8, 119.5, 0.2),
        ('B', 130.8, 119.5, 130.8, 117.3, 0.2),
        ('B', 130.8, 117.3, 131.1, 117.0, 0.2),
        ('B', 131.1, 117.0, 131.55, 116.64, 0.2),
        ('B', 129.5, 119.5, 129.0, 120.0, 0.2),
        ('B', 129.0, 120.0, 127.6, 120.0, 0.2),
        ('B', 127.6, 120.0, 127.35, 119.75, 0.2),
        ('B', 127.35, 119.75, 127.35, 118.6, 0.2),
    ], [(129.5, 119.5, 0.6, 0.3)]),
    # CSA: pino 37 -> via dentro do pad R11.2 (mesma rede) -> por baixo sobe ao C9.1.
    'csa': ('CSA', [
        ('F', 129.0, 116.64, 129.0, 117.6, 0.2),
        ('F', 129.0, 117.6, 128.85, 117.75, 0.2),
        ('F', 128.85, 117.75, 128.85, 118.45, 0.2),
        ('B', 128.65, 118.0, 128.65, 117.0, 0.2),
    ], [(128.85, 118.45)]),
    # CSB: pino 38 -> via (128,2;119,4) -> por baixo entre R11.1 e R11.2, por baixo do C9 até
    # ao C9.2, e daí ao R12.2.
    'csb': ('CSB', [
        ('F', 128.5, 116.64, 128.5, 117.45, 0.2),
        ('F', 128.5, 117.45, 128.25, 117.7, 0.2),
        ('F', 128.25, 117.7, 128.25, 119.35, 0.2),
        ('F', 128.25, 119.35, 128.2, 119.4, 0.2),
        ('B', 128.2, 119.4, 128.17, 119.37, 0.2),
        ('B', 128.17, 119.37, 128.17, 117.9, 0.2),
        ('B', 128.17, 117.9, 127.97, 117.51, 0.2),
        ('B', 127.97, 117.51, 126.7, 117.51, 0.2),
        ('B', 126.7, 117.51, 126.7, 116.64, 0.2),
        ('B', 126.7, 117.51, 125.9, 118.31, 0.2),
    ], [(128.2, 119.4)]),
}


def rede(b, nome):
    for n in b.GetNetsByName().values():
        if n.GetNetname().split('/')[-1] == nome:
            return n
    raise KeyError(nome)


def poligono(rects):
    p = pcbnew.SHAPE_POLY_SET()
    for x1, y1, x2, y2 in rects:
        r = pcbnew.SHAPE_POLY_SET()
        r.NewOutline()
        for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
            r.Append(mm(x), mm(y))
        p.BooleanAdd(r)
    # uma zona do KiCad guarda um só contorno: devolve um polígono por mancha separada
    partes = []
    for i in range(p.OutlineCount()):
        q = pcbnew.SHAPE_POLY_SET()
        q.AddOutline(p.Outline(i))
        q.thisown = 0
        partes.append(q)
    return partes


def etapa(b, nome):
    rede_nome, pistas, vias, *resto = ETAPAS[nome]
    zonas = resto[0] if resto else []
    net = rede(b, rede_nome)
    nc = b.GetDesignSettings().m_NetSettings.GetEffectiveNetClass(net.GetNetname())
    largura, via_d, via_f = nc.GetTrackWidth(), nc.GetViaDiameter(), nc.GetViaDrill()
    for t in [t for t in b.GetTracks() if t.GetNetCode() == net.GetNetCode()]:
        b.Delete(t)
    for z in [z for z in b.Zones() if z.GetZoneName() == 'etapa:' + nome]:
        b.Delete(z)
    for lado, rects in zonas:
        for parte in poligono(rects):
            z = pcbnew.ZONE(b)
            z.SetZoneName('etapa:' + nome)
            ls = pcbnew.LSET()
            ls.AddLayer(CAMADAS[lado])
            z.SetLayerSet(ls)
            z.SetNet(net)
            z.SetOutline(parte)
            z.SetAssignedPriority(2)                         # acima das massas que vierem depois
            z.SetLocalClearance(mm(0.3))
            z.SetMinThickness(mm(0.25))
            z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)  # corrente alta: sem alívio térmico
            b.Add(z)
    for camada, x1, y1, x2, y2, *w in pistas:
        t = pcbnew.PCB_TRACK(b)
        t.SetLayer(CAMADAS[camada])
        t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1)))
        t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
        t.SetWidth(mm(w[0]) if w else largura)
        t.SetNet(net)
        b.Add(t)
    for x, y, *df in vias:                                   # (x, y) ou (x, y, diâmetro, furo)
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        v.SetWidth(mm(df[0]) if df else via_d)
        v.SetDrill(mm(df[1]) if df else via_f)
        v.SetNet(net)
        b.Add(v)
    larguras = sorted({p[5] if len(p) > 5 else pcbnew.ToMM(largura) for p in pistas})
    tamanhos = '/'.join(sorted({f'{v[2]:g}/{v[3]:g}' if len(v) > 2 else
                                f'{pcbnew.ToMM(via_d):g}/{pcbnew.ToMM(via_f):g}' for v in vias}))
    print(f'{nome}: {rede_nome}, {len(pistas)} pistas ({"/".join(f"{w:g}" for w in larguras) or "-"} mm), '
          f'{len(vias)} vias de {tamanhos or "-"} mm, {len(zonas)} zonas')


def main(caminho, nomes):
    b = pcbnew.LoadBoard(caminho)
    for n in nomes:
        etapa(b, n)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(caminho, b)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
