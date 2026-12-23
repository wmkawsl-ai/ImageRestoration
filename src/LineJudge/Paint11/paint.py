"""Render approved color shapes only. All color arithmetic takes place below fixed ink."""
from blocks import *

def point(token):
    x,y=map(int,token.split(','))
    return np.array([x,y],np.float32)

def polygon(spec):
    # First point, then line endpoints or Q/C plus the control points and endpoint.
    tokens=iter(re.sub(r'([CQ])(?=\d)',r'\1 ',spec).split())
    path=[point(next(tokens))]
    for p in tokens:
        if p in ('Q','C'):
            start=path[-1]
            a,b=point(next(tokens)),point(next(tokens))
            t=np.linspace(0,1,97)[1:,None]
            if p=='C':
                c=point(next(tokens))
                seg=(1-t)**3*start+3*t*(1-t)**2*a+3*t*t*(1-t)*b+t**3*c
            else:
                seg=(1-t)**2*start+2*t*(1-t)*a+t*t*b
            path.extend(seg)
        else:
            path.append(point(p))
    v=np.float32(path)
    require(len(v)>=3 and cv.contourArea(v)>1,'Empty region')
    return v

def parse(txt,binding,data):
    rows=[]
    seen=set()
    lines=[l.strip() for l in txt.splitlines() if l.strip() and not l.startswith('#')]
    require(lines and lines[0]=='@ '+binding and len(lines)>1 and 'pending' not in lines,'Review incomplete or wrong input')
    for l in lines[1:]:
        spec,area,why=map(str.strip,l.split('|'))
        code,phase,key,amount,soft,ramp=spec.split()
        require(re.fullmatch('[A-Z][0-9]+',code) and code not in seen and why,'Missing reason or duplicate id '+code)
        seen.add(code)
        require(phase in (*STEPS,'keep','skip') and key in DONORS,'Invalid action or donor')
        gain,sigma=float(amount),float(soft)
        require(0<=gain<=1 and 0<=sigma<=36 and (gain==0)==(phase in ('skip','keep')),code)
        x,y,n=data['boxes'][DONORS[key][0]]
        v=polygon(area)
        require((v>=[x,y]).all() and (v<[x+n,y+n]).all(),code+' outside candidate')
        if gain>0:
            a,b,*colors=ramp.split('/')
            require(len(colors)>=2 and any(point(a)!=point(b)) and
                    all(re.fullmatch('[0-9a-fA-F]{6}',c) for c in colors),code+' ramp')
        rows.append(dict(id=code,phase=phase,key=key,gain=gain,sigma=sigma,ramp=ramp,path=area,why=why))
    return rows

def area_mask(row,box):
    v=polygon(row['path'])
    x,y,n=box
    pad=int(row['sigma']*3+4)
    l,t=np.maximum([x,y],np.floor(v.min(0)).astype(int)-pad)
    r,b=np.minimum([x+n,y+n],np.ceil(v.max(0)).astype(int)+pad+1)
    h,w=b-t,r-l
    mat=np.zeros((h*3,w*3),np.uint8)
    cv.fillPoly(mat,[np.int32(np.rint((v-[l,t])*3+1))],255,cv.LINE_AA)
    mask=cv.resize(mat,(w,h),interpolation=cv.INTER_AREA).astype('f')/255
    if row['sigma']>0:
        mask=cv.GaussianBlur(mask,(0,0),row['sigma'])
    return np.s_[t:b,l:r],np.s_[t-y:b-y,l-x:r-x],mask

def gradient(ramp,idx):
    a,b,*stops=ramp.split('/')
    p=point(a)
    v=point(b)-p
    y,x=np.ogrid[idx]
    t=sat(((x-p[0])*v[0]+(y-p[1])*v[1])/np.dot(v,v)).astype('f')*(len(stops)-1)
    colors=np.array([list(bytes.fromhex(c))[::-1] for c in stops],dtype='f')
    j=np.minimum(t.astype(int),len(colors)-2)
    return colors[j]+(colors[j+1]-colors[j])*(t-j.astype('f'))[:,:,None]

def donor(job,key,n):
    col,alpha=read_donor(job,key)
    # Avoid transferring residual dark linework or exact H3 color into the paint.
    confidence=(1-sat(alpha.astype('f')/145))**2
    num=cv.GaussianBlur(col.astype('f')*confidence[:,:,None],(0,0),1.5)
    den=cv.GaussianBlur(confidence,(0,0),1.5)
    mapped=num/np.maximum(den[:,:,None],1.e-5)
    return resize(mapped,n),resize(sat(den*1.6),n)

