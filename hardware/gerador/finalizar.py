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
import json
import math
import os
import subprocess
import sys
import tempfile
import time

import numpy as np
import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from comum import kicad_cli  # noqa: E402
from pcb import PCB, OX, OY, W, H, BAR_H, BAR_V, ISO  # noqa: E402
from router import Router, L_F, L_B, L_IN2, loc, mm, P  # noqa: E402

PLANOS_IN1 = {
    'GND', '/CAN FD/GND_CAN1', '/CAN FD/GND_CAN2', '/RS485 e RS232/GND_485',
    '/PWM isolado/GND_PWM', '/Ethernet/CHASSIS',
}
PLANOS_IN2 = {'+3V3', '+5V'} | (PLANOS_IN1 - {'GND'})
PROIB_IN2 = {
    'GND', '+5V', '+3V3', 'VIN', '/VIN_RAW', '/VIN_F',
    '/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/SW3', '/Alimentação/LA', '/Alimentação/5V_PRE',
    '/Alimentação/HO1', '/Alimentação/LO1', '/Alimentação/HO2', '/Alimentação/LO2',
    '/Alimentação/HB1', '/Alimentação/HB2', '/Alimentação/CSA', '/Alimentação/CSB', '/Alimentação/VCC',
    '/Microcontrolador/VDDA', '/Microcontrolador/VCAP',
    '/Ethernet/TXP', '/Ethernet/TXN', '/Ethernet/RXP', '/Ethernet/RXN',
    'ETH_REF_CLK', '/Ethernet/REF_CLK_PHY', '/Ethernet/CHASSIS',
    'ETH_RXD0', 'ETH_RXD1', 'ETH_CRS_DV', 'ETH_TX_EN', 'ETH_TXD0', 'ETH_TXD1', 'ETH_MDC', 'ETH_MDIO',
    '/Microcontrolador/OSC_IN', '/Microcontrolador/OSC_OUT', '/Ethernet/XI', '/Ethernet/XO',
    '/CAN FD/CANH1', '/CAN FD/CANL1', '/CAN FD/CANH2', '/CAN FD/CANL2',
    'CAN1_TX', 'CAN1_RX', 'CAN2_TX', 'CAN2_RX',
    '/RS485 e RS232/RS485_A', '/RS485 e RS232/RS485_B',
    '/RS485 e RS232/C1N', '/RS485 e RS232/C1P', '/RS485 e RS232/C2N', '/RS485 e RS232/C2P',
}


def proibido_in2(nome):
    if nome in PROIB_IN2 or nome.startswith('unconnected-'):
        return True
    curto = nome.rsplit('/', 1)[-1]
    return curto.startswith(('VISO', 'GND', 'VPU', 'SPI')) or 'SPI' in curto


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


def _caixas_smd(b):
    out = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                bb = p.GetBoundingBox()
                out.append((
                    pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY,
                    pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY,
                    p.GetNetCode(),
                ))
    return out


def _via_livre_hole(rt, nc, vx, vy, smd_boxes, d=0.45, drill=0.20, clear=0.16):
    if not rt.can_place_via(nc, vx, vy, d=d, clear=clear, allow_smd=False):
        return False
    r_hole = drill / 2.0 + 0.27
    for x0, y0, x1, y1, pnc in smd_boxes:
        if pnc == nc:
            continue
        dx = max(0.0, x0 - vx, vx - x1)
        dy = max(0.0, y0 - vy, vy - y1)
        if math.hypot(dx, dy) < r_hole:
            return False
    return True


def fanout_planos(b, rt, lock_new=False, max_r=4.40, only_nets=None, out_objs=None, quiet=False):
    """Coloca vias de fanout (0,45 / 0,20 mm, respeitando hole_clearance) para planos interiores."""
    termicos = set()
    for f in b.GetFootprints():
        nums = collections.defaultdict(set)
        for p in f.Pads():
            nums[p.GetNumber()].add(p.GetAttribute())
        for n, ats in nums.items():
            if pcbnew.PAD_ATTRIB_PTH in ats and pcbnew.PAD_ATTRIB_SMD in ats:
                termicos.add((f.GetReference(), n))

    vias_net = collections.defaultdict(list)
    trk_pts = collections.defaultdict(list)
    for t in b.GetTracks():
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            vias_net[n].append(loc(t.GetPosition()))
        else:
            L = t.GetLayer()
            if L in (pcbnew.F_Cu, pcbnew.B_Cu):
                li = L_F if L == pcbnew.F_Cu else L_B
                trk_pts[(n, li)].append(loc(t.GetStart()))
                trk_pts[(n, li)].append(loc(t.GetEnd()))

    smd_boxes = _caixas_smd(b)
    n_vias = 0
    raios = tuple(r for r in (0.55, 0.72, 0.90, 1.10, 1.35, 1.65, 2.00, 2.50, 3.10, 3.80, 4.40) if r <= max_r + 1e-6)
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
            if only_nets is not None and rede not in only_nets:
                continue
            px, py = loc(p.GetPosition())
            li = L_B if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else L_F
            # Só saltar se o pad já tiver via sobreposta (< 0,25 mm) ou pista ligada (< 0,20 mm)
            if any(math.hypot(vx - px, vy - py) < 0.25 for vx, vy in vias_net[rede]):
                continue
            if any(math.hypot(tx - px, ty - py) < 0.20 for tx, ty in trk_pts[(rede, li)]):
                continue
            nc = p.GetNetCode()
            net = p.GetNet()
            feito = False
            for w_fan, cl_fan in ((0.15, 0.16), (0.15, 0.15)):
                w_f, cl_f = _params_rede(rede, w_fan, cl_fan)
                for r in raios:
                    for k in range(16):
                        ang = k * math.pi / 8.0
                        vx, vy = round(px + r * math.cos(ang), 2), round(py + r * math.sin(ang), 2)
                        if not _via_livre_hole(rt, nc, vx, vy, smd_boxes, d=0.45, drill=0.20, clear=max(0.16, cl_f)):
                            continue
                        ok_p = (rede in PLANOS_IN1 and zona_contem(b, pcbnew.In1_Cu, rede, vx, vy)) or \
                               (rede in PLANOS_IN2 and zona_contem(b, pcbnew.In2_Cu, rede, vx, vy))
                        if not ok_p:
                            continue
                        if rt.route(net, (px, py), li, (vx, vy), li, width=w_f, clear=cl_f, max_vias=0,
                                    allow_layers=(li,), margin=4.5, max_nodes=5000, locked=lock_new, out_objs=out_objs):
                            rt.add_via(net, vx, vy, d=0.45, furo=0.20, locked=lock_new, out_objs=out_objs)
                            vias_net[rede].append((vx, vy))
                            trk_pts[(rede, li)].extend([(px, py), (vx, vy)])
                            n_vias += 1
                            feito = True
                            break
                    if feito:
                        break
                if feito:
                    break
    if not quiet:
        print(f'  fanout: {n_vias} novas vias para planos interiores')
    return n_vias


