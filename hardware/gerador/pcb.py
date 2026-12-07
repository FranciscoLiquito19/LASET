"""Gera a placa compacta (laset_gateway.kicad_pcb) a partir do esquema, com peças SMD nas duas faces.

Uso:  python3 pcb.py          (precisa do módulo pcbnew do KiCad 10)
      L=64 python3 pcb.py     (lado da placa em mm; por omissão LADO abaixo)

O que faz:
  1. Exporta a netlist do esquema com o kicad-cli.
  2. Cria a placa: 4 camadas (F.Cu sinal, In1 GND, In2 3,3 V/5 V, B.Cu sinal), contorno
     quadrado de LADO mm, dois furos de fixação, regras e classes de redes (no .kicad_pro).
  3. Coloca cada footprint com o caminho folha/símbolo do esquema, para o "Atualizar PCB a
     partir do esquema" (F8) do KiCad reconhecer as peças.
  4. Disposição em duas faces: conectores, andar de potência e Ethernet em cima (F.Cu);
     microcontrolador, isoladores e a maior parte dos passivos em baixo (B.Cu). As peças
     principais têm posição fixa em ANCORAS (x, y, rotação, face); as restantes são postas
     o mais perto possível dos pinos a que ligam, na face que der a ligação mais curta
     (com penalização por via), sem sobreposição e dentro do seu domínio.
  5. Faixa de isolamento sem cobre por baixo dos isoladores, planos interiores e as zonas
     de cobre do andar de potência em F.Cu.

Coordenadas: mm, origem no canto superior esquerdo da placa, x para a direita, y para
baixo, vistas de cima (também para as peças da face de baixo).

Só deve ser corrido enquanto não houver pistas: refaz a placa de raiz.
"""
import json
import os
import re
import subprocess
import sys
import tempfile

import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew, caixa_vertices  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)

AQUI = os.path.dirname(os.path.abspath(__file__))
HW = os.path.normpath(os.path.join(AQUI, '..'))
SCH = os.path.join(HW, 'laset_gateway.kicad_sch')
PCB = os.path.join(HW, 'laset_gateway.kicad_pcb')
PRO = os.path.join(HW, 'laset_gateway.kicad_pro')
LIBS = os.environ.get('KICAD10_FOOTPRINT_DIR', os.environ.get('KICAD_FOOTPRINTS', '/usr/share/kicad/footprints'))

LADO = float(os.environ.get('L', 70.0))
W = H = LADO
OX, OY = 100.0, 50.0         # canto superior esquerdo na folha
RES = 0.1                    # resolução da grelha de ocupação (mm)
FOLGA = 0.15                 # folga mínima entre courtyards (mm)
# Folga maior no lado lógico, para deixar canais às pistas entre os passivos
FOLGA_LOGICO = float(os.environ.get('FOLGA', 0.5))   # 0,5 mm deixa canais para pistas entre as peças
PEN_VIA = float(os.environ.get('PEN_VIA', 1.5))   # custo (mm) de mudar de face por uma via

# Faixa de isolamento (lado lógico em cima, lados isolados em baixo). 6,8 mm sem cobre em
# todas as camadas, entre as duas filas de pads dos isoladores SOIC largos.
Y_ISO = H - 16.0
BARREIRA = (Y_ISO - 3.4, Y_ISO + 3.4)
SEP_ISO = 1.9                # entre lados isolados vizinhos (mm, todas as camadas)
# Domínios isolados (x0, x1), abaixo da barreira, da esquerda para a direita. O do PWM é o
# mais largo (J11 tem 6 vias) e o isolador dele (SOIC-16 largo) é mais curto: sobra lugar
# na faixa de isolamento, junto ao bordo direito, para o furo de fixação H2.
_larg = {'CAN1': 13.6, 'CAN2': 13.6, '485': 13.6, 'PWM': 18.2}
_resto = W - 0.8 - sum(_larg.values()) - 3 * SEP_ISO
ISO = {}
_x = 0.4 + _resto / 2
for _d in ('CAN1', 'CAN2', '485', 'PWM'):
    ISO[_d] = (_x, _x + _larg[_d])
    _x += _larg[_d] + SEP_ISO
