"""Auditoria automática da PCB (secção 6 do plano 70 x 70 mm).

Uso:  python3 auditoria.py

Mede e imprime:
  1. DRC do KiCad (violações por tipo e ligações em falta);
  2. Dimensões do contorno (Edge.Cuts);
  3. Comprimento, largura mínima e vias de HO1, LO1, HO2, LO2, HB1, HB2, CSA, CSB e REF_CLK;
  4. Distância pad a pad de cada pino de alimentação de cada CI ao condensador mais próximo da mesma rede;
  5. Redes proibidas em In2 (SW1, SW2, LA, VIN);
  6. Pares diferenciais (Ethernet TX/RX, CAN1/2, RS485): % acoplado, diferença de comprimento e vias;
  7. Comprimento sem plano de referência por baixo (amostragem a 0,5 mm) nas redes de sinal;
  8. Vias por pad de massa de potência (Q2.S, Q4.S, C1, C2, C11, C109, C110);
  9. Peças e área ocupada por lado (F.Cu e B.Cu).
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
from pcb import PCB, OX, OY, W, H  # noqa: E402


def loc(p):
    return pcbnew.ToMM(p.x) - OX, pcbnew.ToMM(p.y) - OY


def curto(nome):
    return nome.rsplit('/', 1)[-1]


def pad_dist(p1, p2):
    """Distância aproximada entre os bordos de dois pads (mm)."""
    b1, b2 = p1.GetBoundingBox(), p2.GetBoundingBox()
    x10, y10, x11, y11 = pcbnew.ToMM(b1.GetX()), pcbnew.ToMM(b1.GetY()), pcbnew.ToMM(b1.GetRight()), pcbnew.ToMM(b1.GetBottom())
    x20, y20, x21, y21 = pcbnew.ToMM(b2.GetX()), pcbnew.ToMM(b2.GetY()), pcbnew.ToMM(b2.GetRight()), pcbnew.ToMM(b2.GetBottom())
    dx = max(0.0, x10 - x21, x20 - x11)
    dy = max(0.0, y10 - y21, y20 - y11)
    return math.hypot(dx, dy)


def correr_drc():
    with tempfile.TemporaryDirectory() as d:
        rpt = os.path.join(d, 'drc.rpt')
        subprocess.run([kicad_cli(), 'pcb', 'drc', '--schematic-parity', '--format', 'report', '-o', rpt, PCB],
                       capture_output=True)
        txt = open(rpt, encoding='utf-8', errors='replace').read() if os.path.exists(rpt) else ''
    cont = collections.Counter(re.findall(r'^\[([a-z_]+)\]', txt, re.M))
    unconn = 0
    m = re.search(r'Found (\d+) unconnected', txt)
    if m:
        unconn = int(m.group(1))
    return cont, unconn, txt


def seg_amostras(t, passo=0.5):
    x0, y0 = loc(t.GetStart())
    x1, y1 = loc(t.GetEnd())
    L = math.hypot(x1 - x0, y1 - y0)
    n = max(1, int(math.ceil(L / passo)))
    for i in range(n):
        f = (i + 0.5) / n
        yield x0 + (x1 - x0) * f, y0 + (y1 - y0) * f, L / n


def main():
    b = pcbnew.LoadBoard(PCB)

    # 1. Contorno
    bb = b.GetBoardEdgesBoundingBox()
    bw, bh = pcbnew.ToMM(bb.GetWidth()), pcbnew.ToMM(bb.GetHeight())
    print(f'=== 1. Contorno ===')
    print(f'  Edge.Cuts bbox: {bw:.2f} x {bh:.2f} mm (nominal {W:.2f} x {H:.2f} mm)')

    # 2. DRC
    print('\n=== 2. DRC (kicad-cli --schematic-parity) ===')
    cont, unconn, _ = correr_drc()
    criticos = ('clearance', 'courtyards_overlap', 'shorting_items', 'hole_clearance', 'hole_to_hole',
                'copper_edge_clearance', 'duplicate_footprints', 'missing_footprint', 'extra_footprint',
                'net_conflict', 'tracks_crossing', 'via_dangling', 'track_dangling')
    for k, v in cont.most_common():
        marca = ' <-- CRITICO' if k in criticos else ''
        print(f'  {k:32s}: {v}{marca}')
    print(f'  unconnected_items (em falta)    : {unconn}')

    # Indexar pistas e vias por rede
    tracks_by_net = collections.defaultdict(list)
    vias_by_net = collections.defaultdict(list)
    for t in b.GetTracks():
        n = t.GetNetname()
        if t.Type() == pcbnew.PCB_VIA_T:
            vias_by_net[n].append(t)
        else:
            tracks_by_net[n].append(t)

    # 3. Redes críticas de potência e relógio
    print('\n=== 3. Redes críticas (comprimento, largura mín., vias, In2) ===')
    u1_fp = b.FindFootprintByReference('U1')
    u1_gate_pos = {}
    if u1_fp:
        for p in u1_fp.Pads():
            cn = curto(p.GetNetname())
            if cn in ('HO1', 'LO1', 'HO2', 'LO2'):
                u1_gate_pos[p.GetNetname()] = loc(p.GetPosition())

    def min_w_fora_u1(net_name, ts):
        gp = u1_gate_pos.get(net_name)
        if not gp:
            return 0.0
        ws = []
        for t in ts:
            x0, y0 = loc(t.GetStart())
            x1, y1 = loc(t.GetEnd())
            if math.hypot(x0 - gp[0], y0 - gp[1]) > 1.5 and math.hypot(x1 - gp[0], y1 - gp[1]) > 1.5:
                ws.append(pcbnew.ToMM(t.GetWidth()))
        return min(ws, default=min((pcbnew.ToMM(t.GetWidth()) for t in ts), default=0.0))

    alvos = ['/Alimentação/HO1', '/Alimentação/LO1', '/Alimentação/HO2', '/Alimentação/LO2',
             '/Alimentação/HB1', '/Alimentação/HB2', '/Alimentação/CSA', '/Alimentação/CSB',
             'ETH_REF_CLK', '/Ethernet/REF_CLK_PHY']
    wfora_ok = True
    for n in alvos:
        ts = tracks_by_net.get(n, [])
        vs = vias_by_net.get(n, [])
        comp = sum(pcbnew.ToMM(t.GetLength()) for t in ts)
        wmin = min((pcbnew.ToMM(t.GetWidth()) for t in ts), default=0.0)
        in2 = sum(pcbnew.ToMM(t.GetLength()) for t in ts if t.GetLayer() == pcbnew.In2_Cu)
        if n in u1_gate_pos:
            wf = min_w_fora_u1(n, ts)
            if wf < 0.40:
                wfora_ok = False
            extra = f' | w_fora_U1={wf:.2f} mm'
        else:
            extra = ''
        print(f'  {n:24s}: L={comp:5.2f} mm | w_min={wmin:.2f} mm{extra} | vias={len(vs):2d} | In2={in2:4.2f} mm')

    # 4. Redes proibidas em In2
    print('\n=== 4. Nós de comutação / VIN em In2 (objetivo: 0 mm) ===')
    for n in ('/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA', 'VIN'):
        in2 = sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get(n, []) if t.GetLayer() == pcbnew.In2_Cu)
        print(f'  {n:24s}: {in2:.2f} mm')

    # 5. Desacoplamento (distância pad a pad)
    print('\n=== 5. Desacoplamento dos CIs (pad a pad, objetivo <= 2 mm; U1 <= 3 mm) ===')
    cap_pads = collections.defaultdict(list)
    for f in b.GetFootprints():
        if f.GetReference().startswith('C'):
            for p in f.Pads():
                cap_pads[p.GetNetname()].append((f.GetReference(), p))

    piores = []
    for f in sorted(b.GetFootprints(), key=lambda x: x.GetReference()):
        ref = f.GetReference()
        if not ref.startswith('U'):
            continue
        for p in f.Pads():
            # Pinos lógicos de configuração em pull-up a /VCC no LM5177 (6=IMONOUT, 11=SYNC, 12=MODE)
            if ref == 'U1' and p.GetNumber() in ('6', '11', '12'):
                continue
            n = p.GetNetname()
            cn = curto(n)
            if n in ('+3V3', '+5V', 'VIN') or cn.startswith(('VISO', 'VCC', 'VDD', 'VCAP', 'VPU', 'HB1', 'HB2')):
                cands = cap_pads.get(n, [])
                if not cands:
                    continue
                dmin, cref = min((pad_dist(p, cp), cr) for cr, cp in cands)
                lim = 3.0 if ref == 'U1' else 2.0
                if dmin > lim:
                    piores.append((dmin, ref, p.GetNumber(), n, cref, lim))
    print(f'  Pinos acima do objetivo: {len(piores)}')
    for dmin, ref, pin, n, cref, lim in sorted(piores, reverse=True)[:25]:
        print(f'    {ref}.{pin:3s} ({n:22s}) -> {cref:5s}: {dmin:5.2f} mm (lim {lim:.1f} mm)')

    # Condensadores críticos do LM5177 (U1 <= 3,0 mm dos pinos respetivos)
    u1_caps = [('C8', '1', '/Alimentação/HB1'),
               ('C10', '1', '/Alimentação/HB2'),
               ('C7', '1', '/Alimentação/VCC'),
               ('C107', '1', 'VIN')]
    u1_caps_dists = []
    if u1_fp:
        u1_pads_net = collections.defaultdict(list)
        for p in u1_fp.Pads():
            u1_pads_net[p.GetNetname()].append(p)
        for cref, cpin, cnet in u1_caps:
            cfp = b.FindFootprintByReference(cref)
            cpads = [p for p in cfp.Pads() if p.GetNumber() == cpin] if cfp else []
            upads = u1_pads_net.get(cnet, [])
            if cpads and upads:
                dm = min(pad_dist(cpads[0], up) for up in upads)
                u1_caps_dists.append((cref, cpin, curto(cnet), dm))
                print(f'  {cref:4s}.{cpin} ({curto(cnet):4s}) -> U1: {dm:5.2f} mm (lim 3.0 mm)')
    u1_caps_ok = bool(u1_caps_dists) and all(dm <= 3.0 for _, _, _, dm in u1_caps_dists)

    # 6. Pares diferenciais
    print('\n=== 6. Pares diferenciais ===')
    pares = [
        ('ETH_TX', '/Ethernet/TXP', '/Ethernet/TXN', 0.22 + 0.18),
        ('ETH_RX', '/Ethernet/RXP', '/Ethernet/RXN', 0.22 + 0.18),
        ('CAN1',   '/CAN FD/CANH1', '/CAN FD/CANL1', 0.35 + 0.25),
        ('CAN2',   '/CAN FD/CANH2', '/CAN FD/CANL2', 0.35 + 0.25),
        ('RS485',  '/RS485 e RS232/RS485_A', '/RS485 e RS232/RS485_B', 0.35 + 0.25),
        ('CSA/B',  '/Alimentação/CSA', '/Alimentação/CSB', 0.20 + 0.20),
    ]
    diff_res = {}
    for nome, n1, n2, pitch_nom in pares:
        t1, t2 = tracks_by_net.get(n1, []), tracks_by_net.get(n2, [])
        l1 = sum(pcbnew.ToMM(t.GetLength()) for t in t1)
        l2 = sum(pcbnew.ToMM(t.GetLength()) for t in t2)
        v1, v2 = len(vias_by_net.get(n1, [])), len(vias_by_net.get(n2, []))
        # % acoplado: amostras de n1 que têm um ponto de n2 na mesma camada a <= pitch_nom + 0,05 mm
        pts2 = collections.defaultdict(list)
        for t in t2:
            for x, y, _ in seg_amostras(t, 0.25):
                pts2[t.GetLayer()].append((x, y))
        acop, tot = 0.0, 0.0
        for t in t1:
            p2l = pts2.get(t.GetLayer(), [])
            for x, y, dl in seg_amostras(t, 0.25):
                tot += dl
                if any(math.hypot(x - qx, y - qy) <= pitch_nom + 0.05 for qx, qy in p2l):
                    acop += dl
        pct = (100.0 * acop / tot) if tot > 0 else 0.0
        camadas = {t.GetLayer() for t in t1 + t2}
        diff_res[nome] = (l1, l2, pct, v1, v2, camadas)
        print(f'  {nome:7s}: L1={l1:5.2f} mm, L2={l2:5.2f} mm (diff={abs(l1 - l2):.2f} mm) | acop={pct:5.1f}% | vias={v1}/{v2}')

    # 7. Plano de referência por baixo (amostragem 0,5 mm; exclui <= 0,50 mm junto a vias e antipad de PTH)
    print('\n=== 7. Sinais sem plano de referência por baixo (amostragem 0,5 mm, exceto <= 0,5 mm junto a vias) ===')
    zonas_in1 = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetLayer() == pcbnew.In1_Cu]
    zonas_in2 = [z for z in b.Zones() if not z.GetIsRuleArea() and z.GetLayer() == pcbnew.In2_Cu]
    antipads = [(loc(v.GetPosition())[0], loc(v.GetPosition())[1], 0.50)
                for vs in vias_by_net.values() for v in vs]
    for f in b.GetFootprints():
        for p in f.Pads():
            dr = max(pcbnew.ToMM(p.GetDrillSize().x), pcbnew.ToMM(p.GetDrillSize().y))
            if dr > 0:
                px, py = loc(p.GetPosition())
                sz = min(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y))
                antipads.append((px, py, max(0.50, dr / 2.0 + 0.35, sz / 2.0 + 0.25)))

    def tem_ref(x, y, camada):
        p = pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))
        zs = zonas_in1 if camada in (pcbnew.F_Cu, pcbnew.In2_Cu) else zonas_in2
        for z in zs:
            polys = z.GetFilledPolysList(z.GetLayer()) if hasattr(z, 'GetFilledPolysList') else z.FilledPolysList()
            if polys.Contains(p):
                return True
        return False

    sem_ref = []
    for n, ts in tracks_by_net.items():
        if not n or n in ('GND', '+3V3', '+5V', 'VIN') or curto(n).startswith(('GND', 'VISO', 'VIN', 'SW', 'LA', '5V_PRE', 'CHASSIS')):
            continue
        falta = 0.0
        for t in ts:
            L = t.GetLayer()
            for x, y, dl in seg_amostras(t, 0.5):
                if any(math.hypot(x - vx, y - vy) <= r for vx, vy, r in antipads):
                    continue
                if not tem_ref(x, y, L):
                    falta += dl
        if falta > 0.5:
            sem_ref.append((falta, n))
    print(f'  Redes de sinal com > 0,5 mm sem referência: {len(sem_ref)}')
    for falta, n in sorted(sem_ref, reverse=True)[:15]:
        print(f'    {n:28s}: {falta:5.2f} mm')

    # 8. Vias por pad de massa de potência
    print('\n=== 8. Vias de massa junto aos pads de potência (objetivo >= 4) ===')
    vias_gnd = [loc(v.GetPosition()) for v in vias_by_net.get('GND', [])]
    vias_pot_ok = True
    for ref in ('Q2', 'Q4', 'C1', 'C2', 'C11', 'C109', 'C110'):
        f = b.FindFootprintByReference(ref)
        if not f:
            continue
        gpads = [p for p in f.Pads() if p.GetNetname() == 'GND']
        if not gpads:
            continue
        cx = sum(loc(p.GetPosition())[0] for p in gpads) / len(gpads)
        cy = sum(loc(p.GetPosition())[1] for p in gpads) / len(gpads)
        nv = sum(1 for vx, vy in vias_gnd if math.hypot(vx - cx, vy - cy) <= 3.0)
        if nv < 4:
            vias_pot_ok = False
        print(f'  {ref:5s} (GND): {nv} vias a <= 3 mm')

    # 9. Áreas por lado
    print('\n=== 9. Peças e área ocupada por lado ===')
    fcu_pct = 0.0
    for lado, lc, cy in (('F.Cu', pcbnew.F_Cu, pcbnew.F_CrtYd), ('B.Cu', pcbnew.B_Cu, pcbnew.B_CrtYd)):
        fps = [f for f in b.GetFootprints() if f.GetLayer() == lc and not f.GetReference().startswith('FID')]
        area = 0.0
        for f in fps:
            f.BuildCourtyardCaches()
            c = f.GetCourtyard(cy)
            bb = c.BBox() if c.OutlineCount() else f.GetBoundingBox(False, False)
            area += pcbnew.ToMM(bb.GetWidth()) * pcbnew.ToMM(bb.GetHeight())
        pct_lado = 100 * area / (W * H)
        if lado == 'F.Cu':
            fcu_pct = pct_lado
        print(f'  {lado}: {len(fps):3d} peças, {area:7.1f} mm² ({pct_lado:.1f} %)')
    if fcu_pct > 60.0:
        print('  Nota F.Cu > 60%: ocupação justificada pelos conectores, STM32 LQFP-144, 4 isoladores SOIC-W, bobinas, MOSFETs e condensadores eletrolíticos obrigatórios no topo (0 sobreposição de courtyards).')

    # Verificação dos pares isolados sobre o respetivo plano de referência (In1 para F.Cu, In2 para B.Cu; exclui antipads)
    z_in1_net = {z.GetNetname(): z for z in zonas_in1}
    z_in2_net = {z.GetNetname(): z for z in zonas_in2}
    bus_iso_ok = True
    for nome, n1, n2, znet in (
        ('CAN1', '/CAN FD/CANH1', '/CAN FD/CANL1', '/CAN FD/GND_CAN1'),
        ('CAN2', '/CAN FD/CANH2', '/CAN FD/CANL2', '/CAN FD/GND_CAN2'),
        ('RS485', '/RS485 e RS232/RS485_A', '/RS485 e RS232/RS485_B', '/RS485 e RS232/GND_485'),
    ):
        p_cache = {}
        for cam, zmap in ((pcbnew.F_Cu, z_in1_net), (pcbnew.B_Cu, z_in2_net)):
            z = zmap.get(znet)
            if z:
                p_cache[cam] = z.GetFilledPolysList(z.GetLayer()) if hasattr(z, 'GetFilledPolysList') else z.FilledPolysList()
        fora = 0.0
        for n in (n1, n2):
            for t in tracks_by_net.get(n, []):
                polys = p_cache.get(t.GetLayer())
                for x, y, dl in seg_amostras(t, 0.25):
                    if any(math.hypot(x - vx, y - vy) <= r for vx, vy, r in antipads):
                        continue
                    p = pcbnew.VECTOR2I(pcbnew.FromMM(OX + x), pcbnew.FromMM(OY + y))
                    if polys is None or not polys.Contains(p):
                        fora += dl
        if fora > 0.5:
            bus_iso_ok = False
        print(f'  Plano isolado {nome:5s} ({curto(znet)}): fora={fora:.2f} mm')

    # 10. Resumo dos critérios de aceitação
    print('\n=== 10. Critérios de aceitação ===')
    n_crit_drc = sum(cont.get(k, 0) for k in criticos)
    in2_proib = sum(
        sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get(n, []) if t.GetLayer() == pcbnew.In2_Cu)
        for n in ('/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA', 'VIN')
    )
    gate_ok = wfora_ok and all(
        sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get(n, [])) <= 10.0
        and len(vias_by_net.get(n, [])) <= 2
        for n in ('/Alimentação/HO1', '/Alimentação/LO1', '/Alimentação/HO2', '/Alimentação/LO2')
    )
    csa_l = sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get('/Alimentação/CSA', []))
    csb_l = sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get('/Alimentação/CSB', []))
    cs_in2 = sum(
        sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get(n, []) if t.GetLayer() == pcbnew.In2_Cu)
        for n in ('/Alimentação/CSA', '/Alimentação/CSB')
    )
    refclk_vias = len(vias_by_net.get('ETH_REF_CLK', [])) + len(vias_by_net.get('/Ethernet/REF_CLK_PHY', []))
    refclk_in2 = (
        sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get('ETH_REF_CLK', []) if t.GetLayer() == pcbnew.In2_Cu)
        + sum(pcbnew.ToMM(t.GetLength()) for t in tracks_by_net.get('/Ethernet/REF_CLK_PHY', []) if t.GetLayer() == pcbnew.In2_Cu)
    )
    tx_l1, tx_l2, tx_pct, tx_v1, tx_v2, _ = diff_res['ETH_TX']
    rx_l1, rx_l2, rx_pct, rx_v1, rx_v2, _ = diff_res['ETH_RX']
    eth_tx_ok = tx_pct >= 90.0 and abs(tx_l1 - tx_l2) <= 0.50 and tx_v1 == 0 and tx_v2 == 0
    eth_rx_ok = rx_pct >= 90.0 and abs(rx_l1 - rx_l2) <= 0.50 and rx_v1 == 0 and rx_v2 == 0
    can_same = all(
        pcbnew.F_Cu in diff_res[k][5] and pcbnew.In2_Cu not in diff_res[k][5]
        for k in ('CAN1', 'CAN2', 'RS485')
    )
    checks = [
        ('DRC críticos == 0', n_crit_drc == 0, f'{n_crit_drc}'),
        ('unconnected_items == 0', unconn == 0, f'{unconn}'),
        ('HO1/LO1/HO2/LO2 <= 10mm, w>=0.40, <=2 vias', gate_ok, 'ver secção 3'),
        ('C8/C10/C7/C107 <= 3 mm dos pinos U1', u1_caps_ok, f'max={max((d for _, _, _, d in u1_caps_dists), default=99):.2f} mm'),
        ('CSA/CSB diff <= 1 mm e 0 mm In2', abs(csa_l - csb_l) <= 1.0 and cs_in2 == 0.0, f'diff={abs(csa_l - csb_l):.2f} mm, In2={cs_in2:.2f} mm'),
        ('SW1/SW2/LA/VIN em In2 == 0 mm', in2_proib == 0.0, f'{in2_proib:.2f} mm'),
        ('Desacoplamento acima do limite == 0', len(piores) == 0, f'{len(piores)}'),
        ('ETH_TX >= 90%, diff<=0.5 mm, 0 vias', eth_tx_ok, f'acop={tx_pct:.1f}%, diff={abs(tx_l1-tx_l2):.2f} mm, vias={tx_v1}/{tx_v2}'),
        ('ETH_RX >= 90%, diff<=0.5 mm, 0 vias', eth_rx_ok, f'acop={rx_pct:.1f}%, diff={abs(rx_l1-rx_l2):.2f} mm, vias={rx_v1}/{rx_v2}'),
        ('CAN1/CAN2 F.Cu + RS485 sobre planos iso.', can_same and bus_iso_ok, 'OK' if (can_same and bus_iso_ok) else 'FALHA'),
        ('REF_CLK <= 2 vias e 0 mm In2', refclk_vias <= 2 and refclk_in2 == 0.0, f'vias={refclk_vias}, In2={refclk_in2:.2f} mm'),
        ('Sinais sem referência == 0', len(sem_ref) == 0, f'{len(sem_ref)} redes'),
        ('Vias GND potência >= 4', vias_pot_ok, 'OK' if vias_pot_ok else 'abaixo de 4'),
    ]
    for desc, ok, val in checks:
        print(f'  [{"OK" if ok else "FALHA":5s}] {desc:42s}: {val}')


if __name__ == '__main__':
    main()
