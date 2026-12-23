"""Paint13: preserve registered H3 RGB, change only reviewed regions of Qliuying."""
from pathlib import Path
import sys
import cv2 as cv
import numpy as np

HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE.parent/'Paint11'))
from blocks import source, DONORS, rgb, load, read, write, digest, fingerprint, save, require, u, over, split
from paint import polygon
from execution import layered, verify_psd, preview

cv.setNumThreads(1)
cv.ocl.setUseOpenCL(False)
DIM=(1664,1568)
N=1024
S=DIM[1]/N
NATIVE=(round(DIM[0]/S),N)
EXPECTED='e9fedcd830a6399c1e4437e38a9b8d7604676f90526fb5d71a0b4a614b41ecb5'

def inputs(out):
    p10=out.parent/'Qliuying-Paint10'
    job,data,pins=source(p10)
    require(data['source']==EXPECTED and data['size']==list(DIM) and job==out.parent/'Qliuying',
            'This review is specific to Qliuying')
    require(data['boxes']=={'tile000':[0,0,1568],'tile001':[96,0,1568],
                            'detail00':[278,618,940]},'Unexpected registration grid')
    other=out.parent/'Qliuying-Paint12/final'
    p12=digest(other/'result.png')
    require(read(other/'audit.json')['files']['result.png']==p12,'Paint12 reference mismatch')
    meta=dict(source=data['source'],cache=fingerprint(data),paint10=pins,
              paint12=p12,grid=data['boxes'],sources=DONORS)
    meta['binding']=fingerprint(meta)
    return job,p10,other,meta

