"""Build review material from a native Restore job, without opening either automatic paint pass."""
import hashlib
import json
import os
import re
import sys
from pathlib import Path

import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[3]
sys.path[:0] = [str(PROJECT/'src/StrokeStudy'), str(HERE.parents[1]/'Paint09')]
from common import rgb, load, over, u, solve, sat, lum
from split_h3 import split
from Paint07 import adaptive

def require(test, text):
    if not test:
        raise ValueError(text)

def digest(p):
    h = hashlib.sha256()
    with p.open('rb') as f:
        for block in iter(lambda: f.read(2**20), b''):
            h.update(block)
    return h.hexdigest()

def read(p):
    return json.loads(p.read_text(encoding='utf-8-sig'))

def save(p, data):
    p.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding='utf8')

def write(p, image):
    require(cv.imwrite(str(p), image), str(p))

def resize(img, side):
    method = cv.INTER_AREA if img.shape[1] > side else cv.INTER_LINEAR
    return cv.resize(img,(side,side),interpolation=method)

def rel(p, root):
    try:
        return Path(os.path.relpath(p,root)).as_posix()
    except ValueError:  # different Windows volumes
        return p.as_posix()

def rect(box):
    x,y,n = box
    return np.s_[y:y+n,x:x+n]

def fingerprint(data):
    return hashlib.sha256(json.dumps(data,sort_keys=True,separators=(',',':')).encode()).hexdigest()

def validate_output(out):
    if PROJECT in out.parents:
        require(PROJECT/'runs' in out.parents, 'Choose a new directory in runs')
        require(out.relative_to(PROJECT/'runs').parts[0].lower() not in ('daniya','daniya-paint10'),'Reserved release')
    for parent in out.parents:
        require(not (parent/'job.json').exists() and not (parent/'review-input.json').exists(),'Nested job')

def validate_location(job, out):
    require(job.is_dir() and (job/'job.json').is_file(),'Expected a Restore job with job.json')
    require(not (job==out or job in out.parents or out in job.parents),'Source job and review directory must be separate')
    validate_output(out)

def inventory(job):
    """Use the saved candidate manifests as identity anchors, never automatic picks or weights."""
    c = job/'candidates'
    meta = read(job/'job.json')
    info = read(c/'input.json')
    dec = read(c/'decode.done.json')
    reg = read(c/'register.done.json')
    raw = read(c/'outputs.json')['images']
    base = read(job/'base/verification.json')
    sampler = read(c/'sampler.json')
    sign = digest(c/'input.json')
    require(meta['version']==1 and meta['scale']==4 and sampler['seeds']==info['seeds'], 'Job schema or seed mismatch')
    require(sign==sampler['input_sha']==dec['signature'][0]==reg['signature'][0],'Registration or sampler belongs to another job')
    boxes = info['xy_square']
    seeds = info['seeds']
    require(len(seeds)>=2 and len(set(seeds))==len(seeds) and all(type(s)==int for s in seeds),'Invalid seed set')
    require(set(raw)=={f'{k}/{s}' for k in boxes for s in seeds},'Incomplete donor set')
    files = {}
    def pin(f, expected=None):
        value = digest(f)
        require(expected is None or value==expected,f'Input hash mismatch: {f}')
        files[f.relative_to(job).as_posix()]=value
    pin(job/'job.json')
    pin(job/'source.png',meta['rgb_sha256'])
    pin(job/'base/verification.json')
    for name in ['merged.png','color.png','ink.png','patch-on-V8.png']:
        pin(job/'base'/name,base['hashes'][name])
    require(info['base']==files['base/merged.png'],'Wrong base')
    for name in ('input.json','sampler.json','decode.done.json','register.done.json'):
        pin(c/name)
    pin(c/'outputs.json', dec['files']['outputs.json'])
    pin(c/'registration.json', reg['files']['registration.json'])
    w,h = base['size']
    require([w,h]==[4*i for i in meta['size']],'Bad scale')
    coverage = np.zeros((h,w),np.uint8)
    for k,box in boxes.items():
        require(re.fullmatch(r'[a-zA-Z0-9_-]+',k) and all(type(i)==int for i in box),'Invalid window')
        x,y,n=box
        require(min(x,y)>=0 and n>0 and x+n<=w and y+n<=h,k)
        if k.startswith('tile'):
            coverage[rect(box)] = 1
        pin(c/k/'base.png',info['refs'][k])
        for name in ['votes.png','parts.json','parts.npz']:
            pin(c/k/name)
        pin(c/k/'base-line.png',reg['files'][f'{k}/base-line.png'])
        for seed in seeds:
            tag=f'{k}/{seed}'
            require(raw[tag]==dec['files'][tag+'.png'],tag)
            pin(c/(tag+'.png'),raw[tag])
            for suffix in ['-line.png','-aligned.png']:
                pin(c/(tag+suffix),reg['files'][tag+suffix])
    require(coverage.all(),'Incomplete grid')
    return dict(source=meta['source_sha256'],size=[w,h],boxes=boxes,seeds=seeds,files=files)

def layers(job):
    d=job/'base'
    b,c,z=rgb(d/'merged.png'),rgb(d/'color.png'),load(d/'ink.png')
    require(z.shape==(*b.shape[:2],4) and np.array_equal(over(c,z),b),'Base layers do not reproduce merged.png')
    guard=adaptive.protect(b,load(d/'patch-on-V8.png'))
    return b,c,z,guard

