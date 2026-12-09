"""Gerador de esquemas KiCad para o projeto LASET.

Cada folha é descrita em Python: componentes, posição e a rede de cada pino.
As ligações são feitas por etiquetas (labels) e símbolos de alimentação, o que
mantém o esquema legível sem desenhar fios longos.
"""
import copy
import os
import re
import uuid

from kiutils.items.common import Effects, Font, Justify, PageSettings, Position, Property, TitleBlock
from kiutils.items.schitems import (Connection, GlobalLabel, HierarchicalSheet, HierarchicalSheetInstance,
                                    HierarchicalSheetProjectInstance, HierarchicalSheetProjectPath, LocalLabel,
                                    Junction, NoConnect, SchematicSymbol, SymbolProjectInstance, SymbolProjectPath, Text)
from kiutils.schematic import Schematic
from kiutils.symbol import SymbolLib

# Biblioteca de símbolos do KiCad 10 (no Windows: C:\Program Files\KiCad\10.0\share\kicad\symbols)
KICAD_LIBS = os.environ.get('KICAD10_SYMBOL_DIR', '/usr/share/kicad/symbols')
AQUI = os.path.dirname(os.path.abspath(__file__))
LIB_PROJETO = os.path.join(AQUI, '..', 'lib', 'laset.kicad_sym')

# Redes desenhadas com símbolo de alimentação; as restantes usam etiquetas.
REDES_ALIMENTACAO = {'GND': 'GND', '+5V': '+5V', '+3V3': '+3V3'}
STUB = 2.54
# Formato do KiCad 7 (instâncias guardadas em cada folha); o gerar.py passa-o depois
# para o formato do KiCad 10 com o kicad-cli.
VERSAO = '20230121'
# Grelha de ligação do KiCad (50 mil): os pinos das bibliotecas estão nela, por isso basta pôr
# a origem de cada símbolo na grelha para o ERC não acusar pontas fora da grelha.
GRELHA = 1.27


def _g(v):
    return round(round(v / GRELHA) * GRELHA, 4)

_libs = {}


def _lib(nick):
    if nick not in _libs:
        path = LIB_PROJETO if nick == 'laset' else os.path.join(KICAD_LIBS, nick + '.kicad_sym')
        _libs[nick] = {s.entryName: s for s in SymbolLib.from_file(path).symbols}
    return _libs[nick]


def simbolo(lib_id):
    """Devolve o símbolo da biblioteca já 'achatado' (sem extends)."""
    nick, name = lib_id.split(':')
    lib = _lib(nick)
    s = lib[name]
    if s.extends:
        base = copy.deepcopy(lib[s.extends])
        base.entryName = name
        for u in base.units:
            u.entryName = name
        props = {p.key: p for p in s.properties}
        for p in base.properties:
            if p.key in props:
                p.value = props[p.key].value
        base.extends = None
    else:
        base = copy.deepcopy(s)
    base.libraryNickname = nick
    return base


def pinos(sym):
    out = []
    for u in sym.units:
        if u.unitId in (0, 1, None):
            out.extend(u.pins)
    return out


def _caixa(sym):
    """Retângulo do corpo do símbolo (coordenadas da biblioteca, y para cima), ou None."""
    caixas = []
    for u in sym.units:
        for g in u.graphicItems:
            if type(g).__name__ == 'SyRect':
                caixas.append((min(g.start.X, g.end.X), min(g.start.Y, g.end.Y),
                               max(g.start.X, g.end.X), max(g.start.Y, g.end.Y)))
    if not caixas:
        return None
    return (min(c[0] for c in caixas), min(c[1] for c in caixas),
            max(c[2] for c in caixas), max(c[3] for c in caixas))


