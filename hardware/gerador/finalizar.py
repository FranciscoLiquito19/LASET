"""Encaminhamento completo, fanout, limpeza DRC e costura de massa (Fase 5).

Uso:  python3 finalizar.py    (depois de criticos.py)

1. Fanout de todos os pinos SMD (F.Cu e B.Cu) de alimentação e massa para In1 e In2;
2. Encaminhamento A* iterativo de todas as ligações em falta (F.Cu + B.Cu, 0 mm em In2
   para SW1/SW2/LA/VIN);
3. Limpeza automática de violações DRC (clearance, shorting, tracks_crossing, hole_clearance)
   seguida de re-encaminhamento;
4. Costura de massa (perímetro, cristais e planos isolados In1-In2).
"""
import collections
import math
import os
import re
import subprocess
import sys
import tempfile

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from comum import kicad_cli  # noqa: E402
from pcb import PCB, OX, OY, W, H, BAR_H, BAR_V, ISO  # noqa: E402
from router import Router, L_F, L_B, L_IN2, loc, mm, P  # noqa: E402

PLANOS_IN1 = {'GND', '/CAN FD/GND_CAN1', '/CAN FD/GND_CAN2', '/RS485 e RS232/GND_485', '/PWM isolado/GND_PWM'}
PLANOS_IN2 = {'+3V3', '+5V'} | (PLANOS_IN1 - {'GND'})
PROIB_IN2 = {'/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA', 'VIN',
             '/Alimentação/CSA', '/Alimentação/CSB', '/Ethernet/TXP', '/Ethernet/TXN',
             '/Ethernet/RXP', '/Ethernet/RXN', 'ETH_REF_CLK', '/Ethernet/REF_CLK_PHY',
             '/Microcontrolador/OSC_IN', '/Microcontrolador/OSC_OUT', '/Ethernet/XI', '/Ethernet/XO'}


def zona_contem(b, camada, rede, x, y):
    pt = P(x, y)
    for z in b.Zones():
        if z.GetIsRuleArea():
            continue
        if z.GetLayer() == camada and z.GetNetname() == rede:
            polys = z.GetFilledPolysList(camada) if hasattr(z, 'GetFilledPolysList') else z.FilledPolysList()
            if polys.Contains(pt):
                return True
    return False


def fanout_planos(b, rt):
    """Coloca vias de fanout (fora de pads SMD) para todos os pinos SMD ligados a planos interiores."""
    # Pads térmicos (mesmo número de pad com PTH e SMD) já ligam ao plano
    termicos = set()
    for f in b.GetFootprints():
        nums = collections.defaultdict(set)
        for p in f.Pads():
            nums[p.GetNumber()].add(p.GetAttribute())
        for n, ats in nums.items():
            if pcbnew.PAD_ATTRIB_PTH in ats and pcbnew.PAD_ATTRIB_SMD in ats:
                termicos.add((f.GetReference(), n))

    # Vias já existentes por rede
    vias_net = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vias_net[t.GetNetname()].append(loc(t.GetPosition()))

    n_vias = 0
    for f in b.GetFootprints():
        ref = f.GetReference()
        if ref.startswith('FID'):
            continue
        for p in f.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or (ref, p.GetNumber()) in termicos:
                continue
            rede = p.GetNetname()
            if rede not in PLANOS_IN1 and rede not in PLANOS_IN2:
                continue
            px, py = loc(p.GetPosition())
            li = L_B if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else L_F
            # Verificar se há plano interior desta rede mesmo por baixo
            tem_p = (rede in PLANOS_IN1 and zona_contem(b, pcbnew.In1_Cu, rede, px, py)) or \
                    (rede in PLANOS_IN2 and zona_contem(b, pcbnew.In2_Cu, rede, px, py))
            if not tem_p:
                continue
            # Já tem uma via muito perto da mesma rede (< 1,2 mm) ligada?
            if any(math.hypot(vx - px, vy - py) < 0.8 for vx, vy in vias_net[rede]):
                continue
            nc = p.GetNetCode()
            net = p.GetNet()
            # Procurar posição livre mais próxima para via (0,45 / 0,22 mm)
            feito = False
            for r in (0.7, 0.9, 1.1, 1.3, 1.6, 2.0):
                for k in range(12):
                    ang = k * math.pi / 6.0
                    vx, vy = px + r * math.cos(ang), py + r * math.sin(ang)
                    if rt.can_place_via(nc, vx, vy, d=0.45, clear=0.16, allow_smd=False):
                        # Verificar que o plano também existe em (vx, vy)
                        if (rede in PLANOS_IN1 and zona_contem(b, pcbnew.In1_Cu, rede, vx, vy)) or \
                           (rede in PLANOS_IN2 and zona_contem(b, pcbnew.In2_Cu, rede, vx, vy)):
                            rt.add_via(net, vx, vy, d=0.45, furo=0.22)
                            rt.add_track(net, li, 0.22, [(px, py), (vx, vy)])
                            vias_net[rede].append((vx, vy))
                            n_vias += 1
                            feito = True
                            break
                if feito:
                    break
    print(f'  fanout: {n_vias} novas vias para planos interiores')
    return n_vias


