"""isolamento_camadas.py PLACA N : distancia HORIZONTAL entre cobre comum e cobre isolado em camadas DIFERENTES (o isolamento.py so compara a mesma camada). Mostra os N piores pares abaixo de 2,45 mm. So le."""
# isolamento ENTRE camadas: distancia horizontal entre cobre comum e cobre isolado, em qualquer par de camadas (inclui planos)
import sys,pcbnew
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]
b=pcbnew.LoadBoard(sys.argv[1]); pcbnew.ZONE_FILLER(b).Fill(b.Zones())
iu={'U5':('CAN1',range(11,21)),'U6':('CAN2',range(11,21)),'U7':('485',range(11,21)),'U14':('PWM',range(9,17))}; dom={}
for r,(d,ns) in iu.items():
    for p in b.FindFootprintByReference(r).Pads():
        if int(p.GetNumber()) in ns and 'unconnected' not in p.GetNetname(): dom[p.GetNetname()]=d
for _ in range(6):
    for f in b.GetFootprints():
        if f.GetReference() in iu: continue
        n={p.GetNetname() for p in f.Pads() if p.GetNetname() and 'unconnected' not in p.GetNetname()}; d={dom[x] for x in n if x in dom}
        if len(d)==1:
            for x in n: dom[x]=list(d)[0]
CU=[pcbnew.F_Cu,pcbnew.In1_Cu,pcbnew.In2_Cu,pcbnew.B_Cu]; NL={CU[0]:'F',CU[1]:'In1',CU[2]:'In2',CU[3]:'B'}
P=[]  # planos
for z in b.Zones():
    if z.GetIsRuleArea(): continue
    for L in CU:
        if z.IsOnLayer(L) and z.GetFilledPolysList(L).OutlineCount(): P.append((z.GetFilledPolysList(L),dom.get(z.GetNetname(),'L'),sh(z.GetNetname()),'plano '+z.GetZoneName(),L))
O=[]
for t in b.GetTracks():
    for L in ([CU[0]] if t.GetClass()=='PCB_VIA' else [t.GetLayer()]): O.append((t.GetEffectiveShape(L),dom.get(t.GetNetname(),'L'),sh(t.GetNetname()),'via' if t.GetClass()=='PCB_VIA' else 'pista',L,(round(mm(t.GetStart().x),1),round(mm(t.GetStart().y),1),round(mm(t.GetEnd().x),1),round(mm(t.GetEnd().y),1))))
for f in b.GetFootprints():
    for p in f.Pads():
        if not p.GetNetname() or 'unconnected' in p.GetNetname(): continue
        L=CU[0] if p.IsOnLayer(CU[0]) else CU[3]; O.append((p.GetEffectiveShape(L),dom.get(p.GetNetname(),'L'),sh(p.GetNetname()),f.GetReference()+'.'+p.GetNumber(),L,(round(mm(p.GetPosition().x),1),round(mm(p.GetPosition().y),1))))
def d(a,c,poly,top=2.45):
    col=(lambda g:a.Collide(c,fm(g)))
    if not col(top): return None
    if col(0): return 0.0
    lo,hi=0,top
    for _ in range(8):
        m=(lo+hi)/2
        if col(m): hi=m
        else: lo=m
    return round(hi,2)
r={}
for s,dm,n,w,L,pos in O:
    for q,dz,nz,wz,Lz in P:
        if dm!=dz and L!=Lz:
            x=d(q,s,1)
            if x is not None:
                k=(n,w if w[0] in 'pv' else w,nz,NL[Lz]); 
                if k not in r or x<r[k][0]: r[k]=(x,NL[L],pos)
I=[o for o in O if o[1]!='L']
for a in I:
    for c in O:
        if a[1]!=c[1] and (a[4]!=c[4]):
            x=d(a[0],c[0],0)
            if x is not None:
                k=(c[2],c[3],a[2],a[3]+'*')
                if k not in r or x<r[k][0]: r[k]=(x,NL[c[4]],c[5])
for k,v in sorted(r.items(),key=lambda x:x[1][0])[:int(sys.argv[2])]: print('X %.2f'%v[0],k,v[1:])
print('total',len(r))