def ligar_planos_vias(b, rt, only_nets=None, out_objs=None, quiet=False):
    """Liga pads SMD de planos ainda em falta a vias existentes da mesma rede na própria camada (0 vias)."""
    planos_nets = PLANOS_IN1 | PLANOS_IN2
    vias_by_net = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            nm_t = t.GetNetname()
            if only_nets is None or nm_t in only_nets:
                vias_by_net[nm_t].append(loc(t.GetPosition()))
    faltam = pares_em_falta(b, only_nets=only_nets)
    feitos = 0
    vistos = set()
    for _, nm, net, p0, l0, p1, l1 in faltam:
        if nm not in planos_nets:
            continue
        vs = vias_by_net.get(nm)
        if not vs:
            continue
        wn, cln = _params_rede(nm, 0.15, 0.15)
        for pt, ll in ((p0, l0), (p1, l1)):
            key = (nm, ll, round(pt[0], 2), round(pt[1], 2))
            if key in vistos:
                continue
            vistos.add(key)
            cands = sorted(vs, key=lambda v: math.hypot(v[0] - pt[0], v[1] - pt[1]))[:6]
            for vx, vy in cands:
                if math.hypot(vx - pt[0], vy - pt[1]) < 0.25:
                    break
                if rt.route(net, pt, ll, (vx, vy), ll, width=wn, clear=cln, max_vias=0,
                            allow_layers=(ll,), margin=14.0, max_nodes=50000, out_objs=out_objs):
                    feitos += 1
                    break
    if feitos and not quiet:
        print(f'  planos->vias existentes: {feitos} ligações (0 vias)')
    return feitos


def fugas_cis(b, rt):
    """Cria troços ortogonais curtos (desbloqueados) em CIs de passo fino para desbloquear A*."""
    from router import NX, NY, STEP
    trk_pts = collections.defaultdict(list)
    for t in b.GetTracks():
        if t.Type() != pcbnew.PCB_VIA_T:
            L = t.GetLayer()
            if L in (pcbnew.F_Cu, pcbnew.B_Cu):
                li = L_F if L == pcbnew.F_Cu else L_B
                n = t.GetNetname()
                trk_pts[(n, li)].append(loc(t.GetStart()))
                trk_pts[(n, li)].append(loc(t.GetEnd()))
    n_fug = 0
    for ref in ('U1', 'U3', 'U4', 'U2', 'U8', 'U11', 'D10', 'U5', 'U6', 'U7', 'U14'):
        f = b.FindFootprintByReference(ref)
        if not f:
            continue
        fx, fy = loc(f.GetPosition())
        for p in f.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            n = p.GetNetname()
            if not n or n.startswith('unconnected-') or n in PLANOS_IN1 or n in PLANOS_IN2:
                continue
            li = L_B if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else L_F
            px, py = loc(p.GetPosition())
            if any(math.hypot(tx - px, ty - py) < 0.20 for tx, ty in trk_pts[(n, li)]):
                continue
            dx, dy = px - fx, py - fy
            if abs(dx) >= abs(dy):
                ux, uy = (1.0 if dx >= 0 else -1.0), 0.0
            else:
                ux, uy = 0.0, (1.0 if dy >= 0 else -1.0)
            nc = p.GetNetCode()
            for L_esc in (0.90, 0.75, 0.62):
                tx, ty = round(px + ux * L_esc, 2), round(py + uy * L_esc, 2)
                ix, iy = int(round(tx / STEP)), int(round(ty / STEP))
                if not (2 <= ix < NX - 2 and 2 <= iy < NY - 2):
                    continue
                sub = rt.grid[li, iy - 2:iy + 3, ix - 2:ix + 3]
                if np.all((sub == -1) | (sub == nc)):
                    mx, my = round(px + ux * L_esc * 0.6, 2), round(py + uy * L_esc * 0.6, 2)
                    imx, imy = int(round(mx / STEP)), int(round(my / STEP))
                    subm = rt.grid[li, imy - 1:imy + 2, imx - 1:imx + 2]
                    if np.all((subm == -1) | (subm == nc)):
                        rt.add_track(p.GetNet(), li, 0.15, [(px, py), (tx, ty)], locked=False)
                        trk_pts[(n, li)].extend([(px, py), (tx, ty)])
                        n_fug += 1
                        break
    print(f'  fugas CIs: {n_fug} saídas ortogonais colocadas')
    return n_fug


