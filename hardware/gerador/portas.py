"""Pré-encaminhamento das ligações críticas, antes do Freerouting (que as deixa como estão).

Uso:  python3 portas.py        (depois de pcb.py e antes de planos.py)

O Freerouting não faz "neck-down": uma pista de 0,4 mm não sai de um pino de passo
0,5 mm. Por isso o comando das portas dos MOSFET, os condensadores de bootstrap, a
medição de corrente e o relógio de 50 MHz do RMII são encaminhados aqui, por uma
procura A* numa grelha de 0,05 mm nas duas faces (com vias), com o afastamento exato
ao cobre das outras redes. As pistas de porta saem do pino com 0,25 mm e passam a
0,4 mm a 0,8 mm do pino; as vias ficam fora dos pads. Tudo fica bloqueado.

Cada ligação é (rede, origem, destinos, largura, via permitida, custo da via). Os
destinos são pads; com mais de um, cada novo destino liga ao cobre que a rede já tem.
"""
import heapq
import math
import os
import sys

import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)
from scipy import ndimage

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import pcb as P  # noqa: E402

RES = 0.05
AFAST = 0.2
MARGEM = 0.03              # erro da grelha: as distâncias medidas pelo DRC ficam até 0,05 mm abaixo
VIA_D, VIA_F = 0.5, 0.25
F, B = 0, 1
CAMADAS = {F: pcbnew.F_Cu, B: pcbnew.B_Cu}

A = '/Alimentação/'
LIGACOES = [
    # rede, (ref, pad) origem, [destinos], largura, largura junto à origem, vias, custo da via
    # primeiro as ligações curtíssimas junto aos pinos (bootstrap e medição de corrente), para
    # as pistas de porta passarem à volta delas e não por cima das saídas dos pinos
    ('+5V', ('U1', '22'), [[('U1', '20'), ('R13', '2')]], 0.25, 0.2, False, 0),   # ISNSN, Kelvin no R13
    # pinos da fila de baixo: cada um sai a direito (a faixa por baixo deles fica livre)
    (A + 'EN', ('U1', '4'), [('R2', '1')], 0.2, 0.15, True, 1.0),
    (A + 'VCC', ('U1', '6'), [('C7', '1')], 0.3, 0.2, False, 0),
    (A + 'VCC', ('U1', '11'), [('C7', '1')], 0.3, 0.2, True, 1.0),
    (A + 'VCC', ('U1', '12'), [('C7', '1')], 0.3, 0.2, True, 1.0),
    (A + 'VCC', ('U1', '31'), [('C7', '1')], 0.3, 0.2, True, 0.5),
    (A + 'CSB', ('U1', '38'), [('C9', '2'), ('R12', '2')], 0.25, 0.2, True, 0.6),
    (A + 'CSA', ('U1', '37'), [('C9', '1'), ('R11', '2')], 0.25, 0.2, True, 0.6),
    (A + 'SW1', ('U1', '36'), [[('C8', '2'), ('Q1', '3')]], 0.3, 0.2, True, 1.5),
    (A + 'HB1', ('U1', '35'), [('C8', '1')], 0.3, 0.25, False, 0),
    (A + 'HB2', ('U1', '26'), [('C10', '1')], 0.3, 0.25, False, 0),
    (A + 'SW2', ('U1', '25'), [('C10', '2')], 0.3, 0.25, False, 0),
    (A + 'HO1', ('U1', '34'), [('Q1', '4')], 0.4, 0.25, True, 2.5),
    (A + 'HO2', ('U1', '27'), [('Q3', '4')], 0.4, 0.25, True, 2.5),
    (A + 'LO1', ('U1', '32'), [('Q2', '4')], 0.4, 0.25, True, 2.5),
    (A + 'LO2', ('U1', '29'), [('Q4', '4')], 0.4, 0.25, True, 2.5),
    ('+5V', ('U1', '20'), [('R13', '2')], 0.5, 0.25, True, 1.5),
    ('VIN', ('U1', '3'), [('C107', '1')], 0.3, 0.25, True, 1.5),
    (A + 'SW3', ('U2', '7'), [('L2', '1')], 0.5, 0.2, True, 2.0),
    ('+5V', ('U2', '2'), [('C15', '1')], 0.4, 0.25, True, 1.5),
    ('+5V', ('U2', '3'), [('U2', '2')], 0.25, 0.25, False, 0),
    (A + 'SW1', ('R11', '1'), [('R10', '1')], 0.25, 0.25, True, 1.0),       # Kelvin no R10
    (A + 'LA', ('R12', '1'), [('R10', '2')], 0.25, 0.25, True, 1.0),
    # pares trocados no RJ45 (Auto-MDIX): RX do PHY nos pads 4/5, TX nos 6/7, sem cruzamentos
    ('/Ethernet/RXP', ('U4', '23'), [('J3', '4'), ('R36', '1')], 0.22, 0.2, True, 4.0),
    ('/Ethernet/RXN', ('U4', '22'), [('J3', '5'), ('R37', '1')], 0.22, 0.2, True, 4.0),
    ('/Ethernet/TXP', ('U4', '21'), [('J3', '6'), ('R34', '1')], 0.22, 0.2, True, 4.0),
    ('/Ethernet/TXN', ('U4', '20'), [('J3', '7'), ('R35', '1')], 0.22, 0.2, True, 4.0),
    ('ETH_REF_CLK', ('R94', '2'), [('U3', '35')], 0.2, 0.2, True, 1.0),
    ('/Ethernet/REF_CLK_PHY', ('U4', '14'), [('R94', '1')], 0.2, 0.2, True, 3.0),
]


