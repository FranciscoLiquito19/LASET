"""Muda uma peça de sítio numa placa já encaminhada e tira as pistas que lhe chegavam.

Uso:  python3 mover.py REF x y rot [F|B]        (mm a partir do canto da placa, graus)

As pistas não bloqueadas com uma ponta num pad da peça (e as vias soltas que ficarem) saem;
depois corre-se o fechar.py para refazer as ligações. Serve para os últimos acertos à mão.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pcbnew10 import pcbnew  # noqa: E402  (pcbnew do KiCad 10, ver pcbnew10.py)

import pcb as P  # noqa: E402


def main():
    ref, x, y, rot = sys.argv[1], float(sys.argv[2]), float(sys.argv[3]), float(sys.argv[4])
    face = sys.argv[5] if len(sys.argv) > 5 else None
    b = pcbnew.LoadBoard(P.PCB)
    fp = b.FindFootprintByReference(ref)
    caixas = []
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        bb.Inflate(pcbnew.FromMM(0.05))
        caixas.append((bb, p.GetNetCode()))
    fora = []
    for t in b.GetTracks():
        if t.IsLocked() and t.Type() != pcbnew.PCB_VIA_T:
            pass
        if t.Type() == pcbnew.PCB_VIA_T:
            continue
        for bb, cod in caixas:
            if t.GetNetCode() == cod and (bb.Contains(t.GetStart()) or bb.Contains(t.GetEnd())):
                fora.append(t)
                break
    for t in fora:
        b.Delete(t)
    if face and (face == 'B') != fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetOrientationDegrees(rot)
    fp.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(P.OX + x), pcbnew.FromMM(P.OY + y)))
    pcbnew.ZONE_FILLER(b).Fill(b.Zones())
    pcbnew.SaveBoard(P.PCB, b)
    print(f'mover: {ref} para ({x}, {y}) {rot}°, {len(fora)} pistas tiradas')


if __name__ == '__main__':
    main()
