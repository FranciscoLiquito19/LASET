"""Fecha as ligações que o Freerouting deixou por fazer.

Uso:  python3 fechar.py [rondas [placa]]     ou     python3 fechar.py pre        (depois de ses.py importar e de potencia.py)

Lê as ligações em falta do relatório de DRC do pcbnew (os dois pontos de ancoragem de cada
linha do ratsnest) e encaminha cada uma com um A* em grelha de 0,05 mm, como o portas.py:
  - afastamento da classe (o maior das duas redes: 0,15 mm, 0,2 mm em P5V e BUS, 0,5 mm em
    HV), mais 0,06 mm, e 0,4 mm ao contorno da placa;
  - junto às pontas (1 mm) pista fina com só 0,04 mm de margem, para sair de pads de passo
    fino;
  - vias de 0,5/0,25 mm fora dos pads, longe de furos e de outras vias;
  - respeita as áreas de regras sem pistas ou sem vias (faixa de isolamento), as zonas de
    cobre já cheias em F.Cu/B.Cu e o interior dos circuitos integrados de passo fino;
  - pad de uma rede com plano interior (GND, +3V3, massas isoladas) que ficou solto: pista
    curta até uma via dentro do plano, em vez da ligação que o ratsnest aponta;
  - se não houver caminho, segunda tentativa com a pista fina em todo o percurso.
No fim, cada via das redes de potência passa a grupo de vias (reforcar), até aguentar 1,25
vezes a corrente de projeto.
No fim volta a encher as zonas e repete enquanto o número de ligações em falta descer.
"""
import heapq
import math
import os
import re
import shutil
import sys
import tempfile

import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew, retirar, relatorio_drc  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)
from PIL import Image, ImageDraw
from scipy import ndimage

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import pcb as P  # noqa: E402
import portas as Q  # noqa: E402

RES = Q.RES
F, B, M2 = Q.F, Q.B, 2              # M2: In2, camada mista (plano de +3,3 V com sinais lentos)
CAMADAS = {F: pcbnew.F_Cu, B: pcbnew.B_Cu, M2: pcbnew.In2_Cu}
INTERIORES = {'In1.Cu': pcbnew.In1_Cu, 'In2.Cu': pcbnew.In2_Cu}
HV = ('VIN', 'SW1', 'SW2', 'LA')
AFAST_HV, MARGEM, EXTRA = 0.5, 0.04, 0.06
BORDA = 0.4 + MARGEM          # afastamento ao contorno da placa (regras da placa)
VIA_D, VIA_F = Q.VIA_D, Q.VIA_F
PONTA = 1.0
RPT = os.path.join(tempfile.gettempdir(), 'drc_fechar.rpt')
ULTIMO = None                 # máscaras da última procura (para depurar)

# Pré-encaminhamento (fechar.py pre, antes de planos.py e do Freerouting): as ligações curtas do
# LAN8742A e o RMII entre o PHY e o MCU. O LAN8742A fica entre o RJ45, o J8 e o cristal; se o Freerouting chega primeiro, as vias e
# pistas dos outros fecham as saídas dos pinos 7 a 18 e estas redes ficam por fazer.
PRE = [
    # primeiro as ligações curtas do próprio PHY (cristal, polarização, regulador interno),
    # para o RMII não lhes fechar a passagem
    ('U4', '5', 'Y2', '1'),         # XI
    ('U4', '4', 'Y2', '3'),         # XO
    ('Y2', '1', 'C46', '1'),        # carga do XI
    ('Y2', '3', 'C47', '1'),        # carga do XO
    ('U4', '24', 'R30', '1'),       # RBIAS
    ('U4', '2', 'R31', '1'),        # nINTSEL
    ('U4', '6', 'C44', '1'),        # VDDCR
    ('C44', '1', 'C45', '1'),       # VDDCR, segundo condensador
    ('U4', '7', 'U3', '45'),        # RXD1
    ('U4', '8', 'U3', '44'),        # RXD0
    ('U4', '11', 'U3', '43'),       # CRS_DV
    ('U4', '12', 'U3', '36'),       # MDIO
    ('U4', '13', 'U3', '27'),       # MDC
    ('R94', '2', 'U3', '35'),       # REF_CLK (depois da série de 33 Ohm)
    ('U4', '15', 'U3', '25'),       # NRST
    ('U4', '18', 'U3', '74'),       # TXD1
    ('U4', '16', 'U3', '126'),      # TX_EN
    ('U4', '17', 'U3', '128'),      # TXD0
]


def mm(v):
    return pcbnew.ToMM(v)


def e_hv(nome):
    c = P.curto(nome)
    return c in HV or c.startswith('VIN_')


def afast_classe(nome):
    c = P.curto(nome)
    if e_hv(nome):
        return AFAST_HV
    if c in ('+5V', 'SW3') or nome.startswith(('/CAN FD/CAN', '/RS485')) and P.curto(nome).startswith(('CAN', 'RS485_')):
        return 0.2
    return 0.15


def pode_in2(nome):
    """Só os sinais lentos da classe base passam em In2 (como no DSN, ver ses.py)."""
    c = P.curto(nome)
    if afast_classe(nome) != 0.15 or nome.startswith(('ETH_', '/Ethernet/')) or c.startswith(('HO', 'LO', 'HB')):
        return False
    if c in ('GND', '+3V3', 'CHASSIS') or 'GND' in c or c.startswith(('VISO', 'VIN', 'CSA', 'CSB', 'VCC')):
        return False
    return True


def larguras(nome):
    c = P.curto(nome)
    if e_hv(nome):
        return 0.6, 0.3
    if c in ('+5V', 'SW3', '5V_PRE'):
        return 0.5, 0.25
    if c in ('GND', '+3V3') or 'GND' in c:
        return 0.3, 0.2
    return 0.2, 0.15


# ---------------------------------------------------------------- relatório de DRC
def em_falta(b):
    relatorio_drc(b, RPT)
    t = open(RPT, encoding='utf-8').read()
    pares = []
    for m in re.finditer(r'^\[unconnected_items\][^\n]*\n[^\n]*\n\s+@\(([-\d.]+) mm, ([-\d.]+) mm\): ([^\n]*)\n'
                         r'\s+@\(([-\d.]+) mm, ([-\d.]+) mm\): ([^\n]*)', t, re.M):
        a = (float(m.group(1)) - P.OX, float(m.group(2)) - P.OY, m.group(3))
        c = (float(m.group(4)) - P.OX, float(m.group(5)) - P.OY, m.group(6))
        pares.append((a, c))
    return pares


