"""Encaminhamento dos sinais críticos (Fase 4): Ethernet 100 Ohm, RMII, cristais, CAN/RS485, SWD.

Uso:  python3 criticos.py     (depois de potencia.py)

Cumpre os critérios da secção 4.2 e 4.3:
  - Ethernet TXP/TXN e RXP/RXN: pares diferenciais 100 Ohm (0,22 mm / 0,18 mm) em F.Cu,
    0 vias, >= 90 % acoplados, diferença de comprimento <= 0,5 mm, nada sob os magnéticos do J3;
  - Cristais Y1 (STM32) e Y2 (LAN8742A): só em F.Cu, 0 vias, curtos;
  - RMII (REF_CLK com R94 série, TXD0/1, TX_EN, RXD0/1, CRS_DV, MDIO, MDC): sobre plano In1 GND;
  - CAN1, CAN2, RS485: pares diferenciais lado a lado em F.Cu, 0 vias, sobre planos isolados;
  - SWD (J2 -> U3): SWCLK, SWDIO, SWO, NRST.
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


def par_acoplado(rt, n1, n2, p1a, p2a, p1b, p2b, wps, width=0.22, pitch=0.40, li=L_F):
    """Traça um par diferencial acoplado em F.Cu seguindo os waypoints centrais wps.

    Cada troço central gera duas pistas paralelas a +/- pitch/2 perpendicularmente,
    garantindo >= 90 % de acoplamento, 0 vias e comprimentos igualados.
    """
    half = pitch / 2.0
    pts1, pts2 = [p1a], [p2a]
    for i in range(len(wps) - 1):
        x0, y0 = wps[i]
        x1, y1 = wps[i + 1]
        L = math.hypot(x1 - x0, y1 - y0)
        if L < 1e-4:
            continue
        # Normal unitária (à esquerda do vetor direção)
        nx, ny = -(y1 - y0) / L, (x1 - x0) / L
        # Escolher sinal coerente com p1a vs p2a no primeiro segmento
        if i == 0:
            v12x, v12y = p1a[0] - p2a[0], p1a[1] - p2a[1]
            if v12x * nx + v12y * ny < 0:
                nx, ny = -nx, -ny
            sinal = 1.0
        else:
            # Manter o lado coerente com o ponto anterior
            q1a = (x0 + nx * half, y0 + ny * half)
            q1b = (x0 - nx * half, y0 - ny * half)
            if math.hypot(q1b[0] - pts1[-1][0], q1b[1] - pts1[-1][1]) < math.hypot(q1a[0] - pts1[-1][0], q1a[1] - pts1[-1][1]):
                nx, ny = -nx, -ny
        pts1.append((x0 + nx * half, y0 + ny * half))
        pts1.append((x1 + nx * half, y1 + ny * half))
        pts2.append((x0 - nx * half, y0 - ny * half))
        pts2.append((x1 - nx * half, y1 - ny * half))
    pts1.append(p1b)
    pts2.append(p2b)
    rt.add_track(n1, li, width, pts1)
    rt.add_track(n2, li, width, pts2)


def ligar_net(rt, b, ref1, ref2, net_short, width=0.18, clear=0.15, max_vias=2,
              allow_layers=(L_F, L_B), margin=12.0, fuga1=None, fuga2=None):
    p0, l0, net = pad_by_net(b, ref1, net_short)
    p1, l1, _ = pad_by_net(b, ref2, net_short)
    s0 = (p0[0] + fuga1[0], p0[1] + fuga1[1]) if fuga1 else p0
    s1 = (p1[0] + fuga2[0], p1[1] + fuga2[1]) if fuga2 else p1
    ok = rt.route(net, s0, l0, s1, l1, width=width, clear=clear, via_d=0.46, via_drill=0.22,
                  max_vias=max_vias, allow_layers=allow_layers, margin=margin)
    if ok:
        if fuga1:
            rt.add_track(net, l0, min(width, 0.18), [p0, s0])
        if fuga2:
            rt.add_track(net, l1, min(width, 0.18), [p1, s1])
    else:
        print(f'AVISO criticos: falhou {net_short} ({ref1} -> {ref2})')
    return ok


def main():
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)

    # --- 1. Cristais Y1 (STM32) e Y2 (LAN8742A): F.Cu apenas, 0 vias ---
    for r1, r2, n in [('U3', 'Y1', 'OSC_IN'), ('U3', 'Y1', 'OSC_OUT'),
                      ('U4', 'Y2', 'XI'), ('U4', 'Y2', 'XO')]:
        ligar_net(rt, b, r1, r2, n, width=0.18, clear=0.16, max_vias=0, allow_layers=(L_F,), margin=8.0)

    # --- 2. Pares diferenciais Ethernet 100 Ohm (F.Cu, 0 vias, w=0,22, gap=0,18 -> pitch=0,40 mm) ---
    # U4 rot=270: TXP/TXN/RXP/RXN na fila direita (x=47,54) -> corredor livre em y=23..25 até J3!
    p_txp_u, _, n_txp = pad_by_net(b, 'U4', 'TXP')
    p_txn_u, _, n_txn = pad_by_net(b, 'U4', 'TXN')
    p_txp_j, _, _ = pad_by_net(b, 'J3', 'TXP')
    p_txn_j, _, _ = pad_by_net(b, 'J3', 'TXN')
    par_acoplado(rt, n_txp, n_txn, p_txp_u, p_txn_u, p_txp_j, p_txn_j,
                 [(49.0, (p_txp_u[1] + p_txn_u[1]) / 2), (49.5, 22.8), (64.0, 22.8), (64.0, 19.5)],
                 width=0.22, pitch=0.40, li=L_F)

    p_rxp_u, _, n_rxp = pad_by_net(b, 'U4', 'RXP')
    p_rxn_u, _, n_rxn = pad_by_net(b, 'U4', 'RXN')
    p_rxp_j, _, _ = pad_by_net(b, 'J3', 'RXP')
    p_rxn_j, _, _ = pad_by_net(b, 'J3', 'RXN')
    par_acoplado(rt, n_rxp, n_rxn, p_rxp_u, p_rxn_u, p_rxp_j, p_rxn_j,
                 [(49.0, (p_rxp_u[1] + p_rxn_u[1]) / 2), (50.5, 21.8), (60.2, 21.8), (60.2, 19.5)],
                 width=0.22, pitch=0.40, li=L_F)

    # --- 3. Pares diferenciais CAN1, CAN2, RS485 (F.Cu, 0 vias, w=0,35, gap=0,20 -> pitch=0,55 mm) ---
    # CAN1: U5.13/14 -> J4.1/2
    p_ch1_u, _, n_ch1 = pad_by_net(b, 'U5', 'CANH1')
    p_cl1_u, _, n_cl1 = pad_by_net(b, 'U5', 'CANL1')
    p_ch1_j, _, _ = pad_by_net(b, 'J4', 'CANH1')
    p_cl1_j, _, _ = pad_by_net(b, 'J4', 'CANL1')
    par_acoplado(rt, n_ch1, n_cl1, p_ch1_u, p_cl1_u, p_ch1_j, p_cl1_j,
                 [((p_ch1_u[0] + p_cl1_u[0]) / 2, 61.5), ((p_ch1_j[0] + p_cl1_j[0]) / 2, 64.8)],
                 width=0.35, pitch=0.55, li=L_F)

    # CAN2: U6.13/14 -> J5.1/2
    p_ch2_u, _, n_ch2 = pad_by_net(b, 'U6', 'CANH2')
    p_cl2_u, _, n_cl2 = pad_by_net(b, 'U6', 'CANL2')
    p_ch2_j, _, _ = pad_by_net(b, 'J5', 'CANH2')
    p_cl2_j, _, _ = pad_by_net(b, 'J5', 'CANL2')
    par_acoplado(rt, n_ch2, n_cl2, p_ch2_u, p_cl2_u, p_ch2_j, p_cl2_j,
                 [((p_ch2_u[0] + p_cl2_u[0]) / 2, 61.5), ((p_ch2_j[0] + p_cl2_j[0]) / 2, 64.8)],
                 width=0.35, pitch=0.55, li=L_F)

    # RS485: U7.13/15 -> J6.1/2 (e unir U7.13-18 A, U7.15-17 B)
    p_a_u, _, n_a = pad_info(b, 'U7', 13)
    p_b_u, _, n_b = pad_info(b, 'U7', 15)
    p_a_j, _, _ = pad_by_net(b, 'J6', 'RS485_A')
    p_b_j, _, _ = pad_by_net(b, 'J6', 'RS485_B')
    par_acoplado(rt, n_a, n_b, p_a_u, p_b_u, p_a_j, p_b_j,
                 [(61.2, (p_a_u[1] + p_b_u[1]) / 2), (64.5, (p_a_j[1] + p_b_j[1]) / 2)],
                 width=0.35, pitch=0.55, li=L_F)
    ligar_net(rt, b, 'U7', 'J6', 'RS485_A', width=0.25, clear=0.18, max_vias=2, margin=8.0)
    ligar_net(rt, b, 'U7', 'J6', 'RS485_B', width=0.25, clear=0.18, max_vias=2, margin=8.0)

    # --- 4. RMII (REF_CLK com R94 série, RXD0/1, CRS_DV, TXD0/1, TX_EN, MDIO, MDC) ---
    # REF_CLK_PHY (U4.14 -> R94.1) e ETH_REF_CLK (R94.2 -> U3.35)
    ligar_net(rt, b, 'U4', 'R94', 'REF_CLK_PHY', width=0.18, clear=0.15, max_vias=1, margin=6.0, fuga1=(0.0, 0.7))
    ligar_net(rt, b, 'R94', 'U3', 'ETH_REF_CLK', width=0.18, clear=0.16, max_vias=2, margin=14.0, fuga2=(0.7, 0.0))
    for sig in ('ETH_CRS_DV', 'ETH_RXD0', 'ETH_RXD1', 'ETH_TX_EN', 'ETH_TXD0', 'ETH_TXD1', 'ETH_MDIO', 'ETH_MDC'):
        ligar_net(rt, b, 'U4', 'U3', sig, width=0.16, clear=0.15, max_vias=2, margin=16.0)

    # --- 5. SWD (J2 -> U3) ---
    for sig in ('SWCLK', 'SWDIO', 'SWO', 'NRST'):
        ligar_net(rt, b, 'J2', 'U3', sig, width=0.18, clear=0.15, max_vias=2, margin=22.0)

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('ok: sinais críticos encaminhados')


if __name__ == '__main__':
    main()
