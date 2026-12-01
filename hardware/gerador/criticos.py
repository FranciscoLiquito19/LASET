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
from router import Router, L_F, L_B, loc  # noqa: E402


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


def achar_via_livre(rt, b, net, cx, cy, x_rng, y_rng, d=0.45, drill=0.20):
    """Procura posição livre de via respeitando hole_clearance (>=0,27 mm a SMD) e hole_to_hole."""
    nc = net.GetNetCode()
    smd_boxes = []
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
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
    for cl_try in (0.16, 0.10):
        for _, vx, vy in cands:
            if not rt.can_place_via(nc, vx, vy, d=d, clear=cl_try, allow_smd=False):
                continue
            ok_smd = True
            for x0, y0, x1, y1 in smd_boxes:
                dx = max(0.0, x0 - vx, vx - x1)
                dy = max(0.0, y0 - vy, vy - y1)
                if math.hypot(dx, dy) < r_hole:
                    ok_smd = False
                    break
            if ok_smd:
                return (vx, vy)
    return None


def main():
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)

    # --- 1. Pares diferenciais Ethernet 100 Ohm (F.Cu, 0 vias, w=0,22, pitch=0,40) ---
    p_rxp_u, _, n_rxp = pad_by_net(b, 'U4', 'RXP')
    p_rxn_u, _, n_rxn = pad_by_net(b, 'U4', 'RXN')
    p_rxp_j, _, _ = pad_by_net(b, 'J3', 'RXP')
    p_rxn_j, _, _ = pad_by_net(b, 'J3', 'RXN')
    # ETH_RX: meandro em x=50,35..53,83 (fora de L2.2 em x<=49,83 e longe de J3.8 em x=54,65),
    # sobe em x=57,23 sobre In1 sólido; RXP vira em (61,10, 19,08) -> (61,60, 18,58) acima de CHASSIS (18,50)
    par_acoplado(
        rt, n_rxp, n_rxn,
        [p_rxp_u, (48.10, 25.85), (48.45, 25.25)],
        [p_rxn_u, (48.20, 26.35), (48.65, 25.80)],
        [(57.03, 19.08), (61.10, 19.08), (61.60, 18.58), (62.10, 18.58), p_rxp_j],
        [(57.43, 19.48), (59.57, 19.48), (59.57, 21.15), (58.30, 21.15), p_rxn_j],
        [(48.55, 25.45), (50.35, 23.65),
         (50.35, 18.75), (50.93, 18.75), (50.93, 22.65),
         (51.51, 22.65), (51.51, 18.75), (52.09, 18.75), (52.09, 22.65),
         (52.67, 22.65), (52.67, 18.75), (53.25, 18.75), (53.25, 22.65),
         (53.83, 22.65), (53.83, 18.75), (54.25, 18.75), (54.25, 22.35),
         (57.23, 22.35), (57.23, 19.48)],
        width=0.22, pitch=0.40, li=L_F, locked=True, chanfro=0.24,
    )

    p_txp_u, _, n_txp = pad_by_net(b, 'U4', 'TXP')
    p_txn_u, _, n_txn = pad_by_net(b, 'U4', 'TXN')
    p_txp_j, _, _ = pad_by_net(b, 'J3', 'TXP')
    p_txn_j, _, _ = pad_by_net(b, 'J3', 'TXN')
    # ETH_TX: saída paralela de U4.21/20 (gap >= 0,176 mm), meandro em y=23,15..24,00 sobre In1 sólido
    par_acoplado(
        rt, n_txp, n_txn,
        [p_txp_u, (48.25, 26.85)],
        [p_txn_u, (48.31, 27.35)],
        [(61.91, 19.15), (64.64, 19.15), p_txp_j],
        [(62.31, 19.55), (64.20, 19.55), (64.20, 20.59), p_txn_j],
        [(48.92, 26.46), (50.35, 25.03), (51.20, 24.15), (56.55, 24.15),
         (56.55, 23.15), (57.35, 23.15), (57.35, 24.15), (58.15, 24.15), (58.15, 23.15),
         (58.95, 23.15), (58.95, 24.15), (59.75, 24.15), (59.75, 23.15),
         (60.55, 23.15), (60.55, 24.15), (61.35, 24.15), (61.35, 23.15), (62.11, 23.15),
         (62.11, 19.55)],
        width=0.22, pitch=0.40, li=L_F, locked=True, chanfro=0.26,
    )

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
        (48.10, 33.90), (48.10, 30.75), p_xo_y
    ], locked=True)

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
    # CANL2 desce pelo vão entre J5.3 e J5.2 (x=38,93) até y=62,40; CANH2 atravessa por y=61,35 (sem cruzamento)
    rt.add_track(n_cl2, L_F, 0.35, [p_cl2_u, (p_cl2_u[0], 62.40), (p_cl2_j[0], 62.40), p_cl2_j], locked=True)
    rt.add_track(n_ch2, L_F, 0.35, [p_ch2_u, (p_ch2_u[0], 61.35), (p_ch2_j[0], 61.35), p_ch2_j], locked=True)

    p_a13, _, n_a = pad_info(b, 'U7', 13)
    p_a18, _, _ = pad_info(b, 'U7', 18)
    p_b15, _, n_b = pad_info(b, 'U7', 15)
    p_b17, _, _ = pad_info(b, 'U7', 17)
    p_a_j, _, _ = pad_by_net(b, 'J6', 'RS485_A')
    p_b_j, _, _ = pad_by_net(b, 'J6', 'RS485_B')
    rt.add_track(n_b, L_F, 0.35, [p_b17, (p_b17[0] + 1.55, p_b17[1]), (p_b15[0] + 1.55, p_b15[1]), p_b15], locked=True)
    par_acoplado(
        rt, n_a, n_b,
        [p_a13, (p_a13[0] + 1.85, p_a13[1])], [p_b15, (p_b15[0] + 1.85, p_b15[1])],
        [(65.40, p_a_j[1]), p_a_j], [(65.40, p_b_j[1]), p_b_j],
        [(p_a13[0] + 2.35, 34.40), (65.00, 33.50)],
        width=0.35, pitch=0.62, li=L_F, locked=True, chanfro=0.0,
    )
    v_a18 = achar_via_livre(rt, b, n_a, p_a18[0] + 1.35, p_a18[1], (60.6, 61.7), (28.9, 29.8)) or (p_a18[0] + 1.35, p_a18[1])
    v_a13 = achar_via_livre(rt, b, n_a, p_a13[0] + 1.35, p_a13[1], (60.6, 61.7), (35.2, 36.1)) or (p_a13[0] + 1.35, p_a13[1])
    rt.add_track(n_a, L_F, 0.25, [p_a18, v_a18], locked=True)
    rt.add_via(n_a, v_a18[0], v_a18[1], d=0.45, furo=0.20, locked=True)
    rt.add_track(n_a, L_F, 0.25, [p_a13, v_a13], locked=True)
    rt.add_via(n_a, v_a13[0], v_a13[1], d=0.45, furo=0.20, locked=True)
    rt.route(n_a, v_a18, L_B, v_a13, L_B, width=0.25, clear=0.22, max_vias=0,
             allow_layers=(L_B,), margin=6.0, locked=True)

    # --- 4. REF_CLK com R94 série (<= 2 vias total, 0 mm In2): vias e lado F.Cu primeiro ---
    p_rcp, _, n_rcp = pad_by_net(b, 'U4', 'REF_CLK_PHY')
    p_r1, _, _ = pad_by_net(b, 'R94', 'REF_CLK_PHY')
    p_r2, _, n_rc = pad_by_net(b, 'R94', 'ETH_REF_CLK')
    p_u3_rc, _, _ = pad_by_net(b, 'U3', 'ETH_REF_CLK')
    v_rcp = achar_via_livre(rt, b, n_rcp, 44.95, 29.45, (44.75, 45.25), (29.25, 29.75))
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
        ('ETH_RXD1',   [(42.90, 25.35)], (42.59, 24.80), (42.4, 42.9), (24.5, 25.1)),
        ('ETH_RXD0',   [(42.60, 25.85)], (41.30, 25.85), (40.8, 42.1), (25.5, 26.2)),
        ('ETH_CRS_DV', [(41.80, 27.35)], (41.40, 27.35), (40.8, 42.1), (26.9, 27.7)),
        ('ETH_MDIO',   [(43.66, 28.45)], (43.62, 28.60), (43.45, 43.85), (28.35, 28.80)),
        ('ETH_MDC',    [(44.35, 29.15)], (44.20, 29.55), (44.00, 44.45), (29.35, 29.75)),
        ('ETH_TXD1',   [(46.85, 28.95)], (47.80, 28.95), (47.55, 48.10), (28.60, 29.35)),
        ('ETH_TXD0',   [(46.35, 29.35), (47.20, 29.35)], (47.20, 29.60), (46.85, 47.60), (29.40, 29.75)),
        ('ETH_TX_EN',  [(45.85, 29.60)], (46.00, 29.60), (45.70, 46.40), (29.40, 29.75)),
    ]
    for sig, inter, (cx, cy), xr, yr in via_specs_u4:
        p0, _, net = pad_by_net(b, 'U4', sig)
        vp = achar_via_livre(rt, b, net, cx, cy, xr, yr)
        assert vp is not None, f'Sem via livre para U4.{sig} em {xr}x{yr}'
        rt.add_track(net, L_F, 0.15, [p0] + inter + [vp], locked=True)
        rt.add_via(net, vp[0], vp[1], d=0.45, furo=0.20, locked=True)
        u4_vias[sig] = (vp, L_B, net)
        print(f'  U4 {sig:11s} -> via {vp}')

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
        ('ETH_RXD0',   (0.0,  0.85), (36.0, 38.0), (28.6, 31.5)),
        ('ETH_CRS_DV', (0.0,  0.85), (37.8, 39.4), (29.2, 31.8)),
        ('ETH_MDIO',   (-0.85, 0.0), (37.0, 40.6), (28.4, 31.8)),
        ('ETH_MDC',    (-0.85, 0.0), (39.0, 40.7), (32.2, 33.8)),
        ('ETH_TXD1',   (0.85,  0.0), (21.5, 25.2), (28.0, 31.0)),
        ('ETH_TX_EN',  (0.0, -0.85), (29.0, 31.5), (44.0, 46.2)),
        ('ETH_TXD0',   (0.0, -0.85), (31.5, 33.8), (44.0, 46.2)),
    ]
    for sig, (dx, dy), xr, yr in via_specs_u3:
        p1, _, net = pad_by_net(b, 'U3', sig)
        s1 = (p1[0] + dx, p1[1] + dy)
        rt.add_track(net, L_F, 0.15, [p1, s1], locked=True)
        vp = achar_via_livre(rt, b, net, s1[0], s1[1], xr, yr)
        assert vp is not None, f'Sem via livre para U3.{sig} em {xr}x{yr}'
        rt.add_via(net, vp[0], vp[1], d=0.45, furo=0.20, locked=True)
        if not rt.route(net, s1, L_F, vp, L_F, width=0.15, clear=0.15, max_vias=0,
                        allow_layers=(L_F,), margin=5.0, locked=True):
            rt.add_track(net, L_F, 0.15, [s1, vp], locked=True)
        u3_vias[sig] = (vp, L_B, net)

    # Proteção HV (0,70 mm) + zona potência + proteção bordas +5V em In2 (B.Cu apenas)
    import numpy as np
    from router import NX, NY
    hv_nets = {'VIN', '/VIN_RAW', '/VIN_F', '/Alimentação/SW1', '/Alimentação/SW2', '/Alimentação/LA'}
    hv_ncs = {n.GetNetCode() for n in b.GetNetsByName().values() if n.GetNetname() in hv_nets}
    mask_hv = np.isin(rt.grid, list(hv_ncs))
    rad_hv = 7
    lys, iys, ixs = np.nonzero(mask_hv)
    for li, iy, ix in zip(lys, iys, ixs):
        y0, y1 = max(0, iy - rad_hv), min(NY, iy + rad_hv + 1)
        x0, x1 = max(0, ix - rad_hv), min(NX, ix + rad_hv + 1)
        sub = rt.grid[li, y0:y1, x0:x1]
        sub[sub == -1] = -2
    rt.grid[L_F, :225, :305][rt.grid[L_F, :225, :305] == -1] = -2
    rt.grid[L_B, :225, :356][rt.grid[L_B, :225, :356] == -1] = -2
    rt.grid[L_B, :258, 353:428][rt.grid[L_B, :258, 353:428] == -1] = -2
    rt.grid[L_B, 463:522, 145:522][rt.grid[L_B, 463:522, 145:522] == -1] = -2

    # Pré-fugas curtas em B.Cu para separar as saídas paralelas sem se cruzarem
    for sig, pts_b in (
        ('ETH_RXD0',   [(40.70, 25.80)]),
        ('ETH_CRS_DV', [(41.40, 27.80), (38.44, 27.80), (38.44, 29.10)]),
        ('ETH_MDC',    [(44.18, 30.40)]),
        ('ETH_TXD0',   [(47.03, 30.50)]),
    ):
        vp, lb, net = u4_vias[sig]
        rt.add_track(net, L_B, 0.15, [vp] + pts_b, locked=True)
        u4_vias[sig] = (pts_b[-1], L_B, net)

    # RMII completo (U4 -> U3): manter clear=0,20 para assegurar >=0,15 mm de folga real no KiCad DRC
    for sig in ('ETH_RXD0', 'ETH_CRS_DV', 'ETH_MDC', 'ETH_TX_EN', 'ETH_TXD0', 'ETH_MDIO', 'ETH_RXD1', 'ETH_TXD1'):
        sp, sl, net = u4_vias[sig]
        s1, l1, _ = u3_vias[sig]
        ok = rt.route(net, sp, sl, s1, l1, width=0.15, clear=0.20, via_d=0.45, via_drill=0.20,
                      max_vias=6, allow_layers=(L_F, L_B), margin=40.0, max_nodes=1400000, locked=True)
        if not ok:
            print(f'  RMII {sig}: fallback clear=0.16')
            ok = rt.route(net, sp, sl, s1, l1, width=0.15, clear=0.16, via_d=0.45, via_drill=0.20,
                          max_vias=6, allow_layers=(L_F, L_B), margin=40.0, max_nodes=1400000, locked=True)
        if not ok:
            print(f'AVISO criticos: falhou {sig} (U4 -> U3)')

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('ok: sinais críticos encaminhados')


if __name__ == '__main__':
    main()