def item(desc):
    """'Pad 6 [+3V3] of U2 on B.Cu' -> (rede, camadas exteriores, camada interior, é zona)"""
    rede = re.search(r'\[([^\]]+)\]', desc).group(1)
    lays = set()
    if 'F.Cu' in desc:
        lays.add(F)
    if 'B.Cu' in desc:
        lays.add(B)
    if ' on PWR' in desc or 'In2.Cu' in desc:
        lays.add(M2)
    if desc.startswith('Via'):
        lays = {F, B}
    inner = next((v for k, v in INTERIORES.items() if k in desc), None)
    return rede, lays, inner, desc.startswith('Zone')


# ---------------------------------------------------------------- rasterização
def poligonos(ps, R):
    img = Image.new('1', (R.nx, R.ny), 0)
    d = ImageDraw.Draw(img)

    def pts(ch):
        return [((mm(ch.CPoint(k).x) - P.OX - R.x0) / RES, (mm(ch.CPoint(k).y) - P.OY - R.y0) / RES)
                for k in range(ch.PointCount())]
    for i in range(ps.OutlineCount()):
        o = pts(ps.Outline(i))
        if len(o) >= 3:
            d.polygon(o, fill=1)
        for h in range(ps.HoleCount(i)):
            hh = pts(ps.CHole(i, h))
            if len(hh) >= 3:
                d.polygon(hh, fill=0)
    return np.array(img, dtype=bool)


class Mapa(Q.Raster):
    def __init__(self, b):
        super().__init__(b, 0, 0, P.W, P.H)
        # terceira camada (In2): pistas, vias, furos metalizados e zonas que não sejam o +3V3
        self.cu = np.concatenate([self.cu, np.zeros((1, self.ny, self.nx), dtype=np.int32)])
        for t in b.GetTracks():
            if t.Type() == pcbnew.PCB_VIA_T:
                a = (mm(t.GetStart().x) - P.OX, mm(t.GetStart().y) - P.OY)
                self.marcar_linha(M2, a, a, mm(t.GetWidth(pcbnew.F_Cu)), t.GetNetCode())
            elif t.GetLayer() == pcbnew.In2_Cu:
                a = (mm(t.GetStart().x) - P.OX, mm(t.GetStart().y) - P.OY)
                c = (mm(t.GetEnd().x) - P.OX, mm(t.GetEnd().y) - P.OY)
                self.marcar_linha(M2, a, c, mm(t.GetWidth()), t.GetNetCode())
        for fp in b.GetFootprints():
            for p in fp.Pads():
                if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                    bb = p.GetBoundingBox()
                    s_ = self.caixa(mm(bb.GetX()) - P.OX, mm(bb.GetY()) - P.OY, mm(bb.GetRight()) - P.OX,
                                    mm(bb.GetBottom()) - P.OY)
                    self.cu[M2][s_] = (p.GetNetCode() or -1) if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH else -2
        self.sem_pistas = np.zeros((3, self.ny, self.nx), dtype=bool)
        self.sem_vias_area = np.zeros((self.ny, self.nx), dtype=bool)
        self.planos = {}                       # (camada interior, código) -> máscara cheia
        nets = b.GetNetsByName()
        self.classe = {}
        for n in nets.keys():
            self.classe[nets[n].GetNetCode()] = afast_classe(str(n))
        self.grupos = {c: [k for k, v in self.classe.items() if v == c] for c in (0.15, 0.2, AFAST_HV)}
        self.em_in2 = {nets[n].GetNetCode(): pode_in2(str(n)) for n in nets.keys()}
        self.nao_base = self.grupos[0.2] + self.grupos[AFAST_HV]
        jj, ii = np.meshgrid(np.arange(self.nx) * RES, np.arange(self.ny) * RES)
        self.d_borda = np.minimum(np.minimum(jj, P.W - jj), np.minimum(ii, P.H - ii))
        for z in b.Zones():
            if z.GetIsRuleArea():
                if z.GetZoneName() == 'lm5177':
                    self.lm5177 = poligonos(z.Outline(), self)
                if not (z.GetDoNotAllowTracks() or z.GetDoNotAllowVias()):
                    continue
                m = poligonos(z.Outline(), self)
                for lay in (F, B, M2):
                    if z.GetDoNotAllowTracks() and z.IsOnLayer(CAMADAS[lay]):
                        self.sem_pistas[lay] |= m
                if z.GetDoNotAllowVias():
                    self.sem_vias_area |= m
                continue
            for lay in (F, B, M2):
                if z.IsOnLayer(CAMADAS[lay]) and not (lay == M2 and z.GetNetname() == '+3V3'):
                    m = poligonos(z.GetFilledPolysList(CAMADAS[lay]), self)
                    self.cu[lay][m & (self.cu[lay] == 0)] = z.GetNetCode()
            for nome, lid in INTERIORES.items():
                if z.IsOnLayer(lid):
                    m = poligonos(z.GetFilledPolysList(lid), self)
                    k = (lid, z.GetNetCode())
                    self.planos[k] = self.planos.get(k, np.zeros_like(m)) | m
        self.d_sem_pistas = [ndimage.distance_transform_edt(~self.sem_pistas[lay]) * RES for lay in (F, B, M2)]
        self.in2 = self.cu[M2]
        self.d_sem_vias = ndimage.distance_transform_edt(~self.sem_vias_area) * RES
        # onde o .kicad_dru deixa o HV a 0,15 mm: pátios das peças de potência e área do LM5177
        self.relax = np.zeros((self.ny, self.nx), dtype=bool)
        for ref in RELAX:
            fp = b.FindFootprintByReference(ref)
            if fp is not None:
                for cy in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
                    self.relax |= poligonos(fp.GetCourtyard(cy), self)
        if self.relax.any():
            self.relax = ndimage.binary_erosion(self.relax, iterations=int(0.3 / RES))
        if getattr(self, 'lm5177', None) is not None:
            self.relax |= self.lm5177


