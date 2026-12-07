"""Arranca e refaz à volta das ligações que o fechar.py não consegue fazer.

Uso:  python3 desembaracar.py [tentativas]      (depois do rotear.py)

Para cada ligação em falta (do relatório de DRC), tira as pistas não bloqueadas de outras
redes a menos de 1,5 mm das duas pontas, corre o fechar.py (que começa por essa ligação e
depois refaz os bocados arrancados) e fica com o resultado só se o número de ligações em
falta descer. Cada passo corre num processo novo (o pcbnew em Python não aguenta bem tirar
muitas pistas e continuar a trabalhar na mesma placa).
"""
import json
import os
import re
import shutil
import subprocess
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, AQUI)
import pcb as P  # noqa: E402

PY = sys.executable
COPIA = P.PCB.replace('.kicad_pcb', '_copia.kicad_pcb')


def correr(*args, env=None):
    e = dict(os.environ, **(env or {}))
    r = subprocess.run([PY, *args], cwd=AQUI, capture_output=True, text=True, env=e)
    return r.stdout + r.stderr


def em_falta():
    out = correr('-c', '''
import json, sys
sys.path.insert(0, '.')
from pcbnew10 import pcbnew
import fechar
b = pcbnew.LoadBoard(fechar.P.PCB)
print('JSON' + json.dumps([[a[:2], c[:2], a[2], c[2]] for a, c in fechar.em_falta(b)]))
''')
    m = re.search(r'JSON(.*)', out)
    return json.loads(m.group(1)) if m else None


def arrancar(pontos, raio):
    out = correr('-c', f'''
import math, sys
sys.path.insert(0, '.')
from pcbnew10 import pcbnew
import pcb as P
import fechar
b = pcbnew.LoadBoard(P.PCB)
pontos = {pontos!r}
proprias = set()
for x, y, nome in pontos:
    proprias.add(nome)
fora = []
for t in b.GetTracks():
    if t.IsLocked() or t.GetNetname() in proprias or fechar._proteger(t.GetNetname()):
        continue
    a = (pcbnew.ToMM(t.GetStart().x) - P.OX, pcbnew.ToMM(t.GetStart().y) - P.OY)
    c = (pcbnew.ToMM(t.GetEnd().x) - P.OX, pcbnew.ToMM(t.GetEnd().y) - P.OY)
    for x, y, _ in pontos:
        vx, vy = c[0] - a[0], c[1] - a[1]
        L2 = vx * vx + vy * vy
        u = 0.0 if L2 == 0 else max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / L2))
        if math.hypot(a[0] + u * vx - x, a[1] + u * vy - y) < {raio}:
            fora.append(t)
            break
for t in fora:
    b.Delete(t)
pcbnew.ZONE_FILLER(b).Fill(b.Zones())
pcbnew.SaveBoard(P.PCB, b)
print('ARRANCADAS', len(fora))
''')
    m = re.search(r'ARRANCADAS (\d+)', out)
    return int(m.group(1)) if m else 0


def main():
    tentativas = int(sys.argv[1]) if len(sys.argv) > 1 else 30
    falta = em_falta()
    print(f'desembaraçar: {len(falta)} em falta no início', flush=True)
    vistas = set()
    for k in range(tentativas):
        cand = [f for f in falta if (round(f[0][0], 1), round(f[0][1], 1)) not in vistas]
        if not cand:
            break
        (xa, ya), (xb, yb), da, db = cand[0]
        vistas.add((round(xa, 1), round(ya, 1)))
        nome = re.search(r'\[([^\]]+)\]', da).group(1)
        shutil.copyfile(P.PCB, COPIA)
        n_arr = arrancar([(xa, ya, nome), (xb, yb, nome)], 1.5)
        out = correr('fechar.py', '1', env={'FECHAR_PRIMEIRO': f'{xa},{ya}', 'FECHAR_REFORCAR': '0'})
        m = re.search(r'fechar: (\d+) ligações em falta no fim', out)
        n_novo = int(m.group(1)) if m else 999
        if n_novo < len(falta):
            novo = em_falta()
            falta = novo
            print(f'  {nome} ({xa:.2f}, {ya:.2f}): {n_arr} arrancadas -> {len(falta)} em falta', flush=True)
        else:
            shutil.copyfile(COPIA, P.PCB)
            print(f'  {nome} ({xa:.2f}, {ya:.2f}): sem ganho ({n_novo}), reposto', flush=True)
    if os.path.exists(COPIA):
        os.remove(COPIA)
    for ext in ('.kicad_pro', '.kicad_prl'):
        f = COPIA.replace('.kicad_pcb', ext)
        if os.path.exists(f):
            os.remove(f)
    print(f'desembaraçar: {len(falta)} em falta no fim')


if __name__ == '__main__':
    main()
