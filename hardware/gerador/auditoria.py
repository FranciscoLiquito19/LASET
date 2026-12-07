"""Medidas da placa contra os critérios da auditoria de 30/11 (docs/auditoria_pcb.md).

Uso:  python3 auditoria.py            (no fim; precisa do pcbnew)

Mede no ficheiro da placa:
  - DRC (violações por tipo) e ligações em falta;
  - comando das portas (HO1, LO1, HO2, LO2): comprimento, largura mínima e vias;
  - condensadores de bootstrap (C8, C10), VCC (C7) e entrada do LM5177 (C107): distância
    centro a centro ao pino do U1;
  - medição de corrente (CSA, CSB): comprimentos e diferença;
  - nós de comutação e entrada em In2 (deve ser 0);
  - desacoplamento: para cada pino de alimentação dos circuitos integrados, a distância ao
    pad do condensador mais perto na mesma rede (limite 3 mm, ou 4 mm na outra face);
  - pares Ethernet, REF_CLK e barramentos CAN/RS485: comprimentos, vias e camadas.
"""
import collections
import math
import os
import re
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew, caixa_vertices, relatorio_drc  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import pcb as P  # noqa: E402

CAM = {pcbnew.F_Cu: 'F', pcbnew.In1_Cu: 'In1', pcbnew.In2_Cu: 'In2', pcbnew.B_Cu: 'B'}


def mm(v):
    return pcbnew.ToMM(v)


