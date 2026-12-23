"""Recreate the exact Paint07 release layers from V8.1, twelve fixed H3 candidates and review data."""
import json
import sys
from pathlib import Path
PROJECT = Path(__file__).resolve().parents[3]
DATA=PROJECT/'data/daniya'
S=PROJECT/'src/StrokeStudy'
sys.path[:0]=[str(S),str(PROJECT/'src/LineJudge/Paint09')]
from daniya.context import R, np, rgb, load, diff, write, over, dump
from daniya import brush,review
from common import sha,solve
from split_h3 import split
import layered
import hashlib
import cv2 as cv

def read(p):
    return json.loads(p.read_text(encoding='utf8'))

def main():
    if not R.is_dir() or any(R.iterdir()):
        raise ValueError('Use a new empty directory')
    H=DATA/'base'
    P=DATA/'references'
    baseline=read(DATA/'review/baseline.json')
    expected=baseline['sources']
    for name,digest in expected.items():
        if name in ('data/daniya/references/inlay.png','data/daniya/references/reference.png'):
            continue
        assert sha(PROJECT/name)==digest,name
    data=read(P/'input.json')
    base=rgb(H/'merged.png')
    guard=load(H/'patch-on-V8.png')[:,:,3]>0
    assert np.array_equal(guard,diff(base,rgb(H/'before-patch.png')))
    p6=np.zeros((*guard.shape,4),np.uint8)
    areas={}
    for k,(x,y,n) in data['xy_square'].items():
        ix=areas[k]=np.s_[y:y+n,x:x+n]
        strokes=read(DATA/'review'/f'{k}.json')
        palette=brush.color(base[ix],strokes['colors_at'])
        assert palette==strokes['colors_bgr']
        l=brush.render(n,strokes['lines'],palette,guard[ix])
        m=l[:,:,3]>0
        assert not np.any(p6[ix][m,3])
        p6[ix][m]=l[m]
        write(R/k/'p6.png',l)
        for seed in data['seeds']:
            b=rgb(P/k/f'{seed}-aligned.png')
            c,z=split(b,255-load(P/k/f'{seed}-line.png',0))
            assert np.array_equal(over(c,z),b)
            write(R/k/f'{seed}-color.png',c)
            write(R/k/f'{seed}-ink.png',z)
    def verify_reference(name,arr):
        ok,encoded=cv.imencode('.png',arr)
        assert ok and hashlib.sha256(encoded).hexdigest()==expected['data/daniya/references/'+name]
    verify_reference('inlay.png',p6)
    bg=rgb(H/'original-color.png')
    ink=load(H/'original-ink.png')
    overlay=load(H/'inlay.png')
    before=over(base,p6)
    verify_reference('reference.png',before)
    for y in range(0,len(bg),192):
        i=slice(y,y+192)
        assert np.array_equal(over(over(bg[i],ink[i]),overlay[i]),base[i])
        m=(overlay[i,:,3]>0)|(p6[i,:,3]>0)
        alpha=255*(1-(1-ink[i,:,3]/255.)*(1-overlay[i,:,3]/255.)*(1-p6[i,:,3]/255.))
        ink[i][m]=solve(bg[i],before[i],alpha)[m]
        assert np.array_equal(over(bg[i],ink[i]),before[i])
    for k,ix in areas.items():
        for name,img in [('color0',bg[ix]),('lines0',ink[ix]),('B',before[ix]),('guard',guard[ix].astype('uint8')*255)]:
            write(R/k/(name+'.png'),img)
        getattr(review,k)()
    used=np.zeros_like(guard)
    for k,ix in areas.items():
        c,z=rgb(R/k/'color.png'),load(R/k/'ink.png')
        m=diff(c,rgb(R/k/'color0.png'))|diff(z,load(R/k/'lines0.png'))
        assert not np.any(m&(guard[ix]|used[ix]))
        bg[ix][m]=c[m]
        ink[ix][m]=z[m]
        used[ix]|=m
    canvas=over(bg,ink)
    assert not diff(before,canvas)[~used].any()
    for name,im in [('canvas',canvas),('color',bg),('ink',ink)]:
        write(R/(name+'.png'),im)
    layered.export(R,'canvas')
    outputs=['canvas.png','canvas.psd','color.png','ink.png']
    outputs += [f'{k}/{name}.png' for k in areas for name in ['ink','color']+
                [f'{s}-{kind}' for s in data['seeds'] for kind in ('ink','color')]]
    hashes={name:sha(R/name) for name in outputs}
    assert hashes==baseline['outputs'], 'Paint07 output mismatch'
    dump(R/'sources.json',expected)
    dump(R/'checks.json',{'sha256':{f:hashes[f] for f in ('ink.png','color.png','canvas.png')}})
    dump(R/'audit.json',dict(base=sha(H/'merged.png'),outputs=hashes,protected=int(guard.sum())))
    print('Paint07 exact matches:',len(hashes))

if __name__=='__main__':
    main()
