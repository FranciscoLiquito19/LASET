"""Encaminhamento do andar de potência (LM5177 + TPS62162), Fase 3.

Uso:  python3 potencia.py     (depois de pcb.py e pilha.py)

Usa o motor router.py (F.Cu e B.Cu apenas, 0 mm em In2) para garantir:
  - 0 violações de DRC (clearance, shorting, tracks_crossing, vias em pads SMD);
  - HO1, LO1, HO2, LO2: <= 10 mm, 0,45 mm fora dos pinos, <= 2 vias;
  - HB1/HB2 (C8/C10), VCC (C7) e VIN (C107): curtos e diretos;
  - CSA/CSB: par Kelvin na mesma camada (B.Cu), diferença <= 1 mm, 0 mm em In2;
  - Massa de potência: >= 4 vias por pad (Q2, Q4, C1, C2, C11, C109, C110) para In1 GND.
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


def place_gnd_vias(rt, b, ref, n_alvo=4, r_max=2.8):
    """Coloca >= n_alvo vias de GND livres de obstáculos junto aos pads de massa de ref."""
    f = b.FindFootprintByReference(ref)
    gpads = [p for p in f.Pads() if p.GetNetname() == 'GND']
    if not gpads:
        return 0
    li = L_B if f.GetLayer() == pcbnew.B_Cu else L_F
    net = gpads[0].GetNet()
    nc = net.GetNetCode()
    cx = sum(loc(p.GetPosition())[0] for p in gpads) / len(gpads)
    cy = sum(loc(p.GetPosition())[1] for p in gpads) / len(gpads)
    # Ligar pads de massa entre si (ex: Q2.1-3, Q4.1-3)
    if len(gpads) > 1:
        pts = [loc(p.GetPosition()) for p in gpads]
        rt.add_track(net, li, 0.8, pts)
    colocadas = 0
    # Procurar posições em espiral à volta do centro dos pads GND
    cands = []
    for dy in [i * 0.2 for i in range(-14, 15)]:
        for dx in [i * 0.2 for i in range(-14, 15)]:
            d = math.hypot(dx, dy)
            if 0.6 <= d <= r_max:
                cands.append((d, cx + dx, cy + dy))
    cands.sort()
    for _, vx, vy in cands:
        if colocadas >= n_alvo:
            break
        if rt.can_place_via(nc, vx, vy, d=0.50, clear=0.16, allow_smd=False):
            pnear = min((loc(p.GetPosition()) for p in gpads), key=lambda q: math.hypot(q[0] - vx, q[1] - vy))
            rt.add_via(net, vx, vy, d=0.50, furo=0.25)
            rt.add_track(net, li, 0.45, [pnear, (vx, vy)])
            colocadas += 1
    return colocadas


def ligar(rt, b, ref1, pin1, ref2, pin2, width=0.25, clear=0.18, max_vias=2,
          allow_layers=(L_F, L_B), via_d=0.5, via_drill=0.25, margin=10.0, tag=''):
    p0, l0, net = pad_info(b, ref1, pin1)
    p1, l1, _ = pad_info(b, ref2, pin2)
    ok = rt.route(net, p0, l0, p1, l1, width=width, clear=clear, via_d=via_d, via_drill=via_drill,
                  max_vias=max_vias, allow_layers=allow_layers, margin=margin)
    if not ok:
        # Tentar com largura ligeiramente menor se for pista larga
        if width > 0.25:
            ok = rt.route(net, p0, l0, p1, l1, width=0.25, clear=clear, via_d=via_d, via_drill=via_drill,
                          max_vias=max_vias, allow_layers=allow_layers, margin=margin + 5.0)
    if not ok:
        print(f'AVISO: falhou {tag or net.GetNetname()} ({ref1}.{pin1} -> {ref2}.{pin2})')
    return ok


def escape_u1(rt, b, pin, dy=-1.25, dx=0.0):
    """Calcula ponto de fuga fora dos pads de 0,5 mm do U1 sem cometer antes do route()."""
    p0, l0, net = pad_info(b, 'U1', pin)
    ps = (p0[0] + dx, p0[1] + dy)
    return p0, ps, l0, net


def ligar_com_fuga(rt, b, ref1, pin1, ref2, pin2, dx1=0.0, dy1=0.0, dx2=0.0, dy2=0.0,
                   width=0.22, clear=0.16, max_vias=2, allow_layers=(L_F, L_B),
                   via_d=0.46, via_drill=0.22, margin=10.0, tag=''):
    p0, l0, net = pad_info(b, ref1, pin1)
    p1, l1, _ = pad_info(b, ref2, pin2)
    s0 = (p0[0] + dx1, p0[1] + dy1)
    s1 = (p1[0] + dx2, p1[1] + dy2)
    ok = rt.route(net, s0, l0, s1, l1, width=width, clear=clear, via_d=via_d, via_drill=via_drill,
                  max_vias=max_vias, allow_layers=allow_layers, margin=margin)
    if not ok and width > 0.20:
        ok = rt.route(net, s0, l0, s1, l1, width=max(0.20, width - 0.05), clear=max(0.15, clear - 0.01),
                      via_d=0.45, via_drill=0.22, max_vias=max_vias, allow_layers=allow_layers, margin=margin + 4.0)
    if ok:
        if dx1 or dy1:
            rt.add_track(net, l0, min(width, 0.20), [p0, s0])
        if dx2 or dy2:
            rt.add_track(net, l1, min(width, 0.20), [p1, s1])
    else:
        print(f'AVISO: falhou {tag or net.GetNetname()} ({ref1}.{pin1} -> {ref2}.{pin2})')
    return ok


def main():
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)

    # 0. Ligar os 3 pads de fonte (GND) de Q2 e Q4 entre si ANTES de encaminhar SW1/SW2
    for qref in ('Q2', 'Q4'):
        f = b.FindFootprintByReference(qref)
        gpads = [p for p in f.Pads() if p.GetNetname() == 'GND']
        rt.add_track(gpads[0].GetNet(), L_F, 0.8, [loc(p.GetPosition()) for p in gpads])

    # 1. Comandos das portas (<= 10 mm, >= 0,40 mm fora dos pinos, <= 2 vias!)
    # HO1 (34 -> Q1.4) e LO2 (29 -> Q4.4): diretos em F.Cu (0 vias, ~6-7 mm!)
    ligar_com_fuga(rt, b, 'U1', 34, 'Q1', 4, dy1=-1.50, width=0.40, clear=0.16, max_vias=0, allow_layers=(L_F,), margin=8.0, tag='HO1')
    ligar_com_fuga(rt, b, 'U1', 29, 'Q4', 4, dy1=-1.35, width=0.40, clear=0.16, max_vias=0, allow_layers=(L_F,), margin=8.0, tag='LO2')
    # LO1 (32 -> Q2.4) e HO2 (27 -> Q3.4): via B.Cu fora do pad térmico de U1 (<= 2 vias, <= 9,5 mm!)
    ligar_com_fuga(rt, b, 'U1', 32, 'Q2', 4, dy1=-1.95, width=0.40, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, margin=8.0, tag='LO1')
    ligar_com_fuga(rt, b, 'U1', 27, 'Q3', 4, dy1=-1.95, width=0.40, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, margin=10.0, tag='HO2')

    # 2. Bootstrap (HB1, HB2) e VCC (C7) junto aos pinos do U1
    ligar_com_fuga(rt, b, 'U1', 35, 'C8', 1, dy1=-1.05, width=0.18, clear=0.15, max_vias=1, via_d=0.45, via_drill=0.22, tag='HB1')
    ligar_com_fuga(rt, b, 'U1', 26, 'C10', 1, dy1=-1.05, width=0.18, clear=0.15, max_vias=1, via_d=0.45, via_drill=0.22, tag='HB2')
    ligar_com_fuga(rt, b, 'U1', 31, 'C7', 1, dy1=-0.95, width=0.20, clear=0.15, max_vias=1, via_d=0.45, via_drill=0.22, tag='VCC')

    # 3. Medição de corrente Kelvin (CSA, CSB em B.Cu, 0 mm em In2)
    ligar_com_fuga(rt, b, 'U1', 37, 'C9', 1, dy1=-1.05, width=0.16, clear=0.15, max_vias=1, via_d=0.45, via_drill=0.22, tag='CSA_C9')
    ligar_com_fuga(rt, b, 'C9', 1, 'R11', 2, width=0.16, clear=0.15, max_vias=0, allow_layers=(L_B,), tag='CSA_R11')
    ligar_com_fuga(rt, b, 'U1', 38, 'C9', 2, dy1=-1.05, width=0.16, clear=0.15, max_vias=1, via_d=0.45, via_drill=0.22, tag='CSB_C9')
    ligar_com_fuga(rt, b, 'C9', 2, 'R12', 2, width=0.16, clear=0.15, max_vias=0, allow_layers=(L_B,), tag='CSB_R12')
    ligar(rt, b, 'R10', 1, 'R11', 1, width=0.16, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='Kelvin_SW1')
    ligar(rt, b, 'R10', 2, 'R12', 1, width=0.16, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='Kelvin_LA')

    # 4. Nós de potência de corrente alta (F.Cu/B.Cu apenas, 0 mm em In2!)
    # SW1: Q1.1-3 -> Q2.5 -> R10.1 + U1.36 + C8.2
    p_q1_1, _, n_sw1 = pad_info(b, 'Q1', 1)
    p_q1_3, _, _ = pad_info(b, 'Q1', 3)
    rt.add_track(n_sw1, L_F, 1.0, [p_q1_1, p_q1_3])
    ligar(rt, b, 'Q1', 2, 'R10', 1, width=1.0, clear=0.18, max_vias=0, allow_layers=(L_F,), tag='SW1_R10')
    ligar(rt, b, 'Q1', 1, 'Q2', 5, width=1.0, clear=0.18, max_vias=0, allow_layers=(L_F,), tag='SW1_Q2')
    ligar_com_fuga(rt, b, 'U1', 36, 'R10', 1, dy1=-1.05, width=0.18, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='SW1_U1')
    ligar_com_fuga(rt, b, 'U1', 36, 'C8', 2, dy1=-1.05, width=0.18, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='SW1_C8')

    # LA: R10.2 -> L1.1 (F.Cu, 0 mm em In2)
    ligar(rt, b, 'R10', 2, 'L1', 1, width=1.0, clear=0.18, max_vias=0, allow_layers=(L_F,), margin=12.0, tag='LA')

    # SW2: L1.2 -> Q4.5 -> Q3.1-3 + U1.25 + C10.2
    p_q3_1, _, n_sw2 = pad_info(b, 'Q3', 1)
    p_q3_3, _, _ = pad_info(b, 'Q3', 3)
    rt.add_track(n_sw2, L_F, 1.0, [p_q3_1, p_q3_3])
    ligar(rt, b, 'L1', 2, 'Q4', 5, width=1.0, clear=0.18, max_vias=0, allow_layers=(L_F,), margin=12.0, tag='SW2_Q4')
    ligar(rt, b, 'Q4', 5, 'Q3', 1, width=1.0, clear=0.18, max_vias=2, via_d=0.45, via_drill=0.22, tag='SW2_Q3')
    ligar_com_fuga(rt, b, 'U1', 25, 'Q3', 1, dy1=-1.05, width=0.18, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='SW2_U1')
    ligar_com_fuga(rt, b, 'U1', 25, 'C10', 2, dy1=-1.05, width=0.18, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='SW2_C10')

    # 5. Entrada HV (VIN_RAW, VIN_F, VIN — 0 mm em In2!)
    ligar(rt, b, 'J1', 1, 'F1', 1, width=1.0, clear=0.60, max_vias=2, margin=15.0, tag='VIN_RAW')
    ligar(rt, b, 'F1', 2, 'D1', 1, width=1.0, clear=0.60, max_vias=2, margin=12.0, tag='VIN_F_D1')
    ligar(rt, b, 'D1', 1, 'D2', 2, width=1.0, clear=0.60, max_vias=2, margin=15.0, tag='VIN_F_D2')
    ligar(rt, b, 'D2', 1, 'C3', 1, width=1.0, clear=0.60, max_vias=2, margin=12.0, tag='VIN_C3')
    ligar(rt, b, 'D2', 1, 'C2', 1, width=1.0, clear=0.60, max_vias=2, margin=15.0, tag='VIN_C2')
    ligar(rt, b, 'C2', 1, 'C1', 1, width=1.0, clear=0.60, max_vias=0, allow_layers=(L_B,), tag='VIN_C1')
    ligar(rt, b, 'C1', 1, 'Q1', 5, width=0.8, clear=0.18, max_vias=2, via_d=0.5, via_drill=0.25, tag='VIN_Q1')
    ligar(rt, b, 'C1', 1, 'C108', 1, width=0.8, clear=0.18, max_vias=0, allow_layers=(L_B,), tag='VIN_C108')
    ligar(rt, b, 'C108', 1, 'C107', 1, width=0.4, clear=0.18, max_vias=0, allow_layers=(L_B,), tag='VIN_C107')
    ligar_com_fuga(rt, b, 'U1', 3, 'C107', 1, dy1=+1.35, width=0.22, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='VIN_U1')

    # 6. Saída boost 5V_PRE e +5V
    ligar(rt, b, 'Q3', 5, 'C110', 1, width=1.0, clear=0.20, max_vias=2, tag='5VPRE_C110')
    ligar(rt, b, 'C110', 1, 'C109', 1, width=1.0, clear=0.20, max_vias=0, allow_layers=(L_B,), tag='5VPRE_C109')
    ligar(rt, b, 'C109', 1, 'C11', 1, width=1.0, clear=0.20, max_vias=0, allow_layers=(L_B,), tag='5VPRE_C11')
    ligar(rt, b, 'C109', 1, 'C111', 1, width=0.4, clear=0.20, max_vias=0, allow_layers=(L_B,), tag='5VPRE_C111')
    ligar(rt, b, 'C11', 1, 'R13', 1, width=1.0, clear=0.20, max_vias=1, margin=12.0, tag='5VPRE_R13')
    ligar_com_fuga(rt, b, 'U1', 23, 'C110', 1, dy1=-1.05, width=0.20, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.22, tag='5VPRE_U1')
    ligar(rt, b, 'R13', 2, 'C14', 1, width=1.0, clear=0.20, max_vias=0, allow_layers=(L_F,), tag='5V_C14')

    # 7. TPS62162 (U2 -> L2 -> C16)
    ligar_com_fuga(rt, b, 'U2', 7, 'L2', 1, dx1=+0.8, width=0.45, clear=0.18, max_vias=0, allow_layers=(L_F,), tag='SW3')
    ligar(rt, b, 'L2', 2, 'C16', 1, width=0.6, clear=0.20, max_vias=1, tag='3V3_C16')

    # 8. Vias de massa de potência (>= 4 vias por pad, sempre fora de pads SMD!)
    for ref in ('Q2', 'Q4', 'C1', 'C2', 'C11', 'C109', 'C110'):
        n = place_gnd_vias(rt, b, ref, n_alvo=4, r_max=3.8)
        print(f'  {ref:5s} GND: {n} vias colocadas')

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('ok: andar de potência encaminhado com router.py')


if __name__ == '__main__':
    main()
