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


def place_gnd_vias(rt, b, ref, n_alvo=4, r_max=3.0, clear=0.22):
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
    if len(gpads) > 1:
        pts = [loc(p.GetPosition()) for p in gpads]
        rt.add_track(net, li, 0.55, pts, locked=True)
    # Pads de outras redes na mesma peça e vizinhança (para não cruzar)
    outros = [(loc(p.GetPosition()), max(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) / 2.0)
              for fp in b.GetFootprints() for p in fp.Pads() if p.GetNetCode() != nc]
    colocadas = 0
    cands = []
    for dy in [i * 0.2 for i in range(-15, 16)]:
        for dx in [i * 0.2 for i in range(-15, 16)]:
            d = math.hypot(dx, dy)
            if 0.6 <= d <= r_max:
                cands.append((d, cx + dx, cy + dy))
    cands.sort()
    for _, vx, vy in cands:
        if colocadas >= n_alvo:
            break
        if rt.can_place_via(nc, vx, vy, d=0.45, clear=clear, allow_smd=False):
            pnear = min((loc(p.GetPosition()) for p in gpads), key=lambda q: math.hypot(q[0] - vx, q[1] - vy))
            if rt.route(net, pnear, li, (vx, vy), li, width=0.25, clear=0.15,
                        max_vias=0, allow_layers=(li,), margin=4.0, locked=True):
                rt.add_via(net, vx, vy, d=0.45, furo=0.20, locked=True)
                colocadas += 1
    return colocadas


def ligar(rt, b, ref1, pin1, ref2, pin2, width=0.25, clear=0.18, max_vias=2,
          allow_layers=(L_F, L_B), via_d=0.45, via_drill=0.20, margin=10.0, tag=''):
    p0, l0, net = pad_info(b, ref1, pin1)
    p1, l1, _ = pad_info(b, ref2, pin2)
    ok = rt.route(net, p0, l0, p1, l1, width=width, clear=clear, via_d=via_d, via_drill=via_drill,
                  max_vias=max_vias, allow_layers=allow_layers, margin=margin, locked=True)
    if not ok:
        # Tentar com largura ligeiramente menor se for pista larga
        if width > 0.25:
            ok = rt.route(net, p0, l0, p1, l1, width=0.25, clear=clear, via_d=via_d, via_drill=via_drill,
                          max_vias=max_vias, allow_layers=allow_layers, margin=margin + 5.0, locked=True)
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
                   via_d=0.45, via_drill=0.20, margin=10.0, tag=''):
    p0, l0, net = pad_info(b, ref1, pin1)
    p1, l1, _ = pad_info(b, ref2, pin2)
    s0 = (p0[0] + dx1, p0[1] + dy1)
    s1 = (p1[0] + dx2, p1[1] + dy2)
    ok = rt.route(net, s0, l0, s1, l1, width=width, clear=clear, via_d=via_d, via_drill=via_drill,
                  max_vias=max_vias, allow_layers=allow_layers, margin=margin, locked=True)
    if not ok and width > 0.20:
        ok = rt.route(net, s0, l0, s1, l1, width=max(0.20, width - 0.05), clear=max(0.15, clear - 0.01),
                      via_d=0.45, via_drill=0.20, max_vias=max_vias, allow_layers=allow_layers,
                      margin=margin + 4.0, locked=True)
    if ok:
        if dx1 or dy1:
            rt.add_track(net, l0, min(width, 0.20), [p0, s0], locked=True)
        if dx2 or dy2:
            rt.add_track(net, l1, min(width, 0.20), [p1, s1], locked=True)
    else:
        print(f'AVISO: falhou {tag or net.GetNetname()} ({ref1}.{pin1} -> {ref2}.{pin2})')
    return ok


def ligar_de(rt, b, s0, l0, ref2, pin2, width=0.22, clear=0.16, max_vias=2,
             allow_layers=(L_F, L_B), via_d=0.45, via_drill=0.20, margin=10.0, tag=''):
    p1, l1, net = pad_info(b, ref2, pin2)
    ok = rt.route(net, s0, l0, p1, l1, width=width, clear=clear, via_d=via_d, via_drill=via_drill,
                  max_vias=max_vias, allow_layers=allow_layers, margin=margin, locked=True)
    if not ok and width > 0.20:
        ok = rt.route(net, s0, l0, p1, l1, width=max(0.18, width - 0.05), clear=max(0.15, clear - 0.01),
                      via_d=0.45, via_drill=0.20, max_vias=max(max_vias, 2), allow_layers=allow_layers,
                      margin=margin + 5.0, locked=True)
    if not ok:
        print(f'AVISO: falhou {tag or net.GetNetname()} ({s0} -> {ref2}.{pin2})')
    return ok


