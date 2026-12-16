# metodo independente: grelha de 0,05 mm, cobre = HitTest direto no poligono cheio SEM cortes; caminho de largura maxima
import sys,pcbnew,math,heapq
from array import array
mm,fm=pcbnew.ToMM,pcbnew.FromMM; I2=pcbnew.In2_Cu
S,L=(128.15,137.7),eval(sys.argv.pop(1)); X0,Y0,X1,Y1,P=100,100,170,170,.07
for f in sys.argv[1:]:
    b=pcbnew.LoadBoard(f); pcbnew.ZONE_FILLER(b).Fill(b.Zones()); z=[q for q in b.Zones() if q.GetZoneName()=='auto:In2 +3V3'][0]
    s=pcbnew.SHAPE_POLY_SET(z.GetFilledPolysList(I2)); n0=sum(s.HoleCount(i) for i in range(s.OutlineCount())); s.Unfracture(); n1=sum(s.HoleCount(i) for i in range(s.OutlineCount()))
    W,H=int((X1-X0)/P),int((Y1-Y0)/P)
    # rasteriza por linhas (par/impar) com contornos e furos
    ed=[]
    for i in range(s.OutlineCount()):
        for c in [s.Outline(i)]+[s.Hole(i,h) for h in range(s.HoleCount(i))]:
            m=c.PointCount(); pt=[(mm(c.CPoint(k).x),mm(c.CPoint(k).y)) for k in range(m)]
            ed+=[(pt[k],pt[(k+1)%m]) for k in range(m)]
    cu=[bytearray(W) for _ in range(H)]
    for j in range(H):
        y=Y0+(j+.5)*P+1e-6; xs=sorted(a[0]+(y-a[1])*(c[0]-a[0])/(c[1]-a[1]) for a,c in ed if (a[1]>y)!=(c[1]>y))
        for a,c in zip(xs[::2],xs[1::2]):
            for i in range(max(0,math.ceil((a-X0)/P-.5)),min(W,math.floor((c-X0)/P-.5)+1)): cu[j][i]=1
    # distancia exata ao nao-cobre (Felzenszwalb)
    INF=1e9
    def d1(f_):
        n=len(f_);v=[0]*n;zz=[0]*(n+1);k=0;zz[0]=-INF;zz[1]=INF
        for q in range(1,n):
            while True:
                r=v[k];t=((f_[q]+q*q)-(f_[r]+r*r))/(2*q-2*r)
                if t<=zz[k] and k>0:k-=1
                else:break
            if t<=zz[k]: v[k]=q
            else:
                k+=1;v[k]=q;zz[k]=t
            zz[k+1]=INF
        o=[0]*n;k=0
        for q in range(n):
            while zz[k+1]<q:k+=1
            o[q]=(q-v[k])**2+f_[v[k]]
        return o
    g=[d1([INF if c else 0 for c in r]) for r in cu]; co=[d1([g[j][i] for j in range(H)]) for i in range(W)]
    D=lambda i,j:math.sqrt(co[i][j])*P*2
    ce=lambda p:(int((p[0]-X0)/P),int((p[1]-Y0)/P))
    def perto(p,r=.5):
        i0,j0=ce(p);R=int(r/P);return max(((D(i,j),i,j) for i in range(i0-R,i0+R) for j in range(j0-R,j0+R)))
    a=perto(S);t=perto(L,.5); best={(a[1],a[2]):a[0]};h=[(-a[0],a[1],a[2])];par={}
    while h:
        w,i,j=heapq.heappop(h);w=-w
        if (i,j)==(t[1],t[2]):break
        if w<best[(i,j)]:continue
        for di,dj in((1,0),(-1,0),(0,1),(0,-1),(1,1),(1,-1),(-1,1),(-1,-1)):
            u,v_=i+di,j+dj
            if 0<=u<W and 0<=v_<H and cu[v_][u]:
                q=min(w,D(u,v_))
                if q>best.get((u,v_),0):best[(u,v_)]=q;par[(u,v_)]=(i,j);heapq.heappush(h,(-q,u,v_))
    c=(t[1],t[2]);m=(9,0,0)
    while c in par: m=min(m,(D(*c),round(X0+c[0]*P,1),round(Y0+c[1]*P,1)));c=par[c]
    print('GRELHA',f[-60:],'furos guardados',n0,'reais',n1,'| largura %.2f mm, ponto mais apertado (%s;%s)'%m)
