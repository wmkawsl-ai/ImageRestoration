"""Size-dependent tiling and detail windows. No fixed object classes or manually drawn boxes."""
import math
import runpy
import sys
import cv2 as cv
import numpy as np
from PIL import Image
from worker import ENGINE, LINE_MODEL, LINE_WEIGHTS, read, save, sha, HERE

SEEDS=[81723,31037,56983]

def axis(length,side):
    count=1+math.ceil((length-side)/(side*.79))
    return np.linspace(0,length-side,count).round().astype(int).tolist()

def windows(gray):
    h,w=gray.shape
    side=min(w,h,2400 if max(w,h)<=2400 else 1984)
    boxes={f'tile{i:03d}':[x,y,side] for i,(x,y) in enumerate(
        (x,y) for y in axis(h,side) for x in axis(w,side))}
    # Peak density of blurred but non-flat edges, scored over the whole square.
    n=min(1152,int(side*.60))
    if n<128:
        return boxes
    a=cv.resize(gray,(w//4,h//4),interpolation=cv.INTER_AREA).astype('f')
    def edge(y):
        return cv.magnitude(cv.Sobel(y,-1,1,0,scale=.125), cv.Sobel(y,-1,0,1,scale=.125))
    fine=edge(a)
    broad=edge(cv.GaussianBlur(a,(0,0),1))
    score=np.clip((fine-2)/10,0,1)*np.clip((broad+.5)/(fine+2),0,1)
    heat=cv.blur(score,(n//4,n//4))
    rad=math.ceil(n/8)
    heat[:rad,:]=0; heat[-rad:,:]=0
    heat[:,:rad]=0; heat[:,-rad:]=0
    for i in range(min(6,max(1,math.ceil(len(boxes)/3)))):
        _,v,_,(x,y)=cv.minMaxLoc(heat)
        if v<.012:
            break
        boxes[f'detail{i:02d}']=[4*x-n//2,4*y-n//2,n]
        cv.circle(heat,(x,y),int(.24*n),0,-1)
    return boxes

def text(k):
    focus=('the small details supported by the visible strokes and junctions' if k.startswith('detail')
           else 'the existing fine contours and their natural taper')
    return ('Edit <Picture 1>. Faithfully restore this exact illustration crop. Clarify '+focus+
            '. Preserve the shapes, proportions, original line positions, colors, brushwork, lighting, '
            'intentional gaps and empty areas. No new objects, extra patterns, text or frame.')

def prepare(job):
    base=job/'base/merged.png'
    dest=job/'candidates'
    image=Image.open(base)
    boxes=windows(np.asarray(image.convert('L')))
    refs={}
    for k,(x,y,n) in boxes.items():
        d=dest/k
        d.mkdir(exist_ok=True,parents=True)
        assert x>=0 and y>=0 and x+n<=image.width and y+n<=image.height
        image.crop((x,y,x+n,y+n)).save(d/'base.png')
        refs[k]=sha(d/'base.png')
    info=dict(base=sha(base),xy_square=boxes,refs=refs,prompts={k:text(k) for k in boxes},seeds=SEEDS)
    save(dest/'input.json',info)
    print('Planned',len(boxes),'windows,',3*len(boxes),'fresh redraws',flush=True)

def run_stage(step):
    import settings as cfg
    d=cfg.R
    steps=['encode','anchor','sample','decode','register']
    parents=steps[:steps.index(step)]
    code=[ENGINE/'h3.py',ENGINE/'d_model.py',HERE/'plan.py']
    if step=='register':
        code += [LINE_MODEL/f for f in ('register.py','net.py','predict.py')]+[LINE_WEIGHTS]
    sig=[sha(p) for p in [d/'input.json',*code]]+[sha(d/(p+'.done.json')) for p in parents]
    marker=d/(step+'.done.json')
    if marker.exists():
        record=read(marker)
        if record['signature']==sig and all((d/f).is_file() and sha(d/f)==val for f,val in record['files'].items()):
            print('Using verified outputs for this job:',step)
            return
    sys.argv=['worker.py',step]
    runpy.run_path(str(LINE_MODEL/'register.py' if step=='register' else ENGINE/'h3.py'),run_name='__main__')
    names={'encode':['encoder.json','context.pt'],'anchor':['anchor.json','anchor.pt'],
           'sample':[f'{s}.pt' for s in SEEDS],'decode':[f'{s}.png' for s in SEEDS],
           'register':['base-line.png']+[f'{s}-{kind}.png' for s in SEEDS for kind in ('line','aligned')]}
    files=[f'{k}/{name}' for k in cfg.boxes for name in names[step]]
    for stage,name in [('sample','sampler.json'),('decode','outputs.json'),('register','registration.json')]:
        if step==stage:
            files.append(name)
    save(marker,dict(signature=sig,files={f:sha(d/f) for f in files}))
