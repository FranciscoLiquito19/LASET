"""Verifica se ainda há lugar para as vias dos SINAIS que vão ser precisas no futuro.

Para cada pino de sinal de um CI que liga a um pad do lado OPOSTO da placa, perto do CI
(por exemplo um cristal ou um condensador por baixo do MCU), essa ligação vai precisar de uma
via perto do pino. Este script conta, à volta da ponta do pino (até 3 mm), as posições livres
para uma via de 0,6 mm (folga 0,2 mm a pads, pistas e vias de outras redes, nas duas camadas
de fora), e compara duas versões da placa (antes e depois de uma etapa).

Uso (python do KiCad):
  python lugares_vias.py antes.kicad_pcb depois.kicad_pcb U3 [U4 ...]

Aviso "SEM LUGAR" ou "perdeu muito": a etapa está a ocupar espaço de que um sinal vai precisar.
É aproximado (pads como retângulos, sem verificar o caminho das pistas): serve para alertar.
Se o pino já tem uma via da mesma rede a <= 2 mm do centro do pad, diz "já tem via" (sem aviso).
"""
import math
import sys

import pcbnew

RAIO, FOLGA, ALCANCE, PASSO = 0.3, 0.2, 3.0, 0.1
JA_TEM = 2.0          # via da mesma rede a <= 2 mm do centro do pad: a ligação já tem a sua via
CAMADAS = (pcbnew.F_Cu, pcbnew.B_Cu)


def obstaculos(b):
    obst = []
    for fp in b.GetFootprints():
        for p in fp.Pads():
            if not any(p.IsOnLayer(L) for L in CAMADAS):
                continue
            bb = p.GetBoundingBox()
            obst.append(('r', (bb.GetLeft() / 1e6, bb.GetTop() / 1e6, bb.GetRight() / 1e6,
                               bb.GetBottom() / 1e6, 0), p.GetNetname()))
    for t in b.GetTracks():
        if isinstance(t, pcbnew.PCB_VIA):
            obst.append(('c', (t.GetPosition().x / 1e6, t.GetPosition().y / 1e6,
                               t.GetWidth(pcbnew.F_Cu) / 2e6), t.GetNetname()))
        elif t.GetLayer() in CAMADAS:
            obst.append(('s', (t.GetStart().x / 1e6, t.GetStart().y / 1e6, t.GetEnd().x / 1e6,
                               t.GetEnd().y / 1e6, t.GetWidth() / 2e6), t.GetNetname()))
    return obst


def dist_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


def livre(x, y, rede, obst):
    for tipo, d, n in obst:
        if n == rede:
            continue
        if tipo == 'r':
            g = math.hypot(max(d[0] - x, 0, x - d[2]), max(d[1] - y, 0, y - d[3])) - RAIO
        elif tipo == 'c':
            g = math.hypot(x - d[0], y - d[1]) - RAIO - d[2]
        else:
            g = dist_seg(x, y, *d[:4]) - RAIO - d[4]
        if g < FOLGA:
            return False
    return True


def analisar(caminho, refs):
    b = pcbnew.LoadBoard(caminho)
    obst = obstaculos(b)
    res = {}
    for ref in refs:
        ci = b.FindFootprintByReference(ref)
        lado_ci = pcbnew.F_Cu if not ci.IsFlipped() else pcbnew.B_Cu
        oposto = pcbnew.B_Cu if lado_ci == pcbnew.F_Cu else pcbnew.F_Cu
        zona = ci.GetCourtyard(pcbnew.F_CrtYd if lado_ci == pcbnew.F_Cu else pcbnew.B_CrtYd).BBox()
        zona.Inflate(pcbnew.FromMM(1.0))
        cx, cy = ci.GetPosition().x / 1e6, ci.GetPosition().y / 1e6
        for p in ci.Pads():
            n = p.GetNetname()
            if not n or n.startswith('unconnected') or n in ('GND', '+3V3', '+5V'):
                continue
            perto = [f'{fp.GetReference()}.{q.GetNumber()}' for fp in b.GetFootprints()
                     if fp.GetReference() != ref for q in fp.Pads()
                     if q.GetNetname() == n and q.IsOnLayer(oposto) and not q.IsOnLayer(lado_ci)
                     and zona.Contains(q.GetPosition())]
            x, y = p.GetPosition().x / 1e6, p.GetPosition().y / 1e6
            chave = f'{ref}.{p.GetNumber()} {n.split("/")[-1]}'
            if any(t == 'c' and m == n and math.hypot(d[0] - x, d[1] - y) <= JA_TEM for t, d, m in obst):
                res[chave] = ('via', 0, ','.join(perto))
                continue
            if not perto:
                continue
            dx, dy = cx - x, cy - y
            if abs(dx) > abs(dy):
                ix, iy = x + math.copysign(0.75, dx), y
            else:
                ix, iy = x, y + math.copysign(0.75, dy)
            melhor, conta = None, 0
            k = int(ALCANCE / PASSO)
            for i in range(-k, k + 1):
                for j in range(-k, k + 1):
                    vx, vy = ix + i * PASSO, iy + j * PASSO
                    d = math.hypot(vx - ix, vy - iy)
                    if d > ALCANCE or d < 0.45:
                        continue
                    if livre(vx, vy, n, obst):
                        conta += 1
                        melhor = d if melhor is None else min(melhor, d)
            res[chave] = (melhor, conta, ','.join(perto))
    return res


def main(antes, depois, refs):
    a, d = analisar(antes, refs), analisar(depois, refs)
    problemas = 0
    for k in a:
        ma, ca, pa = a[k]
        if ma == 'via' and not pa:
            continue                      # pino sem peça do outro lado que já tinha via: nada a ver
        md, cd, pd = d.get(k, (None, 0, ''))
        f = lambda m: '-' if m is None else ('já tem via' if m == 'via' else f'{m:.1f} mm')
        aviso = ''
        if md == 'via':
            pass
        elif md is None:
            aviso = '  <-- SEM LUGAR'
        elif cd < ca * 0.4 or (ma not in (None, 'via') and md - ma > 1.0):
            aviso = '  <-- perdeu muito'
        problemas += bool(aviso)
        print(f'{k + " -> " + pa:48s} antes: via a {f(ma):10s} ({ca:4d} lugares) | '
              f'depois: via a {f(md):10s} ({cd:4d} lugares){aviso}')
    print('ligações com aviso:', problemas)


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2], sys.argv[3:])
