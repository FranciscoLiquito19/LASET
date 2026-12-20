"""Compara a lista de compras com a placa (só leitura).

Uso, com o Python do KiCad, a partir da raiz do repositório:
    python hardware/ferramentas/compara_bom.py [placa.kicad_pcb] [bom.csv] [lcsc.csv]

Compara referência, valor e pegada de cada peça do bom.csv com a placa, e confirma que o
lcsc.csv tem todas as peças a comprar, na quantidade certa. H1 e H2 são furos e não contam.
Sai com código 1 se houver diferenças.
"""
import csv, os, sys
import pcbnew

HW = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..')
FUROS = {'H1', 'H2'}
COBRE = ('JP', 'TP')          # pontes de solda e pontos de teste: estão na lista, mas não se compram


def refs(texto):
    return [r.strip() for r in texto.split(',') if r.strip()]


def ler_bom(caminho):
    pecas, dif = {}, []
    with open(caminho, encoding='utf-8-sig', newline='') as f:
        for linha in csv.reader(f, delimiter=';'):
            if not linha or not linha[0]:
                if not linha:
                    break     # a primeira linha vazia acaba a lista da placa
                continue
            if linha[0] == 'Referências':
                continue
            rs = refs(linha[0])
            if int(linha[1]) != len(rs):
                dif.append(f'{linha[0]}: quantidade {linha[1]}, mas são {len(rs)} referências')
            for r in rs:
                if r in pecas:
                    dif.append(f'{r}: repetida no bom.csv')
                pecas[r] = (linha[2], linha[3])
    return pecas, dif


def main():
    arg = sys.argv[1:] + [None] * 3
    placa = pcbnew.LoadBoard(arg[0] or os.path.join(HW, 'laset_gateway.kicad_pcb'))
    na_placa = {f.GetReference(): (f.GetValue(), str(f.GetFPID().GetLibItemName()))
                for f in placa.GetFootprints() if f.GetReference() not in FUROS}
    no_bom, dif = ler_bom(arg[1] or os.path.join(HW, 'bom', 'bom.csv'))
    for r in sorted(set(na_placa) | set(no_bom)):
        if r not in no_bom:
            dif.append(f'{r}: falta no bom.csv ({na_placa[r][0]}, {na_placa[r][1]})')
        elif r not in na_placa:
            dif.append(f'{r}: está no bom.csv e não na placa')
        else:
            for nome, a, b in zip(('valor', 'pegada'), no_bom[r], na_placa[r]):
                if a != b:
                    dif.append(f'{r}: {nome} «{a}» no bom.csv, «{b}» na placa')
    print(f'Placa: {len(na_placa)} peças (sem H1 e H2). bom.csv: {len(no_bom)}. Diferenças: {len(dif)}')
    print('\n'.join('  ' + d for d in dif))

    falta = []
    caminho = arg[2] or os.path.join(HW, 'bom', 'lcsc.csv')
    with open(caminho, encoding='utf-8-sig', newline='') as f:
        linhas = list(csv.DictReader(f, delimiter=';'))
    if linhas and 'Referências' in linhas[0]:
        vistas = []
        for l in linhas:
            rs = refs(l['Referências'])
            vistas += rs
            if int(l['Por placa']) != len(rs):
                falta.append(f"{l['Referências']}: quantidade errada no lcsc.csv")
        comprar = {r for r in na_placa if not r.startswith(COBRE)}
        falta += [f'{r}: falta no lcsc.csv' for r in sorted(comprar - set(vistas))]
        falta += [f'{r}: a mais no lcsc.csv' for r in sorted(set(vistas) - comprar)]
        falta += [f'{r}: repetida no lcsc.csv' for r in sorted({r for r in vistas if vistas.count(r) > 1})]
        print(f'lcsc.csv: {len(vistas)} peças de {len(comprar)} a comprar. Diferenças: {len(falta)}')
        print('\n'.join('  ' + d for d in falta))
    else:
        print('lcsc.csv: formato antigo, não comparado')
    sys.exit(1 if dif or falta else 0)


if __name__ == '__main__':
    main()
