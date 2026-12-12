"""Vias de massa e alimentação até aos planos interiores (só ACRESCENTA; não apaga nada).

Para cada pad de GND, das massas isoladas, de +3V3 ou de +5V que ainda não liga ao plano da
sua rede, procura uma via junto ao pad (a 0,1-0,6 mm do bordo) ligada por uma pista curta,
verifica as distâncias em todas as camadas e escolhe a posição que menos atrapalha os sinais
que ainda vão ser desenhados. O que não tem boa posição fica numa lista, para fazer à mão.

Trabalha em dois passos, para se poder rever antes de mexer na placa:
  propor  -> calcula numa cópia (zonas cheias, DRC para as linhas de ligação) e grava o plano
             em planos_vias/<etapa>.json; não toca na placa.
  aplicar -> acrescenta à placa as vias e pistas do plano (KiCad fechado!).
  vista   -> imagem ampliada de uma zona: pads, pistas, vias e linhas de ligação.

Uso (com o python do KiCad):
  python vias_planos.py propor  ../laset_gateway.kicad_pcb <etapa>
  python vias_planos.py aplicar ../laset_gateway.kicad_pcb <etapa>
  python vias_planos.py vista   ../laset_gateway.kicad_pcb x1 y1 x2 y2 saida.png [etapa]
"""
import fnmatch
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile

import pcbnew

CLI = r'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe'
PASTA_PLANOS = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'planos_vias')
F, B, I1, I2 = pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu
F_CRT, B_CRT = pcbnew.F_CrtYd, pcbnew.B_CrtYd
COBRE = (F, B, I1, I2)
NOME_CAMADA = {F: 'F', B: 'B'}

# Plano de cada rede: camadas interiores onde a via tem de cair dentro do cobre cheio da rede.
PLANO = {'GND': (I1,), '+3V3': (I2,), '+5V': (I2,),
         'GND_CAN1': (I1, I2), 'GND_CAN2': (I1, I2), 'GND_485': (I1, I2), 'GND_PWM': (I1, I2)}
# Tamanhos de via (diâmetro, furo) e larguras de pista a tentar, por ordem de preferência.
VIAS = {'+5V': [(0.8, 0.4), (0.6, 0.3)]}
VIA_OMISSAO = [(0.6, 0.3)]
PISTAS = {'+3V3': [0.5, 0.3, 0.25], '+5V': [1.0, 0.5]}
PISTA_OMISSAO = [0.3, 0.25]

# CI de passo fino: faixa de 1,5 mm à frente dos pinos de sinal fica livre para as saídas.
FINOS = ('U3', 'U4', 'U5', 'U6', 'U7', 'U14', 'U8', 'U1', 'U2')
FAIXA = 1.5
# Redes sensíveis (pares, barramentos, cristais): nenhuma via perto das suas linhas de ligação.
CRITICAS = ('TXP', 'TXN', 'RXP', 'RXN', 'ETH_*', 'REF_CLK_PHY', 'CANH?', 'CANL?', 'RS485_A',
            'RS485_B', 'OSC_IN', 'OSC_OUT', 'OSC32_IN', 'OSC32_OUT', 'XI', 'XO', 'TL?', 'MID?')
RESERVADA = (115.0, 100.0, 152.0, 127.0)        # andar de potência: etapa própria, no fim
ALCANCE_U3 = 5.5                               # alcance da pista em L do U3 (mm)
U3_CENTRO = (134.0, 135.0)                     # LQFP-100 14 x 14 mm, pinos até ±8,4 mm
U1_PINOS = (128.5 - 0.15, 116.64 - 0.74, 137.5 + 0.15, 122.36 + 0.74)
DIST_VIAS = 1.2                                  # centro a centro entre vias (canais livres)
MARGEM = 0.01

# Etapas: redes, regiões (x1, y1, x2, y2) onde estão os pads, e o que fica de fora.
ETAPAS = {
    'dominios': dict(redes=['GND_CAN1', 'GND_CAN2', 'GND_485', 'GND_PWM']),
    'mcu': dict(redes=['GND', '+3V3'], regioes=[(124.5, 125.5, 143.5, 145.5)], reservar=['U3'],
                via_em_pad='U3'),
    'ethernet': dict(redes=['GND', '+3V3'], regioes=[(140.0, 100.0, 170.0, 126.0)]),
    'resto': dict(redes=['GND', '+3V3', '+5V']),
    'potencia': dict(redes=['GND', '+3V3', '+5V'], regioes=[RESERVADA], reservada=True),
}


def mm(v):
    return v / 1e6


def nm(v):
    return int(round(v * 1e6))


def curto(n):
    return str(n).split('/')[-1]


def dentro(p, r):
    return r[0] <= p[0] <= r[2] and r[1] <= p[1] <= r[3]


# ---------------------------------------------------------------- geometria (mm, em Python)

def d_ponto_seg(p, a, b):
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / L))
    return math.hypot(p[0] - ax - t * dx, p[1] - ay - t * dy)


