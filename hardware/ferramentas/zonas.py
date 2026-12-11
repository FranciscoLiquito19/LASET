"""Planos das camadas interiores e faixas de isolamento.

In1 (GND): plano de massa em toda a placa, exceto as faixas por baixo dos isoladores e os
           lados isolados, que têm a sua própria ilha (GND_CAN1, GND_CAN2, GND_485, GND_PWM)
           afastada >= 2,5 mm.
In2 (PWR): +3V3 em toda a placa; por cima (prioridade maior) uma zona +5V que liga a fonte
           (U1, R13), o TPS62162/C14 e os pinos +5V do U5 e U6; as mesmas ilhas isoladas.
Áreas proibidas por baixo dos isoladores, em todas as camadas: sem pistas, vias nem cobre.

As regiões são as mesmas de dispor.py (DOMINIOS, BARREIRAS). Volta a correr sem duplicar:
apaga primeiro as zonas que tenham nome começado por "auto:".

Uso (com o KiCad fechado):
  "C:/Program Files/KiCad/10.0/bin/python.exe" zonas.py ../laset_gateway.kicad_pcb
"""
import sys
import pcbnew
from dispor import DOMINIOS, BARREIRAS

mm = pcbnew.FromMM
PLACA = (100.0, 100.0, 170.0, 170.0)
AFASTAMENTO_ISO = 2.5
GND_ISO = {'CAN1': 'GND_CAN1', 'CAN2': 'GND_CAN2', '485': 'GND_485', 'PWM': 'GND_PWM'}
# zona +5V na In2: fonte, coluna da esquerda (C14, TPS62162, U5) e faixa até ao U6
ZONA_5V = [(109.6, 113.8, 144.3, 124.8), (109.6, 124.8, 124.9, 146.3), (124.9, 143.9, 140.5, 146.3)]


def retangulo(x1, y1, x2, y2):
    p = pcbnew.SHAPE_POLY_SET()
    p.NewOutline()
    for x, y in ((x1, y1), (x2, y1), (x2, y2), (x1, y2)):
        p.Append(mm(x), mm(y))
    return p


def uniao(rects):
    p = pcbnew.SHAPE_POLY_SET()
    for r in rects:
        p.BooleanAdd(retangulo(*r))
    return p


def rede(b, nome):
    for n in b.GetNetsByName().values():
        if n.GetNetname().split('/')[-1] == nome:
            return n
    raise KeyError(nome)


def zona(b, nome, camada, net, poly, prioridade=0):
    z = pcbnew.ZONE(b)
    z.SetZoneName('auto:' + nome)
    ls = pcbnew.LSET()
    ls.AddLayer(camada)
    z.SetLayerSet(ls)
    z.SetNet(net)
    poly.thisown = 0                 # o ZONE fica dono do polígono (senão o Python liberta-o)
    z.SetOutline(poly)
    z.SetAssignedPriority(prioridade)
    z.SetLocalClearance(mm(0.25))
    z.SetMinThickness(mm(0.2))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    z.SetIsFilled(False)
    b.Add(z)
    return z


def proibida(b, nome, r):
    z = pcbnew.ZONE(b)
    z.SetZoneName('auto:' + nome)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True)
    z.SetDoNotAllowVias(True)
    z.SetDoNotAllowZoneFills(True)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    for c in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        ls.AddLayer(c)
    z.SetLayerSet(ls)
    poly = retangulo(*r)
    poly.thisown = 0
    z.SetOutline(poly)
    b.Add(z)


def main(caminho):
    b = pcbnew.LoadBoard(caminho)
    velhas = [z for z in b.Zones() if z.GetZoneName().startswith('auto:')]
    for z in velhas:
        b.Remove(z)
    placa = retangulo(*PLACA)
    # parte comum (não isolada): placa - (lados isolados + 2,5 mm) - faixas
    comum = retangulo(*PLACA)
    for d, (r, _) in DOMINIOS.items():
        x1, y1, x2, y2 = r
        a = AFASTAMENTO_ISO
        comum.BooleanSubtract(retangulo(x1 - a, y1 - a, x2 + a, y2 + a))
    for r in BARREIRAS:
        comum.BooleanSubtract(retangulo(*r))
    zona(b, 'In1 GND', pcbnew.In1_Cu, rede(b, 'GND'), comum.CloneDropTriangulation(), 0)
    zona(b, 'In2 +3V3', pcbnew.In2_Cu, rede(b, '+3V3'), comum.CloneDropTriangulation(), 0)
    cinco = uniao(ZONA_5V)
    cinco.BooleanIntersection(comum)
    zona(b, 'In2 +5V', pcbnew.In2_Cu, rede(b, '+5V'), cinco, 1)
    for d, (r, _) in DOMINIOS.items():
        ilha = retangulo(*r)
        ilha.BooleanIntersection(placa)
        for camada, nome in ((pcbnew.In1_Cu, 'In1'), (pcbnew.In2_Cu, 'In2')):
            zona(b, f'{nome} {GND_ISO[d]}', camada, rede(b, GND_ISO[d]), ilha.CloneDropTriangulation(), 0)
    for i, r in enumerate(BARREIRAS):
        proibida(b, f'isolamento {i + 1}', r)
    print('zonas criadas; a preencher...', flush=True)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(caminho, b)
    for z in b.Zones():
        if not z.GetIsRuleArea():
            camada = z.GetLayerSet().Seq()[0]
            area = z.GetFilledPolysList(camada).Area() / 1e12
            print(f'{z.GetZoneName():22} {b.GetLayerName(camada):5} {z.GetNetname().split("/")[-1]:9} preenchida {area:7.0f} mm2')


if __name__ == '__main__':
    main(sys.argv[1])