def combine(old,ref,guide,conf,phase):
    # Shape and target ramp are chosen by eye. Use H3 for local relief within each ramp.
    delta=guide-ref
    y=cv.cvtColor(delta,cv.COLOR_BGR2GRAY)[:,:,None]
    distance=np.max(np.abs(delta),axis=2)
    trust=(conf*sat((100-distance)/65))[:,:,None]
    detail=trust*(.55*np.clip(y,-19,19)+.32*np.clip(delta-y,-16,16))
    paint=ref+detail
    if phase=='light':
        paint=np.maximum(old,paint)
    if phase=='shade':
        paint=np.minimum(old,paint)
    return paint

def lockmap(p10,job,data):
    # Carry over deliberate locks, not Paint10's automatic flat-area exclusions.
    keep=load(job/'base/patch-on-V8.png')[:,:,3]>0
    for row in read(p10/'final/audit.json')['decisions']:
        if row['op']=='lock':
            box=data['boxes'][row['window']]
            j,m=brush(row,box)
            keep[rect(box)][j]|=m>0
    return keep

def render(p10,job,data,plan):
    final=p10/'final'
    bg=rgb(final/'color.png')
    z=load(final/'ink.png')
    require(np.array_equal(over(bg,z),rgb(final/'result.png')),'Paint10 layer mismatch')
    keep=lockmap(p10,job,data)
    approved=np.zeros_like(keep)
    masks={}
    rows=[dict(r) for r in plan]
    for r in rows:
        box=data['boxes'][DONORS[r['key']][0]]
        ix,src,m=area_mask(r,box)
        masks[r['id']]=(ix,src,m)
        if r['phase']=='keep':
            keep[ix]|=m>0
    safety=sat(cv.distanceTransform((~keep).astype('uint8'),cv.DIST_L2,5)/5.)
    cur=bg.astype('f')
    cache={}
    steps={}
    for step in STEPS:
        for row in rows:
            if row['phase']!=step:
                continue
            key=row['key']
            ix,src,mask=masks[row['id']]
            if key not in cache:
                n=data['boxes'][DONORS[key][0]][2]
                cache[key]=donor(job,key,n)
            guide,conf=cache[key]
            old=cur[ix]
            ref=gradient(row['ramp'],ix)
            target=combine(old,ref,guide[src],conf[src],step)
            # Freeze existing line. Feather only inside the source window.
            w=mask*row['gain']*safety[ix]*(1-.45*(z[ix][:,:,3].astype('f')/255)**2)
            # Protect neighboring materials at an imperfectly drawn region edge.
            # Compare to the original color before any glaze, never to the last stroke.
            distance=np.max(np.abs(ref-bg[ix]),axis=2)
            limit={'H':(28,76),'E':(32,91),'C':(24,69)}[row['id'][0]]
            # A flat gray extraction remnant is itself the wrong luminance.
            # Relax this test only for the reviewed, low-chroma hair-root patches.
            if row['id'] in ('H01','H02','H41','H42','H46'):
                limit=(70,97)
                w*=sat((38-np.ptp(bg[ix],axis=2).astype('f'))/10)
            k=sat((limit[1]-distance)/(limit[1]-limit[0]))
            w*=k*k*(3-2*k)
            approved[ix]|=w>0
            no_h3=u(old+(combine(old,ref,ref,conf[src],step)-old)*w[:,:,None])
            before=u(old)
            old[:]=np.clip(old+(target-old)*w[:,:,None],0,255)
            row['written']=int(np.any(u(old)!=before,2).sum())
            row['h3_effect']=int(np.any(u(old)!=no_h3,2).sum())
        cur[:]=u(cur)
        steps[step]=u(cur)
    color=u(cur)
    merged=over(color,z)
    changed=np.any(color!=bg,2)
    visible=np.any(merged!=over(bg,z),2)
    require(not (changed&keep).any() and not (changed&~approved).any(),'Out-of-bounds edit')
    require(not (visible&~changed).any(),'Non-color edit')
    return dict(result=merged,ink=z,color=color,protected=255*keep.astype('uint8'),
                allowed=255*approved.astype('uint8')),steps,rows