# ---------------------------------------------------------------- A*
def caminho(R, cod, ini, alvo_pts, alvo_mask, w, w0, via_fim, castigo=None, extra=EXTRA, alvo_extra=None):
    """ini: (x, y, camadas); alvo_pts: lista de (x, y, camadas); alvo_mask: máscara (2, ny, nx)
    extra (planos) ou None. Devolve (nós (camada, i, j), máscaras) ou None."""
    NL = 3 if R.em_in2.get(cod, False) else 2       # In2 só para sinais lentos da classe base
    cs = R.classe.get(cod, 0.15)                     # afastamento da classe da própria rede
    cs_p = 0.15 if cs == AFAST_HV else cs            # nas pontas o HV vale 0,15 (regras do .kicad_dru)
    outros = [(R.cu[lay] != 0) & (R.cu[lay] != cod) for lay in (F, B, M2)]
    d = {}                                           # distância ao cobre de outras redes, por classe
    for c, cods in R.grupos.items():
        for lay in (F, B, M2):
            m = outros[lay] & (np.isin(R.cu[lay], cods) if c != 0.15 else ~np.isin(R.cu[lay], R.nao_base))
            d[c, lay] = ndimage.distance_transform_edt(~m) * RES
    corpo = [np.zeros((R.ny, R.nx), dtype=bool) for _ in (F, B, M2)]
    for lado, m in getattr(R, 'corpo_lado', {}).values():
        corpo[lado] |= m
    ponta = np.zeros((R.ny, R.nx), dtype=bool)
    for x, y, _ in [ini] + alvo_pts:
        ponta[R.caixa(x - PONTA, y - PONTA, x + PONTA, y + PONTA)] = True
    proprio = [(R.cu[lay] == cod) & ~R.sem_pistas[lay] for lay in range(NL)]

    def afastado(lay, meia, propria, extra):
        m = np.ones((R.ny, R.nx), dtype=bool)
        for c in R.grupos:
            m &= d[c, lay] > meia + max(propria, c) + extra
        if (propria == AFAST_HV or AFAST_HV in R.grupos) and R.relax.any():
            # dentro dos pátios de potência o HV (próprio ou alheio) fica a 0,15 mm
            mr = np.ones((R.ny, R.nx), dtype=bool)
            for c in R.grupos:
                cc = 0.15 if c == AFAST_HV else c
                pp = 0.15 if propria == AFAST_HV else propria
                mr &= d[c, lay] > meia + max(pp, cc) + extra
            m |= R.relax & mr
        return m
    larga, fina = [], []
    for lay in range(NL):
        base = ~corpo[lay]
        larga.append(base & (R.d_borda > w / 2 + BORDA) & (R.d_sem_pistas[lay] > w / 2 + MARGEM)
                     & afastado(lay, w / 2, cs, extra))
        fina.append(base & ponta & (R.d_borda > w0 / 2 + BORDA) & (R.d_sem_pistas[lay] > w0 / 2 + MARGEM)
                    & afastado(lay, w0 / 2, cs_p, MARGEM))
    ok = [larga[lay] | fina[lay] | proprio[lay] for lay in range(NL)]
    furo_d = ndimage.distance_transform_edt(~R.furo) * RES
    pad_d = ndimage.distance_transform_edt(~R.pad) * RES
    via_d = ndimage.distance_transform_edt(~R.vias) * RES
    via_ok = afastado(F, VIA_D / 2, cs, MARGEM) & afastado(B, VIA_D / 2, cs, MARGEM) \
        & afastado(M2, VIA_D / 2, cs, MARGEM) \
        & (pad_d > VIA_D / 2 + 0.1) & (furo_d > VIA_D / 2 + 0.3) & (via_d > 0.55) \
        & (R.d_borda > VIA_D / 2 + BORDA) & (R.d_sem_vias > VIA_D / 2 + MARGEM) & ~R.sem_vias \
        & True
    via_propria = proprio[F] & proprio[B] & (via_d <= 0.2)      # vias da rede que já existem
    alvo = np.zeros((NL, R.ny, R.nx), dtype=bool)
    for x, y, lays in alvo_pts:
        for lay in lays:
            alvo[lay][R.caixa(x - 0.08, y - 0.08, x + 0.08, y + 0.08)] = True
    if alvo_mask is not None:
        alvo[:2] |= alvo_mask[:2] & via_ok[None]
    if alvo_extra is not None:
        alvo[:2] |= alvo_extra[:2]
    if not alvo.any():
        return None
    ii, jj = np.nonzero(alvo.any(axis=0))
    ty, tx = float(np.mean(ii)), float(np.mean(jj))
    h = (lambda i, j: 0.0) if alvo_mask is not None else (lambda i, j: math.hypot(i - ty, j - tx) * RES * 0.9)
    x, y, lays = ini
    si, sj = R.ij(x, y)
    fila, g, prev = [], {}, {}
    for lay in [l_ for l_ in lays if l_ < NL]:
        n = (lay, si, sj)
        g[n] = 0.0
        heapq.heappush(fila, (h(si, sj), 0.0, n))
    passos = [(-1, 0, 1), (1, 0, 1), (0, -1, 1), (0, 1, 1), (-1, -1, 1.4142), (-1, 1, 1.4142), (1, -1, 1.4142),
              (1, 1, 1.4142)]
    vistos, fim = 0, None
    while fila:
        _, gc, no = heapq.heappop(fila)
        if gc > g.get(no, 1e18) + 1e-9:
            continue
        lay, i, j = no
        vistos += 1
        if alvo[lay, i, j]:
            fim = no
            break
        if vistos > 1500000:
            break
        for di, dj, c in passos:
            ni, nj = i + di, j + dj
            if not (0 <= ni < R.ny and 0 <= nj < R.nx) or not ok[lay][ni, nj]:
                continue
            # cobre já existente da própria rede é barato: reaproveita-se; a saída dos pinos
            # que ainda faltam (castigo) é cara; In2 custa mais (é o plano de +3,3 V)
            f = 0.3 if proprio[lay][ni, nj] else 6.0 if castigo is not None and lay < 2 and castigo[lay, ni, nj] \
                else 1.5 if lay == M2 else 1.0
            nc = gc + c * RES * f
            k = (lay, ni, nj)
            if nc < g.get(k, 1e18):
                g[k] = nc
                prev[k] = no
                heapq.heappush(fila, (nc + h(ni, nj), nc, k))
        if via_ok[i, j] or via_propria[i, j]:
            for l2 in range(NL):
                if l2 == lay:
                    continue
                k = (l2, i, j)
                nc = gc + (0.05 if via_propria[i, j] else 1.0)
                if ok[l2][i, j] and nc < g.get(k, 1e18):
                    g[k] = nc
                    prev[k] = no
                    heapq.heappush(fila, (nc + h(i, j), nc, k))
    global ULTIMO
    ULTIMO = (ok, via_ok, vistos, larga, fina)
    if fim is None:
        return None
    cam = [fim]
    while cam[-1] in prev:
        cam.append(prev[cam[-1]])
    cam.reverse()
    fundo = [ndimage.binary_erosion(proprio[lay], structure=np.ones((3, 3), dtype=bool)) for lay in range(NL)]
    no_extra = alvo_extra is not None and fim[0] < 2 and bool(alvo_extra[fim])
    return cam, {'larga': larga, 'fina': fina, 'proprio': proprio, 'fundo': fundo, 'ponta': ponta,
                 'no_extra': no_extra}


