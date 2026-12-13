"""folgas_u3.py placa : mede os dois estrangulamentos à volta do U3 (só lê a placa).

  - canal entre a fila de baixo do U3 e a fila de cima do U6 (CAN2);
  - coluna entre o lado direito do U3 e o lado esquerdo do U7 (RS485).
Diz quantas pistas de 0,15 mm (folga 0,15) cabem em cada um, se cabe uma via de 0,6 mm e, na
coluna, em que alturas cabe uma via sem tocar em pads (F.Cu e B.Cu).

Uso (python do KiCad, dentro de hardware/ferramentas): python folgas_u3.py ../laset_gateway.kicad_pcb
"""
import sys
import pcbnew
from rotear import Roteador

MM = pcbnew.ToMM


def caixa(p):
    r = p.GetBoundingBox()
    return MM(r.GetX()), MM(r.GetY()), MM(r.GetRight()), MM(r.GetBottom())


def pads(b, ref):
    return {p.GetNumber(): (caixa(p), p.GetNetname().split('/')[-1]) for p in b.FindFootprintByReference(ref).Pads()}


def main(placa):
    b = pcbnew.LoadBoard(placa)
    u3, u6, u7 = pads(b, 'U3'), pads(b, 'U6'), pads(b, 'U7')
    fundo_u3 = max(u3[str(n)][0][3] for n in range(76, 101))
    topo_u6 = min(u6[str(n)][0][1] for n in range(1, 11))
    dir_u3 = max(u3[str(n)][0][2] for n in range(1, 26))
    esq_u7 = min(u7[str(n)][0][0] for n in range(1, 11))
    for nome, a, z in (('canal U3/U6', fundo_u3, topo_u6), ('coluna U3/U7', dir_u3, esq_u7)):
        g = z - a
        print(f'{nome}: {a:.2f} -> {z:.2f} = {g:.2f} mm | pistas de 0,15: {int((g - 0.15) // 0.30)} | '
              f'via 0,6: {"cabe" if g >= 0.9 else "NÃO cabe"}')
    print('U6, pinos virados para o U3:', ', '.join(f'{n}:{u6[str(n)][1]}' for n in range(1, 11)))
    print('U7, pinos virados para o U3:', ', '.join(f'{n}:{u7[str(n)][1]}' for n in range(1, 11)))
    # vias na coluna: centro entre dir_u3+0,45 e esq_u7-0,45, rede fictícia (não pode tocar em nenhum pad)
    R = Roteador(b, folga=0.15)
    x0, x1 = dir_u3 + 0.45, esq_u7 - 0.45
    xs = [x0 + i * 0.05 for i in range(int((x1 - x0) / 0.05) + 1)]
    livres = []
    for j in range(int((141.5 - 126.5) / 0.05) + 1):
        y = 126.5 + j * 0.05
        if any(R.livre(x, y, pcbnew.F_Cu, -5, 0.3) and R.livre(x, y, pcbnew.B_Cu, -5, 0.3) for x in xs):
            livres.append(y)
    grupos = []
    for y in livres:
        if grupos and y - grupos[-1][1] < 0.06:
            grupos[-1][1] = y
        else:
            grupos.append([y, y])
    print(f'coluna: via possível (x {x0:.2f}-{x1:.2f}) em y:', ', '.join(f'{a:.2f}-{c:.2f}' for a, c in grupos))


if __name__ == '__main__':
    main(sys.argv[1])
