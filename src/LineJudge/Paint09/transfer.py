"""Paint09 region gates. All initial detections use V8.1 and registered H3, not review boxes."""
from regions import *
sys.path.insert(0,str(STROKES))
from split_h3 import split
from common import over
def unit(v):return np.clip(v,0,1)
def u(a):return np.clip(np.rint(a),0,255).astype('uint8')
def sm(v,s):return cv.GaussianBlur(v.astype('f'),(0,0),s)
def mean(v,r):return cv.boxFilter(v.astype('f'),-1,(2*r+1,)*2)
def dist(m):return cv.distanceTransform((~m).astype('uint8'),cv.DIST_L2,5)
def ramp(x):
    v=unit(x)
    return v*v*(3-2*v)
def grow(m,r,feather):
    return ramp((r+feather-dist(m))/feather)
def morph(m,r,op=cv.MORPH_CLOSE):
    return cv.morphologyEx(m.astype('uint8'),op,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*r+1,)*2))>0
def fill(m):
    a=np.zeros_like(m,'uint8')
    cv.drawContours(a,cv.findContours(m.astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0],-1,1,-1)
    return a>0
def select(m,size=1,withseed=None,area=None):
    n,lab,props,_=cv.connectedComponentsWithStats(m.astype('uint8'))
    ok=props[:,-1]>=size
    if withseed is not None:ok &= np.bincount(lab[withseed],minlength=n)>0
    if area is not None:ok &= props[:,-1]<area
    ok[0]=False
    return ok[lab]
def gray(a):return cv.cvtColor(a,cv.COLOR_BGR2GRAY).astype('f')
def line(s):return (255-im(s)).astype('f')/255
def coords1(n):
    y,x=np.indices((n,n),dtype='f')
    return np.minimum(np.minimum(x,n-x-1),np.minimum(y,n-y-1))
def foreground(k):
    s=src(k);base=square(im(s/'base.png'))
    parts=read(out(k)/'parts.json')['parts']
    masks=unpack(k)
    data=im(out(k)/'votes.png').astype('f')/255
    D,Qv,votes=cv.split(data)
    orig=line(s/'base-line.png')
    return base,parts,masks,D,Qv,votes,orig
def pick(k,mode,parts,masks,votes):
    # Prefer damaged, compact, well-supported objects over the local peak on a single short stroke.
    weights=[]
    for item,m in zip(parts,masks):
        x,y,w,h=item['box'];area=item['pixels']
        weight=item['rank']*min(1,(area/34000)**.60)*item['sam']
        if mode=='eye':
            weight*=min(1,(w/580)**2)*min(1,(h/170)**2)*min(1,(400/h)**2)
        if mode=='chain':
            weight*=min(1,(h/650)**2)*min(1,(275/w)**2)
        if mode=='whole' and (x==0 or y==0 or x+w==1024 or y+h==1024):weight*=.1
        weights.append(weight)
    if not weights:return np.zeros((1024,1024),bool),None
    i=int(np.argmax(weights))
    return masks[i],int(i)
def consensus(k,seed,base,D,Qv,votes,orig):
    s=src(k); donor=im(s/f'{seed}-aligned.png')
    lin=line(s/f'{seed}-line.png')
    other=np.maximum.reduce([line(s/f'{a}-line.png') for a in seeds if a!=seed])
    # New ink has to be supported by the underlying edge or another proposed stroke.
    near=p8.expand(orig,6)
    shared=np.minimum(lin,p8.expand(other,5))
    strength=unit(near*1.4+.65*p8.expand(shared,3))
    native=cv.magnitude(cv.Sobel(gray(base),-1,1,0,scale=.125),cv.Sobel(gray(base),-1,0,1,scale=.125))
    return donor,lin,shared,strength,native
