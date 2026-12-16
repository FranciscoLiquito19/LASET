import sys,pcbnew
mm,fm=pcbnew.ToMM,pcbnew.FromMM; sh=lambda n:n.split('/')[-1]; b=pcbnew.LoadBoard(sys.argv[1]); pcbnew.ZONE_FILLER(b).Fill(b.Zones())
S='CAN2_TX CAN2_RX CAN2_SILENT CAN1_TX CAN1_RX CAN1_SILENT LED RS232_RX RS232_TX PWM2 PWM3 PWM_FALHA BOOT0 SWCLK I2C1_SCL I2C1_SDA'.split()
G={'comutacao':('SW1','SW2','SW3','HB1','HB2','HO1','HO2','LO1','LO2','LA','CSA','CSB'),'sensiveis':('FB','COMP','CZ','SS','RT','SLOPE','CFG'),'cristais':('OSC_IN','OSC_OUT','OSC32_IN','OSC32_OUT')}
I=[(t,sh(t.GetNetname()),'via' if t.GetClass()=='PCB_VIA' else 'pista') for t in b.GetTracks()]+[(p,sh(p.GetNetname()),f.GetReference()+'.'+p.GetNumber()) for f in b.GetFootprints() for p in f.Pads()]
for n in S:
    for g,R in G.items():
        be=(2.0,)
        for a,m,w in I:
            if m!=n: continue
            for c,q,v in I:
                if q not in R: continue
                for L in(pcbnew.F_Cu,pcbnew.B_Cu):
                    if a.IsOnLayer(L) and c.IsOnLayer(L) and a.GetEffectiveShape(L).Collide(c.GetEffectiveShape(L),fm(be[0])):
                        lo,hi=0,be[0]
                        for _ in range(8):
                            x=(lo+hi)/2
                            if a.GetEffectiveShape(L).Collide(c.GetEffectiveShape(L),fm(x)):hi=x
                            else:lo=x
                        be=(round(hi,2),w,v,q,b.GetLayerName(L),round(mm(a.GetPosition().x),1),round(mm(a.GetPosition().y),1))
            for z in b.Zones():
                if sh(z.GetNetname()) in R and not z.GetIsRuleArea():
                    for L in(pcbnew.F_Cu,pcbnew.B_Cu):
                        if z.IsOnLayer(L) and a.IsOnLayer(L) and z.GetFilledPolysList(L).Collide(a.GetEffectiveShape(L),fm(be[0])):
                            lo,hi=0,be[0]
                            for _ in range(8):
                                x=(lo+hi)/2
                                if z.GetFilledPolysList(L).Collide(a.GetEffectiveShape(L),fm(x)):hi=x
                                else:lo=x
                            be=(round(hi,2),w,'zona',sh(z.GetNetname()),b.GetLayerName(L),round(mm(a.GetPosition().x),1),round(mm(a.GetPosition().y),1))
        if len(be)>1: print(n,g,be)
# pista sem plano por baixo: parte de cada sinal fora de qualquer plano comum (GND/+3V3/+5V) na camada vizinha
Z={pcbnew.F_Cu:pcbnew.In1_Cu,pcbnew.B_Cu:pcbnew.In2_Cu}
for n in S:
    tot=sem=0; w=[]
    for t in b.GetTracks():
        if sh(t.GetNetname())!=n or t.GetClass()=='PCB_VIA': continue
        k=max(1,int(mm(t.GetLength())/.1)); s,e=t.GetStart(),t.GetEnd()
        for i in range(k):
            p=pcbnew.VECTOR2I(int(s.x+(e.x-s.x)*(i+.5)/k),int(s.y+(e.y-s.y)*(i+.5)/k)); tot+=1; L2=Z[t.GetLayer()]
            o=[sh(z.GetNetname()) for z in b.Zones() if not z.GetIsRuleArea() and z.IsOnLayer(L2) and z.GetFilledPolysList(L2).Contains(p)]
            if not any(x in('GND','+3V3','+5V') for x in o): sem+=1; w.append((round(mm(p.x)),round(mm(p.y)),t.GetLayerName()[0],o[0] if o else '-'))
    if sem*mm(1e5)>1: print('SEM PLANO',n,'%.1f de %.1f mm'%(sem/10,tot/10),sorted(set(w))[:14])
