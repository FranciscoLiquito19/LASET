import sys,pcbnew
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]
N=pcbnew.LoadBoard(sys.argv[1])
for f in N.GetFootprints():
    L=pcbnew.F_CrtYd if f.GetLayer()==pcbnew.F_Cu else pcbnew.B_CrtYd
    if not f.GetCourtyard(L).OutlineCount(): continue
    b=f.GetCourtyard(L).BBox(); k=[round(mm(v),1) for v in(b.GetX(),b.GetY(),b.GetRight(),b.GetBottom())]
    if k[2]>100 and k[0]<126 and k[3]>126 and k[1]<151: print('P',f.GetReference(),f.GetValue()[:18],f.GetLayerName()[0],k,sorted({sh(p.GetNetname()) for p in f.Pads() if 'unconn' not in p.GetNetname()})[:5])
# folgas de redes de 60 V
HV=['VIN','VIN_F','VIN_RAW','SW1','LA','HB1','HO1','CSA','CSB']
I=[(t,sh(t.GetNetname()),'via' if t.GetClass()=='PCB_VIA' else 'pista') for t in N.GetTracks()]+[(p,sh(p.GetNetname()),f.GetReference()+'.'+p.GetNumber()) for f in N.GetFootprints() for p in f.Pads() if p.GetNetname()]
r={}
for a,n,w in I:
    if n not in HV: continue
    for c,m,v in I:
        if m in HV or 'unconn' in m: continue
        for L in(pcbnew.F_Cu,pcbnew.B_Cu):
            if a.IsOnLayer(L) and c.IsOnLayer(L) and a.GetEffectiveShape(L).Collide(c.GetEffectiveShape(L),fm(.3)):
                lo,hi=0,.3
                for _ in range(7):
                    x=(lo+hi)/2
                    if a.GetEffectiveShape(L).Collide(c.GetEffectiveShape(L),fm(x)):hi=x
                    else:lo=x
                if hi<r.get((n,m),(9,))[0]: r[(n,m)]=(round(hi,2),w,v,N.GetLayerName(L),round(mm(a.GetPosition().x),1),round(mm(a.GetPosition().y),1))
for k,v in sorted(r.items(),key=lambda x:x[1][0]): print('HV',k,v)
