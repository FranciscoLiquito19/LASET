"""Mede quanto do anel de cada via de massa ou de alimentação assenta no plano da sua rede (In1 ou In2).

Regra (docs/passagem_pcb_v2.md, secção 3): vias de plano com ≥ 75 % do anel no cobre do plano. O DRC não avisa
disto: uma via meio fora do plano passa, mas liga mal.

Para cada via de uma rede com plano, conta os pontos do anel (entre o furo e o bordo da via) que caem em cobre da
mesma rede. Só conta o pedaço PRINCIPAL do plano (o de maior área). As ilhas soltas não contam: por exemplo, os
discos de +3V3 à volta de (123,5; 130,2) e (118,4; 143,87), que ficam dentro da região +5V da In2 e não ligam a nada.

As vias abaixo do limite são mostradas uma a uma, com a indicação de como chegam ao plano:
  - «liga por pista»: há caminho de cobre em F.Cu ou B.Cu até a uma via boa da mesma rede. Não é problema;
  - «SEM caminho»: a via só conta com a parte do anel que assenta no plano (0 % = não liga). É preciso corrigir.

As zonas são cheias em memória; o ficheiro não é alterado.

Uso (python do KiCad):  python anel.py placa.kicad_pcb [limite em %, 75 por omissão]
"""
import math
import sys
import pcbnew

mm, fm = pcbnew.ToMM, pcbnew.FromMM
INTERIORES = (pcbnew.In1_Cu, pcbnew.In2_Cu)
FORA = (pcbnew.F_Cu, pcbnew.B_Cu)
curto = lambda n: n.split('/')[-1]


def pedaco_principal(z, camada):
    """O maior pedaço cheio da zona, com os furos (Unfracture junta os cortes de largura zero)."""
    s = pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(camada)); s.Unfracture()
    if not s.OutlineCount():
        return None, 0
    area = lambda i: abs(s.Outline(i).Area()) - sum(abs(s.Hole(i, h).Area()) for h in range(s.HoleCount(i)))
    i = max(range(s.OutlineCount()), key=area)
    q = pcbnew.SHAPE_POLY_SET(); q.AddOutline(s.Outline(i))
    for h in range(s.HoleCount(i)):
        q.AddHole(s.Hole(i, h))
    return q, area(i)


def percentagem(via, plano):
    p = via.GetPosition(); r0, r1 = via.GetDrillValue() / 2, via.GetWidth(pcbnew.F_Cu) / 2; total = dentro = 0
    for r in (r0 + (r1 - r0) * .17, (r0 + r1) / 2, r0 + (r1 - r0) * .83, r1 + fm(.02)):
        for i in range(72):
            total += 1
            dentro += plano.Contains(pcbnew.VECTOR2I(int(p.x + r * math.cos(i * math.pi / 36)), int(p.y + r * math.sin(i * math.pi / 36))))
    return 100 * dentro / total


def via_boa_por_pista(b, via, boas):
    """Segue o cobre de F.Cu e B.Cu (pistas, pads, zonas) e as vias a partir desta, sem usar os planos interiores.

    Compara as formas uma a uma. O GetConnectedItems() do KiCad não serve: devolve a rede toda, planos incluídos.
    Devolve (posição da via boa mais próxima em número de passos, comprimento de pista até lá) ou None."""
    n = via.GetNetname(); itens = [(t, 'via' if t.GetClass() == 'PCB_VIA' else 'pista') for t in b.GetTracks() if t.GetNetname() == n]
    itens += [(p, 'pad') for f in b.GetFootprints() for p in f.Pads() if p.GetNetname() == n]
    itens += [(z, 'zona') for z in b.Zones() if not z.GetIsRuleArea() and z.GetNetname() == n and any(z.IsOnLayer(L) for L in FORA)]
    forma = lambda o, k, L: o.GetFilledPolysList(L) if k == 'zona' else o.GetEffectiveShape(L)

    def tocam(x, y):
        for L in FORA:
            if x[0].IsOnLayer(L) and y[0].IsOnLayer(L) and x[0].GetBoundingBox().Intersects(y[0].GetBoundingBox()):
                g, h = (x, y) if x[1] == 'zona' else (y, x)      # a forma de uma zona só sabe chocar com as outras
                if h[1] != 'zona' and forma(*g, L).Collide(forma(*h, L), 0):
                    return True
        return False

    fila = [((via, 'via'), 0.0)]; resto = [x for x in itens if x[0].m_Uuid.AsString() != via.m_Uuid.AsString()]
    while fila:
        fila.sort(key=lambda x: x[1]); atual, d = fila.pop(0)
        if atual[1] == 'via' and atual[0].m_Uuid.AsString() in boas:
            return atual[0].GetPosition(), d
        viz = [x for x in resto if tocam(atual, x)]; resto = [x for x in resto if all(x is not v for v in viz)]
        fila += [(x, d + (mm(x[0].GetLength()) if x[1] == 'pista' else 0)) for x in viz]
    return None


def main(placa, limite):
    b = pcbnew.LoadBoard(placa)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    planos = {}
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        for L in INTERIORES:
            if z.IsOnLayer(L):
                q, a = pedaco_principal(z, L)
                if q and a > planos.get((z.GetNetname(), L), (None, 0))[1]:
                    planos[z.GetNetname(), L] = (q, a)
    medidas = []
    for t in b.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            v = [(percentagem(t, planos[t.GetNetname(), L][0]), b.GetLayerName(L)) for L in INTERIORES if (t.GetNetname(), L) in planos]
            if v:
                medidas.append((*max(v), t))
    boas = {t.m_Uuid.AsString() for v, _, t in medidas if v >= limite}
    fora = sorted((m for m in medidas if m[0] < limite), key=lambda m: m[0]); soltas = 0
    for v, camada, t in fora:
        p = t.GetPosition(); q = via_boa_por_pista(b, t, boas); soltas += q is None
        como = f'liga por pista à via ({mm(q[0].x):.2f}; {mm(q[0].y):.2f}), a cerca de {q[1]:.1f} mm de cobre' if q else 'SEM caminho por pista até outra via boa'
        print(f'{v:4.0f}%  {curto(t.GetNetname()):9s} ({mm(p.x):.2f}; {mm(p.y):.2f})  {camada:4s} {como}')
    print(f'vias de redes com plano: {len(medidas)} | abaixo de {limite:g}%: {len(fora)} | destas, sem caminho por pista: {soltas}')


if __name__ == '__main__':
    main(sys.argv[1], float(sys.argv[2]) if len(sys.argv) > 2 else 75)