def _campos(sym, rot=0):
    """Posição (dx, dy no esquema) e alinhamento da referência e do valor.

    Usa as posições que a biblioteca dá a cada símbolo (fora do corpo, como o KiCad faz ao
    colocar um símbolo à mão). Se a biblioteca as puser dentro do corpo (símbolos próprios),
    a referência passa para cima do corpo e o valor para baixo, para não taparem os pinos.
    """
    base = {p.key: p for p in sym.properties}
    cx = _caixa(sym)
    ps = pinos(sym)
    out = []
    for chave, lado in (('Reference', 1), ('Value', -1)):
        p = base.get(chave)
        if p is None or rot:
            out.append((0, -3 * lado, None))
            continue
        px, py = p.position.X, p.position.Y
        j = p.effects.justify.horizontally if p.effects and p.effects.justify else None
        if int(p.position.angle or 0) % 180 == 90:
            # texto vertical na biblioteca (resistências, ferrites): fica horizontal, encostado
            # ao lado do corpo onde a biblioteca o põe
            j = 'left' if px > 0 else 'right' if px < 0 else None
        if lado < 0 and out and out[0][2] in ('left', 'right') and cx and cx[0] < px < cx[2] and cx[1] < py < cx[3]:
            # valor dentro do corpo e referência ao lado (resistências verticais): valor por baixo
            # da referência, do mesmo lado, para não cair nas etiquetas dos pinos
            rx, ry, rj = out[0]
            out[0] = (rx, round(ry - 1.27, 4), rj)
            out.append((rx, round(ry + 1.27, 4), rj))
            continue
        if cx and cx[0] < px < cx[2] and cx[1] < py < cx[3]:
            # dentro do corpo: por cima (referência) ou por baixo (valor), para lá dos pinos
            extremo = [q.position.Y for q in ps if cx[0] <= q.position.X <= cx[2]]
            if lado > 0:
                topo = max([cx[3]] + [e + 7.62 for e in extremo if e > cx[3]])
                px, py, j = 0, topo + 1.27, None
            else:
                fundo = min([cx[1]] + [e - 7.62 for e in extremo if e < cx[1]])
                px, py, j = 0, fundo - 2.54, None
        out.append((round(px, 4), round(-py, 4), j))
    if cx:
        # texto por cima/por baixo do corpo, entre os pinos desse lado: se cair em cima de um
        # pino, encosta-o ao canto do corpo do lado oposto
        for i, (fx, fy, fj) in enumerate(out):
            ly = -fy
            lado_p = [q for q in ps if (ly > cx[3] and q.position.Y > cx[3] and ly < q.position.Y + 1.3)
                      or (ly < cx[1] and q.position.Y < cx[1] and ly > q.position.Y - 1.3)]
            if not lado_p:
                continue
            txt = 1.0 * (6 if i == 0 else 14)
            def bate(x0, x1):
                return any(x0 - 1.5 < q.position.X < x1 + 1.5 for q in lado_p)
            span = {'left': (fx, fx + txt), 'right': (fx - txt, fx)}.get(fj, (fx - txt / 2, fx + txt / 2))
            if not bate(*span):
                continue
            for nx, nj, sp in ((cx[2], 'right', (cx[2] - txt, cx[2])), (cx[0], 'left', (cx[0], cx[0] + txt)),
                               (cx[2] + 0.5, 'left', (cx[2] + 0.5, cx[2] + 0.5 + txt)),
                               (cx[0] - 0.5, 'right', (cx[0] - 0.5 - txt, cx[0] - 0.5))):
                if not bate(*sp):
                    out[i] = (round(nx, 4), fy, nj)
                    break
    (rx, ry, rj), (vx, vy, vj) = out
    if abs(rx - vx) < 1 and rj == vj and abs(ry - vy) < 2.54:
        # referência e valor quase em cima um do outro (pontos de teste): afasta a referência
        out[0] = (rx, round(vy - 2.54 if ry <= vy else vy + 2.54, 4), rj)
    return out


# UUIDs determinísticos: a mesma folha gerada duas vezes fica igual. O PCB liga cada
# footprint ao símbolo pelo caminho folha/símbolo; com UUIDs aleatórios essa ligação
# partia-se em cada regeneração.
_NS = uuid.UUID('5d0f7c2e-6b1a-4c55-9a43-1a5e7b0c2d11')
_ctx = {'nome': 'raiz', 'n': 0}


def _contexto(nome):
    _ctx['nome'] = nome
    _ctx['n'] = 0


def _u(chave=None):
    if chave is None:
        _ctx['n'] += 1
        chave = '%s:%d' % (_ctx['nome'], _ctx['n'])
    return str(uuid.uuid5(_NS, chave))


def _fx(size=1.27, hide=False, just=None):
    e = Effects(font=Font(height=size, width=size), hide=hide)
    if just:
        e.justify = Justify(horizontally=just)
    return e


