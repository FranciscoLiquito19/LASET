"""Disposição da placa compacta: posições fixas das peças principais nas duas faces.

Lido por pcb.py (configurar). Coordenadas em mm a partir do canto superior esquerdo,
vistas de cima, também para as peças da face de baixo ('B').

Ideia geral (placa de 66 x 66 mm):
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

import pcbnew

TEXTO = None


def configurar(P, anc, fps):
    """Acrescenta as âncoras do lado lógico e define as zonas de potência em P (módulo pcb)."""
    global TEXTO
    W, H = P.W, P.H
    a = {}

    # Furos de fixação em cantos opostos do lado lógico
    a['H1'] = (3.6, 3.6, 0, 'F')

    # ---------------- andar de potência (face de cima) -----------------
    ux, uy = 22.6, 24.4
    U = lambda dx, dy: (ux + dx, uy + dy)
    a['J1'] = ('borda', 'cima', 16.0, 0, 'F')
    a['U1'] = (*U(0, 0), 90, 'F')                       # fila dos pinos de potência virada para cima
    a['Q1'] = (*U(-8.0, -8.0), 90, 'F')                 # buck alto: D (VIN) em cima, S (SW1) em baixo
    a['Q2'] = (*U(-9.5, -1.0), 180, 'F')                # buck baixo: S (GND) virado para o U1
    a['Q4'] = (*U(0.5, -9.0), 90, 'F')                  # boost baixo: D (SW2) em cima
    a['Q3'] = (*U(7.5, -8.5), 0, 'F')                   # boost alto: S (SW2) à esquerda, D (5V_PRE) à direita
    # condensadores de entrada junto ao dreno de Q1 e de saída junto ao dreno de Q3
    a['C1'] = (*U(-10.8, -13.7), 0, 'F')
    a['C2'] = (*U(-5.9, -13.7), 0, 'F')
    a['C108'] = (*U(-12.3, -9.5), 90, 'F')
    a['C11'] = (*U(12.4, -9.0), 90, 'F')
    a['C109'] = (*U(15.0, -9.0), 90, 'F')
    a['C111'] = (*U(8.0, -13.0), 0, 'F')
    a['R13'] = (*U(12.0, -2.2), 0, 'F')
    # face de baixo: bobine e resistência de medição por baixo dos MOSFET, cadeia de entrada
    a['L1'] = (*U(-1.2, -9.9), 'p1:esq', 'B')
    a['R10'] = (*U(-11.6, -11.0), 'p1:baixo', 'B')
    a['F1'] = (11.8, 2.4, 0, 'B')
    a['D1'] = (21.5, 3.8, 0, 'B')
    a['D2'] = (31.8, 3.8, 'p2:esq', 'B')
    a['C3'] = (43.0, 5.0, 0, 'B')

    # ---------------- Ethernet (face de cima) -----------------
    a['J3'] = ('borda', 'dir', 9.2, 0, 'F')             # abertura para a direita, pads à esquerda
    a['U4'] = (45.0, 23.5, 'auto', 'F')
    a['Y2'] = (45.0, 29.0, 0, 'F')

    # ---------------- conectores lógicos nos bordos -----------------
    a['J8'] = ('borda', 'dir', 25.5, 'p1,4:esq', 'F')
    a['J9'] = ('borda', 'dir', 39.3, 'p1,4:esq', 'F')
    a['J10'] = ('borda', 'esq', 37.6, 'p1,5:dir', 'F')
    a['J7'] = ('borda', 'esq', 37.6 - 14.0, 'p1,3:dir', 'F')

    # ---------------- microcontrolador (face de baixo) -----------------
    a['U3'] = (45.5, 30.5, 'auto', 'B')
    a['J2'] = (12.0, 30.0, 'auto', 'B')

    anc.update(a)
    _orientar(P, anc, fps)

    P.LM5177_AREA = (ux - 6.5, uy - 6.0, ux + 6.5, uy + 4.5)
    P.ILHAS_5V[:] = [P.ret(3.0, 8.5, 44.0, P.BARREIRA[0] - 0.5)]
    P.CHASSIS = None
    TEXTO = (30.0, P.BARREIRA[0] - 3.0, 'B')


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
