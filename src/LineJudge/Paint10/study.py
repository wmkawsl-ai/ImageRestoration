"""Read the locked reference set, measure before/after changes and prepare visual evidence."""
import sys, os, math
from pathlib import Path
import cv2 as cv, numpy as np
HERE=Path(__file__).resolve().parent
os.environ.pop('PAINT09_LOWER',None)
sys.path[:0]=[str(HERE.parent/'Paint09'),str(HERE.parents[1]/'StrokeStudy')]
from settings import DATA,basecheck,R,V,P,read,save,sha,seeds,allboxes,PROJECT
from regions import src
from common import over,load,rgb,lum,solve,u,sat
from daniya_geometry import track
OUT=PROJECT/'runs/daniya-paint10'
PROOF=OUT/'review'
from transfer import boundary
from split_h3 import split
OLD=read(DATA/'paint10/withdrawn.json')
FOCUS=dict(eye='eye',leftEye='eye',key='whole',bow='bow',chain='chain',lowChain='chain',hair='hair',leftHair='hair')
ORDER=list(FOCUS)+[k for k in allboxes if k.startswith('tile')]
assert len(ORDER)==18 and set(ORDER)==set(allboxes)
PICK={k:(56983 if k in ('chain','lowChain','bow') else 81723) for k in FOCUS}
PALETTE=np.array([[0,0,0],[184,155,0],[98,75,229],[43,153,245],[230,143,123],[188,103,152],[170,178,179]],'uint8')
TYPES=['不变','新增或加深线','消失或减弱线','疑似移位或变宽','提亮','压暗','微差或色相变化']
def roi(k):
    x,y,n=allboxes[k]
    return np.s_[y:y+n,x:x+n]
def write(p,a,params=None):
    p.parent.mkdir(exist_ok=True,parents=True)
    assert OUT in p.resolve().parents
    assert cv.imwrite(str(p),a,params or [])
def size(a,w,h=None):
    return cv.resize(a,(w,h or round(a.shape[0]*w/a.shape[1])),interpolation=cv.INTER_AREA if w<a.shape[1] else cv.INTER_CUBIC)
def bounds(mask,extra=0):
    a,b,w,h=cv.boundingRect(mask.astype(np.uint8))
    if not w:return None
    return [max(0,a-extra),max(0,b-extra),min(mask.shape[1],a+w+extra),min(mask.shape[0],b+h+extra)]
def boxix(box):
    l,t,r,b=box
    return np.s_[t:b,l:r]
def protected():
    guard=load(V.with_name('patch-on-V8.png'))[:,:,3]>0
    assert guard.sum()==307
    boxes=read(DATA/'regression.json')
    for k in ['bow','key']:
        for tag,(x,y,r,b) in boxes[k].items():
            if tag!='tip':guard[roi(k)][y:b,x:r]=True
    for k in ['eye','leftEye']:
        b,g,r=cv.split(rgb(src(k)/'base.png').astype('f'))
        m=((r>g+50)&(b>g+14)&(g>60)).astype('uint8')
        _,lab,stats,_=cv.connectedComponentsWithStats(m)
        guard[roi(k)][lab==(1+stats[1:,-1].argmax())]=True
    return guard
def traces(k):
    if k not in OLD:return
    z=read(DATA/'review'/(k+'.json'))
    for a in OLD[k]['denied']:
        p=track(a,allboxes[k][2])
        yield a['id'],a['seed'],p,z['removed'][a['id']]
def label(im,t,x,y,size=.52):
    for color,w in [((255,255,255),3),((44,33,35),1)]:
        cv.putText(im,t,(x,y),cv.FONT_HERSHEY_SIMPLEX,size,color,w,cv.LINE_AA)
def guide(im,x0,y0,scale,step=100):
    h,w=im.shape[:2]
    for q in range(math.ceil(x0/step)*step,int(x0+w/scale),step):
        x=round((q-x0)*scale)
        label(im,str(q),x,16,.43);label(im,str(q),x,h-5,.43)
    for q in range(math.ceil(y0/step)*step,int(y0+h/scale),step):
        y=round((q-y0)*scale)
        label(im,str(q),3,y,.43);label(im,str(q),w-31,y,.43)
    return im
