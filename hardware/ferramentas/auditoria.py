"""auditoria.py: auditoria global de encaminhamento (só lê a placa; trabalha numa cópia).

Encaminha TODAS as ligações por fazer ao mesmo tempo, numa grelha de 0,3 mm (passo de uma pista
de 0,15 mm com folga de 0,15 mm), nas duas camadas de fora, com negociação de congestionamento
(PathFinder): cada célula leva uma rede por camada; quando duas redes disputam a mesma célula, o
custo dela sobe a cada iteração até se afastarem. O que no fim continua sobreposto é falta de
espaço real. O modelo é OTIMISTA (pista mínima e folga mínima em toda a placa, vias 0,6/0,3):
onde nem assim cabe, não cabe mesmo.

Redes com plano interior (GND, +3V3, +5V e as massas dos domínios): cada pad por ligar tem de
chegar a um lugar de via (a <= 2,5 mm) onde o plano da sua rede exista, na In1 ou na In2.

Uso (python do KiCad, dentro de hardware/ferramentas):
  python auditoria.py ../laset_gateway.kicad_pcb [prefixo_saida]
Escreve <prefixo>.png (mapa) e <prefixo>.txt (tabela). Por omissão, prefixo = auditoria.
"""
import collections
import heapq
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time

import numpy as np
import pcbnew

CLI = r'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe'
G = 0.3                     # passo da grelha (mm)
X0 = Y0 = 100.0
N = int(round(70.0 / G)) + 1
E_PISTA = 0.15 + 0.075      # folga + meia pista: centro da pista a esta distância do cobre alheio
E_VIA = 0.15 + 0.30         # folga + raio da via
FURO_FURO = 0.5 + 0.15 + 0.15
BORDO = 0.5
CUSTO_VIA = 4.0
RAIO_PLANO = 2.5
ITERACOES = int(os.environ.get("ITER", 12))
MM = pcbnew.ToMM
F, B = 0, 1


def celula(x, y):
    return int(round((x - X0) / G)), int(round((y - Y0) / G))


def centro(i, j):
    return X0 + i * G, Y0 + j * G


# ---------------------------------------------------------------- placa e DRC numa cópia
def preparar(placa):
    pasta = tempfile.mkdtemp(prefix='aud_')
    copia = os.path.join(pasta, 'placa.kicad_pcb')
    shutil.copy(placa, copia)
    shutil.copy(os.path.splitext(placa)[0] + '.kicad_pro', os.path.join(pasta, 'placa.kicad_pro'))
    saida = os.path.join(pasta, 'drc.json')
    subprocess.run([CLI, 'pcb', 'drc', '--refill-zones', '--save-board', '--format', 'json',
                    '--severity-all', '-o', saida, copia], capture_output=True)
    with open(saida, encoding='utf-8') as f:
        drc = json.load(f)
    return pcbnew.LoadBoard(copia), drc


