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
    def __init__(self, board, exact_tracks=False):
        self.b = board
        self.exact_tracks = exact_tracks
        self._hard_cache = None
        self.ref_guard = None
        self.hard_ref_guard = None
        self.no_ref_ncs = set()
        self.bus_ncs = set()
        self.ref_r = 4
        self.smd_pads = np.zeros((NY, NX), dtype=bool)
        self.grid, self.via_bloq = self._scan_board(locked_only=False, fill_smd=True)

    @staticmethod
    def _paint_rect_on(grid, li, x0, y0, x1, y1, val):
        ix0 = max(0, int(math.floor(x0 / STEP + 1e-6)))
        iy0 = max(0, int(math.floor(y0 / STEP + 1e-6)))
        ix1 = min(NX - 1, int(math.ceil(x1 / STEP - 1e-6)))
        iy1 = min(NY - 1, int(math.ceil(y1 / STEP - 1e-6)))
        if ix0 <= ix1 and iy0 <= iy1:
            if val == -2:
                grid[li, iy0:iy1 + 1, ix0:ix1 + 1] = -2
            else:
                sub = grid[li, iy0:iy1 + 1, ix0:ix1 + 1]
                sub[sub != -2] = val

    def _paint_rect(self, li, x0, y0, x1, y1, val):
        self._paint_rect_on(self.grid, li, x0, y0, x1, y1, val)

    def _paint_seg_on(self, grid, li, x0, y0, x1, y1, rad, val):
        L = math.hypot(x1 - x0, y1 - y0)
        passo = STEP * (0.5 if self.exact_tracks else 0.7)
        n = max(1, int(math.ceil(L / passo)))
        if self.exact_tracks:
            r = 0 if rad <= 0.09 else int(math.ceil((rad - 0.04) / STEP))
        else:
            r = int(math.ceil(rad / STEP))
        for i in range(n + 1):
            x = x0 + (x1 - x0) * i / n
            y = y0 + (y1 - y0) * i / n
            gx, gy = to_g(x, y)
            ix0, ix1 = max(0, gx - r), min(NX - 1, gx + r)
            iy0, iy1 = max(0, gy - r), min(NY - 1, gy + r)
            sub = grid[li, iy0:iy1 + 1, ix0:ix1 + 1]
            sub[sub != -2] = val

    def _paint_seg(self, li, x0, y0, x1, y1, rad, val):
        self._paint_seg_on(self.grid, li, x0, y0, x1, y1, rad, val)

    def _scan_board(self, locked_only=False, fill_smd=False):
        grid = np.full((3, NY, NX), -1, dtype=np.int32)
        via_bloq = np.zeros((NY, NX), dtype=bool)
        # Borda 0,55 mm
        m = int(math.ceil(0.55 / STEP))
        for li in (0, 1, 2):
            grid[li, :m, :] = -2
            grid[li, -m:, :] = -2
            grid[li, :, :m] = -2
            grid[li, :, -m:] = -2
        via_bloq[:m + 2, :] = via_bloq[-m - 2:, :] = True
        via_bloq[:, :m + 2] = via_bloq[:, -m - 2:] = True

        # Keepout zones (isolamento)
        for z in self.b.Zones():
            if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                bb = z.GetBoundingBox()
                x0, y0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
                x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
                for li in (0, 1, 2):
                    self._paint_rect_on(grid, li, x0, y0, x1, y1, -2)
                ix0, iy0 = max(0, int(x0 / STEP)), max(0, int(y0 / STEP))
                ix1, iy1 = min(NX - 1, int(x1 / STEP)), min(NY - 1, int(y1 / STEP))
                via_bloq[iy0:iy1 + 1, ix0:ix1 + 1] = True

        # Footprints: pads e furos
        for f in self.b.GetFootprints():
            eh_fid = f.GetReference().startswith('FID')
            for p in f.Pads():
                nc = p.GetNetCode()
                bb = p.GetBoundingBox()
                x0, y0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
                x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
                val = nc if nc > 0 else -2
                if eh_fid:
                    x0, y0, x1, y1, val = x0 - 0.45, y0 - 0.45, x1 + 0.45, y1 + 0.45, -2
                if p.IsOnLayer(pcbnew.F_Cu):
                    self._paint_rect_on(grid, L_F, x0, y0, x1, y1, val)
                if p.IsOnLayer(pcbnew.B_Cu):
                    self._paint_rect_on(grid, L_B, x0, y0, x1, y1, val)
                if p.IsOnLayer(pcbnew.In2_Cu):
                    self._paint_rect_on(grid, L_IN2, x0, y0, x1, y1, val)
                if fill_smd and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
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
                    via_bloq[iy0:iy1 + 1, ix0:ix1 + 1] = True
                    if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                        for li in (0, 1, 2):
                            self._paint_rect_on(grid, li, cx - r, cy - r, cx + r, cy + r, -2)

        # Pistas e vias já existentes
        for t in self.b.GetTracks():
            if locked_only and not t.IsLocked():
                continue
            nc = t.GetNetCode()
            if t.Type() == pcbnew.PCB_VIA_T:
                cx, cy = loc(t.GetPosition())
                w_via = t.GetWidth(pcbnew.F_Cu) if hasattr(t, 'GetWidth') else mm(0.5)
                rv_ = pcbnew.ToMM(w_via) / 2.0
                for li in (0, 1, 2):
                    self._paint_rect_on(grid, li, cx - rv_, cy - rv_, cx + rv_, cy + rv_, nc)
                rb = rv_ + 0.34
                bx0 = max(0, int(math.floor((cx - rb) / STEP)))
                bx1 = min(NX - 1, int(math.ceil((cx + rb) / STEP)))
                by0 = max(0, int(math.floor((cy - rb) / STEP)))
                by1 = min(NY - 1, int(math.ceil((cy + rb) / STEP)))
                via_bloq[by0:by1 + 1, bx0:bx1 + 1] = True
            else:
                L = t.GetLayer()
                if L in LAYERS:
                    li = LAYERS.index(L)
                    tx0, ty0 = loc(t.GetStart())
                    tx1, ty1 = loc(t.GetEnd())
                    self._paint_seg_on(grid, li, tx0, ty0, tx1, ty1, pcbnew.ToMM(t.GetWidth()) / 2.0, nc)
        return grid, via_bloq

    def refresh_unlocked(self, extra_fn=None):
        """Reconstrói grid/via_bloq em ~2 ms a partir da cache de itens bloqueados + pistas desbloqueadas."""
        if self._hard_cache is None:
            self._hard_cache = self._scan_board(locked_only=True, fill_smd=False)
        base_g, base_vb = self._hard_cache
        grid = base_g.copy()
        via_bloq = base_vb.copy()
        for t in self.b.GetTracks():
            if t.IsLocked():
                continue
            nc = t.GetNetCode()
            if t.Type() == pcbnew.PCB_VIA_T:
                cx, cy = loc(t.GetPosition())
                w_via = t.GetWidth(pcbnew.F_Cu) if hasattr(t, 'GetWidth') else mm(0.5)
                rv_ = pcbnew.ToMM(w_via) / 2.0
                for li in (0, 1, 2):
                    self._paint_rect_on(grid, li, cx - rv_, cy - rv_, cx + rv_, cy + rv_, nc)
                rb = rv_ + 0.34
                bx0 = max(0, int(math.floor((cx - rb) / STEP)))
                bx1 = min(NX - 1, int(math.ceil((cx + rb) / STEP)))
                by0 = max(0, int(math.floor((cy - rb) / STEP)))
                by1 = min(NY - 1, int(math.ceil((cy + rb) / STEP)))
                via_bloq[by0:by1 + 1, bx0:bx1 + 1] = True
            else:
                L = t.GetLayer()
                if L in LAYERS:
                    li = LAYERS.index(L)
                    tx0, ty0 = loc(t.GetStart())
                    tx1, ty1 = loc(t.GetEnd())
                    self._paint_seg_on(grid, li, tx0, ty0, tx1, ty1, pcbnew.ToMM(t.GetWidth()) / 2.0, nc)
        if extra_fn is not None:
            extra_fn(grid)
        self.grid, self.via_bloq = grid, via_bloq

    def _block_via_area(self, cx, cy, r):
        ix0, ix1 = max(0, int(math.floor((cx - r) / STEP))), min(NX - 1, int(math.ceil((cx + r) / STEP)))
        iy0, iy1 = max(0, int(math.floor((cy - r) / STEP))), min(NY - 1, int(math.ceil((cy + r) / STEP)))
        self.via_bloq[iy0:iy1 + 1, ix0:ix1 + 1] = True

    @staticmethod
    def paint_ref_seg(arr, li, x0, y0, x1, y1, r_cells):
        L = math.hypot(x1 - x0, y1 - y0)
        npts = max(2, int(math.ceil(L / STEP)) + 1)
        for k in range(npts):
            u = k / (npts - 1)
            ix = int(round((x0 + (x1 - x0) * u) / STEP))
            iy = int(round((y0 + (y1 - y0) * u) / STEP))
            x_a, x_b = max(0, ix - r_cells), min(NX, ix + r_cells + 1)
            y_a, y_b = max(0, iy - r_cells), min(NY, iy + r_cells + 1)
            arr[li, y_a:y_b, x_a:x_b] = True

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
            rad_p = largura / 2.0 + (0.12 if nc in self.bus_ncs else 0.0)
            self._paint_seg(li, x0, y0, x1, y1, rad_p, nc)
            if self.ref_guard is not None:
                if li == L_IN2:
                    self.paint_ref_seg(self.ref_guard, L_B, x0, y0, x1, y1, self.ref_r)
                elif li == L_B and nc not in self.no_ref_ncs:
                    self.paint_ref_seg(self.ref_guard, L_IN2, x0, y0, x1, y1, self.ref_r)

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

    @staticmethod
    def _dilate2d(raw2d, k, circular=False):
        if k <= 0:
            return raw2d
        if not circular or k == 1:
            a = np.pad(raw2d.astype(np.int32), ((k + 1, k), (k + 1, k))).cumsum(0).cumsum(1)
            w = 2 * k + 1
            s = a[w:, w:] - a[:-w, w:] - a[w:, :-w] + a[:-w, :-w]
            return s > 0
        # Disco euclidiano exato (evita cantos quadrados sqrt(2)*k que bloqueiam fugas 0,5 mm e vias)
        h, w = raw2d.shape
        out = np.zeros_like(raw2d)
        r2 = k * k + k
        for dy in range(-k, k + 1):
            mx = int(math.isqrt(r2 - dy * dy))
            sy0 = max(0, -dy)
            sy1 = min(h, h - dy)
            dy0 = max(0, dy)
            dy1 = min(h, h + dy)
            row_src = raw2d[sy0:sy1]
            if mx == 0:
                out[dy0:dy1] |= row_src
            else:
                # Soma horizontal O(1) para a faixa [-mx..+mx] nesta linha dy
                cs = np.pad(row_src.astype(np.int32), ((0, 0), (mx + 1, mx))).cumsum(1)
                span = 2 * mx + 1
                out[dy0:dy1] |= (cs[:, span:] - cs[:, :-span]) > 0
        return out

    def _build_obs(self, netcode, rad_cells, bbox, grid=None, ref_guard=None):
        """Constrói máscara booleana de obstáculos (3, bh, bw) dilatada por rad_cells."""
        g_src = self.grid if grid is None else grid
        x0, y0, x1, y1 = bbox
        m = rad_cells + 2
        gx0, gy0 = max(0, x0 - m), max(0, y0 - m)
        gx1, gy1 = min(NX - 1, x1 + m), min(NY - 1, y1 + m)
        sub = g_src[:, gy0:gy1 + 1, gx0:gx1 + 1]
        raw = (sub != -1) & (sub != netcode)
        obs = np.zeros_like(raw)
        for li in (0, 1, 2):
            obs[li] = self._dilate2d(raw[li], rad_cells, circular=False)
        if ref_guard is not None:
            obs[L_IN2] |= ref_guard[L_IN2, gy0:gy1 + 1, gx0:gx1 + 1]
            if netcode not in self.no_ref_ncs:
                obs[L_B] |= ref_guard[L_B, gy0:gy1 + 1, gx0:gx1 + 1]
        return obs, gx0, gy0

    @staticmethod
    def _mask_borda_via(via_ok, ox, oy, bw, bh):
        if ox < 5:
            via_ok[:, :5 - ox] = False
        if ox + bw > NX - 5:
            via_ok[:, max(0, (NX - 5) - ox):] = False
        if oy < 5:
            via_ok[:5 - oy, :] = False
        if oy + bh > NY - 5:
            via_ok[max(0, (NY - 5) - oy):, :] = False

    def _prepare_obs_via(self, nc, rad, rv, bbox, grid, via_bloq_src, start_pair, end_pair, ref_guard=None):
        obs, ox, oy = self._build_obs(nc, rad, bbox, grid=grid, ref_guard=ref_guard)
        bh, bw = obs.shape[1], obs.shape[2]
        sx, sy, l0 = start_pair
        ex, ey, l1 = end_pair
        lsx, lsy = sx - ox, sy - oy
        lex, ley = ex - ox, ey - oy
        sub_g = grid[:, oy:oy + bh, ox:ox + bw]
        raw_sub = (sub_g != -1) & (sub_g != nc)
        if self.exact_tracks:
            for lx, ly, ll in ((lsx, lsy, l0), (lex, ley, l1)):
                y_lo, y_hi = max(0, ly - 9), min(bh, ly + 10)
                x_lo, x_hi = max(0, lx - 9), min(bw, lx + 10)
                if y_lo < y_hi and x_lo < x_hi:
                    own = (sub_g[ll, y_lo:y_hi, x_lo:x_hi] == nc).copy()
                    if y_lo <= ly < y_hi and x_lo <= lx < x_hi:
                        own[ly - y_lo, lx - x_lo] = True
                    pad_exit = self._dilate2d(own, max(1, rad - 1), circular=False)
                    raw_loc = raw_sub[ll, y_lo:y_hi, x_lo:x_hi]
                    raw_guard = self._dilate2d(raw_loc, 2, circular=True)
                    clear_mask = pad_exit & (~raw_guard)
                    obs[ll, y_lo:y_hi, x_lo:x_hi][clear_mask] = False
                if 0 <= lx < bw and 0 <= ly < bh:
                    obs[ll, ly, lx] = False
        else:
            for lx, ly, ll in ((lsx, lsy, l0), (lex, ley, l1)):
                for dy in range(-10, 11):
                    for dx in range(-10, 11):
                        nx_, ny_ = lx + dx, ly + dy
                        if 0 <= nx_ < bw and 0 <= ny_ < bh and dx * dx + dy * dy <= 100:
                            if not raw_sub[ll, ny_, nx_]:
                                y0_, y1_ = max(0, ny_ - 1), min(bh, ny_ + 2)
                                x0_, x1_ = max(0, nx_ - 1), min(bw, nx_ + 2)
                                if not np.any(raw_sub[ll, y0_:y1_, x0_:x1_]):
                                    obs[ll, ny_, nx_] = False
                if 0 <= lx < bw and 0 <= ly < bh:
                    obs[ll, ly, lx] = False
        raw_any = raw_sub[0] | raw_sub[1] | ((sub_g[2] > 0) & (sub_g[2] != nc))
        via_ok = (
            (~self._dilate2d(raw_any, rv, circular=True))
            & (~via_bloq_src[oy:oy + bh, ox:ox + bw])
            & (~self.smd_pads[oy:oy + bh, ox:ox + bw])
        )
        self._mask_borda_via(via_ok, ox, oy, bw, bh)
        return obs, via_ok, raw_any, ox, oy

    def _astar_core(self, obs, via_ok, start, goal, allow_layers, max_vias, max_nodes, w_h,
                    soft_obs=None, soft_via=None, ripup_pen=90.0, in2_extra=15.0):
        bh, bw = obs.shape[1], obs.shape[2]
        l0, lsx, lsy = start
        l1, lex, ley = goal
        via_cost = 18.0
        pq = [(w_h * math.hypot(lex - lsx, ley - lsy), 0.0, 0, l0, lsx, lsy)]
        best = {(l0, lsx, lsy): 0.0}
        prev = {}
        nodes = 0
        found = None
        while pq and nodes < max_nodes:
            _, g, nv, li, x, y = heapq.heappop(pq)
            if x == lex and y == ley and li == l1:
                found = (li, x, y)
                break
            if g > best.get((li, x, y), 1e18) + 1e-6:
                continue
            nodes += 1
            in_soft = (soft_obs is not None) and bool(soft_obs[li, y, x])
            for dx, dy, dc in DIRS:
                nx_, ny_ = x + dx, y + dy
                if 0 <= nx_ < bw and 0 <= ny_ < bh and not obs[li, ny_, nx_]:
                    if soft_obs is not None and soft_obs[li, ny_, nx_]:
                        pen = 4.0 if in_soft else ripup_pen
                    else:
                        pen = 0.0
                    ng = g + dc + pen
                    st = (li, nx_, ny_)
                    if ng < best.get(st, 1e18):
                        best[st] = ng
                        prev[st] = (li, x, y)
                        h = math.hypot(lex - nx_, ley - ny_) + (via_cost if li != l1 else 0.0)
                        heapq.heappush(pq, (ng + w_h * h, ng, nv, li, nx_, ny_))
            if nv < max_vias and len(allow_layers) > 1 and via_ok[y, x]:
                v_pen = ripup_pen if (soft_via is not None and soft_via[y, x]) else 0.0
                for oli in allow_layers:
                    if oli != li and not obs[oli, y, x]:
                        extra = in2_extra if oli == L_IN2 else 0.0
                        ng = g + via_cost + extra + v_pen
                        st = (oli, x, y)
                        if ng < best.get(st, 1e18):
                            best[st] = ng
                            prev[st] = (li, x, y)
                            h = math.hypot(lex - x, ley - y) + (via_cost if oli != l1 else 0.0)
                            heapq.heappush(pq, (ng + w_h * h, ng, nv + 1, oli, x, y))
        if found is None:
            return None
        path = []
        cur = found
        while cur is not None:
            path.append(cur)
            cur = prev.get(cur)
        path.reverse()
        return path

    @staticmethod
    def _simplify_pts(pts):
        if len(pts) < 2:
            return pts
        simp = [pts[0]]
        for i in range(1, len(pts) - 1):
            x0, y0 = simp[-1]
            x1, y1 = pts[i]
            x2, y2 = pts[i + 1]
            dx1, dy1 = x1 - x0, y1 - y0
            dx2, dy2 = x2 - x1, y2 - y1
            if abs(dx1 * dy2 - dy1 * dx2) < 1e-6 and (dx1 * dx2 + dy1 * dy2) >= 0:
                continue
            simp.append((x1, y1))
        simp.append(pts[-1])
        return simp

    @staticmethod
    def _extract_segs_vias(path, p0, p1, ox, oy):
        seg_l = path[0][0]
        pts = [p0]
        segs = []
        vias = []
        for idx_p in range(1, len(path)):
            li, x, y = path[idx_p]
            px, py = from_g(x + ox, y + oy)
            if li != seg_l:
                if len(pts) >= 2:
                    segs.append((seg_l, Router._simplify_pts(pts)))
                vx, vy = pts[-1]
                vias.append((vx, vy))
                seg_l = li
                pts = [(vx, vy)]
            else:
                pts.append((px, py))
        pts[-1] = p1
        if len(pts) >= 2:
            segs.append((seg_l, Router._simplify_pts(pts)))
        return segs, vias

    def route(self, net, p0, l0, p1, l1, width=0.2, clear=0.18, via_d=0.5, via_drill=0.25,
              max_vias=4, allow_layers=(0, 1), margin=8.0, max_nodes=80000, locked=False, w_h=1.0,
              in2_extra=15.0):
        """Encaminha entre p0=(x0,y0) em camada l0 e p1=(x1,y1) em camada l1. Devolve True se conseguiu."""
        nc = net.GetNetCode()
        sx, sy = to_g(*p0)
        ex, ey = to_g(*p1)
        rad = max(1, int(math.floor((width / 2.0 + clear) / STEP + 0.25)))
        rv = int(math.ceil((via_d / 2.0 + clear) / STEP))
        bx0 = max(0, min(sx, ex) - int(margin / STEP))
        by0 = max(0, min(sy, ey) - int(margin / STEP))
        bx1 = min(NX - 1, max(sx, ex) + int(margin / STEP))
        by1 = min(NY - 1, max(sy, ey) + int(margin / STEP))
        obs, via_ok, _, ox, oy = self._prepare_obs_via(
            nc, rad, rv, (bx0, by0, bx1, by1), self.grid, self.via_bloq,
            (sx, sy, l0), (ex, ey, l1), ref_guard=self.ref_guard,
        )
        path = self._astar_core(
            obs, via_ok, (l0, sx - ox, sy - oy), (l1, ex - ox, ey - oy),
            allow_layers, max_vias, max_nodes, w_h, in2_extra=in2_extra,
        )
        if path is None and math.hypot(ex - sx, ey - sy) >= 150:
            rev = self._astar_core(
                obs, via_ok, (l1, ex - ox, ey - oy), (l0, sx - ox, sy - oy),
                allow_layers, max_vias, max_nodes, w_h, in2_extra=in2_extra,
            )
            if rev is not None:
                rev.reverse()
                path = rev
        if path is None:
            return False
        segs, vias = self._extract_segs_vias(path, p0, p1, ox, oy)
        # Intercalar troços e vias na mesma ordem de camada
        for idx_s, (seg_l, pts) in enumerate(segs):
            self.add_track(net, seg_l, width, pts, locked=locked)
            if idx_s < len(vias):
                vx, vy = vias[idx_s]
                self.add_via(net, vx, vy, via_d, via_drill, locked=locked)
        return True

    @staticmethod
    def _dist_pt_seg(px, py, ax, ay, bx, by):
        vx, vy = bx - ax, by - ay
        l2 = vx * vx + vy * vy
        if l2 < 1e-12:
            return math.hypot(px - ax, py - ay)
        t = max(0.0, min(1.0, ((px - ax) * vx + (py - ay) * vy) / l2))
        return math.hypot(px - (ax + t * vx), py - (ay + t * vy))

    @staticmethod
    def _dist_seg_seg(a0, a1, b0, b1):
        def ccw(p1, p2, p3):
            return (p3[1] - p1[1]) * (p2[0] - p1[0]) - (p2[1] - p1[1]) * (p3[0] - p1[0])
        def inter(p1, p2, p3, p4):
            d1, d2 = ccw(p3, p4, p1), ccw(p3, p4, p2)
            d3, d4 = ccw(p1, p2, p3), ccw(p1, p2, p4)
            return ((d1 > 0 and d2 < 0) or (d1 < 0 and d2 > 0)) and ((d3 > 0 and d4 < 0) or (d3 < 0 and d4 > 0))
        if inter(a0, a1, b0, b1):
            return 0.0
        return min(
            Router._dist_pt_seg(a0[0], a0[1], b0[0], b0[1], b1[0], b1[1]),
            Router._dist_pt_seg(a1[0], a1[1], b0[0], b0[1], b1[0], b1[1]),
            Router._dist_pt_seg(b0[0], b0[1], a0[0], a0[1], a1[0], a1[1]),
            Router._dist_pt_seg(b1[0], b1[1], a0[0], a0[1], a1[0], a1[1]),
        )

    def route_ripup(self, net, p0, l0, p1, l1, width=0.15, clear=0.15, via_d=0.45, via_drill=0.20,
                    max_vias=8, allow_layers=(0, 1, 2), margin=45.0, max_nodes=180000, w_h=1.25,
                    protect_fn=None, in2_extra=15.0):
        """Encaminha permitindo remover pistas/vias desbloqueadas no caminho (rip-up-and-reroute)."""
        if self._hard_cache is None or getattr(self, '_hard_prot', None) is not protect_fn:
            hg, hvb = self._scan_board(locked_only=True, fill_smd=False)
            if protect_fn is not None:
                protect_fn(hg)
            self._hard_cache = (hg, hvb)
            self._hard_prot = protect_fn
        hard_grid, hard_vbloq = self._hard_cache
        nc = net.GetNetCode()
        sx, sy = to_g(*p0)
        ex, ey = to_g(*p1)
        rad = max(1, int(math.floor((width / 2.0 + clear) / STEP + 0.25)))
        rv = int(math.ceil((via_d / 2.0 + clear) / STEP))
        bx0 = max(0, min(sx, ex) - int(margin / STEP))
        by0 = max(0, min(sy, ey) - int(margin / STEP))
        bx1 = min(NX - 1, max(sx, ex) + int(margin / STEP))
        by1 = min(NY - 1, max(sy, ey) + int(margin / STEP))
        hard_obs, via_ok_hard, _, ox, oy = self._prepare_obs_via(
            nc, rad, rv, (bx0, by0, bx1, by1), hard_grid, hard_vbloq,
            (sx, sy, l0), (ex, ey, l1), ref_guard=self.hard_ref_guard,
        )
        obs_cur, via_ok_cur, _, _, _ = self._prepare_obs_via(
            nc, rad, rv, (bx0, by0, bx1, by1), self.grid, self.via_bloq,
            (sx, sy, l0), (ex, ey, l1), ref_guard=self.ref_guard,
        )
        soft_obs = obs_cur & (~hard_obs)
        soft_via = ~via_ok_cur
        path = self._astar_core(
            hard_obs, via_ok_hard, (l0, sx - ox, sy - oy), (l1, ex - ox, ey - oy),
            allow_layers, max_vias, max_nodes, w_h,
            soft_obs=soft_obs, soft_via=soft_via, ripup_pen=30.0, in2_extra=in2_extra,
        )
        if path is None and math.hypot(ex - sx, ey - sy) >= 120:
            rev = self._astar_core(
                hard_obs, via_ok_hard, (l1, ex - ox, ey - oy), (l0, sx - ox, sy - oy),
                allow_layers, max_vias, max_nodes, w_h,
                soft_obs=soft_obs, soft_via=soft_via, ripup_pen=30.0, in2_extra=in2_extra,
            )
            if rev is not None:
                rev.reverse()
                path = rev
        if path is None:
            return False, 0
        segs, vias = self._extract_segs_vias(path, p0, p1, ox, oy)
        # Identificar troços/vias desbloqueados que colidem e expandir para toda a cadeia conexa desbloqueada
        flat_segs = []
        for seg_l, pts in segs:
            for a, b in zip(pts, pts[1:]):
                flat_segs.append((seg_l, a, b))
        pad_tol = clear + 0.06
        unlocked = [it for it in self.b.GetTracks() if not it.IsLocked() and it.GetNetCode() != nc]
        pts_item = {}
        seeds = []
        for idx, it in enumerate(unlocked):
            nc_it = it.GetNetCode()
            hit = False
            if it.Type() == pcbnew.PCB_VIA_T:
                vx0, vy0 = loc(it.GetPosition())
                w_v = it.GetWidth(pcbnew.F_Cu) if hasattr(it, 'GetWidth') else mm(0.5)
                rv_it = pcbnew.ToMM(w_v) / 2.0
                pts_item[idx] = (nc_it, [(vx0, vy0, None)])
                if any(math.hypot(vx0 - vx, vy0 - vy) <= rv_it + via_d / 2.0 + pad_tol for vx, vy in vias):
                    hit = True
                elif any(self._dist_pt_seg(vx0, vy0, a[0], a[1], b[0], b[1]) <= rv_it + width / 2.0 + pad_tol
                         for _, a, b in flat_segs):
                    hit = True
            else:
                L = it.GetLayer()
                if L not in LAYERS:
                    continue
                li_it = LAYERS.index(L)
                s0, e0 = loc(it.GetStart()), loc(it.GetEnd())
                rt_it = pcbnew.ToMM(it.GetWidth()) / 2.0
                pts_item[idx] = (nc_it, [(s0[0], s0[1], li_it), (e0[0], e0[1], li_it)])
                if any(self._dist_pt_seg(vx, vy, s0[0], s0[1], e0[0], e0[1]) <= rt_it + via_d / 2.0 + pad_tol
                       for vx, vy in vias):
                    hit = True
                elif any(self._dist_seg_seg(s0, e0, a, b) <= rt_it + width / 2.0 + pad_tol
                         for seg_l, a, b in flat_segs if seg_l == li_it):
                    hit = True
                elif self.ref_guard is not None:
                    r_ref_mm = self.ref_r * STEP
                    if li_it == L_B and nc_it not in self.no_ref_ncs and any(
                        self._dist_seg_seg(s0, e0, a, b) <= r_ref_mm
                        for seg_l, a, b in flat_segs if seg_l == L_IN2
                    ):
                        hit = True
                    elif li_it == L_IN2 and nc not in self.no_ref_ncs and any(
                        self._dist_seg_seg(s0, e0, a, b) <= r_ref_mm
                        for seg_l, a, b in flat_segs if seg_l == L_B
                    ):
                        hit = True
            if hit:
                seeds.append(idx)

        comp = set(seeds)
        fila = list(seeds)
        by_nc = {}
        for idx, (nc_it, _) in pts_item.items():
            by_nc.setdefault(nc_it, []).append(idx)
        while fila:
            cur = fila.pop()
            nc_it, p_cur = pts_item[cur]
            for j in by_nc.get(nc_it, ()):
                if j in comp:
                    continue
                _, p_j = pts_item[j]
                toca = any(
                    (la is None or lb is None or la == lb)
                    and abs(xa - xb) < 0.05 and abs(ya - yb) < 0.05
                    and math.hypot(xa - xb, ya - yb) < 0.05
                    for xa, ya, la in p_cur for xb, yb, lb in p_j
                )
                if toca:
                    comp.add(j)
                    fila.append(j)

        if len({pts_item[i][0] for i in comp}) > 6 or len(comp) > 220:
            return False, 0

        for idx in comp:
            self.b.Delete(unlocked[idx])
        for idx_s, (seg_l, pts) in enumerate(segs):
            self.add_track(net, seg_l, width, pts, locked=False)
            if idx_s < len(vias):
                vx, vy = vias[idx_s]
                self.add_via(net, vx, vy, via_d, via_drill, locked=False)
        return True, len(comp)

    def _commit_simplified(self, net, li, width, pts, locked=False):
        if len(pts) < 2:
            return
        self.add_track(net, li, width, self._simplify_pts(pts), locked=locked)
