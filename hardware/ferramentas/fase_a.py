"""faseA.py entrada saida [prova]
Proposta da fase A (só numa cópia): D3 para a borda, passivos do U1 em 0402 e junto aos
pinos 13-19, terminações da Ethernet à direita do U4, C41 junto ao pino 9, corredor da
Ethernet e PG_5V em cima. Com 'prova' acrescenta também as vias e bocados de pista que
mostram que cada ligação tem saída (não são para aplicar)."""
import math
import sys
import pcbnew

mm, MM = pcbnew.FromMM, pcbnew.ToMM
LIB = 'C:/Program Files/KiCad/10.0/share/kicad/footprints/'
b = pcbnew.LoadBoard(sys.argv[1])
PROVA = len(sys.argv) > 3 and sys.argv[3] == 'prova'
# lugares de baixo da Ethernet (preenchidos depois de correr o colocar_b.py sobre a cópia de prova)
POS_B_ETH = [('R36', 151.85, 122.95, 270), ('R37', 153.45, 122.55, 270), ('R35', 154.20, 125.45, 0),
             ('R34', 155.05, 123.10, 90), ('C41', 144.91, 123.75, 0)]
PISTAS_B_ETH = [('GND', (145.69, 123.75), (146.8, 123.9))]          # GND do C41 -> via térmica do U4 (GND)
NETS = {str(k).split('/')[-1]: v for k, v in b.GetNetsByName().items()}
FP = lambda r: b.FindFootprintByReference(r)


# ------------------------------------------------------------------ utilitários
def pista(rede, pts, w=0.2, camada=pcbnew.F_Cu):
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        t = pcbnew.PCB_TRACK(b)
        t.SetStart(pcbnew.VECTOR2I(mm(x1), mm(y1))); t.SetEnd(pcbnew.VECTOR2I(mm(x2), mm(y2)))
        t.SetWidth(mm(w)); t.SetLayer(camada); t.SetNet(NETS[rede]); b.Add(t)


def via(rede, x, y, d=0.6, f=0.3):
    v = pcbnew.PCB_VIA(b); v.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))
    v.SetWidth(mm(d)); v.SetDrill(mm(f)); v.SetNet(NETS[rede]); b.Add(v)


