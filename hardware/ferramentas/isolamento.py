"""Mede a distância entre os lados isolados (CAN1, CAN2, RS485, PWM) e o resto da placa (regra 8).

O DRC não verifica isto (só exige a folga normal entre redes). Alvo: 2,5 mm, o mesmo que separa os planos.
  SUP = em F.Cu e B.Cu, entre pistas, vias e pads da mesma camada (pares a menos de 2,49 mm).
  INT = em In1 e In2, entre planos e vias da mesma camada (pares a menos de 2,45 mm).
  ENT = entre camadas diferentes, medido na horizontal, como se visto de cima (pares a menos de 2,45 mm): pistas,
        vias e pads contra planos, pistas, vias e pads contra cobre isolado da outra face, e planos contra planos.
«L» é o lado comum. Um par entre dois lados isolados aparece com os nomes dos dois. Cada linha do ENT é o pior caso
de: rede e objeto, camada dele, rede do outro lado e camada dela. As zonas são cheias em memória; o ficheiro não é
alterado.

Exceções aceites pelo avaliador: o canto U7/J3 (entre GND_485 e TXN, TXP, RXN, RXP, +3V3 e GND) e os pares entre dois
lados isolados (J11.1 a GND_485, 2,31 mm).

Uso (python do KiCad):  python isolamento.py placa.kicad_pcb
"""
import sys,pcbnew
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]
b=pcbnew.LoadBoard(sys.argv[1]); pcbnew.ZONE_FILLER(b).Fill(b.Zones())
iu={'U5':('CAN1',range(11,21)),'U6':('CAN2',range(11,21)),'U7':('485',range(11,21)),'U14':('PWM',range(9,17))}
dom={}
for r,(d,ns) in iu.items():
    for p in b.FindFootprintByReference(r).Pads():
        if int(p.GetNumber()) in ns and 'unconnected' not in p.GetNetname(): dom[p.GetNetname()]=d
# propaga por pecas de 2 ou mais pads
for _ in range(6):
    for f in b.GetFootprints():
        if f.GetReference() in iu: continue
        n={p.GetNetname() for p in f.Pads() if p.GetNetname() and 'unconnected' not in p.GetNetname()}; d={dom[x] for x in n if x in dom}
        if len(d)==1:
            for x in n: dom[x]=list(d)[0]
        elif len(d)>1: print('MISTURA',f.GetReference(),d)
print('dominios',{d:sorted(sh(n) for n in dom if dom[n]==d) for d in set(dom.values())})
it=[]
for t in b.GetTracks(): it.append((t,t.GetNetname(),'via' if t.GetClass()=='PCB_VIA' else 'pista',(round(mm(t.GetPosition().x),1),round(mm(t.GetPosition().y),1))))
for f in b.GetFootprints():
    for p in f.Pads():
        if p.GetNetname() and 'unconnected' not in p.GetNetname(): it.append((p,p.GetNetname(),f.GetReference()+'.'+p.GetNumber(),(round(mm(p.GetPosition().x),1),round(mm(p.GetPosition().y),1))))
res={}
for L in(pcbnew.F_Cu,pcbnew.B_Cu):
    X=[(o.GetEffectiveShape(L),dom.get(n,'L'),sh(n),w,p) for o,n,w,p in it if o.IsOnLayer(L)]
    I=[x for x in X if x[1]!='L']
    for a in I:
        for c in X:
            if a[1]==c[1] or not a[0].Collide(c[0],fm(2.49)): continue
            lo,hi=0,2.49
            for _ in range(10):
                m=(lo+hi)/2
                if a[0].Collide(c[0],fm(m)):hi=m
                else:lo=m
            k=(a[1],c[1],a[2]+' '+a[3],c[2],b.GetLayerName(L))
            if k not in res or hi<res[k][0]: res[k]=(hi,a[4],c[4],c[3])
