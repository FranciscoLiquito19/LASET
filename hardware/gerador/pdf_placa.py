"""PDF da placa para o relatório e para rever: face de cima e face de baixo (espelhada).

Uso:  python3 -I pdf_placa.py      (precisa do kicad-cli e do rsvg-convert com o pdfunite;
                                    sem eles usa o PyMuPDF, pip install pymupdf)

Escreve hardware/laset_gateway_pcb.pdf com duas páginas, só a área da placa:
  1. F.Cu, serigrafia e contorno (vista de cima);
  2. B.Cu, serigrafia e contorno, espelhada (como se vê a placa virada).
"""
import os
import shutil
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
        if shutil.which('rsvg-convert'):
            correr('rsvg-convert', '-f', 'pdf', '-b', 'white', '-o', pdf, svg)
        else:
            import pymupdf
            with pymupdf.open(svg) as s, open(pdf, 'wb') as fh:
                fh.write(s.convert_to_pdf())
        pdfs.append(pdf)
    if shutil.which('pdfunite'):
        correr('pdfunite', *pdfs, SAIDA)
    else:
        import pymupdf
        out = pymupdf.open()
        for f in pdfs:
            with pymupdf.open(f) as s:
                out.insert_pdf(s)
        out.save(SAIDA)
    print('ok:', os.path.relpath(SAIDA, HW))


if __name__ == '__main__':
    main()
