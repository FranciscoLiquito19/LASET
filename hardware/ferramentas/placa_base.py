"""Cria a placa vazia do gateway (70 x 70 mm, 4 camadas) com as regras e as classes de rede.

Só para começar a placa: recusa correr se o .kicad_pcb já existir (não apaga trabalho).
Depois, no KiCad: abrir a placa e F8 (Atualizar PCB a partir do esquema) para trazer as peças.

Uso (com o KiCad fechado):
  "C:/Program Files/KiCad/10.0/bin/python.exe" placa_base.py ../laset_gateway.kicad_pcb

Regras genéricas, que os fabricantes habituais de 4 camadas cumprem (fabricante por escolher):
pista/afastamento 0,15 mm, via 0,6/0,3 mm, furo mínimo 0,2 mm (vias térmicas do LM5177),
cobre ao bordo 0,5 mm, furo a furo 0,5 mm, texto de serigrafia >= 1,0 x 0,15 mm.
"""
import os
import sys
import pcbnew

mm = pcbnew.FromMM

# nome: (afastamento, pista, via, furo da via)
CLASSES = {
    'Potencia': (0.2, 1.0, 0.8, 0.4),   # até 60 V; 0,2 mm = espaço entre pinos do LM5177
    'Alim':     (0.15, 0.5, 0.6, 0.3),
    'Drivers':  (0.2, 0.4, 0.6, 0.3),   # HO/LO/HB do LM5177
    'Bus':      (0.2, 0.3, 0.6, 0.3),   # CAN e RS485, em pares
    'Ethernet': (0.15, 0.2, 0.6, 0.3),  # largura/folga do par a afinar com o fabricante
}
PADROES = [
    ('VIN', 'Potencia'), ('*VIN_*', 'Potencia'), ('*/SW1', 'Potencia'), ('*/SW2', 'Potencia'),
    ('*/SW3', 'Potencia'), ('*/LA', 'Potencia'), ('*/5V_PRE', 'Potencia'), ('+5V', 'Potencia'),
    ('+3V3', 'Alim'), ('*/VCC', 'Alim'),
    ('*/HO?', 'Drivers'), ('*/LO?', 'Drivers'), ('*/HB?', 'Drivers'),
    ('*/CANH?', 'Bus'), ('*/CANL?', 'Bus'), ('*/RS485_A', 'Bus'), ('*/RS485_B', 'Bus'),
    ('*/TXP', 'Ethernet'), ('*/TXN', 'Ethernet'), ('*/RXP', 'Ethernet'), ('*/RXN', 'Ethernet'),
]


def main(caminho):
    if os.path.exists(caminho):
        sys.exit(f'{caminho} já existe: não escrevo por cima')
    b = pcbnew.NewBoard(caminho)
    b.SetCopperLayerCount(4)
    b.SetLayerName(pcbnew.In1_Cu, 'GND')
    b.SetLayerName(pcbnew.In2_Cu, 'PWR')
    b.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_MIXED)

    ds = b.GetDesignSettings()
    ds.SetBoardThickness(mm(1.6))
    ds.m_MinClearance = mm(0.15)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_MinConn = mm(0.15)
    ds.m_ViasMinAnnularWidth = mm(0.15)
    ds.m_ViasMinSize = mm(0.6)
    ds.m_HoleClearance = mm(0.25)
    ds.m_CopperEdgeClearance = mm(0.5)
    ds.m_MinThroughDrill = mm(0.2)
    ds.m_HoleToHoleMin = mm(0.5)
    ds.m_SilkClearance = mm(0.15)
    ds.m_MinSilkTextHeight = mm(1.0)
    ds.m_MinSilkTextThickness = mm(0.15)
    # medidas pré-definidas (a primeira entrada, 0, é "usar a da classe")
    ds.m_TrackWidthList.clear()
    for w in (0, 0.2, 0.3, 0.5, 1.0, 1.5):
        ds.m_TrackWidthList.append(mm(w))
    ds.m_ViasDimensionsList.clear()
    for d, f in ((0, 0), (0.6, 0.3), (0.8, 0.4)):
        ds.m_ViasDimensionsList.append(pcbnew.VIA_DIMENSION(mm(d), mm(f)))

    ns = ds.m_NetSettings
    ns.ClearNetclasses()                # tira as classes da placa antiga (100 x 100)
    nd = ns.GetDefaultNetclass()
    nd.SetClearance(mm(0.15)); nd.SetTrackWidth(mm(0.2)); nd.SetViaDiameter(mm(0.6)); nd.SetViaDrill(mm(0.3))
    for nome, (af, pista, via, furo) in CLASSES.items():
        nc = pcbnew.NETCLASS(nome)
        nc.SetClearance(mm(af)); nc.SetTrackWidth(mm(pista))
        nc.SetViaDiameter(mm(via)); nc.SetViaDrill(mm(furo))
        ns.SetNetclass(nome, nc)
    ns.ClearNetclassPatternAssignments()
    for padrao, nome in PADROES:
        ns.SetNetclassPatternAssignment(padrao, nome)

    # contorno 70 x 70 mm, de (100, 100) a (170, 170)
    r = pcbnew.PCB_SHAPE(b, pcbnew.SHAPE_T_RECTANGLE)
    r.SetLayer(pcbnew.Edge_Cuts)
    r.SetStart(pcbnew.VECTOR2I(mm(100), mm(100)))
    r.SetEnd(pcbnew.VECTOR2I(mm(170), mm(170)))
    r.SetWidth(mm(0.1))
    b.Add(r)

    pcbnew.SaveBoard(caminho, b)
    print('placa criada:', caminho)


if __name__ == '__main__':
    main(sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(__file__), '..', 'laset_gateway.kicad_pcb'))