REDES_ISO = {
    'CAN1': {'CANH1', 'CANL1', 'GNDISO_CAN1', 'GND_CAN1', 'MID1', 'TL1', 'VISOOUT1', 'VISO_CAN1'},
    'CAN2': {'CANH2', 'CANL2', 'GNDISO_CAN2', 'GND_CAN2', 'MID2', 'TL2', 'VISOOUT2', 'VISO_CAN2'},
    '485': {'GNDISO_485', 'GND_485', 'RS485_A', 'RS485_B', 'T485', 'VISO_485'},
    'PWM': {'GND_PWM', 'PWM1_ISO', 'PWM2_ISO', 'PWM3_ISO', 'PWM1_OUT', 'PWM2_OUT', 'PWM3_OUT',
            'VISO_PWM', 'FALHA_ISO'},
}
MASSA_ISO = {'CAN1': '/CAN FD/GND_CAN1', 'CAN2': '/CAN FD/GND_CAN2', '485': '/RS485 e RS232/GND_485',
             'PWM': '/PWM isolado/GND_PWM'}
ALIM = {'GND', '+3V3', '+5V', 'VIN'}
PAD_SMD = pcbnew.PAD_ATTRIB_SMD


def cx(d):
    return (ISO[d][0] + ISO[d][1]) / 2


# Peças com posição fixa: ref -> (x, y, rot, face). (x, y) é o centro do courtyard.
# rot em graus (sentido anti-horário visto de cima); face 'F' (cima) ou 'B' (baixo).
# Formato alternativo para conectores: ('borda', lado, pos, rot, face): courtyard encostado
# ao bordo, pos ao longo dele.
def ancoras():
    a = {}
    yi = Y_ISO
    # Isoladores (face de baixo) sobre a barreira, pinos 1.. (lado lógico) em cima.
    # Visto de cima, uma peça da face de baixo fica espelhada: rot 90 põe os pinos 1-10 em cima.
    for ref, d in (('U5', 'CAN1'), ('U6', 'CAN2'), ('U7', '485')):
        a[ref] = (cx(d), yi, 'p1,8:cima', 'B')
    # isolador do PWM encostado à esquerda do seu domínio; o furo H2 fica à direita, na faixa
    a['U14'] = (ISO['PWM'][0] + 5.6, yi, 'p1,8:cima', 'B')
    a['H2'] = (W - 3.65, yi, 0, 'F')
    # Conectores dos barramentos isolados no bordo de baixo (face de cima), pinos para dentro
    for ref, d, n in (('J11', 'PWM', 6), ('J4', 'CAN1', 3), ('J5', 'CAN2', 3), ('J6', '485', 3)):
        a[ref] = ('borda', 'baixo', cx(d), f'p1,{n}:cima', 'F')
    a['J11'] = ('borda', 'baixo', ISO['PWM'][0] + 9.1, 'p1,6:cima', 'F')
    return a


ANCORAS_EXTRA = {}           # preenchido por disposicao_logica()

# Andar de potência: uma zona de cobre em F.Cu por rede (polígono de vértices (x, y)).
POTENCIA = []
# Áreas onde as peças automáticas não entram, por face: (x0, y0, x1, y1, faces)
RESERVA = []
# Área à volta do LM5177 onde a classe HV usa 0,15 mm (sob máscara de solda; IPC-2221B B4)
LM5177_AREA = None

ROTS = (0, 90, 180, 270)


# ---------------------------------------------------------------- netlist
def netlist():
    with tempfile.TemporaryDirectory() as d:
        f = os.path.join(d, 'n.net')
        subprocess.run([os.environ.get('KICAD_CLI', 'kicad-cli'), 'sch', 'export', 'netlist', '-o', f, SCH], check=True, capture_output=True)
        t = open(f, encoding='utf-8').read()
    # netlist do KiCad 10: um bloco por linha, por isso as expressões aceitam qualquer espaço
    comps = {}
    for b in re.split(r'\(comp\s+\(ref\s+', t)[1:]:
        ref = re.match(r'"([^"]+)"', b).group(1)
        sp = re.search(r'\(sheetpath\s+\(names\s+"([^"]*)"\)\s+\(tstamps\s+"([^"]*)"\)\s*\)\s*\(tstamps\s+"([^"]*)"\)', b)
        comps[ref] = {
            'valor': re.search(r'\(value\s+"([^"]*)"\)', b).group(1),
            'fp': re.search(r'\(footprint\s+"([^"]*)"\)', b).group(1),
            'folha': sp.group(1),
            'caminho': sp.group(2) + sp.group(3),
            'ficheiro': (re.search(r'\(name\s+"Sheetfile"\)\s+\(value\s+"([^"]*)"\)', b) or [None, ''])[1],
        }
    redes = {}
    for b in re.split(r'\(net\s+\(code', t)[1:]:
        nome = re.search(r'\(name\s+"([^"]*)"\)', b).group(1)
        redes[nome] = re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', b)
    return comps, redes