def _visivel(R, mask, a, c):
    n = max(1, int(math.hypot(c[0] - a[0], c[1] - a[1]) / (RES / 2)))
    for k in range(n + 1):
        i, j = R.ij(a[0] + (c[0] - a[0]) * k / n, a[1] + (c[1] - a[1]) * k / n)
        if not mask[i, j]:
            return False
    return True


def _esticar(R, mask, pts):
    """Puxa o fio: liga cada ponto ao mais distante que se vê em linha reta pela máscara."""
    out, k = [pts[0]], 0
    while k < len(pts) - 1:
        m = min(len(pts) - 1, k + 120)
        while m > k + 1 and not _visivel(R, mask, pts[k], pts[m]):
            m -= 1
        out.append(pts[m])
        k = m
    return out


def desenhar(b, R, net, cam, M, w, w0, x0y0, x1y1, via_fim):
    """Desenha só as partes novas do caminho (o cobre da própria rede já existe), com 2 células
    de sobreposição (até uma célula com cobre à volta, ou até ao ponto de ancoragem nas pontas)
    para a ligação ficar dentro do cobre, largura fina junto às pontas e o fio
    esticado em linha reta onde a máscara deixa."""
    cod = net.GetNetCode()
    novo = [not M['proprio'][lay][i, j] for lay, i, j in cam]
    # troços por camada (uma mudança de camada é o mesmo (i, j) repetido)
    trocos, vias = [[0]], []
    for k in range(1, len(cam)):
        if cam[k][0] != cam[k - 1][0]:
            vias.append(k)
            trocos.append([k])
        else:
            trocos[-1].append(k)
    n_pistas = 0
    for idx in trocos:
        lay = cam[idx[0]][0]
        # corridas de células novas, alargadas 2 células para dentro do cobre existente
        corr, k = [], 0
        while k < len(idx):
            if not novo[idx[k]]:
                k += 1
                continue
            s = k
            while k < len(idx) and novo[idx[k]]:
                k += 1
            # até à ponta do caminho quando o resto é o próprio item de origem/destino (os
            # extremos ficam no ponto de ancoragem, dentro do item); no meio, 4 células
            # no meio, para dentro do cobre até uma célula com o cobre todo à volta (máx. 12)
            def dentro(q):
                _, i_, j_ = cam[idx[q]]
                return M['fundo'][lay][i_, j_]
            if idx[0] == 0 and not any(novo[q] for q in idx[:s]):
                ini = 0
            else:
                ini = max(s - 1, 0)
                while ini > 0 and ini > s - 12 and not dentro(ini):
                    ini -= 1
            if idx[-1] == len(cam) - 1 and not any(novo[q] for q in idx[k:]):
                fim = len(idx) - 1
            else:
                fim = min(k, len(idx) - 1)
                while fim < len(idx) - 1 and fim < k + 12 and not dentro(fim):
                    fim += 1
            corr.append((ini, fim))
        for s, e in corr:
            sel = idx[s:e + 1]
            # sub-corridas por largura: fina na zona das pontas e no cobre existente
            sub, cur = [], None
            for k in sel:
                _, i, j = cam[k]
                f = bool(M['ponta'][i, j]) or not novo[k]
                if cur is None or cur[0] != f:
                    if cur is not None:
                        cur[1].append(k)        # ponto comum entre sub-corridas
                    cur = (f, [k])
                    sub.append(cur)
                else:
                    cur[1].append(k)
            for f, ks in sub:
                pts = [R.xy(*cam[k][1:]) for k in ks]
                if ks[0] == 0:
                    pts[0] = x0y0
                if ks[-1] == len(cam) - 1 and x1y1 is not None:
                    pts[-1] = x1y1
                larg = w0 if f else w
                mask = (M['fina'][lay] | M['larga'][lay]) if f else M['larga'][lay]
                pts = _esticar(R, mask, pts) if len(pts) > 2 else pts
                for a, c in zip(pts, pts[1:]):
                    if math.hypot(c[0] - a[0], c[1] - a[1]) < 1e-6:
                        continue
                    t = pcbnew.PCB_TRACK(b)
                    t.SetStart(P.pt(*a))
                    t.SetEnd(P.pt(*c))
                    t.SetWidth(pcbnew.FromMM(larg))
                    t.SetLayer(CAMADAS[lay])
                    t.SetNet(net)
                    b.Add(t)
                    R.marcar_linha(lay, a, c, larg, cod)
                    n_pistas += 1
    pos_vias = [R.xy(*cam[k][1:]) for k in vias]
    if via_fim:
        pos_vias.append(R.xy(*cam[-1][1:]))
    for x, y in pos_vias:
        i, j = R.ij(x, y)
        if R.vias[max(i - 5, 0):i + 6, max(j - 5, 0):j + 6].any() and \
                all(R.cu[lay][i, j] == cod for lay in (F, B)):
            continue                        # já há uma via da rede aqui
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(P.pt(x, y))
        v.SetWidth(pcbnew.FromMM(VIA_D))
        v.SetDrill(pcbnew.FromMM(VIA_F))
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetNet(net)
        b.Add(v)
        for lay in (F, B, M2):
            R.marcar_linha(lay, (x, y), (x, y), VIA_D, cod)
        R.vias[i, j] = True
    return n_pistas, len(pos_vias)