def panel(images,names,w,box,guides=False):
    result=[]
    for m,title in zip(images,names):
        im=size(m[boxix(box)],w)
        if guides:guide(im,box[0],box[1],w/(box[2]-box[0]),100 if w/(box[2]-box[0])<1.4 else 50)
        result.append(cv.copyMakeBorder(im,24,0,0,2,cv.BORDER_CONSTANT,value=(245,245,242)))
        label(result[-1],title,8,17)
    return np.vstack([np.hstack(result[i:i+2]) for i in range(0,len(result),2)])
def change_classes(a,b,za,zb,ca,cb):
    # A paired light/dark edge is only a change proposal, never proof of stroke identity.
    v=lum(a).astype('f');w=lum(b).astype('f')
    def relief(t):
        return cv.morphologyEx(t,cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(17,17)))
    p=relief(v);q=relief(w)
    ink1=lum(ca).astype('f')-v;ink2=lum(cb).astype('f')-w
    delta=w-v
    d=zb.astype('f')-za
    add=(delta<-6)&((q-p>6)|(ink2-ink1>7)|((d>20)&(q>7)))
    erase=(delta>6)&((p-q>6)|(ink1-ink2>7)|((d<-20)&(p>7)))
    def near(x):return cv.dilate(x.astype('uint8'),cv.getStructuringElement(cv.MORPH_ELLIPSE,(19,19)))>0
    pair=(add&near(erase))|(erase&near(add))
    tag=np.where(np.any(a!=b,2),6,0).astype('uint8')
    tag[delta>5]=4;tag[delta<-5]=5;tag[add]=1;tag[erase]=2;tag[pair]=3
    return tag
def layers():
    basecheck()
    b=rgb(V)
    c=rgb(V.with_name('original-color.png'))
    z=load(V.with_name('original-ink.png'))
    patch=load(V.with_name('inlay.png'))
    for y in range(0,len(b),192):
        i=slice(y,y+192)
        assert np.array_equal(over(over(c[i],z[i]),patch[i]),b[i])
        m=patch[i,:,3]>0
        if m.any():
            a=255*(1-(1-z[i,:,3]/255.)*(1-patch[i,:,3]/255.))
            z[i][m]=solve(c[i],b[i],a)[m]
        assert np.array_equal(over(c[i],z[i]),b[i])
    return b,c,z

def donor(k,seed):
    n=allboxes[k][-1]
    s=src(k)
    aligned=rgb(s/f'{seed}-aligned.png')
    c,z=split(aligned,255-load(s/f'{seed}-line.png',0))
    assert np.array_equal(over(c,z),aligned)
    a=z[:,:,3:].astype('f')/255
    pres=size(np.dstack((z[:,:,:3]*a,a)),n)
    return size(c,n),pres[:,:,:3],sat(pres[:,:,3])

def put(c,z,d,w):
    """BGR in memory. Independent old ink attenuation, new ink gain and fill."""
    col,prem,a=d
    erase,add,paint=cv.split(w)
    newc=u(c+(col.astype('f')-c)*paint[:,:,None])
    retained=np.minimum((z[:,:,3].astype('f')/255)*(1-erase),1-add*a)
    alpha=retained+add*a
    color=u((z[:,:,:3]*retained[:,:,None]+prem*add[:,:,None])/np.maximum(alpha[:,:,None],1.e-7))
    newz=np.dstack((color,u(255*alpha)))
    static=(erase==0)&(add==0)
    newz[static]=z[static]
    return newc,newz

