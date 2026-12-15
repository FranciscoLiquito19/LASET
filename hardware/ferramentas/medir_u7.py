"""Mede a pista entre U7.8/U7.9 e os condensadores C81 e C80, de centro a centro (via = 1,6 mm; plano = linha reta)."""
import sys,pcbnew,heapq,collections,math
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]
b=pcbnew.LoadBoard(sys.argv[1]); F,B=pcbnew.F_Cu,pcbnew.B_Cu
def caminho(net,a,c,plano):
    # grafo: pontas de pista, vias, pads; via = 1,6 mm; plano = linha reta entre vias
    T=[t for t in b.GetTracks() if sh(t.GetNetname())==net]; G=collections.defaultdict(list); N=[]
    def add(u,v,l): G[u].append((v,l)); G[v].append((u,l))
    for i,t in enumerate(T):
        if t.GetClass()=='PCB_VIA':
            p=t.GetPosition(); N+=[(('v',i,L),p,L,t.GetEffectiveShape(L)) for L in(F,B)]; add(('v',i,F),('v',i,B),1.6)
        else:
            L=t.GetLayer(); N+=[((i,0),t.GetStart(),L,None),((i,1),t.GetEnd(),L,None)]; add((i,0),(i,1),mm(t.GetLength()))
    for f in b.GetFootprints():
        for p in f.Pads():
            if sh(p.GetNetname())==net and f.GetReference() in('U7','C80','C81','C22'):
                for L in(F,B):
                    if p.IsOnLayer(L): N.append((f.GetReference()+'.'+p.GetNumber(),p.GetPosition(),L,p.GetEffectiveShape(L)))
    for x in range(len(N)):
        for y in range(x):
            k1,p1,l1,s1=N[x];k2,p2,l2,s2=N[y]
            if l1!=l2: continue
            d=(p1-p2).EuclideanNorm()
            if d<fm(.01) or (s1 and s1.Collide(p2,0)) or (s2 and s2.Collide(p1,0)): add(k1,k2,mm(d))
    if plano:
        vs=[n for n in N if isinstance(n[0],tuple) and n[0][0]=='v' and n[2]==F]
        for x in vs:
            for y in vs:
                if x[0]!=y[0] and (x[1]-y[1]).EuclideanNorm()<fm(15): G[x[0]].append((y[0],mm((x[1]-y[1]).EuclideanNorm())))
    d={a:0};h=[(0,str(a),a)]
    while h:
        q,_,u=heapq.heappop(h)
        if q>d[u]: continue
        if u==c: return round(q,1)
        for v,l in G[u]:
            if q+l<d.get(v,1e9): d[v]=q+l; heapq.heappush(h,(q+l,str(v),v))
for C in('C81','C80'):
    p,g,g0=caminho('+3V3','U7.8',C+'.1',True),caminho('GND','U7.9',C+'.2',True),None
    print(C,'U7.8->pad1',p,'| U7.9->pad2 (pelo plano)',g,'| soma',None if None in(p,g) else round(p+g,1))
iso=('GND_485','GNDISO_485','VISO_485','RS485_A','RS485_B','GND_PWM','T485')
for r in('C80','C81'):
    f=b.FindFootprintByReference(r); m=99
    for p in f.Pads():
        for L in(F,B):
            if not p.IsOnLayer(L): continue
            s=p.GetEffectiveShape(L)
            for it in list(b.GetTracks())+[q for g in b.GetFootprints() for q in g.Pads()]:
                if 'ISO' in it.GetNetname().upper() or sh(it.GetNetname()) in iso or 'PWM_ISO' in it.GetNetname():
                    if it.IsOnLayer(L):
                        lo,hi=0,20
                        if not s.Collide(it.GetEffectiveShape(L),fm(hi)): continue
                        for _ in range(12):
                            q=(lo+hi)/2
                            if s.Collide(it.GetEffectiveShape(L),fm(q)): hi=q
                            else: lo=q
                        m=min(m,hi)
    print(r,'distancia minima na superficie a cobre isolado: %.2f'%m)