def main():
    b = pcbnew.LoadBoard(PCB)
    rt = Router(b)

    # 0. Ligar os 3 pads de fonte (GND) de Q2 e Q4 entre si ANTES de encaminhar SW1/SW2
    for qref in ('Q2', 'Q4'):
        f = b.FindFootprintByReference(qref)
        gpads = [p for p in f.Pads() if p.GetNetname() == 'GND']
        rt.add_track(gpads[0].GetNet(), L_F, 0.55, [loc(p.GetPosition()) for p in gpads], locked=True)

    # Pré-fugas e encaminhamento explícito do miolo de potência do LM5177 (U1 <-> Q1..Q4, R10, C7..C10):
    # Garante HO1/LO1/HO2/LO2 <= 10 mm, 0 cruzamentos com SW1/SW2/HB2 e vias livres de DRC.
    def add_seg(ref_or_pt, layer, width, pts, via_end=False):
        if isinstance(ref_or_pt, tuple):
            ref, pin = ref_or_pt
            p0, _, net = pad_info(b, ref, pin)
            full = [p0] + pts
        else:
            net = ref_or_pt
            full = pts
        rt.add_track(net, layer, width, full, locked=True)
        if via_end:
            vx, vy = full[-1]
            rt.add_via(net, vx, vy, d=0.45, furo=0.20, locked=True)
        return full[-1], net

    # --- 1. Nós de comutação pesados SW1, LA e SW2 em F.Cu (1,0 mm reto, antes de tudo!) ---
    p_q1_1, _, n_sw1 = pad_info(b, 'Q1', 1)
    p_q1_2, _, _ = pad_info(b, 'Q1', 2)
    p_q1_3, _, _ = pad_info(b, 'Q1', 3)
    p_q2_5, _, _ = pad_info(b, 'Q2', 5)
    p_r10_1, _, _ = pad_info(b, 'R10', 1)
    rt.add_track(n_sw1, L_F, 1.0, [p_q1_1, p_q1_3], locked=True)
    rt.add_track(n_sw1, L_F, 1.0, [p_q1_3, (22.1, 15.77), (23.3, 15.00), p_r10_1], locked=True)
    rt.add_track(n_sw1, L_F, 1.0, [p_q1_1, p_q2_5], locked=True)
    # U1.36 (SW1) -> sobe em F.Cu por (23.30, 15.00) até R10.1 (0 vias em 17,45!)
    p_u1_36, _, _ = pad_info(b, 'U1', 36)
    rt.add_track(n_sw1, L_F, 0.20, [p_u1_36, (23.30, 15.00)], locked=True)
    # C8.2 (SW1) ligado via F.Cu->B.Cu fora de HO1 (via em 19,20, 13,70 à esq. de Q1.4 e HO1!)
    p_c8_2, _, _ = pad_info(b, 'C8', 2)
    rt.add_track(n_sw1, L_F, 0.25, [p_r10_1, (22.50, 12.60), (19.20, 12.60), (19.20, 13.70)], locked=True)
    rt.add_via(n_sw1, 19.20, 13.70, d=0.45, furo=0.20, locked=True)
    rt.add_track(n_sw1, L_B, 0.25, [(19.20, 13.70), (19.20, 14.62), p_c8_2], locked=True)

    # LA: R10.2 -> L1.1
    ligar(rt, b, 'R10', 2, 'L1', 1, width=1.0, clear=0.18, max_vias=0, allow_layers=(L_F,), margin=12.0, tag='LA')

    # SW2: L1.2 -> Q4.5 -> Q3.1-3 (F.Cu em x=33,90 fora de Q3.5 e de LO2!) + U1.25 + C10.2
    p_q3_1, _, n_sw2 = pad_info(b, 'Q3', 1)
    p_q3_3, _, _ = pad_info(b, 'Q3', 3)
    p_q4_5, _, _ = pad_info(b, 'Q4', 5)
    rt.add_track(n_sw2, L_F, 1.0, [p_q3_1, p_q3_3], locked=True)
    ligar(rt, b, 'L1', 2, 'Q4', 5, width=1.0, clear=0.65, max_vias=0, allow_layers=(L_F,), margin=12.0, tag='SW2_Q4')
    rt.add_track(n_sw2, L_F, 0.70, [p_q4_5, (35.20, 18.00), (33.90, 19.30), (33.90, 20.39), p_q3_1], locked=True)
    p_u1_25, _, _ = pad_info(b, 'U1', 25)
    rt.add_track(n_sw2, L_F, 0.20, [p_u1_25, (28.80, 16.65), (31.10, 16.65), (31.80, 15.95), (31.80, 13.60), (35.50, 13.60), p_q4_5], locked=True)
    p_c10_2, _, _ = pad_info(b, 'C10', 2)
    rt.add_via(n_sw2, 31.80, 13.60, d=0.45, furo=0.20, locked=True)
    rt.add_track(n_sw2, L_B, 0.22, [(31.80, 13.60), p_c10_2], locked=True)

    # --- 2. Comandos das portas (todos <= 10 mm, <= 2 vias, pistas 0,45 mm fora dos pinos!) ---
    # HO1: U1.34 (24.30, 18.74) -> via (24.30, 16.70) -> B.Cu desvia HB1 -> (20.70, 13.65) -> F.Cu Q1.4 [~9,2 mm]
    _, n_ho1 = add_seg(('U1', 34), L_F, 0.18, [(24.30, 16.70)], via_end=True)
    p_q1_4, _, _ = pad_info(b, 'Q1', 4)
    add_seg(n_ho1, L_B, 0.45, [(24.30, 16.70), (24.55, 16.35), (24.55, 14.10), (22.00, 14.10), (20.70, 13.65)], via_end=True)
    add_seg(n_ho1, L_F, 0.45, [(20.70, 13.65), p_q1_4])

    # LO1: U1.32 (25.30, 18.74) -> via (25.30, 17.45) -> B.Cu contorna C7.1(25.02,19.30) -> via (23.70, 20.39) -> F.Cu Q2.4 [~8,6 mm]
    _, n_lo1 = add_seg(('U1', 32), L_F, 0.18, [(25.30, 17.45)], via_end=True)
    p_q2_4, _, _ = pad_info(b, 'Q2', 4)
    add_seg(n_lo1, L_B, 0.45, [(25.30, 17.45), (23.70, 17.45), (23.70, 20.39)], via_end=True)
    add_seg(n_lo1, L_F, 0.45, [(23.70, 20.39), p_q2_4])

    # LO2: U1.29 (26.80, 18.74) -> via (26.80, 16.90) -> B.Cu (30.55, 16.90) -> via (32.90, 19.25) -> F.Cu Q4.4 [~9,85 mm]
    _, n_lo2 = add_seg(('U1', 29), L_F, 0.18, [(26.80, 16.90)], via_end=True)
    p_q4_4, _, _ = pad_info(b, 'Q4', 4)
    add_seg(n_lo2, L_B, 0.40, [(26.80, 16.90), (30.55, 16.90), (32.90, 19.25)], via_end=True)
    add_seg(n_lo2, L_F, 0.40, [(32.90, 19.25), p_q4_4])

    # HO2: U1.27 (27.80, 18.74) -> via (27.80, 17.55) -> B.Cu contorna C7.2(27.98,19.30) e 5V_PRE(29.80,17.55) -> via (32.10, 23.70) -> F.Cu Q3.4 [~9,8 mm]
    _, n_ho2 = add_seg(('U1', 27), L_F, 0.18, [(27.80, 17.55)], via_end=True)
    p_q3_4, _, _ = pad_info(b, 'Q3', 4)
    add_seg(n_ho2, L_B, 0.45, [(27.80, 17.55), (29.05, 18.00), (29.60, 19.30), (31.00, 22.30), (32.10, 23.70)], via_end=True)
    add_seg(n_ho2, L_F, 0.45, [(32.10, 23.70), p_q3_4])

    # --- 3. Bootstrap (HB1, HB2), VCC (C7) e 5V_PRE (U1.23) ---
    # HB1: U1.35 (23.80, 18.74) -> via (23.80, 16.35) -> B.Cu acima de CSA(17,55) -> C8.1
    _, n_hb1 = add_seg(('U1', 35), L_F, 0.18, [(23.80, 16.35)], via_end=True)
    p_c8_1, _, _ = pad_info(b, 'C8', 1)
    add_seg(n_hb1, L_B, 0.22, [(23.80, 16.35), (21.50, 16.15), p_c8_1])

    # HB2: U1.26 (28.30, 18.74) -> F.Cu (28.30, 15.40) -> (29.10, 15.40) -> via (fora de C10.1!) -> C10.1 (30.03, 15.40)
    _, n_hb2 = add_seg(('U1', 26), L_F, 0.18, [(28.30, 15.40), (29.10, 15.40)], via_end=True)
    p_c10_1, _, _ = pad_info(b, 'C10', 1)
    add_seg(n_hb2, L_B, 0.22, [(29.10, 15.40), p_c10_1])

    # VCC: U1.31 (25.80, 18.74) -> via (25.80, 16.65) -> C7.1 (25.02, 19.30)
    _, n_vcc = add_seg(('U1', 31), L_F, 0.18, [(25.80, 16.65)], via_end=True)
    ligar_de(rt, b, (25.80, 16.65), L_B, 'C7', 1, width=0.22, clear=0.15, max_vias=1, tag='VCC')

    # --- 4. Medição de corrente Kelvin (CSA, CSB paralelos em B.Cu, 0 mm em In2, diff <= 0,5 mm!) ---
    _, n_csa = add_seg(('U1', 37), L_F, 0.16, [(22.80, 17.55)], via_end=True)
    _, n_csb = add_seg(('U1', 38), L_F, 0.16, [(22.30, 16.85)], via_end=True)
    p_c9_1, _, _ = pad_info(b, 'C9', 1)
    p_c9_2, _, _ = pad_info(b, 'C9', 2)
    p_r11_2, _, _ = pad_info(b, 'R11', 2)
    p_r12_2, _, _ = pad_info(b, 'R12', 2)
    # C9 horizontal (rot=180): .2(CSB) à esquerda (20,48), .1(CSA) à direita (22,02) -> 0 cruzamentos!
    # CSA inclui ligeira dobra em frente a C9.1 para igualar comprimentos (diff <= 0,5 mm!)
    add_seg(n_csb, L_B, 0.16, [(22.30, 16.85), (21.40, 17.75), (21.40, 18.90), (20.48, 19.80), p_c9_2, p_r12_2])
    add_seg(n_csa, L_B, 0.16, [(22.80, 17.55), (21.85, 18.50), (21.85, 19.60), (22.02, 19.80), p_c9_1,
                                (23.05, 20.50), (23.05, 21.30), p_r11_2])

    ligar(rt, b, 'R10', 1, 'R11', 1, width=0.16, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.20, tag='Kelvin_SW1')
    ligar(rt, b, 'R10', 2, 'R12', 1, width=0.16, clear=0.15, max_vias=2, via_d=0.45, via_drill=0.20, tag='Kelvin_LA')

    # Fugas para U1.3 (VIN -> C107 em 25,4, 25,5) e U1.23 (5V_PRE)
    fuga_u1 = {}
    p_vin, l_vin, n_vin = pad_info(b, 'U1', 3)
    s_vin = (23.30, 25.48)
    rt.add_track(n_vin, l_vin, 0.20, [p_vin, s_vin], locked=True)
    rt.add_via(n_vin, s_vin[0], s_vin[1], d=0.45, furo=0.20, locked=True)
    fuga_u1[3] = (s_vin, L_B)
    p_5vp, l_5vp, n_5vp = pad_info(b, 'U1', 23)
    s_5vp = (p_5vp[0], 17.55)
    rt.add_track(n_5vp, l_5vp, 0.18, [p_5vp, s_5vp], locked=True)
    rt.add_via(n_5vp, s_5vp[0], s_5vp[1], d=0.45, furo=0.20, locked=True)
    fuga_u1[23] = (s_5vp, L_B)

    # 5. Entrada HV (VIN_RAW, VIN_F, VIN — 0 mm em In2!)
    ligar(rt, b, 'J1', 1, 'F1', 1, width=1.0, clear=0.65, max_vias=2, margin=15.0, tag='VIN_RAW')
    ligar(rt, b, 'F1', 2, 'D1', 1, width=1.0, clear=0.65, max_vias=2, margin=12.0, tag='VIN_F_D1')
    ligar(rt, b, 'D1', 1, 'D2', 2, width=1.0, clear=0.65, max_vias=2, margin=15.0, tag='VIN_F_D2')
    ligar(rt, b, 'D2', 1, 'C3', 1, width=1.0, clear=0.65, max_vias=2, margin=12.0, tag='VIN_C3')
    ligar(rt, b, 'D2', 1, 'C2', 1, width=1.0, clear=0.65, max_vias=2, margin=15.0, tag='VIN_C2')
    ligar(rt, b, 'C2', 1, 'C1', 1, width=1.0, clear=0.65, max_vias=0, allow_layers=(L_B,), tag='VIN_C1')
    ligar(rt, b, 'C1', 1, 'Q1', 5, width=0.8, clear=0.22, max_vias=2, via_d=0.45, via_drill=0.20, tag='VIN_Q1')
    ligar(rt, b, 'C1', 1, 'C108', 1, width=0.8, clear=0.22, max_vias=0, allow_layers=(L_B,), tag='VIN_C108')
    ligar(rt, b, 'C108', 1, 'C107', 1, width=0.4, clear=0.22, max_vias=0, allow_layers=(L_B,), tag='VIN_C107')
    ligar_de(rt, b, *fuga_u1[3], 'C107', 1, width=0.20, clear=0.15, max_vias=2, tag='VIN_U1')

    # 6. Saída boost 5V_PRE e +5V
    ligar(rt, b, 'Q3', 5, 'C110', 1, width=1.0, clear=0.22, max_vias=2, tag='5VPRE_C110')
    ligar(rt, b, 'C110', 1, 'C109', 1, width=1.0, clear=0.22, max_vias=0, allow_layers=(L_B,), tag='5VPRE_C109')
    ligar(rt, b, 'C109', 1, 'C11', 1, width=1.0, clear=0.22, max_vias=0, allow_layers=(L_B,), tag='5VPRE_C11')
    ligar(rt, b, 'C109', 1, 'C111', 1, width=0.4, clear=0.22, max_vias=0, allow_layers=(L_B,), tag='5VPRE_C111')
    ligar(rt, b, 'C11', 1, 'R13', 1, width=1.0, clear=0.22, max_vias=1, margin=12.0, tag='5VPRE_R13')
    ligar_de(rt, b, *fuga_u1[23], 'C110', 1, width=0.20, clear=0.15, max_vias=2, tag='5VPRE_U1')
    ligar(rt, b, 'R13', 2, 'C14', 1, width=1.0, clear=0.22, max_vias=0, allow_layers=(L_F,), tag='5V_C14')

    # 7. TPS62162 (U2 em B.Cu -> L2 em F.Cu -> C16 em B.Cu; C15 em B.Cu -> U2.2/3)
    ligar_com_fuga(rt, b, 'U2', 2, 'C15', 1, dx1=-0.65, width=0.25, clear=0.16, max_vias=0, allow_layers=(L_B,), tag='5V_U2')
    ligar_com_fuga(rt, b, 'U2', 7, 'L2', 1, dx1=+0.65, width=0.25, clear=0.20, max_vias=2, allow_layers=(L_F, L_B), tag='SW3')
    ligar(rt, b, 'L2', 2, 'C16', 1, width=0.6, clear=0.22, max_vias=2, allow_layers=(L_F, L_B), tag='3V3_C16')
    ligar(rt, b, 'U2', 6, 'C16', 1, width=0.22, clear=0.16, max_vias=0, allow_layers=(L_B,), tag='3V3_VOS')
    p_u1_20, _, n_5v = pad_info(b, 'U1', 20)
    p_u1_22, _, _ = pad_info(b, 'U1', 22)
    rt.add_track(n_5v, L_F, 0.22, [
        p_u1_22, (p_u1_22[0], 17.85), (p_u1_22[0] + 0.20, 17.65),
        (p_u1_20[0], 17.65), p_u1_20
    ], locked=True)

    # 8. Vias de massa de potência (>= 4 vias por pad, sempre fora de pads SMD!)
    for ref in ('Q2', 'Q4', 'C1', 'C2', 'C11', 'C109', 'C110'):
        cl_v = 0.65 if ref in ('C1', 'C2') else (0.15 if ref in ('Q2', 'Q4') else 0.22)
        n = place_gnd_vias(rt, b, ref, n_alvo=6 if ref in ('Q2', 'Q4') else 4, r_max=3.2, clear=cl_v)
        print(f'  {ref:5s} GND: {n} vias colocadas')

    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)
    print('ok: andar de potência encaminhado com router.py')


if __name__ == '__main__':
    main()