# ---------------------------------------------------------------- mapas de obstáculos
class Mapa:
    def __init__(self, b):
        self.b = b
        self.dono = np.zeros((2, N, N), np.int32)     # 0 livre, -1 bloqueado, k>0 só a rede k
        self.dono_via = np.zeros((N, N), np.int32)    # idem para o centro de uma via
        self.sem_via = np.zeros((N, N), bool)         # centro de via dentro/encostado a um pad
        self.interior = np.zeros((N, N), np.int16)    # interior de um CI de passo fino (índice em self.ci)
        self.ci = [None]                              # por índice: conjunto das redes do CI
        self.nomes = {}
        xs = np.arange(N) * G + X0
        self.cx = xs[:, None]
        self.cy = xs[None, :]

    def _marca(self, arr, mascara, k):
        sub = arr[mascara]
        sub = np.where(sub == 0, k, np.where(sub == k, k, -1))
        arr[mascara] = sub

    def _janela(self, x1, y1, x2, y2):
        i1, j1 = celula(x1, y1)
        i2, j2 = celula(x2, y2)
        return max(0, i1 - 1), min(N, i2 + 2), max(0, j1 - 1), min(N, j2 + 2)

    def retangulo(self, camadas, r, k, e, via=True):
        x1, y1, x2, y2 = r
        i1, i2, j1, j2 = self._janela(x1 - e, y1 - e, x2 + e, y2 + e)
        if i1 >= i2 or j1 >= j2:
            return
        cx, cy = self.cx[i1:i2], self.cy[:, j1:j2]
        dx = np.maximum(np.maximum(x1 - cx, cx - x2), 0)
        dy = np.maximum(np.maximum(y1 - cy, cy - y2), 0)
        d = np.hypot(dx, dy)
        for L in camadas:
            self._marca(self.dono[L, i1:i2, j1:j2], d < e, k)
        if via:
            ev = e - E_PISTA + E_VIA
            m = d < ev
            if m.any() and ev > e:
                i1b, i2b, j1b, j2b = self._janela(x1 - ev, y1 - ev, x2 + ev, y2 + ev)
                cxb, cyb = self.cx[i1b:i2b], self.cy[:, j1b:j2b]
                dxb = np.maximum(np.maximum(x1 - cxb, cxb - x2), 0)
                dyb = np.maximum(np.maximum(y1 - cyb, cyb - y2), 0)
                self._marca(self.dono_via[i1b:i2b, j1b:j2b], np.hypot(dxb, dyb) < ev, k)

    def segmento(self, L, s, k):
        x1, y1, x2, y2, r = s
        for arr, e, camadas in ((self.dono, r + E_PISTA, (L,)), (None, r + E_VIA, None)):
            i1, i2, j1, j2 = self._janela(min(x1, x2) - e, min(y1, y2) - e, max(x1, x2) + e, max(y1, y2) + e)
            cx, cy = self.cx[i1:i2], self.cy[:, j1:j2]
            dx, dy = x2 - x1, y2 - y1
            L2 = dx * dx + dy * dy
            t = np.zeros_like(cx * cy) if L2 == 0 else np.clip(((cx - x1) * dx + (cy - y1) * dy) / L2, 0, 1)
            d = np.hypot(cx - x1 - t * dx, cy - y1 - t * dy)
            if arr is None:
                self._marca(self.dono_via[i1:i2, j1:j2], d < e, k)
            else:
                self._marca(arr[L, i1:i2, j1:j2], d < e, k)

    def circulo(self, camadas, x, y, r, k, furo=False):
        self.retangulo(camadas, (x, y, x, y), k, r + E_PISTA, via=False)
        i1, i2, j1, j2 = self._janela(x - FURO_FURO - r, y - FURO_FURO - r, x + FURO_FURO + r, y + FURO_FURO + r)
        d = np.hypot(self.cx[i1:i2] - x, self.cy[:, j1:j2] - y)
        self._marca(self.dono_via[i1:i2, j1:j2], d < r + E_VIA, k)
        if furo:
            self.dono_via[i1:i2, j1:j2][d < FURO_FURO] = -1

    def construir(self):
        b = self.b
        for fp in b.GetFootprints():
            for p in fp.Pads():
                k = p.GetNetCode() or -1
                self.nomes[k] = p.GetNetname().split('/')[-1]
                bb = p.GetBoundingBox()
                r = (MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))
                cam = [L for L, c in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu)) if p.IsOnLayer(c)]
                if cam:
                    self.retangulo(cam, r, k, E_PISTA)
                    i1, i2, j1, j2 = self._janela(r[0] - 0.35, r[1] - 0.35, r[2] + 0.35, r[3] + 0.35)
                    cx, cy = self.cx[i1:i2], self.cy[:, j1:j2]
                    dx = np.maximum(np.maximum(r[0] - cx, cx - r[2]), 0)
                    dy = np.maximum(np.maximum(r[1] - cy, cy - r[3]), 0)
                    self.sem_via[i1:i2, j1:j2] |= np.hypot(dx, dy) < 0.35
                if p.GetDrillSize().x > 0:
                    x, y = MM(p.GetPosition().x), MM(p.GetPosition().y)
                    i1, i2, j1, j2 = self._janela(x - 2, y - 2, x + 2, y + 2)
                    d = np.hypot(self.cx[i1:i2] - x, self.cy[:, j1:j2] - y)
                    self.dono_via[i1:i2, j1:j2][d < MM(p.GetDrillSize().x) / 2 + 0.5 + 0.15] = -1
        for t in b.GetTracks():
            k = t.GetNetCode() or -1
            if t.GetClass() == 'PCB_VIA':
                x, y = MM(t.GetPosition().x), MM(t.GetPosition().y)
                self.circulo((F, B), x, y, MM(t.GetWidth(pcbnew.F_Cu)) / 2, k, furo=True)
            elif t.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu):
                L = F if t.GetLayer() == pcbnew.F_Cu else B
                s = (MM(t.GetStart().x), MM(t.GetStart().y), MM(t.GetEnd().x), MM(t.GetEnd().y), MM(t.GetWidth()) / 2)
                self.segmento(L, s, k)
        # zonas de cobre nas camadas de fora (andar de potência): cheias, da sua rede
        for z in b.Zones():
            if z.GetIsRuleArea():
                if z.GetDoNotAllowTracks() or z.GetDoNotAllowVias():
                    bb = z.GetBoundingBox()
                    i1, i2, j1, j2 = self._janela(MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))
                    for i in range(i1, i2):
                        for j in range(j1, j2):
                            x, y = centro(i, j)
                            if z.Outline().Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))):
                                if z.GetDoNotAllowTracks():
                                    self.dono[:, i, j] = -1
                                if z.GetDoNotAllowVias():
                                    self.dono_via[i, j] = -1
                continue
            for L, c in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu)):
                if not z.IsOnLayer(c):
                    continue
                k = z.GetNetCode() or -1
                bb = z.GetBoundingBox()
                i1, i2, j1, j2 = self._janela(MM(bb.GetX()) - 0.5, MM(bb.GetY()) - 0.5, MM(bb.GetRight()) + 0.5, MM(bb.GetBottom()) + 0.5)
                cheio = z.GetFilledPolysList(c)
                for i in range(i1, i2):
                    for j in range(j1, j2):
                        x, y = centro(i, j)
                        if cheio.Collide(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)), pcbnew.FromMM(E_VIA)):
                            if cheio.Collide(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)), pcbnew.FromMM(E_PISTA)):
                                self._marca(self.dono[L, i:i + 1, j:j + 1], np.ones((1, 1), bool), k)
                            self._marca(self.dono_via[i:i + 1, j:j + 1], np.ones((1, 1), bool), k)
        # bordo
        m = int(math.ceil((BORDO + 0.075) / G))
        mv = int(math.ceil((BORDO + 0.3) / G))
        for arr, mm_ in ((self.dono[F], m), (self.dono[B], m), (self.dono_via, mv)):
            arr[:mm_, :] = -1
            arr[-mm_:, :] = -1
            arr[:, :mm_] = -1
            arr[:, -mm_:] = -1

    def interiores(self, refs=('U3',)):
        """o interior de um QFP (dentro da fila de pads) só leva as redes desse CI, na sua camada"""
        for ref in refs:
            fp = self.b.FindFootprintByReference(ref)
            xs = [MM(p.GetPosition().x) for p in fp.Pads()]
            ys = [MM(p.GetPosition().y) for p in fp.Pads()]
            x1, x2, y1, y2 = min(xs) + 1.0, max(xs) - 1.0, min(ys) + 1.0, max(ys) - 1.0
            self.ci.append({p.GetNetCode() for p in fp.Pads()})
            i1, j1 = celula(x1, y1)
            i2, j2 = celula(x2, y2)
            self.interior[i1:i2 + 1, j1:j2 + 1] = len(self.ci) - 1

    def planos(self):
        """por rede de plano: mapa booleano de onde há plano cheio na In1 ou na In2"""
        res = {}
        for z in self.b.Zones():
            if z.GetIsRuleArea():
                continue
            for c in (pcbnew.In1_Cu, pcbnew.In2_Cu):
                if not z.IsOnLayer(c):
                    continue
                k = z.GetNetCode()
                cheio = z.GetFilledPolysList(c)
                bb = z.GetBoundingBox()
                i1, i2, j1, j2 = self._janela(MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))
                m = res.setdefault(k, np.zeros((N, N), bool))
                for i in range(i1, i2):
                    for j in range(j1, j2):
                        if m[i, j]:
                            continue
                        x, y = centro(i, j)
                        if cheio.Contains(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y))):
                            m[i, j] = True
        return res