def context(job,k):
    d=job/'candidates'/k
    info=read(d/'parts.json')
    with np.load(d/'parts.npz',allow_pickle=False) as packet:
        masks=np.unpackbits(packet['masks']).reshape(-1,1024,1024).astype(bool)
    require(info['tile']==k and len(info['parts'])==len(masks),'Bad SAM cache')
    return info['parts'],masks,rgb(d/'votes.png')

def prepare(job,out,*,stroke_template=True):
    validate_location(job,out)
    require(not out.exists(),'Use a new review directory. Reopen decisions.txt for an existing one.')
    data=inventory(job)
    base,_,_,guard=layers(job)
    require(list(base.shape[1::-1])==data['size'],'Wrong base dimensions')
    proof=out/'evidence'
    proof.mkdir(parents=True)
    write(proof/'protected.png',guard.astype('uint8')*255)
    rows={}
    for k,box in data['boxes'].items():
        x,y,n=box
        d=job/'candidates'/k
        tile=rgb(d/'base.png')
        require(np.array_equal(tile,base[rect(box)]),f'Stale crop {k}')
        a=resize(tile,1024)
        orig=(255-load(d/'base-line.png',0)).astype('f')/255
        lines={s:(255-load(d/f'{s}-line.png',0)).astype('f')/255 for s in data['seeds']}
        parts,masks,votes=context(job,k)
        v=lum(a).astype('f')
        summary={}
        def panel(img,tag):
            p=resize(img,490)
            cv.rectangle(p,(0,0),(490,25),(32,40,40),-1)
            cv.putText(p,tag,(9,18),cv.FONT_HERSHEY_SIMPLEX,.49,(245,248,250),1,cv.LINE_AA)
            return p
        panels=[panel(a,f'{k}  BASE    ({x},{y})    {n}px')]
        diffs=[panel(cv.cvtColor(u(255*(1-orig)),cv.COLOR_GRAY2BGR),'BASE LINE')]
        for s,ink in lines.items():
            im=rgb(d/f'{s}-aligned.png')
            require(im.shape==a.shape and ink.shape==orig.shape==v.shape,k)
            existing,recovery,ids=adaptive.support(a,im,orig,lines,s,votes,parts,masks,k.startswith('detail'))
            # Do not discard visually adjudicated weak lines solely because the automatic
            # pass omitted them. Treat SAM, agreement and the original edge as soft evidence.
            consensus=np.minimum(ink,adaptive.grow(np.maximum.reduce([z for t,z in lines.items() if t!=s]),5))
            edge=adaptive.grow(np.maximum(orig,consensus),5)
            weight=sat(.25+1.45*np.maximum(existing,recovery)+.45*sat(edge*2.5))
            weight=adaptive.blur(weight,1.35)
            write(proof/f'{k}-{s}-support.png',u(255*weight))
            delta=lum(im).astype('f')-v
            add=((ink-orig>.11)&(delta<-3))|((ink>.18)&(delta<-18))
            erase=((orig-ink>.11)&(delta>3))|((orig>.18)&(delta>18))
            near=lambda mask: adaptive.grow(mask.astype('uint8'),6)>0
            shift=(near(add)&erase)|(near(erase)&add)
            tag=np.zeros(v.shape,np.uint8)
            tag[delta>10]=4
            tag[delta<-10]=5
            tag[add]=1
            tag[erase]=2
            tag[shift]=3
            write(proof/f'{k}-{s}-delta.png',tag)
            palette=np.uint8([[0,0,0],[165,148,0],[86,64,227],[0,161,250],[230,151,105],[176,103,141]])
            vis=u(a*.57+108)
            vis[tag>0]=u(.18*a[tag>0]+.82*palette[tag[tag>0]])
            panels.append(panel(im,f'{s}    ALIGNED'))
            diffs.append(panel(vis,f'{s}    INK / COLOR CHANGES'))
            summary[str(s)]=dict(classes=np.bincount(tag.ravel(),minlength=6).tolist(),sam=ids)
        rows[k]=summary
        write(proof/f'{k}.jpg',np.vstack([np.hstack(panels),np.hstack(diffs)]))
        print('prepared',k,box,len(summary),'donors',flush=True)
    evidence={p.name:digest(p) for p in sorted(proof.iterdir())}
    sign=fingerprint(dict(data=data,evidence=evidence))
    save(out/'review-input.json',dict(version=1,job=rel(job,out),binding=sign,inputs=data,
        evidence=evidence,classes=['weak','add','remove','shift','lighter','darker'],summary=rows))
    if not stroke_template:
        return data,sign
    template=['@ '+sign,'# Coordinates in the full-size base. Replace pending with review notes.',
              '# id operation window seed width strength x,y x,y ... reason']
    for k in data['boxes']:
        template.append(f'window {k} pending')
    (out/'decisions.txt').write_text('\n'.join(template)+'\n',encoding='utf8')
    print('Review required:',out/'decisions.txt')

def reopen(out):
    record=read(out/'review-input.json')
    job=(out/record['job']).resolve()
    validate_location(job,out)
    data=inventory(job)
    require(data==record['inputs'],'Inputs have changed since review')
    for name,expected in record['evidence'].items():
        require(Path(name).name==name and digest(out/'evidence'/name)==expected,'Changed review evidence: '+name)
    sign=fingerprint(dict(data=data,evidence=record['evidence']))
    require(sign==record['binding'],'Invalid review binding')
    return job,data,sign
