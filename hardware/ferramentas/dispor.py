"""Disposição das peças do gateway na placa de 70 x 70 mm (dois lados).

Uso (com o KiCad fechado):
  "C:/Program Files/KiCad/10.0/bin/python.exe" dispor.py ../laset_gateway.kicad_pcb

1. Põe as peças grandes nas posições da tabela FIXAS (lado, x, y, rotação).
2. Põe cada passivo o mais perto possível do pino a que pertence (tabela ANCORAS, ou o
   pino de sinal com a mesma rede), no lado indicado (por omissão em baixo), sem
   sobreposição de courtyards, fora das faixas de isolamento e, para as peças de um lado
   isolado (CAN1, CAN2, RS485, PWM), dentro da região desse lado.
3. Grava e imprime as distâncias pad a pad dos condensadores críticos.

Não mexe nas pistas (não há). As ligações fazem-se à mão no KiCad.
"""
import math
import sys
import pcbnew

mm, MM = pcbnew.FromMM, pcbnew.ToMM

# ---------------------------------------------------------------------------- peças fixas
# ref: (lado, x, y, rotação)   lado 'F' = cima, 'B' = baixo
FIXAS = {
    # mecânica e conectores (postos à mão no KiCad, 10/12/2026)
    'H1': ('F', 103.5, 103.5, 0), 'H2': ('F', 166.5, 166.5, 0),
    'J1': ('F', 103.5, 116, 90),
    'J8': ('F', 105.5, 131.5, 90), 'J9': ('F', 105.5, 146, 90), 'J12': ('F', 105.5, 160.5, 90),
    'J10': ('F', 117.5, 105.5, 0), 'J3': ('F', 160, 111.5, 90),
    'J6': ('F', 164.5, 132.5, 270), 'J11': ('F', 164.5, 148, 270),
    'J4': ('F', 116.5, 164.5, 180), 'J5': ('F', 133, 164.5, 180), 'J7': ('F', 152, 164.5, 180),
    'U5': ('F', 116.5, 150, 270), 'U6': ('F', 133, 150, 270),
    'U7': ('F', 149.5, 133, 0), 'U14': ('F', 149.5, 148, 0),
    'J13': ('B', 137.5, 105.5, 0),            # GPIO: lado de baixo (liberta o topo)
    # microcontrolador e Ethernet
    'U3': ('F', 134, 135, 180),               # pinos da Ethernet virados para o U4
    'U4': ('F', 147.8, 122.9, 270),           # LAN8742A: RMII para o MCU, MDI para o RJ45
    'Y2': ('F', 147.8, 116.5, 0),
    # potência: perna buck à esquerda do L1, perna boost à direita, LM5177 por baixo do L1
    'L1': ('F', 133, 108, 0),                 # LA à esquerda, SW2 à direita
    'R10': ('F', 121.7, 111.5, 0),            # SW1 (esq.) -> LA (dir.), junto ao pad LA do L1
    'Q2': ('F', 117.9, 118.4, 90),            # buck baixo: SW1 em cima, GND em baixo
    'Q1': ('F', 124.1, 118.4, 270),           # buck alto: SW1 em cima, VIN em baixo
    'C1': ('F', 121.0, 124.8, 180),           # entrada: VIN (Q1) | GND (Q2); 0,8 mm abaixo da porta do Q2 (via do LO1)
    'U1': ('F', 133, 119.5, 90),              # pinos de potência para cima, controlo para baixo
    'Q4': ('F', 144.2, 104.5, 180),           # boost baixo: SW2 à esquerda, GND à direita
    'Q3': ('F', 144.2, 110.5, 0),             # boost alto: SW2 à esquerda, 5V_PRE à direita
    'C11': ('F', 149.5, 107.5, 90),           # saída: 5V_PRE (Q3) | GND (Q4)
    'R13': ('F', 141.5, 118.5, 270),          # medição de saída: 5V_PRE em cima, +5V em baixo
    'C3': ('F', 115.3, 131.0, 0),             # 47 uF 100 V (alto): à esquerda do MCU
    'C14': ('F', 115.0, 139.5, 0),            # 100 uF +5V
    'U8': ('F', 146.5, 157.0, 0),             # RS232, junto ao J7
    # proteção da entrada em baixo, por baixo do J1/J8
    'F1': ('B', 104.6, 113.0, 90),
    'D1': ('B', 104.9, 124.0, 90),
    'D2': ('B', 113.6, 124.5, 0),
    'J2': ('B', 105.2, 145.5, 0),             # SWD por baixo do J9 (sinais lentos)
    # LED de estado: em cima, junto à borda de baixo, para se ver (saiu da faixa U1-U3, fase A 11/12/2026)
    'D3': ('F', 160.50, 167.50, 0), 'R21': ('F', 160.49, 165.60, 0),
    # fase A (11/12/2026): passivos de controlo do LM5177 fora de baixo do U3, em 0402 (R3-R8, C4-C6).
    # R6/C5 em cima (COMP); os outros em baixo, junto à via de cada pino (13-19 do U1)
    'R6': ('F', 137.40, 124.57, 0), 'C5': ('F', 139.40, 124.57, 0),
    'C6': ('B', 135.85, 123.30, 180), 'R8': ('B', 137.00, 124.50, 180), 'R7': ('B', 137.00, 125.60, 0),
    'R3': ('B', 132.25, 124.30, 180), 'R4': ('B', 130.30, 125.50, 180), 'R5': ('B', 133.90, 126.60, 180),
    'C4': ('B', 132.30, 125.50, 180),
    # terminações de 49,9 ohm à direita do U4 (RX em cima, TX em baixo) e C41 junto ao pino 9 do U4
    'R36': ('B', 151.85, 122.95, -90), 'R37': ('B', 153.45, 122.55, -90),
    'R34': ('B', 155.05, 123.10, 90), 'R35': ('B', 154.20, 125.45, 0),
    'C41': ('B', 144.91, 123.75, 0),
}