def trocar(ref, lib, nome):
    """troca a pegada mantendo referência, valor, ligação ao esquema e redes dos pads"""
    old = FP(ref)
    new = pcbnew.FootprintLoad(LIB + lib + '.pretty', nome)
    new.SetFPID(pcbnew.LIB_ID(lib, nome))
    new.SetReference(ref); new.SetValue(old.GetValue())
    new.SetPath(old.GetPath()); new.SetSheetname(old.GetSheetname()); new.SetSheetfile(old.GetSheetfile())
    new.SetAttributes(old.GetAttributes())
    for fl in old.GetFields():
        if fl.GetName() in ('Datasheet', 'Description'):
            new.SetField(fl.GetName(), fl.GetText())
    redes = {p.GetNumber(): p.GetNet() for p in old.Pads()}
    for p in new.Pads():
        p.SetNet(redes[p.GetNumber()])
    lado_b = old.IsFlipped()
    b.Add(new)
    new.SetPosition(old.GetPosition())
    if lado_b:
        new.Flip(new.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    b.Delete(old)


def colocar(ref, lado, x, y, rot):
    f = FP(ref)
    if (lado == 'B') != f.IsFlipped():
        f.Flip(f.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    f.SetOrientationDegrees(rot)
    f.SetPosition(pcbnew.VECTOR2I(mm(x), mm(y)))


def pad(ref, num):
    p = [q for q in FP(ref).Pads() if q.GetNumber() == num][0]
    return MM(p.GetPosition().x), MM(p.GetPosition().y)


def colocar_virado(ref, lado, x, y, eixo, num, alvo):
    """põe a peça (eixo 'h' ou 'v') com o pad 'num' do lado mais perto do alvo"""
    melhor = None
    for rot in ((0, 180) if eixo == 'h' else (90, 270)):
        colocar(ref, lado, x, y, rot)
        d = math.dist(pad(ref, num), alvo)
        if melhor is None or d < melhor[0]:
            melhor = (d, rot)
    colocar(ref, lado, x, y, melhor[1])


# ------------------------------------------------------------------ 1. D3 para a borda de baixo
colocar('D3', 'F', 160.5, 167.5, 0)
_la = [p for p in FP('D3').Pads() if str(p.GetNetname()).split('/')[-1] == 'LED_A'][0]
_lax = MM(_la.GetPosition().x)
colocar_virado('R21', 'F', _lax - 0.8, 165.6, 'h', '2', (_lax, 167.5))

# ------------------------------------------------------------------ 2. 0402
for r in ('R3', 'R4', 'R5', 'R6', 'R7', 'R8'):
    trocar(r, 'Resistor_SMD', 'R_0402_1005Metric')
for r in ('C4', 'C5', 'C6'):
    trocar(r, 'Capacitor_SMD', 'C_0402_1005Metric')

# ------------------------------------------------------------------ 3. corredor da Ethernet e PG_5V (em cima, sem vias)
Y = {'ETH_RXD1': 125.43, 'ETH_RXD0': 125.78, 'ETH_CRS_DV': 126.13}


def leque(rede, xp):
    y = Y[rede]
    return [(xp, 127.0), (xp, 126.3), (xp + 126.3 - y, y)]


pista('ETH_RXD1', leque('ETH_RXD1', 136.0) + [(143.5, 125.43), (143.5, 121.65), (145.86, 121.65)])
pista('ETH_RXD0', leque('ETH_RXD0', 136.5) + [(143.85, 125.78), (143.85, 122.15), (145.86, 122.15)])
pista('ETH_CRS_DV', leque('ETH_CRS_DV', 137.0) + [(144.2, 126.13), (144.2, 123.65), (145.86, 123.65)])
pista('PG_5V', [(132.5, 127.0), (132.5, 124.1), (131.5, 123.1), (131.5, 122.8)])

# ------------------------------------------------------------------ 4. passivos do U1 (FB e COMP perto dos pinos 18/19)
colocar_virado('R6', 'F', 137.4, 124.57, 'h', '1', (137.0, 123.1))     # COMP | CZ, em cima
colocar_virado('C5', 'F', 139.4, 124.57, 'h', '1', (138.0, 124.57))    # CZ | GND, em cima

# em baixo (lugares encontrados pelo colocar_b.py, junto às vias de cada pino)
colocar('C6', 'B', 135.85, 123.30, 180)     # COMP | GND, via do COMP em (137,0; 123,7)
colocar('R8', 'B', 137.00, 124.50, 180)     # FB | GND, via do FB em (138,2; 123,65)
colocar('R7', 'B', 137.00, 125.60, 0)       # +5V | FB
colocar('R5', 'B', 133.90, 126.60, 180)     # RT
colocar('C4', 'B', 132.30, 125.50, 180)     # SS
colocar('R3', 'B', 132.25, 124.30, 180)     # CFG
colocar('R4', 'B', 130.30, 125.50, 180)     # SLOPE

# ------------------------------------------------------------------ 5. Ethernet: terminações à direita do U4, em baixo
for r, x, y, rot in POS_B_ETH:
    colocar(r, 'B', x, y, rot)
for pts in PISTAS_B_ETH:
    pista(pts[0], pts[1:], 0.2, pcbnew.B_Cu)

# MDIO em cima, sem via, logo a seguir ao CRS_DV (mesma ordem nos dois CI)
pista('ETH_MDIO', [(142.2, 129.0), (142.6, 129.0), (142.9, 128.7), (142.9, 126.85), (143.2, 126.55),
                   (144.45, 126.55), (144.75, 126.25), (144.75, 124.45), (145.05, 124.15), (145.86, 124.15)])
# pares até ao J3. RX por cima dos pads: o RXP desce por uma via, passa por baixo do RXN e volta a
# subir por baixo dele, para chegar ao pino 4 (RXP) sem trocar nada no esquema. TX por baixo dos pads.
pista('RXP', [(149.74, 122.15), (150.5, 122.15), (152.5, 120.15), (154.75, 120.15), (155.0, 119.9)])
via('RXP', 155.0, 119.9); pista('RXP', [(155.0, 119.9), (155.8, 121.1)], 0.2, pcbnew.B_Cu); via('RXP', 155.8, 121.1)
pista('RXP', [(155.8, 121.1), (158.09, 121.1), (158.09, 122.2)])
pista('RXN', [(149.74, 122.65), (150.8, 122.65), (152.95, 120.5), (159.37, 120.5), (159.37, 122.2)])
pista('TXP', [(149.74, 123.15), (151.0, 123.15), (153.28, 125.43), (160.63, 125.43), (160.63, 124.5)])
pista('TXN', [(149.74, 123.65), (150.35, 123.65), (152.48, 125.78), (161.91, 125.78), (161.91, 124.5)])
# ramais: via no par (perto do U4) e pista em baixo até ao pad da terminação
for rede, ref, x, y, meio in (('RXP', 'R36', 151.45, 121.2, []), ('RXN', 'R37', 152.25, 121.2, []),
                              ('TXN', 'R35', 151.4, 124.7, [(151.95, 125.25), (153.2, 125.25)]),
                              ('TXP', 'R34', 152.55, 124.7, [(154.3, 124.7)])):
    via(rede, x, y)
    pista(rede, [(x, y)] + meio + [pad(ref, '1')], 0.2, pcbnew.B_Cu)

# ------------------------------------------------------------------ 6. vias de saída (prova de que cabem)
if PROVA:
    # TX_EN: via logo para dentro do pino 30 (faixa da fase B) e via por baixo do pino 16 do U4
    pista('ETH_TX_EN', [(138.0, 127.6), (138.0, 128.55)]); via('ETH_TX_EN', 138.0, 128.55)
    pista('ETH_TX_EN', [(148.05, 124.84), (148.05, 125.4), (148.25, 125.8)], 0.15); via('ETH_TX_EN', 148.25, 125.8)
    # U4: +3V3 do pino 9, MDC, REF_CLK_PHY, NRST, TXD0, TXD1, RBIAS e +3V3 do pino 19
    via('+3V3', 144.85, 122.95); pista('+3V3', [(145.86, 122.65), (145.2, 122.65), (144.85, 122.95)], 0.15)
    via('ETH_MDC', 145.35, 124.75); pista('ETH_MDC', [(146.55, 124.84), (146.55, 125.15), (145.65, 125.15), (145.35, 124.75)], 0.15)
    via('REF_CLK_PHY', 145.35, 125.6); pista('REF_CLK_PHY', [(147.05, 124.84), (147.05, 125.6), (145.35, 125.6)], 0.15)
    via('ETH_NRST', 145.35, 126.45); pista('ETH_NRST', [(147.55, 124.84), (147.55, 126.0), (145.8, 126.0), (145.35, 126.45)], 0.15)
    via('ETH_TXD0', 149.05, 125.8); pista('ETH_TXD0', [(148.55, 124.84), (148.55, 125.3), (149.05, 125.8)], 0.15)
    via('ETH_TXD1', 149.85, 125.8); pista('ETH_TXD1', [(149.05, 124.84), (149.05, 125.2), (149.45, 125.2), (149.85, 125.8)], 0.15)
    via('RBIAS', 150.65, 121.0); pista('RBIAS', [(149.74, 121.65), (150.3, 121.65), (150.65, 121.3), (150.65, 121.0)], 0.15)
    via('+3V3', 150.45, 125.0); pista('+3V3', [(150.18, 124.15), (150.45, 124.42), (150.45, 125.0)], 0.15)
    # U1: COMP e FB, CFG/SLOPE/RT/SS (vias para os passivos de baixo), GND do C5
    via('GND', 140.6, 124.6); pista('GND', [(139.9, 124.57), (140.6, 124.6)])   # GND do C5
    via('COMP', 137.0, 123.7); pista('COMP', [(137.0, 122.8), (137.0, 124.4)])
    via('FB', 138.2, 123.65); pista('FB', [(137.5, 122.8), (137.5, 123.15), (138.0, 123.65), (138.2, 123.65)])
    via('CFG', 133.4, 124.8); pista('CFG', [(134.5, 122.8), (134.5, 123.6), (133.7, 124.4), (133.4, 124.8)])
    via('SLOPE', 134.2, 125.75); pista('SLOPE', [(135.0, 122.8), (135.0, 124.1), (134.2, 124.9), (134.2, 125.75)])
    via('RT', 135.2, 124.9); pista('RT', [(135.5, 122.8), (135.5, 124.6), (135.2, 124.9)])
    via('SS', 135.2, 125.85); pista('SS', [(136.0, 122.8), (136.0, 125.3), (135.45, 125.85), (135.2, 125.85)])

pcbnew.SaveBoard(sys.argv[2], b)
print('gravado', sys.argv[2])
