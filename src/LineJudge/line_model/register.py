"""Extract each candidate independently and estimate its displacement at V8.1 coordinates."""
from settings import *
import sys
import cv2 as cv,numpy as np
sys.path.insert(0,str(LINE_MODEL))
from predict import predict,load
cv.setNumThreads(4)
def blur(a,s):return cv.GaussianBlur(a,(0,0),s)
def gray(a):return cv.cvtColor(a,cv.COLOR_BGR2GRAY)
def u(a):return np.clip(a,0,255).round().astype('uint8')
def write(p,a):assert cv.imwrite(str(p),u(a))
def size(a,n):return cv.resize(a,(n,n),interpolation=cv.INTER_AREA if a.shape[0]>=n else cv.INTER_CUBIC)
n=1024
grid=np.indices((n,n))[::-1].transpose(1,2,0).astype('f')
def warp(a,f):return cv.remap(a,grid+f, None,cv.INTER_LINEAR,borderMode=cv.BORDER_REFLECT_101)
def reg(a,b):
    def dense(x,y):
        # Coarse, low-pass optical flow. Retain the independent unregistered drawings for review.
        x,y=[blur(size(gray(t),512),1.45) for t in [x,y]]
        f=cv.calcOpticalFlowFarneback(x,y,None,.5,5,39,5,7,1.5,cv.OPTFLOW_FARNEBACK_GAUSSIAN)
        return size(blur(f,5),n)*2
    f,r=dense(a,b),dense(b,a)
    err=np.linalg.norm(f+warp(r,f),axis=2)
    mag=np.linalg.norm(f,axis=2)
    weight=np.clip((16-err)/13,0,1)*np.clip((64-mag)/24,0,1)
    f=blur(f*weight[:,:,None],10)
    return f,dict(mag50_95_99=np.percentile(mag,[50,95,99]).round(2).tolist(),reverse_error50_95=np.percentile(err,[50,95]).round(2).tolist())
def sketch(a):
    # An ink soft mask, not a forced binary contour. Preserve delicate lines.
    return predict(net,gray(a))
def changes(a,b):
    x,y=[t.astype('f')/255 for t in [a,b]]
    def near(t,r):return cv.dilate(t,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*r+1,2*r+1)))
    same=np.minimum(x,y)
    left,right=np.maximum(x-near(y,2),0),np.maximum(y-near(x,2),0)
    off1,off2=np.minimum(left,near(y,12)),np.minimum(right,near(x,12))
    moved=np.maximum(off1,off2)
    strong=np.maximum(x,y)
    colors=np.array([[38,38,43],[75,60,207],[87,143,0],[0,154,243]],'f')
    levels=np.stack([np.maximum(same,strong*.12),left-off1,right-off2,moved],2)
    rgb=np.einsum('ijc,ck->ijk',levels,colors)
    sums=levels.sum(2,keepdims=True)
    return u(255-(255-rgb/np.maximum(sums,.001))*np.minimum(strong*1.42,1)[:,:,None])
if __name__=='__main__':
    basecheck()
    outputs=read(R/'outputs.json')['images']
    net,_=load('chosen.pt')
    stats={}
    for k in boxes:
        d=R/k
        a=size(cv.imread(str(d/'base.png')),n)
        x=sketch(a)
        write(d/'base-line.png',255-x)
        row=[a];ls=[255-x]
        stats[k]={}
        for seed in seeds:
            p=d/f'{seed}.png'
            assert sha(p)==outputs[f'{k}/{seed}']
            b=cv.imread(str(p));raw=sketch(b)
            f,metrics=reg(a,b)
            y=warp(raw,f)
            aligned=warp(b,f)
            write(d/f'{seed}-raw-line.png',255-raw)
            write(d/f'{seed}-line.png',255-y)
            write(d/f'{seed}-aligned.png',aligned)
            write(d/f'{seed}-delta.png',changes(x,y))
            np.save(d/f'{seed}-flow.npy',np.rint(f*32).astype(np.int16))
            stats[k][seed]=metrics
            row.append(aligned);ls.append(255-y)
        write(d/'sheet.png',np.vstack([np.hstack([size(image,438) for image in row]),cv.cvtColor(np.hstack([size(image,438) for image in ls]),cv.COLOR_GRAY2BGR)]))
        print(k,stats[k],flush=True)
    save(R/'registration.json',dict(fields=stats,checkpoint=sha(LINE_WEIGHTS),size=n,grid='xy in base crop at 1024 square; raw = grid + flow/32'))