def _proteger(nome):
    c = P.curto(nome)
    return e_hv(nome) or c in ('+5V', 'SW3', '5V_PRE')


def arrancar(b, pontos, raio, cod_proprio):
    """Tira as pistas e vias não bloqueadas de outras redes (sem ser de potência) a menos de
    raio mm dos pontos; devolve o que tirou, para repor se não servir."""
    fora = []
    for t in list(b.GetTracks()):
        if t.IsLocked() or t.GetNetCode() == cod_proprio or _proteger(t.GetNetname()):
            continue
        if t.GetLayer() not in (pcbnew.F_Cu, pcbnew.B_Cu) and t.Type() != pcbnew.PCB_VIA_T:
            continue
        a = (mm(t.GetStart().x) - P.OX, mm(t.GetStart().y) - P.OY)
        c = (mm(t.GetEnd().x) - P.OX, mm(t.GetEnd().y) - P.OY)
        for x, y in pontos:
            # distância do ponto ao segmento
            vx, vy = c[0] - a[0], c[1] - a[1]
            L2 = vx * vx + vy * vy
            u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / L2))
            if math.hypot(a[0] + u * vx - x, a[1] + u * vy - y) < raio:
                # cópias dos valores: o objeto deixa de existir quando sai da placa
                fora.append((t.Type() == pcbnew.PCB_VIA_T, (t.GetStart().x, t.GetStart().y),
                             (t.GetEnd().x, t.GetEnd().y),
                             t.GetWidth(pcbnew.F_Cu) if t.Type() == pcbnew.PCB_VIA_T else t.GetWidth(),
                             t.GetDrill() if t.Type() == pcbnew.PCB_VIA_T else 0, t.GetLayer(), t.GetNetname()))
                retirar(b, t)
                break
    return fora


def repor(b, fora):
    nets = b.GetNetsByName()
    for via, a, c, w, f, lay, nome in fora:
        net = nets[nome]
        a, c = pcbnew.VECTOR2I(*a), pcbnew.VECTOR2I(*c)
        if via:
            v = pcbnew.PCB_VIA(b)
            v.SetPosition(a)
            v.SetWidth(w)
            v.SetDrill(f)
            v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            v.SetNet(net)
            b.Add(v)
        else:
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(a)
            t.SetEnd(c)
            t.SetWidth(w)
            t.SetLayer(lay)
            t.SetNet(net)
            b.Add(t)


def ronda(b, arrancar_max=0, guardar=None):
    pares = em_falta(b)
    if os.environ.get('FECHAR_PRIMEIRO'):
        # (desembaracar.py) primeiro a ligação para que se arrancou espaço
        px, py = map(float, os.environ['FECHAR_PRIMEIRO'].split(','))
        pares.sort(key=lambda pr: min(math.hypot(pr[0][0] - px, pr[0][1] - py), math.hypot(pr[1][0] - px, pr[1][1] - py)))
    if guardar:
        guardar(len(pares))            # estado antes de mexer, para poder voltar ao melhor
    if not pares:
        return 0, 0
    R = Mapa(b)
    nets = b.GetNetsByName()
    feitas = 0
    # redes com plano interior: cada pad solto ganha uma via para o plano (o ratsnest aponta
    # para a pista mais perto, mas a ligação certa é a descida ao plano)
    planos_rede = {}
    for (lid, cod), m in R.planos.items():
        # só a maior parte ligada do plano: uma ilha de In2 cortada por pistas não serve
        lab, n = ndimage.label(m)
        if n > 1:
            tam = ndimage.sum(np.ones_like(m), lab, index=range(1, n + 1))
            m = lab == (int(np.argmax(tam)) + 1)
        planos_rede[cod] = planos_rede.get(cod, np.zeros_like(m)) | m
    pads_ao_plano = set()
    for (xa, ya, da), (xb, yb, db) in pares:
        ra, la, ia, za = item(da)
        rb, lb, ib, zb = item(db)
        cod = nets[ra].GetNetCode()
        if cod in planos_rede:
            for x, y, dsc, lays in ((xa, ya, da, la), (xb, yb, db, lb)):
                if dsc.startswith(('Pad', 'Via', 'Track')) and lays and (round(x, 2), round(y, 2)) not in pads_ao_plano:
                    pads_ao_plano.add((round(x, 2), round(y, 2)))
                    w, w0 = larguras(ra)
                    plano = planos_rede[cod]
                    # também serve chegar a uma via ou furo metalizado da rede que já desce ao plano
                    ja = ndimage.binary_dilation(R.vias, iterations=3) | R.furo
                    ja = np.stack([ja & (R.cu[F] == cod), ja & (R.cu[B] == cod)])
                    r = caminho(R, cod, (x, y, lays), [], np.stack([plano, plano]), w, w0, True, alvo_extra=ja)
                    if r is None:
                        w = w0
                        r = caminho(R, cod, (x, y, lays), [], np.stack([plano, plano]), w0, w0, True, extra=MARGEM,
                                    alvo_extra=ja)
                    if r is None and arrancar_max > 0:
                        fora = arrancar(b, [(x, y)], 1.2, cod)
                        if fora:
                            R = Mapa(b)
                            r = caminho(R, cod, (x, y, lays), [], np.stack([plano, plano]), w0, w0, True,
                                        extra=MARGEM)
                            if r is None:
                                repor(b, fora)
                                R = Mapa(b)
                            else:
                                arrancar_max -= 1
                    if r is None:
                        print(f'  sem caminho: {P.curto(ra)} ({x:.2f}, {y:.2f}) -> plano')
                        continue
                    cam, M = r
                    desenhar(b, R, nets[ra], cam, M, w, w0, (x, y), None, not M['no_extra'])
                    feitas += 1
            continue
        if not la and not lb:
            continue
        if not la:                     # a origem tem de estar em F.Cu ou B.Cu
            (xa, ya, ra, la, ia, za), (xb, yb, rb, lb, ib, zb) = (xb, yb, rb, lb, ib, zb), (xa, ya, ra, la, ia, za)
        net = nets[ra]
        w, w0 = larguras(ra)
        mask, via_fim, x1y1 = None, False, (xb, yb)
        alvos = [(xb, yb, lb)] if lb else []
        if not lb and ib is not None:
            plano = R.planos.get((ib, net.GetNetCode()))
            if plano is None:
                continue
            mask = np.stack([plano, plano])
            via_fim, x1y1 = True, None
            alvos = []
        r = caminho(R, net.GetNetCode(), (xa, ya, la), alvos, mask, w, w0, via_fim)
        if r is None:                  # segunda tentativa: pista fina em todo o caminho, margem mínima
            w = w0
            r = caminho(R, net.GetNetCode(), (xa, ya, la), alvos, mask, w0, w0, via_fim, extra=MARGEM)
        if r is None and arrancar_max > 0:
            # terceira: arrancar o que o Freerouting pôs à volta das pontas e tentar outra vez;
            # o que se arrancou volta a aparecer em falta e é refeito na ronda seguinte
            pts = [(xa, ya)] + ([(xb, yb)] if alvos else [])
            fora = arrancar(b, pts, 1.2, net.GetNetCode())
            if fora:
                R = Mapa(b)
                r = caminho(R, net.GetNetCode(), (xa, ya, la), alvos, mask, w0, w0, via_fim, extra=MARGEM)
                if r is None:
                    repor(b, fora)
                    R = Mapa(b)
                else:
                    arrancar_max -= 1
        if r is None:
            print(f'  sem caminho: {P.curto(ra)} ({xa:.2f}, {ya:.2f}) -> ({xb:.2f}, {yb:.2f})')
            continue
        cam, M = r
        desenhar(b, R, net, cam, M, w, w0, (xa, ya), x1y1, via_fim)
        feitas += 1
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    return len(pares), feitas


