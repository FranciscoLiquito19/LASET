"""Encaminhamento dos sinais críticos (Fase 4): Ethernet 100 Ohm, RMII, cristais, CAN/RS485, SWD.

Uso:  python3 criticos.py     (depois de potencia.py)

Cumpre os critérios da secção 3 e 4:
  - Ethernet TXP/TXN e RXP/RXN: pares diferenciais 100 Ohm (0,22 mm / 0,18 mm -> pitch 0,40 mm)
    em F.Cu, 0 vias, >= 90 % acoplados (folga <= +0,05 mm), diff <= 0,5 mm, nada sob os magnéticos do J3;
  - Cristais Y1 (STM32) e Y2 (LAN8742A): só em F.Cu, 0 vias, curtos;
  - RMII (REF_CLK com R94 série <= 2 vias e 0 mm In2, RXD0/1, CRS_DV, TXD0/1, TX_EN, MDIO, MDC);
  - CAN1, CAN2, RS485: pares diferenciais lado a lado em F.Cu (w=0,35, pitch=0,61), sobre planos isolados;
  - SWD (J2 -> U3): SWCLK, SWDIO, SWO, NRST (fora do fosso de CHASSIS e longe de HV).
"""
import math
import os
import sys

import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from pcb import PCB, OX, OY  # noqa: E402
from router import Router, L_F, L_B, L_IN2, loc, to_g  # noqa: E402


def pad_info(b, ref, num):
    f = b.FindFootprintByReference(ref)
    for p in f.Pads():
        if p.GetNumber() == str(num):
            li = L_B if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else L_F
            return loc(p.GetPosition()), li, p.GetNet()
    raise KeyError(f'{ref}.{num}')


def pad_by_net(b, ref, net_short):
    f = b.FindFootprintByReference(ref)
    for p in f.Pads():
        if p.GetNetname().rsplit('/', 1)[-1] == net_short:
            li = L_B if (not p.IsOnLayer(pcbnew.F_Cu) and p.IsOnLayer(pcbnew.B_Cu)) else L_F
            return loc(p.GetPosition()), li, p.GetNet()
    raise KeyError(f'{ref}:{net_short}')


def _chanfrar(wps, chanfro=0.35):
    """Substitui cantos retos de 90° por dois cantos de 45° para manter pitch <= nominal + 0,05 mm."""
    if len(wps) < 3:
        return wps
    out = [wps[0]]
    for i in range(1, len(wps) - 1):
        x0, y0 = wps[i - 1]
        x1, y1 = wps[i]
        x2, y2 = wps[i + 1]
        l1 = math.hypot(x1 - x0, y1 - y0)
        l2 = math.hypot(x2 - x1, y2 - y1)
        d = min(chanfro, l1 * 0.35, l2 * 0.35)
        if d > 0.05:
            u1x, u1y = (x1 - x0) / l1, (y1 - y0) / l1
            u2x, u2y = (x2 - x1) / l2, (y2 - y1) / l2
            if abs(u1x * u2x + u1y * u2y) < 0.35:
                out.append((x1 - u1x * d, y1 - u1y * d))
                out.append((x1 + u2x * d, y1 + u2y * d))
                continue
        out.append((x1, y1))
    out.append(wps[-1])
    return out


def par_acoplado(rt, n1, n2, start1, start2, tail1, tail2, wps,
                 width=0.22, pitch=0.40, li=L_F, locked=True, chanfro=0.32):
    """Traça um par diferencial acoplado com esquadrias exatas e cantos chanfrados a 45°."""
    wps = _chanfrar(wps, chanfro) if chanfro > 0 else wps
    half = pitch / 2.0
    norms, segs = [], []
    for i in range(len(wps) - 1):
        x0, y0 = wps[i]
        x1, y1 = wps[i + 1]
        L = math.hypot(x1 - x0, y1 - y0)
        if L >= 1e-4:
            segs.append((wps[i], wps[i + 1]))
            norms.append((-(y1 - y0) / L, (x1 - x0) / L))

    p1_ref, p2_ref = start1[-1], start2[-1]
    nx0, ny0 = norms[0]
    sinal = 1.0 if ((p1_ref[0] - p2_ref[0]) * nx0 + (p1_ref[1] - p2_ref[1]) * ny0 >= 0) else -1.0

    c1 = list(start1) + [(segs[0][0][0] + sinal * half * nx0, segs[0][0][1] + sinal * half * ny0)]
    c2 = list(start2) + [(segs[0][0][0] - sinal * half * nx0, segs[0][0][1] - sinal * half * ny0)]

    for i in range(1, len(segs)):
        vx, vy = segs[i][0]
        ax, ay = norms[i - 1]
        bx, by = norms[i]
        mx, my = ax + bx, ay + by
        denom = mx * bx + my * by
        if abs(denom) < 0.25:
            denom = 1.0
            mx, my = bx, by
        offx = sinal * half * mx / denom
        offy = sinal * half * my / denom
        c1.append((vx + offx, vy + offy))
        c2.append((vx - offx, vy - offy))

    nxe, nye = norms[-1]
    ex, ey = segs[-1][1]
    c1.append((ex + sinal * half * nxe, ey + sinal * half * nye))
    c2.append((ex - sinal * half * nxe, ey - sinal * half * nye))
    c1.extend(tail1)
    c2.extend(tail2)

    rt.add_track(n1, li, width, c1, locked=locked)
    rt.add_track(n2, li, width, c2, locked=locked)


def achar_via_livre(rt, b, net, cx, cy, x_rng, y_rng, d=0.45, drill=0.20, ignorar_rede=False):
    """Procura posição livre de via respeitando hole_clearance (>=0,27 mm a SMD) e hole_to_hole.

    Com ignorar_rede=True os pads SMD da própria rede não contam (via encostada ao pad que vai servir).
    """
    nc = net.GetNetCode()
    smd_boxes = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                if ignorar_rede and p.GetNetCode() == nc:
                    continue
                bb = p.GetBoundingBox()
                smd_boxes.append((
                    pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY,
                    pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY,
                ))
    cands = []
    x = x_rng[0]
    while x <= x_rng[1] + 1e-6:
        y = y_rng[0]
        while y <= y_rng[1] + 1e-6:
            cands.append((math.hypot(x - cx, y - cy), round(x, 2), round(y, 2)))
            y += 0.06
        x += 0.06
    cands.sort()
    r_hole = drill / 2.0 + 0.27

    def smd_ok(vx, vy):
        for x0, y0, x1, y1 in smd_boxes:
            if math.hypot(max(0.0, x0 - vx, vx - x1), max(0.0, y0 - vy, vy - y1)) < r_hole:
                return False
        return True

    for cl_try in (0.16, 0.10):
        for _, vx, vy in cands:
            if rt.can_place_via(nc, vx, vy, d=d, clear=cl_try, allow_smd=False) and smd_ok(vx, vy):
                return (vx, vy)
    # Último recurso: teste geométrico exato. A grelha de 0,1 mm (caixa quadrada, pads alargados para fora)
    # recusa cantos apertados que cumprem as regras; aqui mantém-se clear 0,16 mm e hole_clearance 0,27 mm.
    itens = _itens_cobre(b, x_rng[0] - 1.5, y_rng[0] - 1.5, x_rng[1] + 1.5, y_rng[1] + 1.5)
    for _, vx, vy in cands:
        if smd_ok(vx, vy) and _via_exata_ok(rt, itens, nc, vx, vy, d, drill, 0.16):
            return (vx, vy)
    return None


def _itens_cobre(b, x0, y0, x1, y1):
    """Cobre perto da janela: pads (caixas), pistas (segmentos) e vias (círculos), com rede e furo."""
    def perto(bx0, by0, bx1, by1):
        return bx1 >= x0 and bx0 <= x1 and by1 >= y0 and by0 <= y1

    itens = []
    for f in b.GetFootprints():
        for p in f.Pads():
            bb = p.GetBoundingBox()
            cx0, cy0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
            cx1, cy1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
            if perto(cx0, cy0, cx1, cy1):
                furo = pcbnew.ToMM(p.GetDrillSize().x) if p.GetDrillSize().x > 0 else 0.0
                itens.append(('caixa', p.GetNetCode(), (cx0, cy0, cx1, cy1), loc(p.GetPosition()), furo))
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            c = loc(t.GetPosition())
            if perto(c[0], c[1], c[0], c[1]):
                itens.append(('via', t.GetNetCode(), pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu)) / 2.0, c,
                              pcbnew.ToMM(t.GetDrillValue())))
        else:
            s, e = loc(t.GetStart()), loc(t.GetEnd())
            if perto(min(s[0], e[0]), min(s[1], e[1]), max(s[0], e[0]), max(s[1], e[1])):
                itens.append(('seg', t.GetNetCode(), pcbnew.ToMM(t.GetWidth()) / 2.0, (s, e), 0.0))
    return itens