# Regiões dos lados isolados (as peças do domínio ficam dentro; as outras a >= 2,5 mm)
DOMINIOS = {
    'CAN1': ((109.6, 153.8, 123.4, 169.7), {'CANH1', 'CANL1', 'GND_CAN1', 'GNDISO_CAN1', 'VISOOUT1', 'VISO_CAN1', 'MID1', 'TL1'}),
    'CAN2': ((126.0, 153.8, 139.0, 169.7), {'CANH2', 'CANL2', 'GND_CAN2', 'GNDISO_CAN2', 'VISOOUT2', 'VISO_CAN2', 'MID2', 'TL2'}),
    '485': ((153.3, 126.3, 169.7, 140.2), {'RS485_A', 'RS485_B', 'GND_485', 'GNDISO_485', 'VISO_485', 'T485'}),
    'PWM': ((153.3, 142.7, 169.7, 158.2), {'GND_PWM', 'VISO_PWM', 'FALHA_ISO', 'PWM1_ISO', 'PWM2_ISO', 'PWM3_ISO',
                                           'PWM1_OUT', 'PWM2_OUT', 'PWM3_OUT'}),
}
ISOLADORES = {'U5', 'U6', 'U7', 'U14'}
# faixas de isolamento por baixo dos isoladores: sem peças nos dois lados
BARREIRAS = [(109.8, 146.4, 123.2, 153.7), (126.3, 146.4, 139.7, 153.7),
             (145.9, 126.3, 153.2, 139.7), (145.9, 142.5, 153.2, 153.5)]
# nada em baixo por baixo do L1 nem do corpo do RJ45 (a fila de pinos, y > 121, pode)
SEM_BAIXO = ['L1']
SEM_BAIXO_ZONAS = [(151.0, 99.4, 169.0, 121.0)]