def pares_em_falta(b, only_nets=None):
    """Calcula ligações em falta (pares de terminais de componentes desconexos) por rede."""
    # Usar Union-Find sobre os nós (pads, extremos de pistas, vias) de cada rede
    nets = {n.GetNetname(): n for n in b.GetNetsByName().values()}
    # Agrupar pads por rede
    pads_net = collections.defaultdict(list)
    for f in b.GetFootprints():
        for p in f.Pads():
            n = p.GetNetname()
            if not n or (only_nets is not None and n not in only_nets):
                continue
            px, py = loc(p.GetPosition())
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
                ls = (L_F, L_B, L_IN2)
            else:
                ls = (L_B,) if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else (L_F,)
            pads_net[n].append((px, py, ls, f.GetReference(), p.GetNumber()))

    # Arestas já existentes (pistas, vias, e zonas preenchidas)
    tracks_net = collections.defaultdict(list)
    vias_net = collections.defaultdict(list)
    cam_map = {pcbnew.F_Cu: L_F, pcbnew.B_Cu: L_B, pcbnew.In2_Cu: L_IN2}
    for t in b.GetTracks():
        n = t.GetNetname()
        if not n or (only_nets is not None and n not in only_nets):
            continue
        if t.Type() == pcbnew.PCB_VIA_T:
            vias_net[n].append(loc(t.GetPosition()))
        else:
            L = t.GetLayer()
            if L in cam_map:
                tracks_net[n].append((loc(t.GetStart()), loc(t.GetEnd()), cam_map[L]))

    faltam = []
    for n, ps in pads_net.items():
        if len(ps) < 2:
            continue
        # Nós: cada pad + cada via + cada extremo de pista
        nos = []
        for px, py, ls, ref, pin in ps:
            nos.append((px, py, ls, True, f'{ref}.{pin}'))
        for vx, vy in vias_net[n]:
            nos.append((vx, vy, (L_F, L_B, L_IN2), False, 'via'))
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

        # Unir nós ligados ao mesmo polígono conexo de um plano interior (deteta ilhas partidas em In2!)
        if n in PLANOS_IN1 or n in PLANOS_IN2:
            sub_polys = []
            for z in b.Zones():
                if z.GetIsRuleArea() or z.GetNetname() != n:
                    continue
                L_z = z.GetLayer()
                if (L_z == pcbnew.In1_Cu and n in PLANOS_IN1) or (L_z == pcbnew.In2_Cu and n in PLANOS_IN2):
                    polys = z.GetFilledPolysList(L_z) if hasattr(z, 'GetFilledPolysList') else z.FilledPolysList()
                    n_out = polys.OutlineCount()
                    if n_out <= 1:
                        sub_polys.append(polys)
                    else:
                        for k_out in range(n_out):
                            sub_polys.append(polys.Subset(k_out, k_out + 1))
            por_ilha = collections.defaultdict(list)
            for i in range(len(ps) + len(vias_net[n])):
                xi, yi, lsi, _, _ = nos[i]
                if len(lsi) >= 2:  # via ou PTH
                    pt = P(xi, yi)
                    for idx_sp, sp in enumerate(sub_polys):
                        if sp.Contains(pt):
                            por_ilha[idx_sp].append(i)
            for idxs in por_ilha.values():
                for k in range(1, len(idxs)):
                    union(idxs[0], idxs[k])

        # Agrupar pads por componente conexo
        comps = collections.defaultdict(list)
        for i in range(len(ps)):
            comps[find(i)].append(i)
        if len(comps) <= 1:
            continue

        # Árvore geradora mínima entre os componentes conexos (preferindo camada comum e ligação direta a pads)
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
                        xi, yi, lsi, pad_i, _ = nos[i]
                        for j in nos_comp[c2]:
                            xj, yj, lsj, pad_j, _ = nos[j]
                            d = math.hypot(xi - xj, yi - yj)
                            comum = [L for L in (L_B, L_F, L_IN2) if L in lsi and L in lsj]
                            if n in PLANOS_IN1 or n in PLANOS_IN2:
                                score = d + (6.0 if not comum else (-0.8 if (pad_i or pad_j) else 0.0))
                            else:
                                bonus_via = -3.0 if (d >= 10.0 and (len(lsi) >= 2 or len(lsj) >= 2)) else 0.0
                                score = d + bonus_via - (0.8 if (comum and (pad_i or pad_j)) else 0.0)
                            if melhor is None or score < melhor[0]:
                                if comum:
                                    l0 = l1 = comum[0]
                                else:
                                    l0, l1 = lsi[0], lsj[0]
                                melhor = (score, d, c2, (xi, yi), l0, (xj, yj), l1)
            _, d, c2, p0, l0, p1, l1 = melhor
            faltam.append((d, n, nets[n], p0, l0, p1, l1))
            ligados.add(c2)
            rest.remove(c2)

    faltam.sort(key=lambda x: x[0])
    return faltam


