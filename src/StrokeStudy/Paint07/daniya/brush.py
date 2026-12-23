"""Render reviewed Bezier strokes at native resolution."""
from .context import cv,np,u
def normals(p):
    v=np.gradient(p,axis=0)
    return np.stack([-v[:,1],v[:,0]],axis=1)/np.maximum(.001,np.linalg.norm(v,axis=1,keepdims=True))

def geometry(line):
    z=np.linspace(0,1,max(32,int(line['length']*1.4)))
    t=np.array(line['nodes'])
    i=np.clip(np.searchsorted(t,z,side='right')-1,0,len(t)-2)
    r=(z-t[i])/(t[i+1]-t[i])
    polys=np.stack([(1-r)**3,3*r*(1-r)**2,3*r*r*(1-r),r**3],1)
    xy=np.einsum('ik,ikj->ij',polys,np.array(line['bezier'])[i])
    w=np.interp(z,np.linspace(0,1,len(line['widths'])),line['widths'])
    return xy,w
def color(base,palette):
    colors={}
    for name,(x,y,rad,q) in palette.items():
        a,b=np.round((np.array([x,y])+.5)*base.shape[0]/1024-.5).astype(int)
        patch=base[b-rad:b+rad+1,a-rad:a+rad+1].reshape(-1,3)
        order=np.argsort(patch@np.array([.114,.587,.299]))
        lo=max(0,int(q*len(order))-2)
        colors[name]=u(np.median(patch[order[lo:lo+5]],axis=0)).tolist()
    return colors
def dab(line,N):
    p,w=geometry(line)
    n=normals(p)
    xy=(p+.5)*N/1024-.5
    d=n*(.5*w[:,None]*N/1024)
    shape=np.concatenate([xy+d,(xy-d)[::-1]])
    S=6
    low=np.maximum(0,np.floor(shape.min(0)-2).astype(int))
    high=np.minimum(N,np.ceil(shape.max(0)+3).astype(int))
    h,wid=(high-low)[::-1]
    m=np.zeros((h*S,wid*S),'uint8')
    cv.fillPoly(m,[np.rint((shape-low+.5)*S-.5).astype('int32')],255)
    mask=cv.resize(m,(wid,h),interpolation=cv.INTER_AREA).astype('f')/255
    return tuple(low),mask
def render(N,lines,colors,protect):
    # Work in premultiplied BGR, unpremultiply once before storing a straight-alpha PNG.
    alpha=np.zeros((N,N),'f');rgb=np.zeros((N,N,3),'f')
    for line in lines:
        (x,y),mask=dab(line,N)
        h,w=mask.shape
        box=np.s_[y:y+h,x:x+w]
        a=mask*line['opacity']*(~protect[box])
        rgb[box]=rgb[box]*(1-a[:,:,None])+a[:,:,None]*np.array(colors[line['brush']],'f')
        alpha[box]=alpha[box]*(1-a)+a
    layer=u(np.dstack([rgb/np.maximum(1.e-7,alpha[:,:,None]),255*alpha]))
    layer[layer[:,:,3]==0]=0
    return layer