def mm(v):
    return pcbnew.ToMM(v)


class Raster:
    def __init__(self, b, x0, y0, x1, y1):
        self.x0, self.y0 = x0, y0
        self.nx, self.ny = int((x1 - x0) / RES) + 1, int((y1 - y0) / RES) + 1
        self.cu = np.zeros((2, self.ny, self.nx), dtype=np.int32)    # código da rede (-1 sem rede)
        self.pad = np.zeros((self.ny, self.nx), dtype=bool)           # qualquer pad SMD (vias proibidas)
        self.furo = np.zeros((self.ny, self.nx), dtype=bool)
        self.vias = np.zeros((self.ny, self.nx), dtype=bool)          # centros das vias já postas
        self.b = b
        for fp in b.GetFootprints():
            for p in fp.Pads():
                self.marcar_pad(p)
        for t in b.GetTracks():
            self.marcar_item(t)
        # corpo dos circuitos integrados de passo fino entre as filas de pinos: sem pistas
        self.corpo = np.zeros((self.ny, self.nx), dtype=bool)
        for fp in b.GetFootprints():
            if fp.GetReference() not in ('U1', 'U3', 'U4'):
                continue
            pads = [p for p in fp.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
            xs = [mm(p.GetPosition().x) - P.OX for p in pads]
            ys = [mm(p.GetPosition().y) - P.OY for p in pads]
            cx_, cy_ = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2
            ex = [abs(mm(p.GetBoundingBox().GetLeft()) - P.OX - cx_) for p in pads] + \
                 [abs(mm(p.GetBoundingBox().GetRight()) - P.OX - cx_) for p in pads]
            ey = [abs(mm(p.GetBoundingBox().GetTop()) - P.OY - cy_) for p in pads] + \
                 [abs(mm(p.GetBoundingBox().GetBottom()) - P.OY - cy_) for p in pads]
            # interior: até à aresta interior dos pads periféricos
            inx = min(abs(mm(p.GetBoundingBox().GetLeft()) - P.OX - cx_) for p in pads if abs(xs[pads.index(p)] - cx_) > 1.5) \
                if any(abs(x - cx_) > 1.5 for x in xs) else 0
            iny = min(abs(mm(p.GetBoundingBox().GetTop()) - P.OY - cy_) for p in pads if abs(ys[pads.index(p)] - cy_) > 1.5) \
                if any(abs(y - cy_) > 1.5 for y in ys) else 0
            lado = 1 if fp.IsFlipped() else 0
            self.corpo_lado = getattr(self, 'corpo_lado', {})
            s_ = self.caixa(cx_ - max(ex) + 0.4, cy_ - iny + 0.15, cx_ + max(ex) - 0.4, cy_ + iny - 0.15) \
                if fp.GetReference() == 'U1' else self.caixa(cx_ - inx + 0.15, cy_ - iny + 0.15, cx_ + inx - 0.15, cy_ + iny - 0.15)
            m = np.zeros_like(self.corpo)
            m[s_] = True
            self.corpo_lado[fp.GetReference()] = (lado, m)
        # sem vias na faixa logo acima da fila de pinos de potência do LM5177: as saídas dos
        # pinos de passo fino (bootstrap, portas) precisam dela; as vias de CSA/CSB ficam para
        # lá da ponta da fila
        self.sem_vias = np.zeros((self.ny, self.nx), dtype=bool)
        u1 = b.FindFootprintByReference('U1')
        topo = [p for p in u1.Pads() if p.GetNumber() in [str(n) for n in range(25, 39)]]
        xs = [mm(p.GetPosition().x) - P.OX for p in topo]
        y_ponta = min(mm(p.GetBoundingBox().GetTop()) - P.OY for p in topo)
        self.sem_vias[self.caixa(min(xs) - 0.25, y_ponta - 1.9, max(xs) + 0.25, y_ponta + 0.5)] = True
        # faixa de 1,2 mm por baixo da fila de baixo do LM5177 (pinos 1 a 19) sem pistas que
        # passem ao longo dela: cada pino sai a direito e há lugar para as vias de GND, EN e PG
        baixo = [p for p in u1.Pads() if p.GetNumber() in [str(n) for n in range(1, 20)]]
        xb = [mm(p.GetPosition().x) - P.OX for p in baixo]
        y_fim = max(mm(p.GetBoundingBox().GetBottom()) - P.OY for p in baixo)
        self.faixa_baixo = np.zeros((self.ny, self.nx), dtype=bool)
        self.faixa_baixo[self.caixa(min(xb) - 0.4, y_fim, max(xb) + 0.4, y_fim + 1.2)] = True
        borda = np.ones((self.ny, self.nx), dtype=bool)
        i0, j0 = self.ij(0.45, 0.45)
        i1, j1 = self.ij(P.W - 0.45, P.H - 0.45)
        borda[max(i0, 0):max(i1, 0), max(j0, 0):max(j1, 0)] = False
        self.borda = borda

    def ij(self, x, y):
        return int(round((y - self.y0) / RES)), int(round((x - self.x0) / RES))

    def xy(self, i, j):
        return self.x0 + j * RES, self.y0 + i * RES

    def caixa(self, x0, y0, x1, y1):
        i0, j0 = int(math.floor((y0 - self.y0) / RES)), int(math.floor((x0 - self.x0) / RES))
        i1, j1 = int(math.ceil((y1 - self.y0) / RES)), int(math.ceil((x1 - self.x0) / RES))
        return slice(max(i0, 0), max(min(i1 + 1, self.ny), 0)), slice(max(j0, 0), max(min(j1 + 1, self.nx), 0))

    def marcar_pad(self, p):
        bb = p.GetBoundingBox()
        x0, y0 = mm(bb.GetX()) - P.OX, mm(bb.GetY()) - P.OY
        x1, y1 = mm(bb.GetRight()) - P.OX, mm(bb.GetBottom()) - P.OY
        cod = p.GetNetCode() or -1
        s = self.caixa(x0, y0, x1, y1)
        if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
            self.furo[s] = True
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                cod = -2
            self.cu[F][s] = np.where(self.cu[F][s] == 0, cod, self.cu[F][s])
            self.cu[B][s] = np.where(self.cu[B][s] == 0, cod, self.cu[B][s])
            return
        lay = F if p.IsOnLayer(pcbnew.F_Cu) else B
        self.cu[lay][s] = cod
        self.pad[s] = True

    def marcar_linha(self, lay, a, c, w, cod):
        n = max(2, int(math.hypot(c[0] - a[0], c[1] - a[1]) / (RES / 2)))
        r = int(math.ceil(w / 2 / RES))
        yy, xx = np.ogrid[-r:r + 1, -r:r + 1]
        disco = xx * xx + yy * yy <= (w / 2 / RES) ** 2
        for k in range(n + 1):
            x = a[0] + (c[0] - a[0]) * k / n
            y = a[1] + (c[1] - a[1]) * k / n
            i, j = self.ij(x, y)
            si, sj = slice(max(i - r, 0), min(i + r + 1, self.ny)), slice(max(j - r, 0), min(j + r + 1, self.nx))
            if si.stop <= si.start or sj.stop <= sj.start:
                continue                   # fora da placa
            d = disco[si.start - (i - r):si.stop - (i - r), sj.start - (j - r):sj.stop - (j - r)]
            self.cu[lay][si, sj][d] = cod

    def marcar_item(self, t):
        a = (mm(t.GetStart().x) - P.OX, mm(t.GetStart().y) - P.OY)
        if t.Type() == pcbnew.PCB_VIA_T:
            for lay in (F, B):
                self.marcar_linha(lay, a, a, mm(t.GetWidth(pcbnew.F_Cu)), t.GetNetCode())
            i, j = self.ij(*a)
            self.vias[i, j] = True
            return
        lay = F if t.GetLayer() == pcbnew.F_Cu else B if t.GetLayer() == pcbnew.B_Cu else None
        if lay is None:
            return
        c = (mm(t.GetEnd().x) - P.OX, mm(t.GetEnd().y) - P.OY)
        self.marcar_linha(lay, a, c, mm(t.GetWidth()), t.GetNetCode())


def pad_de(b, ref, num):
    fp = b.FindFootprintByReference(ref)
    return next(p for p in fp.Pads() if p.GetNumber() == num)


def encaminhar(R, cod, origem, destinos_pads, w, w0, vias, custo_via, faixa=False, c0=0.15):
    """A* da origem (pad) ao primeiro destino; devolve lista de (camada, [(x, y), ...]) e vias."""
    outros = [(R.cu[lay] != 0) & (R.cu[lay] != cod) for lay in (F, B)]
    dist = [ndimage.distance_transform_edt(~o) * RES for o in outros]
    corpo = [np.zeros((R.ny, R.nx), dtype=bool) for _ in (F, B)]
    for lado, m in getattr(R, 'corpo_lado', {}).values():
        corpo[lado] |= m
    livre = [(dist[lay] > w / 2 + AFAST + MARGEM) & ~R.borda & ~corpo[lay] for lay in (F, B)]
    livre[F] &= ~R.faixa_baixo
    # junto ao pino de origem (passo fino) basta o afastamento mínimo da placa (0,15 mm)
    # (a grelha já põe os pads 0 a 0,05 mm maiores; com 0,2 mm de classe não se soma mais margem)
    livre0 = [(dist[lay] > w0 / 2 + c0 + (0.05 if c0 < 0.2 else 0.0)) & ~R.borda & ~corpo[lay] for lay in (F, B)]
    furo_d = ndimage.distance_transform_edt(~R.furo) * RES
    pad_d = ndimage.distance_transform_edt(~R.pad) * RES
    via_d = ndimage.distance_transform_edt(~R.vias) * RES
    via_ok = (dist[F] > VIA_D / 2 + 0.16 + MARGEM) & (dist[B] > VIA_D / 2 + 0.16 + MARGEM) & (pad_d > VIA_D / 2 + 0.1) \
        & (furo_d > VIA_D / 2 + 0.3) & (via_d > VIA_D + 0.3) & ~R.borda & (faixa | ~R.sem_vias)
    po = origem
    olay = F if po.IsOnLayer(pcbnew.F_Cu) else B
    ox, oy = mm(po.GetPosition().x) - P.OX, mm(po.GetPosition().y) - P.OY
    # zona de saída fina: até 0,8 mm do pad de origem
    bb = po.GetBoundingBox()
    sx = R.caixa(mm(bb.GetX()) - P.OX - 0.8, mm(bb.GetY()) - P.OY - 0.8, mm(bb.GetRight()) - P.OX + 0.8,
                 mm(bb.GetBottom()) - P.OY + 0.8)
    saida = np.zeros((R.ny, R.nx), dtype=bool)
    saida[sx] = True
    ok = [livre[lay] | (saida & livre0[lay]) for lay in (F, B)]
    # células da própria rede (pads e pistas já feitas) são sempre transitáveis
    for lay in (F, B):
        ok[lay] |= R.cu[lay] == cod
    alvo = np.zeros((2, R.ny, R.nx), dtype=bool)
    for q in destinos_pads:
        qb = q.GetBoundingBox()
        lay = F if q.IsOnLayer(pcbnew.F_Cu) else B
        s = R.caixa(mm(qb.GetX()) - P.OX + 0.05, mm(qb.GetY()) - P.OY + 0.05, mm(qb.GetRight()) - P.OX - 0.05,
                    mm(qb.GetBottom()) - P.OY - 0.05)
        alvo[lay][s] = True
    tx = np.mean(np.nonzero(alvo)[2]) if alvo.any() else 0
    ty = np.mean(np.nonzero(alvo)[1]) if alvo.any() else 0
    si, sj = R.ij(ox, oy)
    inicio = (olay, si, sj)
    g = {inicio: 0.0}
    prev = {}
    h = lambda i, j: math.hypot(i - ty, j - tx) * RES * 0.9
    fila = [(h(si, sj), 0.0, inicio)]
    passos = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1), (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142),
              (1, 1, 1.4142)]
    fim = None
    vistos = 0
    while fila:
        _, gc, no = heapq.heappop(fila)
        if gc > g.get(no, 1e18) + 1e-9:
            continue
        lay, i, j = no
        vistos += 1
        if alvo[lay, i, j]:
            fim = no
            break
        if vistos > 600000:
            break
        for di, dj, c in passos:
            ni, nj = i + di, j + dj
            if not (0 <= ni < R.ny and 0 <= nj < R.nx) or not ok[lay][ni, nj]:
                continue
            nc = gc + c * RES
            k = (lay, ni, nj)
            if nc < g.get(k, 1e18):
                g[k] = nc
                prev[k] = no
                heapq.heappush(fila, (nc + h(ni, nj), nc, k))
        if vias and via_ok[i, j]:
            k = (1 - lay, i, j)
            nc = gc + custo_via
            if ok[1 - lay][i, j] and nc < g.get(k, 1e18):
                g[k] = nc
                prev[k] = no
                heapq.heappush(fila, (nc + h(i, j), nc, k))
    if fim is None:
        return None
    cam = [fim]
    while cam[-1] in prev:
        cam.append(prev[cam[-1]])
    cam.reverse()
    return cam


