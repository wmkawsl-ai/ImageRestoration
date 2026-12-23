"""Render C-style, matched donor layers into the Paint07 canvas. Never writes to prior stages."""
from transfer import *
from PIL import Image
def get_layers(k,seed):
    d=src(k)
    b=im(d/f'{seed}-aligned.png')
    if k in old['xy_square']:
        c,z=[im(Q/k/f'{seed}-{t}.png') for t in ['color','ink']]
    else:
        c,z=split(b,255-im(d/f'{seed}-line.png'))
    assert np.array_equal(over(c,z),b)
    return c,z
def scale(m,n):
    return cv.resize(m,(n,n),interpolation=cv.INTER_LINEAR if len(m)<n else cv.INTER_AREA)
def render(c0,z0,c,z,erase,add,paint):
    n=len(c0)
    # Straight color for the bottom layer, premultiplied alpha for both inks.
    a=z[:,:,3:4].astype('f')/255
    associated=scale(np.dstack([z[:,:,:3]*a,a]),n)
    prev=z0[:,:,3].astype('f')/255*(1-erase)
    alpha=prev+add*associated[:,:,3]
    out=z0.copy();bg=c0.copy()
    m=erase+add>0
    premul=prev[:,:,None]*z0[:,:,:3]+associated[:,:,:3]*add[:,:,None]
    out[m,:3]=u(premul[m]/np.maximum(1e-6,alpha[m,None]))
    out[m,3]=u(alpha[m]*255)
    bg[:]=u(c0*(1-paint[:,:,None])+scale(c,n)*paint[:,:,None])
    return bg,out
def joint(rules):
    first,second='chain','lowChain'
    x,y,n=allboxes[first];xx,yy,nn=allboxes[second]
    l=max(x,xx);r=min(x+n,xx+nn);top=yy+int(nn*.105);bottom=y+n-int(n*.105)
    def extract(k):
        u0,v0,h=allboxes[k]
        image=scale(im(src(k)/(str(rules[k][1])+'-aligned.png')),h)
        return image[top-v0:bottom-v0,l-u0:r-u0].astype('f')
    p,q=map(extract,[first,second])
    vote=np.abs(p-q).mean((1,2))
    edge=(np.abs(np.diff(p,axis=0,prepend=p[:1]))+np.abs(np.diff(q,axis=0,prepend=q[:1]))).mean((1,2))
    width=27
    cost=np.convolve(vote+edge,np.ones(width)/width,'valid')
    cut=top+int(cost.argmin())+width//2
    save(R/'join.json',dict(start=top,stop=bottom,cut=cut,mean_cost=float(cost.min())))
    return cut
def one(k,mode,seed,canvas,guard,used,strength=1,seam=None):
    x,y,n=allboxes[k];ix=np.s_[y:y+n,x:x+n]
    d=out(k)
    a,add,paint=result(k,mode,seed)
    a,add,paint=[unit(scale(p,n))*strength for p in (a,add,paint)]
    if mode=='bow':
        # Hard exclusion for pale fabric. Require depth on both the old and proposed
        # gold strokes to make a change near a bright interruption.
        native=im(src(k)/'base.png')
        y0=gray(native)
        blue=native[:,:,0].astype('f')-native[:,:,2]
        support=np.maximum(ramp((201-y0)/49)*ramp((219-sm(y0,6))/31),ramp((blue-36)/33))
        support*=1-ramp((y0-218)/20)
        for p in (a,add,paint):
            p*=support
            p*=np.maximum(ramp((p-.15)/.16),ramp((blue-35)/20))
    veto=guard[ix]|used[ix]
    if k in ('chain','lowChain'):
        yabs=np.arange(n)[:,None]+y
        if k=='chain':
            cross=ramp((seam+147-yabs)/72)
        else:
            # The second pass is allowed on the first chain segment only.
            cross=ramp((yabs-seam+31)/113)
            veto=guard[ix].copy()
        if guard[ix].any():
            cross=cross*ramp((dist(guard[ix])-1)/19)
        for p in (a,add,paint):p*=cross
    for p in (a,add,paint):
        p[veto]=0;p[p<.005]=0
    occ=(a+add+paint)>0
    write(d/'accepted.png',u(a*255))
    co,ink=canvas
    c0=co[ix];z0=ink[ix];before=over(c0,z0)
    if not occ.any():return dict(mode=mode,seed=seed,selected=0,changed=0)
    c,z=get_layers(k,seed)
    b,l=render(c0,z0,c,z,a,add,paint)
    after=over(b,l)
    assert not np.any(np.any(before!=after,2)&~occ)
    overlap=int((used[ix]&occ).sum())
    used[ix]|=occ;c0[:]=b;z0[:]=l
    return dict(mode=mode,seed=seed,selected=int(occ.sum()),changed=int(np.any(before!=after,2).sum()),overlap=overlap,strength=strength)
def compose():
    rules=read(R/'selection.json')
    bg,fg=im(Q/'color.png'),im(Q/'ink.png')
    prev=im(Q/'canvas.png')
    assert np.array_equal(over(bg,fg),prev)
    protected=im(V.with_name('patch-on-V8.png'))[:,:,3]>0
    assert protected.sum()==307
    used=np.zeros_like(protected);weights=np.zeros_like(protected,'uint8')
    coverage=np.zeros_like(weights);detected=np.zeros_like(weights)
    stats={}
    for k,(x,y,n) in allboxes.items():
        ix=np.s_[y:y+n,x:x+n]
        coverage[ix]+=1
        detected[ix]=np.maximum(detected[ix],scale(im(out(k)/'votes.png')[:,:,2],n))
    assert coverage.min()>0
    seam=joint(rules)
    for k,(mode,seed,weight) in rules.items():
        stats[k]=one(k,mode,seed,(bg,fg),protected,used,weight,seam)
        x,y,n=allboxes[k];ix=np.s_[y:y+n,x:x+n]
        weights[ix]=np.maximum(weights[ix],im(out(k)/'accepted.png'))
    full=over(bg,fg)
    change=np.any(full!=prev,2)
    assert not change[~used].any() and not used[protected].any()
    assert not any(t.get('overlap',0) for k,t in stats.items() if k!='lowChain')
    assert np.array_equal(used,weights>0)
    for k,(x,y,n) in allboxes.items():
        write(out(k)/'final.png',full[y:y+n,x:x+n])
    write(R/'color.png',bg);write(R/'ink.png',fg);write(R/'Daniya-Paint09.png',full)
    write(R/'density.png',weights);write(R/'votes.png',detected)
    write(R/'preview.png',cv.resize(full,(886,1920),interpolation=cv.INTER_AREA))
    save(R/'stats.json',dict(size=[3544,7680],covered=int((coverage>0).sum()),trigger=int((detected>127).sum()),
          protected=int(protected.sum()),outside=0,admitted=int(used.sum()),changed=int(change.sum()),windows=stats))
    print('changed',change.sum(),flush=True)
if __name__=='__main__':compose()
