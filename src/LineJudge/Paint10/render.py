"""Offline Paint10 replay. All image values originate from V8.1 or registered H3."""
from study import *
from collections import Counter
from transfer import ramp
PLAN=DATA/'paint10/decisions.txt'
STEM='Daniya-Paint10'
EYES=('leftEye','eye')
def decisions():
    table={k:[] for k in ORDER}
    for line in PLAN.read_text(encoding='utf8').splitlines():
        if not line or line.startswith('#'):continue
        if line.startswith('['):
            k,prefix=line[1:-1].split()
            continue
        op,r,w,*xy,note=line.split()
        assert op in ('skip','copy','tip','lift') and 0<=float(w)<=1
        while xy and ',' not in xy[-1]:note=xy.pop()+' '+note
        pts=[list(map(int,p.split(','))) for p in xy]
        assert len(pts)>1 and 0<=np.min(pts)<=np.max(pts)<allboxes[k][-1]
        table[k].append(dict(id=prefix+'%02d'%(1+len(table[k])),op=op,reach=float(r),strength=float(w),path=pts,memo=note))
    return table
def corridor(n,path,r):
    xy=np.int32(path)
    x,y,w,h=cv.boundingRect(xy)
    pad=math.ceil(1.7*r)+3
    l,t=max(0,x-pad),max(0,y-pad)
    box=np.s_[t:min(n,y+h+pad),l:min(n,x+w+pad)]
    a=np.ones((box[0].stop-t,box[1].stop-l),'uint8')
    cv.polylines(a,[xy-[l,t]],False,0)
    d=cv.distanceTransform(a,cv.DIST_L2,5)
    return box,ramp((r*1.6-d)/(.94*r))
def pen(rec,im,base,lock,c,z,allowed):
    """Pressure envelope around visually re-anchored H3 tips. Preserve original iris."""
    pts=np.float32(rec['path'])
    t=np.linspace(0,1,151)[:,None]
    path=sum(math.comb(len(pts)-1,i)*p*(1-t)**(len(pts)-1-i)*t**i for i,p in enumerate(pts))
    xy=np.int32(np.rint(path))
    x,y,w,h=cv.boundingRect(xy)
    box=np.s_[y-13:y+h+13,x-13:x+w+13]
    loc=(path-[x-13,y-13])*4
    tangent=np.gradient(loc,axis=0)
    normal=tangent[:,::-1]*[-1,1]/np.maximum(np.linalg.norm(tangent,axis=1)[:,None],.01)
    pressure=np.sin(np.pi*t)**.69*(.60+.7*t)
    offset=normal*rec['reach']*2*pressure
    mask=np.zeros((4*(h+26),4*(w+26)),np.uint8)
    cv.fillPoly(mask,[np.int32(np.rint(np.vstack([loc+offset,(loc-offset)[::-1]])))],255,cv.LINE_AA)
    alpha=cv.resize(mask,(w+26,h+26),interpolation=cv.INTER_AREA).astype('f')/255
    alpha=cv.GaussianBlur(alpha,(0,0),.41)*rec['strength']*(1-lock[box])
    # Sample registered H3 and the local V8.1 stroke, keeping the original warm ink hue.
    def sample(img):
        pixels=img[box][cv.dilate((alpha>.02).astype('uint8'),np.ones((9,9),'uint8'))>0]
        return np.percentile(pixels,6,axis=0)
    h3=sample(im);v=sample(base)
    pen=u(.54*h3+.46*v)
    rec.update(H3sample=h3.round(2).tolist(),colorBGR=pen.tolist())
    org=over(c[box],z[box])
    target=u(np.minimum(org,org+(pen.astype('f')-org)*alpha[:,:,None]))
    a=z[box][:,:,3].astype('f')
    result=solve(c[box],target,a+(255-a)*alpha)
    m=np.any(target!=org,axis=2)
    z[box][m]=result[m]
    allowed[box][m]=True
    rec['pixels']=int(m.sum())