# ---------------------------------------------------------------- ligações a fazer
def ligacoes(b, drc, planos):
    por_uuid = {}
    for fp in b.GetFootprints():
        for p in fp.Pads():
            por_uuid[p.m_Uuid.AsString()] = p
    cobre_na_rede = collections.defaultdict(list)
    for t in b.GetTracks():
        cobre_na_rede[t.GetNetCode()].append(t)

    def pad_ligado(p):
        bb = p.GetBoundingBox()
        bb.Inflate(pcbnew.FromMM(0.1))
        return any(bb.Contains(t.GetPosition()) or (t.GetClass() != 'PCB_VIA' and (bb.Contains(t.GetStart()) or bb.Contains(t.GetEnd())))
                   for t in cobre_na_rede[p.GetNetCode()])

    def ponto(item):
        x, y = item['pos']['x'], item['pos']['y']
        p = por_uuid.get(item.get('uuid'))
        if p is not None:
            cam = [L for L, c in ((F, pcbnew.F_Cu), (B, pcbnew.B_Cu)) if p.IsOnLayer(c)]
            bb = p.GetBoundingBox()
            caixa = (MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))
            ref = f'{p.GetParentFootprint().GetReference()}.{p.GetNumber()}'
            return dict(x=x, y=y, cam=cam, caixa=caixa, pad=p, ref=ref)
        cam = [F] if 'F.Cu' in item['description'] else [B] if 'B.Cu' in item['description'] else [F, B]
        return dict(x=x, y=y, cam=cam, caixa=(x, y, x, y), pad=None, ref=item['description'][:30])

    sinais, vias, vistos = [], [], set()
    for u in drc['unconnected_items']:
        a, z = u['items'][0], u['items'][1]
        pa, pz = ponto(a), ponto(z)
        p = pa['pad'] or pz['pad']
        if p is None:
            continue
        k = p.GetNetCode()
        if k in planos:
            for q in (pa, pz):
                if q['pad'] is None or q['ref'] in vistos or not q['cam']:
                    continue
                vistos.add(q['ref'])
                if pad_ligado(q['pad']):
                    continue
                vias.append((k, q))
        else:
            if not pa['cam'] or not pz['cam']:
                continue
            sinais.append((k, pa, pz))
    return sinais, vias