# passivo: (peça, pino[, lado])  -> fica junto a esse pino. Sem entrada: pino de sinal
# com a mesma rede numa peça "principal" (U, Q, J, Y, L).
ANCORAS = {
    # STM32: um 100 nF por pino VDD, VCAP, VDDA, NRST, cristais, BOOT0, LED, SWD
    'C20': ('U3', '6'), 'C21': ('U3', '11'), 'C22': ('U3', '28'), 'C23': ('U3', '50'),
    'C24': ('U3', '73'), 'C26': ('U3', '75'), 'C27': ('U3', '100'),
    'C25': ('U3', '100'), 'C28': ('U3', '28'),
    'C34': ('U3', '48'), 'C35': ('U3', '98'),
    'C29': ('U3', '21'), 'C30': ('U3', '22'), 'C32': ('U3', '21'), 'C33': ('U3', '22'), 'FB1': ('U3', '22'),
    'C36': ('U3', '14'), 'Y1': ('U3', '12'), 'C37': ('Y1', '1'), 'C38': ('Y1', '3'),
    'Y3': ('U3', '8'), 'C39': ('Y3', '1'), 'C31': ('Y3', '2'),
    'R20': ('U3', '94'), 'JP6': ('U3', '94'), 'R21': ('D3', '2'),
    # LM5177: VCC, bootstrap, VIN, medição de corrente e passivos de controlo
    'C7': ('U1', '6'), 'C8': ('U1', '35'), 'C10': ('U1', '26'), 'C107': ('U1', '3'),
    'C9': ('U1', '37'), 'R11': ('U1', '37'), 'R12': ('U1', '38'),
    'R1': ('U1', '4'), 'R2': ('U1', '4'), 'R3': ('U1', '13'), 'R4': ('U1', '14'), 'R5': ('U1', '15'),
    'C4': ('U1', '16'), 'C6': ('U1', '18'), 'R6': ('U1', '18'), 'C5': ('R6', '2'),
    'R7': ('U1', '19'), 'R8': ('U1', '19'), 'R9': ('U1', '7'),
    'C108': ('Q1', '5'), 'C2': ('Q1', '5'),
    'R42': ('JP1', '1'), 'R44': ('JP2', '1'),
    'C109': ('Q3', '5'), 'C110': ('Q3', '5'), 'C111': ('Q3', '5'),
    'C12': ('R13', '2'), 'C13': ('R13', '2'),
    'U2': ('C14', '1'), 'L2': ('U2', '7'), 'C15': ('U2', '2'), 'C16': ('L2', '2'), 'R14': ('U2', '8'),
    'TP1': ('D2', '1'), 'TP2': ('C14', '1'), 'TP3': ('L2', '2'), 'TP4': ('C14', '2'),
    # LAN8742A
    'C40': ('U4', '1'), 'C41': ('U4', '9'), 'C42': ('U4', '19'), 'C48': ('J3', '3'), 'C49': ('J3', '8'),
    'C43': ('U4', '9'), 'C44': ('U4', '6'), 'C45': ('U4', '6'), 'C46': ('Y2', '1'), 'C47': ('Y2', '3'),
    'R94': ('U4', '14'), 'R30': ('U4', '24'), 'R38': ('C50', '1'),
    'R34': ('U4', '21'), 'R35': ('U4', '20'), 'R36': ('U4', '23'), 'R37': ('U4', '22'), 'C50': ('J3', 'SH'),
    # isoladores: alimentação dos dois lados
    'C60': ('U5', '3'), 'C61': ('U5', '3'), 'C62': ('U5', '4'), 'C63': ('U5', '4'),
    'C64': ('U5', '19'), 'C65': ('U5', '19'), 'C66': ('U5', '16'), 'C67': ('U5', '16'),
    'FB2': ('U5', '19'), 'FB3': ('U5', '18'),
    'C70': ('U6', '3'), 'C71': ('U6', '3'), 'C72': ('U6', '4'), 'C73': ('U6', '4'),
    'C74': ('U6', '19'), 'C75': ('U6', '19'), 'C76': ('U6', '16'), 'C77': ('U6', '16'),
    'FB4': ('U6', '19'), 'FB5': ('U6', '18'),
    'C80': ('U7', '2'), 'C81': ('U7', '8'), 'C82': ('U7', '12'), 'C83': ('U7', '12'),
    'C84': ('U7', '19'), 'C85': ('U7', '19'), 'FB6': ('U7', '16'),
    'C90': ('U8', '15'), 'C86': ('U8', '2'), 'C87': ('U8', '5'), 'C88': ('U8', '3'), 'C89': ('U8', '7'),
    'C103': ('U14', '1'), 'C104': ('U14', '7'), 'C105': ('U14', '16'), 'C106': ('U14', '16'),
    'C96': ('Q5', '2'),
}
# ordem: primeiro os que têm distância máxima exigida
PRIMEIRO = ['Y1', 'Y3', 'C37', 'C38', 'C39', 'C31', 'C12', 'C13', 'C34', 'C35', 'C20', 'C21', 'C22', 'C23', 'C24', 'C26', 'C27', 'C29', 'C30', 'Y1', 'Y3',
            'C7', 'C8', 'C10', 'C107', 'C9', 'R11', 'R12', 'C40', 'C41', 'C42', 'R34', 'R35', 'R36', 'R37', 'C46', 'C47', 'C44', 'C48', 'C49', 'C50', 'R38',
            'C60', 'C62', 'C64', 'C66', 'C70', 'C72', 'C74', 'C76', 'C80', 'C81', 'C82', 'C84',
            'C103', 'C104', 'C105', 'C106', 'C90', 'C86', 'C87', 'C88', 'C89']
