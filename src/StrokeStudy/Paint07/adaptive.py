"""Content-based two-layer transfer. Arrays use OpenCV's BGR ordering and float weights in [0,1]."""
import cv2 as cv
import numpy as np
from common import u, sat, lum

def blur(a,s):
    return cv.GaussianBlur(a.astype('f'),(0,0),s)

def grow(a,r):
    return cv.dilate(a,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*r+1,)*2))

def ramp(x):
    x=sat(x)
    return x*x*(3-2*x)

def choose(base,original,images,lines,metrics):
    """Select one paired donor. Low alignment error alone cannot justify a redraw."""
    scores={}
    near=grow(original,7)
    for seed,candidate in images.items():
        ink=lines[seed]
        reg=metrics[str(seed)]
        err=reg['reverse_error50_95'][1]
        travel=reg['mag50_95_99'][1]
        drift=float(np.abs(blur(candidate,5)-blur(base,5)).mean())
        unsupported=float((ink*(1-near)).sum()/(ink.sum()+.01))
        missed=float((original*(1-grow(ink,7))).sum()/(original.sum()+.01))
        scores[seed]=dict(total=drift+12*unsupported+6*missed+err+.2*travel,
                          color=drift, unsupported=unsupported, missing=missed,
                          cycle95=err, displacement95=travel)
    return min(scores,key=lambda s:scores[s]['total']),scores

def support(base,donor,original,lines,seed,votes,parts,masks,detail):
    """Pass 1: restore existing marks. Pass 2: allow missing marks near a voted component."""
    new=lines[seed]
    others=np.maximum.reduce([val for key,val in lines.items() if key!=seed])
    shared=np.minimum(new,grow(others,5))
    close=np.minimum(new,grow(original,4))
    damage,quality,accepted=cv.split(votes.astype('f')/255)
    shade=lum(base).astype('f')
    delta=np.abs(blur(base,5)-blur(donor,5)).max(2)
    consistent=ramp((44-delta)/30)*ramp((quality-.45)/.39)
    # Suppress clean highlights, smooth color fills and lines too far from original evidence.
    gradient=cv.magnitude(cv.Sobel(shade,-1,1,0,scale=.125),cv.Sobel(shade,-1,0,1,scale=.125))
    signal=np.maximum(grow(original,4),ramp((grow(gradient,4)-1.6)/9))
    gap=(1-ramp((shade-220)/26)*(1-grow(original,2)))*(1-ramp((shade-243)/11))
    axis=np.arange(len(base),dtype='f')
    border=ramp((np.minimum(axis,axis[::-1])-3)/42)
    fade=np.minimum(border[:,None],border[None,:])
    trust=consistent*gap*fade
    existing=ramp((grow(close,2)-.10)/.42)*ramp((damage-.10)/.42)
    existing*=.5+.5*ramp(grow(shared,3)/.35)
    canvas=trust*blur(existing,1.6)*(.34 if detail else .23)
    # SAM expands a small damaged core to a plausible component, never a whole unmarked fill.
    area=np.zeros_like(shade)
    ids=[]
    for p,m in zip(parts,masks):
        if p['sam']<.65 or p['pixels']>270000 or p['quality']<.54 or p['hit']<.028:
            continue
        area[m]=np.maximum(area[m],min(1.,p['rank']*4.0))
        ids.append(p['id'])
    area=blur(area,4)
    voted=blur(grow(accepted,4),2)
    local=np.maximum(voted*.65,area*ramp((damage-.26)/.30))
    evidence=ramp((grow(shared,3)-.085)/.36)
    anchor=np.maximum(signal,.70*grow(original,11)*area)
    recovery=trust*local*blur(evidence*anchor,2)*(.84 if detail else .64)
    # Only use a component when its ink is supported along a run, not an isolated spike.
    _,lab,stats,_=cv.connectedComponentsWithStats((recovery>.025).astype('uint8'))
    ok=stats[:,cv.CC_STAT_AREA]>=32
    ok[0]=False
    recovery*=blur(ok[lab],1.2)
    return canvas,recovery,ids

def protect(base,patch):
    """No brush changes deep in near-uniform regions, at specular whites or cleaned outliers."""
    channel=lum(base)
    spread=cv.morphologyEx(channel,cv.MORPH_GRADIENT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))
    return (patch[:,:,3]>0)|(spread<=4)|(channel>=250)

def transfer(color,ink,candidate,stroke,amount,detail=False):
    """Pre-multiply before scaling. Transfer limited local color changes beneath the chosen ink."""
    n=len(color)
    def resize(a):
        return cv.resize(a,(n,n),interpolation=cv.INTER_AREA if len(a)>n else cv.INTER_LINEAR)
    a=stroke[:,:,3:].astype('f')/255
    donor=resize(np.dstack((stroke[:,:,:3]*a,a)))
    old_alpha=ink[:,:,3].astype('f')/255
    new_alpha=donor[:,:,3]
    mask=amount>0
    # Reduce erasure on disagreement. Avoid double darkening overlaps.
    replace=amount*(.32+.68*sat(3*new_alpha))
    keep=old_alpha*(1-replace)
    add=amount*new_alpha
    alpha=keep+add
    fg=ink.copy()
    premul=ink[mask,:3]*keep[mask,None]+donor[mask,:3]*amount[mask,None]
    fg[mask,:3]=u(premul/np.maximum(1e-6,alpha[mask,None]))
    fg[mask,3]=u(255*alpha[mask])
    bg=color.copy()
    delta=resize(candidate).astype('f')-color
    slow=blur(delta,6)
    change=np.clip(delta-.79*slow,-25,25)
    strength=amount*(.67 if detail else .47)
    bg[mask]=u(color[mask]+change[mask]*strength[mask,None])
    return bg,fg