def _via_exata_ok(rt, itens, nc, vx, vy, d, drill, clear, h2h=0.25):
    """Via em (vx, vy): cobre de outras redes a >= clear (todas as camadas) e furo a furo >= h2h."""
    gx, gy = to_g(vx, vy)
    if rt.via_bloq[gy, gx]:
        return False
    rv = d / 2.0
    for tipo, net_o, geo, c, furo in itens:
        if tipo == 'caixa':
            x0, y0, x1, y1 = geo
            dist = math.hypot(max(0.0, x0 - vx, vx - x1), max(0.0, y0 - vy, vy - y1))
            if net_o != nc and dist < rv + clear:
                return False
        elif tipo == 'via':
            dist = math.hypot(c[0] - vx, c[1] - vy) - geo
            if net_o != nc and dist < rv + clear:
                return False
        else:
            (sx, sy), (ex, ey) = c
            L2 = (ex - sx) ** 2 + (ey - sy) ** 2
            k = 0.0 if L2 < 1e-12 else max(0.0, min(1.0, ((vx - sx) * (ex - sx) + (vy - sy) * (ey - sy)) / L2))
            dist = math.hypot(sx + k * (ex - sx) - vx, sy + k * (ey - sy) - vy) - geo
            if net_o != nc and dist < rv + clear:
                return False
        if furo > 0 and math.hypot(c[0] - vx, c[1] - vy) - furo / 2.0 - drill / 2.0 < h2h:
            return False
    return True


