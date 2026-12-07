"""Exporta a placa para o Freerouting (DSN) e lê de volta as pistas e vias (SES).

Uso:  python3 ses.py exportar placa.dsn
      python3 ses.py importar placa.ses     (acrescenta as pistas e vias à placa)

O KiCad 7 só importa sessões Specctra a partir do editor (ImportSpecctraSES precisa da
janela aberta), por isso a leitura do SES é feita aqui: cada (wire (path camada largura
x y x y ...)) dá segmentos e cada (via padstack x y) uma via, na rede do bloco (net ...).
A área de regra 'lm5177' (sem restrições, só dá nome à zona onde a classe HV usa 0,15 mm)
sairia como keepout no DSN: é retirada só da cópia exportada (o ficheiro da placa fica igual).
"""
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew, retirar  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)

AQUI = os.path.dirname(os.path.abspath(__file__))
PCB = os.path.join(AQUI, '..', 'laset_gateway.kicad_pcb')


def exportar(dsn):
    b = pcbnew.LoadBoard(PCB)
    # In2 misto: plano de +3,3 V com pistas de sinal lento. Na cópia exportada sai a zona de
    # +3V3 de In2 e a camada passa a sinal, para o Freerouting a poder usar; o KiCad volta a
    # encher a zona à volta das pistas. As classes de potência, Ethernet, CAN/RS485, portas e
    # RMII ficam só em F.Cu e B.Cu (use_layer no DSN). (As zonas tiram-se antes de criar as
    # da moldura: depois disso o SWIG deixa de devolver a lista de zonas.)
    for z in list(b.Zones()):
        if z.GetIsRuleArea() and z.GetZoneName() == 'lm5177':
            retirar(b, z)
        elif not z.GetIsRuleArea() and z.GetNetname() == '+3V3' and z.IsOnLayer(pcbnew.In2_Cu):
            retirar(b, z)
    # o DSN não leva o afastamento de 0,4 mm ao contorno: uma moldura sem pistas nem vias de
    # 0,5 mm a toda a volta (só na cópia exportada)
    sys.path.insert(0, AQUI)
    import pcb as P
    e = 0.5
    for x0, y0, x1, y1 in ((0, 0, P.W, e), (0, P.H - e, P.W, P.H), (0, 0, e, P.H), (P.W - e, 0, P.W, P.H)):
        z = pcbnew.ZONE(b)
        z.SetIsRuleArea(True)
        z.SetZoneName('contorno')
        ls = pcbnew.LSET()
        ls.AddLayer(pcbnew.F_Cu)
        ls.AddLayer(pcbnew.B_Cu)
        z.SetLayerSet(ls)
        z.SetDoNotAllowTracks(True)
        z.SetDoNotAllowVias(True)
        z.SetDoNotAllowZoneFills(False)
        z.SetDoNotAllowPads(False)
        z.SetDoNotAllowFootprints(False)
        # contorno escrito no polígono da própria zona: no KiCad 10 o SetOutline() fica com o
        # ponteiro do SHAPE_POLY_SET, que o Python apagava na volta seguinte (segfault)
        ps = z.Outline()
        ps.NewOutline()
        for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)):
            ps.Append(pcbnew.FromMM(P.OX + x), pcbnew.FromMM(P.OY + y))
        b.Add(z)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_SIGNAL)
    if not pcbnew.ExportSpecctraDSN(b, dsn):
        sys.exit('falhou a exportação do DSN')
    t = open(dsn, encoding='utf-8').read()
    for c in ('HV', 'P5V', 'ETH', 'BUS', 'GATE', 'RMII'):
        t = re.sub(r'(\(class ' + c + r' [^(]*\(circuit\s*)', r'\1(use_layer F.Cu B.Cu)\n        ', t)
    open(dsn, 'w', encoding='utf-8').write(t)
    print(f'{dsn}: exportado')


def _tokens(t):
    return re.findall(r'"[^"]*"|\(|\)|[^\s()]+', t)


def _arvore(tok, i=0):
    out = []
    while i < len(tok):
        x = tok[i]
        if x == '(':
            sub, i = _arvore(tok, i + 1)
            out.append(sub)
        elif x == ')':
            return out, i + 1
        else:
            out.append(x.strip('"'))
            i += 1
    return out, i


def _procura(no, nome):
    for x in no:
        if isinstance(x, list) and x and x[0] == nome:
            yield x


def importar(ses, saida=None):
    b = pcbnew.LoadBoard(PCB)
    arv, _ = _arvore(_tokens(open(ses, encoding='utf-8').read()))
    sess = arv[0]
    rotas = next(_procura(sess, 'routes'))
    res = next(_procura(rotas, 'resolution'))
    escala = {'um': 1e-3, 'mm': 1.0, 'mil': 0.0254}[res[1]] / float(res[2])   # unidade SES -> mm
    vias = {}
    lib = next(_procura(rotas, 'library_out'), [])
    for ps in _procura(lib, 'padstack'):
        m = re.search(r'_(\d+):(\d+)_um', ps[1])
        if m:
            vias[ps[1]] = (int(m.group(1)) / 1000, int(m.group(2)) / 1000)
    camadas = {'F.Cu': pcbnew.F_Cu, 'B.Cu': pcbnew.B_Cu, 'GND': pcbnew.In1_Cu, 'PWR': pcbnew.In2_Cu,
               'In1.Cu': pcbnew.In1_Cu, 'In2.Cu': pcbnew.In2_Cu}
    nets = b.GetNetsByName()
    n_seg = n_via = 0

    def p(x, y):
        return pcbnew.VECTOR2I(pcbnew.FromMM(float(x) * escala), pcbnew.FromMM(-float(y) * escala))

    for net in _procura(next(_procura(rotas, 'network_out')), 'net'):
        ni = nets[net[1]]
        for w in _procura(net, 'wire'):
            for path in _procura(w, 'path'):
                lay, larg, xy = path[1], float(path[2]) * escala, path[3:]
                pts = [p(xy[k], xy[k + 1]) for k in range(0, len(xy) - 1, 2)]
                for a, c in zip(pts, pts[1:]):
                    if a == c:
                        continue
                    t = pcbnew.PCB_TRACK(b)
                    t.SetStart(a)
                    t.SetEnd(c)
                    t.SetWidth(pcbnew.FromMM(larg))
                    t.SetLayer(camadas[lay])
                    t.SetNet(ni)
                    b.Add(t)
                    n_seg += 1
        for v in _procura(net, 'via'):
            d, f = vias.get(v[1], (0.45, 0.25))
            via = pcbnew.PCB_VIA(b)
            via.SetPosition(p(v[2], v[3]))
            via.SetWidth(pcbnew.FromMM(d))
            via.SetDrill(pcbnew.FromMM(f))
            via.SetLayerPair(pcbnew.F_Cu, pcbnew.B_Cu)
            via.SetNet(ni)
            b.Add(via)
            n_via += 1
    pcbnew.SaveBoard(saida or PCB, b)
    print(f'{ses}: {n_seg} segmentos, {n_via} vias')


if __name__ == '__main__':
    sys.path.insert(0, AQUI)
    if sys.argv[1] == 'exportar':
        exportar(sys.argv[2])
    else:
        importar(sys.argv[2], sys.argv[3] if len(sys.argv) > 3 else None)
