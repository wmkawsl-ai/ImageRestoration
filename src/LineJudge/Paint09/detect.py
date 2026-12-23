"""Regional damage and agreement for one Paint09 reference crop."""
import cv2 as cv, numpy as np
cv.setNumThreads(4)
def unit(x):return np.clip(x,0,1)
def read(p):
    a=cv.imread(str(p),0)
    if a is None:raise FileNotFoundError(p)
    return a.astype('f')
def save(p,x):
    p.write_text(json.dumps(x,ensure_ascii=False,indent=2,allow_nan=False),encoding='utf8')
def blur(a,s):
    return cv.GaussianBlur(a,(0,0),s)
def avg(x,w=55):
    return cv.boxFilter(x.astype('f'),-1,(w,w),normalize=True)
def norm(a,s):
    a=blur(a,s)
    return cv.magnitude(cv.Sobel(a,-1,1,0,scale=.125),cv.Sobel(a,-1,0,1,scale=.125))
def expand(a,r):
    return cv.dilate(a,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*r+1,2*r+1)))
def fields(folder, seeds):
    # Evaluate the native V8.1 crop, independently of Paint06/07 retouching.
    gray=read(folder/'base.png')
    n=len(gray)
    def canon(x):
        return cv.resize(x,(1024,1024),interpolation=cv.INTER_AREA if n>1024 else cv.INTER_LINEAR)
    fine=norm(gray,.65)
    wide=norm(gray,2.5)
    # Normalised peak spread and weak contrast of surviving marks.
    peaks=(fine>=cv.dilate(fine,cv.getStructuringElement(cv.MORPH_CROSS,(3,3))))&(fine>3.0)
    strength=peaks*unit(fine/14)
    spread=expand(wide,1)/(fine+.1)
    soft=unit((spread-.34)/.26)
    faint=unit((43-fine)/33)
    support=avg(canon(strength))
    width=avg(canon(strength*soft))/(support+.0001)
    weak=avg(canon(strength*faint))/(support+.0001)
    energy=np.sqrt(np.maximum(0,avg(canon(fine**2))))
    # Flat fields are unknown, not automatically damaged.
    context=unit((support-.001)/.006)*unit((energy-1.)/3.5)
    damage=unit(.60*width+.40*weak)*context
    lines=[unit((255-read(folder/(str(s)+'-line.png'))-40)/145) for s in seeds]
    base=unit((255-read(folder/'base-line.png')-40)/145)
    # Soft agreement at several tolerances. Only structure at 9 px, not a tooth count.
    def match(refs,r):
        return sum(refs[i]*np.maximum(expand(refs[(i+1)%3],r),expand(refs[(i+2)%3],r)) for i in range(3))/3
    mass=avg(sum(lines)/3)
    agree=match(lines,9)
    coarse=unit(avg(agree)/(mass+.001))
    precise=unit(avg(match(lines,3))/(mass+.001))
    # Missing relative to base on a narrow tolerance. Nearby original structure must survive.
    gap=avg(agree*(1-expand(base,3)))
    extra=unit(gap/(mass+.001))
    anchor=unit(avg(agree*expand(base,16))/(avg(agree)+.001))
    quality=unit(.63*coarse+.37*anchor)*unit(mass/.028)
    suggestion=unit(.70*damage+.30*extra*context)
    return dict(damage=damage,context=context,extra=extra,coarse=coarse,precise=precise,anchor=anchor,quality=quality,suggestion=suggestion)