PRINCIPAIS = ('U', 'Q', 'J', 'Y', 'L')
FOLGA = 0.1           # entre courtyards (mm)
BORDO = 0.3           # courtyard ao bordo (mm)
RAIO = 16.0           # procura até 16 mm do pino
_n = int(RAIO / 0.25)
CANDS = sorted(((i * 0.25, j * 0.25) for i in range(-_n, _n + 1) for j in range(-_n, _n + 1)),
               key=lambda v: v[0] ** 2 + v[1] ** 2)


def rede(pd):
    return pd.GetNetname().split('/')[-1]


def dominio(fp):
    if fp.GetReference() in ISOLADORES:
        return None
    nets = {rede(p) for p in fp.Pads()}
    for d, (_, conj) in DOMINIOS.items():
        if nets & conj:
            return d
    return None


def colocar(fp, lado, x, y, rot):
    if (lado == 'B') != fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))


def caixa(fp):
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
    return (MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))


def sobrepoe(a, b, folga=FOLGA):
    return a[0] < b[2] + folga and b[0] < a[2] + folga and a[1] < b[3] + folga and b[1] < a[3] + folga


def dist_caixas(a, b):
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy)


def pad_pos(fp, num):
    ps = [p for p in fp.Pads() if p.GetNumber() == num]
    if not ps:
        return None
    if num == 'SH':                    # blindagem do RJ45: o pad do lado de dentro da placa
        p = ps[0]
        return (MM(p.GetPosition().x), MM(p.GetPosition().y)), rede(p)
    return (sum(MM(p.GetPosition().x) for p in ps) / len(ps), sum(MM(p.GetPosition().y) for p in ps) / len(ps)), rede(ps[0])


