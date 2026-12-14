"""Corre o DRC da placa numa cópia (com o .kicad_pro e o .kicad_dru ao lado, para usar as regras do projeto),
com as zonas cheias de novo, e resume o resultado. A placa original não é alterada.

Uso (com o python do KiCad):
  python drc_resumo.py ../laset_gateway.kicad_pcb            resumo geral
  python drc_resumo.py ../laset_gateway.kicad_pcb GND +3V3   + ligações por fazer destas redes

Erros "aceites" neste momento: isolated_copper (planos ainda sem vias), silk_* (serigrafia por
arrumar no fim) e lib_footprint_issues (só aparece fora da pasta do projeto). Qualquer outro tipo
(clearance, shorting_items, hole_clearance, ...) é um problema a corrigir antes de avançar.

A regra «Via fora dos pads SMD» (.kicad_dru) é só um aviso: aparece à parte, como AVISO, e não
conta como GRAVE.
"""
import collections
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

CLI = r'C:\Program Files\KiCad\10.0\bin\kicad-cli.exe'
ACEITES = {'isolated_copper', 'silk_edge_clearance', 'silk_over_copper', 'silk_overlap',
           'lib_footprint_issues'}
REGRAS_AVISO = ('Via fora dos pads SMD',)      # regras do .kicad_dru que são só aviso


def correr(placa):
    pasta = tempfile.mkdtemp(prefix='drc_')
    base = os.path.splitext(placa)[0]
    copia = os.path.join(pasta, 'placa.kicad_pcb')
    shutil.copy(placa, copia)
    shutil.copy(base + '.kicad_pro', os.path.join(pasta, 'placa.kicad_pro'))
    if os.path.exists(base + '.kicad_dru'):
        shutil.copy(base + '.kicad_dru', os.path.join(pasta, 'placa.kicad_dru'))
    else:
        print('ATENÇÃO: falta o .kicad_dru ao lado da placa; as regras próprias não são verificadas')
    saida = os.path.join(pasta, 'drc.json')
    subprocess.run([CLI, 'pcb', 'drc', '--refill-zones', '--format', 'json', '--severity-all',
                    '-o', saida, copia], capture_output=True)
    with open(saida, encoding='utf-8') as f:
        return json.load(f)


def rede_de(item):
    m = re.search(r'\[([^\]]+)\]', item['description'])
    return m.group(1).split('/')[-1] if m else '?'


def main(placa, redes):
    d = correr(placa)
    tipos = collections.Counter(v['type'] for v in d['violations'])
    print('violações:', dict(tipos))
    avisos = [v for v in d['violations'] if any(f"'{r}'" in v['description'] for r in REGRAS_AVISO)]
    graves = [v for v in d['violations'] if v['type'] not in ACEITES and v not in avisos]
    for v in avisos:
        print('  AVISO', v['type'], '|', v['description'], '|', [i['description'] for i in v['items']])
    for v in graves:
        print('  GRAVE', v['type'], '|', v['description'], '|', [i['description'] for i in v['items']])
    print('GRAVES:', len(graves), '| AVISOS:', len(avisos))
    falta = collections.Counter(rede_de(u['items'][0]) for u in d['unconnected_items'])
    print('ligações por fazer:', sum(falta.values()), 'em', len(falta), 'redes')
    for r in redes:
        print(f'  {r}: {falta.get(r, 0)}')
        for u in d['unconnected_items']:
            if rede_de(u['items'][0]) == r:
                print('     ', ' <-> '.join(i['description'] for i in u['items']))


if __name__ == '__main__':
    main(sys.argv[1], sys.argv[2:])