def partir(a, c, caixa):
    """Divide o segmento a-c na fronteira da caixa: [(p, q, dentro), ...]."""
    x0, y0, x1, y1 = caixa
    dentro = lambda q: x0 <= q[0] <= x1 and y0 <= q[1] <= y1
    da, dc = dentro(a), dentro(c)
    if da == dc:
        return [(a, c, da)]
    lo, hi = 0.0, 1.0                      # bissecção até ao ponto de saída da caixa
    for _ in range(30):
        m = (lo + hi) / 2
        q = (a[0] + (c[0] - a[0]) * m, a[1] + (c[1] - a[1]) * m)
        if dentro(q) == da:
            lo = m
        else:
            hi = m
    q = (a[0] + (c[0] - a[0]) * lo, a[1] + (c[1] - a[1]) * lo)
    return [(a, q, da), (q, c, dc)]


def simplificar(R, cam):
    """Lista de células -> troços (camada, pontos) e posições das vias."""
    trocos, vias = [], []
    atual = [cam[0]]
    for a, c in zip(cam, cam[1:]):
        if a[0] != c[0]:
            trocos.append(atual)
            vias.append(R.xy(a[1], a[2]))
            atual = [c]
        else:
            atual.append(c)
    trocos.append(atual)
    out = []
    for t in trocos:
        pts = [R.xy(i, j) for _, i, j in t]
        lay = t[0][0]
        s = [pts[0]]
        for k in range(1, len(pts) - 1):
            d1 = (pts[k][0] - s[-1][0], pts[k][1] - s[-1][1])
            d2 = (pts[k + 1][0] - pts[k][0], pts[k + 1][1] - pts[k][1])
            if abs(d1[0] * d2[1] - d1[1] * d2[0]) > 1e-9:
                s.append(pts[k])
        s.append(pts[-1])
        out.append((lay, s))
    return out, vias


