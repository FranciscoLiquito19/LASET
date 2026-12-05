"""PDF da placa para o relatório e para rever: face de cima e face de baixo (espelhada).

Uso:  python3 -I pdf_placa.py      (precisa do kicad-cli, do rsvg-convert e do pdfunite)

Escreve hardware/laset_gateway_pcb.pdf com duas páginas, só a área da placa:
  1. F.Cu, serigrafia e contorno (vista de cima);
  2. B.Cu, serigrafia e contorno, espelhada (como se vê a placa virada).
"""
import os
import subprocess
import sys
import tempfile

AQUI = os.path.dirname(os.path.abspath(__file__))
HW = os.path.normpath(os.path.join(AQUI, '..'))
PCB = os.path.join(HW, 'laset_gateway.kicad_pcb')
SAIDA = os.path.join(HW, 'laset_gateway_pcb.pdf')
FACES = [('cima', 'F.Cu,F.Silkscreen,Edge.Cuts', []),
         ('baixo', 'B.Cu,B.Silkscreen,Edge.Cuts', ['--mirror'])]


def correr(*args):
    r = subprocess.run(args, capture_output=True, text=True)
    if r.returncode != 0:
        sys.exit(r.stderr or r.stdout)


def main():
    d = tempfile.mkdtemp(prefix='pdf_placa-')
    pdfs = []
    for nome, camadas, extra in FACES:
        svg, pdf = os.path.join(d, nome + '.svg'), os.path.join(d, nome + '.pdf')
        correr('kicad-cli', 'pcb', 'export', 'svg', '--layers', camadas, '--page-size-mode', '2',
               '--exclude-drawing-sheet', *extra, '-o', svg, PCB)
        correr('rsvg-convert', '-f', 'pdf', '-b', 'white', '-o', pdf, svg)
        pdfs.append(pdf)
    correr('pdfunite', *pdfs, SAIDA)
    print('ok:', os.path.relpath(SAIDA, HW))


if __name__ == '__main__':
    main()