def _limpar_drc_worker():
    """Remove itens desbloqueados com violação DRC num processo isolado (JSON + UUID)."""
    with tempfile.TemporaryDirectory() as d:
        rpt = os.path.join(d, 'drc.json')
        subprocess.run([kicad_cli(), 'pcb', 'drc', '--format', 'json', '--severity-all', '-o', rpt, PCB],
                       capture_output=True)
        if not os.path.exists(rpt):
            print('REM:0')
            return
        data = json.load(open(rpt, encoding='utf-8'))

    b = pcbnew.LoadBoard(PCB)
    por_uuid = {str(it.m_Uuid.AsString()): it for it in b.GetTracks()}
    geom_tipos = {
        'clearance', 'shorting_items', 'hole_clearance', 'hole_to_hole',
        'holes_co_located', 'tracks_crossing', 'copper_edge_clearance', 'items_not_allowed',
    }
    dang_tipos = {'track_dangling', 'via_dangling'}

    def _prioridade_remocao(it):
        # Preferir remover primeiro pistas (e as mais curtas), só depois vias
        if it.Type() == pcbnew.PCB_VIA_T:
            return (1, 0.0)
        return (0, pcbnew.ToMM(it.GetLength()))

    remover = {}
    for v in data.get('violations', []):
        if v.get('type') not in geom_tipos:
            continue
        cands = []
        for item in v.get('items', []):
            obj = por_uuid.get(item.get('uuid', ''))
            if obj is not None and not obj.IsLocked():
                cands.append((item['uuid'], obj))
        if cands:
            cands.sort(key=lambda par: _prioridade_remocao(par[1]))
            remover[cands[0][0]] = cands[0][1]

    # Também recolher eventuais pontas soltas (dangling) já presentes e podar em cascata numa única passagem!
    for v in data.get('violations', []):
        if v.get('type') not in dang_tipos:
            continue
        for item in v.get('items', []):
            obj = por_uuid.get(item.get('uuid', ''))
            if obj is not None and not obj.IsLocked():
                remover[item['uuid']] = obj
    if remover:
        # Poda em cascata segura em memória: ancora em bboxes reais de pads, vias e segmentos bloqueados
        pad_boxes = collections.defaultdict(list)
        for f in b.GetFootprints():
            for p in f.Pads():
                bb = p.GetBoundingBox()
                bx0, by0 = pcbnew.ToMM(bb.GetX()) - OX - 0.08, pcbnew.ToMM(bb.GetY()) - OY - 0.08
                bx1, by1 = pcbnew.ToMM(bb.GetRight()) - OX + 0.08, pcbnew.ToMM(bb.GetBottom()) - OY + 0.08
                nc = p.GetNetCode()
                cams_p = (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu) if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else (
                    (pcbnew.B_Cu,) if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else (pcbnew.F_Cu,)
                )
                for cam in cams_p:
                    pad_boxes[(nc, cam)].append((bx0, by0, bx1, by1))

        via_anc = collections.defaultdict(list)
        lck_segs = collections.defaultdict(list)
        sobrev = []
        for uid, it in por_uuid.items():
            if uid in remover:
                continue
            nc = it.GetNetCode()
            if it.Type() == pcbnew.PCB_VIA_T:
                vx, vy = loc(it.GetPosition())
                rv = pcbnew.ToMM(it.GetWidth(pcbnew.F_Cu)) / 2.0 + 0.08
                via_anc[nc].append((vx, vy, rv))
            else:
                L = it.GetLayer()
                s0, e0 = loc(it.GetStart()), loc(it.GetEnd())
                if it.IsLocked():
                    lck_segs[(nc, L)].append((s0[0], s0[1], e0[0], e0[1]))
                elif not (L == pcbnew.In2_Cu and it.GetNetname() in PLANOS_IN2):
                    k0 = (int(round(s0[0] * 20)), int(round(s0[1] * 20)))
                    k1 = (int(round(e0[0] * 20)), int(round(e0[1] * 20)))
                    sobrev.append((uid, it, nc, L, s0, e0, k0, k1))

        def _ponto_ancorado(nc, L, pt):
            px, py = pt
            for bx0, by0, bx1, by1 in pad_boxes.get((nc, L), ()):
                if bx0 <= px <= bx1 and by0 <= py <= by1:
                    return True
            for vx, vy, rv in via_anc.get(nc, ()):
                if abs(px - vx) <= rv and abs(py - vy) <= rv and math.hypot(px - vx, py - vy) <= rv:
                    return True
            for x0, y0, x1, y1 in lck_segs.get((nc, L), ()):
                dx, dy = x1 - x0, y1 - y0
                l2 = dx * dx + dy * dy
                t = 0.0 if l2 < 1e-9 else max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) / l2))
                if math.hypot(px - (x0 + t * dx), py - (y0 + t * dy)) <= 0.12:
                    return True
            return False

        tocadas = set()
        for uid in list(remover):
            it = por_uuid[uid]
            if it.Type() != pcbnew.PCB_VIA_T:
                L = it.GetLayer()
                nc = it.GetNetCode()
                for pt in (loc(it.GetStart()), loc(it.GetEnd())):
                    tocadas.add((nc, L, int(round(pt[0] * 20)), int(round(pt[1] * 20))))

        anc_cache = {}
        def _is_anc(nc, L, pt, k):
            key = (nc, L) + k
            if key not in anc_cache:
                anc_cache[key] = _ponto_ancorado(nc, L, pt)
            return anc_cache[key]

        mudou = True
        while mudou:
            mudou = False
            deg = collections.Counter()
            for _, _, nc, L, _, _, k0, k1 in sobrev:
                deg[(nc, L) + k0] += 1
                deg[(nc, L) + k1] += 1
            nova_sobrev = []
            for tup in sobrev:
                uid, it, nc, L, s0, e0, k0, k1 = tup
                n0, n1 = (nc, L) + k0, (nc, L) + k1
                d0 = (n0 in tocadas) and (not _is_anc(nc, L, s0, k0)) and (deg[n0] <= 1)
                d1 = (n1 in tocadas) and (not _is_anc(nc, L, e0, k1)) and (deg[n1] <= 1)
                if d0 or d1:
                    remover[uid] = it
                    tocadas.add(n0)
                    tocadas.add(n1)
                    mudou = True
                else:
                    nova_sobrev.append(tup)
            sobrev = nova_sobrev

    n = 0
    for obj in remover.values():
        b.Delete(obj)
        n += 1
    if n > 0:
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        pcbnew.SaveBoard(PCB, b)
    print(f'REM:{n}')


def limpar_drc():
    r = subprocess.run([sys.executable, os.path.abspath(__file__), '--limpar'],
                       capture_output=True, text=True, check=True)
    for line in reversed(r.stdout.splitlines()):
        if line.startswith('REM:'):
            return int(line.split(':', 1)[1])
    return 0


def costura_massa(b, rt):
    """Coloca vias de costura de massa no perímetro e nos planos isolados (In1 <-> In2)."""
    nets = {n.GetNetname(): n for n in b.GetNetsByName().values()}
    n_gnd = nets['GND']
    nc_gnd = n_gnd.GetNetCode()
    nv = 0
    smds = _caixas_smd(b)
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
        if zona_contem(b, pcbnew.In1_Cu, 'GND', x, y) and _via_livre_hole(rt, nc_gnd, x, y, smds, d=0.45, drill=0.20, clear=0.25):
            rt.add_via(n_gnd, x, y, d=0.45, furo=0.20)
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
                    if _via_livre_hole(rt, nc, x, y, smds, d=0.45, drill=0.20, clear=0.25):
                        rt.add_via(net, x, y, d=0.45, furo=0.20)
                        nv += 1
                y += 4.5
            x += 4.5
    print(f'  costura: {nv} vias de massa colocadas')


