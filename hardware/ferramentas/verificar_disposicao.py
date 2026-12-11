"""Verifica a disposição: distância pad a pad de cada passivo ao pino a que pertence, peças
fora da placa e DRC do KiCad (courtyards, afastamentos).

Uso: python.exe verificar_disposicao.py placa.kicad_pcb
"""
import math
import os
import re
import subprocess
import sys
import tempfile
import pcbnew
from dispor import ANCORAS, rede

MM = pcbnew.ToMM
# distância máxima pad a pad (mm) dos condensadores com exigência
LIMITES = {'C7': 3, 'C8': 3, 'C10': 3, 'C107': 3, 'C34': 3, 'C35': 3}
DESACOPLAMENTO = 2.5   # objetivo para os restantes condensadores de alimentação
CLI = r'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe'


def main(caminho):
    b = pcbnew.LoadBoard(caminho)
    fps = {f.GetReference(): f for f in b.GetFootprints()}
    linhas, maus = [], []
    for r, (ar, pino, *_) in sorted(ANCORAS.items()):
        f, g = fps[r], fps[ar]
        alvo = [p for p in g.Pads() if p.GetNumber() == pino]
        if not alvo:
            continue
        n = rede(alvo[0])
        meus = [p for p in f.Pads() if rede(p) == n] or list(f.Pads())
        d = min(math.dist((MM(p.GetPosition().x), MM(p.GetPosition().y)), (MM(q.GetPosition().x), MM(q.GetPosition().y)))
                for p in meus for q in alvo)
        # distância de bordo a bordo dos pads (aprox.: centro menos metade do maior lado)
        borda = max(0.0, d - max(MM(meus[0].GetSize(pcbnew.F_Cu).x), MM(meus[0].GetSize(pcbnew.F_Cu).y)) / 2
                    - max(MM(alvo[0].GetSize(pcbnew.F_Cu).x), MM(alvo[0].GetSize(pcbnew.F_Cu).y)) / 2)
        lado = 'B' if f.IsFlipped() else 'F'
        alta_freq = bool(re.search(r'\d\s*[np]F?$', f.GetValue().split('(')[0].strip()))   # 100 nF, 10 nF (os de reserva em uF não contam)
        lim = LIMITES.get(r, DESACOPLAMENTO if r.startswith('C') and alta_freq and n in ('+3V3', '+5V', 'VDDA', 'VCAP', 'VCC', 'VIN') else None)
        estado = '' if lim is None else ('ok' if borda <= lim else 'LONGE')
        if estado == 'LONGE':
            maus.append(r)
        linhas.append(f'{r:5} -> {ar}.{pino:3} {n:12} {lado} pad-pad {borda:5.1f} mm {estado}')
    fora = [r for r, f in fps.items()
            if not (100 <= MM(f.GetPosition().x) <= 170 and 100 <= MM(f.GetPosition().y) <= 170)]
    print('\n'.join(linhas))
    print(f'\nfora da placa: {fora}')
    print(f'condensadores acima do limite: {maus}')
    rpt = os.path.join(tempfile.gettempdir(), 'drc_disposicao.rpt')
    subprocess.run([CLI, 'pcb', 'drc', '-o', rpt, caminho], capture_output=True)
    txt = open(rpt, encoding='utf-8', errors='replace').read()
    tipos = {}
    for m in re.finditer(r'^\[(\w+)\]', txt, re.M):
        tipos[m.group(1)] = tipos.get(m.group(1), 0) + 1
    print('DRC por tipo (sem pistas, os "unconnected" são esperados):', tipos)


if __name__ == '__main__':
    main(sys.argv[1])
