"""Paint11 uses Paint10's immutable foreground. Coordinates are full-size image pixels."""
from pathlib import Path
import sys
import re
import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'Paint10'/'general'))
from evidence import (PROJECT, read, save, digest, fingerprint, reopen, rel, rect,
                      rgb, load, over, write, require, resize, u, sat, split)
from strokes import brush

STEPS = ('base','ambient','shade','light')
# Registration seeds named explicitly, independent of the sampler's ordering.
DONORS = {k+s:(win,seed) for k,win in zip('LRD',('tile000','tile001','detail00'))
          for s,seed in zip('abc',(81723,56983,31037))}

def source(p10):
    job,data,_=reopen(p10)
    final=p10/'final'
    info=read(final/'audit.json')
    require(info['source']==data['source'] and info['size']==data['size'],'Wrong image')
    pins={name:digest(final/name) for name in ['color.png','ink.png','result.png','decisions.txt']}
    require(all(info['files'][k]==v for k,v in pins.items()),'Changed Paint10 release')
    require(all(w in data['boxes'] and s in data['seeds'] for w,s in DONORS.values()),'Unexpected candidate grid')
    pins['audit.json']=digest(final/'audit.json')
    pins['review-input.json']=digest(p10/'review-input.json')
    return job, data, pins

def read_donor(job,key):
    k,s=DONORS[key]
    base=job/'candidates'/k
    raw=rgb(base/f'{s}-aligned.png')
    col,z=split(raw,255-load(base/f'{s}-line.png',0))
    require(np.array_equal(over(col,z), raw),'H3 split mismatch')
    return col, z[:,:,3]

def prepare(p10,out):
    job,data,pins=source(p10)
    require(not out.exists() and p10.parent==out.parent,'Use a fresh sibling review directory')
    proof=out/'evidence'
    proof.mkdir(parents=True)
    colors={}
    for key,(k,s) in DONORS.items():
        color,_=read_donor(job,key)
        colors[key]=color
    # Each proof shows the Paint10 color layer followed by three de-inked H3 proposals.
    base=rgb(p10/'final/color.png')
    for tag,k in zip('LRD',('tile000','tile001','detail00')):
        box=data['boxes'][k]
        canvases=[resize(base[rect(box)],640)]+[resize(colors[tag+s],640) for s in 'abc']
        for canvas,desc in zip(canvases,['P10']+[tag+s+' '+str(DONORS[tag+s][1]) for s in 'abc']):
            cv.putText(canvas,desc,(6,18),cv.FONT_HERSHEY_SIMPLEX,.55,(65,35,22),1,cv.LINE_AA)
        write(proof/(k+'.jpg'),np.vstack([np.hstack(canvases[:2]),np.hstack(canvases[2:])]))
    rec=dict(paint10=rel(p10,out),pins=pins,source=data['source'],donors=DONORS,
             proof={f.name:digest(f) for f in proof.glob('*.jpg')})
    rec['binding']=fingerprint(rec)
    save(out/'inputs.json',rec)
    (out/'blocks.txt').write_text('@ '+rec['binding']+'\n# id phase donor strength feather ramp | area | note\npending\n',encoding='utf8')
    print('Review required before painting',rec['binding'])

def check_inputs(out):
    rec=read(out/'inputs.json')
    sig=rec.pop('binding')
    require(sig==fingerprint(rec),'Input signature changed')
    p10=(out/rec['paint10']).resolve()
    job,data,pins=source(p10)
    require(rec['pins']==pins and rec['source']==data['source'] and
            rec['donors']=={k:list(v) for k,v in DONORS.items()},'Wrong review inputs')
    for k,v in rec['proof'].items():
        require(digest(out/'evidence'/k)==v,'Changed review evidence')
    return sig,p10,job,data

if __name__=='__main__':
    prepare(Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve())
