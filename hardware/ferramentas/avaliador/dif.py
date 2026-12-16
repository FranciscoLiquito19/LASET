import sys,pcbnew,collections
mm=pcbnew.ToMM; sh=lambda n:n.split('/')[-1]
A,B=[pcbnew.LoadBoard(x) for x in sys.argv[1:3]]
v=lambda t:t.GetClass()=='PCB_VIA'
K=lambda t:(sh(t.GetNetname()),'VIA' if v(t) else t.GetLayerName(),tuple(sorted((round(mm(p.x),3),round(mm(p.y),3)) for p in (t.GetStart(),t.GetEnd()))),0 if v(t) else round(mm(t.GetWidth()),2))
a,b=[{K(t) for t in x.GetTracks()} for x in(A,B)]
print('SAIU',dict(collections.Counter(k[0] for k in a-b))); print('ENTROU',dict(collections.Counter(k[0] for k in b-a)))
P=lambda x:{f.GetReference():(round(mm(f.GetPosition().x),3),round(mm(f.GetPosition().y),3),f.GetLayerName()[0],round(f.GetOrientationDegrees())) for f in x.GetFootprints()}
p,q=P(A),P(B)
for r in sorted(p):
    if p[r]!=q[r]: print('MOV',r,p[r],q[r])
N=lambda x:{(f.GetReference(),d.GetNumber(),d.GetNetname()) for f in x.GetFootprints() for d in f.Pads()}
print('redes dos pads iguais',N(A)==N(B)); Z=lambda x:collections.Counter((z.GetZoneName(),sh(z.GetNetname()),z.GetNumCorners()) for z in x.Zones()); print('zonas +',Z(B)-Z(A),'-',Z(A)-Z(B))