def posicoes_esquema():
    """Posição (x, y) de cada símbolo na sua folha do esquema, por referência."""
    out = {}
    for nome in os.listdir(HW):
        if not nome.endswith('.kicad_sch') or nome == os.path.basename(SCH):
            continue
        t = open(os.path.join(HW, nome), encoding='utf-8').read()
        for m in re.finditer(r'\(symbol\s+\(lib_id\s+"[^"]+"\)\s+\(at\s+([-\d.]+)\s+([-\d.]+)[^)]*\)'
                             r'.*?\(property\s+"Reference"\s+"([^"]+)"', t, re.S):
            out[m.group(3)] = (float(m.group(1)), float(m.group(2)))
    return out


def curto(nome):
    return nome.rsplit('/', 1)[-1]


# ---------------------------------------------------------------- geometria
def mm(v):
    return pcbnew.FromMM(float(v))


def pt(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def face(fp):
    return 'B' if fp.IsFlipped() else 'F'


def caixa(fp):
    """Caixa do courtyard (x0, y0, x1, y1) em mm, coordenadas locais da placa."""
    fp.BuildCourtyardCaches()
    c = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    if c.OutlineCount():
        b = caixa_vertices(c)
    else:
        b = fp.GetBoundingBox(False, False)
    return (pcbnew.ToMM(b.GetX()) - OX, pcbnew.ToMM(b.GetY()) - OY,
            pcbnew.ToMM(b.GetRight()) - OX, pcbnew.ToMM(b.GetBottom()) - OY)


def por(fp, x, y, rot, f='F'):
    if (f == 'B') != fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pt(x, y))


def por_centro(fp, cx_, cy_, rot, f='F'):
    por(fp, 0, 0, rot, f)
    x0, y0, x1, y1 = caixa(fp)
    por(fp, cx_ - (x0 + x1) / 2, cy_ - (y0 + y1) / 2, rot, f)


def por_borda(fp, lado, pos, rot, f='F', m=0.3):
    por(fp, 0, 0, rot, f)
    x0, y0, x1, y1 = caixa(fp)
    if lado == 'cima':
        por(fp, pos - (x0 + x1) / 2, m - y0, rot, f)
    elif lado == 'baixo':
        por(fp, pos - (x0 + x1) / 2, H - m - y1, rot, f)
    elif lado == 'esq':
        por(fp, m - x0, pos - (y0 + y1) / 2, rot, f)
    elif lado == 'dir':
        por(fp, W - m - x1, pos - (y0 + y1) / 2, rot, f)


def posicao(pad):
    p = pad.GetPosition()
    return pcbnew.ToMM(p.x) - OX, pcbnew.ToMM(p.y) - OY


def furos(fp):
    """Furos que atravessam a placa (vias térmicas, pinos de guia, furos de fixação):
    (x, y, raio) em mm. Bloqueiam a outra face."""
    out = []
    for p in fp.Pads():
        if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
            x, y = posicao(p)
            r = max(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y), pcbnew.ToMM(p.GetDrillSize().x)) / 2
            out.append((x, y, r))
    return out


# ---------------------------------------------------------------- grelha
N = int(round(W / RES)), int(round(H / RES))


def idx(v):
    return int(round(v / RES))


class Grelha:
    def __init__(self):
        self.ocup = {f: np.zeros((N[1], N[0]), dtype=bool) for f in 'FB'}
        self.folga = FOLGA
        self.dominio = {}
        logico = np.zeros((N[1], N[0]), dtype=bool)
        logico[:idx(BARREIRA[0]), :] = True
        self.dominio['logico'] = logico
        for d, (x0, x1) in ISO.items():
            m = np.zeros_like(logico)
            m[idx(BARREIRA[1]):, idx(x0):idx(x1)] = True
            self.dominio[d] = m
        borda = np.zeros_like(logico)
        k = idx(0.4)
        borda[:k, :] = borda[-k:, :] = borda[:, :k] = borda[:, -k:] = True
        self.borda = borda

    def marcar(self, c, faces='FB', folga=None):
        x0, y0, x1, y1 = c
        f = self.folga if folga is None else folga
        for fc in faces:
            self.ocup[fc][max(0, idx(y0 - f)):max(0, idx(y1 + f)), max(0, idx(x0 - f)):max(0, idx(x1 + f))] = True

    def marcar_disco(self, x, y, r, faces='FB'):
        yy, xx = np.ogrid[:N[1], :N[0]]
        m = (xx * RES - x) ** 2 + (yy * RES - y) ** 2 <= (r + self.folga) ** 2
        for fc in faces:
            self.ocup[fc] |= m

    def livres(self, fc, dominio, w, h):
        """Mapa booleano: True onde um retângulo w x h (mm) cabe com o canto sup. esq. na célula."""
        bloq = self.ocup[fc] | ~self.dominio[dominio] | self.borda
        a = np.pad(bloq.astype(np.int32), ((1, 0), (1, 0))).cumsum(0).cumsum(1)
        kw, kh = int(np.ceil((w + 2 * self.folga) / RES)), int(np.ceil((h + 2 * self.folga) / RES))
        if kh >= a.shape[0] or kw >= a.shape[1]:
            return None
        s = a[kh:, kw:] - a[:-kh, kw:] - a[kh:, :-kw] + a[:-kh, :-kw]
        return s == 0