def pre():
    """Encaminha a lista PRE; tenta várias ordens (as que falham passam para a frente)."""
    ordem = list(range(len(PRE)))
    melhor, vistas = None, set()
    for tentativa in range(int(os.environ.get('TENTATIVAS', 8))):
        if tuple(ordem) in vistas:
            break
        vistas.add(tuple(ordem))
        b, falhas, total = _pre(ordem)
        if melhor is None or (len(falhas), total) < melhor[0]:
            melhor = ((len(falhas), total), b, falhas)
        if not falhas:
            break
        ordem = [k for k in ordem if k in falhas] + [k for k in ordem if k not in falhas]
    _, b, falhas = melhor
    pcbnew.SaveBoard(P.PCB, b)
    nomes = [P.curto(Q.pad_de(b, PRE[k][0], PRE[k][1]).GetNetname()) for k in falhas]
    print(f'fechar pre: {len(PRE) - len(falhas)} de {len(PRE)} ligações do PHY ({tentativa + 1} tentativas); '
          f'falharam: {", ".join(nomes) or "nenhuma"}')


def _pre(ordem):
    b = pcbnew.LoadBoard(P.PCB)
    R = Mapa(b)
    nets = b.GetNetsByName()

    def ponto(ref, num):
        pd = Q.pad_de(b, ref, num)
        x, y = mm(pd.GetPosition().x) - P.OX, mm(pd.GetPosition().y) - P.OY
        return x, y, F if pd.IsOnLayer(pcbnew.F_Cu) else B, pd
    falhas, total = [], 0.0
    for n, k in enumerate(ordem):
        ra, na, rb, nb = PRE[k]
        xa, ya, la, pa = ponto(ra, na)
        xb, yb, lb, _ = ponto(rb, nb)
        # saída dos pinos que ainda faltam: cara, para esta ligação não lhes passar à frente
        castigo = np.zeros((2, R.ny, R.nx), dtype=bool)
        for k2 in ordem[n + 1:]:
            for ref, num in (PRE[k2][:2], PRE[k2][2:]):
                x, y, lay, _ = ponto(ref, num)
                castigo[lay][R.caixa(x - 0.7, y - 0.7, x + 0.7, y + 0.7)] = True
        net = nets[pa.GetNetname()]
        w, w0 = larguras(pa.GetNetname())
        r = caminho(R, net.GetNetCode(), (xa, ya, {la}), [(xb, yb, {lb})], None, w, w0, False, castigo)
        if r is None:
            falhas.append(k)
            continue
        cam, M = r
        antes = {t.m_Uuid.AsString() for t in b.GetTracks()}
        desenhar(b, R, net, cam, M, w, w0, (xa, ya), (xb, yb), False)
        for t in b.GetTracks():
            if t.m_Uuid.AsString() not in antes:
                t.SetLocked(True)          # o Freerouting não mexe nelas
                total += mm(t.GetLength()) if t.Type() != pcbnew.PCB_VIA_T else 2.0
    return b, falhas, total


# Corrente de projeto das redes de potência (README: entrada 1,6 A a 4,5 V; bobine 2,5 A de pico)
# (valores eficazes: no modo elevador a corrente na bobine é a de entrada, 1,6 A, mais a ondulação).
# O +5 V não entra: distribui-se por muitas vias, cada uma com parte da corrente.
CORRENTE = {'VIN': 1.6, '/Alimentação/VIN_F': 1.6, '/Alimentação/VIN_RAW': 1.6, '/Alimentação/SW1': 1.6,
            '/Alimentação/SW2': 1.6, '/Alimentação/LA': 1.6, '/Alimentação/5V_PRE': 1.3}
# Peças onde o .kicad_dru deixa o HV a 0,15 mm (regra "HV dentro dos componentes de potência")
RELAX = ('U1', 'Q1', 'Q2', 'Q3', 'Q4', 'D1', 'D2', 'F1', 'J1', 'C8', 'C10', 'C107', 'C108', 'C9', 'R11', 'R12',
         'R1', 'R10', 'L1')
VIA_HV_D, VIA_HV_F, PISTA_HV = 0.6, 0.3, 0.8


def i_via(furo):
    """IPC-2221, tubo de 18 um como condutor interior, +20 °C (A)."""
    return 0.024 * 20 ** 0.44 * (math.pi * furo * 0.018 / 0.0254 ** 2) ** 0.725


