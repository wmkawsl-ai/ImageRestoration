"""Predict an ink density field from one observation. No reference or annotations."""
from net import N, G, load, torch, math
import numpy as np, cv2 as cv
def resize(a,w,h):return cv.resize(a,(w,h),interpolation=cv.INTER_AREA if w<a.shape[1] else cv.INTER_CUBIC)
def u8(x):return np.clip(x+.5,0,255).astype('u1')
def crop(a,x,y):
    return a[y:y+N,x:x+N]

def coords(length,stride=112):
    return np.rint(np.linspace(0,length-N,1+math.ceil((length-N)/stride))).astype(int)
@torch.inference_mode()
def predict(net,b,context=True):
    h,w=b.shape
    assert min(h,w)>=N
    thumb=torch.from_numpy(resize(b,G,G)).cuda().float()[None,None]/255.
    loc=[(x,y) for y in coords(h) for x in coords(w)]
    weights=np.minimum(1.,(np.minimum(np.arange(N)+1,N-np.arange(N))*.039)**2)
    window=np.outer(weights,weights).astype('f')
    total=np.zeros_like(b,'f');acc=np.zeros_like(total)
    for start in range(0,len(loc),96):
        points=loc[start:start+96]
        box=torch.tensor([[x/w,y/h,N/w,N/h] for x,y in points],device='cuda',dtype=torch.float32)
        batch=torch.from_numpy(np.stack([crop(b,x,y) for x,y in points])).cuda().float()[:,None]/255.
        with torch.autocast('cuda',torch.bfloat16):
            z=net(batch,thumb.expand(len(points),1,G,G),box,context)[0]
        for patch,(x,y) in zip(z.sigmoid().cpu().numpy()[:,0],points):
            crop(total,x,y)[:]+=window;crop(acc,x,y)[:]+=patch*window
    return u8((acc/total)*255)
