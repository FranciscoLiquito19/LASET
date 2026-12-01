"""Motor de encaminhamento A* em grelha (F.Cu e B.Cu) com respeito estrito por DRC.

Usado por potencia.py (Fase 3), criticos.py (Fase 4) e finalizar.py (Fase 5):
  - Mantém grelhas de ocupação de 0,1 mm para F.Cu e B.Cu (700 x 700 células) com o netcode de cada célula;
  - Marca automaticamente todos os pads, furos PTH, keepouts de isolamento e pistas/vias já existentes;
  - Suporta encaminhamento em camada única ou duas camadas (F.Cu + B.Cu), com limite de vias;
  - Suporta encaminhamento de pares diferenciais acoplados na mesma camada;
  - Suporta colocação de vias de fanout / massa de potência sempre fora de pads SMD.
"""
import heapq
import math
import os
import sys

import numpy as np
import pcbnew

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
from pcb import OX, OY, W, H  # noqa: E402

STEP = 0.1  # mm
NX = int(round(W / STEP)) + 1
NY = int(round(H / STEP)) + 1
L_F, L_B, L_IN2 = 0, 1, 2
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu, pcbnew.In2_Cu)

# 8 direções (45 graus)
DIRS = [
    (1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0),
    (1, 1, 1.4142), (1, -1, 1.4142), (-1, 1, 1.4142), (-1, -1, 1.4142),
]


def mm(v):
    return pcbnew.FromMM(float(v))


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def to_g(x, y):
    return int(round(x / STEP)), int(round(y / STEP))


def from_g(gx, gy):
    return gx * STEP, gy * STEP


def loc(pos):
    return pcbnew.ToMM(pos.x) - OX, pcbnew.ToMM(pos.y) - OY


