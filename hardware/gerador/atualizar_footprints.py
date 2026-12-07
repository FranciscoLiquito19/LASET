"""Atualiza a placa a partir do esquema e das bibliotecas do KiCad 10, sem mexer no cobre.

Uso (KiCad 10):  python3 -I atualizar_footprints.py [placa.kicad_pcb]

Faz o mesmo que, no KiCad, "Ferramentas > Atualizar footprints a partir da biblioteca" e
"Atualizar PCB a partir do esquema", mas só aceita uma troca se os pads ficarem exatamente
onde estavam (posição, forma, tamanho, furo e camadas, ao nanómetro). Assim as pistas, as
vias e os planos continuam ligados. Os footprints com pads diferentes ficam como estavam
e são listados no fim.

  - footprint: troca pela cópia da biblioteca (desenho, courtyard, modelo 3D, campos da
    biblioteca); mantém posição, face, rotação, bloqueio, atributos, texto e posição da
    referência e do valor, e os ajustes de cada pad (ligação às zonas, folgas);
  - nome do footprint: o do esquema (ex.: o WSON-8 do TPS62162 mudou de nome no KiCad 10);
  - campos: Datasheet e Description iguais aos do esquema;
  - redes 'unconnected-(...)': dadas aos pinos sem ligação, exceto quando o footprint tem
    vários pads com o mesmo número (patilhas MP), em que ficam sem rede para o DRC não
    pedir uma pista entre eles.
Depois volta a encher as zonas e grava no formato do KiCad 10.
"""
import os
import re
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew, retirar  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)

AQUI = os.path.dirname(os.path.abspath(__file__))
HW = os.path.normpath(os.path.join(AQUI, '..'))
LIBS = os.environ.get('KICAD10_FOOTPRINT_DIR', '/usr/share/kicad/footprints')
CLI = os.environ.get('KICAD_CLI', 'kicad-cli')


def netlist(sch):
    with tempfile.TemporaryDirectory() as d:
        n = os.path.join(d, 'n.net')
        subprocess.run([CLI, 'sch', 'export', 'netlist', '--format', 'kicadsexpr', '-o', n, sch],
                       check=True, capture_output=True)
        t = open(n, encoding='utf-8').read()
    comps = {}
    for m in re.finditer(r'\(comp\s+\(ref\s+"([^"]+)"\)(.*?)\(sheetpath', t, re.S):
        b = m.group(2)
        campos = {}
        for f in re.finditer(r'\(field\s+\(name\s+"([^"]+)"\)\s*(?:"((?:[^"\\]|\\.)*)")?\s*\)', b):
            campos[f.group(1)] = (f.group(2) or '').replace('\\"', '"')
        fp = re.search(r'\(footprint\s+"([^"]*)"\)', b)
        comps[m.group(1)] = {'fp': fp.group(1) if fp else '', 'campos': campos}
    rede = {}
    for b in re.split(r'\(net\s+\(code', t)[1:]:
        nome = re.search(r'\(name\s+"([^"]*)"\)', b).group(1)
        for r, p in re.findall(r'\(node\s+\(ref\s+"([^"]+)"\)\s+\(pin\s+"([^"]+)"\)', b):
            rede[(r, p)] = nome
    return comps, rede


def carregar(lib_id):
    nick, nome = lib_id.split(':', 1)
    pasta = os.path.join(HW, 'lib', 'laset.pretty') if nick == 'laset' else os.path.join(LIBS, nick + '.pretty')
    fp = pcbnew.FootprintLoad(pasta, nome)
    if fp is None:
        return None
    fp.SetFPID(pcbnew.LIB_ID(nick, nome))
    return fp


def camadas(p):
    """Camadas do pad que existem na placa ('*.Cu' e 'F.Cu B.Cu In1.Cu In2.Cu' são o mesmo)."""
    b = p.GetBoard()
    return tuple(int(c) for c in p.GetLayerSet().Seq() if b.IsLayerEnabled(c))


def assinatura(fp):
    """Pads de cobre em coordenadas absolutas: o que tem de ficar igual para o cobre continuar ligado."""
    out = []
    for p in fp.Pads():
        if not p.IsOnCopperLayer():
            continue  # pads só de pasta ou de máscara: podem mudar (ex.: aberturas do stencil)
        caixa = p.GetBoundingBox()
        out.append((p.GetNumber(), p.GetPosition().x, p.GetPosition().y,
                    caixa.GetX(), caixa.GetY(), caixa.GetRight(), caixa.GetBottom(),
                    round(p.GetOrientation().AsDegrees() % 360, 3), p.GetAttribute(), camadas(p),
                    p.GetDrillSize().x, p.GetDrillSize().y))
    return sorted(out)