def pares_em_falta(b):
    """Calcula ligações em falta (pares de terminais de componentes desconexos) por rede."""
    # Usar Union-Find sobre os nós (pads, extremos de pistas, vias) de cada rede
    nets = {n.GetNetname(): n for n in b.GetNetsByName().values()}
    # Agrupar pads por rede
    pads_net = collections.defaultdict(list)
    for f in b.GetFootprints():
        for p in f.Pads():
            n = p.GetNetname()
            if not n or n.startswith('unconnected-'):
                continue
            px, py = loc(p.GetPosition())
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                ls = (L_F, L_B)
            else:
                ls = (L_B,) if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else (L_F,)
            pads_net[n].append((px, py, ls, f.GetReference(), p.GetNumber()))

    # Arestas já existentes (pistas, vias, e zonas preenchidas)
    tracks_net = collections.defaultdict(list)
    vias_net = collections.defaultdict(list)
    for t in b.GetTracks():
        n = t.GetNetname()
        if not n:
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            vias_net[n].append(loc(t.GetPosition()))
        else:
            L = t.GetLayer()
            if L in (pcbnew.F_Cu, pcbnew.B_Cu):
                li = L_F if L == pcbnew.F_Cu else L_B
                tracks_net[n].append((loc(t.GetStart()), loc(t.GetEnd()), li))

    faltam = []
    for n, ps in pads_net.items():
        if len(ps) < 2:
            continue
        # Nós: cada pad + cada via + cada extremo de pista
        nos = []
        for px, py, ls, ref, pin in ps:
            nos.append((px, py, ls, True, f'{ref}.{pin}'))
        for vx, vy in vias_net[n]:
            nos.append((vx, vy, (L_F, L_B), False, 'via'))
        for (x0, y0), (x1, y1), li in tracks_net[n]:
            nos.append((x0, y0, (li,), False, 't'))
            nos.append((x1, y1, (li,), False, 't'))

        M = len(nos)
        pai = list(range(M))

        def find(i):
            while pai[i] != i:
                pai[i] = pai[pai[i]]
                i = pai[i]
            return i

        def union(i, j):
            ri, rj = find(i), find(j)
            if ri != rj:
                pai[ri] = rj

        # Unir extremos da mesma pista
        base_t = len(ps) + len(vias_net[n])
        for k in range(len(tracks_net[n])):
            union(base_t + 2 * k, base_t + 2 * k + 1)

        # Unir nós espacialmente coincidentes na mesma camada (< 0,35 mm)
        for i in range(M):
            xi, yi, lsi, _, _ = nos[i]
            for j in range(i + 1, M):
                xj, yj, lsj, _, _ = nos[j]
                if abs(xi - xj) < 0.35 and abs(yi - yj) < 0.35:
                    if (lsi[0] in lsj) or (len(lsi) > 1) or (len(lsj) > 1):
                        if math.hypot(xi - xj, yi - yj) < 0.35:
                            union(i, j)

        # Unir todos os nós ligados a um plano interior da mesma rede (vias + PTH dentro da zona)
        if n in PLANOS_IN1 or n in PLANOS_IN2:
            no_plano = []
            for i in range(len(ps) + len(vias_net[n])):
                xi, yi, lsi, _, _ = nos[i]
                if len(lsi) == 2:  # via ou PTH
                    if (n in PLANOS_IN1 and zona_contem(b, pcbnew.In1_Cu, n, xi, yi)) or \
                       (n in PLANOS_IN2 and zona_contem(b, pcbnew.In2_Cu, n, xi, yi)):
                        no_plano.append(i)
            for k in range(1, len(no_plano)):
                union(no_plano[0], no_plano[k])

        # Agrupar pads por componente conexo
        comps = collections.defaultdict(list)
        for i in range(len(ps)):
            comps[find(i)].append(i)
        if len(comps) <= 1:
            continue

        # Árvore geradora mínima entre os componentes conexos (usando todos os nós do componente!)
        nos_comp = collections.defaultdict(list)
        for i in range(M):
            r = find(i)
            if r in comps:
                nos_comp[r].append(i)
        cids = list(comps.keys())
        ligados = {cids[0]}
        rest = set(cids[1:])
        while rest:
            melhor = None
            for c1 in ligados:
                for c2 in rest:
                    for i in nos_comp[c1]:
                        xi, yi, lsi, _, _ = nos[i]
                        for j in nos_comp[c2]:
                            xj, yj, lsj, _, _ = nos[j]
                            d = math.hypot(xi - xj, yi - yj)
                            if melhor is None or d < melhor[0]:
                                melhor = (d, c2, (xi, yi), lsi[0], (xj, yj), lsj[0])
            d, c2, p0, l0, p1, l1 = melhor
            faltam.append((d, n, nets[n], p0, l0, p1, l1))
            ligados.add(c2)
            rest.remove(c2)

    faltam.sort(key=lambda x: x[0])
    return faltam