def tentar(ordem):
    """Encaminha as ligações pela ordem dada numa placa acabada de ler; devolve
    (placa, falhas, comprimento total)."""
    b = pcbnew.LoadBoard(P.PCB)
    R = Raster(b, 0, 0, P.W, P.H)
    nets = b.GetNetsByName()
    falhas, total = [], 0.0
    for k in ordem:
        rede, (ro, po), destinos, w, w0, vias, custo = LIGACOES[k]
        cod = nets[rede].GetNetCode()
        origem = pad_de(b, ro, po)
        for dest in destinos:
            alternativas = dest if isinstance(dest, list) else [dest]
            cam = None
            for rd, pd in alternativas:
                alvo = pad_de(b, rd, pd)
                cam = encaminhar(R, cod, origem, [alvo], w, w0, vias, custo, faixa=P.curto(rede) == 'VCC',
                                 c0=0.2 if P.curto(rede) in ('+5V', 'SW3') else 0.15)
                if cam is not None:
                    break
            if cam is None:
                falhas.append(k)
                continue
            trocos, vs = simplificar(R, cam)
            # a largura fina vale dentro da mesma caixa que encaminhar() usou (pad de origem + 0,8 mm)
            ob = origem.GetBoundingBox()
            cx0, cy0 = mm(ob.GetX()) - P.OX - 0.8, mm(ob.GetY()) - P.OY - 0.8
            cx1, cy1 = mm(ob.GetRight()) - P.OX + 0.8, mm(ob.GetBottom()) - P.OY + 0.8
            caixa = (cx0, cy0, cx1, cy1)
            for lay, pts in trocos:
                for a, c, perto in (q for a0, c0_ in zip(pts, pts[1:]) for q in partir(a0, c0_, caixa)):
                    larg = w0 if perto else w
                    t = pcbnew.PCB_TRACK(b)
                    t.SetStart(P.pt(*a))
                    t.SetEnd(P.pt(*c))
                    t.SetWidth(pcbnew.FromMM(larg))
                    t.SetLayer(CAMADAS[lay])
                    t.SetNet(nets[rede])
                    t.SetLocked(True)
                    b.Add(t)
                    R.marcar_linha(lay, a, c, larg, cod)
                    total += math.hypot(c[0] - a[0], c[1] - a[1])
            for x, y in vs:
                v = pcbnew.PCB_VIA(b)
                v.SetPosition(P.pt(x, y))
                v.SetWidth(pcbnew.FromMM(VIA_D))
                v.SetDrill(pcbnew.FromMM(VIA_F))
                v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                v.SetNet(nets[rede])
                v.SetLocked(True)
                b.Add(v)
                for lay in (F, B):
                    R.marcar_linha(lay, (x, y), (x, y), VIA_D, cod)
                i, j = R.ij(x, y)
                R.vias[i, j] = True
                total += 2.0
            # destinos em cadeia (pino -> condensador -> resistência, PHY -> RJ45 -> terminação):
            # a ligação seguinte parte do pad a que se chegou, sem voltar a passar pela saída fina
            origem = alvo
    return b, falhas, total


def main():
    """Tenta várias ordens: as ligações que falham passam para a frente na tentativa seguinte."""
    ordem = list(range(len(LIGACOES)))
    melhor = None
    vistas = set()
    for tentativa in range(int(os.environ.get('TENTATIVAS', 12))):
        if tuple(ordem) in vistas:
            break
        vistas.add(tuple(ordem))
        b, falhas, total = tentar(ordem)
        chave = (len(set(falhas)), total)
        if melhor is None or chave < melhor[0]:
            melhor = (chave, b, falhas, list(ordem))
        if not falhas:
            break
        f = [k for k in ordem if k in falhas]
        ordem = f + [k for k in ordem if k not in falhas]
    (_, _), b, falhas, ordem = melhor
    pcbnew.SaveBoard(P.PCB, b)
    nomes = [f"{P.curto(LIGACOES[k][0])} {LIGACOES[k][1][0]}.{LIGACOES[k][1][1]}" for k in sorted(set(falhas))]
    print(f'portas: {len(LIGACOES) - len(set(falhas))} de {len(LIGACOES)} ligações pré-encaminhadas'
          f' ({tentativa + 1} tentativas); falharam: {", ".join(nomes) or "nenhuma"}')


if __name__ == '__main__':
    main()