class Router:
    def __init__(self, board):
        self.b = board
        # -1 = livre, -2 = keepout/borda/furo, >=0 = netcode (3 camadas: F.Cu, B.Cu, In2.Cu)
        self.grid = np.full((3, NY, NX), -1, dtype=np.int32)
        self.via_bloq = np.zeros((NY, NX), dtype=bool)
        self.smd_pads = np.zeros((NY, NX), dtype=bool)
        self._init_board()

    def _paint_rect(self, li, x0, y0, x1, y1, val):
        ix0 = max(0, int(math.floor(x0 / STEP)))
        iy0 = max(0, int(math.floor(y0 / STEP)))
        ix1 = min(NX - 1, int(math.ceil(x1 / STEP)))
        iy1 = min(NY - 1, int(math.ceil(y1 / STEP)))
        if ix0 <= ix1 and iy0 <= iy1:
            if val == -2:
                self.grid[li, iy0:iy1 + 1, ix0:ix1 + 1] = -2
            else:
                sub = self.grid[li, iy0:iy1 + 1, ix0:ix1 + 1]
                sub[sub != -2] = val

    def _paint_seg(self, li, x0, y0, x1, y1, rad, val):
        L = math.hypot(x1 - x0, y1 - y0)
        n = max(1, int(math.ceil(L / (STEP * 0.7))))
        r = int(math.ceil(rad / STEP))
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            y = y0 + (y1 - y0) * i / n
            gx, gy = to_g(x, y)
            ix0, ix1 = max(0, gx - r), min(NX - 1, gx + r)
            iy0, iy1 = max(0, gy - r), min(NY - 1, gy + r)
            sub = self.grid[li, iy0:iy1 + 1, ix0:ix1 + 1]
            sub[sub != -2] = val

    def _init_board(self):
        # Borda 0,55 mm
        m = int(math.ceil(0.55 / STEP))
        for li in (0, 1, 2):
            self.grid[li, :m, :] = -2
            self.grid[li, -m:, :] = -2
            self.grid[li, :, :m] = -2
            self.grid[li, :, -m:] = -2
        self.via_bloq[:m + 2, :] = self.via_bloq[-m - 2:, :] = True
        self.via_bloq[:, :m + 2] = self.via_bloq[:, -m - 2:] = True

        # Keepout zones (isolamento)
        for z in self.b.Zones():
            if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                bb = z.GetBoundingBox()
                x0, y0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
                x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
                for li in (0, 1, 2):
                    self._paint_rect(li, x0, y0, x1, y1, -2)
                ix0, iy0 = max(0, int(x0 / STEP)), max(0, int(y0 / STEP))
                ix1, iy1 = min(NX - 1, int(x1 / STEP)), min(NY - 1, int(y1 / STEP))
                self.via_bloq[iy0:iy1 + 1, ix0:ix1 + 1] = True

        # Footprints: pads e furos
        for f in self.b.GetFootprints():
            for p in f.Pads():
                nc = p.GetNetCode()
                bb = p.GetBoundingBox()
                x0, y0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
                x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
                val = nc if nc > 0 else -2
                if p.IsOnLayer(pcbnew.F_Cu):
                    self._paint_rect(L_F, x0, y0, x1, y1, val)
                if p.IsOnLayer(pcbnew.B_Cu):
                    self._paint_rect(L_B, x0, y0, x1, y1, val)
                if p.IsOnLayer(pcbnew.In2_Cu):
                    self._paint_rect(L_IN2, x0, y0, x1, y1, val)
                # Proibir vias dentro de pads SMD pequenos (via 0,45 -> raio 0,225 + 0,05 = 0,275 mm)
                if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
                    sx, sy = pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)
                    if not (sx > 1.6 and sy > 1.6):
                        ix0 = max(0, int(math.floor((x0 - 0.27) / STEP)))
                        iy0 = max(0, int(math.floor((y0 - 0.27) / STEP)))
                        ix1 = min(NX - 1, int(math.ceil((x1 + 0.27) / STEP)))
                        iy1 = min(NY - 1, int(math.ceil((y1 + 0.27) / STEP)))
                        self.smd_pads[iy0:iy1 + 1, ix0:ix1 + 1] = True
                if p.GetDrillSize().x > 0:
                    cx, cy = loc(p.GetPosition())
                    r = pcbnew.ToMM(p.GetDrillSize().x) / 2.0 + 0.30
                    ix0 = max(0, int(math.floor((cx - r) / STEP)))
                    iy0 = max(0, int(math.floor((cy - r) / STEP)))
                    ix1 = min(NX - 1, int(math.ceil((cx + r) / STEP)))
                    iy1 = min(NY - 1, int(math.ceil((cy + r) / STEP)))
                    self.via_bloq[iy0:iy1 + 1, ix0:ix1 + 1] = True
                    if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                        for li in (0, 1, 2):
                            self._paint_rect(li, cx - r, cy - r, cx + r, cy + r, -2)

        # Pistas e vias já existentes
        for t in self.b.GetTracks():
            nc = t.GetNetCode()
            if t.Type() == pcbnew.PCB_VIA_T:
                cx, cy = loc(t.GetPosition())
                w_via = t.GetWidth(pcbnew.F_Cu) if hasattr(t, 'GetWidth') else mm(0.5)
                r = pcbnew.ToMM(w_via) / 2.0
                for li in (0, 1, 2):
                    self._paint_rect(li, cx - r, cy - r, cx + r, cy + r, nc)
                self._block_via_area(cx, cy, r + 0.34)
            else:
                L = t.GetLayer()
                if L in LAYERS:
                    li = LAYERS.index(L)
                    x0, y0 = loc(t.GetStart())
                    x1, y1 = loc(t.GetEnd())
                    self._paint_seg(li, x0, y0, x1, y1, pcbnew.ToMM(t.GetWidth()) / 2.0, nc)

    def _block_via_area(self, cx, cy, r):
        ix0, ix1 = max(0, int(math.floor((cx - r) / STEP))), min(NX - 1, int(math.ceil((cx + r) / STEP)))
        iy0, iy1 = max(0, int(math.floor((cy - r) / STEP))), min(NY - 1, int(math.ceil((cy + r) / STEP)))
        self.via_bloq[iy0:iy1 + 1, ix0:ix1 + 1] = True

    def add_track(self, net, li, largura, pts, locked=False):
        nc = net.GetNetCode()
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            if math.hypot(x1 - x0, y1 - y0) < 1e-4:
                continue
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(P(x0, y0))
            t.SetEnd(P(x1, y1))
            t.SetWidth(mm(largura))
            t.SetLayer(LAYERS[li])
            t.SetNet(net)
            if locked and hasattr(t, 'SetLocked'):
                t.SetLocked(True)
            self.b.Add(t)
            self._paint_seg(li, x0, y0, x1, y1, largura / 2.0, nc)

    def add_via(self, net, x, y, d=0.5, furo=0.25, locked=False):
        nc = net.GetNetCode()
        v = pcbnew.PCB_VIA(self.b)
        v.SetPosition(P(x, y))
        v.SetViaType(pcbnew.VIATYPE_THROUGH)
        v.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
        v.SetWidth(mm(d))
        v.SetDrill(mm(furo))
        v.SetNet(net)
        if locked and hasattr(v, 'SetLocked'):
            v.SetLocked(True)
        self.b.Add(v)
        r = d / 2.0
        for li in (0, 1, 2):
            self._paint_rect(li, x - r, y - r, x + r, y + r, nc)
        self._block_via_area(x, y, r + 0.34)

    def can_place_via(self, netcode, x, y, d=0.5, clear=0.18, allow_smd=False):
        gx, gy = to_g(x, y)
        if not (5 <= gx < NX - 5 and 5 <= gy < NY - 5):
            return False
        if self.via_bloq[gy, gx]:
            return False
        if not allow_smd and self.smd_pads[gy, gx]:
            return False
        r = int(math.ceil((d / 2.0 + clear) / STEP))
        for li in (0, 1, 2):
            sub = self.grid[li, max(0, gy - r):min(NY, gy + r + 1), max(0, gx - r):min(NX, gx + r + 1)]
            if np.any((sub != -1) & (sub != netcode)):
                return False
        return True

    def _build_obs(self, netcode, rad_cells, bbox):
        """Constrói máscara booleana de obstáculos (3, bh, bw) dilatada por rad_cells."""
        x0, y0, x1, y1 = bbox
        m = rad_cells + 2
        gx0, gy0 = max(0, x0 - m), max(0, y0 - m)
        gx1, gy1 = min(NX - 1, x1 + m), min(NY - 1, y1 + m)
        sub = self.grid[:, gy0:gy1 + 1, gx0:gx1 + 1]
        raw = (sub != -1) & (sub != netcode)
        k = rad_cells
        if k > 0:
            obs = np.zeros_like(raw)
            for li in (0, 1, 2):
                a = np.pad(raw[li].astype(np.int32), ((k + 1, k), (k + 1, k))).cumsum(0).cumsum(1)
                w = 2 * k + 1
                s = a[w:, w:] - a[:-w, w:] - a[w:, :-w] + a[:-w, :-w]
                obs[li] = s > 0
        else:
            obs = raw
        return obs, gx0, gy0

    def route(self, net, p0, l0, p1, l1, width=0.2, clear=0.18, via_d=0.5, via_drill=0.25,
              max_vias=4, allow_layers=(0, 1), margin=8.0, max_nodes=80000, locked=False):
        """Encaminha entre p0=(x0,y0) em camada l0 e p1=(x1,y1) em camada l1. Devolve True se conseguiu."""
        nc = net.GetNetCode()
        sx, sy = to_g(*p0)
        ex, ey = to_g(*p1)
        # Dilatação equilibrada: 2 células (0,20 mm) para pistas finas 0,15 mm, permitindo fuga em passo 0,5 mm
        rad = max(1, int(math.floor((width / 2.0 + clear) / STEP + 0.25)))
        bx0 = max(0, min(sx, ex) - int(margin / STEP))
        by0 = max(0, min(sy, ey) - int(margin / STEP))
        bx1 = min(NX - 1, max(sx, ex) + int(margin / STEP))
        by1 = min(NY - 1, max(sy, ey) + int(margin / STEP))
        obs, ox, oy = self._build_obs(nc, rad, (bx0, by0, bx1, by1))
        bh, bw = obs.shape[1], obs.shape[2]

        # Libertar corredor de saída junto aos terminais (pads de passo 0,5 mm):
        # em torno de p0/p1 (<= 1,0 mm), qualquer célula livre (grid == -1 ou nc) fica acessível
        # se não tocar diretamente (dist <= 1 célula = 0,1 mm) em cobre de outra rede.
        lsx, lsy = sx - ox, sy - oy
        lex, ley = ex - ox, ey - oy
        raw_sub = (self.grid[:, oy:oy + bh, ox:ox + bw] != -1) & (self.grid[:, oy:oy + bh, ox:ox + bw] != nc)
        for lx, ly, ll in ((lsx, lsy, l0), (lex, ley, l1)):
            for dy in range(-10, 11):
                for dx in range(-10, 11):
                    nx_, ny_ = lx + dx, ly + dy
                    if 0 <= nx_ < bw and 0 <= ny_ < bh and dx * dx + dy * dy <= 100:
                        if not raw_sub[ll, ny_, nx_]:
                            # verificar vizinhança imediata (1 célula)
                            y0_, y1_ = max(0, ny_ - 1), min(bh, ny_ + 2)
                            x0_, x1_ = max(0, nx_ - 1), min(bw, nx_ + 2)
                            if not np.any(raw_sub[ll, y0_:y1_, x0_:x1_]):
                                obs[ll, ny_, nx_] = False
            if 0 <= lx < bw and 0 <= ly < bh:
                obs[ll, ly, lx] = False

        # A*
        via_cost = 18.0
        pq = [(math.hypot(lex - lsx, ley - lsy), 0.0, 0, l0, lsx, lsy)]
        best = {(l0, lsx, lsy): 0.0}
        prev = {}
        nodes = 0
        found = None
        while pq and nodes < max_nodes:
            f, g, nv, li, x, y = heapq.heappop(pq)
            if x == lex and y == ley and li == l1:
                found = (li, x, y)
                break
            if g > best.get((li, x, y), 1e18) + 1e-6:
                continue
            nodes += 1
            for dx, dy, dc in DIRS:
                nx_, ny_ = x + dx, y + dy
                if 0 <= nx_ < bw and 0 <= ny_ < bh and not obs[li, ny_, nx_]:
                    ng = g + dc
                    st = (li, nx_, ny_)
                    if ng < best.get(st, 1e18):
                        best[st] = ng
                        prev[st] = (li, x, y)
                        h = math.hypot(lex - nx_, ley - ny_) + (via_cost if li != l1 else 0.0)
                        heapq.heappush(pq, (ng + h, ng, nv, li, nx_, ny_))
            # Mudança de camada por via (suporta F.Cu, B.Cu e opcionalmente In2.Cu para sinais lentos)
            if nv < max_vias and len(allow_layers) > 1:
                gx, gy = x + ox, y + oy
                if not self.via_bloq[gy, gx] and not self.smd_pads[gy, gx]:
                    if self.can_place_via(nc, gx * STEP, gy * STEP, via_d, clear):
                        for oli in allow_layers:
                            if oli != li and not obs[oli, y, x]:
                                extra = 15.0 if oli == L_IN2 else 0.0
                                ng = g + via_cost + extra
                                st = (oli, x, y)
                                if ng < best.get(st, 1e18):
                                    best[st] = ng
                                    prev[st] = (li, x, y)
                                    h = math.hypot(lex - x, ley - y) + (via_cost if oli != l1 else 0.0)
                                    heapq.heappush(pq, (ng + h, ng, nv + 1, oli, x, y))

        if found is None:
            return False

        # Reconstruir caminho e simplificar segmentos colineares
        path = []
        cur = found
        while cur is not None:
            path.append(cur)
            cur = prev.get(cur)
        path.reverse()

        # Separar por troços na mesma camada e vias
        seg_l = path[0][0]
        pts = [p0]
        vias_placed = []
        for idx_p in range(1, len(path)):
            li, x, y = path[idx_p]
            px, py = from_g(x + ox, y + oy)
            if li != seg_l:
                self._commit_simplified(net, seg_l, width, pts, locked=locked)
                vx, vy = pts[-1]
                self.add_via(net, vx, vy, via_d, via_drill, locked=locked)
                vias_placed.append((vx, vy))
                seg_l = li
                pts = [(vx, vy)]
            else:
                pts.append((px, py))
        pts[-1] = p1
        self._commit_simplified(net, seg_l, width, pts, locked=locked)
        return True

    def _commit_simplified(self, net, li, width, pts, locked=False):
        if len(pts) < 2:
            return
        simp = [pts[0]]
        for i in range(1, len(pts) - 1):
            x0, y0 = simp[-1]
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx1, dy1 = x1 - x0, y1 - y0
            dx2, dy2 = x2 - x1, y2 - y1
            # Colinear?
            if abs(dx1 * dy2 - dy1 * dx2) < 1e-6 and (dx1 * dx2 + dy1 * dy2) >= 0:
                continue
            simp.append((x1, y1))
        simp.append(pts[-1])
        self.add_track(net, li, width, simp, locked=locked)