def boundary(k,mode,seed):
    base,parts,masks,D,q,v,orig=foreground(k)
    donor,lin,shared,strength,native=consensus(k,seed,base,D,q,v,orig)
    m,i=pick(k,mode,parts,masks,v)
    coverage=coords1(1024)
    border=ramp((coverage-10)/60)
    detail=unit((D-.21)/.24)*unit((q-.52)/.33)
    cs=(v>.5)
    delta=np.max(np.abs(sm(donor,5)-sm(base,5)),2)
    # Both layers and the remove/add terms have independent, identical defaults.
    if mode=='whole':
        m=select(m,450)
        m=fill(morph(m,9))
        obj=m.copy()
        # Retrieve the complete connected contour on both sides of a valid proposal.
        related=(lin>.16)&(dist(m)<16)&(p8.expand(orig,12)>.13)
        m=fill(morph(m|related,7))
        a=grow(m,8,17)
        # Preserve neighboring detail where the foreign outline belongs to the background.
        outer=dist(m)
        a*=1.-.90*ramp((outer-4)/11)*ramp((native-8)/26)
        a*=ramp((coverage-1)/9)
        donor_y=gray(donor)
        blue=sm(donor[:,:,0].astype('f')-donor[:,:,2],5)
        cool=ramp((blue-12)/28)
        isolated=1-ramp((mean(donor_y<100,6)-.16)/.22)
        edge=ramp((dist(obj)-5)/8)
        a*=1-edge*sm(ramp((199-donor_y)/46)*isolated,1.6)
        return a,a*(1-cool*isolated),a*(1-.72*cool),i
    if mode=='eye':
        y0=gray(base);y1=gray(donor)
        # Attach the roots and tips that connect to a dark, elongated eyelid. Protect the iris.
        for p,t in zip(parts,masks):
            if p['rank']>.21 and p['box'][2]>180 and p['box'][3]<340:m=m|t
        ext=grow(select(m,350),38,47)
        root=(y0<107)&(mean((y0<138),10)>.38)&(ext>.3)
        root=select(morph(root,5),300,p8.expand(cs.astype('uint8'),20)>0)
        close=(dist(root)<86)&(ext>.16)
        hairs=select(((y1<119)|(y0<112))&close,22,dist(root)<12)
        core=select(morph(hairs,3),180,dist(root)<11)
        core|=root
        # Separate pink pupil and the cool iris from warm lashes, including the highlights.
        b,g,r=cv.split(base.astype('f'))
        tint=((b>g+6)&(b>r-28)&(y0>110)&(y0<245))|((r>g+36)&(b>g+12)&(y0>102))
        tint=select(morph(tint,5),1450,ext>.45)
        tint=fill(tint)
        guard=ramp((sm(tint,4)-.08)/.56)*ramp((sm(y0,3)-76)/31)
        iris=select(morph((r>g+50)&(b>g+14)&(y0>95),4),680,ext>.5)
        if not iris.any():return np.zeros_like(y0),np.zeros_like(y0),np.zeros_like(y0),i
        yy=np.arange(len(y0),dtype='f')[:,None]
        start=np.where(iris)[0].min()
        guard*=ramp((yy-start+44)/47)*ramp((sm(y0,3)-89)/45)
        guard=np.maximum(guard,grow(fill(iris),11,13))
        # Require existing lower-lid support and agreement from at least two donors.
        low=(yy>np.where(iris)[0].mean()+29)&(ext>.6)
        thin=low&(lin>.12)&(y1<178)
        secondary=select(morph(thin,2),48,(p8.expand(orig,4)>.15)&(shared>.16)&(y0<170),3800)
        a=np.maximum(grow(core,5,11),grow(secondary,2,7)*.72)*ext*(1-guard)*border
        a*=unit((sm(ext,8)-.1)/.42)
        return a,a,a,i
    if mode=='hair':
        # Thin connected strands only. Restrict replacement to shared runs in pale hair.
        y=gray(base);gy=gray(donor)
        evidence=(shared>.10)&(p8.expand(orig,12)>.085)
        possible=((lin>.115)|(orig>.12))&(dist(evidence)<17)&(q>.5)
        relevant=select(morph(possible,3),135,(detail>.43)&(dist(evidence)<7))
        a=grow(relevant,3,12)*border
        a*=unit((sm(y,7)-117)/64)*unit((sm(gy,6)-126)/58)
        a*=unit((55-delta)/31)*(.55+.45*sm(detail,6))
        a*=1-.85*unit((y-244)/9)*unit((244-gy)/32)*(1-p8.expand(orig,4))
        return a,a,a,i
    if mode=='bow':
        # Preserve pale, unmarked space between gold segments, even when H3 completes a lattice.
        b,g,r=cv.split(base.astype('f'));y=gray(base)
        gold=(r-b>12)&(y>92)&(y<240)&(r-g>4)&(orig>.08)
        metal=(b-r>55)&(b-g>4)&(y<230)
        metal=select(morph(metal,7),2200,cs)
        gold=select(morph(gold,2),75,(q>.67)&(D>.29))
        stable=(orig>.12)&(p8.expand(lin,4)>.12)
        jewel=grow(metal,4,13)*grow(stable|metal,6,6)*unit((q-.52)/.24)
        rim=grow(gold,1,5)*grow(stable,4,5)*unit((39-delta)/23)
        a=np.maximum(jewel*.82,rim*.7)*border
        protect=unit((y-218)/18)*unit((.14-orig)/.13)
        a*=1-protect
        a*=1-ramp((y-219)/24)*unit((y-sm(y,9)-3)/15)
        return a,a,a,i
    if mode=='chain':
        z=fill(select(morph(m,6),650))
        # A jewel can be included with its chain. Keep that separate material out of the link mask.
        b,g,r=cv.split(base.astype('f'))
        gem=select(morph((b-r>65)&(b-g>2),8),3700,z)
        a=grow(z,5,12)*border*(1-grow(gem,8,36))
        return a,a,a,i
    # Lower-resolution full-field tiles. Only admit small, reliable corrections on related edges.
    core=(v>.5)&(strength>.60)&(shared>.18)&(orig>.12)&(delta<24)&(q>.83)
    regions=select(morph(core,4),130,core)
    if len(masks):
        proposals=np.zeros_like(cs)
        for p,t in zip(parts,masks):
            if p['rank']>.15 and p['sam']>.72 and p['pixels']<120000:proposals|=t
        regions&=grow(proposals,2,8)>.2
    else:regions[:]=0
    keep=unit((gray(base)-222)/21)*(1-p8.expand(orig,3))
    a=grow(regions,2,7)*unit((39-delta)/19)*(1-keep)*border*.46
    return a,a,a,None
def result(k,mode,seed=81723):
    d=out(k);s=src(k)
    a,add,paint,part=boundary(k,mode,seed)
    write(d/'mask.png',a*255)
    save(d/'region.json',dict(seed=seed,selected=part,mode=mode,area=int((a>.01).sum())))
    print(k,mode,part,'pixels',int((a>.01).sum()),flush=True)
    return a,add,paint
if __name__=='__main__':
    for k,mode in [('key','whole'),('eye','eye'),('hair','hair'),('bow','bow')]:
        result(k,mode)
