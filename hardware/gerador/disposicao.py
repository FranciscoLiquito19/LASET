"""Disposição da placa compacta: posições fixas das peças principais nas duas faces.

Lido por pcb.py (configurar). Coordenadas em mm a partir do canto superior esquerdo,
vistas de cima, também para as peças da face de baixo ('B').

Ideia geral (placa de 70 x 70 mm; a 66 x 66 mm a disposição cabe mas o encaminhamento não
fecha à volta do LAN8742A e do lado direito do MCU):
  - Em baixo, a toda a largura, os quatro lados isolados (PWM, CAN FD 1, CAN FD 2, RS485):
    conectores na face de cima, isoladores na face de baixo sobre a faixa de isolamento.
  - Face de cima, lado lógico: entrada (J1) no bordo de cima, andar de potência do LM5177
    com os quatro MOSFET à volta do controlador (comando de porta curto), RJ45 SMD no bordo
    de cima, LAN8742A logo abaixo, conectores I2C, RS232 e GPS nos bordos laterais.
  - Face de baixo, lado lógico: microcontrolador ao centro, bobine L1 e resistência de
    medição R10 por baixo dos MOSFET, cadeia de entrada (F1, D1, D2, C3) por baixo do J1.
A posição dos MOSFET em relação ao LM5177 saiu de uma procura exaustiva numa grelha de
0,5 mm que minimiza o comprimento das pistas de porta e dos nós de comutação.
"""
import math

import os
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)

TEXTO = None


