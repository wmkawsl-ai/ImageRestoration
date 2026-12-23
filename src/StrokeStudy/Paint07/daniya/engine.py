"""Material-specific, pixelwise transfer. Areas and correspondences supplied by visual review."""
from .context import *
from scipy.interpolate import RBFInterpolator
def smooth(a,s):
    # Large, slowly varying fields at reduced resolution.
    if s<=6:return g(a,s)
    f=max(2,int(s/3.4)); h,w=a.shape[:2]
    small=cv.resize(a,(w//f,h//f),interpolation=cv.INTER_AREA)
    return cv.resize(g(small,s/f),(w,h),interpolation=cv.INTER_CUBIC)
def interp_img(im,points,n):
    # Fit displacement from observed V8.1 landmarks to the matching H3 landmarks.
    if not points:return size(im,n)
    return cv.remap(im,coords(points,n),None,cv.INTER_CUBIC,borderMode=cv.BORDER_REFLECT101)
def coords(points,n):
    p=np.float64(points)
    loc=p[:,:2];d=p[:,2:]-loc*1024/n
    tps=RBFInterpolator(loc/200,d,kernel='thin_plate_spline',smoothing=.0007)
    axis=(np.arange(n//4)+.5)*n/(n//4)-.5
    grid=np.stack(np.meshgrid(axis,axis),axis=2)
    step=tps(grid.reshape(-1,2)/200).reshape(grid.shape)
    displacement=cv.resize(step.astype('f'),(n,n),interpolation=cv.INTER_CUBIC)
    q=np.arange(n,dtype='f')*1024/n
    displacement[:,:,0]+=q[None,:];displacement[:,:,1]+=q[:,None]
    return displacement
def lum3(v):
    return lum(np.ascontiguousarray(v,dtype='f'))[:,:,None]
def blend(a,b,w):
    return a+(b-a)*w[:,:,None]
class Transfer:
    def __init__(self,k,units=None):
        self.k=k;self.d=R/k
        self.c0=rgb(self.d/'color0.png');self.z0=load(self.d/'lines0.png')
        self.c=self.c0.astype('f');self.n=len(self.c)
        self.s=self.n/(units or self.n)
        self.guard=load(self.d/'guard.png',0)>0
        self.old=self.z0[:,:,3].astype('f')/255
        self.new=load(self.d/'p6.png')[:,:,3].astype('f')/255
        self.er=np.zeros_like(self.old)
        self.tint=np.zeros_like(self.c);self.add=np.zeros_like(self.er)
        self.log=[]
        self.refs={}
        self.color_area=np.zeros_like(self.old)
    def oval(self,x,y,rx,ry,blur=1,angle=0):
        m=np.zeros_like(self.old)
        cv.ellipse(m,(round(x*self.s),round(y*self.s)),(round(rx*self.s),round(ry*self.s)),angle,0,360,1,-1)
        return sat(smooth(m,blur*self.s))
    def poly(self,xy,blur=1):
        m=np.zeros_like(self.old)
        cv.fillPoly(m,[np.rint(np.array(xy).reshape(-1,2)*self.s).astype('int32')],1)
        return sat(smooth(m,blur*self.s))
    def ref(self,s,pts=None):
        tag=(s,str(pts))
        if tag not in self.refs:
            a=rgb(self.d/f'{s}-color.png')
            b=load(self.d/f'{s}-ink.png')[:,:,3]
            v=interp_img(np.dstack((a,b)),pts,self.n)
            self.refs[tag]=(v[:,:,:3].astype('f'),v[:,:,3].astype('f')/255)
        return self.refs[tag]
    def paint(self,name,ref,mask,intensity=.8,radius=14,values=.6,hue=.44,maxdark=50,maxlight=55,clean=.85):
        # Transfer broad values, independently scaled luminance/chroma detail, without pasting H3 outlines.
        c,ink=ref
        c=g(c,clean*self.s)
        delta=c-self.c
        low=smooth(delta,radius*self.s)
        high=delta-low
        raw=high+low*values
        y=lum3(raw)
        delta=np.clip(y,-maxdark,maxlight)+np.clip(raw-y,-36,36)*hue
        w=sat(mask*intensity)*(1-.48*ink)
        w[self.guard]=0
        self.color_area=np.maximum(self.color_area,w)
        self.c=np.clip(self.c+delta*w[:,:,None],0,255).astype('f')
        self.log.append(dict(field=name,layer='color',pixels=int((w>.05).sum()),mean_effect=round(float(np.mean(np.abs((delta*w[:,:,None])[w>.05]))),2) if (w>.05).any() else 0))
    def remove(self,name,mask,amount,ref=None):
        # Subtract alpha only from older strokes, never from the foreground Paint06 pass.
        support=0 if ref is None else cv.dilate(ref[1],cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7)))
        m=sat(mask*amount*(1-.82*support))
        m[self.guard]=0
        self.er=np.maximum(self.er,m)
        self.log.append(dict(field=name,layer='old ink attenuation',pixels=int(((self.old-self.new)*m>.02).sum())))
    def accent(self,name,ref,mask,ink_bgr,strength,cap=.65):
        # Harvest the actual aligned ink opacity. Keep the V8.1 palette.
        m=sat(g(ref[1],.42*self.s))*mask*strength
        m=np.minimum(m,cap)*(1-.87*self.new)
        m[self.guard]=0
        self.tint=blend(self.tint,np.array(ink_bgr,'f'),m)
        self.add+=m*(1-self.add)
        self.log.append(dict(field=name,layer='candidate ink',pixels=int((m>.02).sum())))
    def result(self):
        na=self.new
        color=u(self.c)
        layer=self.z0.copy()
        # Work in premultiplied colors, removing only the fraction of ink beneath the accepted Paint06 marks.
        a=self.old
        aa=np.minimum(na,a)
        under=a-aa
        premul=layer[:,:,:3]*a[:,:,None]
        p6=load(self.d/'p6.png')
        front=p6[:,:,:3]*aa[:,:,None]
        adj=front+(premul-front)*(1-self.er[:,:,None])
        alf=a-under*self.er
        premul=adj*(1-self.add[:,:,None])+self.tint
        alf=alf*(1-self.add)+self.add
        m=(np.abs(alf-a)>.5/255)|(self.add>.5/255)
        layer[m,:3]=u(premul[m]/np.maximum(alf[m,None],1e-6))
        layer[m,3]=u(255*alf[m])
        layer[self.guard]=self.z0[self.guard]
        color[self.guard]=self.c0[self.guard]
        assert not np.any(diff(color,self.c0)&(self.color_area<=0))
        assert not np.any(diff(layer,self.z0)&(self.er+self.add==0))
        write(self.d/'color.png',color);write(self.d/'ink.png',layer)
        co=over(color,self.z0);out=over(color,layer)
        write(self.d/'C.png',co);write(self.d/'D.png',out)
        # Green for raised opacity, red for removed opacity, grey for color change.
        inc=layer[:,:,3].astype('f')-self.z0[:,:,3].astype('f')
        vis=np.abs(color.astype('f')-self.c0).max(2)
        write(self.d/'effect.png',np.stack([vis*3,vis*3+np.maximum(inc,0)*4,vis*3+np.maximum(-inc,0)*4],-1))
        write(self.d/'masks.png',np.stack([self.color_area,self.add,self.er],2)*255)
        dump(self.d/'edits.json',self.log)
        print(self.k,'color',int(diff(self.c0,color).sum()),'new',int((inc>0).sum()),'removed/less',int((inc<0).sum()),flush=True)
        return out
