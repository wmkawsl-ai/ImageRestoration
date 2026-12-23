"""H3-first Paint13 replay for the original Daniya portrait, using its archived candidates."""
import argparse
import json
import shutil
from pathlib import Path
import cv2 as cv
import numpy as np

from restore import (HERE, read, save, rgb, load, digest, fingerprint, require, u, over, split,
                     polygon, verify_psd, layered, write)
ROOT=HERE.parents[2]
DATA=ROOT/'data/daniya'
CACHE=ROOT/'runs/daniya'
P10=ROOT/'runs/daniya-paint10/Final'
SOURCE=DATA/'original.jpg'
PLATE=DATA/'base/merged.png'
REF=P10/'Daniya-Paint10.png'
INVENTORY=P10/'inventory.json'
SEEDS={'a':81723,'b':56983,'c':31037}
W,H=3544,7680
T=1984
K=1024/T
NATIVE=(round(W*K),round(H*K))
GRID={f'tile{i}{j}':(1560*j,1424*i,T) for i in range(5) for j in range(2)}
FOCUS=('leftEye','eye','leftHair','hair','key','bow','chain','lowChain')
CV=read(INVENTORY)['windows'] if INVENTORY.is_file() else {}
BOX={key:(r['x'],r['y'],r['side']) for key,r in CV.items()}
cv.setNumThreads(3)

def where(key):
    if key in ('eye','hair','bow','key'):
        return DATA/'references'/key
    return (CACHE/'extra' if key=='lowChain' else CACHE)/key

def identity():
    require(bool(CV),'Daniya replay requires the local candidate archive. See docs/LineJudge/README.md.')
    require(digest(DATA/'base/original-ink.png')=='cbce7389197bcb1fa01d416d4c8a4ff9ef6fcf5dc3098052166ae8af23514c2b','Alpha mismatch')
    jpg=digest(SOURCE)
    require(jpg=='8f90ecedd961d43ca58eec270f80b3c29fa89ca2bc6fa552399d4572e89ad25e','Wrong portrait')
    require(digest(INVENTORY)=='8531ffb3ae111ff0f03cd59c89e56696679f20c67d85000269a66e970b20040d','Candidate list changed')
    require(digest(REF)=='168a2928554729d7eee63325eaf4dc91d644cd5abe895c54f7e1d32f16d81461','Paint10 master changed')
    require(digest(PLATE)==read(INVENTORY)['base']==read(DATA/'base/verification.json')['v81_sha256'],'V8.1 mismatch')
    require(set(BOX)==set(GRID)|set(FOCUS) and all(BOX[k]==v for k,v in GRID.items()),'Grid mismatch')
    for key,item in CV.items():
        for s in SEEDS.values():
            checks=item['candidates'][str(s)]
            for field,post in [('raw',''),('color','-aligned'),('line','-line')]:
                f=where(key)/f'{s}{post}.png'
                require(digest(f)==checks[field],str(f))
    obj=dict(source=jpg,base=digest(PLATE),inventory=digest(INVENTORY),reference=digest(REF),
             boxes={k:list(v) for k,v in BOX.items()},seeds=SEEDS)
    obj['binding']=fingerprint(obj)
    return obj

def candidate(tag):
    key,letter=tag.split('/')
    pre=where(key)/str(SEEDS[letter])
    im=rgb(str(pre)+'-aligned.png')
    hint=255-load(str(pre)+'-line.png',0)
    require(im.shape==(1024,1024,3) and hint.shape==im.shape[:2],tag)
    return im,hint

def resize(a,w,h=None):
    if h is None:h=w
    if a.shape[:2]==(h,w):return a
    return cv.resize(a,(w,h),interpolation=cv.INTER_AREA if w<a.shape[1] else cv.INTER_CUBIC)

def label(im,text):
    strip=cv.copyMakeBorder(im,24,1,1,1,cv.BORDER_CONSTANT,value=(44,39,34))
    cv.putText(strip,text,(8,17),cv.FONT_HERSHEY_SIMPLEX,.48,(239,236,233),1,cv.LINE_AA)
    return strip