def configurar(P, anc, fps):
    """Acrescenta as âncoras do lado lógico e define as zonas de potência em P (módulo pcb)."""
    global TEXTO
    W, H = P.W, P.H
    dx = W - 66.0                      # as posições do lado direito foram afinadas a 66 mm
    dy = H - 66.0
    a = {}

    # Furos de fixação em cantos opostos do lado lógico
    a['H1'] = (3.6, 3.6, 0, 'F')

    # ---------------- andar de potência (face de cima) -----------------
    # Posições dos MOSFET em relação ao LM5177 por procura exaustiva (grelha de 0,5 mm, 4
    # rotações): cada pista de porta sobe a direito do pino até 3,7 mm acima da fila de
    # potência e segue em linha reta até à porta, sem cruzar as outras nem os corpos dos
    # MOSFET; a faixa logo acima dos pinos fica para os condensadores de bootstrap e para as
    # saídas de CSA/CSB, SW1/HB1, HB2/SW2 e ISNS. Custo: comprimento das portas, distância
    # entre a fonte do alto e o dreno do baixo (nós SW) e entre o dreno do alto e a fonte do
    # baixo (laços de entrada e saída).
    ux, uy = 22.6, 23.5
    U = lambda dx, dy: (ux + dx, uy + dy)
    a['J1'] = ('borda', 'cima', 16.0, 0, 'F')
    a['U1'] = (*U(0, 0), 90, 'F')                       # fila dos pinos de potência virada para cima
    a['Q1'] = (*U(-9.5, -4.5), 180, 'F')                # buck alto: D (VIN) à esquerda, S (SW1) à direita
    a['Q2'] = (*U(-7.0, -11.5), 90, 'F')                # buck baixo: D (SW1) em cima, S (GND) em baixo
    a['Q4'] = (*U(0.5, -11.5), 90, 'F')                 # boost baixo: D (SW2) em cima, S (GND) em baixo
    a['Q3'] = (*U(7.5, -10.0), 0, 'F')                  # boost alto: S (SW2) à esquerda, D (5V_PRE) à direita
    # bootstrap na faixa por cima dos pinos
    a['C8'] = (*U(-3.8, -5.1), 'p1:dir', 'F')
    a['C10'] = (*U(2.675, -5.0), 'p1:esq', 'F')
    # VCC (C7) e VIN (C107) junto aos pinos 6 e 3, na fila de baixo do U1
    a['C7'] = (*U(-2.0, 6.3), 'p1:cima', 'F')
    a['C107'] = (*U(-4.4, 5.48), 'p1:cima', 'F')
    # entrada junto ao dreno de Q1; saída junto ao dreno de Q3
    a['C1'] = (*U(-10.6, 0.5), 0, 'F')
    a['C2'] = (*U(-10.6, 3.9), 0, 'F')
    a['C108'] = (*U(-7.35, 0.2), 90, 'F')
    a['C11'] = (*U(12.4, -10.0), 90, 'F')
    a['C109'] = (*U(15.0, -10.0), 90, 'F')
    a['C111'] = (*U(10.0, -14.0), 0, 'F')
    a['R13'] = (*U(12.5, -5.0), 0, 'F')
    # face de baixo: bobine e resistência de medição por baixo dos MOSFET, cadeia de entrada
    a['L1'] = (*U(-3.5, -9.7), 'p1:esq', 'B')
    a['R10'] = (*U(-13.0, -11.5), 'p1:baixo', 'B')
    a['F1'] = (11.8, 2.4, 0, 'B')
    a['D1'] = (21.5, 3.8, 0, 'B')
    a['D2'] = (31.8, 3.8, 'p2:esq', 'B')
    a['C3'] = (43.0, 5.0, 0, 'B')
    # 3,3 V (TPS62162 e L2) na face de baixo, ao lado da cadeia de entrada
    a['U2'] = (39.3, 11.6, 'auto', 'B')
    a['L2'] = (33.6, 11.6, 'auto', 'B')

    # ---------------- Ethernet (face de cima) -----------------
    # RJ45 no canto de cima à direita, a abrir para cima: a fila de pads fica virada para dentro
    # e o LAN8742A logo abaixo liga a cada pad a direito, sem passar ao lado dos outros
    a['J3'] = ('borda', 'cima', W - 9.2, 90, 'F')
    a['U4'] = (W - 9.2, 30.2, 'auto', 'F')
    a['Y2'] = (W - 16.7, 30.7, 90, 'F')                 # cristal ao lado de XI/XO

    # ---------------- conectores lógicos nos bordos -----------------
    a['J8'] = ('borda', 'dir', 39.6 + dy, 'p1,4:esq', 'F')
    a['J9'] = ('borda', 'cima', 41.0 + dx / 2, 'p1,4:baixo', 'F')
    a['J10'] = ('borda', 'esq', 37.6 + dy, 'p1,5:dir', 'F')
    a['J7'] = ('borda', 'esq', 37.6 + dy - 14.0, 'p1,3:dir', 'F')

    # ---------------- microcontrolador (face de baixo) -----------------
    a['U3'] = (41.0 + dx / 2, 28.0 + dy / 2, 'auto', 'B')
    a['J2'] = (12.0, 30.0, 'auto', 'B')

    anc.update(a)
    _orientar(P, anc, fps)
    # passivos críticos junto ao pino do circuito integrado (depois de o CI estar orientado)
    b = {}
    b['C34'] = _junto(P, fps, anc, 'C34', 'U3', '71', 'B')          # VCAP
    b['C35'] = _junto(P, fps, anc, 'C35', 'U3', '106', 'B')         # VCAP
    b['C33'] = _junto(P, fps, anc, 'C33', 'U3', '33', 'B')          # VDDA
    b['C32'] = _junto(P, fps, anc, 'C32', 'U3', '32', 'B', lateral=2.4)
    b['Y1'] = _junto(P, fps, anc, 'Y1', 'U3', '23', 'B', lateral=0.25, folga=1.6, pino='1')
    b['C112'] = _junto(P, fps, anc, 'C112', 'U3', '6', 'B')         # VBAT
    b['C62'] = _junto(P, fps, anc, 'C62', 'U5', '4', 'B')           # VIO do ADM3057E (CAN1)
    b['C72'] = _junto(P, fps, anc, 'C72', 'U6', '4', 'B')           # VIO do ADM3057E (CAN2)
    b['C44'] = _junto(P, fps, anc, 'C44', 'U4', '6', 'F')           # VDDCR
    # série do REF_CLK à saída do PHY, para lá das vias de saída dos pinos 13 a 18
    b['R94'] = _junto(P, fps, anc, 'R94', 'U4', '14', 'F', folga=2.7)
    for r, v in b.items():
        anc[r] = v
        P.colocar_ancora(fps[r], v)

    P.LM5177_AREA = (ux - 6.5, uy - 6.0, ux + 6.5, uy + 4.5)
    # corredor das pistas de porta e da faixa de bootstrap por cima da fila de potência do U1,
    # e a saída das portas até aos MOSFET: sem peças automáticas em cima
    # anel de 2,35 mm à volta do pátio do MCU, em B.Cu, sem peças automáticas: é lá que ficam as
    # vias de saída dos pinos (fechar.py leque); o LQFP-144 está em B.Cu e só F e B levam pistas
    mx, my = anc['U3'][0], anc['U3'][1]
    ci, ce = 11.65, 14.0
    # (também em F.Cu, por cima: é por lá que as pistas saem das vias)
    anel = [(mx - ce, my - ce, mx + ce, my - ci, 'FB'), (mx - ce, my + ci, mx + ce, my + ce, 'FB'),
            (mx - ce, my - ci, mx - ci, my + ci, 'FB'), (mx + ci, my - ci, mx + ce, my + ci, 'FB')]
    # em F.Cu, por cima das filas de pinos: os condensadores de desacoplamento ficam por dentro,
    # por cima do corpo, e as vias dos pinos de alimentação têm lugar logo à saída do pino
    ci2 = 9.6
    anel += [(mx - ci, my - ci, mx + ci, my - ci2, 'F'), (mx - ci, my + ci2, mx + ci, my + ci, 'F'),
             (mx - ci, my - ci2, mx - ci2, my + ci2, 'F'), (mx + ci2, my - ci2, mx + ci, my + ci2, 'F')]
    P.RESERVA[:] = anel + [(50.6 + dx, 26.7, 60.0 + dx, 27.8, 'F'),        # saída dos pares Ethernet U4 -> J3
                    # saídas do RMII do LAN8742A: pinos 13 a 18 para a direita e 7 a 12 para
                    # baixo, com vias para B.Cu logo a seguir (o MCU está em B.Cu)
                    (59.0 + dx, 28.3, 61.4 + dx, 32.2, 'F'),
                    (54.8 + dx, 32.6, 58.8 + dx, 34.4, 'F'),
                    (54.6 + dx, 32.4, 61.8 + dx, 35.0, 'B'),
                    (59.0 + dx, 27.6, 61.8 + dx, 32.4, 'B'),
                    (ux - 5.6, uy - 9.4, ux + 5.3, uy - 3.8, 'F'),
                    (ux - 6.2, uy - 7.6, ux - 5.4, uy - 3.8, 'F'),
                    (ux + 5.0, uy - 8.4, ux + 6.0, uy - 3.8, 'F')]
    # In2: plano de +3V3 com sinais lentos (ver ses.py); o +5V vai por pistas largas (classe P5V)
    P.ILHAS_5V[:] = []
    P.CHASSIS = None
    TEXTO = (30.0, P.BARREIRA[0] - 3.0, 'B')