def _pintar_seg_bloq(grid, li, x0, y0, x1, y1, r_cells):
    from router import NX, NY, STEP
    L = math.hypot(x1 - x0, y1 - y0)
    npts = max(2, int(math.ceil(L / STEP)) + 1)
    for k in range(npts):
        u = k / (npts - 1)
        ix = int(round((x0 + (x1 - x0) * u) / STEP))
        iy = int(round((y0 + (y1 - y0) * u) / STEP))
        x_a, x_b = max(0, ix - r_cells), min(NX, ix + r_cells + 1)
        y_a, y_b = max(0, iy - r_cells), min(NY, iy + r_cells + 1)
        sub = grid[li, y_a:y_b, x_a:x_b]
        sub[sub == -1] = -2


P5V_NETS = {'+5V', '/Alimentação/5V_PRE', '/Alimentação/SW3'}
BUS_NETS_PFX = ('/CAN FD/CAN', '/RS485 e RS232/RS485_')
HV_NETS = {'VIN', '/VIN_RAW', '/VIN_F', '/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA'}


def _inflar_netclasses(b, grid):
    """Infla obstáculos HV/BUS/P5V na grelha com o próprio netcode para garantir folgas assimétricas."""
    from router import NX, NY, STEP, Router
    hv_ncs = set()
    bus_ncs = set()
    p5v_ncs = set()
    for n in b.GetNetsByName().values():
        nm = n.GetNetname()
        nc = n.GetNetCode()
        if nm in HV_NETS:
            hv_ncs.add(nc)
        elif nm.startswith(BUS_NETS_PFX):
            bus_ncs.add(nc)
        elif nm in P5V_NETS:
            p5v_ncs.add(nc)
    # Áreas de regra lm5177 e tps62162 onde a folga reduz para 0,15 mm
    regra = np.zeros((NY, NX), dtype=bool)
    regra[int(12.8 / STEP):int(25.8 / STEP) + 1, int(13.5 / STEP):int(39.5 / STEP) + 1] = True
    regra[int(18.5 / STEP):int(22.0 / STEP) + 1, int(39.8 / STEP):int(44.0 / STEP) + 1] = True
    for li in (L_F, L_B):
        g = grid[li]
        for ncs, r_inf, usar_regra in ((hv_ncs, 4, True), (bus_ncs, 2, False), (p5v_ncs, 1, True)):
            for nc in ncs:
                m = (g == nc)
                if usar_regra:
                    m = m & (~regra)
                if not np.any(m):
                    continue
                dil = Router._dilate2d(m, r_inf)
                if usar_regra:
                    dil = dil & (~regra)
                g[dil & (g == -1)] = nc


def eh_sem_ref(nome):
    """True para redes de alimentação/planos excluídas da verificação de referência na auditoria."""
    if not nome or nome in ('GND', '+3V3', '+5V', 'VIN'):
        return True
    curto = nome.rsplit('/', 1)[-1]
    return curto.startswith(('GND', 'VISO', 'VIN', 'SW', 'LA', '5V_PRE', 'CHASSIS'))


def configurar_ref_guard(b, rt, r_cells=4):
    """Configura guarda mútua exata B.Cu (sinais) <-> In2_Cu (hard=bloqueadas, ref=todas) e bus_ncs."""
    from router import NX, NY, Router
    no_ref = {n.GetNetCode() for n in b.GetNetsByName().values() if eh_sem_ref(n.GetNetname())}
    rt.no_ref_ncs = no_ref
    rt.bus_ncs = {n.GetNetCode() for n in b.GetNetsByName().values() if n.GetNetname().startswith(BUS_NETS_PFX)}
    rt.ref_r = r_cells
    hard_rg = np.zeros((3, NY, NX), dtype=bool)
    cur_rg = np.zeros((3, NY, NX), dtype=bool)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        L = t.GetLayer()
        nc = t.GetNetCode()
        locked = t.IsLocked()
        if L == pcbnew.B_Cu and nc not in no_ref:
            s0, e0 = loc(t.GetStart()), loc(t.GetEnd())
            Router.paint_ref_seg(cur_rg, L_IN2, s0[0], s0[1], e0[0], e0[1], r_cells)
            if locked:
                Router.paint_ref_seg(hard_rg, L_IN2, s0[0], s0[1], e0[0], e0[1], r_cells)
        elif L == pcbnew.In2_Cu:
            s0, e0 = loc(t.GetStart()), loc(t.GetEnd())
            Router.paint_ref_seg(cur_rg, L_B, s0[0], s0[1], e0[0], e0[1], r_cells)
            if locked:
                Router.paint_ref_seg(hard_rg, L_B, s0[0], s0[1], e0[0], e0[1], r_cells)
    rt.hard_ref_guard = hard_rg
    rt.ref_guard = cur_rg