for k,v in sorted(res.items(),key=lambda x:x[1][0]): print('SUP %.2f'%v[0],k,v[1:])
print('SUP total de pares < 2,49 mm:',len(res))
# interiores: zonas, vias
for L in(pcbnew.In1_Cu,pcbnew.In2_Cu):
    Z=[(z.GetFilledPolysList(L),dom.get(z.GetNetname(),'L'),sh(z.GetNetname()),'plano',0) for z in b.Zones() if z.IsOnLayer(L) and not z.GetIsRuleArea()]+[(o.GetEffectiveShape(L),dom.get(n,'L'),sh(n),'via',p) for o,n,w,p in it if w=='via']
    out={}
    for a in Z:
        if a[1]=='L': continue
        for c in Z:
            if a[1]==c[1] or (a[3]=='plano' and c[3]=='plano' and id(a)>id(c) and c[1]!='L'): continue
            def hit(d):
                s,t=a[0],c[0]
                if a[3]=='plano' and c[3]=='plano': 
                    q=pcbnew.SHAPE_POLY_SET(s); q.Inflate(fm(d),pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,fm(.01)); q.BooleanIntersection(t); return q.OutlineCount()>0
                return s.Collide(t,fm(d)) if a[3]=='plano' else t.Collide(s,fm(d))
            if not hit(2.45): continue
            lo,hi=0,2.45
            for _ in range(8):
                m=(lo+hi)/2
                if hit(m):hi=m
                else:lo=m
            out[(a[1],c[1],a[2]+' '+a[3],c[2]+' '+c[3])]=(round(hi,2),a[4],c[4])
    for k,v in sorted(out.items(),key=lambda x:x[1][0]): print('INT',b.GetLayerName(L),v,k)
    print('INT',b.GetLayerName(L),'pares < 2,45 mm:',len(out))
# entre camadas diferentes, na horizontal
CU=(pcbnew.F_Cu,pcbnew.In1_Cu,pcbnew.In2_Cu,pcbnew.B_Cu); NL=dict(zip(CU,('F','In1','In2','B'))); TOPO=2.45
P=[(z.GetFilledPolysList(L),dom.get(z.GetNetname(),'L'),sh(z.GetNetname()),'plano',L,'') for z in b.Zones() if not z.GetIsRuleArea() for L in CU if z.IsOnLayer(L) and z.GetFilledPolysList(L).OutlineCount()]
O=[]                                                                # vias e furos passantes contam na F.Cu (têm a mesma forma em todas)
for o,n,w,p in it:
    for L in ([CU[0]] if w=='via' or o.IsOnLayer(CU[0]) else [CU[3]] if o.IsOnLayer(CU[3]) else [o.GetLayer()]): O.append((o.GetEffectiveShape(L),dom.get(n,'L'),sh(n),w,L,p))
def horizontal(s,t,pl=False):
    """distância entre duas formas, ou None se for maior do que o TOPO; s é um plano quando pl"""
    def bate(d):
        if not pl: return s.Collide(t,fm(d))
        q=pcbnew.SHAPE_POLY_SET(s); q.Inflate(fm(d),pcbnew.CORNER_STRATEGY_ROUND_ALL_CORNERS,fm(.01)) if d else None; q.BooleanIntersection(t); return q.OutlineCount()>0
    if not bate(TOPO): return None
    if bate(0): return 0.0
    lo,hi=0,TOPO
    for _ in range(8):
        m=(lo+hi)/2
        if bate(m):hi=m
        else:lo=m
    return hi
ent={}
def regista(x,a,c):
    if x is None: return
    k=(a[1],c[1],a[2]+' '+a[3],NL[a[4]],c[2]+' '+c[3],NL[c[4]])
    if k not in ent or x<ent[k][0]: ent[k]=(x,a[5],c[5])
for a in O:
    for c in P:
        if a[1]!=c[1] and a[4]!=c[4]: regista(horizontal(c[0],a[0]),a,c)
for a in O:
    if a[1]=='L': continue
    for c in O:
        if a[1]!=c[1] and a[4]!=c[4]: regista(horizontal(a[0],c[0]),a,c)
for a in P:
    if a[1]=='L': continue
    for c in P:
        if a[1]!=c[1] and a[4]!=c[4]: regista(horizontal(a[0],c[0],True),a,c)
for k,v in sorted(ent.items(),key=lambda x:x[1][0]): print('ENT %.2f'%v[0],k,v[1:])
print('ENT total de pares < 2,45 mm:',len(ent))