# ---------------------------------------------------------------- PathFinder
class Encaminhador:
    def __init__(self, mapa, planos):
        self.m = mapa
        self.planos = planos
        self.uso = collections.defaultdict(collections.Counter)   # (L,i,j) -> Counter(rede)
        self.hist = np.zeros((2, N, N), np.float32)
        self.pres = 0.5

    def custo(self, L, i, j, k):
        c = self.uso.get((L, i, j))
        outros = 0 if not c else sum(v for r, v in c.items() if r != k and v > 0)
        return (1.0 + self.hist[L, i, j]) * (1.0 + self.pres * outros * 4)

    def passa(self, L, i, j, k):
        if L == F and self.m.interior[i, j] and k not in self.m.ci[self.m.interior[i, j]]:
            return False
        d = self.m.dono[L, i, j]
        return d == 0 or d == k

    def via_ok(self, i, j, k):
        if self.m.sem_via[i, j]:
            return False
        d = self.m.dono_via[i, j]
        return d == 0 or d == k

    def celulas_de(self, q, k):
        x1, y1, x2, y2 = q['caixa']
        i1, j1 = celula(x1, y1)
        i2, j2 = celula(x2, y2)
        res = []
        for L in q['cam']:
            for i in range(max(0, i1), min(N, i2 + 1)):
                for j in range(max(0, j1), min(N, j2 + 1)):
                    if self.passa(L, i, j, k):
                        res.append((L, i, j))
        if not res:     # pad mais pequeno que a célula: a célula mais perto
            i, j = celula(q['x'], q['y'])
            res = [(L, i, j) for L in q['cam']]
            for L, i_, j_ in res:
                if self.m.dono[L, i_, j_] == 0:
                    self.m.dono[L, i_, j_] = k
        return res

    def astar(self, k, inicio, alvos, janela, alvo_via=None):
        """alvos: conjunto de (L,i,j); alvo_via: mapa booleano de centros de via aceites (planos)"""
        i1, i2, j1, j2 = janela
        if alvos:
            tx = sum(a[1] for a in alvos) / len(alvos)
            ty = sum(a[2] for a in alvos) / len(alvos)
            h = lambda i, j: 0.9 * math.hypot(i - tx, j - ty)
        else:
            h = lambda i, j: 0.0
        dist = {}
        pai = {}
        fila = []
        for s in inicio:
            dist[s] = 0.0
            pai[s] = None
            heapq.heappush(fila, (h(s[1], s[2]), 0.0, s))
        viz = ((1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
               (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414))
        while fila:
            _, g, s = heapq.heappop(fila)
            if g > dist.get(s, 1e18):
                continue
            L, i, j = s
            if s in alvos:
                return self._caminho(pai, s)
            if alvo_via is not None and alvo_via[i, j] and self.via_ok(i, j, k):
                cam = self._caminho(pai, s)
                return cam + [('via', i, j)]
            for di, dj, w in viz:
                a, bq = i + di, j + dj
                if not (i1 <= a < i2 and j1 <= bq < j2):
                    continue
                if not self.passa(L, a, bq, k):
                    continue
                if di and dj and not (self.passa(L, i + di, j, k) and self.passa(L, i, j + dj, k)):
                    continue
                n = (L, a, bq)
                ng = g + w * self.custo(L, a, bq, k)
                if ng < dist.get(n, 1e18):
                    dist[n] = ng
                    pai[n] = s
                    heapq.heappush(fila, (ng + h(a, bq), ng, n))
            if alvo_via is None and self.via_ok(i, j, k):
                n = (1 - L, i, j)
                if self.passa(1 - L, i, j, k):
                    ng = g + CUSTO_VIA * (self.custo(1 - L, i, j, k) + self.custo(L, i, j, k)) / 2
                    if ng < dist.get(n, 1e18):
                        dist[n] = ng
                        pai[n] = s
                        heapq.heappush(fila, (ng + h(i, j), ng, n))
        return None

    def _caminho(self, pai, s):
        res = []
        while s is not None:
            res.append(s)
            s = pai[s]
        return res[::-1]

    def janela(self, pts, margem):
        xs = [p[0] for p in pts]
        ys = [p[1] for p in pts]
        i1, j1 = celula(min(xs) - margem, min(ys) - margem)
        i2, j2 = celula(max(xs) + margem, max(ys) + margem)
        return max(0, i1), min(N, i2 + 1), max(0, j1), min(N, j2 + 1)

    def encaminhar(self, tarefa):
        tipo, k, a, z = tarefa
        if tipo == 's':
            ini = self.celulas_de(a, k)
            alv = set(self.celulas_de(z, k))
            for margem in (6.0, 20.0):
                cam = self.astar(k, ini, alv, self.janela([(a['x'], a['y']), (z['x'], z['y'])], margem))
                if cam:
                    return cam
            return None
        ini = self.celulas_de(a, k)
        alvo = self.planos[k]
        cam = self.astar(k, ini, set(), self.janela([(a['x'], a['y'])], RAIO_PLANO), alvo_via=alvo)
        return cam

    def ocupar(self, k, cam, sinal):
        for c in cam:
            if c[0] == 'via':
                for L in (F, B):
                    self.uso[(L, c[1], c[2])][k] += sinal
            else:
                self.uso[c][k] += sinal
        # mudança de camada dentro do caminho = via
        for p, q in zip(cam, cam[1:]):
            if p[0] != 'via' and q[0] != 'via' and p[0] != q[0]:
                self.uso[q][k] += 0

    def conflitos(self):
        res = {}
        for c, cnt in self.uso.items():
            r = [n for n, v in cnt.items() if v > 0]
            if len(r) > 1:
                res[c] = r
        return res

    def correr(self, tarefas):
        caminhos = {}
        sem = []
        t0 = time.time()
        for idx, t in enumerate(tarefas):
            cam = self.encaminhar(t)
            if cam is None:
                sem.append(idx)
            else:
                caminhos[idx] = cam
                self.ocupar(t[1], cam, +1)
        print(f'  iteração 0: {len(caminhos)} encaminhadas, {len(sem)} sem caminho, '
              f'{len(self.conflitos())} células em conflito ({time.time() - t0:.0f} s)', flush=True)
        for it in range(1, ITERACOES + 1):
            conf = self.conflitos()
            if not conf:
                break
            for c in conf:
                if c[0] in (F, B):
                    self.hist[c] += 1.0
            self.pres *= 1.6
            refazer = [idx for idx, cam in caminhos.items()
                       if any((c if c[0] != 'via' else (F, c[1], c[2])) in conf or
                              (c[0] == 'via' and (B, c[1], c[2]) in conf) for c in cam)]
            for idx in refazer:
                k = tarefas[idx][1]
                self.ocupar(k, caminhos[idx], -1)
                cam = self.encaminhar(tarefas[idx])
                if cam is None:
                    cam = caminhos[idx]
                caminhos[idx] = cam
                self.ocupar(k, cam, +1)
            print(f'  iteração {it}: refeitas {len(refazer)}, {len(self.conflitos())} células em conflito '
                  f'({time.time() - t0:.0f} s)', flush=True)
        return caminhos, sem


# ---------------------------------------------------------------- relatório
def zonas_de_conflito(conf):
    cel = {(c[1], c[2]) for c in conf}
    feito, grupos = set(), []
    for c in cel:
        if c in feito:
            continue
        grupo, pilha = [], [c]
        feito.add(c)
        while pilha:
            i, j = pilha.pop()
            grupo.append((i, j))
            for di in range(-3, 4):
                for dj in range(-3, 4):
                    n = (i + di, j + dj)
                    if n in cel and n not in feito:
                        feito.add(n)
                        pilha.append(n)
        grupos.append(grupo)
    return sorted(grupos, key=len, reverse=True)


def pecas_perto(b, x1, y1, x2, y2):
    res = []
    for fp in b.GetFootprints():
        bb = fp.GetBoundingBox(False)
        if MM(bb.GetRight()) >= x1 and MM(bb.GetX()) <= x2 and MM(bb.GetBottom()) >= y1 and MM(bb.GetY()) <= y2:
            res.append(fp.GetReference())
    return res


def desenhar(b, mapa, enc, caminhos, tarefas, sem, conf, saida):
    from PIL import Image, ImageDraw
    K = 12
    img = Image.new('RGB', (N * K, N * K), 'white')
    d = ImageDraw.Draw(img)
    for L, cor in ((B, (205, 215, 245)), (F, (245, 205, 205))):
        bl = np.argwhere(mapa.dono[L] != 0)
        for i, j in bl:
            d.rectangle([i * K, j * K, i * K + K - 1, j * K + K - 1], fill=cor)
    for idx, cam in caminhos.items():
        pts = [(c[1] * K + K // 2, c[2] * K + K // 2) for c in cam]
        cor = (0, 150, 0) if tarefas[idx][0] == 's' else (150, 110, 0)
        if len(pts) > 1:
            d.line(pts, fill=cor, width=2)
        if cam[-1][0] == 'via':
            x, y = pts[-1]
            d.ellipse([x - 4, y - 4, x + 4, y + 4], outline=(150, 110, 0), width=2)
    for c in conf:
        i, j = c[1], c[2]
        d.rectangle([i * K, j * K, i * K + K - 1, j * K + K - 1], fill=(230, 0, 0))
    for idx in sem:
        t = tarefas[idx]
        x, y = celula(t[2]['x'], t[2]['y'])
        d.ellipse([x * K - 8, y * K - 8, x * K + 8, y * K + 8], outline=(0, 0, 0), width=3)
    for fp in b.GetFootprints():
        x, y = celula(MM(fp.GetPosition().x), MM(fp.GetPosition().y))
        d.text((x * K, y * K), fp.GetReference(), fill=(60, 60, 60))
    for v in range(0, 71, 5):
        p = int(v / G * K)
        d.text((p + 2, 2), str(100 + v), fill=(0, 0, 0))
        d.text((2, p + 2), str(100 + v), fill=(0, 0, 0))
    img.save(saida)


def main(placa, prefixo):
    t0 = time.time()
    b, drc = preparar(placa)
    mapa = Mapa(b)
    mapa.construir()
    mapa.interiores()
    planos = mapa.planos()
    planos = {k: m for k, m in planos.items() if m.any()}
    sinais, vias = ligacoes(b, drc, planos)
    tarefas = [('s', k, a, z) for k, a, z in sinais] + [('v', k, q, None) for k, q in vias]
    print(f'mapa pronto ({time.time() - t0:.0f} s): {len(sinais)} ligações de sinal, '
          f'{len(vias)} pads de plano a ligar por via', flush=True)
    enc = Encaminhador(mapa, planos)
    caminhos, sem = enc.correr(tarefas)
    conf = enc.conflitos()
    nome = lambda k: mapa.nomes.get(k, str(k))
    linhas = []
    linhas.append(f'Auditoria de {placa}')
    linhas.append(f'ligações de sinal: {len(sinais)}; pads de plano: {len(vias)}; '
                  f'sem caminho nenhum: {len(sem)}; células em conflito: {len(conf)}')
    linhas.append('')
    linhas.append('SEM CAMINHO (nem ignorando as outras ligações):')
    for idx in sem:
        t = tarefas[idx]
        destino = t[3]['ref'] if t[3] else 'plano (via a <= %.1f mm)' % RAIO_PLANO
        linhas.append(f'  {nome(t[1]):16s} {t[2]["ref"]} -> {destino}')
    linhas.append('')
    linhas.append('ZONAS SOBRECARREGADAS (células disputadas por mais de uma rede, depois da negociação):')
    for g in zonas_de_conflito(conf):
        xs = [centro(i, j)[0] for i, j in g]
        ys = [centro(i, j)[1] for i, j in g]
        x1, x2, y1, y2 = min(xs), max(xs), min(ys), max(ys)
        redes = collections.Counter()
        for (L, i, j), rs in conf.items():
            if (i, j) in set(g):
                for r in rs:
                    redes[nome(r)] += 1
        linhas.append(f'  x {x1:.1f}-{x2:.1f}  y {y1:.1f}-{y2:.1f}: {len(g)} células, {len(redes)} redes '
                      f'| peças: {", ".join(pecas_perto(b, x1 - 1, y1 - 1, x2 + 1, y2 + 1)[:12])}')
        linhas.append(f'      redes: {", ".join(r for r, _ in redes.most_common(14))}')
    texto = '\n'.join(linhas)
    print(texto)
    with open(prefixo + '.txt', 'w', encoding='utf-8') as f:
        f.write(texto + '\n')
    desenhar(b, mapa, enc, caminhos, tarefas, sem, conf, prefixo + '.png')
    print(f'feito em {time.time() - t0:.0f} s: {prefixo}.txt, {prefixo}.png')


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2] if len(sys.argv) > 2 else 'auditoria')