def main():
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)

    # --- 1. Pares diferenciais Ethernet 100 Ohm (F.Cu, 0 vias, w=0,22, pitch=0,40) ---
    p_rxp_u, _, n_rxp = pad_by_net(b, 'U4', 'RXP')
    p_rxn_u, _, n_rxn = pad_by_net(b, 'U4', 'RXN')
    p_rxp_j, _, _ = pad_by_net(b, 'J3', 'RXP')
    p_rxn_j, _, _ = pad_by_net(b, 'J3', 'RXN')
    # ETH_RX: meandro em x=50,35..54,13, y=18,10..22,70 (livre de L2.2 e de ETH_TX em y>=23,15) -> >=90,4%, diff<=0,20
    par_acoplado(
        rt, n_rxp, n_rxn,
        [p_rxp_u, (48.10, 25.85), (48.45, 25.25)],
        [p_rxn_u, (48.20, 26.35), (48.65, 25.80)],
        [(59.20, 19.08), (61.10, 19.08), (61.60, 18.58), (62.10, 18.58), p_rxp_j],
        [(59.20, 19.48), (59.20, 20.59), p_rxn_j],
        [(48.55, 25.45), (49.25, 24.75), (49.25, 23.70), (49.80, 23.70), (49.80, 24.30), (50.35, 23.75),
         (50.35, 18.10), (50.89, 18.10), (50.89, 22.70),
         (51.43, 22.70), (51.43, 18.10), (51.97, 18.10), (51.97, 22.70),
         (52.51, 22.70), (52.51, 18.10), (53.05, 18.10), (53.05, 22.70),
         (53.59, 22.70), (53.59, 18.10), (54.13, 18.10), (54.13, 22.25),
         (57.23, 22.25), (57.23, 19.28), (59.20, 19.28)],
        width=0.22, pitch=0.40, li=L_F, locked=True, chanfro=0.18,
    )

    p_txp_u, _, n_txp = pad_by_net(b, 'U4', 'TXP')
    p_txn_u, _, n_txn = pad_by_net(b, 'U4', 'TXN')
    p_txp_j, _, _ = pad_by_net(b, 'J3', 'TXP')
    p_txn_j, _, _ = pad_by_net(b, 'J3', 'TXN')
    # ETH_TX: dentes x=54,75..58,05 (y=23,15..24,15) + meandro x=58,55..62,10 y=21,95..24,10 (acoplado até x=63,38)
    par_acoplado(
        rt, n_txp, n_txn,
        [p_txp_u, (48.25, 26.85)],
        [p_txn_u, (48.31, 27.35)],
        [(63.38, 19.15), (63.80, 19.15), (64.64, 18.31), p_txp_j],
        [(63.38, 19.55), p_txn_j],
        [(48.92, 26.46), (50.35, 25.03), (51.28, 24.15), (54.75, 24.15),
         (54.75, 23.15), (55.30, 23.15), (55.30, 24.15), (55.85, 24.15), (55.85, 23.15),
         (56.40, 23.15), (56.40, 24.15), (56.95, 24.15), (56.95, 23.15),
         (57.50, 23.15), (57.50, 24.15), (58.05, 24.15), (58.05, 23.15),
         (58.55, 23.15), (58.55, 21.95), (59.14, 21.95), (59.14, 24.10),
         (59.73, 24.10), (59.73, 21.95), (60.32, 21.95), (60.32, 24.10),
         (60.91, 24.10), (60.91, 21.95), (61.50, 21.95), (61.50, 24.10),
         (62.10, 24.10), (62.10, 19.35), (63.38, 19.35)],
        width=0.22, pitch=0.40, li=L_F, locked=True, chanfro=0.20,
    )
    # Terminações Ethernet 49,9 Ohm (R34..R37) ligadas diretamente em B.Cu aos pads PTH de J3 (0 vias!)
    p_r34, _, _ = pad_by_net(b, 'R34', 'TXP')
    p_r35, _, _ = pad_by_net(b, 'R35', 'TXN')
    p_r36, _, _ = pad_by_net(b, 'R36', 'RXP')
    p_r37, _, _ = pad_by_net(b, 'R37', 'RXN')
    rt.add_track(n_txp, L_B, 0.18, [p_r34, p_txp_j], locked=True)
    rt.add_track(n_txn, L_B, 0.18, [p_r35, p_txn_j], locked=True)
    rt.add_track(n_rxp, L_B, 0.18, [p_r36, p_rxp_j], locked=True)
    rt.add_track(n_rxn, L_B, 0.18, [p_r37, p_rxn_j], locked=True)

    # --- 2. Cristais Y1 (STM32) e Y2 (LAN8742A): F.Cu apenas, 0 vias ---
    p_xi_u, _, n_xi = pad_by_net(b, 'U4', 'XI')
    p_xo_u, _, n_xo = pad_by_net(b, 'U4', 'XO')
    p_xi_y, _, _ = pad_by_net(b, 'Y2', 'XI')
    p_xo_y, _, _ = pad_by_net(b, 'Y2', 'XO')
    rt.add_track(n_xi, L_F, 0.15, [
        p_xi_u, (44.85, 23.50), (42.80, 23.50), (42.30, 23.00), (40.62, 23.00),
        (40.62, 27.55), (40.87, 27.80), (42.62, 27.80), (43.00, 28.18), (43.00, 32.45), p_xi_y
    ], locked=True)
    rt.add_track(n_xo, L_F, 0.15, [
        p_xo_u, (45.35, 23.05), (42.95, 23.05), (42.45, 22.55), (40.25, 22.55),
        (40.25, 27.64), (40.75, 28.14), (42.49, 28.14), (42.68, 28.33), (42.68, 33.90),
        (43.00, 34.22), (48.10, 34.22), (48.10, 30.75), p_xo_y
    ], locked=True)
    # C47 (carga do XO) está em B.Cu a leste do Y2.3 (pcb.py): via na vertical XO (x = 48,10) e ligação curta
    # em B.Cu. A antiga ligação XO -> C47 pelo norte do U4 fechava os pinos U4.1, U4.2 e U4.24.
    p_c47_1 = pad_info(b, 'C47', 1)[0]
    v_xo = achar_via_livre(rt, b, n_xo, 48.10, 30.90, (48.10, 48.10), (30.80, 31.30))
    assert v_xo is not None, 'Sem via livre para XO junto a C47'
    rt.add_via(n_xo, v_xo[0], v_xo[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_xo, L_B, 0.15, [v_xo, p_c47_1], locked=True)
    v_xi = achar_via_livre(rt, b, n_xi, 43.90, 33.62, (43.5, 44.3), (33.40, 33.85))
    assert v_xi is not None, 'Sem via livre para XI junto a Y2'
    rt.add_via(n_xi, v_xi[0], v_xi[1], d=0.45, furo=0.20, locked=True)
    rt.route(n_xi, p_xi_y, L_F, v_xi, L_F, width=0.15, clear=0.15, max_vias=0,
             allow_layers=(L_F,), margin=4.0, locked=True)
    p_c46_1 = pad_info(b, 'C46', 1)[0]
    rt.route(n_xi, v_xi, L_B, (44.80, 32.60), L_B, width=0.15, clear=0.15, max_vias=0,
             allow_layers=(L_B,), margin=4.0, locked=True)
    rt.route(n_xi, (44.80, 32.60), L_B, p_c46_1, L_B, width=0.15, clear=0.15, max_vias=0,
             allow_layers=(L_B,), margin=6.0, locked=True)
    p_y2_2, _, n_gnd = pad_info(b, 'Y2', 2)
    v_y2g = achar_via_livre(rt, b, n_gnd, 46.35, 33.62, (46.1, 47.0), (33.40, 33.85))
    assert v_y2g is not None, 'Sem via livre GND junto a Y2'
    rt.add_via(n_gnd, v_y2g[0], v_y2g[1], d=0.45, furo=0.20, locked=True)
    rt.route(n_gnd, p_y2_2, L_F, v_y2g, L_F, width=0.20, clear=0.15, max_vias=0,
             allow_layers=(L_F,), margin=4.0, locked=True)
    p_y1_2, _, _ = pad_info(b, 'Y1', 2)
    v_y1g = achar_via_livre(rt, b, n_gnd, 48.10, 36.06, (47.4, 48.6), (35.2, 37.6))
    assert v_y1g is not None, 'Sem via livre GND junto a Y1'
    rt.add_via(n_gnd, v_y1g[0], v_y1g[1], d=0.45, furo=0.20, locked=True)
    rt.route(n_gnd, p_y1_2, L_F, v_y1g, L_F, width=0.20, clear=0.15, max_vias=0,
             allow_layers=(L_F,), margin=4.0, locked=True)
    p_c47_2 = pad_info(b, 'C47', 2)[0]
    v_c47g = achar_via_livre(rt, b, n_gnd, p_c47_2[0], p_c47_2[1] + 0.85, (48.80, 49.20), (32.55, 33.05))
    assert v_c47g is not None, 'Sem via livre GND para C47.2'
    rt.add_via(n_gnd, v_c47g[0], v_c47g[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_gnd, L_B, 0.20, [p_c47_2, v_c47g], locked=True)

    # RBIAS: R30 em B.Cu ao lado do U4.24 (pcb.py). Fuga curta para norte, via, e B.Cu até R30.1;
    # R30.2 liga à pastilha térmica (GND) do U4 em B.Cu. Fica fora do caminho do par RX.
    p_u4_24, _, n_rbias = pad_info(b, 'U4', 24)
    p_r30_1 = pad_info(b, 'R30', 1)[0]
    p_r30_2 = pad_info(b, 'R30', 2)[0]
    v_rb = achar_via_livre(rt, b, n_rbias, 47.80, 24.90, (47.70, 47.90), (24.82, 24.98), ignorar_rede=True)
    assert v_rb is not None, 'Sem via livre para RBIAS junto a U4.24'
    rt.add_track(n_rbias, L_F, 0.15, [p_u4_24, (v_rb[0], p_u4_24[1]), v_rb], locked=True)
    rt.add_via(n_rbias, v_rb[0], v_rb[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_rbias, L_B, 0.15, [v_rb, p_r30_1], locked=True)
    rt.add_track(n_gnd, L_B, 0.20, [p_r30_2, (46.70, p_r30_2[1])], locked=True)

    # --- 3. Pares diferenciais CAN1, CAN2, RS485 (F.Cu apenas, 0 vias, lado a lado sobre planos isolados) ---
    p_ch1_u, _, n_ch1 = pad_by_net(b, 'U5', 'CANH1')
    p_cl1_u, _, n_cl1 = pad_by_net(b, 'U5', 'CANL1')
    p_ch1_j, _, _ = pad_by_net(b, 'J4', 'CANH1')
    p_cl1_j, _, _ = pad_by_net(b, 'J4', 'CANL1')
    par_acoplado(
        rt, n_cl1, n_ch1,
        [p_cl1_u, (p_cl1_u[0], 60.55)], [p_ch1_u, (p_ch1_u[0], 60.55)],
        [(p_cl1_j[0], 63.95), p_cl1_j], [(p_ch1_j[0], 63.95), p_ch1_j],
        [(22.25, 61.00), (22.30, 63.45)],
        width=0.35, pitch=0.62, li=L_F, locked=True, chanfro=0.25,
    )

    p_ch2_u, _, n_ch2 = pad_by_net(b, 'U6', 'CANH2')
    p_cl2_u, _, n_cl2 = pad_by_net(b, 'U6', 'CANL2')
    p_ch2_j, _, _ = pad_by_net(b, 'J5', 'CANH2')
    p_cl2_j, _, _ = pad_by_net(b, 'J5', 'CANL2')
    # CANL2 desce pelo vão entre J5.3 e J5.2 (x=38,93); CANH2 desce pelo vão entre J5.2 e J5.1 (x=40,88) libertando U6.15
    rt.add_track(n_cl2, L_F, 0.35, [p_cl2_u, (p_cl2_u[0], 62.40), (p_cl2_j[0], 62.40), p_cl2_j], locked=True)
    rt.add_track(n_ch2, L_F, 0.35, [p_ch2_u, (p_ch2_u[0], 61.35), (40.88, 61.35), (40.88, p_ch2_j[1]), p_ch2_j], locked=True)
    p_u6_15, _, n_gc2 = pad_info(b, 'U6', 15)
    v_gc2 = achar_via_livre(rt, b, n_gc2, 41.65, 61.35, (41.35, 42.10), (61.25, 61.60))
    assert v_gc2 is not None, 'Sem via livre GND_CAN2 para U6.15'
    rt.add_track(n_gc2, L_F, 0.18, [p_u6_15, (p_u6_15[0], v_gc2[1]), v_gc2], locked=True)
    rt.add_via(n_gc2, v_gc2[0], v_gc2[1], d=0.45, furo=0.20, locked=True)
    p_u6_16, _, n_vc2 = pad_info(b, 'U6', 16)
    v_vc2 = achar_via_livre(rt, b, n_vc2, 42.90, 61.48, (42.70, 43.60), (61.25, 61.75))
    assert v_vc2 is not None, 'Sem via livre VISO_CAN2 para U6.16'
    rt.add_track(n_vc2, L_F, 0.16, [p_u6_16, (p_u6_16[0], v_vc2[1]), v_vc2], locked=True)
    rt.add_via(n_vc2, v_vc2[0], v_vc2[1], d=0.45, furo=0.20, locked=True)
    vis_pads = [
        loc(p.GetPosition()) for f in b.GetFootprints() if f.GetLayer() == pcbnew.B_Cu
        for p in f.Pads() if p.GetNetname() == '/CAN FD/VISO_CAN2'
    ]
    if vis_pads:
        p_vc2_b = min(vis_pads, key=lambda q: math.hypot(q[0] - v_vc2[0], q[1] - v_vc2[1]))
        rt.route(n_vc2, v_vc2, L_B, p_vc2_b, L_B, width=0.18, clear=0.16, max_vias=0,
                 allow_layers=(L_B,), margin=8.0, locked=True)

    p_a13, _, n_a = pad_info(b, 'U7', 13)
    p_a18, _, _ = pad_info(b, 'U7', 18)
    p_b15, _, n_b = pad_info(b, 'U7', 15)
    p_b17, _, _ = pad_info(b, 'U7', 17)
    p_a_j, _, _ = pad_by_net(b, 'J6', 'RS485_A')
    p_b_j, _, _ = pad_by_net(b, 'J6', 'RS485_B')
    par_acoplado(
        rt, n_a, n_b,
        [p_a13, (p_a13[0] + 1.85, p_a13[1])], [p_b15, (p_b15[0] + 1.85, p_b15[1])],
        [(65.40, p_a_j[1]), p_a_j], [(65.40, p_b_j[1]), p_b_j],
        [(p_a13[0] + 2.35, 34.40), (65.00, 33.50)],
        width=0.35, pitch=0.62, li=L_F, locked=True, chanfro=0.0,
    )
    p_u7_16, _, n_g485 = pad_info(b, 'U7', 16)
    v_g485 = achar_via_livre(rt, b, n_g485, 62.00, 31.10, (61.4, 62.5), (30.8, 33.2))
    assert v_g485 is not None, 'Sem via livre GND_485 para U7.16'
    rt.add_via(n_g485, v_g485[0], v_g485[1], d=0.45, furo=0.20, locked=True)
    rt.route(n_g485, p_u7_16, L_F, v_g485, L_F, width=0.22, clear=0.18, max_vias=0,
             allow_layers=(L_F,), margin=6.0, locked=True)
    if not rt.route(n_b, p_b17, L_F, (p_b15[0] + 1.85, p_b15[1]), L_F, width=0.25, clear=0.26,
                    via_d=0.45, via_drill=0.20, max_vias=2, allow_layers=(L_F, L_B), margin=6.0, locked=True):
        print('AVISO criticos: falhou RS485_B (U7.17 -> U7.15)')
    v_a18 = achar_via_livre(rt, b, n_a, 67.40, 26.90, (66.5, 68.1), (26.3, 27.5)) or (67.40, 26.90)
    v_a13 = achar_via_livre(rt, b, n_a, p_a13[0] + 1.90, p_a13[1], (61.4, 62.3), (35.2, 36.1)) or (p_a13[0] + 1.90, p_a13[1])
    assert rt.route(n_a, p_a18, L_F, v_a18, L_F, width=0.22, clear=0.26, max_vias=0,
                    allow_layers=(L_F,), margin=12.0, locked=True), 'Falhou RS485_A (U7.18 -> v_a18)'
    rt.add_via(n_a, v_a18[0], v_a18[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_a, L_F, 0.25, [p_a13, v_a13], locked=True)
    rt.add_via(n_a, v_a13[0], v_a13[1], d=0.45, furo=0.20, locked=True)
    j10_mps = [p for p in b.FindFootprintByReference('J10').Pads() if p.GetNumber() == 'MP']
    if len(j10_mps) >= 2 and j10_mps[0].GetNetCode() == j10_mps[1].GetNetCode():
        rt.route(j10_mps[0].GetNet(), loc(j10_mps[0].GetPosition()), L_F,
                 loc(j10_mps[1].GetPosition()), L_F, width=0.25, clear=0.20,
                 max_vias=0, allow_layers=(L_F,), margin=6.0, locked=True)

    # --- 4. REF_CLK com R94 série (<= 2 vias total, 0 mm In2): vias e lado F.Cu primeiro ---
    p_rcp, _, n_rcp = pad_by_net(b, 'U4', 'REF_CLK_PHY')
    p_r1, _, _ = pad_by_net(b, 'R94', 'REF_CLK_PHY')
    p_r2, _, n_rc = pad_by_net(b, 'R94', 'ETH_REF_CLK')
    p_u3_rc, _, _ = pad_by_net(b, 'U3', 'ETH_REF_CLK')
    v_rcp = achar_via_livre(rt, b, n_rcp, 44.85, 29.45, (44.75, 44.95), (29.35, 29.65))
    assert v_rcp is not None, 'Sem via livre para REF_CLK_PHY junto a U4'
    rt.add_track(n_rcp, L_F, 0.16, [p_rcp, (44.85, 29.25), v_rcp], locked=True)
    rt.add_via(n_rcp, v_rcp[0], v_rcp[1], d=0.45, furo=0.20, locked=True)

    v_rc = achar_via_livre(rt, b, n_rc, 40.15, 29.05, (39.6, 40.7), (28.80, 29.35))
    assert v_rc is not None, 'Sem via livre para ETH_REF_CLK junto a U3'
    rt.add_track(n_rc, L_F, 0.16, [p_u3_rc, v_rc], locked=True)
    rt.add_via(n_rc, v_rc[0], v_rc[1], d=0.45, furo=0.20, locked=True)

    # --- 5. Vias de fuga livres em U4 (C41 rodado a 90° e C32/R94 afastados abrem bolsos limpos) ---
    u4_vias = {}
    via_specs_u4 = [
        ('ETH_RXD1',   [(42.90, 25.35)], (42.58, 24.80), (42.40, 42.90), (24.50, 25.10)),
        ('ETH_RXD0',   [(41.67, 25.85)], (41.15, 26.33), (40.95, 41.40), (26.15, 26.55)),
        ('ETH_CRS_DV', [(41.80, 27.35)], (41.40, 27.35), (41.15, 41.65), (27.15, 27.55)),
        ('ETH_MDIO',   [(43.66, 28.45)], (43.62, 28.60), (43.45, 43.85), (28.35, 28.80)),
        ('ETH_MDC',    [(44.35, 29.15)], (44.18, 29.55), (43.95, 44.35), (29.35, 29.75)),
        ('ETH_TXD1',   [(46.85, 28.95)], (47.80, 28.95), (47.55, 48.10), (28.60, 29.35)),
        ('ETH_TX_EN',  [(45.85, 29.35)], (46.08, 29.53), (45.90, 46.25), (29.35, 29.75)),
        ('ETH_TXD0',   [(46.35, 28.95), (46.75, 29.35), (47.20, 29.35)], (47.20, 29.58), (46.90, 47.55), (29.35, 29.75)),
    ]
    for sig, inter, (cx, cy), xr, yr in via_specs_u4:
        p0, _, net = pad_by_net(b, 'U4', sig)
        vp = achar_via_livre(rt, b, net, cx, cy, xr, yr)
        assert vp is not None, f'Sem via livre para U4.{sig} em {xr}x{yr}'
        rt.add_track(net, L_F, 0.15, [p0] + inter + [vp], locked=True)
        rt.add_via(net, vp[0], vp[1], d=0.45, furo=0.20, locked=True)
        u4_vias[sig] = (vp, L_B, net)
        print(f'  U4 {sig:11s} -> via {vp}')

    p_u4_9, _, n_3v3 = pad_info(b, 'U4', 9)
    p_c41_1, _, _ = pad_info(b, 'C41', 1)
    v_u4_9 = achar_via_livre(rt, b, n_3v3, 42.30, 26.72, (42.05, 42.45), (26.50, 26.90))
    assert v_u4_9 is not None, 'Sem via livre +3V3 para U4.9/C41.1'
    rt.add_via(n_3v3, v_u4_9[0], v_u4_9[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_3v3, L_F, 0.16, [p_u4_9, (42.70, 26.35), v_u4_9], locked=True)
    rt.add_track(n_3v3, L_B, 0.16, [v_u4_9, (42.70, 27.00), p_c41_1], locked=True)
    p_u4_15, _, n_nrst = pad_info(b, 'U4', 15)
    v_nrst = achar_via_livre(rt, b, n_nrst, 45.45, 33.62, (45.00, 45.80), (33.35, 33.85))
    assert v_nrst is not None, 'Sem via livre NRST sob Y2'
    rt.add_track(n_nrst, L_F, 0.15, [
        p_u4_15, (45.50, 29.20), (45.50, 29.80), (45.80, 30.10), (45.80, 33.30), v_nrst
    ], locked=True)
    rt.add_via(n_nrst, v_nrst[0], v_nrst[1], d=0.45, furo=0.20, locked=True)

    # Fechar REF_CLK em B.Cu passando por y=29,05 (folga larga da via ETH_MDIO em 43,63/28,59 e ETH_MDC em 44,20/29,55)
    rt.add_track(n_rcp, L_B, 0.16, [v_rcp, (44.65, 29.05), (43.95, 29.05), p_r1], locked=True)
    if not rt.route(n_rc, v_rc, L_B, p_r2, L_B, width=0.16, clear=0.20, max_vias=0,
                    allow_layers=(L_B,), margin=10.0, locked=True):
        print('AVISO criticos: falhou ETH_REF_CLK (R94 -> U3)')

    # --- 6. Fugas + vias livres em U3 no núcleo vazio (B.Cu/F.Cu) + encaminhamento RMII/SWD ---
    for sig, dx, dy in (('OSC_IN', 0.90, 0.0), ('OSC_OUT', 0.90, 0.0)):
        p1, l1, net = pad_by_net(b, 'U3', sig)
        s1 = (p1[0] + dx, p1[1] + dy)
        rt.add_track(net, l1, 0.15, [p1, s1], locked=True)
        p0, l0, _ = pad_by_net(b, 'Y1', sig)
        if not rt.route(net, s1, l1, p0, l0, width=0.16, clear=0.16, max_vias=0,
                        allow_layers=(L_F,), margin=8.0, locked=True):
            print(f'AVISO criticos: falhou {sig} (U3 -> Y1)')

    # Vias livres em U3 para RMII; saída ortogonal 0,85 mm + ligação limpa em F.Cu até à via
    u3_vias = {}
    via_specs_u3 = [
        ('ETH_RXD1',   (0.0,  0.85), (33.5, 35.6), (27.7, 31.2)),
        ('ETH_RXD0',   (0.0,  0.85), (37.90, 38.30), (29.10, 29.45)),
        ('ETH_CRS_DV', (0.0,  0.85), (38.65, 39.15), (31.25, 31.60)),
        ('ETH_MDC',    (-0.85, 0.0), (39.45, 40.05), (32.85, 33.30)),
        # MDIO: via logo a seguir ao pino (a norte da via REF_CLK); liga direto em B.Cu à via do U4.12.
        # A via antiga (x = 36,3..37,5) obrigava a uma volta em B.Cu que fechava C20, FB1 e U3.30..34.
        ('ETH_MDIO',   (-0.85, 0.0), (40.20, 40.40), (28.20, 28.50)),
        ('ETH_TXD1',   (0.85,  0.0), (21.5, 25.2), (28.0, 31.0)),
        ('ETH_TX_EN',  (0.0, -0.85), (29.0, 31.5), (43.8, 45.2)),
        ('ETH_TXD0',   (0.0, -0.85), (31.5, 33.8), (43.8, 45.2)),
    ]
    for sig, (dx, dy), xr, yr in via_specs_u3:
        p1, _, net = pad_by_net(b, 'U3', sig)
        s1 = (p1[0] + dx, p1[1] + dy)
        rt.add_track(net, L_F, 0.15, [p1, s1], locked=True)
        vp = achar_via_livre(rt, b, net, s1[0], s1[1], xr, yr)
        assert vp is not None, f'Sem via livre para U3.{sig} em {xr}x{yr}'
        rt.add_via(net, vp[0], vp[1], d=0.45, furo=0.20, locked=True)
        if not rt.route(net, s1, L_F, vp, L_F, width=0.15, clear=0.15, max_vias=0,
                        allow_layers=(L_F,), margin=8.0, locked=True):
            rt.add_track(net, L_F, 0.15, [s1, vp], locked=True)
        u3_vias[sig] = (vp, L_B, net)

    # Fugas reservadas na coluna direita do U3 (pinos 30 a 34) ANTES da RMII planar, para dentro do corpo
    # do U3 (a leste estão as pistas XI/XO). GND e +3V3 descem logo aos planos; VDDA liga ao C33.1 em B.Cu;
    # GPS_PPS segue em F.Cu pelo núcleo até ao TP9; o C20.1 ganha uma via +3V3 a leste.
    p_u3_31 = pad_info(b, 'U3', 31)[0]
    v_u3_31 = achar_via_livre(rt, b, n_gnd, 40.50, 31.20, (40.40, 40.55), (31.10, 31.30))
    assert v_u3_31 is not None, 'Sem via GND para U3.31'
    rt.add_track(n_gnd, L_F, 0.15, [p_u3_31, (40.80, p_u3_31[1]), v_u3_31], locked=True)
    rt.add_via(n_gnd, v_u3_31[0], v_u3_31[1], d=0.45, furo=0.20, locked=True)

    p_u3_30 = pad_info(b, 'U3', 30)[0]
    v_u3_30 = achar_via_livre(rt, b, n_3v3, 40.45, 31.95, (40.35, 40.55), (31.85, 32.10))
    assert v_u3_30 is not None, 'Sem via +3V3 para U3.30'
    rt.add_track(n_3v3, L_F, 0.15, [p_u3_30, (40.80, p_u3_30[1]), v_u3_30], locked=True)
    rt.add_via(n_3v3, v_u3_30[0], v_u3_30[1], d=0.45, furo=0.20, locked=True)

    p_u3_33, _, n_vdda = pad_info(b, 'U3', 33)
    p_u3_32 = pad_info(b, 'U3', 32)[0]
    p_c33_1 = pad_info(b, 'C33', 1)[0]
    v_vdda = achar_via_livre(rt, b, n_vdda, 40.50, 30.30, (40.40, 40.55), (30.20, 30.40), ignorar_rede=True)
    assert v_vdda is not None, 'Sem via VDDA para U3.32/U3.33'
    rt.add_track(n_vdda, L_F, 0.15, [p_u3_33, (40.80, p_u3_33[1]), v_vdda], locked=True)
    rt.add_track(n_vdda, L_F, 0.15, [p_u3_32, (40.80, p_u3_32[1]), v_vdda], locked=True)
    rt.add_via(n_vdda, v_vdda[0], v_vdda[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_vdda, L_B, 0.20, [v_vdda, p_c33_1], locked=True)

    p_c20_1 = pad_info(b, 'C20', 1)[0]
    v_c20 = achar_via_livre(rt, b, n_3v3, 43.40, 33.00, (43.20, 43.60), (32.80, 33.25))
    assert v_c20 is not None, 'Sem via +3V3 para C20.1'
    rt.add_via(n_3v3, v_c20[0], v_c20[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_3v3, L_B, 0.20, [p_c20_1, v_c20], locked=True)
    # Via GND do bolso entre U3 e Y2 (Y2.4) reservada ANTES da RMII (o A* do MDC atravessava o bolso).
    # O C20.2 desce à massa pela via do U3.31 em B.Cu curto: o canal entre o C20 e o Y2 fica para o MDC.
    v_y24 = achar_via_livre(rt, b, n_gnd, 43.50, 31.20, (43.35, 43.65), (30.90, 31.50))
    assert v_y24 is not None, 'Sem via livre GND no bolso Y2.4'
    rt.add_via(n_gnd, v_y24[0], v_y24[1], d=0.45, furo=0.20, locked=True)
    assert rt.route(n_gnd, pad_info(b, 'Y2', 4)[0], L_F, v_y24, L_F, width=0.18, clear=0.16, max_vias=0,
                    allow_layers=(L_F,), margin=5.0, locked=True), 'Falhou GND (Y2.4 -> v_y24)'
    rt.add_track(n_gnd, L_B, 0.20, [pad_info(b, 'C20', 2)[0], v_u3_31], locked=True)

    p_u3_34, _, n_pps = pad_info(b, 'U3', 34)
    s_pps = (p_u3_34[0] - 0.95, p_u3_34[1])
    rt.add_track(n_pps, L_F, 0.15, [p_u3_34, s_pps], locked=True)
    if not rt.route(n_pps, s_pps, L_F, pad_info(b, 'TP9', 1)[0], L_B, width=0.15, clear=0.16,
                    via_d=0.45, via_drill=0.20, max_vias=2, allow_layers=(L_F, L_B),
                    margin=6.0, max_nodes=250000, locked=True):
        print('AVISO criticos: falhou GPS_PPS (U3.34 -> TP9)')
    # Pull-up do MDIO (R33.2) a partir da via nova do MDIO, por dentro do núcleo do U3
    if not rt.route(u3_vias['ETH_MDIO'][2], u3_vias['ETH_MDIO'][0], L_B, pad_info(b, 'R33', 2)[0], L_B,
                    width=0.15, clear=0.16, via_d=0.45, via_drill=0.20, max_vias=2, allow_layers=(L_F, L_B),
                    margin=6.0, max_nodes=250000, locked=True):
        print('AVISO criticos: falhou ETH_MDIO (via U3 -> R33.2)')

    # Proteção HV (0,70 mm) + zona potência + proteção bordas +5V em In2 (aplicada também a rt_rmii)
    import numpy as np
    from router import NX, NY

    def _proteger_potencia(r_inst):
        hv_nets = {'VIN', '/VIN_RAW', '/VIN_F', '/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA'}
        hv_ncs = {n.GetNetCode() for n in b.GetNetsByName().values() if n.GetNetname() in hv_nets}
        mask_hv = np.isin(r_inst.grid, list(hv_ncs))
        rad_hv = 7
        lys, iys, ixs = np.nonzero(mask_hv)
        for li, iy, ix in zip(lys, iys, ixs):
            y0, y1 = max(0, iy - rad_hv), min(NY, iy + rad_hv + 1)
            x0, x1 = max(0, ix - rad_hv), min(NX, ix + rad_hv + 1)
            sub = r_inst.grid[li, y0:y1, x0:x1]
            sub[sub == -1] = -2
        r_inst.grid[L_F, :225, :305][r_inst.grid[L_F, :225, :305] == -1] = -2
        r_inst.grid[L_B, :225, :356][r_inst.grid[L_B, :225, :356] == -1] = -2
        r_inst.grid[L_B, :257, 353:427][r_inst.grid[L_B, :257, 353:427] == -1] = -2
        r_inst.grid[L_B, 463:522, 145:522][r_inst.grid[L_B, 463:522, 145:522] == -1] = -2

    _proteger_potencia(rt)

    # Ligar C21.2/C22.2 e C32.2->C41.2->U4.25 em B.Cu antes das pistas RMII (evita encerramento topológico)
    p_c21_2, _, n_gnd_b = pad_info(b, 'C21', 2)
    p_c22_2, _, _ = pad_info(b, 'C22', 2)
    p_c32_2, _, _ = pad_info(b, 'C32', 2)
    p_c41_2, _, _ = pad_info(b, 'C41', 2)
    rt.add_track(n_gnd_b, L_B, 0.16, [p_c21_2, p_c22_2], locked=True)
    v_c2g = achar_via_livre(rt, b, n_gnd_b, 37.15, 29.65, (36.90, 37.40), (29.40, 29.95))
    assert v_c2g is not None, 'Sem via livre GND para C21/C22'
    rt.add_via(n_gnd_b, v_c2g[0], v_c2g[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_gnd_b, L_B, 0.16, [p_c22_2, (37.15, 28.95), v_c2g], locked=True)
    # C33.2 (GND) liga à mesma via (antes ia pela pista U3.31 -> C33.2, que fechava o FB1.1)
    if not rt.route(n_gnd_b, pad_info(b, 'C33', 2)[0], L_B, v_c2g, L_B, width=0.15, clear=0.15, max_vias=0,
                    allow_layers=(L_B,), margin=3.0, locked=True):
        print('AVISO criticos: falhou GND (C33.2 -> via C21/C22)')
    rt.add_track(n_gnd_b, L_B, 0.15, [
        p_c32_2, (40.73, 27.03), (40.90, 26.86), (41.68, 26.68),
        (41.78, 26.58), (41.78, 26.13), (42.65, 26.13),
        p_c41_2, (44.37, 25.83), (44.60, 25.60),
    ], locked=True)

    # Pré-fugas curtas em B.Cu para corredores planares limpos (folga >=0,24 mm entre pads B.Cu)
    for sig, pts_b in (
        ('ETH_RXD1',   [(42.35, 25.10), (42.35, 25.78), (35.00, 25.78)]),
        ('ETH_RXD0',   [(41.05, 26.20), (38.54, 26.20), (38.54, 27.30), (38.24, 27.60), (38.24, 29.05)]),
        ('ETH_CRS_DV', [(41.32, 27.80), (38.56, 27.80), (38.56, 29.35), (38.97, 29.76), (38.97, 31.10)]),
        ('ETH_MDC',    [(44.18, 30.40)]),
        ('ETH_TXD0',   [(47.02, 31.00)]),
    ):
        vp, lb, net = u4_vias[sig]
        rt.add_track(net, L_B, 0.15, [vp] + pts_b, locked=True)
        u4_vias[sig] = (pts_b[-1], L_B, net)

    # RMII planar (RXD1/RXD0/CRS_DV/MDC/MDIO primeiro com margem curta, depois TX_EN/TXD0/TXD1)
    for sig in ('ETH_RXD1', 'ETH_RXD0', 'ETH_CRS_DV', 'ETH_MDC', 'ETH_MDIO', 'ETH_TX_EN', 'ETH_TXD0', 'ETH_TXD1'):
        sp, sl, net = u4_vias[sig]
        s1, l1, _ = u3_vias[sig]
        ok = False
        for cams, mv, cl_r, mrg, mn in (
            ((L_B,),      0, 0.20, 12.0, 200000),
            ((L_B,),      0, 0.18, 12.0, 200000),
            ((L_B,),      0, 0.16, 16.0, 300000),
            ((L_B,),      0, 0.18, 36.0, 600000),
            ((L_B,),      0, 0.16, 42.0, 900000),
            ((L_B, L_F),  6, 0.18, 48.0, 1800000),
            ((L_B, L_F),  6, 0.16, 48.0, 2200000),
        ):
            ok = rt.route(net, sp, sl, s1, l1, width=0.15, clear=cl_r, via_d=0.45, via_drill=0.20,
                          max_vias=mv, allow_layers=cams, margin=mrg, max_nodes=mn, locked=True)
            if ok:
                if mv > 0 or cl_r < 0.18:
                    print(f'  RMII {sig}: fallback cams={cams} mv={mv} clear={cl_r}')
                break
        if not ok:
            print(f'AVISO criticos: falhou {sig} (U4 -> U3)')

    p_u3_nrst, _, _ = pad_by_net(b, 'U3', 'NRST')
    s_nrst = (p_u3_nrst[0] - 0.85, p_u3_nrst[1])
    rt.add_track(n_nrst, L_F, 0.15, [p_u3_nrst, s_nrst], locked=True)
    if not rt.route(n_nrst, v_nrst, L_B, s_nrst, L_F, width=0.15, clear=0.16, via_d=0.45, via_drill=0.20,
                    max_vias=4, allow_layers=(L_B, L_F), margin=20.0, max_nodes=200000, locked=True):
        print('AVISO criticos: falhou NRST (U4 -> U3)')

    rt_exact = Router(b, exact_tracks=True)

    # Isolado RS485: T485 + RS485_A no interior de B.Cu; GNDISO_485 pela borda (norte/este/sul) com ponte F.Cu para FB6.1; VISO_485 a oeste
    p_u7_14, _, n_giso = pad_info(b, 'U7', 14)
    p_u7_11, _, _ = pad_info(b, 'U7', 11)
    p_c82_2, _, _ = pad_info(b, 'C82', 2)
    p_c83_2, _, _ = pad_info(b, 'C83', 2)
    p_fb6_1, _, _ = pad_info(b, 'FB6', 1)
    v_giso = achar_via_livre(rt_exact, b, n_giso, 61.10, 34.40, (60.5, 61.8), (33.8, 35.1))
    assert v_giso is not None, 'Sem via livre GNDISO_485 para U7.14'
    rt_exact.add_via(n_giso, v_giso[0], v_giso[1], d=0.45, furo=0.20, locked=True)
    assert rt_exact.route(n_giso, p_u7_14, L_F, v_giso, L_F, width=0.16, clear=0.26, max_vias=0,
                          allow_layers=(L_F,), margin=6.0, locked=True), 'Falhou GNDISO_485 (U7.14 -> v_giso)'

    p_jp3_1, _, n_t485 = pad_info(b, 'JP3', 1)
    p_r45_2, _, _ = pad_info(b, 'R45', 2)
    assert rt_exact.route(n_t485, p_jp3_1, L_B, p_r45_2, L_B, width=0.15, clear=0.28,
                          via_d=0.45, via_drill=0.20, max_vias=2, allow_layers=(L_B, L_F),
                          margin=10.0, locked=True), 'Falhou T485 (JP3.1 -> R45.2)'
    assert rt_exact.route(n_a, v_a18, L_B, v_a13, L_B, width=0.22, clear=0.28, max_vias=0,
                          allow_layers=(L_B,), margin=10.0, locked=True), 'Falhou RS485_A (v_a18 -> v_a13)'

    # Borda exterior GNDISO_485 em B.Cu (C83.2 -> FB6.1 -> este de FB6.2 -> C82.2; v_a18 fica dentro do arco!)
    rt_exact.add_track(n_giso, L_B, 0.16, [
        p_c83_2, (p_c83_2[0], 25.75), (p_fb6_1[0], 25.75), p_fb6_1
    ], locked=True)
    rt_exact.add_track(n_giso, L_B, 0.16, [
        (p_fb6_1[0], 25.75), (68.80, 25.75), (68.80, p_c82_2[1]), p_c82_2
    ], locked=True)
    assert rt_exact.route(n_giso, v_giso, L_B, p_c82_2, L_B, width=0.16, clear=0.16, max_vias=0,
                          allow_layers=(L_B,), margin=8.0, locked=True), 'Falhou GNDISO_485 (v_giso -> C82.2)'
    assert rt_exact.route(n_giso, p_u7_11, L_F, p_c82_2, L_B, width=0.16, clear=0.16, via_d=0.45, via_drill=0.20,
                          max_vias=2, allow_layers=(L_F, L_B), margin=10.0, locked=True), 'Falhou GNDISO_485 (U7.11 -> C82.2)'

    p_u7_12, _, n_v485 = pad_info(b, 'U7', 12)
    p_u7_19, _, _ = pad_info(b, 'U7', 19)
    p_c82_1, _, _ = pad_info(b, 'C82', 1)
    p_c84_1, _, _ = pad_info(b, 'C84', 1)
    p_c85_1, _, _ = pad_info(b, 'C85', 1)
    p_c83_1, _, _ = pad_info(b, 'C83', 1)
    for tag_v, pa, la, pb, lb, mv in (
        ('C82.1->C84.1', p_c82_1, L_B, p_c84_1, L_B, 0),
        ('C84.1->C85.1', p_c84_1, L_B, p_c85_1, L_B, 0),
        ('C85.1->C83.1', p_c85_1, L_B, p_c83_1, L_B, 0),
        ('U7.12->C82.1', p_u7_12, L_F, p_c82_1, L_B, 2),
        ('U7.19->C83.1', p_u7_19, L_F, p_c83_1, L_B, 2),
    ):
        assert rt_exact.route(n_v485, pa, la, pb, lb, width=0.16, clear=0.16, via_d=0.45, via_drill=0.20,
                              max_vias=mv, allow_layers=(L_B, L_F) if mv else (L_B,),
                              margin=10.0, locked=True), f'Falhou VISO_485 ({tag_v})'

    p_c50, _, n_ch = pad_info(b, 'C50', 1)
    p_r38, _, _ = pad_info(b, 'R38', 1)
    j3_sh = min(loc(p.GetPosition()) for p in b.FindFootprintByReference('J3').Pads() if p.GetNumber() == 'SH')
    assert rt_exact.route(n_ch, p_c50, L_B, p_r38, L_B, width=0.25, clear=0.20, max_vias=0,
                          allow_layers=(L_B,), margin=10.0, locked=True), 'Falhou CHASSIS (C50 -> R38)'
    assert rt_exact.route(n_ch, p_c50, L_B, j3_sh, L_B, width=0.25, clear=0.20, max_vias=0,
                          allow_layers=(L_B,), margin=14.0, locked=True), 'Falhou CHASSIS (C50 -> J3.SH)'

    # Proteger HV (0,70 mm) e P5V antes das ligações de alimentação/bolso/MP/NRST
    from router import P as _P
    def _zona_tem(camada, rede, x, y):
        pt = _P(x, y)
        for z in b.Zones():
            if not z.GetIsRuleArea() and z.GetLayer() == camada and z.GetNetname() == rede:
                polys = z.GetFilledPolysList(camada) if hasattr(z, 'GetFilledPolysList') else z.FilledPolysList()
                if polys.Contains(pt):
                    return True
        return False

    smd_boxes_ex = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                bb = p.GetBoundingBox()
                smd_boxes_ex.append((
                    pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY,
                    pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY,
                    p.GetNetCode(),
                ))

    def _via_zona(net, lay_z, cx, cy, xr, yr, cl=0.16):
        nc_ = net.GetNetCode()
        nm_ = net.GetNetname()
        r_hole = 0.20 / 2.0 + 0.27
        cands = []
        xv = xr[0]
        while xv <= xr[1] + 1e-6:
            yv = yr[0]
            while yv <= yr[1] + 1e-6:
                cands.append((math.hypot(xv - cx, yv - cy), round(xv, 2), round(yv, 2)))
                yv += 0.10
            xv += 0.10
        cands.sort()
        for _, vx, vy in cands:
            if not rt_exact.can_place_via(nc_, vx, vy, d=0.45, clear=cl, allow_smd=False):
                continue
            if any(pnc != nc_ and math.hypot(max(0.0, x0 - vx, vx - x1), max(0.0, y0 - vy, vy - y1)) < r_hole
                   for x0, y0, x1, y1, pnc in smd_boxes_ex):
                continue
            if _zona_tem(lay_z, nm_, vx, vy):
                return (vx, vy)
        return None

    # (A via GND do bolso Y2.4 e o C20.2 já ficaram ligados antes da RMII.)
    rt_exact.route(n_gnd, pad_info(b, 'Y1', 4)[0], L_F, pad_info(b, 'Y1', 2)[0], L_F, width=0.18, clear=0.16,
                   max_vias=0, allow_layers=(L_F,), margin=4.0, locked=True)

    def _fuga_curta(net, p0, cx, cy, xr, yr, lay_z, cl=0.18, w=0.15, margem=2.5):
        """Via no plano mais perto com caminho curto em F.Cu (margem pequena: nunca dá a volta ao CI)."""
        nc_ = net.GetNetCode()
        nm_ = net.GetNetname()
        cands = []
        for ix in range(int(round(xr[0] * 10)), int(round(xr[1] * 10)) + 1):
            for iy in range(int(round(yr[0] * 10)), int(round(yr[1] * 10)) + 1):
                vx, vy = ix / 10.0, iy / 10.0
                cands.append((math.hypot(vx - cx, vy - cy), vx, vy))
        for _, vx, vy in sorted(cands):
            if not rt_exact.can_place_via(nc_, vx, vy, d=0.45, clear=cl, allow_smd=False):
                continue
            if any(pnc != nc_ and math.hypot(max(0.0, x0 - vx, vx - x1), max(0.0, y0 - vy, vy - y1)) < 0.37
                   for x0, y0, x1, y1, pnc in smd_boxes_ex):
                continue
            if not _zona_tem(lay_z, nm_, vx, vy):
                continue
            if rt_exact.route(net, p0, L_F, (vx, vy), L_F, width=w, clear=cl, max_vias=0,
                              allow_layers=(L_F,), margin=margem, max_nodes=15000, locked=True):
                rt_exact.add_via(net, vx, vy, d=0.45, furo=0.20, locked=True)
                return (vx, vy)
        return None

    # U3.39 (VDD): a saída para dentro do U3 fica entre as pistas RMII; com margem larga o A* dava a
    # volta por fora da fila de pinos (y = 25,6) e fechava os pinos U3.44 a U3.51.
    p_u3_39 = pad_info(b, 'U3', 39)[0]
    s_u3_39 = (p_u3_39[0], p_u3_39[1] + 1.15)
    stub_39 = []
    rt_exact.add_track(n_3v3, L_F, 0.15, [p_u3_39, s_u3_39], locked=True, out_objs=stub_39)
    v_u3_39 = _fuga_curta(n_3v3, s_u3_39, 38.75, 29.00, (36.0, 41.0), (27.6, 32.0), pcbnew.In2_Cu)
    if v_u3_39 is None:
        # Sem lugar para via entre as pistas RMII: via a norte do pino, no canal U1/U3 (y ~ 25,2), onde a
        # ilha +5V de In2 já não chega (acaba em y = 24,6) e o plano +3V3 a apanha.
        rt_exact.delete_objs(stub_39)
        v_u3_39 = _fuga_curta(n_3v3, p_u3_39, 38.75, 25.20, (38.2, 39.3), (24.9, 25.5), pcbnew.In2_Cu,
                              cl=0.15, margem=1.5)
    assert v_u3_39 is not None, 'Sem fuga +3V3 para U3.39'

    # Proteger HV (0,70 mm) fora da área lm5177 antes de +5V, MP e NRST
    from router import STEP as _STEP
    regra_lm = np.zeros((NY, NX), dtype=bool)
    regra_lm[int(12.8 / _STEP):int(25.8 / _STEP) + 1, int(13.5 / _STEP):int(39.5 / _STEP) + 1] = True
    hv_nets = {'VIN', '/VIN_RAW', '/VIN_F', '/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA'}
    hv_ncs = [n.GetNetCode() for n in b.GetNetsByName().values() if n.GetNetname() in hv_nets]
    for li_h in (L_F, L_B):
        m_hv = np.isin(rt_exact.grid[li_h], hv_ncs) & (~regra_lm)
        if np.any(m_hv):
            dil_hv = rt_exact._dilate2d(m_hv, 7, circular=False) & (~regra_lm)
            rt_exact.grid[li_h][dil_hv & (rt_exact.grid[li_h] == -1)] = -2

    # Alimentação +5V: ligar U1.20/C12.1 à ilha +5V norte e unir a ilha +5V norte à ilha +5V sul
    n_5v = b.FindNet('+5V')
    p_c12_1 = pad_info(b, 'C12', 1)[0]
    # Janela curta (C12.1 fica a 2,5 mm): com margem larga o A* dava a volta ao andar de potência
    # pelo oeste (~60 mm) e fechava a saída dos pinos de cima do U3. Dentro da área lm5177 a P5V
    # pode ficar a 0,15 mm (regra "P5V junto ao LM5177" em pcb.py).
    if not rt_exact.route(n_5v, (31.30, 17.65), L_F, p_c12_1, L_B, width=0.20, clear=0.15,
                          via_d=0.45, via_drill=0.20, max_vias=1, allow_layers=(L_F, L_B),
                          margin=3.0, max_nodes=60000, locked=True):
        nc5 = n_5v.GetNetCode()
        cands = []
        for ix in range(316, 345):
            for iy in range(170, 184):
                vx, vy = ix / 10.0, iy / 10.0
                if not rt_exact.can_place_via(nc5, vx, vy, d=0.45, clear=0.15, allow_smd=True):
                    continue
                if any(pnc != nc5 and math.hypot(max(0.0, x0 - vx, vx - x1), max(0.0, y0 - vy, vy - y1)) < 0.40
                       for x0, y0, x1, y1, pnc in smd_boxes_ex):
                    continue
                cands.append((math.hypot(vx - 32.4, vy - 17.6), vx, vy))
        feito_5v = False
        for _, vx, vy in sorted(cands):
            objs = []
            if not rt_exact.route(n_5v, (31.30, 17.65), L_F, (vx, vy), L_F, width=0.20, clear=0.15,
                                  max_vias=0, allow_layers=(L_F,), margin=3.0, max_nodes=20000,
                                  locked=True, out_objs=objs):
                continue
            if rt_exact.route(n_5v, (vx, vy), L_B, p_c12_1, L_B, width=0.20, clear=0.15,
                              max_vias=0, allow_layers=(L_B,), margin=3.0, max_nodes=20000,
                              locked=True, out_objs=objs):
                rt_exact.add_via(n_5v, vx, vy, d=0.45, furo=0.20, locked=True)
                feito_5v = True
                break
            rt_exact.delete_objs(objs)
        assert feito_5v, 'Falhou +5V (U1.20 -> C12.1)'
    v_5vn1 = _via_zona(n_5v, pcbnew.In2_Cu, 37.0, 11.5, (35.8, 41.5), (9.5, 14.5), cl=0.24)
    v_5vn2 = _via_zona(n_5v, pcbnew.In2_Cu, 40.0, 19.0, (36.0, 42.0), (17.5, 22.5), cl=0.24)
    v_5vs1 = _via_zona(n_5v, pcbnew.In2_Cu, 47.7, 48.5, (45.0, 51.0), (47.0, 51.0), cl=0.24)
    assert v_5vn1 and v_5vn2 and v_5vs1, f'Sem vias +5V ({v_5vn1}, {v_5vn2}, {v_5vs1})'
    for vx, vy in (v_5vn1, v_5vn2, v_5vs1):
        rt_exact.add_via(n_5v, vx, vy, d=0.45, furo=0.20, locked=True)
    assert rt_exact.route(n_5v, pad_info(b, 'C14', 1)[0], L_F, v_5vn1, L_F, width=0.40, clear=0.24,
                          max_vias=0, allow_layers=(L_F,), margin=8.0, locked=True), 'Falhou +5V (C14 -> norte)'
    assert rt_exact.route(n_5v, pad_info(b, 'C13', 1)[0], L_B, v_5vn1, L_B, width=0.35, clear=0.24,
                          max_vias=0, allow_layers=(L_B,), margin=8.0, locked=True), 'Falhou +5V (C13 -> norte)'
    assert rt_exact.route(n_5v, pad_info(b, 'C15', 1)[0], L_B, v_5vn2, L_B, width=0.30, clear=0.24,
                          max_vias=0, allow_layers=(L_B,), margin=8.0, locked=True), 'Falhou +5V (C15 -> norte)'
    assert rt_exact.route(n_5v, p_c12_1, L_B, v_5vn2, L_B, width=0.25, clear=0.24,
                          max_vias=0, allow_layers=(L_B,), margin=10.0, locked=True), 'Falhou +5V (C12 -> norte)'
    assert rt_exact.route(n_5v, v_5vn2, L_F, v_5vs1, L_F, width=0.25, clear=0.24,
                          via_d=0.45, via_drill=0.20, max_vias=4, allow_layers=(L_F, L_B),
                          margin=40.0, max_nodes=250000, w_h=1.4, locked=True), 'Falhou +5V (norte -> sul)'

    # Unir pares de patilhas mecânicas MP dos conectores SMD (evita unconnected_items)
    for jref in ('J1', 'J4', 'J5', 'J6', 'J7', 'J8', 'J9', 'J11'):
        fp_j = b.FindFootprintByReference(jref)
        if not fp_j:
            continue
        mps = [p for p in fp_j.Pads() if p.GetNumber() == 'MP']
        if len(mps) >= 2 and mps[0].GetNetCode() == mps[1].GetNetCode() and mps[0].GetNetCode() > 0:
            rt_exact.route(mps[0].GetNet(), loc(mps[0].GetPosition()), L_F,
                           loc(mps[1].GetPosition()), L_F, width=0.22, clear=0.22,
                           via_d=0.45, via_drill=0.20, max_vias=2, allow_layers=(L_F, L_B),
                           margin=12.0, locked=True)

    # Evitar que NRST atravesse o fosso CHASSIS (In1/In2) ou corra ao longo da fenda +5V em B.Cu
    rt_exact.grid[L_F, :185, 492:][rt_exact.grid[L_F, :185, 492:] == -1] = -2
    rt_exact.grid[L_B, :185, 492:][rt_exact.grid[L_B, :185, 492:] == -1] = -2
    rt_exact.grid[L_B, 15:260, 421:430][rt_exact.grid[L_B, 15:260, 421:430] == -1] = -2
    rt_exact.grid[L_B, 15:260, 351:360][rt_exact.grid[L_B, 15:260, 351:360] == -1] = -2

    # NRST (J2 -> v_nrst): o F.Cu está tapado pelo L2 e o B.Cu pela +5V (y = 21,7), por isso desce por
    # In2 (referência em In1). Só F.Cu + B.Cu dava uma volta de ~80 mm pelo oeste do andar de potência.
    p_j2_nrst, lj_nrst, net_nrst = pad_by_net(b, 'J2', 'NRST')
    for cl_swd in (0.22, 0.20, 0.18):
        if rt_exact.route(net_nrst, p_j2_nrst, lj_nrst, v_nrst, L_B, width=0.15, clear=cl_swd,
                          via_d=0.45, via_drill=0.20, max_vias=4, allow_layers=(L_F, L_B, L_IN2),
                          margin=12.0, max_nodes=250000, w_h=1.3, in2_extra=1.0, locked=True):
            break
    else:
        print('AVISO criticos: falhou NRST (J2 -> v_nrst)')

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('ok: sinais críticos encaminhados')


if __name__ == '__main__':
    main()