class Canvas:
    """Decision paths are in the native 1024px left window. Both outputs resample just once."""
    def __init__(self,job,p10,grid,native):
        self.job=job
        self.p10=p10
        self.grid=grid
        self.native=native
        self.w,self.h=NATIVE if native else DIM
        self.scale=self.h/N
        self.cache={}

    def take(self,key):
        if key not in self.cache:
            if key in ('V8','P10','src'):
                d=self.job/'base' if key=='V8' else self.p10/'final'
                name='merged' if key=='V8' else 'result'
                raw=rgb(self.job/'source.png') if key=='src' else rgb(d/(name+'.png'))
                if key=='src':
                    ink=np.zeros(raw.shape[:2],np.uint8)
                else:
                    ink=load(d/'ink.png')[:,:,3]
                def rescale(a):
                    if a.shape[:2]==(self.h,self.w):
                        return a
                    if key!='src':
                        return cv.resize(a,(self.w,self.h),interpolation=cv.INTER_AREA)
                    return cv.resize(a,(self.w,self.h),interpolation=cv.INTER_CUBIC)
                item=rescale(raw),rescale(ink),np.ones((self.h,self.w),bool)
            else:
                win,seed=DONORS[key]
                x,y,n=self.grid[win]
                base=self.job/'candidates'/win
                raw=rgb(base/f'{seed}-aligned.png')
                hint=255-load(base/f'{seed}-line.png',0)
                require(raw.shape==(N,N,3) and hint.shape==(N,N),key)
                if self.native and x==0 and y==0:
                    def project(a):
                        return cv.copyMakeBorder(a,0,0,0,self.w-N,cv.BORDER_REPLICATE)
                    support=np.zeros((self.h,self.w),bool)
                    support[:,:N]=True
                elif self.native:
                    yy,xx=np.indices((self.h,self.w),dtype='f')
                    mx=((xx+.5)*S-x)*N/n-.5
                    my=((yy+.5)*S-y)*N/n-.5
                    # The 1087th pixel covers the fractional canvas edge.
                    support=(mx>=-.5)&(mx<N)&(my>=-.5)&(my<N)
                    def project(a):
                        return cv.remap(a,mx,my,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
                else:
                    support=np.zeros((self.h,self.w),bool)
                    support[y:y+n,x:x+n]=True
                    def project(a):
                        return cv.copyMakeBorder(cv.resize(a,(n,n),interpolation=cv.INTER_CUBIC),
                            y,self.h-y-n,x,self.w-x-n,cv.BORDER_REPLICATE)
                item=project(raw),project(hint),support
            self.cache[key]=item
        return self.cache[key]

    def guide(self,rects,keys,zoom=1):
        # Same absolute positions for each column. Missing candidate support shown in gray.
        bands=[]
        for l,t,r,b in rects:
            row=[]
            for key in keys:
                a,_,m=self.take(key)
                part=a[t:b,l:r].copy()
                part[~m[t:b,l:r]]=210
                strip=cv.resize(part,None,fx=zoom,fy=zoom,interpolation=cv.INTER_NEAREST)
                strip=cv.copyMakeBorder(strip,22,2,2,2,cv.BORDER_CONSTANT,value=(48,45,36))
                cv.putText(strip,f'{key}  {l},{t}',(4,15),cv.FONT_HERSHEY_SIMPLEX,.43,(225,234,238),1,cv.LINE_AA)
                row.append(strip)
            bands.append(np.hstack(row))
        return np.vstack(bands)

def prepare(out):
    job,p10,_,meta=inputs(out)
    require(not out.exists(),'Choose a fresh run')
    (out/'evidence').mkdir(parents=True)
    native=Canvas(job,p10,meta['grid'],True)
    views={
        'face':native.guide([(222,486,462,668),(562,460,802,642),(610,670,850,830)],
                              ['src','Lb','Lc','Rb','Dc'],1),
        'mouth':native.guide([(398,600,658,804),(201,829,461,1024),(597,829,857,1024)],
                             ['src','Lb','Lc','Rb','V8']),
        'right':native.guide([(875,26,1087,515),(875,515,1087,1024)],['src','Lb','Rb','Rc','Ra'])}
    for name,img in views.items():
        write(out/'evidence'/(name+'.png'),img)
    save(out/'inputs.json',meta)
    print('Bound inputs',meta['binding'])

def seam(native,spec):
    # Find a single top-to-bottom path in a reviewed narrow corridor to the right of the face.
    a=native.take('Lb')[0]
    b=native.take(spec['right'])[0]
    knots=np.asarray(spec['route'],dtype='f')
    require(knots.ndim==2 and knots.shape[1]==2 and knots[0,0]==0 and knots[-1,0]==N-1
            and (np.diff(knots[:,0])>0).all() and np.isfinite(knots).all(),'Route')
    center=np.interp(np.arange(N),knots[:,0],knots[:,1])
    left,right=865,1015
    cut=np.s_[:,left:right]
    diff=cv.absdiff(a[cut],b[cut]).astype('f').mean(2)
    cost=cv.GaussianBlur(diff,(7,7),1.25)
    for frame in (a,b):
        gray=cv.cvtColor(frame[cut],cv.COLOR_BGR2GRAY)
        grad=cv.morphologyEx(gray,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8))
        cost+=.21*grad
    dist=np.abs(np.arange(left,right)[None,:]-center[:,None])
    cost+=.13*dist+np.maximum(dist-30,0)*5.
    prev=cost[0].copy()
    links=np.zeros_like(cost,dtype=np.int8)
    for y in range(1,N):
        padded=np.pad(prev,1,constant_values=1.e8)
        choices=np.stack([padded[:-2]+.9,padded[1:-1],padded[2:]+.9])
        links[y]=choices.argmin(0)-1
        prev=cost[y]+choices.min(0)
    path=np.empty(N,np.int32)
    path[-1]=prev.argmin()
    for i in range(N-1,0,-1):
        path[i-1]=path[i]+links[i,path[i]]
    return path+left

def stitch(canvas,path,spec):
    left,li,lok=canvas.take('Lb')
    right,ri,rok=canvas.take(spec['right'])
    y=(np.arange(canvas.h)+.5)/canvas.scale-.5
    col=np.interp(y,np.arange(N),path)
    x=(np.arange(canvas.w,dtype='f')+.5)/canvas.scale-.5
    v=np.clip(.5+(x[None,:]-col[:,None])/(2*spec['soft']),0,1).astype('f')
    v=v*v*(3-2*v)
    require(not ((v<1)&~lok).any() and not ((v>0)&~rok).any(),'Missing edge support')
    full=u(left.astype('f')+(right.astype('f')-left)*v[:,:,None])
    ink=u(li.astype('f')+(ri.astype('f')-li)*v)
    return full,ink,v

