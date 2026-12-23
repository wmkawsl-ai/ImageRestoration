"""Per-candidate soft ink and color decomposition of the registered 1024x1024 H3 samples."""
from common import *
def dilate(a,r):return cv.dilate(a,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*r+1,)*2))
def split(im,ink):
    y=lum(im).astype('f')
    p=ink.astype('f')/255
    # A dark valley between two lighter neighbors, at the scale of an ink stroke.
    ridge=cv.morphologyEx(y,cv.MORPH_BLACKHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))
    hint=dilate(p,2)
    vote=np.maximum(p,sat((ridge-6)/38)*sat((hint-.025)*4))
    core=dilate(((vote>.245)|((hint>.19)&(ridge>12))|(ridge>57)).astype('uint8'),1)
    # Exclude bright positive highlights that lie next to an outline.
    core[(y>225)&(ridge<3)&(p<.45)]=0
    clean=cv.inpaint(im,core,4,cv.INPAINT_NS)
    # Use the light side as an upper bound, constrain the fill to prevent dark shadows becoming ink.
    est=np.maximum(y,lum(clean).astype('f'))
    weight=sat((est-y-1)/9)*sat((hint+.16)*2.2+ridge/36)*core
    color=u(im.astype('f')+(clean.astype('f')-im)*weight[:,:,None])
    alpha=sat((lum(color).astype('f')-y)/np.maximum(10,lum(color).astype('f')-22))
    lines=solve(color,im,255*np.maximum(alpha,.62*vote*weight))
    assert np.array_equal(over(color,lines),im)
    return color,lines
