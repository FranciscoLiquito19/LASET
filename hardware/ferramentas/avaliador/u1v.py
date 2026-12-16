import sys,pcbnew,math,collections
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]; F,B=pcbnew.F_Cu,pcbnew.B_Cu
R,N=[pcbnew.LoadBoard(x) for x in sys.argv[1:3]]
def itens(b): return [(t,sh(t.GetNetname()),'via' if t.GetClass()=='PCB_VIA' else 'pista') for t in b.GetTracks()]+[(p,sh(p.GetNetname()),f.GetReference()+'.'+p.GetNumber()) for f in b.GetFootprints() for p in f.Pads()]
def dmin(b,A,C,top=6):
    I=itens(b);best=(top,'')
    for a,n,w in I:
        if n not in A:continue
        for c,m,v in I:
            if m not in C:continue
            for L in(F,B):
                if a.IsOnLayer(L) and c.IsOnLayer(L):
                    s,t=a.GetEffectiveShape(L),c.GetEffectiveShape(L)
                    if s.Collide(t,fm(best[0])):
                        lo,hi=0,best[0]
                        for _ in range(9):
                            x=(lo+hi)/2
                            if s.Collide(t,fm(x)):hi=x
                            else:lo=x
                        best=(round(hi,2),f'{w} {n} - {v} {m} {"F" if L==F else "B"}')
    return best
for s in('FB','COMP','CZ','SS','RT','SLOPE','CFG'):
    print('V',s,'SW/HB/HO/LO: antes',dmin(R,[s],['SW1','SW2','HB1','HB2','HO1','HO2','LO1','LO2']),'depois',dmin(N,[s],['SW1','SW2','HB1','HB2','HO1','HO2','LO1','LO2']),'| CSA/CSB/LA antes',dmin(R,[s],['CSA','CSB','LA'])[0],'depois',dmin(N,[s],['CSA','CSB','LA'])[0])
print('V RBIAS a SW2/HB2/HO2 antes',dmin(R,['RBIAS'],['SW2','HB2','HO2']),'depois',dmin(N,['RBIAS'],['SW2','HB2','HO2']))
for n in('CSA','CSB'): print('V',n,'a LO1',dmin(N,[n],['LO1']),'a VCC',dmin(N,[n],['VCC']),'a HO1',dmin(N,[n],['HO1']),'a GND',dmin(N,[n],['GND']),'a HB1',dmin(N,[n],['HB1']))
for t in N.GetTracks():
    n=sh(t.GetNetname())
    if n in('CSA','CSB') and t.GetClass()!='PCB_VIA': print('V  ',n,t.GetLayerName(),[round(mm(v),2) for v in(t.GetStart().x,t.GetStart().y,t.GetEnd().x,t.GetEnd().y)],round(mm(t.GetWidth()),2))
cl={}
for p in N.FindFootprintByReference('U1').Pads(): cl[sh(p.GetNetname())]=p.GetNetClassName()
print('V classes',cl)
def pos(b,r,n): 
    p=[q for q in b.FindFootprintByReference(r).Pads() if q.GetNumber()==n][0]; return(mm(p.GetPosition().x),mm(p.GetPosition().y)),p.GetLayerName()
for a,c in((('U2','7'),('L2','1')),(('L2','2'),('C16','1')),(('U2','6'),('C16','1')),(('U2','6'),('L2','2')),(('U2','1'),('C16','2')),(('U2','2'),('C15','1')),(('U2','1'),('C15','2'))):
    A,C=pos(N,*a),pos(N,*c); print('V U2:',a,c,'%.1f mm'%math.dist(A[0],C[0]),A,C)
print('V U2.6 pistas novas',[(t.GetLayerName() if t.GetClass()!='PCB_VIA' else 'VIA',[round(mm(v),1) for v in(t.GetStart().x,t.GetStart().y,t.GetEnd().x,t.GetEnd().y)]) for t in N.GetTracks() if sh(t.GetNetname())=='+3V3' and mm(t.GetStart().x)<121 and mm(t.GetStart().y)>112])
print('V SW3 cobre',[(t.GetLayerName(),round(mm(t.GetLength()),1),round(mm(t.GetWidth()),2)) for t in N.GetTracks() if sh(t.GetNetname())=='SW3' and t.GetClass()!='PCB_VIA'],'zonas',[z.GetZoneName() for z in N.Zones() if z.GetNetname().endswith('SW3')])
g=lambda b:{q.GetZoneName() or ('regra' if q.GetIsRuleArea() else q.GetNetname()) for q in b.Zones()}
print('V zonas novas',g(N)-g(R),'tiradas',g(R)-g(N),len(list(R.Zones())),len(list(N.Zones())))