# ---------------------------------------------------------------- placa
def criar_placa(comps, redes):
    b = pcbnew.BOARD()
    b.SetCopperLayerCount(4)
    b.SetLayerName(pcbnew.In1_Cu, 'GND')
    b.SetLayerName(pcbnew.In2_Cu, 'PWR')
    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)

    s = pcbnew.PCB_SHAPE(b)
    s.SetShape(pcbnew.SHAPE_T_RECT)
    s.SetStart(pt(0, 0))
    s.SetEnd(pt(W, H))
    s.SetLayer(pcbnew.Edge_Cuts)
    s.SetWidth(mm(0.05))
    b.Add(s)
    # origem dos ficheiros de fabrico no canto inferior esquerdo da placa
    b.GetDesignSettings().SetAuxOrigin(pt(0, H))

    netinfo = {}
    for nome in redes:
        n = pcbnew.NETINFO_ITEM(b, nome)
        b.Add(n)
        netinfo[nome] = n
    pino_rede = {(r, p): nome for nome, nos in redes.items() for r, p in nos}

    fps = {}
    for ref, c in sorted(comps.items()):
        lib, nome = c['fp'].split(':')
        pasta = os.path.join(HW, 'lib', 'laset.pretty') if lib == 'laset' else os.path.join(LIBS, lib + '.pretty')
        fp = pcbnew.FootprintLoad(pasta, nome)
        if fp is None:
            sys.exit(f'footprint não encontrado: {c["fp"]} ({ref})')
        fp.SetFPID(pcbnew.LIB_ID(lib, nome))
        fp.SetReference(ref)
        fp.SetValue(c['valor'])
        fp.SetPath(pcbnew.KIID_PATH(c['caminho']))
        if nome.startswith(('R_0603', 'C_0603', 'L_0603', 'LED_0603', 'C_0805', 'SOT-23', 'TestPoint', 'SolderJumper')):
            r = fp.Reference()
            r.SetTextSize(pcbnew.VECTOR2I(mm(0.7), mm(0.7)))
            r.SetTextThickness(mm(0.1))
        fp.SetSheetname(c['folha'].strip('/'))
        fp.SetSheetfile(c['ficheiro'])
        b.Add(fp)
        numeros = [pad.GetNumber() for pad in fp.Pads()]
        for pad in fp.Pads():
            nome_rede = pino_rede.get((ref, pad.GetNumber()))
            # pinos sem ligação: rede 'unconnected-(...)' como no esquema, exceto quando o
            # footprint tem vários pads com o mesmo número (patilhas MP de um conector), em
            # que ficam sem rede para o DRC não pedir uma pista entre eles
            if nome_rede and not (nome_rede.startswith('unconnected-') and numeros.count(pad.GetNumber()) > 1):
                pad.SetNet(netinfo[nome_rede])
        # pads expostos de massa: ligação sólida ao plano, sem alívio térmico
        ep = {p.GetNumber() for p in fp.Pads() if p.GetNetname() == 'GND' and p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD
              and min(pcbnew.ToMM(p.GetSize().x), pcbnew.ToMM(p.GetSize().y)) > 2.0}
        for pad in fp.Pads():
            if pad.GetNumber() in ep:
                pad.SetLocalZoneConnection(pcbnew.ZONE_CONNECTION_FULL)
        fps[ref] = fp
    return b, fps, netinfo


def dominio_de(ref, redes_de):
    ds = {d for d, rs in REDES_ISO.items() for n in redes_de.get(ref, ()) if curto(n) in rs}
    if len(ds) > 1:
        return None
    return ds.pop() if ds else 'logico'


def colocar_ancora(fp, a):
    if a[0] == 'borda':
        _, lado, pos, rot, f = a
        por_borda(fp, lado, pos, rot, f)
    else:
        x, y, rot, f = a
        por_centro(fp, x, y, rot, f)