def _make_in2_protect_fn(b, todas_bcu=False):
    """Constrói função de proteção de fronteiras dos planos In1_Cu (GND) e netclasses aplicada à grelha.

    Nota: as fronteiras das ilhas +5V em In2_Cu NÃO são bloqueadas em In2_Cu porque pistas em In2_Cu
    têm plano de referência contínuo em In1_Cu (GND sólido), mantendo 0 mm de perda de referência.
    """
    def _apply(grid):
        from router import NX, NY, STEP
        _inflar_netclasses(b, grid)
        # Proteger bordas de corte dos planos In1_Cu (barreiras de isolamento e fosso CHASSIS)
        y_h0 = max(0, int((BAR_H[0] - 0.6) / STEP))
        y_h1 = min(NY, int((BAR_H[1] + 0.6) / STEP))
        grid[L_IN2, y_h0:y_h1, :][grid[L_IN2, y_h0:y_h1, :] == -1] = -2
        y_485 = max(0, int(38.5 / STEP))
        y_pwm = min(NY, int(41.6 / STEP))
        x_v0 = max(0, int((BAR_V[0] - 0.6) / STEP))
        grid[L_IN2, y_485:y_pwm, x_v0:][grid[L_IN2, y_485:y_pwm, x_v0:] == -1] = -2
        y_v0 = max(0, int(25.0 / STEP))
        x_v1 = min(NX, int((BAR_V[1] + 0.6) / STEP))
        grid[L_IN2, y_v0:, x_v0:x_v1][grid[L_IN2, y_v0:, x_v0:x_v1] == -1] = -2
        grid[L_IN2, :188, 497:][grid[L_IN2, :188, 497:] == -1] = -2

    return _apply


def proteger_in2(b, rt, todas_bcu=False):
    """Bloqueia em In2_Cu as fronteiras dos planos e pistas B.Cu, devolvendo protect_fn."""
    fn = _make_in2_protect_fn(b, todas_bcu=todas_bcu)
    fn(rt.grid)
    return fn


def _params_rede(nome, w_def, cl_def):
    """Devolve (largura, folga mínima respeitando NetClass) para a rede."""
    if nome in P5V_NETS:
        return max(w_def, 0.22), max(cl_def, 0.24)
    if nome in ('/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA', 'VIN'):
        return max(w_def, 0.22), cl_def
    if nome.startswith(BUS_NETS_PFX):
        return w_def, max(cl_def, 0.26)
    return w_def, cl_def


def resumo_faltam(faltam):
    """Imprime resumo das ligações em falta agrupadas por rede e zona."""
    por_rede = collections.Counter(nome for _, nome, *_ in faltam)
    zonas = collections.Counter()
    for _, _, _, p0, _, p1, _ in faltam:
        mx, my = (p0[0] + p1[0]) / 2.0, (p0[1] + p1[1]) / 2.0
        zx = 'Oeste' if mx < 25 else ('Centro' if mx < 48 else 'Este')
        zy = 'Norte' if my < 24 else ('Meio' if my < 48 else 'Sul')
        zonas[f'{zy}-{zx}'] += 1
    top = ', '.join(f'{k}:{v}' for k, v in por_rede.most_common(10))
    zs = ', '.join(f'{k}:{v}' for k, v in zonas.most_common(6))
    print(f'    top redes: {top}')
    print(f'    zonas:     {zs}')


def _bloquear_planos_limpos(b):
    """Bloqueia pistas e vias desbloqueadas de alimentação/massa já limpas de DRC."""
    planos_nets = PLANOS_IN1 | PLANOS_IN2
    nb = 0
    for t in b.GetTracks():
        if not t.IsLocked() and t.GetNetname() in planos_nets:
            t.SetLocked(True)
            nb += 1
    return nb


def _limpar_rodada(b, max_pass=4, label='DRC limpeza'):
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    for v in range(max_pass):
        rem = limpar_drc()
        if rem == 0:
            break
        print(f'  {label} {v + 1}: removidos {rem} itens')