def cruzam(a, b, c, d):
    def o(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return o(a, b, c) * o(a, b, d) < 0 and o(c, d, a) * o(c, d, b) < 0


def d_seg_seg(a, b, c, d):
    if cruzam(a, b, c, d):
        return 0.0
    return min(d_ponto_seg(a, c, d), d_ponto_seg(b, c, d), d_ponto_seg(c, a, b), d_ponto_seg(d, a, b))


def interior(p, pts):
    x, y = p
    n, ins = len(pts), False
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        if (y1 > y) != (y2 > y) and x < (x2 - x1) * (y - y1) / (y2 - y1) + x1:
            ins = not ins
    return ins


class Obst:
    """Obstáculo: polígono(s) ou círculo, numa ou mais camadas, de uma rede."""
    __slots__ = ('rede', 'camadas', 'polys', 'circ', 'bb', 'tipo', 'dono', 'folga')

    def __init__(self, rede, camadas, tipo, dono='', polys=None, circ=None, folga=None):
        self.rede, self.camadas, self.tipo, self.dono, self.folga = rede, set(camadas), tipo, dono, folga
        self.polys, self.circ = polys or [], circ
        if circ:
            x, y, r = circ
            self.bb = (x - r, y - r, x + r, y + r)
        else:
            xs = [p[0] for q in self.polys for p in q]
            ys = [p[1] for q in self.polys for p in q]
            self.bb = (min(xs), min(ys), max(xs), max(ys))

    def d_ponto(self, p):
        if self.circ:
            return max(0.0, math.hypot(p[0] - self.circ[0], p[1] - self.circ[1]) - self.circ[2])
        m = 1e9
        for q in self.polys:
            if interior(p, q):
                return 0.0
            for i in range(len(q)):
                m = min(m, d_ponto_seg(p, q[i], q[(i + 1) % len(q)]))
        return m

    def d_seg(self, a, b):
        if self.circ:
            return max(0.0, d_ponto_seg(self.circ[:2], a, b) - self.circ[2])
        m = 1e9
        for q in self.polys:
            if interior(a, q) or interior(b, q):
                return 0.0
            for i in range(len(q)):
                m = min(m, d_seg_seg(a, b, q[i], q[(i + 1) % len(q)]))
        return m


def polys_de(sps):
    res = []
    for i in range(sps.OutlineCount()):
        o = sps.Outline(i)
        res.append([(mm(o.CPoint(j).x), mm(o.CPoint(j).y)) for j in range(o.PointCount())])
    return res


class Grelha:
    """Índice espacial simples (células de 2 mm)."""
    def __init__(self):
        self.c = {}

    def por(self, o):
        x1, y1, x2, y2 = o.bb
        for i in range(int(x1 // 2), int(x2 // 2) + 1):
            for j in range(int(y1 // 2), int(y2 // 2) + 1):
                self.c.setdefault((i, j), []).append(o)

    def perto(self, x1, y1, x2, y2):
        vistos = set()
        for i in range(int(x1 // 2), int(x2 // 2) + 1):
            for j in range(int(y1 // 2), int(y2 // 2) + 1):
                for o in self.c.get((i, j), ()):
                    if id(o) not in vistos:
                        vistos.add(id(o))
                        yield o


# ---------------------------------------------------------------- DRC numa cópia

def copia_cheia(placa):
    """Cópia da placa com as zonas cheias e o JSON do DRC (linhas de ligação por fazer)."""
    pasta = tempfile.mkdtemp(prefix='vias_')
    base = os.path.splitext(placa)[0]
    copia = os.path.join(pasta, 'placa.kicad_pcb')
    shutil.copy(placa, copia)
    shutil.copy(base + '.kicad_pro', os.path.join(pasta, 'placa.kicad_pro'))
    saida = os.path.join(pasta, 'drc.json')
    subprocess.run([CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '--format', 'json',
                    '--severity-all', '-o', saida, copia], capture_output=True)
    with open(saida, encoding='utf-8') as f:
        return copia, json.load(f)


def ligacoes(drc):
    """Linhas de ligação por fazer: (rede, (x1, y1), (x2, y2))."""
    res = []
    for u in drc['unconnected_items']:
        a, b = u['items'][:2]
        rede = a['description'].split('[')[1].split(']')[0] if '[' in a['description'] else '?'
        res.append((curto(rede), (a['pos']['x'], a['pos']['y']), (b['pos']['x'], b['pos']['y'])))
    return res


def critica(rede):
    return any(fnmatch.fnmatch(rede, p) for p in CRITICAS)


# ---------------------------------------------------------------- contexto da placa

class Placa:
    def __init__(self, b, drc):
        self.b = b
        b.BuildConnectivity()
        self.con = b.GetConnectivity()
        self.ds = b.GetDesignSettings()
        self.g = Grelha()
        self.furos = []            # (x, y, raio do furo, rede)
        self.vias = []             # (x, y, rede)
        self.zonas = [z for z in b.Zones() if not z.GetIsRuleArea()]
        self.regras = [z for z in b.Zones() if z.GetIsRuleArea()]
        self.rats = ligacoes(drc)
        self.cache_folga = {}
        self.fps = list(b.GetFootprints())
        self.courtyards = []
        for fp in self.fps:
            for lado in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                cy = fp.GetCourtyard(lado)
                if cy.OutlineCount():
                    bb = cy.BBox()
                    self.courtyards.append((fp, (mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()),
                                                 mm(bb.GetBottom())), cy))
        self.ics = [(fp, mm(fp.GetPosition().x), mm(fp.GetPosition().y)) for fp in self.fps if len(fp.Pads()) >= 8]
        self._obstaculos()
        contorno = pcbnew.SHAPE_POLY_SET()
        b.GetBoardPolygonOutlines(contorno, False)
        self.bordo = polys_de(contorno)

    def folga(self, r1, r2):
        def de(r):
            if r not in self.cache_folga:
                n = self.b.FindNet(r) if r else None
                nome = n.GetNetname() if n else ''
                self.cache_folga[r] = mm(self.ds.m_NetSettings.GetEffectiveNetClass(nome).GetClearance()) if nome else 0.15
            return self.cache_folga[r]
        return max(de(r1), de(r2), 0.15) + MARGEM

    def _obstaculos(self):
        b = self.b
        for fp in self.fps:
            for p in fp.Pads():
                rede = str(p.GetNetname())
                for l in COBRE:
                    if p.IsOnLayer(l) and p.GetAttribute() != pcbnew.PAD_ATTRIB_NPTH or \
                            (p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH and l in (F, B) and p.IsOnLayer(l)):
                        sp = pcbnew.SHAPE_POLY_SET()
                        p.TransformShapeToPolygon(sp, l, 0, nm(0.005), pcbnew.ERROR_OUTSIDE)
                        if sp.OutlineCount():
                            smd = p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
                            self.g.por(Obst(rede, [l], 'pad' if smd else 'pad_tht',
                                            fp.GetReference() + '.' + p.GetNumber(), polys_de(sp)))
                if p.HasHole():
                    ds = p.GetDrillSize()
                    self.furos.append((mm(p.GetPosition().x), mm(p.GetPosition().y), mm(min(ds.x, ds.y)) / 2,
                                       rede if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else None))
        for t in b.GetTracks():
            rede = str(t.GetNetname())
            if t.Type() == pcbnew.PCB_VIA_T:
                x, y = mm(t.GetPosition().x), mm(t.GetPosition().y)
                self.g.por(Obst(rede, COBRE, 'via', circ=(x, y, mm(t.GetWidth(F)) / 2)))
                self.furos.append((x, y, mm(t.GetDrillValue()) / 2, rede))
                self.vias.append((x, y, rede))
            else:
                sp = pcbnew.SHAPE_POLY_SET()
                t.TransformShapeToPolygon(sp, t.GetLayer(), 0, nm(0.005), pcbnew.ERROR_OUTSIDE)
                self.g.por(Obst(rede, [t.GetLayer()], 'pista', polys=polys_de(sp)))
        for z in self.zonas:                       # zonas de cobre em F/B (potência)
            for l in (F, B):
                if z.GetLayerSet().Contains(l):
                    self.g.por(Obst(str(z.GetNetname()), [l], 'zona', z.GetZoneName(),
                                    polys=polys_de(z.Outline()), folga=mm(z.GetLocalClearance() or 0) or 0.3))
        for z in self.regras:
            ls = [l for l in COBRE if z.GetLayerSet().Contains(l)]
            if z.GetDoNotAllowVias():
                self.g.por(Obst(None, COBRE, 'proibido_via', z.GetZoneName(), polys=polys_de(z.Outline())))
            if z.GetDoNotAllowTracks():
                self.g.por(Obst(None, ls, 'proibido_pista', z.GetZoneName(), polys=polys_de(z.Outline())))
        # faixas de saída dos CI de passo fino (só os pinos de sinal)
        for fp in self.fps:
            if fp.GetReference() not in FINOS:
                continue
            cx, cy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
            for p in fp.Pads():
                rede = str(p.GetNetname())
                if not rede or curto(rede).startswith('unconnected') or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    continue
                bb = p.GetBoundingBox()
                x1, y1, x2, y2 = mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom())
                px, py = (x1 + x2) / 2, (y1 + y2) / 2
                if math.hypot(px - cx, py - cy) < 1.0:      # pad central
                    continue
                dx, dy = px - cx, py - cy
                if abs(dx) >= abs(dy):
                    x1, x2 = (x1, x2 + FAIXA) if dx > 0 else (x1 - FAIXA, x2)
                else:
                    y1, y2 = (y1, y2 + FAIXA) if dy > 0 else (y1 - FAIXA, y2)
                self.g.por(Obst(rede, [camada_pad(p)] if camada_pad(p) is not None else (F, B), 'faixa',
                                fp.GetReference() + '.' + p.GetNumber(),
                                polys=[[(x1, y1), (x2, y1), (x2, y2), (x1, y2)]]))

    # -- testes de uma via e de uma pista
    def via_ok(self, x, y, r, rf, rede, extra=(), plano=True, folga_min=0.0, ignorar_pad=None):
        """ignorar_pad: via-em-pad centrada nesse pad; o círculo de 1 mm das reservas não se aplica
        (a via não ocupa espaço que o pad já não ocupe), mas a via e o caminho reservados sim."""
        """None se a via cabe; senão o motivo."""
        for q in self.bordo:
            if not interior((x, y), q):
                return 'fora da placa'
            for i in range(len(q)):
                if d_ponto_seg((x, y), q[i], q[(i + 1) % len(q)]) < r + 0.5:
                    return 'bordo'
        if dentro((x, y), RESERVADA) and not self.reservada:
            return 'zona reservada'
        if dentro((x, y), (U1_PINOS[0] - 2, U1_PINOS[1] - 2, U1_PINOS[2] + 2, U1_PINOS[3] + 2)):
            return 'a menos de 2 mm dos pinos do U1'
        for o in list(self.g.perto(x - 3, y - 3, x + 3, y + 3)) + list(extra):
            if o.tipo == 'proibido_via':
                if o.d_ponto((x, y)) < r + MARGEM:
                    return 'área proibida ' + o.dono
                continue
            if o.tipo == 'proibido_pista':
                continue
            if o.tipo == 'reserva':
                if o.rede != rede and ignorar_pad is None and o.d_ponto((x, y)) < r:
                    return 'lugar reservado para a via de ' + o.dono
                continue
            if o.tipo == 'reserva_pista':
                if o.rede != rede and o.d_ponto((x, y)) < r + FOLGA_SINAL:
                    return 'no caminho reservado para ' + o.dono
                continue
            if o.tipo == 'faixa':
                if o.rede != rede and o.d_ponto((x, y)) < r:
                    return 'faixa de saída do ' + o.dono
                continue
            if o.rede == rede:
                if o.tipo == 'pad' and o.dono != ignorar_pad and o.d_ponto((x, y)) < r + 0.05:
                    return 'via em cima do pad ' + o.dono
                continue
            fo = max(self.folga(rede, o.rede), o.folga or 0, folga_min)
            if o.d_ponto((x, y)) < r + fo:
                return f'perto de {o.tipo} {o.dono or curto(o.rede)}'
        for fx, fy, fr, frede in self.furos:
            d = math.hypot(x - fx, y - fy)
            if d < rf + fr + 0.5 + MARGEM:
                return 'furo a furo'
            if frede != rede and d < r + fr + 0.25 + MARGEM:
                return 'cobre ao furo'
        for vx, vy, vrede in self.vias:
            if math.hypot(x - vx, y - vy) < DIST_VIAS:
                return 'muito perto de outra via'
        for l in (PLANO[curto(rede)] if plano else ()):
            for ang in [None] + list(range(0, 360, 45)):
                px, py = (x, y) if ang is None else (x + (r + 0.15) * math.cos(math.radians(ang)),
                                                     y + (r + 0.15) * math.sin(math.radians(ang)))
                if not any(curto(z.GetNetname()) == curto(rede) and z.GetLayerSet().Contains(l) and
                           z.HitTestFilledArea(l, pcbnew.VECTOR2I(nm(px), nm(py))) for z in self.zonas):
                    return 'fora do plano ' + self.b.GetLayerName(l)
        return None

    def pista_ok(self, a, b_, w, l, rede, extra=()):
        x1, x2 = min(a[0], b_[0]), max(a[0], b_[0])
        y1, y2 = min(a[1], b_[1]), max(a[1], b_[1])
        for o in list(self.g.perto(x1 - 3, y1 - 3, x2 + 3, y2 + 3)) + list(extra):
            if l not in o.camadas or o.tipo == 'proibido_via':
                continue
            if o.tipo == 'proibido_pista':
                if o.d_seg(a, b_) < w / 2:
                    return 'área proibida'
                continue
            if o.tipo == 'reserva':
                continue                          # o círculo de 1 mm só proíbe vias
            if o.tipo == 'reserva_pista':
                if o.rede != rede and o.d_seg(a, b_) < w / 2 + FOLGA_SINAL:
                    return 'pista no caminho reservado para ' + o.dono
                continue
            if o.tipo == 'faixa':
                if o.rede != rede and o.d_seg(a, b_) < w / 2:
                    return 'faixa de saída do ' + o.dono
                continue
            if o.rede == rede:
                continue
            fo = max(self.folga(rede, o.rede), o.folga or 0)
            if o.d_seg(a, b_) < w / 2 + fo:
                return f'pista perto de {o.tipo} {o.dono or curto(o.rede)}'
        for fx, fy, fr, frede in self.furos:
            if frede != rede and d_ponto_seg((fx, fy), a, b_) < w / 2 + fr + 0.25 + MARGEM:
                return 'pista perto de furo'
        return None

    reservada = False


# ---------------------------------------------------------------- vias dos sinais primeiro

PRIORIDADE = ('ETH_REF_CLK', 'OSC_IN', 'OSC32_IN', 'OSC32_OUT', 'VCAP')
RAIO_RESERVA = 1.0           # nenhuma via de massa/alimentação dentro deste círculo
DIST_SINAIS = 0.8            # entre vias de sinal reservadas: 0,6 + 0,2 (e furo a furo 0,5)
LARG_SINAL = 0.2
FOLGA_SINAL = 0.2            # a mesma do lugares_vias.py


def caminho_sinal(ponta, eixo, V):
    """Caminho previsto de um sinal: a direito pela faixa do pino e depois a 45 graus até V."""
    al = (V[0] - ponta[0]) * eixo[0] + (V[1] - ponta[1]) * eixo[1]
    e = eixo if al >= 0 else (-eixo[0], -eixo[1])
    t = (-e[1], e[0])
    al = abs(al)
    lat = (V[0] - ponta[0]) * t[0] + (V[1] - ponta[1]) * t[1]
    reta = al - abs(lat)
    if reta <= 0:
        return [(ponta, V)]
    P1 = (ponta[0] + e[0] * reta, ponta[1] + e[1] * reta)
    return [(ponta, P1)] + ([(P1, V)] if abs(lat) > 1e-3 else [])


def reservar(pl, refs):
    """Reserva, para cada pino de sinal que liga a um pad do lado oposto perto do CI, o melhor
    lugar para a sua via (a <= 1 mm da ponta do pino, se der) e marca um círculo de 1 mm de raio
    onde as vias e pistas de massa/alimentação não podem entrar."""
    pedidos, faixas_alim = [], []
    for ref in refs:
        ci = pl.b.FindFootprintByReference(ref)
        # faixas de entrada dos pinos de massa/alimentação (da ponta do pino 2,5 mm para dentro)
        fx_, fy_ = mm(ci.GetPosition().x), mm(ci.GetPosition().y)
        for q in ci.Pads():
            if curto(q.GetNetname()) in PLANO:
                qx, qy = mm(q.GetPosition().x), mm(q.GetPosition().y)
                if math.hypot(qx - fx_, qy - fy_) < 1.0:
                    continue
                ex, ey = ((math.copysign(1, fx_ - qx), 0.0) if abs(fx_ - qx) > abs(fy_ - qy)
                          else (0.0, math.copysign(1, fy_ - qy)))
                faixas_alim.append(((qx + 0.75 * ex, qy + 0.75 * ey), (qx + 3.25 * ex, qy + 3.25 * ey)))
        lado = B if ci.IsFlipped() else F
        oposto = F if lado == B else B
        zona = ci.GetCourtyard(B_CRT if lado == B else F_CRT).BBox()
        zona.Inflate(pcbnew.FromMM(1.0))
        cx, cy = mm(ci.GetPosition().x), mm(ci.GetPosition().y)
        for p in ci.Pads():
            n = str(p.GetNetname())
            if not n or curto(n).startswith('unconnected') or curto(n) in PLANO:
                continue
            destinos = [q for fp in pl.fps if fp.GetReference() != ref for q in fp.Pads()
                        if str(q.GetNetname()) == n and q.IsOnLayer(oposto) and not q.IsOnLayer(lado)
                        and zona.Contains(q.GetPosition())]
            if not destinos:
                continue
            x, y = mm(p.GetPosition().x), mm(p.GetPosition().y)
            dx, dy = cx - x, cy - y
            ponta = (x + math.copysign(0.75, dx), y) if abs(dx) > abs(dy) else (x, y + math.copysign(0.75, dy))
            eixo = (math.copysign(1, dx), 0.0) if abs(dx) > abs(dy) else (0.0, math.copysign(1, dy))
            alvo = min(((mm(q.GetPosition().x), mm(q.GetPosition().y)) for q in destinos),
                       key=lambda t: math.hypot(t[0] - ponta[0], t[1] - ponta[1]))
            pedidos.append((ref + '.' + p.GetNumber(), n, ponta, alvo, p, eixo))
    feitas = []

    def lugares(ped):
        nome, n, ponta, alvo, p, eixo = ped
        res = []
        for i in range(-30, 31):
            for j in range(-30, 31):
                vx, vy = ponta[0] + i * 0.1, ponta[1] + j * 0.1
                d = math.hypot(vx - ponta[0], vy - ponta[1])
                if d < 0.45 or d > 3.0:
                    continue
                if any(math.hypot(vx - fx, vy - fy) < DIST_SINAIS for _, _, (fx, fy) in feitas):
                    continue
                if pl.via_ok(vx, vy, 0.3, 0.15, n, plano=False, folga_min=FOLGA_SINAL):
                    continue
                # de preferência na faixa do próprio pino (para não tapar a entrada dos vizinhos)
                lat = abs((vx - ponta[0]) * -eixo[1] + (vy - ponta[1]) * eixo[0])
                sc = d + 4 * max(0.0, lat - 0.15) + 0.1 * math.hypot(vx - alvo[0], vy - alvo[1])
                # não tapar a entrada de um pino de massa/alimentação vizinho
                if any(d_ponto_seg((vx, vy), a_, b_) < 0.3 + 0.2 + 0.15 for a_, b_ in faixas_alim):
                    sc += 6
                # o caminho do sinal não deve atravessar a faixa de um pino de massa/alimentação
                for c1, c2 in caminho_sinal(ponta, eixo, (vx, vy)):
                    if any(d_seg_seg(c1, c2, a_, b_) < LARG_SINAL / 2 + 0.2 + 0.15 for a_, b_ in faixas_alim):
                        sc += 6
                        break
                res.append((sc, d, (vx, vy)))
        return res
    # prioridade do guia; depois os que têm menos lugares
    contagem = {ped[0]: len(lugares(ped)) for ped in pedidos}
    pedidos.sort(key=lambda ped: (min([i for i, k in enumerate(PRIORIDADE) if curto(ped[1]) == k] or [99]),
                                  contagem[ped[0]]))
    resumo = []
    for ped in pedidos:
        nome, n, ponta, alvo, p, eixo = ped
        # dois pinos da mesma rede (ex.: VDDA 21 e 22) usam uma só via, se já há uma a <= 1,5 mm
        mesma = [f for f in feitas if f[1] == n and math.hypot(f[2][0] - ponta[0], f[2][1] - ponta[1]) <= 2.5]
        if mesma:
            resumo.append({'pino': nome, 'rede': curto(n), 'lugar': [round(c, 2) for c in mesma[0][2]],
                           'partilha_com': mesma[0][0]})
            print(f'  reserva {nome:7s} {curto(n):11s} usa a mesma via que {mesma[0][0]}')
            continue
        ls = lugares(ped)
        if not ls:
            resumo.append({'pino': nome, 'rede': curto(n), 'lugar': None})
            print(f'  RESERVA: {nome} {curto(n)} já não tem lugar para a via!')
            continue
        perto = [l_ for l_ in ls if l_[1] <= 1.0]
        sc, d, (vx, vy) = min(perto or ls)
        feitas.append((nome, n, (vx, vy)))
        dono = nome + ' ' + curto(n)
        pl.g.por(Obst(n, COBRE, 'reserva', dono, circ=(vx, vy, RAIO_RESERVA)))
        # caminho previsto do sinal: a via (todas as camadas) e a pista curta ponta do pino -> via
        pl.g.por(Obst(n, COBRE, 'reserva_pista', dono, circ=(vx, vy, 0.3)))
        lado_p = F if camada_pad(p) is None else camada_pad(p)
        for c1, c2 in caminho_sinal(ponta, eixo, (vx, vy)):
            o_ = pista_obst(c1, c2, LARG_SINAL, lado_p, n)
            o_.tipo, o_.dono = 'reserva_pista', dono
            pl.g.por(o_)
        resumo.append({'pino': nome, 'rede': curto(n), 'lugar': [round(vx, 2), round(vy, 2)],
                       'dist_ponta': round(d, 2)})
        print(f'  reserva {nome:7s} {curto(n):11s} via de sinal em ({vx:.2f}, {vy:.2f}), '
              f'a {d:.1f} mm da ponta do pino{"" if d <= 1.0 else "  (mais de 1 mm!)"}')
    return resumo


# ---------------------------------------------------------------- pads por ligar

def ligado_ao_plano(pl, pad):
    vistos, fila, grupo = set(), [pad], []
    while fila:
        it = fila.pop()
        k = it.m_Uuid.AsString()
        if k in vistos:
            continue
        vistos.add(k)
        if it.Type() == pcbnew.PCB_ZONE_T:
            return True, grupo
        if it.Type() == pcbnew.PCB_PAD_T:
            grupo.append(it)
        fila.extend(pl.con.GetConnectedItems(it))
    return False, grupo


def pads_da_etapa(pl, et):
    regioes = et.get('regioes')
    vistos, res = set(), []
    for fp in pl.fps:
        for p in fp.Pads():
            rede = curto(p.GetNetname())
            if rede not in et['redes']:
                continue
            pos = (mm(p.GetPosition().x), mm(p.GetPosition().y))
            if regioes and not any(dentro(pos, r) for r in regioes):
                continue
            if not et.get('reservada') and dentro(pos, RESERVADA):
                continue
            k = p.m_Uuid.AsString()
            if k in vistos:
                continue
            lig, grupo = ligado_ao_plano(pl, p)
            for g in grupo:
                vistos.add(g.m_Uuid.AsString())
            if not lig:
                res.append((p, grupo))
    return res


def camada_pad(p):
    """Camada de cobre de um pad SMD (F ou B); None para pads com furo."""
    if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
        return None
    return B if p.IsOnLayer(B) and not p.IsOnLayer(F) else F


def nome_pad(p):
    return p.GetParentFootprint().GetReference() + '.' + p.GetNumber()


# ---------------------------------------------------------------- candidatos e pontuação

def marco(pad):
    """Referencial do pad: centro, meias-dimensões e conversões local <-> placa."""
    ang = math.radians(pad.GetOrientation().AsDegrees())
    ca, sa = math.cos(ang), math.sin(ang)
    cx, cy = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
    tam = pad.GetSize(F if camada_pad(pad) is None else camada_pad(pad))
    sx, sy = mm(tam.x) / 2, mm(tam.y) / 2

    def glob(u, v):           # local -> placa (rotação do KiCad, com y para baixo)
        return (cx + u * ca + v * sa, cy - u * sa + v * ca)

    def loc(x, y):            # placa -> local
        dx, dy = x - cx, y - cy
        return (dx * ca - dy * sa, dx * sa + dy * ca)
    return cx, cy, sx, sy, glob, loc


def candidatos(pl, pad, r):
    """Posições de via à volta do pad: (via, âncora no pad, folga ao bordo do pad)."""
    fp = pad.GetParentFootprint()
    cx, cy, sx, sy, glob, _ = marco(pad)

    u3 = fp.GetReference() == 'U3'
    folgas = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6] + ([0.8, 1.0, 1.2, 1.5, 1.8, 2.1] if u3 else [])
    res = []
    for g in folgas:
        d = g + r
        for su in (1, -1):        # lados u
            for v in frange(-sy, sy):
                res.append((glob(su * (sx + d), v), (su, 0, v), g))
        for sv in (1, -1):        # lados v
            for u in frange(-sx, sx):
                res.append((glob(u, sv * (sy + d)), (0, sv, u), g))
        if not u3:
            for su in (1, -1):
                for sv in (1, -1):
                    k = d / math.sqrt(2)
                    res.append((glob(su * (sx + k), sv * (sy + k)), (su, sv, None), g))
    out = []
    for via, (su, sv, t), g in res:
        out.append((via, (su, sv, t), g, (sx, sy, glob)))
    if u3:                        # U3: só para dentro, a direito a partir do pino
        fx, fy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
        out = [c for c in out if (c[0][0] - cx) * (fx - cx) + (c[0][1] - cy) * (fy - cy) > 0
               and (abs(c[0][0] - cx) < 0.01 or abs(c[0][1] - cy) < 0.01)]
    return out


def frange(a, b, passo=0.1):
    """Valores simétricos de a (= -b) a b, sempre com o 0 (o centro do lado do pad)."""
    res, k = [0.0], 1
    while k * passo <= b + 1e-9:
        res += [k * passo, -k * passo]
        k += 1
    if b > 1e-9 and abs(res[-2] - b) > 0.02:
        res += [b, -b]
    return res


def ancora(c, w):
    """Ponto no pad de onde sai a pista (dentro do pad, a w/2 do bordo)."""
    via, (su, sv, t), g, (sx, sy, glob) = c
    hu, hv = max(sx - w / 2, 0), max(sy - w / 2, 0)
    if t is None:
        return glob(su * hu, sv * hv)
    if su:
        return glob(su * hu, max(-hv, min(hv, t)))
    return glob(max(-hu, min(hu, t)), sv * hv)


def pontuacao(pl, pad, via, anc, g, rede, rats):
    s = 0.6 * g + 0.4 * math.hypot(via[0] - anc[0], via[1] - anc[1])
    x, y = via
    fp = pad.GetParentFootprint()
    px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
    fx, fy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    u3 = fp.GetReference() == 'U3'
    for o in pl.g.perto(x - 1.5, y - 1.5, x + 1.5, y + 1.5):
        if o.tipo.startswith('pad') and o.rede != rede:
            d = o.d_ponto(via)
            if d < 1.3:
                s += (1.3 - d) * 1.5
    sob_u3 = max(abs(x - U3_CENTRO[0]), abs(y - U3_CENTRO[1])) < 6.9
    for rr, a, b in rats:
        if rr == curto(rede):
            continue
        # por baixo do corpo do U3 as linhas que partem de um pino do U3 não são o caminho real
        # (os sinais saem para fora; os que vão a peças por baixo do corpo estão nas reservas)
        if sob_u3 and any(6.9 <= max(abs(e[0] - U3_CENTRO[0]), abs(e[1] - U3_CENTRO[1])) <= 8.6 for e in (a, b)):
            continue
        d = d_ponto_seg(via, a, b)
        if critica(rr):
            if d < 0.3 + 0.3:
                return None, 'tapava a ligação de ' + rr
            if d < 1.3:
                s += (1.3 - d) * 6
        elif d < 0.9:
            s += (0.9 - d) * 3
    for o in pl.g.perto(x - 2.5, y - 2.5, x + 2.5, y + 2.5):
        if o.tipo == 'reserva':
            d = math.hypot(x - o.circ[0], y - o.circ[1])
            if d < 2.5:
                s += (2.5 - d) * 1.5             # deixar espaço à volta das vias de sinal
    if not u3:
        if (x - px) * (px - fx) + (y - py) * (py - fy) < -1e-6 and len(fp.Pads()) > 1:
            s += 1.5                                   # para dentro do próprio componente
        for o, bb, cy in pl.courtyards:
            if o is fp or not (bb[0] <= x <= bb[2] and bb[1] <= y <= bb[3]):
                continue
            if cy.Contains(pcbnew.VECTOR2I(nm(x), nm(y))):
                s += 4 if o.GetReference() in FINOS else 1
        if len(fp.Pads()) <= 3:                        # desacoplamento: afastado do CI
            ics = [(o, ox, oy) for o, ox, oy in pl.ics if o is not fp]
            if ics:
                ic, icx, icy = min(ics, key=lambda t: math.hypot(t[1] - px, t[2] - py))
                if math.hypot(icx - px, icy - py) < 8:
                    s += 1.0 * (math.hypot(icx - px, icy - py) - math.hypot(icx - x, icy - y))
    return s, None


def para_dentro_u3(pad, x, y):
    """Pinos do U3 (LQFP, sem pad central): a via só pode ficar para dentro, por baixo do corpo."""
    fp = pad.GetParentFootprint()
    if fp.GetReference() != 'U3':
        return True
    cx, cy = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
    fx, fy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    return (x - cx) * (fx - cx) + (y - cy) * (fy - cy) > 0 and \
        max(abs(x - fx), abs(y - fy)) < max(abs(cx - fx), abs(cy - fy)) - 0.7


def partilha(pl, pad, vx, vy, vr, larguras, l, extra):
    """Pista do pad até uma via da mesma rede que já está a <= 0,6 mm do bordo do pad."""
    if not para_dentro_u3(pad, vx, vy):
        return None
    cx, cy, sx, sy, glob, loc = marco(pad)
    u, v = loc(vx, vy)
    du, dv = max(0.0, abs(u) - sx), max(0.0, abs(v) - sy)
    g = math.hypot(du, dv) - vr
    if not (0.05 <= g <= 0.6):
        return None
    for w in larguras:
        hu, hv = max(sx - w / 2, 0), max(sy - w / 2, 0)
        a = glob(max(-hu, min(hu, u)), max(-hv, min(hv, v)))
        if not pl.pista_ok(a, (vx, vy), w, l, pad.GetNetname(), extra):
            return [(l, a, (vx, vy), w)]
    return None


def caixa(p):
    bb = p.GetBoundingBox()
    return mm(bb.GetX()), mm(bb.GetY()), mm(bb.GetRight()), mm(bb.GetBottom())


def d_caixas(a, b):
    return math.hypot(max(0.0, a[0] - b[2], b[0] - a[2]), max(0.0, a[1] - b[3], b[1] - a[3]))


def ponte(pl, pad, outro, larguras, l, extra, maximo=1.1):
    """Pista direita (horizontal ou vertical) de pad a pad da mesma rede, se o intervalo for curto."""
    if 'U3' in (pad.GetParentFootprint().GetReference(), outro.GetParentFootprint().GetReference()):
        return None                          # nada de pontes entre pinos de passo 0,5 mm
    a, b = caixa(pad), caixa(outro)
    for w in larguras:
        for eixo in (0, 1):                  # 0: pista vertical (sobreposição em x); 1: horizontal
            o1 = max(a[eixo], b[eixo]) + w / 2
            o2 = min(a[eixo + 2], b[eixo + 2]) - w / 2
            if o2 < o1:
                continue
            c = (a[eixo] + a[eixo + 2]) / 2
            t = max(o1, min(o2, c))
            k = 1 - eixo
            if a[k + 2] < b[k]:
                g, p1, p2 = b[k] - a[k + 2], a[k + 2] - w / 2, b[k] + w / 2
            elif b[k + 2] < a[k]:
                g, p1, p2 = a[k] - b[k + 2], a[k] + w / 2, b[k + 2] - w / 2
            else:
                continue
            if g > maximo:
                continue
            A, B_ = ((t, p1), (t, p2)) if eixo == 0 else ((p1, t), (p2, t))
            if not pl.pista_ok(A, B_, w, l, pad.GetNetname(), extra):
                return [(l, A, B_, w)]
    return None


def caminho_l(pad, V):
    """U3: pista do centro do pino a direito para dentro e depois a 45 graus até V (ou None)."""
    fp = pad.GetParentFootprint()
    cx, cy, sx, sy, _, _ = marco(pad)
    fx, fy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    if abs(cx - fx) > abs(cy - fy):
        n = (math.copysign(1, fx - cx), 0.0)
    else:
        n = (0.0, math.copysign(1, fy - cy))
    t = (-n[1], n[0])
    dn = (V[0] - cx) * n[0] + (V[1] - cy) * n[1]
    dt = (V[0] - cx) * t[0] + (V[1] - cy) * t[1]
    reta = dn - abs(dt)
    if reta < max(sx, sy) + 0.15:            # dobra depois da ponta do pino (as folgas vê-as pista_ok)
        return None
    P1 = (cx + n[0] * reta, cy + n[1] * reta)
    return [((cx, cy), P1)] + ([(P1, V)] if abs(dt) > 1e-3 else [])


def via_obst(x, y, r, rede):
    return Obst(rede, COBRE, 'via', 'nova', circ=(x, y, r))


def pista_obst(a, b, w, l, rede):
    pts = []
    ang = math.atan2(b[1] - a[1], b[0] - a[0])
    for c, a0 in ((b, ang - math.pi / 2), (a, ang + math.pi / 2)):
        for k in range(7):
            t = a0 + math.pi * k / 6
            pts.append((c[0] + w / 2 * math.cos(t), c[1] + w / 2 * math.sin(t)))
    return Obst(rede, [l], 'pista', 'nova', polys=[pts])


def propor(placa, nome):
    et = ETAPAS[nome]
    copia, drc = copia_cheia(placa)
    b = pcbnew.LoadBoard(copia)
    pl = Placa(b, drc)
    pl.reservada = bool(et.get('reservada'))
    reservas = reservar(pl, et.get('reservar', []))
    pendentes = pads_da_etapa(pl, et)
    novas, extra, feitos, falhas = [], [], [], []
    pendente_uuid = {p.m_Uuid.AsString() for p, _ in pendentes}
    u3_pend = [p for p, _ in pendentes if p.GetParentFootprint().GetReference() == 'U3']
    grupo_de = {p.m_Uuid.AsString(): {g.m_Uuid.AsString() for g in grupo} for p, grupo in pendentes}
    pads_rede = {}
    for fp in pl.fps:
        for p in fp.Pads():
            if curto(p.GetNetname()) in PLANO:
                pads_rede.setdefault(curto(p.GetNetname()), []).append(p)

    # via-em-pad (último recurso): pads SMD de GND/+3V3 com os dois lados >= 0,8 mm, à volta do CI
    estado = {'vep': False}
    vep_pads, vep_escolha = {}, {}
    if et.get('via_em_pad'):
        ci = pl.b.FindFootprintByReference(et['via_em_pad'])
        zona = ci.GetCourtyard(B_CRT if ci.IsFlipped() else F_CRT).BBox()
        zona.Inflate(pcbnew.FromMM(2.0))
        for fp in pl.fps:
            if fp.GetReference() == et['via_em_pad']:
                continue
            for p in fp.Pads():
                if curto(p.GetNetname()) not in et['redes'] or p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD:
                    continue
                tam_ = p.GetSize(F if camada_pad(p) is None else camada_pad(p))
                if min(mm(tam_.x), mm(tam_.y)) >= 0.8 and zona.Contains(p.GetPosition()):
                    vep_pads[nome_pad(p)] = (p, (mm(p.GetPosition().x), mm(p.GetPosition().y)))

    def via_dentro_de(pad):
        """Via nova (da mesma rede) já dentro deste pad? (via-em-pad posta por outro registo)"""
        bx = caixa(pad)
        for v in novas:
            if 'tamanho' in v and v['rede'] == curto(pad.GetNetname()) and \
                    bx[0] <= v['via'][0] <= bx[2] and bx[1] <= v['via'][1] <= bx[3]:
                return v['via']
        return None

    def via_vep_ok(nome_p, V, tamanhos, net):
        for d_, f_ in tamanhos:
            m = pl.via_ok(V[0], V[1], d_ / 2, f_ / 2, net, extra, ignorar_pad=nome_p)
            if not m:
                for v in novas:
                    if 'tamanho' in v and math.hypot(V[0] - v['via'][0], V[1] - v['via'][1]) < DIST_VIAS:
                        m = 'muito perto de outra via nova'
                        break
            if not m:
                return (d_, f_), None
        return None, m

    def melhor_u3(pad, rede, tamanhos, rats):
        net = pad.GetNetname()
        cx, cy = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
        existentes = [((v['via'][0], v['via'][1]), None) for v in novas if 'tamanho' in v and v['rede'] == rede] + \
            [((x, y), None) for x, y, r_ in pl.vias if curto(r_) == rede]
        juncoes = []
        for v in novas:
            if v['rede'] != rede:
                continue
            for l_, x1, y1, x2, y2, w_ in v['pistas']:
                if l_ != 'F':
                    continue
                L = math.hypot(x2 - x1, y2 - y1)
                for k in range(1, max(2, int(L / 0.1))):
                    juncoes.append((x1 + (x2 - x1) * k / max(2, int(L / 0.1)), y1 + (y2 - y1) * k / max(2, int(L / 0.1))))
        existentes += [(j, 'juncao') for j in juncoes if para_dentro_u3(pad, j[0], j[1])]
        if estado['vep']:
            existentes += [(c, ('vep', k)) for k, (p_, c) in vep_pads.items()
                           if curto(p_.GetNetname()) == rede and not via_dentro_de(p_)]
        grelha = []
        for i in range(0, 15):
            for j in range(-8, 9):
                grelha.append((i * 0.25 + 1.2, j * 0.25))
        fp = pad.GetParentFootprint()
        fx, fy = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
        n = (math.copysign(1, fx - cx), 0.0) if abs(cx - fx) > abs(cy - fy) else (0.0, math.copysign(1, fy - cy))
        t = (-n[1], n[0])
        novos = [((cx + n[0] * a + t[0] * b, cy + n[1] * a + t[1] * b), True) for a, b in grelha]
        opcoes, motivos = [], {}
        diag = os.environ.get('VIAS_DIAG') == nome_pad(pad)
        for V, nova in existentes + novos:
            if math.hypot(V[0] - cx, V[1] - cy) > ALCANCE_U3:
                continue
            segs = caminho_l(pad, V)
            if not segs:
                continue
            tam = None
            if isinstance(nova, tuple):          # via-em-pad, centrada no pad
                tam, m = via_vep_ok(nova[1], V, tamanhos, net)
                if not m:
                    sc, m = pontuacao(pl, pad, V, (cx, cy), 0, net, rats)
                if m:
                    motivos[m] = motivos.get(m, 0) + 1
                    if diag:
                        print(f'    L ({V[0]:.2f}, {V[1]:.2f}) via-em-pad {nova[1]}: {m}')
                    continue
                sc += 3.0                         # só se for mesmo preciso
                vep_escolha[(round(V[0], 3), round(V[1], 3))] = nova[1]
            elif nova is True:
                m = None
                for d_, f_ in tamanhos:
                    m = pl.via_ok(V[0], V[1], d_ / 2, f_ / 2, net, extra)
                    if not m:
                        for v in novas:
                            if 'tamanho' in v and math.hypot(V[0] - v['via'][0], V[1] - v['via'][1]) < DIST_VIAS:
                                m = 'muito perto de outra via nova'
                                break
                    if not m:
                        tam = (d_, f_)
                        break
                if m:
                    motivos[m] = motivos.get(m, 0) + 1
                    if diag:
                        print(f'    L ({V[0]:.2f}, {V[1]:.2f}) via: {m}')
                    continue
                sc, m = pontuacao(pl, pad, V, (cx, cy), 0, net, rats)
                if m:
                    motivos[m] = motivos.get(m, 0) + 1
                    if diag:
                        print(f'    L ({V[0]:.2f}, {V[1]:.2f}) via: {m}')
                    continue
            else:
                sc = -2.0                     # partilhar a via do condensador (ou a pista) é o melhor
            # não passar à frente de outro pino de alimentação do U3 ainda por ligar
            dtv = (V[0] - cx) * t[0] + (V[1] - cy) * t[1]
            for q in u3_pend:
                if q is pad or nome_pad(q) in feitos:
                    continue
                qx, qy = mm(q.GetPosition().x), mm(q.GetPosition().y)
                if abs((qx - cx) * n[0] + (qy - cy) * n[1]) > 0.05:
                    continue                  # outro lado do U3
                tq = (qx - cx) * t[0] + (qy - cy) * t[1]
                if tq * dtv > 0 and abs(tq) <= abs(dtv) + 0.35:
                    sc += 6.0
            sc += 0.6 * abs(dtv)
            for w in (0.3, 0.25):
                m = None
                for a, b in segs:
                    m = pl.pista_ok(a, b, w, F, net, extra)
                    if m:
                        break
                if not m:
                    comp = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in segs)
                    sc2 = sc + 0.5 * comp + (0.5 if w < 0.3 else 0)
                    if diag:
                        print(f'    L ({V[0]:.2f}, {V[1]:.2f}) {nova or "existente"} w={w}: OK {sc2:.2f}')
                    opcoes.append((sc2, tam, [(F, a, b, w) for a, b in segs], None if nova == 'juncao' else V))
                    break
                    break
            else:
                motivos[m] = motivos.get(m, 0) + 1
                if diag:
                    print(f'    L ({V[0]:.2f}, {V[1]:.2f}): {m}')
        if not opcoes:
            return (None, max(motivos, key=motivos.get) if motivos else 'sem candidatos')
        nalt = len({(round(o[2][-1][2][0], 1), round(o[2][-1][2][1], 1)) for o in opcoes})
        return min(opcoes, key=lambda o: o[0]) + (nalt,)

    def melhor(pad, rede):
        """Melhor (pontuação, via, pistas, motivo) para o pad, ou (None, motivo)."""
        tamanhos = VIAS.get(rede, VIA_OMISSAO)
        larguras = PISTAS.get(rede, PISTA_OMISSAO)
        l = F if camada_pad(pad) is None else camada_pad(pad)   # F.Cu vale 0: não usar 'or'
        motivos = {}
        px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
        rats = [t for t in pl.rats if min(t[1][0], t[2][0]) < px + 5 and max(t[1][0], t[2][0]) > px - 5
                and min(t[1][1], t[2][1]) < py + 5 and max(t[1][1], t[2][1]) > py - 5]
        dentro_ = via_dentro_de(pad)
        if dentro_:                               # já tem uma via-em-pad posta por outro
            return (-1, None, [], tuple(dentro_), 1)
        # 1) partilhar uma via da mesma rede (já existente ou nova) a <= 0,6 mm do bordo do pad
        for vx, vy, vrede, vr in [(v['via'][0], v['via'][1], v['rede'], v['tamanho'][0] / 2)
                                  for v in novas if 'tamanho' in v] + \
                [(x, y, curto(r_), 0.3) for x, y, r_ in pl.vias]:
            if vrede != rede:
                continue
            ps = partilha(pl, pad, vx, vy, vr, larguras, l, extra)
            if ps:
                return (-1, None, ps, (vx, vy), 1)
        # U3: pista em L por baixo do corpo, até uma via da mesma rede (existente ou nova)
        if pad.GetParentFootprint().GetReference() == 'U3':
            return melhor_u3(pad, rede, tamanhos, rats)
        # 2) ponte curta até um pad da mesma rede, na mesma camada, que já liga (ou vai ligar) ao plano
        ca = caixa(pad)
        for q in pads_rede.get(rede, ()):
            if q is pad or q.m_Uuid.AsString() in grupo_de.get(pad.m_Uuid.AsString(), ()):
                continue
            if q.m_Uuid.AsString() in pendente_uuid and nome_pad(q) not in feitos:
                continue
            cq = camada_pad(q)
            if (cq is not None and cq != l) or d_caixas(ca, caixa(q)) > 1.1:
                continue
            ps = ponte(pl, pad, q, larguras, l, extra)
            if ps:
                return (-1, None, ps, None, 1)
        opcoes = []
        diag = os.environ.get('VIAS_DIAG') == nome_pad(pad)
        for d_, f_ in tamanhos:
            r = d_ / 2
            for c in candidatos(pl, pad, r):
                via = c[0]
                m = pl.via_ok(via[0], via[1], r, f_ / 2, pad.GetNetname(), extra)
                if not m:
                    for vx, vy, *_ in [v['via'] for v in novas if v['via'] and 'tamanho' in v]:
                        if math.hypot(via[0] - vx, via[1] - vy) < max(DIST_VIAS, d_ + 0.6):
                            m = 'muito perto de outra via nova'
                            break
                if m:
                    motivos[m] = motivos.get(m, 0) + 1
                    if diag:
                        print(f'    ({via[0]:.2f}, {via[1]:.2f}) g={c[2]:.1f}: {m}')
                    continue
                for w in larguras:
                    a = ancora(c, w)
                    m = pl.pista_ok(a, via, w, l, pad.GetNetname(), extra)
                    if m:
                        motivos[m] = motivos.get(m, 0) + 1
                        if diag:
                            print(f'    ({via[0]:.2f}, {via[1]:.2f}) g={c[2]:.1f} w={w}: {m}')
                        continue
                    s, m = pontuacao(pl, pad, via, a, c[2], pad.GetNetname(), rats)
                    if m:
                        motivos[m] = motivos.get(m, 0) + 1
                        if diag:
                            print(f'    ({via[0]:.2f}, {via[1]:.2f}) g={c[2]:.1f}: {m}')
                        break
                    s += larguras.index(w) * 0.8 + tamanhos.index((d_, f_)) * 0.8
                    # bónus: a mesma via pode servir outros pads da mesma rede ainda por ligar
                    for q in pads_rede.get(rede, ()):
                        if q is not pad and q.m_Uuid.AsString() in pendente_uuid and nome_pad(q) not in feitos \
                                and 0.05 <= d_caixas(caixa(q), (via[0], via[1], via[0], via[1])) - r <= 0.6:
                            s -= 1.5
                    if diag:
                        print(f'    ({via[0]:.2f}, {via[1]:.2f}) g={c[2]:.1f} w={w}: OK {s:.2f}')
                    opcoes.append((s, (d_, f_), [(l, a, via, w)], via))
                    break
        if not opcoes and estado['vep'] and nome_pad(pad) in vep_pads:
            V = vep_pads[nome_pad(pad)][1]           # via-em-pad no próprio pad
            tam, m = via_vep_ok(nome_pad(pad), V, tamanhos, pad.GetNetname())
            if not m:
                s_, m = pontuacao(pl, pad, V, V, 0, pad.GetNetname(), rats)
            if not m:
                vep_escolha[(round(V[0], 3), round(V[1], 3))] = nome_pad(pad)
                return (s_ + 3.0, tam, [], V, 1)
            motivos['via-em-pad: ' + m] = 99
        if not opcoes:
            return (None, max(motivos, key=motivos.get) if motivos else 'sem candidatos')
        # várias posições diferentes da via = mais alternativas
        n = len({(round(o[3][0], 1), round(o[3][1], 1)) for o in opcoes})
        return min(opcoes, key=lambda o: o[0]) + (n,)

    # pads com menos alternativas primeiro
    ordem = []
    for pad, grupo in pendentes:
        r = melhor(pad, curto(pad.GetNetname()))
        ordem.append((0 if r[0] is None else r[4], pad, grupo))
    # os pinos do U3 primeiro (só podem ir para dentro); os condensadores adaptam-se depois
    restantes = [(p, g) for _, p, g in sorted(ordem, key=lambda t: (
        t[1].GetParentFootprint().GetReference() != 'U3', t[0], nome_pad(t[1])))]
    def registar(pad, r):
        s_, tam, pistas_, via, _ = r
        reg = {'pad': nome_pad(pad), 'rede': curto(pad.GetNetname()),
               'via': [round(via[0], 3), round(via[1], 3)] if via else None,
               'pistas': [[NOME_CAMADA[l], round(a[0], 3), round(a[1], 3), round(v[0], 3), round(v[1], 3), w]
                          for l, a, v, w in pistas_], '_pad': pad, '_obst': []}
        if tam is None:
            reg['partilha'] = True
        else:
            reg['tamanho'] = list(tam)
            k_ = (round(via[0], 3), round(via[1], 3))
            if k_ in vep_escolha:
                reg['via_em_pad'] = vep_escolha[k_]
            reg['_obst'].append(via_obst(via[0], via[1], tam[0] / 2, pad.GetNetname()))
        for l, a, v, w in pistas_:
            reg['_obst'].append(pista_obst(a, v, w, l, pad.GetNetname()))
        novas.append(reg)
        extra.extend(reg['_obst'])
        feitos.append(reg['pad'])
        return reg

    def remover(reg):
        novas.remove(reg)
        feitos.remove(reg['pad'])
        extra[:] = [o for n in novas for o in n['_obst']]

    def pendurados(reg):
        """Registos ligados a este (mesma via, ou a acabar numa pista ou no pad dele)."""
        res = []
        cx_ = caixa(reg['_pad'])
        for n in novas:
            if n is reg:
                continue
            if reg['via'] and n['via'] and abs(n['via'][0] - reg['via'][0]) < 1e-3 and \
                    abs(n['via'][1] - reg['via'][1]) < 1e-3:
                res.append(n)
                continue
            for _, x1, y1, x2, y2, _w in n['pistas']:
                if any(d_caixas(cx_, (p[0], p[1], p[0], p[1])) < 0.01 or
                       any(d_ponto_seg(p, (a1, b1), (a2, b2)) < 0.01 for _l, a1, b1, a2, b2, _x in reg['pistas'])
                       for p in ((x1, y1), (x2, y2))):
                    res.append(n)
                    break
        return res

    def cascata(reg):
        grupo, fila = [], [reg]
        while fila:
            r_ = fila.pop()
            if r_ in grupo:
                continue
            grupo.append(r_)
            fila.extend(pendurados(r_))
        return grupo

    def desfazer_refazer(pad, rede):
        """Levanta uma via vizinha (com o que está pendurado nela), põe a deste pad e repõe o grupo."""
        px, py = mm(pad.GetPosition().x), mm(pad.GetPosition().y)
        vizinhas = sorted([n for n in novas if n['via'] and 'tamanho' in n and
                           math.hypot(n['via'][0] - px, n['via'][1] - py) < 3.5],
                          key=lambda n: math.hypot(n['via'][0] - px, n['via'][1] - py))
        for n in vizinhas[:10]:
            grupo = cascata(n)
            if len(grupo) > 6:
                continue
            ordem_ = [g for g in novas if g in grupo]          # repor pela ordem original
            for g in ordem_:
                remover(g)
            postos = []
            r1 = melhor(pad, rede)
            if r1[0] is not None:
                postos.append(registar(pad, r1))
                for g in ordem_:
                    r2 = melhor(g['_pad'], g['rede'])
                    if r2[0] is None:
                        break
                    postos.append(registar(g['_pad'], r2))
                else:
                    return True
            for p_ in reversed(postos):
                remover(p_)
            for g in ordem_:
                novas.append(g)
                feitos.append(g['pad'])
            extra[:] = [o for x in novas for o in x['_obst']]
        return False

    adiados, segunda = [], False
    while restantes or adiados:
        if not restantes:                    # 2.ª volta: os que falharam podem agora fazer ponte
            restantes, adiados, segunda = adiados, [], True
        pad, grupo = restantes.pop(0)
        rede = curto(pad.GetNetname())
        r = melhor(pad, rede)
        if r[0] is None:
            if not segunda:
                adiados.append((pad, grupo))
                continue
            if desfazer_refazer(pad, rede):
                continue
            falhas.append({'pad': nome_pad(pad), 'rede': rede, 'motivo': r[1],
                           'pos': [round(mm(pad.GetPosition().x), 3), round(mm(pad.GetPosition().y), 3)],
                           '_pad': pad})
            continue
        registar(pad, r)
    if vep_pads and falhas:                       # 3.ª volta: via-em-pad só para o que falta
        estado['vep'] = True
        for f_ in sorted(falhas, key=lambda f: f['_pad'].GetParentFootprint().GetReference() != 'U3'):
            pad = f_['_pad']
            r = melhor(pad, f_['rede'])
            if r[0] is not None:
                registar(pad, r)
                falhas.remove(f_)
            elif desfazer_refazer(pad, f_['rede']):
                falhas.remove(f_)
    falhas = [{k: v for k, v in f_.items() if not k.startswith('_')} for f_ in falhas]
    novas = [{k: v for k, v in n.items() if not k.startswith('_')} for n in novas]
    os.makedirs(PASTA_PLANOS, exist_ok=True)
    plano = {'etapa': nome, 'reservas': reservas, 'vias': [n for n in novas if 'tamanho' in n],
             'partilhas': [n for n in novas if 'partilha' in n], 'por_ligar': falhas}
    with open(os.path.join(PASTA_PLANOS, nome + '.json'), 'w', encoding='utf-8') as f:
        json.dump(plano, f, ensure_ascii=False, indent=1)
    print(f'{nome}: {len(pendentes)} pads por ligar, {len(plano["vias"])} vias novas, '
          f'{len(plano["partilhas"])} pads ligados a uma via ao lado, {len(falhas)} ficam por ligar')
    for n in novas:
        p0 = n['pistas'][0] if n['pistas'] else None
        onde = (f'via ({n["via"][0]:.2f}, {n["via"][1]:.2f}){" partilhada" if "partilha" in n else ""}'
                if n['via'] else f'ponte até ({p0[3]:.2f}, {p0[4]:.2f})')
        if 'via_em_pad' in n:
            onde += f'  VIA-EM-PAD no {n["via_em_pad"]}'
        print(f'  {n["pad"]:8s} {n["rede"]:9s} {onde}  ' + (f'pista {p0[0]} {p0[5]} mm' if p0 else '(sem pista)'))
    for f_ in falhas:
        print(f'  POR LIGAR {f_["pad"]:8s} {f_["rede"]:9s} ({f_["pos"][0]:.2f}, {f_["pos"][1]:.2f}): {f_["motivo"]}')


# ---------------------------------------------------------------- aplicar

def aplicar(placa, nome):
    with open(os.path.join(PASTA_PLANOS, nome + '.json'), encoding='utf-8') as f:
        plano = json.load(f)
    b = pcbnew.LoadBoard(placa)
    redes = {curto(n): net for n, net in b.GetNetsByName().items()}
    nv = np_ = 0
    for reg in plano['vias'] + plano['partilhas']:
        net = redes[reg['rede']]
        if 'tamanho' in reg:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(pcbnew.VECTOR2I(nm(reg['via'][0]), nm(reg['via'][1])))
            v.SetWidth(nm(reg['tamanho'][0]))
            v.SetDrill(nm(reg['tamanho'][1]))
            v.SetNet(net)
            b.Add(v)
            nv += 1
        for l, x1, y1, x2, y2, w in reg['pistas']:
            if math.hypot(x2 - x1, y2 - y1) < 1e-3:
                continue
            t = pcbnew.PCB_TRACK(b)
            t.SetLayer(F if l == 'F' else B)
            t.SetStart(pcbnew.VECTOR2I(nm(x1), nm(y1)))
            t.SetEnd(pcbnew.VECTOR2I(nm(x2), nm(y2)))
            t.SetWidth(nm(w))
            t.SetNet(net)
            b.Add(t)
            np_ += 1
    pcbnew.SaveBoard(placa, b)
    print(f'{nome}: acrescentadas {nv} vias e {np_} pistas')


# ---------------------------------------------------------------- vista ampliada

def vista(placa, x1, y1, x2, y2, saida, nome=None):
    from PIL import Image, ImageDraw, ImageFont
    copia, drc = copia_cheia(placa)
    b = pcbnew.LoadBoard(copia)
    K = max(20, int(1400 / max(x2 - x1, y2 - y1)))
    img = Image.new('RGB', (int((x2 - x1) * K) + 20, int((y2 - y1) * K) + 40), 'white')
    d = ImageDraw.Draw(img, 'RGBA')
    try:
        fnt = ImageFont.truetype('arial.ttf', max(10, K // 4))
    except OSError:
        fnt = ImageFont.load_default()

    def P(x, y):
        return (10 + (x - x1) * K, 30 + (y - y1) * K)

    def poly(sps, cor, contorno=None):
        for q in polys_de(sps):
            if len(q) > 2:
                d.polygon([P(*p) for p in q], fill=cor, outline=contorno)
    COR_REDE = {'GND': (40, 150, 40), '+3V3': (230, 130, 0), '+5V': (210, 30, 30)}

    def cor_rede(n, a=255):
        n = curto(n)
        c = COR_REDE.get(n, (40, 110, 220) if n.startswith('GND_') else (120, 120, 120))
        return c + (a,)
    for z in b.Zones():                       # barreiras
        if z.GetIsRuleArea():
            for q in polys_de(z.Outline()):
                d.polygon([P(*p) for p in q], fill=(255, 0, 0, 25), outline=(255, 0, 0, 120))
    try:
        fpq = ImageFont.truetype('arial.ttf', max(8, K // 6))
    except OSError:
        fpq = fnt
    for l, a in ((B, 110), (F, 150)):
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.IsOnLayer(l):
                    sp = pcbnew.SHAPE_POLY_SET()
                    p.TransformShapeToPolygon(sp, l, 0, nm(0.01), pcbnew.ERROR_INSIDE)
                    base = (220, 90, 90) if l == F else (90, 90, 220)
                    n = curto(p.GetNetname())
                    alvo = n in COR_REDE or n.startswith('GND_')
                    for q in polys_de(sp):
                        if len(q) > 2:
                            d.polygon([P(*pt) for pt in q], fill=base + (a,))
                            d.line([P(*pt) for pt in q + q[:1]], fill=cor_rede(n) if alvo else (0, 0, 0, 140),
                                   width=max(1, K // 12) if alvo else 1)
                    if K >= 30 and (l == F or not p.IsOnLayer(F)):
                        x, y = mm(p.GetPosition().x), mm(p.GetPosition().y)
                        d.text(P(x - 0.25, y - 0.15), p.GetNumber(), fill=(0, 0, 0), font=fpq)
        for t in b.GetTracks():
            if t.Type() != pcbnew.PCB_VIA_T and t.GetLayer() == l:
                s_, e_ = t.GetStart(), t.GetEnd()
                c = (200, 60, 60, 170) if l == F else (60, 60, 200, 140)
                d.line([P(mm(s_.x), mm(s_.y)), P(mm(e_.x), mm(e_.y))], fill=c, width=max(1, int(mm(t.GetWidth()) * K)))
    for fp in b.GetFootprints():
        x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
        if x1 - 2 < x < x2 + 2 and y1 - 2 < y < y2 + 2:
            d.text(P(x, y), fp.GetReference(), fill=(0, 0, 0) if not fp.IsFlipped() else (0, 0, 160), font=fnt)
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            x, y, r = mm(t.GetPosition().x), mm(t.GetPosition().y), mm(t.GetWidth(F)) / 2
            d.ellipse([P(x - r, y - r), P(x + r, y + r)], fill=cor_rede(t.GetNetname()), outline=(0, 0, 0))
            rf = mm(t.GetDrillValue()) / 2
            d.ellipse([P(x - rf, y - rf), P(x + rf, y + rf)], fill='white')
    if nome:
        with open(os.path.join(PASTA_PLANOS, nome + '.json'), encoding='utf-8') as f:
            plano = json.load(f)
        for reg in plano['vias'] + plano['partilhas']:
            for l, a1, b1, a2, b2, w in reg['pistas']:
                d.line([P(a1, b1), P(a2, b2)], fill=(255, 200, 0, 230), width=max(1, int(w * K)))
            if 'tamanho' in reg:
                x, y = reg['via']
                r = reg['tamanho'][0] / 2
                d.ellipse([P(x - r, y - r), P(x + r, y + r)], fill=(255, 200, 0), outline=(0, 0, 0), width=2)
        for rs in plano.get('reservas', []):
            if rs['lugar']:
                x, y = rs['lugar']
                d.ellipse([P(x - RAIO_RESERVA, y - RAIO_RESERVA), P(x + RAIO_RESERVA, y + RAIO_RESERVA)],
                          outline=(0, 170, 220), width=2)
                d.ellipse([P(x - 0.3, y - 0.3), P(x + 0.3, y + 0.3)], outline=(0, 170, 220), width=2)
                d.text(P(x - 0.8, y + 0.35), rs['rede'], fill=(0, 120, 170), font=fpq)
        for f_ in plano['por_ligar']:
            x, y = f_['pos']
            d.ellipse([P(x - 0.6, y - 0.6), P(x + 0.6, y + 0.6)], outline=(255, 0, 255), width=3)
    for rr, a, b_ in ligacoes(drc):
        cor = (255, 0, 255, 200) if critica(rr) else ((0, 0, 0, 110) if rr not in COR_REDE else cor_rede(rr, 200))
        d.line([P(*a), P(*b_)], fill=cor, width=1)
    d.text((10, 5), f'{os.path.basename(placa)} ({x1},{y1})-({x2},{y2})  vermelho=F.Cu azul=B.Cu  '
           f'contorno: verde=GND azul=GND_* laranja=+3V3 vermelho=+5V  amarelo=propostas  magenta=por ligar e redes sensíveis',
           fill='black', font=fnt)
    img.save(saida)


if __name__ == '__main__':
    cmd, placa = sys.argv[1], sys.argv[2]
    if cmd == 'propor':
        propor(placa, sys.argv[3])
    elif cmd == 'aplicar':
        aplicar(placa, sys.argv[3])
    elif cmd == 'vista':
        x1, y1, x2, y2 = map(float, sys.argv[3:7])
        vista(placa, x1, y1, x2, y2, sys.argv[7], sys.argv[8] if len(sys.argv) > 8 else None)