def dispor(b, fps, comps, redes, anc):
    g = Grelha()
    redes_de = {}
    for nome, nos in redes.items():
        for r, _ in nos:
            redes_de.setdefault(r, set()).add(nome)

    colocados = set()
    for ref, a in anc.items():
        fp = fps[ref]
        colocar_ancora(fp, a)
        g.marcar(caixa(fp), face(fp))
        for x, y, r in furos(fp):
            g.marcar_disco(x, y, r + 0.1, 'FB')
        colocados.add(ref)
    for _, pol in POTENCIA:
        xs, ys = [p[0] for p in pol], [p[1] for p in pol]
        g.marcar((min(xs), min(ys), max(xs), max(ys)), 'F')
    for x0, y0, x1, y1, fcs in RESERVA:
        g.marcar((x0, y0, x1, y1), fcs, folga=0)
    caixas = {r: (caixa(fps[r]), face(fps[r])) for r in anc}
    # furos de uma âncora (pinos de guia do RJ45, furos de fixação) contra as outras, nas duas faces
    for r1 in anc:
        for x, y, rf in furos(fps[r1]):
            for r2 in anc:
                if r2 == r1:
                    continue
                for p in fps[r2].Pads():
                    if p.GetAttribute() != PAD_SMD:
                        continue
                    bb = p.GetBoundingBox()
                    x0, y0 = pcbnew.ToMM(bb.GetX()) - OX, pcbnew.ToMM(bb.GetY()) - OY
                    x1, y1 = pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY
                    dx = max(x0 - x, 0, x - x1)
                    dy = max(y0 - y, 0, y - y1)
                    if (dx * dx + dy * dy) ** 0.5 < rf + 0.3 and r2 not in ('U1',):
                        sys.exit(f'furo de {r1} em ({x:.1f}, {y:.1f}) junto ao pad {p.GetNumber()} de {r2}')
    lst = list(anc)
    for i, r1 in enumerate(lst):
        for r2 in lst[i + 1:]:
            (a, f1), (c, f2) = caixas[r1], caixas[r2]
            if f1 == f2 and a[0] < c[2] and c[0] < a[2] and a[1] < c[3] and c[1] < a[3]:
                sys.exit(f'âncoras sobrepostas: {r1} e {r2}')
            if not (-0.01 <= a[0] and a[2] <= W + 0.01 and -0.01 <= a[1] and a[3] <= H + 0.01):
                sys.exit(f'âncora fora da placa: {r1} {a}')

    pinos_alim = []
    for ref, fp in fps.items():
        if ref[0] == 'U':
            for pad in fp.Pads():
                if pad.GetNetname() in ('+3V3', '+5V') or curto(pad.GetNetname()).startswith(('VISO', 'VCC', 'VDD', 'VCAP')):
                    pinos_alim.append([ref, pad.GetNetname(), pad, 0])

    pos_esq = posicoes_esquema()

    def pinos_do_ci(ref):
        rs = redes_de.get(ref, set())
        cand = [p for p in pinos_alim if p[1] in rs and comps[p[0]]['folha'] == comps[ref]['folha']] or \
               [p for p in pinos_alim if p[1] in rs]
        if not cand:
            return []
        if ref in pos_esq:
            cx_, cy_ = pos_esq[ref]
            ci = min({p[0] for p in cand}, key=lambda u: (pos_esq.get(u, (1e9, 1e9))[0] - cx_) ** 2
                     + (pos_esq.get(u, (1e9, 1e9))[1] - cy_) ** 2)
            cand = [p for p in cand if p[0] == ci]
        return cand

    def alvos(ref):
        """Pinos já colocados a que esta peça liga por redes de sinal: (pino, (x, y), face)."""
        out = []
        for pad in fps[ref].Pads():
            n = pad.GetNetname()
            if not n or n in ALIM or curto(n).startswith(('GND', 'VISO')):
                continue
            for r, p in redes.get(n, ()):
                if r in colocados and r != ref:
                    for q in fps[r].Pads():
                        if q.GetNumber() == p:
                            out.append((pad.GetNumber(), posicao(q), face(fps[r])))
        return out

    pendentes = [r for r in fps if r not in colocados]
    while pendentes:
        def prioridade(r):
            if r.startswith('C') and not alvos(r):
                ps = pinos_do_ci(r)
                if ps and ps[0][0] in colocados:
                    return (-1000, r)
            return (-len(alvos(r)), r)
        pendentes.sort(key=prioridade)
        ref = pendentes.pop(0)
        fp = fps[ref]
        dom = dominio_de(ref, redes_de) or 'logico'
        g.folga = FOLGA_LOGICO if dom == 'logico' else FOLGA
        alv = alvos(ref)
        desacopl = False
        if not alv:
            cand = [p for p in pinos_do_ci(ref) if p[0] in colocados]
            if cand:
                cand.sort(key=lambda p: p[3])
                p = cand[0]
                p[3] += 1
                alv = [(None, posicao(p[2]), face(fps[p[0]]))]
                desacopl = True
            else:
                alv = [(None, (W / 2, BARREIRA[0] / 2), 'F')]
        tx = sum(p[1][0] for p in alv) / len(alv)
        ty = sum(p[1][1] for p in alv) / len(alv)

        melhor = None
        for fc in 'FB':
            for rot in ROTS:
                por(fp, 0, 0, rot, fc)
                x0, y0, x1, y1 = caixa(fp)
                w, h = x1 - x0, y1 - y0
                livre = g.livres(fc, dom, w, h)
                if livre is None or not livre.any():
                    continue
                ys, xs = np.nonzero(livre)
                cxs = xs * RES + g.folga + w / 2
                cys = ys * RES + g.folga + h / 2
                d2 = (cxs - tx) ** 2 + (cys - ty) ** 2
                for i in np.argsort(d2)[:6]:
                    px, py = cxs[i] - (x0 + x1) / 2, cys[i] - (y0 + y1) / 2
                    por(fp, px, py, rot, fc)
                    custo = 0.0
                    for num, (qx, qy), qf in alv:
                        pads = [pd for pd in fp.Pads() if num is None or pd.GetNumber() == num]
                        if pads:
                            custo += min(np.hypot(posicao(pd)[0] - qx, posicao(pd)[1] - qy) for pd in pads)
                        if qf != fc:
                            custo += PEN_VIA * (0.5 if desacopl else 1.0)
                    if melhor is None or custo < melhor[0] - 1e-6:
                        melhor = (custo, px, py, rot, fc)
        if melhor is None:
            sys.exit(f'não há espaço para {ref} no domínio {dom}')
        _, px, py, rot, fc = melhor
        por(fp, px, py, rot, fc)
        g.marcar(caixa(fp), fc)
        colocados.add(ref)
    return g


