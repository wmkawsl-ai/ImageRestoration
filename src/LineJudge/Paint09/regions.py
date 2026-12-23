"""Automatic region proposals from V8.1, per-candidate Pilot15 line cues, and point-prompted SAM."""
import sys
from settings import *
import detect as p8
import cv2 as cv, numpy as np
import time
cv.setNumThreads(4)
SAM=PROJECT.parent/'comfyui/models/sams/sam_vit_b_01ec64.pth'
def src(k):return (P if k in old['xy_square'] else R/'extra' if k in extension else R)/k
def out(k):
    d=R/k;d.mkdir(exist_ok=True);return d
def im(p):
    x=cv.imread(str(p),-1)
    if x is None:raise FileNotFoundError(p)
    return x
def write(p,a):
    assert cv.imwrite(str(p),np.clip(np.rint(a),0,255).astype('uint8'))
def square(a,n=1024):return cv.resize(a,(n,n),interpolation=cv.INTER_AREA if len(a)>n else cv.INTER_CUBIC)
def measures(k):
    f=p8.fields(src(k), seeds)
    accept=(f['damage']>=.40)&(f['context']>=.55)&(f['suggestion']>=.48)&(f['quality']>=.80)
    line=255-im(src(k)/'base-line.png')
    score=f['suggestion']*f['quality']*(.38+.62*f['context'])
    return f,accept,line,score
def centers(score,accept,line):
    # Local maxima in voted areas, with spatial nonmaximum suppression. No object coordinates.
    rank=cv.GaussianBlur(score*(.35+.65*accept.astype('f')),(0,0),10)
    rank*=.70+.30*cv.GaussianBlur(line.astype('f')/255,(0,0),4)
    rank[:25]=rank[-25:]=0;rank[:,:25]=rank[:,-25:]=0
    pts=[]
    for i in range(24):
        _,v,_,p=cv.minMaxLoc(rank)
        if v<.184:break
        pts.append(p);cv.circle(rank,p,68,0,-1)
    return pts
def predictor(device):
    import torch
    from segment_anything import sam_model_registry,SamPredictor
    torch.set_num_threads(6)
    model=sam_model_registry['vit_b']()
    model.load_state_dict(torch.load(SAM,map_location='cpu',weights_only=True))
    model.to(device=device).eval()
    return SamPredictor(model)
def propose(net,k,device):
    import torch
    d=out(k);s=src(k)
    f,accept,line,score=measures(k)
    points=centers(score,accept,line)
    base=square(im(s/'base.png'))
    write(d/'votes.png',np.dstack([f['damage'],f['quality'],accept])*255)
    resp=[]
    if points:
        net.set_image(base,image_format='BGR')
        for j in range(0,len(points),6):
            pt=torch.as_tensor(points[j:j+6],device=device,dtype=torch.float32)[:,None,:]
            mask,conf,_=net.predict_torch(pt,torch.ones(pt.shape[:2],device=device,dtype=torch.int32),multimask_output=True)
            for ip,(masks,cs) in enumerate(zip(mask.cpu().numpy(),conf.cpu().numpy())):
                for m,c in zip(masks,cs):
                    n=m.sum()
                    if n<500 or n>410000 or c<.56:continue
                    small=m[::4,::4]
                    hit=(accept[::4,::4]&small).sum()
                    if hit<14 or hit<.016*small.sum():continue
                    a=float(accept[m].mean());b=float(f['quality'][m].mean())
                    damage=float(f['damage'][m].mean())
                    # Object support, size of the damaged core, and segmenter confidence.
                    value=float(c)*(.64*a+.36*damage)*b*min(1.,(hit/420)**.42)
                    resp.append((value,m,dict(pt=points[j+ip],pixels=int(n),sam=float(c),hit=a,quality=b,damage=damage)))
    resp.sort(key=lambda x:-x[0])
    tiny=[];info=[];arr=[]
    for v,m,z in resp:
        sm=m[::5,::5]
        if any((sm&other).sum()>.78*(sm|other).sum() for other in tiny):continue
        tiny.append(sm);n=len(info);x,y,w,h=cv.boundingRect(m.astype('uint8'))
        info.append(dict(id=n,box=[x,y,w,h],rank=v,**z));arr.append(np.packbits(m))
        if n>=18:break
    save(d/'parts.json',dict(tile=k,points=points,votes=int(accept.sum()),parts=info,device=device))
    np.savez_compressed(d/'parts.npz',masks=np.array(arr,dtype='uint8'))
    contact(k,base,info,unpack(k))
    print(k,'points',len(points),'parts',len(info),'top',[(i['box'],round(i['rank'],2)) for i in info[:3]],flush=True)
def unpack(k):
    with np.load(out(k)/'parts.npz') as data:return np.unpackbits(data['masks']).reshape(-1,1024,1024).astype(bool)
def contact(k,base,info,masks):
    if not info:return
    n=205;rows=(len(info)+4)//5
    board=np.full((rows*n,n*5,3),239,'uint8')
    sm=square(base,n)
    for i,(v,m) in enumerate(zip(info,masks)):
        b=sm.copy()
        d=cv.resize(m.astype('uint8'),(n,n),interpolation=cv.INTER_NEAREST)>0
        b[~d]=b[~d]*.29+165
        b[d]=b[d]*.67+np.array([77,32,7])
        cv.putText(b,'%d %.2f'%(i,v['rank']),(6,n-9),cv.FONT_HERSHEY_SIMPLEX,.52,(25,45,46),1,cv.LINE_AA)
        y,x=divmod(i,5);board[n*y:n*(y+1),n*x:n*(x+1)]=b
    write(out(k)/'parts.png',board)
if __name__=='__main__':
    device=sys.argv[1] if len(sys.argv)>1 else 'cuda'
    net=predictor(device)
    for k in sys.argv[2:] or allboxes:
        t=time.time();propose(net,k,device);print('seconds',round(time.time()-t,2),flush=True)