def audit_windows():
    clean,ca,za=layers()
    H,W=clean.shape[:2]
    tag=np.zeros((H,W),'uint8');cover=tag.copy();union=tag.copy()
    stats={};prior={}
    guard=protected()
    for k in ORDER:
        ix=roi(k);x,y,n=allboxes[k];base=clean[ix];s=src(k)
        assert np.array_equal(base,rgb(s/'base.png'))
        if k.startswith('tile'):cover[ix]+=1
        candidates=[];cue=[];sources={};scores={}
        digest=read(s.parent/'outputs.json')['images']
        for a in seeds:
            raw=sha(s/(str(a)+'.png'))
            assert raw==digest[f'{k}/{a}']
            im=s/f'{a}-aligned.png';ink=s/f'{a}-line.png'
            aligned=rgb(im)
            candidates.append(size(aligned,n))
            prob=255-load(ink,0)
            cue.append(cv.dilate(prob,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))>40)
            sources[str(a)]=dict(raw=raw,color=sha(im),line=sha(ink))
            scores[a]=float(cv.absdiff(size(base,256),size(aligned,256)).mean())
        mode=FOCUS.get(k,'field')
        seed=PICK.get(k,min(scores,key=scores.get))
        e,a,p,i=boundary(k,mode,seed)
        gate=u(255*sat(size(cv.merge((e,a,p)),n)))
        gate[guard[ix]]=0
        write(PROOF/'gates'/(k+'.png'),gate)
        weight=gate.max(axis=2)
        active=weight>0
        evidence=size(np.sum(cue,axis=0).astype('uint8')*80,n)
        write(PROOF/(k+'-votes.png'),evidence)
        props=read(R/k/'parts.json')
        entry=dict(x=x,y=y,side=n,seed=seed,mode=mode,candidates=sources,colorError=scores,
          selected=int(active.sum()),SAM=len(props['parts']),region=i,supportAtLeastTwo=int(((evidence>=155)&active).sum()),
          votes=sha(R/k/'votes.png'),gate=sha(PROOF/'gates'/(k+'.png')))
        for code,origin,path,why in traces(k):
            pts=np.unique(np.rint(path).astype(int),axis=0)
            v=weight[pts[:,1],pts[:,0]]
            prior[code]=dict(window=k,seed=origin,reason=why,sites=len(v),proposed=int((v>0).sum()))
        stats[k]=entry
        box=entry['box']=bounds(active,30)
        print(k,seed,box,flush=True)
        if box is None:continue
        cb,zb=put(ca[ix],za[ix],donor(k,seed),gate.astype('f')/255)
        end=over(cb,zb)
        mask=change_classes(base,end,za[ix][:,:,3],zb[:,:,3],ca[ix],cb)
        entry['changedByClass']=np.bincount(mask.ravel(),minlength=len(TYPES)).tolist()
        win=weight>union[ix];tag[ix][win]=mask[win];union[ix][win]=weight[win]
        if k=='eye':box=[80,200,872,688]
        if k=='leftEye':box=[0,210,800,640]
        if k in ('hair','leftHair','bow'):box=[0,0,n,n]
        tinted=base.copy()
        hits=mask>0
        tinted[hits]=u(.21*tinted[hits]+.79*PALETTE[mask[hits]])
        overlay=end.copy()
        for code,_,path,_ in traces(k):
            pt=np.rint(path).astype('int32')
            cv.polylines(overlay,[pt],False,(18,99,237),2,cv.LINE_AA)
            label(overlay,code,*pt[-1],.48)
        sheet=panel([base,overlay,*candidates,tinted],['V8.1','proposal / withdrawn',*map(str,seeds),'changes'],min(520,box[2]-box[0]),box,False)
        write(PROOF/(k+'.jpg'),sheet,[cv.IMWRITE_JPEG_QUALITY,94])
        if k in FOCUS:
            guideview=panel([base,end],['V8.1',f'{seed} / before review'],min(780,box[2]-box[0]),box,True)
            write(PROOF/(k+'-coords.jpg'),guideview,[cv.IMWRITE_JPEG_QUALITY,96])
    assert np.all(cover>0)
    assert not tag[guard].any()
    write(PROOF/'change.png',tag)
    write(PROOF/'categories.png',PALETTE[tag])
    save(OUT/'inventory.json',dict(base=sha(V),windows=stats,types=TYPES,totals=np.bincount(tag.ravel()).tolist(),coverage=int((cover>0).sum())))
    save(PROOF/'previous.json',prior)
if __name__=='__main__':audit_windows()
