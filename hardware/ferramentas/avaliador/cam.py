# caminho de cobre (pistas+vias, sem planos) de cada pino de alimentacao ao condensador; e distancia de cada lado a via mais proxima
import sys,pcbnew,math,heapq,re
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]; b=pcbnew.LoadBoard(sys.argv[1]); F,B=pcbnew.F_Cu,pcbnew.B_Cu
pads=[(f.GetReference(),p) for f in b.GetFootprints() for p in f.Pads()]
def grafo(net):
    ob=[]  # (forma por camada, tipo, pontos)
    T=[t for t in b.GetTracks() if t.GetNetname()==net]; P=[(r,p) for r,p in pads if p.GetNetname()==net]
    G={}; ad=lambda a,c,w:(G.setdefault(a,[]).append((c,w)),G.setdefault(c,[]).append((a,w)))
    pt=lambda v,L:(round(mm(v.x),2),round(mm(v.y),2),L)
    nos=[]
    for t in T:
        if t.GetClass()=='PCB_VIA': ad(pt(t.GetPosition(),F),pt(t.GetPosition(),B),0.0001); nos+=[(pt(t.GetPosition(),F),mm(t.GetWidth(F))/2),(pt(t.GetPosition(),B),mm(t.GetWidth(F))/2)]
        else:
            L=t.GetLayer(); ad(pt(t.GetStart(),L),pt(t.GetEnd(),L),mm(t.GetLength())); nos+=[(pt(t.GetStart(),L),mm(t.GetWidth())/2),(pt(t.GetEnd(),L),mm(t.GetWidth())/2)]
    for i,(a,ra) in enumerate(nos):     # extremos que se tocam
        for c,rc in nos[i+1:]:
            if a!=c and a[2]==c[2] and math.dist(a[:2],c[:2])<max(ra,rc): ad(a,c,math.dist(a[:2],c[:2]))
    segs=[t for t in T if t.GetClass()!='PCB_VIA']
    for a,ra in nos:                    # extremo em cima do meio de uma pista
        for t in segs:
            if t.GetLayer()==a[2]:
                s,e=pt(t.GetStart(),a[2]),pt(t.GetEnd(),a[2])
                if a in(s,e): continue
                if t.HitTest(pcbnew.VECTOR2I(fm(a[0]),fm(a[1]))): ad(a,s,math.dist(a[:2],s[:2])); ad(a,e,math.dist(a[:2],e[:2]))
    for r,p in P:
        n=('PAD',r+'.'+p.GetNumber())
        for a,ra in nos:
            if p.IsOnLayer(a[2]):
                bb=p.GetBoundingBox(); d=math.hypot(max(mm(bb.GetX())-a[0],0,a[0]-mm(bb.GetRight())),max(mm(bb.GetY())-a[1],0,a[1]-mm(bb.GetBottom())))
                if d<=ra: ad(n,a,d)
        for r2,q in P:
            if (r2,q.GetNumber())>(r,p.GetNumber()) and p.GetEffectiveShape(F if p.IsOnLayer(F) else B).Collide(q.GetEffectiveShape(F if q.IsOnLayer(F) else B),0) and p.IsOnLayer(F)==q.IsOnLayer(F): ad(n,('PAD',r2+'.'+q.GetNumber()),0)
    return G
def dij(G,s):
    D={s:(0,0)}; h=[(0,0,0,s)]; cn=0
    while h:
        d,v,_,u=heapq.heappop(h)
        if (d,v)>D.get(u,(1e9,0)): continue
        for w,c in G.get(u,[]):
            nd=(round(d+c,4),v+(abs(c-.0001)<1e-9))
            if w not in D or nd[0]<D[w][0]:
                D[w]=nd; cn+=1; heapq.heappush(h,(nd[0],nd[1],cn,w))
    return D
cache={}
GN={'GND','GND_CAN1','GND_CAN2','GNDISO_CAN1','GNDISO_CAN2','GND_485','GNDISO_485','GND_PWM'}
via={}
for t in b.GetTracks():
    if t.GetClass()=='PCB_VIA': via.setdefault(t.GetNetname(),[]).append((round(mm(t.GetPosition().x),2),round(mm(t.GetPosition().y),2),F))
for u,ps in eval(sys.argv[2]).items():
    f=b.FindFootprintByReference(u)
    for n,gn in ps:
        p=[q for q in f.Pads() if q.GetNumber()==str(n)][0]; net=p.GetNetname()
        G=cache.setdefault(net,grafo(net)); D=dij(G,('PAD',f'{u}.{n}')); o=[]
        for r,q in pads:
            if re.match(r'C\d',r) and q.GetNetname()==net:
                g=[x for x in b.FindFootprintByReference(r).Pads() if x.GetNumber()!=q.GetNumber()][0]
                if sh(g.GetNetname()) not in GN: continue
                d=D.get(('PAD',r+'.'+q.GetNumber()))
                lin=math.dist((mm(p.GetPosition().x),mm(p.GetPosition().y)),(mm(q.GetPosition().x),mm(q.GetPosition().y)))
                if (d and d[0]<12) or lin<6:
                    Gg=cache.setdefault(g.GetNetname(),grafo(g.GetNetname())); Dg=dij(Gg,('PAD',r+'.'+g.GetNumber()))
                    gp=[('%s.%s'%(u,k),Dg.get(('PAD','%s.%s'%(u,k)))) for k in gn]; gp=[(k,round(v[0],1),v[1]) for k,v in gp if v]
                    vv=[Dg[x][0] for x in via.get(g.GetNetname(),[]) if x in Dg]
                    o.append((d[0] if d else 99,f"{r} {b.FindFootprintByReference(r).GetValue()[:9]}: +{('%.1fmm/%dv'%d) if d else 'plano(lin %.1f)'%lin} massa {gp[0] if gp else 'via a %.1f'%min(vv) if vv else '?'}"))
        # via de massa do proprio pino
        gv=[]
        for k in gn:
            q=[x for x in f.Pads() if x.GetNumber()==str(k)][0]; Gg=cache.setdefault(q.GetNetname(),grafo(q.GetNetname())); Dg=dij(Gg,('PAD',f'{u}.{k}')); vs=sorted(Dg[x][0] for x in via.get(q.GetNetname(),[]) if x in Dg and Dg[x][0]<3); gv.append(f"{k}:{len(vs)}v"+(f'@{vs[0]:.1f}' if vs else ''))
        print(f'{u}.{n} {sh(net)} |',' ; '.join(x for _,x in sorted(o)[:4]),'| massa do CI',gv)