# ---------------------------------------------------------------- zonas
def poligono(z, pts_):
    o = z.Outline()
    o.NewOutline()
    for x, y in pts_:
        o.Append(mm(OX + x), mm(OY + y))


def ret(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


def zona(b, camada, rede, pts_, prioridade=0, solida=False, afast=0.3):
    z = pcbnew.ZONE(b)
    z.SetLayer(camada)
    z.SetNet(rede)
    z.SetAssignedPriority(prioridade)
    z.SetMinThickness(mm(0.2))
    z.SetLocalClearance(mm(afast))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL if solida else pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.3))
    z.SetThermalReliefSpokeWidth(mm(0.4))
    poligono(z, pts_)
    b.Add(z)
    return z


def area_regra(b, pts_, nome, proibir=True):
    z = pcbnew.ZONE(b)
    z.SetIsRuleArea(True)
    z.SetZoneName(nome)
    ls = pcbnew.LSET()
    for l in (pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu):
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    z.SetDoNotAllowTracks(proibir)
    z.SetDoNotAllowVias(proibir)
    z.SetDoNotAllowZoneFills(proibir)
    z.SetDoNotAllowPads(False)
    z.SetDoNotAllowFootprints(False)
    poligono(z, pts_)
    b.Add(z)


def zonas(b, netinfo):
    m = 0.4
    if LM5177_AREA:
        area_regra(b, ret(*LM5177_AREA), 'lm5177', proibir=False)
    # Faixa de isolamento e intervalos entre domínios isolados
    area_regra(b, ret(0, BARREIRA[0], W, BARREIRA[1]), 'isolamento')
    xs = sorted(ISO.values())
    for (a0, a1), (b0, b1) in zip(xs, xs[1:]):
        area_regra(b, ret(a1, BARREIRA[1], b0, H), 'isolamento')
    area_regra(b, ret(0, BARREIRA[1], xs[0][0], H), 'isolamento')
    area_regra(b, ret(xs[-1][1], BARREIRA[1], W, H), 'isolamento')
    # Lado lógico: GND em In1, 3,3 V em In2 (5 V numa ilha à volta da fonte)
    zona(b, pcbnew.In1_Cu, netinfo['GND'], ret(m, m, W - m, BARREIRA[0]), 0)
    zona(b, pcbnew.In2_Cu, netinfo['+3V3'], ret(m, m, W - m, BARREIRA[0]), 0)
    for pol in ILHAS_5V:
        zona(b, pcbnew.In2_Cu, netinfo['+5V'], pol, 1)
    # Andar de potência em F.Cu
    for rede, pol in POTENCIA:
        zona(b, pcbnew.F_Cu, netinfo[rede], pol, 3, solida=True, afast=0.2)
    # Blindagem do RJ45
    if CHASSIS:
        for camada in (pcbnew.In1_Cu, pcbnew.In2_Cu):
            z = zona(b, camada, netinfo['/Ethernet/CHASSIS'], CHASSIS, 2)
            z.SetLocalClearance(mm(1.5))
    # Lados isolados: massa de cada barramento em In1 e em In2 (referência para F.Cu e B.Cu)
    for d, (x0, x1) in ISO.items():
        for camada in (pcbnew.In1_Cu, pcbnew.In2_Cu):
            zona(b, camada, netinfo[MASSA_ISO[d]], ret(x0, BARREIRA[1], x1, H - m), 0)