def _ciclo_ripup(b, n_iters=14, tag='Rip-Up', usar_in2=False, todas_bcu=False, tempo_max=45.0):
    """Transactional Micro-Ripup monotónico: guarda vítimas, re-encaminha em memória e faz rollback se não melhorar."""
    planos_nets = PLANOS_IN1 | PLANOS_IN2
    tabu = set()
    stagnant = 0
    for it in range(1, n_iters + 1):
        b = pcbnew.LoadBoard(PCB)
        rt = Router(b, exact_tracks=True)
        faltam = pares_em_falta(b)
        if not faltam:
            return True
        if any(nome in planos_nets for _, nome, *_ in faltam):
            _inflar_netclasses(b, rt.grid)
            n_f = fanout_planos(b, rt, lock_new=False)
            if n_f > 0:
                pcbnew.ZONE_FILLER(b).Fill(b.Zones())
            n_pv = ligar_planos_vias(b, rt)
            if n_f + n_pv > 0:
                faltam = pares_em_falta(b)
                if not faltam:
                    _limpar_rodada(b, max_pass=4, label=f'DRC {tag}')
                    return not pares_em_falta(pcbnew.LoadBoard(PCB))
        _inflar_netclasses(b, rt.grid)
        in2_fn = proteger_in2(b, rt, todas_bcu=todas_bcu)
        configurar_ref_guard(b, rt, r_cells=4)

        def prot_fn(g, _b=b, _fn=in2_fn):
            _inflar_netclasses(_b, g)
            _fn(g)

        print(f'=== {tag} {it}: {len(faltam)} ligações em falta ===')
        resumo_faltam(faltam)
        clean_ok = 0
        strict_ok = 0
        swap_ok = 0
        rollbacks = 0
        ainda = []

        # 1. Passagem limpa com orçamento elevado de nós (A* 1D rápido)
        for item in faltam:
            d, nome, net, p0, l0, p1, l1 = item
            wn, cln = _params_rede(nome, 0.15, 0.15)
            camadas = (L_F, L_B, L_IN2) if (usar_in2 and not proibido_in2(nome)) else (L_F, L_B)
            mrg = 65.0 if d >= 18.0 else min(45.0, max(20.0, d + 16.0))
            mn = 280000 if d >= 18.0 else 120000
            ex_in2 = 3.0 if d >= 11.0 else 8.0
            ok = rt.route(net, p0, l0, p1, l1, width=wn, clear=cln, via_d=0.45, via_drill=0.20,
                          max_vias=8, allow_layers=camadas, margin=mrg, max_nodes=mn, w_h=1.45,
                          in2_extra=ex_in2)
            if ok:
                clean_ok += 1
            else:
                ainda.append(item)

        if not ainda:
            print(f'  {tag}: fechadas todas ({clean_ok} limpas)!')
            _limpar_rodada(b, max_pass=4, label=f'DRC {tag}')
            if not pares_em_falta(pcbnew.LoadBoard(PCB)):
                return True
            continue

        # 2. Micro-Ripup transacional (max_nets=2 -> 3, rollback instantâneo se não diminuir ligações em falta)
        counts_by_net = collections.Counter(x[1] for x in ainda)
        if it % 2 == 1:
            ainda.sort(key=lambda x: (x[1] in planos_nets, -x[0]))
        else:
            ainda.sort(key=lambda x: (x[1] not in planos_nets, x[0]))

        allow_swap = stagnant >= 1
        max_nets_try = 2 if (stagnant == 0 and it <= 4) else (3 if stagnant < 2 else 4)
        max_items_try = 80 if max_nets_try == 2 else (130 if max_nets_try == 3 else 180)
        t_rip = time.monotonic()

        for d, nome, net, p0, l0, p1, l1 in ainda:
            if time.monotonic() - t_rip > tempo_max:
                break
            if counts_by_net.get(nome, 0) <= 0:
                continue
            wn, cln = _params_rede(nome, 0.15, 0.15)
            camadas = (L_F, L_B, L_IN2) if (usar_in2 and not proibido_in2(nome)) else (L_F, L_B)
            mrg = 65.0 if d >= 18.0 else min(45.0, max(20.0, d + 16.0))
            mn_r = 260000 if d >= 18.0 else 120000
            ex_in2 = 3.0 if d >= 11.0 else 8.0

            ok, added_objs, victim_snap, victim_nets = rt.route_ripup(
                net, p0, l0, p1, l1, width=wn, clear=cln, via_d=0.45, via_drill=0.20,
                max_vias=8, allow_layers=camadas, margin=mrg, max_nodes=mn_r, w_h=1.55,
                protect_fn=prot_fn, in2_extra=ex_in2,
                max_nets=max_nets_try, max_items=max_items_try, ripup_pen=75.0, return_info=True,
            )
            if not ok:
                continue
            if not victim_snap:
                strict_ok += 1
                counts_by_net[nome] = max(0, counts_by_net[nome] - 1)
                continue

            affected = {nome} | victim_nets
            before_cnt = sum(counts_by_net.get(nm_, 0) for nm_ in affected)
            rt.refresh_unlocked(extra_fn=prot_fn)
            configurar_ref_guard(b, rt, r_cells=4)

            rerouted_objs = []
            vic_planos = victim_nets & planos_nets
            if vic_planos:
                fanout_planos(b, rt, lock_new=False, only_nets=vic_planos, out_objs=rerouted_objs, quiet=True)
                ligar_planos_vias(b, rt, only_nets=vic_planos, out_objs=rerouted_objs, quiet=True)
            vic_faltam = pares_em_falta(b, only_nets=victim_nets)
            for vd, vnome, vnet, vp0, vl0, vp1, vl1 in vic_faltam:
                vw, vcl = _params_rede(vnome, 0.15, 0.15)
                vcams = (L_F, L_B, L_IN2) if (usar_in2 and not proibido_in2(vnome)) else (L_F, L_B)
                vmrg = 60.0 if vd >= 18.0 else min(42.0, max(18.0, vd + 14.0))
                vmn = 160000 if vd >= 18.0 else 80000
                vex = 3.0 if vd >= 11.0 else 8.0
                rt.route(vnet, vp0, vl0, vp1, vl1, width=vw, clear=vcl, via_d=0.45, via_drill=0.20,
                         max_vias=8, allow_layers=vcams, margin=vmrg, max_nodes=vmn, w_h=1.55,
                         in2_extra=vex, out_objs=rerouted_objs)

            after_pairs = pares_em_falta(b, only_nets=affected)
            after_cnt = len(after_pairs)
            if after_cnt < before_cnt:
                strict_ok += 1
                for nm_ in affected:
                    counts_by_net[nm_] = 0
                for _, nm_, *_ in after_pairs:
                    counts_by_net[nm_] += 1
            elif allow_swap and swap_ok < 4 and after_cnt == before_cnt and nome not in tabu:
                swap_ok += 1
                tabu.add(nome)
                for nm_ in affected:
                    counts_by_net[nm_] = 0
                for _, nm_, *_ in after_pairs:
                    counts_by_net[nm_] += 1
            else:
                rt.delete_objs(added_objs + rerouted_objs)
                rt.restore_items(victim_snap)
                rt.refresh_unlocked(extra_fn=prot_fn)
                configurar_ref_guard(b, rt, r_cells=4)
                rollbacks += 1

        print(f'  {tag} it={it}: limpas={clean_ok}, estritas={strict_ok}, swaps={swap_ok}, rollbacks={rollbacks} (max_nets={max_nets_try})')
        _limpar_rodada(b, max_pass=4, label=f'DRC {tag}')
        if clean_ok + strict_ok > 0:
            stagnant = 0
            tabu.clear()
        elif swap_ok > 0:
            stagnant = max(1, stagnant)
        else:
            stagnant += 1
            if stagnant >= 4:
                break
    return not pares_em_falta(pcbnew.LoadBoard(PCB))