def _limpar_drc_worker():
    """Executa a remoção de itens com violação DRC num processo isolado (bug SWIG após Remove)."""
    with tempfile.TemporaryDirectory() as d:
        rpt = os.path.join(d, 'drc.rpt')
        subprocess.run([kicad_cli(), 'pcb', 'drc', '--format', 'report', '-o', rpt, PCB], capture_output=True)
        txt = open(rpt, encoding='utf-8', errors='replace').read() if os.path.exists(rpt) else ''
    maus = set()
    for bloco in re.split(r'\n(?=\[)', txt):
        if not re.match(r'\[(clearance|shorting_items|hole_clearance|hole_to_hole|tracks_crossing|'
                        r'copper_edge_clearance|via_dangling|track_dangling)\]', bloco):
            continue
        for x, y in re.findall(r'@\(([\d.]+) mm, ([\d.]+) mm\): (?:Via|Track)', bloco):
            maus.add((round(float(x), 2), round(float(y), 2)))
    if not maus:
        print('REM:0')
        return
    b = pcbnew.LoadBoard(PCB)
    n = 0
    for it in list(b.GetTracks()):
        if it.IsLocked():
            continue
        if it.Type() == pcbnew.PCB_VIA_T:
            q = it.GetPosition()
            c1 = (round(pcbnew.ToMM(q.x), 2), round(pcbnew.ToMM(q.y), 2))
            if c1 in maus:
                b.Remove(it)
                n += 1
        else:
            s, e = it.GetStart(), it.GetEnd()
            c1 = (round(pcbnew.ToMM(s.x), 2), round(pcbnew.ToMM(s.y), 2))
            c2 = (round(pcbnew.ToMM(e.x), 2), round(pcbnew.ToMM(e.y), 2))
            if c1 in maus or c2 in maus:
                b.Remove(it)
                n += 1
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print(f'REM:{n}')


def limpar_drc():
    r = subprocess.run([sys.executable, os.path.abspath(__file__), '--limpar'],
                       capture_output=True, text=True, check=True)
    m = re.search(r'REM:(\d+)', r.stdout)
    return int(m.group(1)) if m else 0