def prepare(out,src):
    require(src and digest(src)==digest(SOURCE),'The uploaded image differs from the archive')
    meta=identity()
    require(not out.exists(),'Fresh directory required')
    folder=out/'evidence'
    folder.mkdir(parents=True)
    orig=rgb(SOURCE)
    for i,keys in enumerate([[f'tile{r}{j}' for j in (0,1)] for r in range(5)]+[FOCUS[j:j+2] for j in range(0,8,2)]):
        panels=[]
        for key in keys:
            x,y,n=BOX[key]
            ref=orig[y//4:(y+n)//4,x//4:(x+n)//4]
            strip=[label(resize(ref,326),key+'  /  JPG')]
            for code,seed in SEEDS.items():
                strip.append(label(resize(candidate(key+'/'+code)[0],326),f'{code}  /  {seed}'))
            panels.append(np.hstack(strip))
        write(folder/f'{i}.jpg',np.vstack(panels))
    save(out/'inputs.json',meta)
    print(meta['binding'],NATIVE)

def find_cut(a,b,center):
    """Minimum-cost connected path in a common overlap, computed at H3 scale."""
    h,w=a.shape[:2]
    x=np.arange(w,dtype='f')
    delta=cv.absdiff(a[:,:,:3],b[:,:,:3]).astype('f').mean(2)
    cost=cv.GaussianBlur(delta,(9,9),1.65)
    for t in (a,b):
        y=cv.cvtColor(t,cv.COLOR_BGRA2GRAY)
        grad=cv.morphologyEx(y,cv.MORPH_GRADIENT,np.ones((3,3),np.uint8))
        cost+=.18*grad
    dist=abs(x-center*w)
    cost+=.036*dist+np.maximum(0,dist-.24*w)*.35
    cost[:, :17]=cost[:, -17:]=1e7
    prev=cost[0].copy()
    links=np.zeros((h,w),np.int8)
    for i in range(1,h):
        border=np.pad(prev,1,constant_values=1e9)
        paths=np.stack((border[:-2]+1,border[1:-1],border[2:]+1))
        links[i]=paths.argmin(0)-1
        prev=cost[i]+paths.min(0)
    p=np.empty(h,np.int32)
    p[-1]=prev.argmin()
    for i in range(h-1,0,-1):
        p[i-1]=p[i]+links[i,p[i]]
    require(p.min()>14 and p.max()<w-14,'Cut too close to tile edge')
    return p

def stitch(spec,cuts,small):
    w,h=NATIVE if small else (W,H)
    ratio=K if small else 1
    n=round(T*ratio)
    anchor=w-n
    out=np.empty((h,w,4),np.uint8)
    def join(a,b,index):
        h1,w1=a.shape[:2]
        require(a.shape==b.shape,'Grid coverage')
        if small:
            cuts[index]=(find_cut(a,b,spec['center'][index]),w1)
        p,span=cuts[index]
        path=np.interp((np.arange(h1)+.5)*len(p)/h1-.5,np.arange(len(p)),p)
        x=(np.arange(w1,dtype='f')+.5)*span/w1-.5
        v=np.clip(.5+(x[None,:]-path[:,None])/(2*spec['soft']),0,1).astype('f')
        v=(v*v*(3-2*v))[:,:,None]
        return u(a+(b.astype('f')-a)*v)
    bottom=0
    for i in range(5):
        top=round(i*1424*ratio)
        def part(j):
            name=f'{i}{j}'
            return resize(np.dstack(candidate('tile'+name+'/'+spec['tiles'][name][0])),n)
        l,r=part(0),part(1)
        row=np.empty((n,w,4),np.uint8)
        row[:,:anchor]=l[:,:anchor]
        row[:,anchor:n]=join(l[:,anchor:n],r[:,:n-anchor],i)
        row[:,n:]=r[:,n-anchor:]
        if i:
            cross=bottom-top
            require(cross>0,'Uncovered horizontal band')
            a,b=out[top:bottom],row[:cross]
            row[:cross]=join(a.swapaxes(0,1),b.swapaxes(0,1),4+i).swapaxes(0,1)
        out[top:top+n]=row
        bottom=top+n
    require(bottom==h,'Incomplete height')
    return out

def roi(coords,factor):
    x,y,r,b=np.rint(np.array(coords)*factor).astype(int)
    return np.s_[y:b,x:r]

def apply(spec,image,small):
    out=image.copy()
    h,w=out.shape[:2]
    used=np.zeros((h,w),np.uint8)
    ratio=K if small else 1
    s=4*ratio
    stats=[]
    cache={}
    for i,row in enumerate(spec['edits'],1):
        tag=row['from']
        if tag not in cache:
            if tag=='V8':
                path,inkpath=PLATE,DATA/'base/original-ink.png'
                donor=np.dstack((resize(rgb(path),w,h),resize(load(inkpath)[:,:,3],w,h)))
                x=y=0
            else:
                x,y,n=np.rint(np.array(BOX[tag.split('/')[0]])*ratio).astype(int)
                donor=resize(np.dstack(candidate(tag)),n)
            cache[tag]=(donor,x,y)
        donor,x,y=cache[tag]
        v=(polygon(row['path'])+.5)*s-.5
        sigma=row['feather']*s
        pad=int(4*sigma)+4
        l,t=np.maximum(np.floor(v.min(0)).astype(int)-pad,0)
        r,b=np.minimum(np.ceil(v.max(0)).astype(int)+pad,(w,h))
        idx=np.s_[t:b,l:r]
        m=np.zeros((b-t,r-l),np.uint8)
        cv.fillPoly(m,[np.int32(np.rint((v-[l,t])*16))],255,cv.LINE_AA,shift=4)
        m=cv.GaussianBlur(m.astype('f')/255,(0,0),sigma)
        yy,xx=np.nonzero(m>0)
        require(xx.min()+l>=x and yy.min()+t>=y and xx.max()+l<x+donor.shape[1]
                and yy.max()+t<y+donor.shape[0],row['id']+' outside donor')
        patch=donor[np.clip(np.arange(t,b)-y,0,donor.shape[0]-1)[:,None],
                    np.clip(np.arange(l,r)-x,0,donor.shape[1]-1)[None,:]]
        a=out[idx]
        change=u(a+(patch.astype('f')-a)*m[:,:,None])
        count=int(np.any(change[:,:,:3]!=a[:,:,:3],2).sum())
        require(count>0,'No effect '+row['id'])
        used[idx][m>0]=i
        a[:]=change
        stats.append(dict(id=row['id'],changed=count))
    diff=np.any(image[:,:,:3]!=out[:,:,:3],2)
    require(not (diff & (used==0)).any(),'Drift outside decisions')
    for name,box in spec['protect'].items():
        require(not diff[roi(box,s)].any(),name+' protected')
    return out,used,dict(changed=int(diff.sum()),kept=round(1-float(diff.mean()),7),
                         outsideChanges=0,protectedChanges=0,corrections=stats)

def compute(root,small_only=False):
    spec=read(root/'review.json')
    require(identity()==read(root/'inputs.json') and spec['binding']==read(root/'inputs.json')['binding'],'Stale input')
    require(set('tile'+i for i in spec['tiles'])==set(GRID) and set(spec['focus'])==set(FOCUS)
            and len(spec['center'])==9 and 0<spec['soft']<15,'Review not complete')
    require(len({i['id'] for i in spec['edits']})==len(spec['edits'])<255
            and all(i['note'] and 0<i['feather']<=10 for i in spec['edits']),'Invalid corrections')
    cuts={}
    raw=stitch(spec,cuts,True)
    native,regions,ns=apply(spec,raw,True)
    if small_only:
        path=root/'trial'
        path.mkdir(exist_ok=True)
        write(path/'preview.png',resize(native[:,:,:3],920,1994))
        write(path/'native.png',native[:,:,:3])
        write(path/'before.png',raw[:,:,:3])
        print(ns)
        return
    big=stitch(spec,cuts,False)
    full,regions,fs=apply(spec,big,False)
    return spec,raw[:,:,:3],native[:,:,:3],big[:,:,:3],full,regions,ns,fs,cuts

def comparison(before,after):
    jpg=rgb(SOURCE)
    old=rgb(REF)
    rows=[]
    for box in [[198,411,696,667],[289,800,538,1049],[235,1110,733,1338],[376,1250,625,1607]]:
        panels=[]
        for name,im,s in [('JPG',jpg,1),('Paint10',old,4),('Paint13',after,4)]:
            patch=im[roi(box,s)]
            panels.append(label(resize(patch,498,round(498*patch.shape[0]/patch.shape[1])),name))
        rows.append(np.hstack(panels))
    def metrics(im):
        d=resize(im,886,1920).astype('f')-jpg
        return dict(mae=round(float(np.abs(d).mean()),4),biasRGB=d.mean((0,1),dtype=np.float64)[::-1].round(4).tolist())
    return np.vstack(rows),dict(Paint10=metrics(old),stitched=metrics(before),Paint13=metrics(after))

def render(root):
    review=digest(root/'review.json')
    spec,raw,native,big,full,regions,ns,fs,cuts=compute(root)
    print('Rendered',ns['kept'],fs['kept'],flush=True)
    master=np.ascontiguousarray(full[:,:,:3])
    sheet,metrics=comparison(big,master)
    changes=np.any(big!=master,2).astype(np.uint8)*255
    require(cv.countNonZero(changes)==fs['changed'] and not changes[regions==0].any(),'Correction mask mismatch')
    # Only the already reviewed RGB enters the two-layer export.
    color,ink=split(master,full[:,:,3])
    require(np.array_equal(over(color,ink),master),'Recomposition error')
    require(digest(root/'review.json')==review,'Changed review')
    data=dict(result=master,ink=ink,color=color,native=native,stitched=raw,stitched4=big,preview=resize(master,886,1920),
              compare=sheet,changes=changes,regions=regions)
    report=dict(binding=spec['binding'],sourceSHA256=digest(SOURCE),reviewSHA256=review,size=[W,H],
                nativeSize=list(NATIVE),native=ns,canvas=fs,metrics=metrics,layerRoundTrip=True,
                seams=[dict(index=i,span=span,minimum=int(p.min()),maximum=int(p.max()),
                            hash=fingerprint(p.tolist())) for i,(p,span) in sorted(cuts.items())])
    return data,report

def page(folder,report):
    meta=dict(review=read(folder/'review.json'),kept=report['canvas']['kept'])
    content=(HERE/'daniya.html').read_text(encoding='utf8')
    return content.replace('/*DATA*/{}',json.dumps(meta,ensure_ascii=False).replace('<',r'\u003c'))

def run(args):
    root=args.root.resolve()
    if args.action=='prepare':
        prepare(root,args.original)
        return
    if args.action=='draft':
        compute(root,True)
        return
    stage,final=root/'stage',root/'final'
    checking=args.action=='check'
    trial=args.action=='trial'
    require(checking or not final.exists(),'Published result already exists')
    folder=final if checking else stage
    data,report=render(root)
    if trial:
        folder.mkdir(exist_ok=True)
        shutil.copyfile(root/'review.json',folder/'review.json')
    require(digest(folder/'review.json')==digest(root/'review.json')==report['reviewSHA256'],'Stale decisions')
    for name,im in data.items():
        p=folder/(name+'.png')
        if trial:
            write(p,im)
        require(np.array_equal(load(p),im),'Replay mismatch '+name)
    report['files']={k+'.png':digest(folder/(k+'.png')) for k in data}
    report['trialHash']=fingerprint(report)
    print('Trial',report['trialHash'],report['metrics'],flush=True)
    if trial:
        save(root/'trial.json',report)
        return
    require(read(root/'trial.json')==report,'Stale trial')
    if checking:
        note=read(folder/'audit.json')['visualReview']
    else:
        require(args.seen==report['trialHash'] and args.note and args.note.strip(),'Review the full trial first')
        note=args.note
        (folder/'index.html').write_text(page(folder,report),encoding='utf8')
        layered.export(folder,'result')
    verify_psd(folder/'result.psd',data)
    require(read(folder/'psd.json')['sha256']==digest(folder/'result.psd'),'PSD hash')
    require((folder/'index.html').read_text(encoding='utf8')==page(folder,report),'Viewer mismatch')
    report.update(visualReview=note,psdPlanes=7)
    report['files'].update({k:digest(folder/k) for k in ['index.html','review.json','result.psd','psd.json']})
    if checking:
        require(read(folder/'audit.json')==report,'Audit mismatch')
    else:
        save(folder/'audit.json',report)
        folder.rename(final)
    print('PASS',args.action,'verified replay of all pixels, 2 layers, 7 PSD channels, composite and hashes')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['prepare','draft','trial','publish','check'])
    cli.add_argument('root',type=Path)
    cli.add_argument('original',nargs='?',type=Path)
    cli.add_argument('--seen')
    cli.add_argument('--note')
    run(cli.parse_args())