def mask(canvas,row):
    # Curves have a zero-based pixel-center convention in the left window.
    vertices=polygon(row['path'])
    require((vertices>=0).all() and (vertices<np.array(NATIVE)).all(),row['id'])
    path=(vertices+.5)*canvas.scale-.5
    sigma=row['feather']*canvas.scale
    pad=int(4*sigma+6)
    l,t=np.maximum(np.floor(path.min(0)).astype(int)-pad,0)
    r,b=np.minimum(np.ceil(path.max(0)).astype(int)+pad+1,(canvas.w,canvas.h))
    m=np.zeros((b-t,r-l),np.uint8)
    cv.fillPoly(m,[np.int32(np.rint((path-[l,t])*16))],255,cv.LINE_AA,shift=4)
    blurred=cv.GaussianBlur(m.astype('f')/255,(0,0),sigma)
    return np.s_[t:b,l:r],blurred

def roi(canvas,box):
    l,t,r,b=np.rint(np.float64(box)*canvas.scale).astype(int)
    return np.s_[t:b,l:r]

def apply(canvas,spec,path):
    start,ink,weight=stitch(canvas,path,spec)
    frame=start.copy()
    used=np.zeros(weight.shape,np.uint8)
    rows=[]
    for k,row in enumerate(spec['edits'],1):
        src,hint,valid=canvas.take(row['from'])
        idx,m=mask(canvas,row)
        require(np.all(valid[idx][m>0]),'Outside reference '+row['id'])
        a=frame[idx].astype('f')
        insert=src[idx].astype('f')
        extra={}
        if row['type']=='mark':
            # Exclude light JPEG background around the solid, curved expression marks.
            m*=np.clip((251-insert.min(2))/14,0,1)
        elif row['type']=='tone':
            probe=roi(canvas,row['probe'])
            offset=(np.median(src[probe],axis=(0,1))-np.median(frame[probe],axis=(0,1)))*row['gain']
            b,g,r=cv.split(a)
            m*=np.clip((r-b-53)/38,0,1)*np.clip((r-209)/32,0,1)
            insert=a+offset
            extra['offsetRGB']=offset[::-1].tolist()
        else:
            require(row['type']=='patch',row['id'])
        if row['type']!='tone':
            z=ink[idx]
            z[:]=u(z+(hint[idx].astype('f')-z)*m)
        new=u(a+(insert-a)*m[:,:,None])
        different=np.any(new!=a,2)
        count=int(different.sum())
        require(count>0,'No contribution '+row['id'])
        used[idx][m>0]=k
        frame[idx]=new
        rows.append(dict(id=row['id'],changed=count,**extra))
    main=canvas.take('Lb')[0]
    change=np.any(frame!=start,2)
    require(not np.any(change&(used==0)),'Outside decision set')
    for label,box,_ in spec['preserve']:
        sl=roi(canvas,box)
        require(np.array_equal(main[sl],frame[sl]),'Protected area changed '+label)
    left=np.s_[:,:canvas.h]
    mismatch=np.any(frame[left]!=main[left],2)
    require(not np.any(mismatch&((weight[left]==0)&(used[left]==0))),'Left image drift')
    rate=1.-float(mismatch.mean())
    return dict(before=start,result=frame,hint=ink,edits=used,seam=u(weight*255),
                changes=change.astype(np.uint8)*255),dict(corrections=rows,corrected=int(change.sum()),
                protectedChanges=0,outsideChanges=0,unchangedLeftRatio=rate,
                actualEdgeWidth=canvas.w-canvas.h,subpixelMix=int(((weight>0)&(weight<1)).sum()))

def compute(out):
    job,p10,p12,meta=inputs(out)
    require(read(out/'inputs.json')==readable(meta),'Source identity changed')
    spec=read(out/'review.json')
    require(spec['binding']==meta['binding'] and spec['main']=='Lb' and spec['right'] in ('Ra','Rb','Rc'),
            'Unexpected review or candidate')
    require(spec['edgeNote'] and 0<spec['soft']<=7 and len(spec['edits'])<255 and
            len({s['id'] for s in spec['edits']})==len(spec['edits']) and
            all(s['note'] and s['label'] and .1<=s['feather']<=12 for s in spec['edits']),'Invalid review')
    small=Canvas(job,p10,meta['grid'],True)
    big=Canvas(job,p10,meta['grid'],False)
    path=seam(small,spec)
    native,small_stats=apply(small,spec,path)
    full,big_stats=apply(big,spec,path)
    require(np.array_equal(small.take('Lb')[0][:,:N],rgb(job/'candidates/tile000/56983-aligned.png')),
            'Native image scaled')
    return job,p12,spec,native,full,small_stats,big_stats,path

def readable(meta):
    return {**meta,'sources':{k:list(v) for k,v in meta['sources'].items()}}
