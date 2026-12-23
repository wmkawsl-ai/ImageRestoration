"""Deterministic BGR(A) layer operations for Paint09."""
import cv2 as cv, numpy as np, hashlib, json
cv.setNumThreads(5)
def dump(p,d):p.write_text(json.dumps(d,ensure_ascii=False,indent=2),encoding='utf8')
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def load(p,flag=-1):
    v=cv.imread(str(p),flag)
    if v is None:raise FileNotFoundError(p)
    return v
def u(v):return np.clip(np.rint(v),0,255).astype('uint8')
def sat(v):return np.clip(v,0,1)
def rgb(p):return load(p,1)
def lum(a):return cv.cvtColor(a,cv.COLOR_BGR2GRAY)
def over(c,z):
    a=z[:,:,3:].astype('uint16')
    return ((a*z[:,:,:3]+(255-a)*c+127)//255).astype('uint8')
def solve(c,y,a):
    """At fixed straight RGB background choose nearest allowed alpha, then exact foreground RGB."""
    c=c.astype('f');t=y.astype('f')-c
    need=np.maximum(0,np.ceil((255*np.abs(t)-127)/np.maximum(1,np.where(t<0,c,255-c))))
    alpha=u(np.maximum(np.rint(a),need.max(axis=2)))
    rgb=u(c+255*t/np.maximum(alpha,1)[:,:,None])
    rgb[alpha==0]=0
    return np.dstack((rgb,alpha))