def _copiar_campo(de, para):
    para.SetText(de.GetText())
    para.SetLayer(de.GetLayer())
    para.SetVisible(de.IsVisible())
    para.SetTextSize(de.GetTextSize())
    para.SetTextThickness(de.GetTextThickness())
    para.SetItalic(de.IsItalic())
    para.SetBold(de.IsBold())
    para.SetHorizJustify(de.GetHorizJustify())
    para.SetVertJustify(de.GetVertJustify())
    para.SetMirrored(de.IsMirrored())
    para.SetKeepUpright(de.IsKeepUpright())
    para.SetTextAngle(de.GetTextAngle())
    para.SetPosition(de.GetPosition())


def _passar(de, para, *nomes):
    """Copia ajustes opcionais (std::optional: None quando não estão definidos)."""
    for n in nomes:
        v = getattr(de, 'Get' + n)()
        if v is not None:
            getattr(para, 'Set' + n)(v)


def trocar(b, velho, lib_id):
    novo = carregar(lib_id)
    if novo is None:
        return None, 'não está na biblioteca'
    b.Add(novo)
    if velho.IsFlipped():
        novo.Flip(novo.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    novo.SetOrientation(velho.GetOrientation())
    novo.SetPosition(velho.GetPosition())
    if assinatura(novo) != assinatura(velho):
        retirar(b, novo)
        return None, 'pads diferentes'
    novo.SetPath(velho.GetPath())
    novo.SetSheetname(velho.GetSheetname())
    novo.SetSheetfile(velho.GetSheetfile())
    novo.SetAttributes(velho.GetAttributes())
    novo.SetLocked(velho.IsLocked())
    _passar(velho, novo, 'LocalClearance', 'LocalSolderMaskMargin', 'LocalSolderPasteMargin',
            'LocalSolderPasteMarginRatio', 'LocalZoneConnection')
    _copiar_campo(velho.Reference(), novo.Reference())
    _copiar_campo(velho.Value(), novo.Value())
    for f in velho.GetFields():
        if f.IsReference() or f.IsValue() or f.GetName() in ('Footprint', 'Datasheet', 'Description'):
            continue
        if not novo.HasField(f.GetName()):
            nf = pcbnew.PCB_FIELD(novo, novo.GetNextFieldOrdinal(), f.GetName())
            novo.Add(nf)
        _copiar_campo(f, novo.GetField(f.GetName()))
    # rede e ajustes de cada pad, pelo número e pela posição
    restantes = list(velho.Pads())
    for p in novo.Pads():
        q = min((q for q in restantes if q.GetNumber() == p.GetNumber()),
                key=lambda q: (q.GetPosition() - p.GetPosition()).EuclideanNorm())
        restantes.remove(q)
        p.SetNet(q.GetNet())
        _passar(q, p, 'LocalZoneConnection', 'LocalClearance', 'LocalSolderMaskMargin', 'LocalSolderPasteMargin',
                'LocalSolderPasteMarginRatio', 'LocalThermalSpokeWidthOverride', 'LocalThermalGapOverride')
    retirar(b, velho)
    return novo, None


def main():
    placa = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else os.path.join(HW, 'laset_gateway.kicad_pcb'))
    sch = os.path.join(os.path.dirname(placa), 'laset_gateway.kicad_sch')
    comps, rede = netlist(sch)
    b = pcbnew.LoadBoard(placa)
    redes = {n.GetNetname(): n for n in b.GetNetInfo().NetsByName().values()}
    trocados, iguais, falhas = 0, 0, []
    for velho in list(b.GetFootprints()):
        ref = velho.GetReference()
        c = comps.get(ref)
        if c is None:
            falhas.append((ref, 'não está no esquema'))
            continue
        lib_id = c['fp'] or velho.GetFPIDAsString()
        fp = velho
        if lib_id != velho.GetFPIDAsString() or velho.FootprintNeedsUpdate(carregar(lib_id) or velho):
            novo, erro = trocar(b, velho, lib_id)
            if erro:
                falhas.append((ref, '%s: %s' % (lib_id, erro)))
            else:
                fp = novo
                trocados += 1
        else:
            iguais += 1
        for nome in ('Datasheet', 'Description'):
            if nome in c['campos']:
                fp.GetField(nome).SetText(c['campos'][nome])
        numeros = [p.GetNumber() for p in fp.Pads()]
        for p in fp.Pads():
            n = rede.get((ref, p.GetNumber()), '')
            if n.startswith('unconnected-') and numeros.count(p.GetNumber()) == 1 and p.GetNetCode() == 0:
                if n not in redes:
                    redes[n] = pcbnew.NETINFO_ITEM(b, n)
                    b.Add(redes[n])
                p.SetNet(redes[n])
    b.BuildConnectivity()
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(placa, b)
    print('footprints trocados: %d, já iguais à biblioteca: %d' % (trocados, iguais))
    for r, e in falhas:
        print('FICOU COMO ESTAVA:', r, e)
    sys.stdout.flush()
    # sair sem destruir os objetos do SWIG: os footprints retirados da placa faziam o
    # Python ir abaixo ao fechar (a placa já está gravada)
    os._exit(1 if falhas else 0)


if __name__ == '__main__':
    main()