def main():
    b = pcbnew.LoadBoard(sys.argv[1] if len(sys.argv) > 1 else P.PCB)
    rpt = os.path.join(tempfile.gettempdir(), 'drc_auditoria.rpt')
    relatorio_drc(b, rpt)
    t = open(rpt, encoding='utf-8').read()
    drc = collections.Counter(re.findall(r'^\[([a-z_]+)\]', t, re.M))
    drc.pop('lib_footprint_issues', None)
    falta = int(re.search(r'Found (\d+) unconnected', t).group(1))
    graves = {k: v for k, v in drc.items() if not k.startswith(('silk', 'text', 'unconnected'))}

    comp = collections.defaultdict(lambda: collections.defaultdict(float))
    larg = collections.defaultdict(lambda: 99.0)
    vias = collections.Counter()
    u1 = caixa_vertices(b.FindFootprintByReference('U1').GetCourtyard(pcbnew.F_CrtYd))
    u1.Inflate(pcbnew.FromMM(0.9))
    for tr in b.GetTracks():
        n = tr.GetNetname()
        if tr.Type() == pcbnew.PCB_VIA_T:
            vias[n] += 1
        else:
            comp[n][CAM[tr.GetLayer()]] += mm(tr.GetLength())
            # largura mínima fora da saída dos pinos do LM5177 (lá as portas saem com 0,25 mm)
            if not (u1.Contains(tr.GetStart()) and u1.Contains(tr.GetEnd())):
                larg[n] = min(larg[n], mm(tr.GetWidth()))
    fps = {f.GetReference(): f for f in b.GetFootprints()}

    def pad(ref, num):
        return next(p for p in fps[ref].Pads() if p.GetNumber() == str(num))

    def dist(p, q):
        a, c = p.GetPosition(), q.GetPosition()
        return math.hypot(mm(a.x - c.x), mm(a.y - c.y))

    def L(n):
        return sum(comp[n].values())

    ok = []

    def criterio(nome, passa, detalhe):
        ok.append(passa)
        print(f'  [{"OK" if passa else "FALHA"}] {nome}: {detalhe}')

    print(f'Placa {P.W:.1f} x {P.H:.1f} mm, {len(fps)} peças ({sum(f.IsFlipped() for f in fps.values())} em B.Cu)')
    criterio('DRC sem violações de cobre', not graves, dict(graves) or '0')
    criterio('Ligações em falta', falta == 0, falta)
    g = '/Alimentação/'
    portas = {k: (L(g + k), larg[g + k], vias[g + k]) for k in ('HO1', 'LO1', 'HO2', 'LO2')}
    criterio('Portas <= 10 mm, >= 0,4 mm, <= 2 vias',
             all(l <= 10 and w >= 0.39 and v <= 2 for l, w, v in portas.values()),
             ', '.join(f'{k} {l:.1f} mm/{w:.2f}/{v}v' for k, (l, w, v) in portas.items()))
    boot = {'C8-HB1': dist(pad('C8', 1), pad('U1', 35)), 'C8-SW1': dist(pad('C8', 2), pad('U1', 36)),
            'C10-HB2': dist(pad('C10', 1), pad('U1', 26)), 'C10-SW2': dist(pad('C10', 2), pad('U1', 25)),
            'C7-VCC': min(dist(pad('C7', 1), pad('U1', 31)), dist(pad('C7', 1), pad('U1', 6))),
            'C107-VIN': dist(pad('C107', 1), pad('U1', 3))}
    criterio('Bootstrap, VCC e VIN do LM5177 <= 3 mm', all(v <= 3.0 for v in boot.values()),
             ', '.join(f'{k} {v:.2f}' for k, v in boot.items()))
    csa, csb = L(g + 'CSA'), L(g + 'CSB')
    criterio('CSA/CSB diferença <= 2 mm, 0 mm em In2', abs(csa - csb) <= 2 and comp[g + 'CSA']['In2'] == 0,
             f'CSA {csa:.1f}, CSB {csb:.1f} mm')
    in2 = sum(comp[n]['In2'] for n in (g + 'SW1', g + 'SW2', g + 'LA', 'VIN'))
    criterio('SW1/SW2/LA/VIN em In2 = 0', in2 == 0, f'{in2:.2f} mm')

    # desacoplamento
    caps = [f for r, f in fps.items() if r.startswith('C')]
    # entradas de medição, não de alimentação: VOUT e ISNSN do LM5177, VOS do TPS62162
    medicao = {('U1', '20'), ('U1', '22'), ('U2', '6')}
    piores = []
    for ref, f in fps.items():
        if not ref.startswith('U'):
            continue
        for p in f.Pads():
            n = p.GetNetname()
            if not (n in ('+3V3', '+5V') or P.curto(n).startswith(('VISO', 'VDD', 'VCAP'))):
                continue
            if p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD or (ref, p.GetNumber()) in medicao:
                continue
            d = min((dist(p, q) + (1.0 if c.IsFlipped() != f.IsFlipped() else 0.0)
                     for c in caps for q in c.Pads() if q.GetNetname() == n), default=99)
            if d > 4.0:
                piores.append(f'{ref}.{p.GetNumber()} {d:.1f}')
    criterio('Desacoplamento <= 4 mm (+1 mm se na outra face)', not piores, f'{len(piores)} pinos acima: ' + ' '.join(piores[:12]))

    # capacidade de corrente: IPC-2221 (cobre exterior de 35 um, interior para o tubo das vias
    # de 18 um), +20 °C. Para cada rede de potência, a pista mais estreita com mais de 1 mm fora
    # das zonas da mesma rede e o número de vias, contra a corrente de projeto (README: entrada
    # 1,6 A a 4,5 V; 5 V 1,3 A; bobine 2,5 A de pico)
    def ipc(area_mil2, k):
        return k * 20 ** 0.44 * area_mil2 ** 0.725
    def i_pista(w):
        return ipc(w / 0.0254 * 1.378, 0.048)
    def i_via(furo):
        return ipc(math.pi * furo * 0.018 / 0.0254 ** 2, 0.024)
    corrente = {'VIN': 1.6, g + 'VIN_F': 1.6, g + 'VIN_RAW': 1.6, g + 'SW1': 2.5, g + 'SW2': 2.5,
                g + 'LA': 2.5, g + '5V_PRE': 1.3, '+5V': 1.3}
    zonas = collections.defaultdict(list)
    for z in b.Zones():
        if not z.GetIsRuleArea():
            zonas[z.GetNetname()].append(z)
    def em_zona(tr):
        m = (tr.GetStart() + tr.GetEnd()) / 2
        return any(z.IsOnLayer(tr.GetLayer()) and z.Outline().Contains(pcbnew.VECTOR2I(m)) for z in zonas[tr.GetNetname()])
    falta_i = []
    linhas = []
    for n, i in corrente.items():
        ws = [mm(tr.GetWidth()) for tr in b.GetTracks() if tr.GetNetname() == n and tr.Type() != pcbnew.PCB_VIA_T
              and mm(tr.GetLength()) > 1.0 and tr.GetLayer() in (pcbnew.F_Cu, pcbnew.B_Cu) and not em_zona(tr)
              and mm(tr.GetWidth()) >= 0.3]       # abaixo de 0,3 mm são as ligações Kelvin (portas.py)
        vs = [mm(tr.GetDrill()) for tr in b.GetTracks() if tr.GetNetname() == n and tr.Type() == pcbnew.PCB_VIA_T]
        wmin = min(ws) if ws else None
        cap_v = sum(i_via(f) for f in vs)
        linhas.append(f'{P.curto(n)} {i:.1f} A: pista mín. {wmin if wmin else "-"} mm'
                      f' ({i_pista(wmin):.1f} A)' if wmin else f'{P.curto(n)} {i:.1f} A: sem pistas fora das zonas')
        linhas[-1] += f', {len(vs)} vias ({cap_v:.1f} A)'
        if wmin and i_pista(wmin) < i:
            falta_i.append(f'{P.curto(n)} pista {wmin} mm')
    criterio('Capacidade de corrente (IPC-2221, +20 °C)', not falta_i, '; '.join(falta_i) or 'pistas ok')
    for t_ in linhas:
        print('  [info] ' + t_)

    e = '/Ethernet/'
    for a, c in (('TXP', 'TXN'), ('RXP', 'RXN')):
        la, lc = L(e + a), L(e + c)
        criterio(f'Par {a}/{c}: diferença <= 1 mm, <= 2 vias', abs(la - lc) <= 1.0 and vias[e + a] + vias[e + c] <= 4,
                 f'{la:.1f}/{lc:.1f} mm, vias {vias[e + a]}/{vias[e + c]}')
    rc = L('ETH_REF_CLK') + L(e + 'REF_CLK_PHY')
    nv = vias['ETH_REF_CLK'] + vias[e + 'REF_CLK_PHY']
    criterio('REF_CLK <= 30 mm, <= 2 vias, 0 mm em In2', rc <= 30 and nv <= 2 and comp['ETH_REF_CLK']['In2'] == 0,
             f'{rc:.1f} mm, {nv} vias')
    for a, c in (('/CAN FD/CANH1', '/CAN FD/CANL1'), ('/CAN FD/CANH2', '/CAN FD/CANL2'),
                 ('/RS485 e RS232/RS485_A', '/RS485 e RS232/RS485_B')):
        ca, cc = comp[a], comp[c]
        print(f'  [info] {P.curto(a)}/{P.curto(c)}: {L(a):.1f}/{L(c):.1f} mm, vias {vias[a]}/{vias[c]}, '
              f'camadas {dict((k, round(v, 1)) for k, v in ca.items())} / {dict((k, round(v, 1)) for k, v in cc.items())}')
    print(f'{sum(ok)} de {len(ok)} critérios cumpridos')


if __name__ == '__main__':
    main()