def _junto(P, fps, anc, ref, ic, pino_ic, f, folga=0.35, lateral=0.0, pino='1'):
    """Põe ref encostado ao pino pino_ic do circuito integrado ic, para fora do corpo, com o
    seu pad 'pino' virado para o pino do CI. lateral desloca ao longo do lado do CI."""
    fi = fps[ic]
    q = _pads_de(fi)[pino_ic][0]
    px, py = P.posicao(q)
    cx_, cy_ = _centro(fi)
    cx_, cy_ = cx_ - P.OX, cy_ - P.OY
    dx, dy = px - cx_, py - cy_
    if abs(dx) > abs(dy):
        ux, uy = (1.0 if dx > 0 else -1.0), 0.0
    else:
        ux, uy = 0.0, (1.0 if dy > 0 else -1.0)
    meia_pad = (pcbnew.ToMM(q.GetBoundingBox().GetWidth()) if ux else pcbnew.ToMM(q.GetBoundingBox().GetHeight())) / 2
    fp = fps[ref]
    melhor = None
    for rr in (0, 90, 180, 270):
        P.por(fp, 0, 0, rr, f)
        x0, y0, x1, y1 = P.caixa(fp)
        meia = (x1 - x0) / 2 if ux else (y1 - y0) / 2
        if lateral and meia < ((y1 - y0) / 2 if ux else (x1 - x0) / 2):
            continue          # deslocado ao longo do lado: só na orientação radial
        d = meia_pad + folga + meia
        cx2, cy2 = px + ux * d - uy * lateral, py + uy * d + ux * lateral
        P.por_centro(fp, cx2, cy2, rr, f)
        pp = P.posicao(_pads_de(fp)[pino][0])
        c = math.hypot(pp[0] - px, pp[1] - py)
        if melhor is None or c < melhor[0]:
            melhor = (c, (cx2, cy2, rr, f))
    return melhor[1]