def costura_massa(b, rt):
    """Coloca vias de costura de massa no perímetro e nos planos isolados (In1 <-> In2)."""
    nets = {n.GetNetname(): n for n in b.GetNetsByName().values()}
    n_gnd = nets['GND']
    nc_gnd = n_gnd.GetNetCode()
    nv = 0
    # Perímetro lógico (a cada 6 mm, respeitando margens e isolamento)
    pontos = []
    for x in range(8, 64, 6):
        pontos.append((float(x), 1.5))
    for y in range(10, 50, 6):
        pontos.append((1.5, float(y)))
    # À volta dos cristais Y1 e Y2
    for x, y in ((44.0, 30.0), (48.0, 30.0), (44.0, 34.0), (48.0, 34.0), (44.0, 39.0), (48.0, 39.0)):
        pontos.append((x, y))
    for x, y in pontos:
        if zona_contem(b, pcbnew.In1_Cu, 'GND', x, y) and rt.can_place_via(nc_gnd, x, y, d=0.5, clear=0.25, allow_smd=False):
            rt.add_via(n_gnd, x, y, d=0.5, furo=0.25)
            nv += 1
    # Costura In1 <-> In2 nos 4 lados isolados
    massas = {
        'CAN1': '/CAN FD/GND_CAN1',
        'CAN2': '/CAN FD/GND_CAN2',
        '485':  '/RS485 e RS232/GND_485',
        'PWM':  '/PWM isolado/GND_PWM',
    }
    for d, (x0, y0, x1, y1) in ISO.items():
        nm = massas[d]
        net = nets[nm]
        nc = net.GetNetCode()
        x = x0 + 1.5
        while x < x1 - 1.5:
            y = y0 + 1.5
            while y < y1 - 1.5:
                if zona_contem(b, pcbnew.In1_Cu, nm, x, y) and zona_contem(b, pcbnew.In2_Cu, nm, x, y):
                    if rt.can_place_via(nc, x, y, d=0.5, clear=0.25, allow_smd=False):
                        rt.add_via(net, x, y, d=0.5, furo=0.25)
                        nv += 1
                y += 4.5
            x += 4.5
    print(f'  costura: {nv} vias de massa colocadas')


def main():
    # 1. Limpeza inicial de eventuais violações das fases 3/4
    for v in range(3):
        n = limpar_drc()
        if n == 0:
            break
        print(f'limpeza inicial {v + 1}: removidos {n} itens com violação')

    # 2. Fanout de planos
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)
    fanout_planos(b, rt)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)

    # 3. Rondas de encaminhamento A* + limpeza DRC
    for ronda, (w, cl, mv, mrg, usa_in2) in enumerate([
        (0.16, 0.15, 3, 14.0, False),
        (0.15, 0.15, 5, 22.0, False),
        (0.15, 0.15, 6, 30.0, True),
        (0.15, 0.15, 6, 35.0, True),
    ], 1):
        b = pcbnew.LoadBoard(PCB)
        rt = Router(b)
        faltam = pares_em_falta(b)
        print(f'=== Ronda {ronda} (w={w}, cl={cl}, In2={usa_in2}): {len(faltam)} ligações em falta ===')
        if not faltam:
            break
        feitos = 0
        for d, nome, net, p0, l0, p1, l1 in faltam:
            wn = w
            cln = cl
            if nome in ('+5V', '/Alimentação/5V_PRE'):
                wn = max(w, 0.25)
            elif nome in ('/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA', 'VIN'):
                wn = max(w, 0.22)
            camadas = (L_F, L_B, L_IN2) if (usa_in2 and nome not in PROIB_IN2) else (L_F, L_B)
            ok = rt.route(net, p0, l0, p1, l1, width=wn, clear=cln, via_d=0.45, via_drill=0.22,
                          max_vias=mv, allow_layers=camadas, margin=mrg, max_nodes=60000)
            if not ok and wn > 0.15:
                ok = rt.route(net, p0, l0, p1, l1, width=0.15, clear=0.15, via_d=0.45, via_drill=0.22,
                              max_vias=mv, allow_layers=camadas, margin=mrg + 6.0, max_nodes=80000)
            if ok:
                feitos += 1
        print(f'  encaminhadas {feitos} / {len(faltam)}')
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        pcbnew.SaveBoard(PCB, b)
        for v in range(3):
            rem = limpar_drc()
            if rem == 0:
                break
            print(f'  DRC limpeza {v + 1}: removidos {rem} itens')

    # 4. Costura de massa
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)
    costura_massa(b, rt)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    for v in range(2):
        rem = limpar_drc()
        if rem == 0:
            break
        print(f'  DRC pós-costura {v + 1}: removidos {rem} itens')
    print('ok: finalizar.py concluído')


if __name__ == '__main__':
    if '--limpar' in sys.argv:
        _limpar_drc_worker()
    else:
        main()