ILHAS_5V = []
CHASSIS = None


# ---------------------------------------------------------------- projeto
def projeto():
    def classe(nome, pista, afast, via, furo, prioridade):
        return {'name': nome, 'priority': prioridade, 'tuning_profile': '', 'clearance': afast, 'track_width': pista, 'via_diameter': via, 'via_drill': furo,
                'diff_pair_gap': 0.18, 'diff_pair_via_gap': 0.25, 'diff_pair_width': 0.22,
                'microvia_diameter': 0.3, 'microvia_drill': 0.1, 'bus_width': 12, 'wire_width': 6, 'line_style': 0,
                'pcb_color': 'rgba(0, 0, 0, 0.000)', 'schematic_color': 'rgba(0, 0, 0, 0.000)'}
    padroes = [('VIN', 'HV'), ('/Alimenta*/VIN_*', 'HV'), ('/Alimenta*/SW1', 'HV'), ('/Alimenta*/SW2', 'HV'),
               ('/Alimenta*/LA', 'HV'), ('+5V', 'P5V'), ('/Alimenta*/SW3', 'P5V'),
               ('/Ethernet/T*', 'ETH'), ('/Ethernet/R?', 'ETH'), ('/Ethernet/RX?', 'ETH'),
               ('/CAN FD/CAN*', 'BUS'), ('/RS485*/RS485_*', 'BUS'),
               ('/Alimenta*/HO?', 'GATE'), ('/Alimenta*/LO?', 'GATE'), ('/Alimenta*/HB?', 'GATE'),
               # redes de plano: o Freerouting ignora-as (-inc PLANO); ligam por vias (planos.py)
               ('GND', 'PLANO'), ('+3V3', 'PLANO'), ('/CAN FD/GND_CAN?', 'PLANO'),
               ('/RS485*/GND_485', 'PLANO'), ('/PWM isolado/GND_PWM', 'PLANO'),
               # RMII e relógio de 50 MHz: só nas faces (In2 é misto, ver ses.py)
               ('ETH_*', 'RMII'), ('/Ethernet/REF_CLK_PHY', 'RMII')]
    d = json.load(open(PRO)) if os.path.exists(PRO) else {}
    d.setdefault('meta', {'filename': 'laset_gateway.kicad_pro', 'version': 1})
    d.setdefault('board', {})['design_settings'] = {
        'meta': {'version': 2},
        'rules': {'min_clearance': 0.15, 'min_track_width': 0.15, 'min_via_diameter': 0.45,
                  'min_via_annular_width': 0.1, 'min_through_hole_diameter': 0.2, 'min_hole_to_hole': 0.25,
                  'min_hole_clearance': 0.25, 'min_copper_edge_clearance': 0.4, 'min_connection': 0.0,
                  'min_silk_clearance': 0.0, 'min_text_height': 0.6, 'min_text_thickness': 0.08}}
    # formato do KiCad 10 (versão 5): cada classe tem prioridade; a Default fica em último
    d['net_settings'] = {
        'meta': {'version': 5},
        'classes': [classe('Default', 0.15, 0.15, 0.45, 0.25, 2147483647), classe('HV', 0.8, 0.5, 0.6, 0.3, 0),
                    classe('P5V', 0.6, 0.2, 0.6, 0.3, 1), classe('ETH', 0.22, 0.15, 0.45, 0.25, 2),
                    classe('BUS', 0.3, 0.2, 0.45, 0.25, 3), classe('GATE', 0.4, 0.15, 0.45, 0.25, 4),
                    classe('PLANO', 0.3, 0.15, 0.5, 0.25, 5), classe('RMII', 0.2, 0.15, 0.45, 0.25, 6)],
        'net_colors': None, 'netclass_assignments': None,
        'netclass_patterns': [{'pattern': p, 'netclass': c} for p, c in padroes]}
    json.dump(d, open(PRO, 'w'), indent=2, ensure_ascii=False)
    with open(os.path.join(HW, 'laset_gateway.kicad_dru'), 'w') as fh:
        fh.write(DRU)


