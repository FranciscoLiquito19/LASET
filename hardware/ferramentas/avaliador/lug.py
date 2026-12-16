# lugares livres para uma 0402 ou 0603 junto a um pino: sem tocar em cobre de outras redes (0,15) nem em courtyards da mesma face
import sys,pcbnew,math
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]; b=pcbnew.LoadBoard('laset_gateway.kicad_pcb')
ig=set(sys.argv[2].split(',')) if len(sys.argv)>2 else set()
O={0:[],1:[]}; CY={0:[],1:[]}; LY=(pcbnew.F_Cu,pcbnew.B_Cu)
for t in b.GetTracks():
    for i,L in enumerate(LY):
        if t.IsOnLayer(L): O[i].append((t.GetEffectiveShape(L),sh(t.GetNetname())))
for f in b.GetFootprints():
    if f.GetReference() in ig: continue
    for p in f.Pads():
        for i,L in enumerate(LY):
            if p.IsOnLayer(L): O[i].append((p.GetEffectiveShape(L),sh(p.GetNetname())))
    i=0 if f.GetLayer()==pcbnew.F_Cu else 1; CY[i].append((f.GetCourtyard(pcbnew.F_CrtYd if i==0 else pcbnew.B_CrtYd),f.GetReference()))
R=lambda x,y,w,h:pcbnew.SHAPE_RECT(pcbnew.VECTOR2I(fm(x-w/2),fm(y-h/2)),fm(w),fm(h))
GEO={'0402':(.48,.56,.62,.93,.47),'0603':(.775,.9,.95,1.48,.73)} # meio passo, pad w, pad h, meio courtyard
def livre(i,x,y,ori,tam,n1,n2):
    d,w,h,cx,cy=GEO[tam]; 
    for s,n in((-1,n1),(1,n2)):
        px,py=(x+s*d,y) if ori==0 else (x,y+s*d); a=R(px,py,w,h) if ori==0 else R(px,py,h,w)
        for o,m in O[i]:
            if m!=n and o.Collide(a,fm(.15)): return False
    c=R(x,y,2*cx,2*cy) if ori==0 else R(x,y,2*cy,2*cx)
    return not any(k.OutlineCount() and k.Collide(c,0) for k,_ in CY[i])
def busca(nome,pin,n1,n2,raio,tams=('0402','0603')):
    u,n=pin.split('.'); p=[q for q in b.FindFootprintByReference(u).Pads() if q.GetNumber()==n][0].GetPosition(); X,Y=mm(p.x),mm(p.y); res=[]
    for tam in tams:
        for i in(0,1):
            for a in range(-int(raio/.1),int(raio/.1)+1):
                for c in range(-int(raio/.1),int(raio/.1)+1):
                    x,y=X+a*.1,Y+c*.1
                    for ori in(0,90):
                        for A,B,s in((n1,n2,-1),(n2,n1,1)):
                            d=GEO[tam][0]; px,py=(x+s*d,y) if ori==0 else(x,y+s*d); r=math.hypot(px-X,py-Y)
                            if r<raio and livre(i,x,y,ori,tam,A,B): res.append((round(r,2),tam,'FB'[i],ori,round(x,2),round(y,2)))
    res.sort(); print(nome,pin,len(res),res[:1],[next((q for q in res if q[1]==t and q[2]==s),None) for t in tams for s in 'FB'])
for a in eval(sys.argv[1]): busca(*a)
