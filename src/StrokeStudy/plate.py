"""Generic 4x base. Preserve established brush opacity; infer marks from this image only."""
import cv2 as cv
import numpy as np
from common import dump, sha, rgb, load, sat, lum, over, u, solve

def write(path, image):
    if not cv.imwrite(str(path), image):
        raise OSError(path)

def gap_support(a):
    # Require support on BOTH sides at matching directions. Test short gaps only.
    y,x=a.shape
    m=np.pad(a,4)
    result=np.zeros_like(a)
    for i,j in [(3,0),(3,1),(2,2),(1,3),(0,3),(-1,3),(-2,2),(-3,1)]:
        left=m[4-i:4-i+y,4-j:4-j+x]
        right=m[4+i:4+i+y,4+j:4+j+x]
        np.maximum(result,np.minimum(left,right),out=result)
    return result

def prepare(job):
    import json
    dest=job/'base'
    dest.mkdir(exist_ok=True)
    native=json.loads((job/'native.json').read_text(encoding='utf8'))
    work=job/native['dir']
    assert work.resolve().parent==job.resolve() and work.name.startswith('native-')
    for name,digest in native.get('files',{}).items():
        assert sha(work/name)==digest.lower(),name
    bg=rgb(work/'glaze/color.png')
    ink=load(work/'pressure/ink.png')
    src=rgb(job/'source.png')
    h,w=bg.shape[:2]
    assert (h,w)==tuple(4*d for d in src.shape[:2]) and ink.shape==(h,w,4)
    assert np.array_equal(over(bg,ink),rgb(work/'glaze/merged.png'))
    first=rgb(work/'extract/color.png')
    y=lum(bg)
    # V5/V6 analogue: extend light and shading only along existing value differences.
    fine=cv.GaussianBlur(y,(0,0),2.2)
    coarse=cv.resize(cv.GaussianBlur(cv.resize(y,(w//4,h//4),interpolation=cv.INTER_AREA),
                                    (0,0),4),(w,h),interpolation=cv.INTER_LINEAR)
    shade=np.clip(.12*(y.astype('f')-fine)+.043*(fine.astype('f')-coarse),-4,4)
    shade *= 1.-ink[:,:,3]/255.
    color=cv.add(bg,cv.cvtColor(shade,cv.COLOR_GRAY2BGR),dtype=cv.CV_8U)
    del shade,fine,coarse
    # Bridge only a short interruption of a dark stroke with a surviving source ridge.
    a=ink[:,:,3]
    ridges=cv.morphologyEx(lum(src),cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(5,5)))
    support=cv.resize(ridges,(w,h),interpolation=cv.INTER_LINEAR)
    missing=cv.subtract(gap_support(a),a)
    valley=cv.morphologyEx(lum(over(bg,ink)),cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(9,9)))
    mask=(missing>32)&(support>10)&(valley>4)
    # Locally average only the premultiplied stroke, never an unassociated RGB edge.
    out=ink.copy()
    m=cv.GaussianBlur(a.astype('f'),(0,0),2.)
    mask &= m>22
    weight=.45*missing[mask].astype('f')*sat(support[mask].astype('f')/45)
    new_a=a[mask].astype('f')+weight
    pigment=np.column_stack([cv.GaussianBlur(c.astype('f')*a,(0,0),2.)[mask]/m[mask] for c in cv.split(ink[:,:,:3])])
    out[mask,:3]=u((ink[mask,:3]*a[mask,None].astype('f')+weight[:,None]*pigment)/new_a[:,None])
    out[mask,3]=u(new_a)
    del missing, support, valley, m
    # V8.1: a one-pixel outlier must recur in both underpaintings by a translucent stroke.
    before=over(color,out)
    spot=(a>3)&(a<200)&(cv.morphologyEx(a,cv.MORPH_GRADIENT,np.ones((3,3),'uint8'))>30)&~mask
    for plane in (lum(first),y):
        local=cv.medianBlur(plane,3)
        dev=cv.subtract(local,plane)
        spot &= (dev>=5)&(dev<=34)&(cv.boxFilter((dev>3).astype('f'),-1,(3,3))<.2)
    color[spot]=cv.medianBlur(color,3)[spot]
    final=over(color,out)
    guard=np.any(before!=final,axis=2)
    patch=np.zeros_like(out)
    patch[guard,:3]=final[guard]
    patch[guard,3]=255
    assert np.array_equal(over(before,patch),final)
    for name,im in [('color',color),('ink',out),('merged',final),('patch-on-V8',patch)]:
        write(dest/(name+'.png'),im)
    stats=dict(size=[w,h],recovered_ink=int(np.count_nonzero(a!=out[:,:,3])),
               protected=int(guard.sum()),hashes={f.name:sha(f) for f in dest.glob('*.png')})
    dump(dest/'verification.json',stats)
    print('Adaptive base',stats,flush=True)
