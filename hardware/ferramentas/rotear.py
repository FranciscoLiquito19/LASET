"""rotear.py: roteador simples em grelha (A*), uma camada de cada vez, para ligações curtas.

Uso como módulo:
    R = Roteador(board)
    R.ligar('CFG', (x1, y1), (x2, y2), camada=pcbnew.B_Cu, largura=0.2)   -> lista de pontos ou None
    R.via_livre('GND', perto=(x, y), raio=2.0, proibido=[...], plano=None) -> (x, y) ou None
Os obstáculos são pads, vias e pistas de OUTRAS redes, com a folga dada (por omissão 0,2 mm).
"""
import heapq
import math
import pcbnew

mm, MM = pcbnew.FromMM, pcbnew.ToMM
PASSO = 0.05


def d_seg(px, py, x1, y1, x2, y2):
    dx, dy = x2 - x1, y2 - y1
    L = dx * dx + dy * dy
    t = 0 if L == 0 else max(0, min(1, ((px - x1) * dx + (py - y1) * dy) / L))
    return math.hypot(px - x1 - t * dx, py - y1 - t * dy)


class Roteador:
    def __init__(self, b, folga=0.2):
        self.b, self.folga = b, folga
        self.obst = {pcbnew.F_Cu: [], pcbnew.B_Cu: []}     # (tipo, geom, rede, bbox)
        self.vias = []                                       # (x, y, r, rede)
        self.keepout = []                                    # retângulos sem pistas/vias
        for z in b.Zones():
            if z.GetIsRuleArea() and z.GetDoNotAllowTracks():
                bb = z.GetBoundingBox()
                self.keepout.append((MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom())))
        for fp in b.GetFootprints():
            for p in fp.Pads():
                for L in (pcbnew.F_Cu, pcbnew.B_Cu):
                    if p.IsOnLayer(L):
                        self._pad(p, L)
        for t in b.GetTracks():
            self._item(t)

    def _pad(self, p, L):
        bb = p.GetBoundingBox()
        r = (MM(bb.GetX()), MM(bb.GetY()), MM(bb.GetRight()), MM(bb.GetBottom()))
        self.obst[L].append(('r', r, p.GetNetCode(), r))

    def _item(self, t):
        if t.GetClass() == 'PCB_VIA':
            x, y, r = MM(t.GetPosition().x), MM(t.GetPosition().y), MM(t.GetWidth(pcbnew.F_Cu)) / 2
            self.vias.append((x, y, r, t.GetNetCode()))
            for L in (pcbnew.F_Cu, pcbnew.B_Cu):
                self.obst[L].append(('c', (x, y, r), t.GetNetCode(), (x - r, y - r, x + r, y + r)))
        elif t.GetLayer() in self.obst:
            s = (MM(t.GetStart().x), MM(t.GetStart().y), MM(t.GetEnd().x), MM(t.GetEnd().y), MM(t.GetWidth()) / 2)
            bb = (min(s[0], s[2]) - s[4], min(s[1], s[3]) - s[4], max(s[0], s[2]) + s[4], max(s[1], s[3]) + s[4])
            self.obst[t.GetLayer()].append(('s', s, t.GetNetCode(), bb))

    def folga_ponto(self, x, y, L, rede, raio):
        """menor distância (bordo a bordo) de um círculo de raio 'raio' a cobre de outra rede"""
        melhor = 9.0
        for tipo, g, n, bb in self.obst[L]:
            if n == rede and n > 0:
                continue
            if x < bb[0] - 1.5 or x > bb[2] + 1.5 or y < bb[1] - 1.5 or y > bb[3] + 1.5:
                continue
            if tipo == 'r':
                d = math.hypot(max(g[0] - x, 0, x - g[2]), max(g[1] - y, 0, y - g[3]))
            elif tipo == 'c':
                d = math.hypot(x - g[0], y - g[1]) - g[2]
            else:
                d = d_seg(x, y, *g[:4]) - g[4]
            melhor = min(melhor, d - raio)
        return melhor

    def livre(self, x, y, L, rede, raio):
        if any(k[0] - raio <= x <= k[2] + raio and k[1] - raio <= y <= k[3] + raio for k in self.keepout):
            return False
        return self.folga_ponto(x, y, L, rede, raio) >= self.folga

    def ligar(self, nome_rede, a, z, camada=pcbnew.B_Cu, largura=0.2, margem=3.0, desenhar=True):
        rede = self.b.GetNetsByName()[self._nome(nome_rede)].GetNetCode()
        w2 = largura / 2
        x0, y0 = min(a[0], z[0]) - margem, min(a[1], z[1]) - margem
        nx = int((abs(a[0] - z[0]) + 2 * margem) / PASSO) + 1
        ny = int((abs(a[1] - z[1]) + 2 * margem) / PASSO) + 1
        P = lambda i, j: (x0 + i * PASSO, y0 + j * PASSO)
        ia, ja = round((a[0] - x0) / PASSO), round((a[1] - y0) / PASSO)
        iz, jz = round((z[0] - x0) / PASSO), round((z[1] - y0) / PASSO)
        cache = {}

        def ok(i, j):
            if (i, j) in cache:
                return cache[(i, j)]
            x, y = P(i, j)
            # perto das pontas o pad/via de partida e chegada é da mesma rede: deixa sair
            r = self.livre(x, y, camada, rede, w2)
            cache[(i, j)] = r
            return r
        viz = [(1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
        h = lambda i, j: math.hypot(i - iz, j - jz)
        aberto = [(h(ia, ja), 0.0, ia, ja, None, None)]
        veio, custo = {}, {(ia, ja): 0.0}
        while aberto:
            f, g, i, j, pi, pd = heapq.heappop(aberto)
            if (i, j) in veio:
                continue
            veio[(i, j)] = (pi, pd)
            if (i, j) == (iz, jz):
                break
            for di, dj, c in viz:
                ni, nj = i + di, j + dj
                if not (0 <= ni < nx and 0 <= nj < ny) or (ni, nj) in veio:
                    continue
                if not ok(ni, nj) and math.hypot(ni - iz, nj - jz) > 0 and math.hypot(ni - ia, nj - ja) > 0:
                    continue
                pen = 0.3 if pd is not None and pd != (di, dj) else 0.0       # menos curvas
                ng = g + c + pen
                if ng < custo.get((ni, nj), 1e9):
                    custo[(ni, nj)] = ng
                    heapq.heappush(aberto, (ng + h(ni, nj), ng, ni, nj, (i, j), (di, dj)))
        if (iz, jz) not in veio:
            return None
        cam, k = [], (iz, jz)
        while k:
            cam.append(k)
            k = veio[k][0]
        cam.reverse()
        # simplificar: só os pontos onde a direção muda
        pts = [cam[0]]
        for p, q, r in zip(cam, cam[1:], cam[2:]):
            if (q[0] - p[0], q[1] - p[1]) != (r[0] - q[0], r[1] - q[1]):
                pts.append(q)
        pts.append(cam[-1])
        pts = [P(*p) for p in pts]
        pts[0], pts[-1] = a, z
        if desenhar:
            self.pista(nome_rede, pts, largura, camada)
        return pts

    def _nome(self, n):
        for k in self.b.GetNetsByName().keys():
            if str(k) == n or str(k).split('/')[-1] == n:
                return k
        raise KeyError(n)

    def pista(self, nome_rede, pts, largura=0.2, camada=pcbnew.B_Cu):
        net = self.b.GetNetsByName()[self._nome(nome_rede)]
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            t = pcbnew.PCB_TRACK(self.b)
            t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1))); t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
            t.SetWidth(mm(largura)); t.SetLayer(camada); t.SetNet(net); self.b.Add(t); self._item(t)

    def via(self, nome_rede, x, y, d=0.6, f=0.3):
        v = pcbnew.PCB_VIA(self.b); v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
        v.SetWidth(mm(d)); v.SetDrill(mm(f)); v.SetNet(self.b.GetNetsByName()[self._nome(nome_rede)]); self.b.Add(v); self._item(v)

    def via_livre(self, nome_rede, perto, raio=2.0, proibido=(), plano=None, longe_de=(), d_longe=0.0):
        """lugar livre (F e B) para uma via de 0,6/0,3, a >= 0,8 mm (centro) de outras vias,
        o mais perto possível de 'perto'. 'plano' = (camada, rede) onde o ponto tem de estar cheio."""
        rede = self.b.GetNetsByName()[self._nome(nome_rede)].GetNetCode()
        cand = []
        k = int(raio / 0.05)
        for i in range(-k, k + 1):
            for j in range(-k, k + 1):
                x, y = perto[0] + i * 0.05, perto[1] + j * 0.05
                d = math.hypot(x - perto[0], y - perto[1])
                if d <= raio:
                    cand.append((d, x, y))
        cand.sort()
        zonas = []
        if plano:
            for z in self.b.Zones():
                if not z.GetIsRuleArea() and z.GetLayer() == plano[0] and str(z.GetNetname()).split('/')[-1] == plano[1]:
                    zonas.append(z)
        for d, x, y in cand:
            if any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in proibido):
                continue
            if any(math.hypot(x - a, y - c) < d_longe for a, c in longe_de):
                continue
            if any(math.hypot(x - vx, y - vy) < 0.8 for vx, vy, vr, vn in self.vias):
                continue
            if not (self.livre(x, y, pcbnew.F_Cu, rede, 0.3) and self.livre(x, y, pcbnew.B_Cu, rede, 0.3)):
                continue
            # nada de via dentro ou a tocar num pad, nem da mesma rede
            if any(o[0] == 'r' and math.hypot(max(o[1][0] - x, 0, x - o[1][2]), max(o[1][1] - y, 0, y - o[1][3])) < 0.4
                   for L in (pcbnew.F_Cu, pcbnew.B_Cu) for o in self.obst[L]):
                continue
            if zonas:
                pt = pcbnew.VECTOR2I(mm(x), mm(y))
                dentro = False
                for z in zonas:
                    fl = z.GetFilledPolysList(plano[0])
                    if fl.Contains(pt) and all(fl.Contains(pcbnew.VECTOR2I(mm(x + 0.45 * math.cos(a)), mm(y + 0.45 * math.sin(a))))
                                               for a in [k_ * math.pi / 4 for k_ in range(8)]):
                        dentro = True
                if not dentro:
                    continue
            return x, y
        return None