class Folha:
    def __init__(self, titulo, ficheiro, notas=()):
        self.titulo = titulo
        self.ficheiro = ficheiro
        _contexto(ficheiro)
        self.sch = Schematic.create_new()
        self.sch.version = VERSAO
        self.sch.generator = 'eeschema'
        self.sch.uuid = _u('sch:' + ficheiro)
        self.sch.paper = PageSettings(paperSize='A3')
        self.sch.titleBlock = TitleBlock(title=titulo, company='LASET 2026/2027', comments={1: 'Francisco Liquito, Pedro Ribeiro', 2: 'Gerado por hardware/gerador'})
        self.libs = {}
        self.refs = []
        self.ligacoes = []  # (ref, pino, rede pretendida): verificar.py compara com a netlist
        self.npwr = 0
        y = 20
        for n in notas:
            self.texto(n, 20, y)
            y += 5

    def texto(self, t, x, y, size=1.5):
        self.sch.texts.append(Text(text=t, position=Position(x, y, 0), effects=_fx(size, just='left'), uuid=_u()))

    def _add_lib(self, sym):
        key = sym.libId
        if key not in self.libs:
            self.libs[key] = sym
            self.sch.libSymbols.append(sym)

    def _instancia(self, sym, ref, valor, x, y, footprint='', rot=0, extra=None):
        self._add_lib(sym)
        s = SchematicSymbol()
        s.libraryNickname = sym.libraryNickname
        s.entryName = sym.entryName
        s.position = Position(x, y, rot)
        s.unit = 1
        # Furos de fixação, pontos de teste e pontes de solda (JP, só cobre) não se compram: fora
        # da lista de material, como nos footprints da biblioteca (senão o DRC acusa a diferença)
        s.inBom = not ref.startswith(('#', 'TP', 'JP')) and not re.match(r'H\d', ref)
        s.onBoard = not ref.startswith('#')
        s.uuid = _u('sym:%s:%s' % (self.ficheiro, ref))
        base = {p.key: p.value for p in sym.properties}
        fp = footprint or base.get('Footprint', '')
        hide_ref = ref.startswith('#')
        (rx, ry, rj), (vx, vy, vj) = _campos(sym, rot)
        s.properties = [
            Property(key='Reference', value=ref, id=0, position=Position(x + rx, y + ry, 0), effects=_fx(hide=hide_ref, just=rj)),
            Property(key='Value', value=valor, id=1, position=Position(x + vx, y + vy, 0), effects=_fx(just=vj)),
            Property(key='Footprint', value=fp, id=2, position=Position(x, y, 0), effects=_fx(hide=True)),
            Property(key='Datasheet', value=base.get('Datasheet', ''), id=3, position=Position(x, y, 0), effects=_fx(hide=True)),
        ]
        for i, (k, v) in enumerate((extra or {}).items()):
            s.properties.append(Property(key=k, value=v, id=4 + i, position=Position(x, y, 0), effects=_fx(hide=True)))
        s.pins = {p.number: _u('pin:%s:%s:%s' % (self.ficheiro, ref, p.number)) for p in pinos(sym)}
        self.sch.schematicSymbols.append(s)
        self.refs.append((ref, s))
        return s

    def _pwr(self, rede, x, y, d):
        """Símbolo de alimentação na ponta do stub, orientado no sentido d."""
        self.npwr += 1
        sym = simbolo('power:' + REDES_ALIMENTACAO[rede])
        if rede == 'GND':
            rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
        else:
            rot = {(0, -1): 0, (0, 1): 180, (1, 0): 270, (-1, 0): 90}[d]
        self._instancia(sym, '#PWR%03d' % self.npwr, rede, x, y, rot=rot)

    def flag(self, rede, x, y):
        """PWR_FLAG: indica ao ERC que a rede é alimentada (ex.: saída de um conversor)."""
        x, y = _g(x), _g(y)
        self.npwr += 1
        sym = simbolo('power:PWR_FLAG')
        self._instancia(sym, '#FLG%03d' % self.npwr, 'PWR_FLAG', x, y)
        self._ligar(rede, x, y, (0, 1))

    def _ligar(self, rede, x, y, d):
        ex, ey = round(x + d[0] * STUB, 4), round(y + d[1] * STUB, 4)
        self.sch.graphicalItems.append(Connection(type='wire', points=[Position(x, y), Position(ex, ey)], uuid=_u()))
        if rede in REDES_ALIMENTACAO:
            self._pwr(rede, ex, ey, d)
            return
        ang = {(1, 0): 0, (-1, 0): 180, (0, -1): 90, (0, 1): 270}[d]
        just = 'right' if ang in (180, 270) else 'left'
        if rede.startswith('/'):
            # rede local à folha
            self.sch.labels.append(LocalLabel(text=rede[1:], position=Position(ex, ey, ang), effects=_fx(just=just), uuid=_u()))
        else:
            self.sch.globalLabels.append(GlobalLabel(text=rede, shape='bidirectional', position=Position(ex, ey, ang), effects=_fx(just=just), uuid=_u()))

    def comp(self, ref, lib_id, valor, x, y, ligacoes, footprint='', nc=(), extra=None, nc_resto=False):
        """Coloca um componente. ligacoes: {numero_ou_nome_do_pino: rede}.

        Redes começadas por '/' são locais à folha; as outras são globais
        (ligam entre folhas). GND, +5V e +3V3 usam símbolos de alimentação.
        nc_resto=True marca como não ligados todos os pinos não listados
        (usado no microcontrolador, onde a maioria dos GPIO fica livre).
        """
        x, y = _g(x), _g(y)
        sym = simbolo(lib_id)
        self._instancia(sym, ref, valor, x, y, footprint, extra=extra)
        ps = pinos(sym)
        por_nome = {}
        for p in ps:
            por_nome.setdefault(p.name, []).append(p)
        feitos = set()
        pedidos = []
        for chave, rede in ligacoes.items():
            alvo = [p for p in ps if p.number == str(chave)] or por_nome.get(str(chave), [])
            if not alvo:
                raise KeyError(f'{ref}: pino {chave} não existe em {lib_id}')
            for p in alvo:
                pedidos.append((p, rede))
                self.ligacoes.append((ref, p.number, rede))
                feitos.add(p.number)
        self._desenhar(pedidos, ps, x, y)
        for p in ps:
            if p.number in feitos:
                continue
            if nc_resto or p.electricalType == 'no_connect' or p.number in [str(n) for n in nc] or p.name in nc:
                px, py = round(x + p.position.X, 4), round(y - p.position.Y, 4)
                self.sch.noConnects.append(NoConnect(position=Position(px, py), uuid=_u()))
            else:
                raise ValueError(f'{ref}: pino {p.number} ({p.name}) sem ligação')

    @staticmethod
    def _ponta(p, x, y):
        px, py = round(x + p.position.X, 4), round(y - p.position.Y, 4)
        a = int(p.position.angle or 0) % 360
        return px, py, {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[a]

    def _pino(self, p, x, y, rede):
        px, py, d = self._ponta(p, x, y)
        self._ligar(rede, px, py, d)

    def _desenhar(self, pedidos, ps, x, y):
        """Liga os pinos pedidos. Pinos vizinhos no mesmo lado e na mesma alimentação ficam
        juntos por um fio com um só símbolo (em vez de um símbolo encavalitado por pino); um
        pino de alimentação sozinho num lado do símbolo leva uma etiqueta horizontal."""
        ligados = {}
        for p, rede in pedidos:
            ligados[(self._ponta(p, x, y))] = rede
        # pontas de todos os pinos com ligação, por lado (direção) e linha
        feitos = set()
        for p, rede in pedidos:
            px, py, d = self._ponta(p, x, y)
            if (px, py, d) in feitos:
                continue
            if rede not in REDES_ALIMENTACAO:
                self._ligar(rede, px, py, d)
                feitos.add((px, py, d))
                continue
            # pinos do mesmo lado: mesma direção e mesma coordenada perpendicular
            ao_longo = 1 if d[0] else 0  # horizontal -> varia y; vertical -> varia x
            fixo = px if d[0] else py
            lado = sorted((k for k in ligados if k[2] == d and (k[0] if d[0] else k[1]) == fixo),
                          key=lambda k: k[ao_longo])
            # sequência contígua de pinos desta rede (sem outro pino ligado pelo meio)
            i = lado.index((px, py, d))
            a = b = i
            while a > 0 and ligados[lado[a - 1]] == rede:
                a -= 1
            while b < len(lado) - 1 and ligados[lado[b + 1]] == rede:
                b += 1
            grupo = lado[a:b + 1]
            if len(grupo) == 1:
                if d[0]:
                    # lado esquerdo/direito: etiqueta horizontal com o nome da alimentação
                    ex = round(px + d[0] * STUB, 4)
                    self.sch.graphicalItems.append(Connection(type='wire', points=[Position(px, py), Position(ex, py)], uuid=_u()))
                    ang = 0 if d[0] > 0 else 180
                    self.sch.globalLabels.append(GlobalLabel(text=rede, shape='passive', position=Position(ex, py, ang),
                                                             effects=_fx(just='left' if ang == 0 else 'right'), uuid=_u()))
                elif any(ligados[k] != rede and 0 < abs(k[0] - px) <= 5.08 for k in lado):
                    # outro sinal no pino ao lado: o símbolo taparia a etiqueta vizinha; etiqueta vertical
                    ey = round(py + d[1] * STUB, 4)
                    self.sch.graphicalItems.append(Connection(type='wire', points=[Position(px, py), Position(px, ey)], uuid=_u()))
                    ang = 90 if d[1] < 0 else 270
                    self.sch.globalLabels.append(GlobalLabel(text=rede, shape='passive', position=Position(px, ey, ang),
                                                             effects=_fx(just='left' if ang == 90 else 'right'), uuid=_u()))
                else:
                    self._ligar(rede, px, py, d)
                feitos.add((px, py, d))
                continue
            pontas = []
            for gx, gy, _ in grupo:
                ex, ey = round(gx + d[0] * STUB, 4), round(gy + d[1] * STUB, 4)
                self.sch.graphicalItems.append(Connection(type='wire', points=[Position(gx, gy), Position(ex, ey)], uuid=_u()))
                pontas.append((ex, ey))
                feitos.add((gx, gy, d))
            for (ax, ay), (bx, by) in zip(pontas, pontas[1:]):
                self.sch.graphicalItems.append(Connection(type='wire', points=[Position(ax, ay), Position(bx, by)], uuid=_u()))
            for jx, jy in pontas[1:-1]:
                self.sch.junctions.append(Junction(position=Position(jx, jy), uuid=_u()))
            # um só símbolo, na ponta do meio, para fora do componente
            mx, my = pontas[len(pontas) // 2]
            if d[0]:
                # lado esquerdo/direito: etiqueta horizontal, para não tapar os pinos vizinhos
                ex = round(mx + d[0] * STUB, 4)
                self.sch.graphicalItems.append(Connection(type='wire', points=[Position(mx, my), Position(ex, my)], uuid=_u()))
                ang = 0 if d[0] > 0 else 180
                self.sch.globalLabels.append(GlobalLabel(text=rede, shape='passive', position=Position(ex, my, ang),
                                                         effects=_fx(just='left' if ang == 0 else 'right'), uuid=_u()))
                if len(pontas) == 2:
                    self.sch.junctions.append(Junction(position=Position(mx, my), uuid=_u()))
            else:
                self._pwr(rede, mx, my, d)

    def guardar(self, pasta):
        self.sch.filePath = os.path.join(pasta, self.ficheiro)
        self.sch.to_file()


def raiz(pasta, nome, folhas, titulo):
    """Cria o esquema raiz com uma caixa de folha por cada sub-folha."""
    _contexto(nome)
    r = Schematic.create_new()
    r.version = VERSAO
    r.generator = 'eeschema'
    r.uuid = _u('sch:' + nome)
    r.paper = PageSettings(paperSize='A3')
    r.titleBlock = TitleBlock(title=titulo, company='LASET 2026/2027', comments={1: 'Francisco Liquito, Pedro Ribeiro'})
    r.sheetInstances.append(HierarchicalSheetInstance(instancePath='/', page='1'))
    for i, f in enumerate(folhas):
        x = 30 + (i % 4) * 90
        y = 40 + (i // 4) * 60
        hs = HierarchicalSheet(position=Position(x, y), width=70, height=40, uuid=_u('folha:' + f.ficheiro))
        hs.sheetName = Property(key='Sheet name', value=f.titulo, id=0, position=Position(x, y - 0.7, 0), effects=_fx(just='left'))
        hs.fileName = Property(key='Sheet file', value=f.ficheiro, id=1, position=Position(x, y + 40.7, 0), effects=_fx(just='left'))
        r.sheets.append(hs)
        hs.instances = [HierarchicalSheetProjectInstance(name=nome, paths=[
            HierarchicalSheetProjectPath(sheetInstancePath='/' + r.uuid, page=str(i + 2))])]
        for ref, s in f.refs:
            s.instances = [SymbolProjectInstance(name=nome, paths=[
                SymbolProjectPath(sheetInstancePath='/%s/%s' % (r.uuid, hs.uuid), reference=ref, unit=1)])]
        f.guardar(pasta)
    r.filePath = os.path.join(pasta, nome + '.kicad_sch')
    r.to_file()
    pro = os.path.join(pasta, nome + '.kicad_pro')
    if not os.path.exists(pro):
        with open(pro, 'w') as fh:
            fh.write('{\n  "meta": {"filename": "%s.kicad_pro", "version": 1}\n}\n' % nome)
    with open(os.path.join(pasta, 'sym-lib-table'), 'w') as fh:
        fh.write('(sym_lib_table\n  (lib (name "laset")(type "KiCad")(uri "${KIPRJMOD}/lib/laset.kicad_sym")(options "")(descr "Símbolos do projeto LASET"))\n)\n')
    with open(os.path.join(pasta, 'fp-lib-table'), 'w') as fh:
        fh.write('(fp_lib_table\n  (lib (name "laset")(type "KiCad")(uri "${KIPRJMOD}/lib/laset.pretty")(options "")(descr "Footprints do projeto LASET"))\n)\n')
