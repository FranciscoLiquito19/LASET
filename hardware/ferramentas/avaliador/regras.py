import sys,pcbnew,collections
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]; F,B=pcbnew.F_Cu,pcbnew.B_Cu
R,A,BB=[pcbnew.LoadBoard(x) for x in sys.argv[1:4]]
via=lambda t:t.GetClass()=='PCB_VIA'
def key(t):
    return (sh(t.GetNetname()),'via' if via(t) else t.GetLayerName(),tuple(sorted([(round(mm(p.x),2),round(mm(p.y),2)) for p in(t.GetStart(),t.GetEnd())])),0 if via(t) else round(mm(t.GetWidth()),2))
kr,ka,kb=[{key(t) for t in x.GetTracks()} for x in(R,A,BB)]
print('a:',len(ka),'| a fora de b:',len(ka-kb),'| real apagado:',dict(collections.Counter(k[0] for k in kr-ka)))
pos=lambda x:{f.GetReference():(round(mm(f.GetPosition().x),2),round(mm(f.GetPosition().y),2),f.GetLayerName(),round(f.GetOrientationDegrees())) for f in x.GetFootprints()}
pr,pa,pb=pos(R),pos(A),pos(BB); print('pecas movidas:',sorted(r for r in pr if pr[r]!=pa[r]),'| a!=b:',[r for r in pa if pa[r]!=pb[r]])
S13='ETH_TXD0 ETH_TXD1 ETH_TX_EN ETH_MDC ETH_MDIO ETH_REF_CLK REF_CLK_PHY ETH_NRST RS485_DE RS485_TX RS485_RX OSC_IN OSC_OUT'.split()
sens=[(t,'cobre') for t in A.GetTracks()]+[(p,f.GetReference()+'.'+p.GetNumber()) for f in A.GetFootprints() for p in f.Pads()]
sens=[(o,w) for o,w in sens if sh(o.GetNetname()) in('FB','COMP','CZ','SS','RT','SLOPE','CFG')]
T=[t for t in A.GetTracks()]
def dist(a,b,top=2.0):
    if not a.Collide(b,fm(top)): return top
    lo,hi=0,top
    for _ in range(9):
        m=(lo+hi)/2
        if a.Collide(b,fm(m)): hi=m
        else: lo=m
    return hi
Z=pcbnew.SHAPE_RECT(pcbnew.VECTOR2I(fm(115),fm(105)),fm(25.2),fm(19.6))
for n in S13:
    ts=[t for t in T if sh(t.GetNetname())==n]; best=(2.0,'>=2'); z=0
    for t in ts:
        for L in(F,B):
            if not t.IsOnLayer(L): continue
            s=t.GetEffectiveShape(L); z+=s.Collide(Z,0)
            for o,w in sens:
                if o.IsOnLayer(L):
                    d=dist(s,o.GetEffectiveShape(L),best[0])
                    if d<best[0]: best=(d,w+' '+sh(o.GetNetname()))
    print(f'  {n:12s} R1 {best[0]:.2f} {best[1]:14s} R2 dentro:{z}  comp {sum(mm(t.GetLength()) for t in ts if not via(t)):.1f} vias {sum(map(via,ts))}')
for c,(x1,y1,x2,y2) in(('Y1',(140.65,134.57,144.9,138.12)),('Y3',(140.5,138.47,142.85,142.53))):
    own={sh(p.GetNetname()) for p in A.FindFootprintByReference(c).Pads()}|{'GND','+3V3'}; r=pcbnew.SHAPE_RECT(pcbnew.VECTOR2I(fm(x1),fm(y1)),fm(x2-x1),fm(y2-y1))
    print('R3',c,{sh(t.GetNetname()) for t in T if t.IsOnLayer(B) and sh(t.GetNetname()) not in own and t.GetEffectiveShape(B).Collide(r,0)})
u=A.FindFootprintByReference('U1'); un={p.GetNetname() for p in u.Pads()}
print('R6',[(sh(t.GetNetname())) for t in T if via(t) and t.GetNetname() not in un and any(p.IsOnLayer(F) and p.GetEffectiveShape(F).Collide(t.GetEffectiveShape(F),fm(1.99)) for p in u.Pads())])
