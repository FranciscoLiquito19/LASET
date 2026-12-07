"""pcbnew do KiCad 10, com uma correção para o SWIG recente.

Com SWIG 4.3 ou mais recente (ex.: KiCad 10 do Ubuntu 26.10, Python 3.14) o iterador do
SWIG já não tem o método next(), que o pcbnew.py ainda usa ao percorrer board.Tracks(),
board.Drawings() e afins ("'SwigPyIterator' object has no attribute 'next'"). Onde o
método existe (ex.: KiCad 10 no Windows) isto não muda nada.

Outras diferenças para o KiCad 7 tratadas aqui:
  - SHAPE_POLY_SET.BBox() passou a contar a espessura da linha do courtyard (+0,05 mm de
    cada lado); caixa_vertices() devolve a caixa dos vértices, como no KiCad 7, para a disposição
    e as verificações de sobreposição darem o mesmo resultado.
  - Flip() recebe a direção (FLIP_DIRECTION_LEFT_RIGHT); True passou a ser de cima para baixo.
  - Um objeto tirado da placa com Remove() passa a ser do Python, e o coletor de lixo
    apagava-o enquanto a placa ainda o referia (segfault): retirar() guarda-o até ao fim.
  - WriteDRCReport() fora do editor vai abaixo (precisa da aplicação: "assert process failed
    in Pgm()"): relatorio_drc() grava uma cópia da placa e corre o DRC do kicad-cli.

Uso nos scripts:  from pcbnew10 import pcbnew, caixa_vertices, retirar, relatorio_drc
"""
import os
import shutil
import subprocess
import tempfile

import pcbnew

if not hasattr(pcbnew.SwigPyIterator, 'next'):
    pcbnew.SwigPyIterator.next = pcbnew.SwigPyIterator.__next__



def caixa_vertices(poligono):
    """BOX2I dos vértices de um SHAPE_POLY_SET (sem a espessura da linha)."""
    xs, ys = [], []
    for i in range(poligono.OutlineCount()):
        o = poligono.Outline(i)
        for j in range(o.PointCount()):
            v = o.CPoint(j)
            xs.append(v.x)
            ys.append(v.y)
    return pcbnew.BOX2I(pcbnew.VECTOR2I(min(xs), min(ys)), pcbnew.VECTOR2L(max(xs) - min(xs), max(ys) - min(ys)))


_RETIRADOS = []


def retirar(placa, item):
    """placa.Remove(item) sem deixar o Python apagar o objeto antes do fim do programa."""
    placa.Remove(item)
    _RETIRADOS.append(item)


def relatorio_drc(placa, rpt):
    """Relatório de DRC da placa em memória, com as regras do projeto (.kicad_pro e .kicad_dru)."""
    origem = placa.GetFileName()
    nome = os.path.splitext(os.path.basename(origem))[0] or 'placa'
    d = tempfile.mkdtemp(prefix='drc-')
    try:
        dru = os.path.splitext(origem)[0] + '.kicad_dru'
        if os.path.exists(dru):
            shutil.copy(dru, os.path.join(d, nome + '.kicad_dru'))
        pcb = os.path.join(d, nome + '.kicad_pcb')
        pcbnew.SaveBoard(pcb, placa)            # também escreve o .kicad_pro da cópia
        placa.SetFileName(origem)
        env = dict(os.environ)
        if os.name != 'nt':
            # com o locale C o kicad-cli ignora o .kicad_dru (nomes de regras com acentos)
            env.update(LANG='C.UTF-8', LC_ALL='C.UTF-8')
        r = subprocess.run([os.environ.get('KICAD_CLI', 'kicad-cli'), 'pcb', 'drc', '--severity-error',
                            '--severity-warning', '-o', rpt, pcb], capture_output=True, text=True, env=env)
        if not os.path.exists(rpt):
            raise RuntimeError('kicad-cli pcb drc falhou: ' + r.stdout + r.stderr)
    finally:
        shutil.rmtree(d, ignore_errors=True)


__all__ = ["pcbnew", "caixa_vertices", "retirar", "relatorio_drc"]