def _pads_de(fp):
    out = {}
    for p in fp.Pads():
        out.setdefault(p.GetNumber(), []).append(p)
    return out


def _centro(fp):
    b = fp.GetBoundingBox(False, False)
    return pcbnew.ToMM(b.GetCenter().x), pcbnew.ToMM(b.GetCenter().y)


def _orientar(P, anc, fps):
    """Resolve rotações dadas como 'pN:dir' (pad N do lado dir) ou 'auto' (menor soma das
    distâncias aos pinos das outras peças fixas)."""
    fixas = [r for r, a in anc.items() if not isinstance(_rot(a), str)]
    # colocar primeiro as âncoras com rotação numérica, para 'auto' ter referências
    for r in fixas:
        P.colocar_ancora(fps[r], anc[r])
    for r, a in anc.items():
        rot = _rot(a)
        if not isinstance(rot, str):
            continue
        fp = fps[r]
        melhor = None
        for rr in (0, 90, 180, 270):
            P.colocar_ancora(fp, _com_rot(a, rr))
            if rot == 'auto':
                c = _custo_auto(P, r, fp, anc, fps, fixas)
            else:
                nums, d = rot[1:].split(':')
                pp = [P.posicao(_pads_de(fp)[n][0]) for n in nums.split(',')]
                px, py = sum(q[0] for q in pp) / len(pp), sum(q[1] for q in pp) / len(pp)
                cx_, cy_ = _centro(fp)
                cx_, cy_ = cx_ - P.OX, cy_ - P.OY
                c = {'esq': px - cx_, 'dir': cx_ - px, 'cima': py - cy_, 'baixo': cy_ - py}[d]
            if melhor is None or c < melhor[0]:
                melhor = (c, rr)
        anc[r] = _com_rot(a, melhor[1])
        P.colocar_ancora(fp, anc[r])
        fixas.append(r)


def _rot(a):
    return a[3] if a[0] == 'borda' else a[2]


def _com_rot(a, rr):
    if a[0] == 'borda':
        return (a[0], a[1], a[2], rr, a[4])
    return (a[0], a[1], rr, a[3])


def _custo_auto(P, ref, fp, anc, fps, fixas):
    redes = {}
    for r in fixas:
        for p in fps[r].Pads():
            n = p.GetNetname()
            if n and n not in P.ALIM and not P.curto(n).startswith(('GND', 'VISO')):
                redes.setdefault(n, []).append(P.posicao(p))
    c = 0.0
    for p in fp.Pads():
        n = p.GetNetname()
        if n in redes:
            x, y = P.posicao(p)
            c += min(math.hypot(x - qx, y - qy) for qx, qy in redes[n])
    return c