REDRAWN={'K21':'改用单层穿环，未叠加旧稿重复弧线。','B17':'从链窗采纳完整的右侧金属弧，拒绝蝴蝶结窗在孔内的延长线。','B24':'不采纳蝴蝶结窗的横线，允许下链窗完整的竖扣边缘穿过。'}
def historic():
    # A veto is applied at matching geometry. K21 was a second inner trace, now superseded
    # by a single fully specified replacement ring with a new occlusion boundary.
    b=np.zeros((7680,3544),'f')
    for k in OLD:
        for code,_,path,_ in traces(k):
            if code in REDRAWN:continue
            a=b[roi(k)]
            box,m=corridor(len(a),np.rint(path),4)
            a[box]=np.maximum(a[box],m)
    return b
def anchors(lock):
    for k,pts in [('leftEye',[(303,468),(325,429),(378,412),(444,410),(487,427),(540,457),(577,492),(575,561),(304,543)]),
                  ('eye',[(218,421),(247,392),(315,374),(374,369),(433,397),(490,430),(474,542),(382,524),(219,456)])]:
        cv.fillPoly(lock[roi(k)],[np.int32(pts)],1)
def render(final=False):
    info=read(OUT/'inventory.json')
    assert info['base']==sha(V) and info['coverage']==3544*7680
    b,c0,z0=layers()
    c=c0.copy();z=z0.copy()
    lock=protected().astype('uint8')
    anchors(lock)
    veto=historic()
    allowed=np.zeros_like(lock,bool)
    plan=decisions()
    info2={}
    assert len({r['id'] for v in plan.values() for r in v})==sum(map(len,plan.values()))
    for k in ORDER:
        ent=info['windows'][k]
        ix=roi(k);n=allboxes[k][2];seed=ent['seed']
        f=PROOF/'gates'/(k+'.png')
        assert sha(f)==ent['gate']
        g=load(f).astype('f')/255
        copy=np.zeros((n,n),'f')
        lockw=np.maximum(veto[ix],lock[ix])
        if k=='chain':
            # Keep all 307 V8.1 repair pixels and feather their immediate neighborhood.
            ds=cv.distanceTransform((1-lock[ix]).astype('uint8'),cv.DIST_L2,5)
            lockw=np.maximum(lockw,1-ramp(ds/13))
            lockw[923:]=1
        if k=='lowChain':lockw[:161]=1
        extra=copy.copy()
        for rec in plan[k]:
            if rec['op'] not in ('copy','lift'):continue
            p,a=corridor(n,rec['path'],rec['reach'])
            weight=a*rec['strength']
            if rec['op']=='lift':extra[p]=np.maximum(extra[p],weight)
            else:copy[p]=np.maximum(copy[p],weight)
        strength=sat(copy*(1-lockw))
        # No direct transfer into unsanctioned paths. Separate old ink removal and color.
        w=np.maximum(g*strength[:,:,None],(extra*(1-lockw))[:,:,None])
        if k in EYES:w*=np.float32([.47,1,.43])
        if k in ('bow','leftHair','hair'):w*=np.float32([.87,1,.78])
        direct=w.max(2)>0
        s=src(k)
        if k in FOCUS:
            for path,flag in [(s/f'{seed}-aligned.png','color'),(s/f'{seed}-line.png','line')]:
                assert sha(path)==ent['candidates'][str(seed)][flag]
            assert np.array_equal(rgb(s/'base.png'),b[ix])
            if k!='lowChain':assert not np.any(allowed[ix]&direct), k
            cc,zz=put(c0[ix],z0[ix],donor(k,seed),w)
            if k=='lowChain':
                # Both candidates are rendered from V8.1, then cross-fade their premultiplied
                # layers on the straight section, without a return to the base in the middle.
                j=np.s_[161:251,420:730]
                wt=ramp(np.linspace(0,1,90,dtype='f')[:,None,None])
                prev=c[ix][j];ink=z[ix][j]
                cc[j]=u((1-wt)*prev+wt*cc[j])
                a0=(1-wt)*ink[:,:,3:]
                a1=wt*zz[j][:,:,3:]
                mz=np.dstack((u((ink[:,:,:3]*a0+zz[j][:,:,:3]*a1)/np.maximum(a0+a1,1.e-7)),u(a0+a1)))
                sel=direct[j]|allowed[ix][j]
                zz[j][sel]=mz[sel]
                direct[j]|=sel
            c[ix][direct]=cc[direct];z[ix][direct]=zz[direct]
            allowed[ix]|=direct
            if k in EYES:
                aligned=size(rgb(s/f'{seed}-aligned.png'),n)
                for rec in plan[k]:
                    if rec['op']=='tip':pen(rec,aligned,b[ix],lockw,c[ix],z[ix],allowed[ix])
            applied=np.any(over(c[ix],z[ix])!=b[ix],axis=2)&direct
            for rec in plan[k]:
                if rec['op'] in ('copy','lift'):
                    p,a=corridor(n,rec['path'],rec['reach'])
                    rec['pixels']=int((applied[p]&(a>0)).sum())
            write(PROOF/(k+'-weights.png'),u(w*255))
        assert all(r.get('pixels',1)>0 for r in plan[k])
        info2[k]=dict(seed=seed,opportunities=ent['selected'],direct=int(direct.sum()),items=plan[k])
        print(k,int(direct.sum()),[r['id'] for r in plan[k] if r.get('pixels')==0],flush=True)
    result=over(c,z)
    diff=np.any(result!=b,2)
    layerdiff=np.any(c!=c0,2)|np.any(z!=z0,2)
    assert not np.any((layerdiff|diff)&(~allowed|(lock>0)))
    assert not np.any(allowed&(veto>=1))
    history=read(PROOF/'previous.json')
    for k in OLD:
        for code,origin,path,why in traces(k):
            pts=np.unique(np.rint(path).astype(int),axis=0)
            hit=int(diff[roi(k)][pts[:,1],pts[:,0]].sum())
            history[code].update(changed=hit,path=np.rint(path[::max(1,len(path)//24)]).astype(int).tolist(),
             resolution=REDRAWN.get(code,'锁定历史路径中心'))
            assert code in REDRAWN or hit==0
    report=dict(canvas='data/daniya/base/merged.png',sha256=sha(V),sourceDecisions=sha(PLAN),coverage=info['coverage'],
       totalPixels=int(diff.size),allowed=int(allowed.sum()),changed=int(diff.sum()),changedInLayers=int(layerdiff.sum()),
       protected=int(lock.sum()),outsideAllowed=0,protectedChanges=0,opCounts=dict(Counter(r['op'] for v in plan.values() for r in v)),
       focusChanged={k:int(diff[roi(k)].sum()) for k in FOCUS},windows=info2,history=history)
    write(PROOF/'protected.png',lock*255)
    write(PROOF/'allowed.png',allowed.astype('uint8')*255)
    write(PROOF/'applied.png',diff.astype('uint8')*255)
    write(OUT/'preview.png',size(result,886))
    for k,(x,y,r,t) in {'face':(836,1840,2768,2560),'key':(1530,3500,1850,4100),'bow':(1160,4510,2650,6270),
            'chain':(1730,4950,2220,6380),'hair':(550,820,2920,2050)}.items():
        a=result[y:t,x:r]
        write(PROOF/(k+'-trial.png'),size(a,min(1520,r-x)))
    if not final:save(PROOF/'trial.json',report)
    print(report['opCounts'],report['focusChanged'],report['changed'],flush=True)
    if final:
        for name,arr in [(STEM,result),('color',c),('ink',z)]:
            write(OUT/(name+'.png'),arr)
        assert np.array_equal(result,rgb(OUT/(STEM+'.png')))
        assert np.array_equal(result,over(rgb(OUT/'color.png'),load(OUT/'ink.png')))
        report['outputHashes']={name:sha(OUT/(name+'.png')) for name in (STEM,'color','ink')}
        save(OUT/'audit.json',report)
        import layered
        layered.export(OUT,STEM)
    return result,c,z
if __name__=='__main__':render('--final' in sys.argv)
