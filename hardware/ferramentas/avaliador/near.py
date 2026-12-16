import sys, pcbnew
mm = pcbnew.ToMM; sh = lambda n: n.split('/')[-1]
b = pcbnew.LoadBoard(sys.argv[1]); X1,Y1,X2,Y2 = map(float, sys.argv[2:6])
for t in b.GetTracks():
    s,e = t.GetStart(), t.GetEnd(); xs=sorted((mm(s.x),mm(e.x))); ys=sorted((mm(s.y),mm(e.y)))
    if xs[1]>X1 and xs[0]<X2 and ys[1]>Y1 and ys[0]<Y2:
        v = t.GetClass()=='PCB_VIA'
        print('VIA ' if v else t.GetLayerName(), sh(t.GetNetname()), [round(a,2) for a in ((mm(s.x),mm(s.y)) if v else (mm(s.x),mm(s.y),mm(e.x),mm(e.y)))], round(mm(t.GetWidth(pcbnew.F_Cu)),2) if v else round(mm(t.GetWidth()),2))
for f in b.GetFootprints():
    for p in f.Pads():
        x,y=mm(p.GetPosition().x),mm(p.GetPosition().y)
        if X1<x<X2 and Y1<y<Y2: bb=p.GetBoundingBox(); print('PAD', p.GetLayerName(), f.GetReference()+'.'+p.GetNumber(), sh(p.GetNetname()), [round(mm(a),2) for a in (bb.GetX(),bb.GetY(),bb.GetRight(),bb.GetBottom())])