def reforcar(b):
    """Cada via de uma rede de potência passa a grupo de vias ligadas por pistas curtas nas duas
    faces, até a soma aguentar 1,25 vezes a corrente de projeto. O Freerouting põe uma via só
    em cada mudança de face, que a 0,3 mm de furo leva cerca de 1 A."""
    R = Mapa(b)
    nets = b.GetNetsByName()
    postas = 0
    # dentro do pátio (courtyard) destas peças, menos a margem da via, vale 0,15 mm
    relax = np.zeros((R.ny, R.nx), dtype=bool)
    for ref in RELAX:
        fp = b.FindFootprintByReference(ref)
        if fp is None:
            continue
        for cy in (pcbnew.F_CrtYd, pcbnew.B_CrtYd):
            relax |= poligonos(fp.GetCourtyard(cy), R)
    relax = ndimage.binary_erosion(relax, iterations=int(0.1 / RES)) if relax.any() else relax
    for nome, i in CORRENTE.items():
        if nome not in nets:
            continue
        net = nets[nome]
        cod = net.GetNetCode()
        # as vias bloqueadas destas redes são as das ligações Kelvin (portas.py): sem corrente
        vias = [t for t in b.GetTracks() if t.Type() == pcbnew.PCB_VIA_T and t.GetNetCode() == cod
                and not t.IsLocked()]
        feitos = []
        for v in vias:
            x0, y0 = mm(v.GetPosition().x) - P.OX, mm(v.GetPosition().y) - P.OY
            if any(math.hypot(x0 - a, y0 - c) < 2.0 for a, c in feitos):
                continue
            feitos.append((x0, y0))
            grupo = [u for u in vias if math.hypot(mm(u.GetPosition().x) - P.OX - x0,
                                                     mm(u.GetPosition().y) - P.OY - y0) < 2.0]
            falta = math.ceil(1.25 * i / i_via(VIA_HV_F)) - len(grupo)
            if falta <= 0:
                continue
            cs = R.classe.get(cod, 0.15)
            outros = [(R.cu[lay] != 0) & (R.cu[lay] != cod) for lay in (F, B)]
            d = {}
            for c, cods in R.grupos.items():
                for lay in (F, B):
                    m = outros[lay] & (np.isin(R.cu[lay], cods) if c != 0.15 else ~np.isin(R.cu[lay], R.nao_base))
                    d[c, lay] = ndimage.distance_transform_edt(~m) * RES
            furo_d = ndimage.distance_transform_edt(~R.furo) * RES
            pad_d = ndimage.distance_transform_edt(~R.pad) * RES
            in2_d = ndimage.distance_transform_edt(~((R.in2 != 0) & (R.in2 != cod))) * RES

            def livre(lay, x, y, meia):
                i_, j_ = R.ij(x, y)
                if not (0 <= i_ < R.ny and 0 <= j_ < R.nx):
                    return False
                if cs == AFAST_HV and relax[i_, j_]:
                    return all(d[c, lay][i_, j_] > meia + 0.15 + MARGEM for c in R.grupos) \
                        and R.d_borda[i_, j_] > meia + BORDA and R.d_sem_pistas[lay][i_, j_] > meia + MARGEM
                return all(d[c, lay][i_, j_] > meia + max(cs, c) + MARGEM for c in R.grupos) \
                    and R.d_borda[i_, j_] > meia + BORDA and R.d_sem_pistas[lay][i_, j_] > meia + MARGEM
            for r_ in (0.9, 1.1, 1.35, 1.7, 2.1):
                for k in range(24):
                    if falta <= 0:
                        break
                    a = 2 * math.pi * k / 24
                    x, y = x0 + r_ * math.cos(a), y0 + r_ * math.sin(a)
                    i_, j_ = R.ij(x, y)
                    if not (0 <= i_ < R.ny and 0 <= j_ < R.nx):
                        continue
                    if in2_d[i_, j_] < VIA_HV_D / 2 + cs + MARGEM:
                        continue
                    if pad_d[i_, j_] < VIA_HV_D / 2 + 0.1 or furo_d[i_, j_] < VIA_HV_D / 2 + 0.3 \
                            or R.d_sem_vias[i_, j_] < VIA_HV_D / 2 + MARGEM or R.sem_vias[i_, j_]:
                        continue
                    # afastamento furo a furo (0,25 mm) às vias da própria rede já postas
                    if any(math.hypot(mm(u.GetPosition().x) - P.OX - x, mm(u.GetPosition().y) - P.OY - y)
                           < VIA_HV_F + 0.3 for u in b.GetTracks() if u.Type() == pcbnew.PCB_VIA_T):
                        continue
                    n = max(2, int(r_ / (RES / 2)))
                    ok = all(livre(lay, x, y, VIA_HV_D / 2) for lay in (F, B)) and all(
                        livre(lay, x0 + (x - x0) * q / n, y0 + (y - y0) * q / n, PISTA_HV / 2)
                        for lay in (F, B) for q in range(n + 1))
                    if not ok:
                        continue
                    nv = pcbnew.PCB_VIA(b)
                    nv.SetPosition(P.pt(x, y))
                    nv.SetWidth(pcbnew.FromMM(VIA_HV_D))
                    nv.SetDrill(pcbnew.FromMM(VIA_HV_F))
                    nv.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
                    nv.SetNet(net)
                    b.Add(nv)
                    R.marcar_linha(F, (x, y), (x, y), VIA_HV_D, cod)
                    R.marcar_linha(B, (x, y), (x, y), VIA_HV_D, cod)
                    R.vias[i_, j_] = True
                    for lay in (F, B):
                        t = pcbnew.PCB_TRACK(b)
                        t.SetStart(P.pt(x0, y0))
                        t.SetEnd(P.pt(x, y))
                        t.SetWidth(pcbnew.FromMM(PISTA_HV))
                        t.SetLayer(CAMADAS[lay])
                        t.SetNet(net)
                        b.Add(t)
                        R.marcar_linha(lay, (x0, y0), (x, y), PISTA_HV, cod)
                    falta -= 1
                    postas += 1
            if falta > 0:
                print(f'  reforço incompleto: {P.curto(nome)} em ({x0:.2f}, {y0:.2f}), faltam {falta} vias')
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    print(f'fechar: {postas} vias de reforço nas redes de potência')