def main(caminho):
    b = pcbnew.LoadBoard(caminho)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    for r, (lado, x, y, rot) in FIXAS.items():
        colocar(fps[r], lado, x, y, rot)
    ocup = {'F': [], 'B': []}
    for r in FIXAS:
        f = fps[r]
        ocup['B' if f.IsFlipped() else 'F'].append((caixa(f), r))
    def furos(f):
        for p in f.Pads():
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                bp = p.GetBoundingBox()
                yield (MM(bp.GetX()) - 0.3, MM(bp.GetY()) - 0.3, MM(bp.GetRight()) + 0.3, MM(bp.GetBottom()) + 0.3)
    for r in FIXAS:
        for c in furos(fps[r]):
            ocup['F'].append((c, r + '(furo)'))
            ocup['B'].append((c, r + '(furo)'))
    for r in SEM_BAIXO:
        ocup['B'].append((caixa(fps[r]), r + '(baixo)'))
    for z in SEM_BAIXO_ZONAS:
        ocup['B'].append((z, 'RJ45(baixo)'))
    for bar in BARREIRAS:
        ocup['F'].append((bar, 'barreira'))
        ocup['B'].append((bar, 'barreira'))

    por_colocar = [r for r in fps if r not in FIXAS]
    def nivel(r, vistos=()):
        a = ANCORAS.get(r)
        if not a or a[0] in FIXAS or a[0] in vistos:
            return 0
        return 1 + nivel(a[0], vistos + (r,))
    por_colocar.sort(key=lambda r: (PRIMEIRO.index(r) if r in PRIMEIRO else 999, nivel(r), r))
    falhas, dist = [], {}
    for r in por_colocar:
        f = fps[r]
        ancora = ANCORAS.get(r)
        if ancora:
            pa = pad_pos(fps[ancora[0]], ancora[1])
            alvo, rede_alvo = pa
        else:
            alvo = rede_alvo = None
            best = None
            for p in f.Pads():
                n = rede(p)
                if not n or n == 'GND' or n.startswith('unconnected'):
                    continue
                for g in fps.values():
                    if g is f or g.GetReference()[0] not in PRINCIPAIS or g.GetReference() not in FIXAS:
                        continue
                    for q in g.Pads():
                        if rede(q) == n:
                            d = 0 if n not in ('+3V3', '+5V') else 1
                            cand = (d, g.GetReference(), q)
                            if best is None or cand[:2] < best[:2]:
                                best = cand
            if best is None:
                falhas.append((r, 'sem âncora'))
                continue
            q = best[2]
            alvo, rede_alvo = (MM(q.GetPosition().x), MM(q.GetPosition().y)), rede(q)
        lado = 'B'
        if len(ancora or ()) > 2:
            lado = ancora[2]
        dom = dominio(f)
        regiao = DOMINIOS[dom][0] if dom else None
        melhor = None
        for rot in (0, 90, 180, 270):
            colocar(f, lado, 0, 0, rot)
            cx0 = caixa(f)
            # pad desta peça com a rede do alvo (ou o mais próximo do centro)
            offs = [(MM(p.GetPosition().x), MM(p.GetPosition().y)) for p in f.Pads() if rede(p) == rede_alvo] \
                or [(0.0, 0.0)]
            ox, oy = offs[0]
            for dx, dy in CANDS:
                d = math.hypot(dx, dy)
                if melhor and d >= melhor[0]:
                    break
                cx, cy = alvo[0] - ox + dx, alvo[1] - oy + dy
                c = (cx0[0] + cx, cx0[1] + cy, cx0[2] + cx, cx0[3] + cy)
                if c[0] < 100 + BORDO or c[1] < 100 + BORDO or c[2] > 170 - BORDO or c[3] > 170 - BORDO:
                    continue
                if regiao and not (c[0] >= regiao[0] and c[1] >= regiao[1] and c[2] <= regiao[2] and c[3] <= regiao[3]):
                    continue
                if not dom and any(dist_caixas(c, rg) < 2.5 for rg, _ in DOMINIOS.values()):
                    continue
                if any(sobrepoe(c, o) for o, _ in ocup[lado]):
                    continue
                melhor = (d, rot, cx, cy, c)
                break
        if not melhor:
            falhas.append((r, 'sem lugar'))
            colocar(f, 'B', 60, 60, 0)
            continue
        d, rot, cx, cy, c = melhor
        colocar(f, lado, cx, cy, rot)
        ocup[lado].append((c, r))
        for cf in furos(f):
            ocup['F'].append((cf, r + '(furo)'))
            ocup['B'].append((cf, r + '(furo)'))
        dist[r] = d
    pcbnew.SaveBoard(caminho, b)
    print('colocadas:', len(dist), ' falhas:', falhas)
    return b, fps


if __name__ == '__main__':
    main(sys.argv[1])