# Regras próprias. A classe HV pede 0,5 mm (IPC-2221B B2, 60 V, cobre exterior com
# máscara), mas os pinos do LM5177 (passo de 0,5 mm) e dos MOSFET não o permitem: dentro
# desses footprints vale o afastamento do fabricante. O mesmo nos passivos pequenos ligados
# aos pinos do LM5177: sob máscara de solda, 0,13 mm chegam até 100 V (IPC-2221B, B4).
DRU = '''(version 1)

(rule "HV dentro dos componentes de potência"
  (constraint clearance (min 0.15mm))
  (condition "A.NetClass == 'HV' && (A.intersectsCourtyard('U1') || A.intersectsCourtyard('Q1') || A.intersectsCourtyard('Q2') || A.intersectsCourtyard('Q3') || A.intersectsCourtyard('Q4') || A.intersectsCourtyard('D1') || A.intersectsCourtyard('D2') || A.intersectsCourtyard('F1') || A.intersectsCourtyard('J1') || A.intersectsCourtyard('C8') || A.intersectsCourtyard('C10') || A.intersectsCourtyard('C107') || A.intersectsCourtyard('C108') || A.intersectsCourtyard('C9') || A.intersectsCourtyard('R11') || A.intersectsCourtyard('R12') || A.intersectsCourtyard('R1') || A.intersectsCourtyard('R10') || A.intersectsCourtyard('L1'))"))

(rule "HV junto ao LM5177"
  (constraint clearance (min 0.15mm))
  (condition "A.NetClass == 'HV' && A.insideArea('lm5177')"))

# Pinos de passo 0,5 mm do LM5177: à saída dos pinos (dentro do courtyard do U1) vale o
# afastamento mínimo da placa, também para as pistas de porta (classe GATE, 0,2 mm fora)
(rule "Saída dos pinos do LM5177"
  (constraint clearance (min 0.15mm))
  (condition "A.intersectsCourtyard('U1') && B.intersectsCourtyard('U1')"))

(rule "Faixa de isolamento"
  (constraint clearance (min 0.2mm))
  (condition "A.insideArea('isolamento')"))

# Vias fora dos pads SMD (de qualquer rede): uma via aberta num pad puxa a solda.
# Os pads térmicos (MOSFET, pads expostos) ficam de fora: as vias lá são de propósito.
(rule "Via fora dos pads SMD"
  (constraint physical_clearance (min 0.05mm))
  (condition "A.Type == 'Via' && B.Type == 'Pad' && B.Pad_Type == 'SMD' && !(B.Size_X > 1.6mm && B.Size_Y > 1.6mm)"))
'''


def textos(b, x, y, f='F'):
    for i, (t, h) in enumerate((('LASET gateway', 1.0), ('v2.0  2026', 0.8))):
        s = pcbnew.PCB_TEXT(b)
        s.SetText(t)
        s.SetLayer(pcbnew.F_SilkS if f == 'F' else pcbnew.B_SilkS)
        s.SetTextSize(pcbnew.VECTOR2I(mm(h), mm(h)))
        s.SetTextThickness(mm(0.15 * h))
        if f == 'B':
            s.SetMirrored(True)
        s.SetPosition(pt(x, y + 1.6 * i))
        b.Add(s)


def main():
    import disposicao as D
    comps, redes = netlist()
    b, fps, netinfo = criar_placa(comps, redes)
    anc = ancoras()
    D.configurar(sys.modules[__name__], anc, fps)
    g = dispor(b, fps, comps, redes, anc)
    if D.TEXTO:
        textos(b, *D.TEXTO)
    zonas(b, netinfo)
    pcbnew.SaveBoard(PCB, b)
    projeto()
    # Encher as zonas noutro processo: no KiCad 10 o LoadBoard neste processo reaproveitava o
    # projeto que o primeiro SaveBoard deixou em memória (só com a classe Default) e o SaveBoard
    # seguinte apagava as classes e os padrões que o projeto() acabou de escrever.
    subprocess.run([sys.executable, os.path.abspath(__file__), '--encher'], check=True)
    nb = sum(1 for f in b.GetFootprints() if f.IsFlipped())
    print(f'ok: {W:.1f} x {H:.1f} mm, {len(fps)} footprints ({nb} em B.Cu), {len(redes)} redes -> {os.path.relpath(PCB)}')


def encher():
    b = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(PCB, b)


if __name__ == '__main__':
    if sys.argv[1:] == ['--encher']:
        encher()
    else:
        main()