def leque(ref='U3', anel=(0.6, 3.0)):
    """Saída dos pinos de sinal do MCU: pista curta em B.Cu até uma via no anel à volta do
    pátio, para o Freerouting ligar depois por F.Cu (com o LQFP-144 em B.Cu e os planos
    interiores, sem isto as filas de pinos ficam fechadas pelas peças e pistas de B.Cu).
    Ficam de fora as redes de plano, os pinos já ligados e os que têm o outro extremo a
    menos de 4 mm na mesma face (condensadores e cristal encostados)."""
    b = pcbnew.LoadBoard(P.PCB)
    R = Mapa(b)
    fp = b.FindFootprintByReference(ref)
    lay = B if fp.IsFlipped() else F
    cy_ = fp.GetCourtyard(pcbnew.B_CrtYd if lay == B else pcbnew.F_CrtYd)
    m_cy = poligonos(cy_, R)
    d_cy = ndimage.distance_transform_edt(~m_cy) * RES
    zona = (d_cy > anel[0]) & (d_cy < anel[1])
    planos = {cod for (_, cod) in R.planos}
    nets = b.GetNetsByNetcode()
    pads = {}
    for f2 in b.GetFootprints():
        for p in f2.Pads():
            pads.setdefault(p.GetNetCode(), []).append((f2.GetReference(), p))
    cx, cy = mm(fp.GetPosition().x) - P.OX, mm(fp.GetPosition().y) - P.OY
    lista = []
    for p in fp.Pads():
        cod = p.GetNetCode()
        if cod <= 0 or cod in planos:
            continue
        x, y = mm(p.GetPosition().x) - P.OX, mm(p.GetPosition().y) - P.OY
        outros = [(r, q) for r, q in pads.get(cod, []) if r != ref]
        if not outros:
            continue
        i, j = R.ij(x, y)
        # já tem pista (pré-encaminhamento)?
        if any(t.GetNetCode() == cod and t.Type() != pcbnew.PCB_VIA_T and
               (t.GetStart() == p.GetPosition() or t.GetEnd() == p.GetPosition()) for t in b.GetTracks()):
            continue
        mesma = any(q.IsOnLayer(CAMADAS[lay]) and math.hypot(mm(q.GetPosition().x) - P.OX - x,
                                                            mm(q.GetPosition().y) - P.OY - y) < 4.0
                    for _, q in outros)
        if mesma:
            continue
        lista.append((math.atan2(y - cy, x - cx), x, y, p))
    lista.sort()
    feitas, falhas = 0, []
    alvo = np.stack([zona, zona])
    for n, (_, x, y, p) in enumerate(lista):
        # à frente dos pinos que faltam: caro, para cada saída não fechar as vizinhas
        castigo = np.zeros((2, R.ny, R.nx), dtype=bool)
        for _, x2, y2, _ in lista[n + 1:]:
            ux, uy = (math.copysign(1, x2 - cx), 0.0) if abs(x2 - cx) > abs(y2 - cy) else (0.0, math.copysign(1, y2 - cy))
            for k in (0.0, 0.8, 1.5):
                qx, qy = x2 + ux * k, y2 + uy * k
                castigo[lay][R.caixa(qx - 0.15, qy - 0.15, qx + 0.15, qy + 0.15)] = True
        net = nets[p.GetNetCode()]
        w, w0 = larguras(net.GetNetname())
        r = caminho(R, p.GetNetCode(), (x, y, {lay}), [], alvo, w0, w0, True, castigo, extra=MARGEM)
        if r is None:
            falhas.append(p.GetNumber())
            continue
        cam, M = r
        antes = {t.m_Uuid.AsString() for t in b.GetTracks()}
        desenhar(b, R, net, cam, M, w0, w0, (x, y), None, True)
        for t in b.GetTracks():
            if t.m_Uuid.AsString() not in antes:
                t.SetLocked(True)
        feitas += 1
    pcbnew.SaveBoard(P.PCB, b)
    print(f'fechar leque: {feitas} de {len(lista)} pinos de {ref} com via de saída'
          f'{"; sem lugar: " + ", ".join(falhas) if falhas else ""}')


def main():
    if len(sys.argv) > 1 and sys.argv[1] == 'pre':
        return pre()
    if len(sys.argv) > 1 and sys.argv[1] == 'leque':
        return leque()
    rondas = int(sys.argv[1]) if len(sys.argv) > 1 else 8
    placa = sys.argv[2] if len(sys.argv) > 2 else P.PCB
    b = pcbnew.LoadBoard(placa)
    melhor_ficheiro = placa.replace('.kicad_pcb', '') + '_melhor.kicad_pcb'
    melhor, antes, arrancar_ = None, None, 0

    def guardar(n):
        nonlocal melhor
        if melhor is None or n < melhor:
            melhor = n
            pcbnew.SaveBoard(melhor_ficheiro, b)
    for k in range(rondas):
        n, feitas = ronda(b, arrancar_, guardar)
        print(f'fechar: ronda {k + 1}: {n} em falta, {feitas} encaminhadas'
              f'{" (a arrancar)" if arrancar_ else ""}', flush=True)
        if n == 0:
            break
        if feitas == 0 or (antes is not None and n >= antes):
            break                      # sem progresso (arrancar pistas não ajudou e o SWIG não o aguenta)
        antes = n
        pcbnew.SaveBoard(placa, b)
    n_fim = len(em_falta(b))
    if melhor is not None and n_fim > melhor and os.path.exists(melhor_ficheiro):
        # copiar por cima e abrir com o nome da placa, para ler as regras do .kicad_pro/.kicad_dru
        shutil.copyfile(melhor_ficheiro, placa)
        b = pcbnew.LoadBoard(placa)
        pcbnew.ZONE_FILLER(b).Fill(b.Zones())
        print(f'fechar: volta ao melhor estado ({melhor} em falta)')
    if os.environ.get('FECHAR_REFORCAR', '1') != '0':
        reforcar(b)
    pcbnew.SaveBoard(placa, b)
    for ext in ('.kicad_pcb', '.kicad_pro', '.kicad_prl'):     # (o SaveBoard também escreve o projeto)
        f = melhor_ficheiro.replace('.kicad_pcb', ext)
        if os.path.exists(f):
            os.remove(f)
    print(f'fechar: {len(em_falta(b))} ligações em falta no fim')


if __name__ == '__main__':
    main()