def unir_pads_adjacentes(b, rt):
    """Liga diretamente pares de pads SMD da mesma rede no mesmo footprint a <= 0,65 mm."""
    from router import NX, NY, STEP
    n_un = 0
    for f in b.GetFootprints():
        por_rede = collections.defaultdict(list)
        nets_map = {}
        for p in f.Pads():
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                continue
            n = p.GetNetname()
            if not n or n.startswith('unconnected-'):
                continue
            li = L_B if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else L_F
            key = (n, li, p.GetNetCode())
            por_rede[key].append(loc(p.GetPosition()))
            nets_map[key] = p.GetNet()
        for (n, li, nc), pts in por_rede.items():
            net = nets_map[(n, li, nc)]
            if len(pts) < 2:
                continue
            for i in range(len(pts)):
                for j in range(i + 1, len(pts)):
                    x0, y0 = pts[i]
                    x1, y1 = pts[j]
                    d = math.hypot(x1 - x0, y1 - y0)
                    if d < 0.20 or d > 0.65:
                        continue
                    mx, my = (x0 + x1) / 2.0, (y0 + y1) / 2.0
                    gx, gy = int(round(mx / STEP)), int(round(my / STEP))
                    if not (1 <= gx < NX - 1 and 1 <= gy < NY - 1):
                        continue
                    sub = rt.grid[li, gy - 1:gy + 2, gx - 1:gx + 2]
                    if np.all((sub == -1) | (sub == nc)):
                        rt.add_track(net, li, 0.18, [(x0, y0), (x1, y1)], locked=False)
                        n_un += 1
    print(f'  pads adjacentes ligados: {n_un}')


def main():
    # 1. Limpeza inicial de eventuais violações das fases 3/4
    for v in range(3):
        n = limpar_drc()
        if n == 0:
            break
        print(f'limpeza inicial {v + 1}: removidos {n} itens com violação')

    # 2. Ligação direta de pads adjacentes + fanout local (<= 1,65 mm, desbloqueado!) -> limpeza DRC
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b, exact_tracks=True)
    unir_pads_adjacentes(b, rt)
    _inflar_netclasses(b, rt.grid)
    fanout_planos(b, rt, lock_new=False, max_r=1.65)
    _limpar_rodada(b, max_pass=12, label='DRC fanout')

    # 3. Ronda 1 em 2 camadas (curtos primeiro): fecha ~80% dos sinais sem bloquear pads B.Cu com ref_guard
    planos_nets = PLANOS_IN1 | PLANOS_IN2
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b, exact_tracks=True)
    _inflar_netclasses(b, rt.grid)
    proteger_in2(b, rt)
    configurar_ref_guard(b, rt, r_cells=4)
    faltam = pares_em_falta(b)
    sinais = [x for x in faltam if x[1] not in planos_nets]
    print(f'=== Ronda 1 2-camadas (sinais={len(sinais)}, total={len(faltam)}) ===')
    if faltam:
        resumo_faltam(faltam)
        feitos = 0
        for d, nome, net, p0, l0, p1, l1 in sinais:
            wn, cln = _params_rede(nome, 0.15, 0.15)
            mrg1 = 62.0 if d >= 18.0 else min(42.0, max(18.0, d + 14.0))
            mn1 = 240000 if d >= 18.0 else 90000
            ok = rt.route(net, p0, l0, p1, l1, width=wn, clear=cln, via_d=0.45, via_drill=0.20,
                          max_vias=8, allow_layers=(L_F, L_B),
                          margin=mrg1, max_nodes=mn1, w_h=1.45)
            if ok:
                feitos += 1
        print(f'  Ronda 1 sinais encaminhados {feitos} / {len(sinais)}')
        fanout_planos(b, rt, lock_new=False, max_r=4.40)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        ligar_planos_vias(b, rt)
        _limpar_rodada(b, max_pass=4, label='DRC limpeza R1')

    # 4. Ronda 2 em 3 camadas (F.Cu + B.Cu + In2 com ref_guard exato) + fanout + planos->vias
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b, exact_tracks=True)
    _inflar_netclasses(b, rt.grid)
    n_f2 = fanout_planos(b, rt, lock_new=False)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    n_pv2 = ligar_planos_vias(b, rt)
    proteger_in2(b, rt)
    configurar_ref_guard(b, rt, r_cells=4)
    faltam = pares_em_falta(b)
    if faltam:
        print(f'=== Ronda 2 3-camadas: {len(faltam)} ligações em falta ===')
        resumo_faltam(faltam)
        feitos = 0
        for d, nome, net, p0, l0, p1, l1 in faltam:
            wn, cln = _params_rede(nome, 0.15, 0.15)
            camadas = (L_F, L_B, L_IN2) if not proibido_in2(nome) else (L_F, L_B)
            mrg2 = 65.0 if d >= 18.0 else 45.0
            mn2 = 280000 if d >= 18.0 else 120000
            ex_in2 = 3.0 if d >= 11.0 else 8.0
            ok = rt.route(net, p0, l0, p1, l1, width=wn, clear=cln, via_d=0.45, via_drill=0.20,
                          max_vias=8, allow_layers=camadas, margin=mrg2, max_nodes=mn2, w_h=1.45,
                          in2_extra=ex_in2)
            if ok:
                feitos += 1
        print(f'  Ronda 2 encaminhadas {feitos} / {len(faltam)}')
        _limpar_rodada(b, max_pass=4, label='DRC limpeza R2')
    elif n_f2 + n_pv2 > 0:
        _limpar_rodada(b, max_pass=4, label='DRC fanout R2')

    # 5. Transactional Micro-Ripup em 3 camadas com guarda mútua B.Cu <-> In2 (descida estrita)
    _ciclo_ripup(b, n_iters=18, tag='Rip-Up 3C', usar_in2=True, todas_bcu=True, tempo_max=45.0)

    # 6. Costura de massa + reparação final + limpeza DRC completa até 0
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b, exact_tracks=True)
    costura_massa(b, rt)
    _limpar_rodada(b, max_pass=4, label='DRC pós-costura')
    b = pcbnew.LoadBoard(PCB)
    if pares_em_falta(b):
        _ciclo_ripup(b, n_iters=5, tag='Reparação', usar_in2=True, todas_bcu=True, tempo_max=20.0)
    b = pcbnew.LoadBoard(PCB)
    _limpar_rodada(b, max_pass=15, label='DRC final')
    print('ok: finalizar.py concluído')


if __name__ == '__main__':
    if '--limpar' in sys.argv:
        _limpar_drc_worker()
    else:
        main()
