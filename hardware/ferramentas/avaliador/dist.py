import sys,pcbnew,math,re
mm=pcbnew.ToMM; sh=lambda n:n.split('/')[-1]
b=pcbnew.LoadBoard(sys.argv[1]); F={f.GetReference():f for f in b.GetFootprints()}
xy=lambda p:(mm(p.GetPosition().x),mm(p.GetPosition().y))
caps=[(r,f,{p.GetNumber():p for p in f.Pads()}) for r,f in F.items() if re.match(r'C\d',r)]
GN=('GND','GND_CAN1','GND_CAN2','GNDISO_CAN1','GNDISO_CAN2','GND_485','GNDISO_485','GND_PWM',)
for u,pins in (('U1','3 31'),('U2','2 6'),('U3','6 11 22 28 48 50 73 75 98 100'),('U4','1 6 9 19'),('U5','3 4 16 19'),('U6','3 4 16 19'),('U7','2 8 12 19'),('U8','15'),('U14','1 7 16')):
    for n in pins.split():
        p=[q for q in F[u].Pads() if q.GetNumber()==n][0]; net=p.GetNetname(); L=[]
        for r,f,q in caps:
            a=[x for x in q.values() if x.GetNetname()==net]; o=[x for x in q.values() if x.GetNetname()!=net]
            if a and o and sh(o[0].GetNetname()) in GN: L.append((round(math.dist(xy(p),xy(a[0])),1),r,f.GetValue().split(' (')[0],f.GetLayerName()[0]))
        print(f'{u}.{n:3s} {sh(net):10s}',sorted(L)[:4])
