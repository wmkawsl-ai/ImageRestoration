"""Stroke-level decisions. A seed belongs to a stroke, not to the window as a whole."""
import math
import re
from collections import defaultdict
import cv2 as cv
import numpy as np
from evidence import (require, layers, rect, resize, split, rgb, load, over, solve, u,
                      sat, adaptive)

def parse(text, data, binding):
    rows,notes,ids=[],{},set()
    header=False
    for i,line in enumerate(text.splitlines(),1):
        line=line.strip()
        if not line or line.startswith('#'):
            continue
        err=f'Decision line {i}: '
        if line.startswith('@'):
            require(not header and line=='@ '+binding,err+'wrong job or duplicate binding')
            header=True
            continue
        if line.startswith('window '):
            _,key,note=line.split(maxsplit=2)
            require(key in data['boxes'] and key not in notes and note.lower()!='pending',
                    err+'complete the visual review for '+key)
            notes[key]=note
            continue
        code,op,key,seed,width,gain,*fields=line.split()
        require(re.fullmatch(r'[\w-]{1,40}',code) and code not in ids,err+'unique ID required')
        ids.add(code)
        require(op in ('skip','lock','copy','tip','lift'),err+'unknown operation')
        seed=int(seed)
        require(key in data['boxes'] and seed in data['seeds'],err+'unknown source')
        x,y,n=data['boxes'][key]
        width=float(width)
        gain=float(gain)
        require(.25<=width<=min(160,n) and 0<=gain<=1,err+'invalid width or strength')
        require((gain==0)==(op in ('lock','skip')),err+'use 0 only for lock or skip')
        points=[]
        while fields and re.fullmatch(r'\d+,\d+',fields[0]):
            a,b=map(int,fields.pop(0).split(','))
            require(x<=a<x+n and y<=b<y+n,err+'outside '+key)
            points.append([a,b])
        require(fields and len(points)>=2 and len(set(map(tuple,points)))>=2,err+'need a path and reason')
        require(op!='tip' or (len(points)==4 and width<=40),err+'tip needs 4 controls, width <=40')
        rows.append(dict(id=code,op=op,window=key,seed=seed,width=width,strength=gain,
                         path=points,reason=' '.join(fields)))
    require(header and set(notes)==set(data['boxes']),'Review every window and retain its source binding')
    require(rows and {r['window'] for r in rows}==set(notes),'Include a decision for each window, even for a rejection')
    require(len(rows)<65535,'Too many decisions for owner map')
    return rows,notes

def brush(row,box):
    """Return tight, bounded local slices and a smooth support mask in full-canvas units."""
    x,y,n=box
    points=np.array(row['path'],np.float32)-[x,y]
    w=row['width']
    tip=row['op']=='tip'
    if tip:
        t=np.linspace(0,1,max(64,int(np.linalg.norm(np.diff(points,axis=0),axis=1).sum()*1.5)))[:,None]
        points=sum(math.comb(3,i)*(1-t)**(3-i)*t**i*pt for i,pt in enumerate(points))
    pad=math.ceil(1.6*w)+4
    l,top=np.maximum(0,np.floor(points.min(0)).astype(int)-pad)
    r,b=np.minimum(n,np.ceil(points.max(0)).astype(int)+pad+1)
    region=np.s_[top:b,l:r]
    xy=points-[l,top]
    h,ww=b-top,r-l
    if not tip:
        dist=np.ones((h,ww),np.uint8)
        cv.polylines(dist,[np.int32(xy)],False,0)
        d=cv.distanceTransform(dist,cv.DIST_L2,5)
        return region, adaptive.ramp((1.48*w-d)/max(.82*w,.5))
    # Subpixel pressure curve, including strokes close to the image border.
    tangent=np.gradient(xy,axis=0)
    normal=tangent[:,::-1]*[-1,1]/np.maximum(np.linalg.norm(tangent,axis=1)[:,None],1.e-5)
    offset=normal*(.50*w)*np.sin(np.pi*t)**.68*(.67+.66*t)
    scale=4 if h*ww<1600000 else 2
    grid=np.zeros((scale*h,scale*ww),np.uint8)
    contour=np.vstack((xy+offset,(xy-offset)[::-1]))
    cv.fillPoly(grid,[np.int32(np.rint((contour+.5)*scale-.5))],255,cv.LINE_AA)
    mask=cv.resize(grid,(ww,h),interpolation=cv.INTER_AREA).astype('f')/255
    return region,adaptive.blur(mask,.47)

def donor(job,k,seed,n):
    folder=job/'candidates'/k
    im=rgb(folder/f'{seed}-aligned.png')
    c,z=split(im,255-load(folder/f'{seed}-line.png',0))
    require(np.array_equal(over(c,z),im),'Donor split failed')
    a=z[:,:,3:].astype('f')/255
    prem=resize(np.dstack((z[:,:,:3]*a,a)),n)
    return resize(im,n),resize(c,n),prem

def mix(c,z,donor_c,prem,amount,lift):
    """Keep original low-frequency palette. Transfer alpha in premultiplied space."""
    added=prem[:,:,3]
    erase=amount*np.where(lift,1.,.72+.28*sat(added*4))
    insert=amount*np.where(lift,np.float32(.17),np.float32(1.))
    paint=amount*np.where(lift,np.float32(1.),np.float32(.76))
    retained=np.minimum((z[:,:,3].astype('f')/255)*(1-erase),1-insert*added)
    a=retained+insert*added
    col=u(c+(donor_c.astype('f')-c)*paint[:,:,None])
    ink=u((z[:,:,:3]*retained[:,:,None]+prem[:,:,:3]*insert[:,:,None])/np.maximum(a[:,:,None],1.e-7))
    return col,np.dstack((ink,u(a*255)))

def shade_tip(r,base,im,c,z,weight):
    sample=cv.dilate((weight>.005).astype('uint8'),np.ones((7,7),np.uint8))>0
    if not sample.any():
        return z
    tone=lambda image:np.percentile(image[sample],6,axis=0)
    color=u(.54*tone(im)+.46*tone(base))
    r['inkRGB']=color[::-1].tolist()
    target=u(np.minimum(base,base+(color.astype('f')-base)*weight[:,:,None]))
    alpha=z[:,:,3].astype('f')
    return solve(c,target,alpha+(255-alpha)*weight)

def crossfade(c0,z0,c1,z1,w):
    """Two independently rendered proposals, blended without a hard switch."""
    t=w[:,None]
    ca=u(c0+t*(c1.astype('f')-c0))
    a0=(1-t)*z0[:,3:]
    a1=t*z1[:,3:]
    prem=a0*z0[:,:3]+a1*z1[:,:3]
    ink=u(prem/np.maximum(a0+a1,1e-7))
    return ca,np.hstack((ink,u(a0+a1)))

def compose(job,out,data,plan):
    """Render every proposal against the same clean base. Never feed a previous output back."""
    b,c,z,protected=layers(job)
    target_c,target_z=c.copy(),z.copy()
    owner=np.zeros(protected.shape,np.uint16)
    best=np.zeros(protected.shape,'f')
    groups=defaultdict(list)
    rows=[dict(r,pixels=0) for r in plan]
    for i,row in enumerate(rows,1):
        k=row['window']
        if row['op']=='lock':
            box=data['boxes'][k]
            j,w=brush(row,box)
            protected[rect(box)][j]|=w>0
        elif row['op']!='skip':
            groups[(k,row['seed'])].append((i,row))
    tips=[]
    for (k,seed),items in groups.items():
        box=data['boxes'][k]
        ix=rect(box)
        n=box[2]
        im,dc,prem=donor(job,k,seed,n)
        evidence=resize(load(out/'evidence'/f'{k}-{seed}-support.png',0),n).astype('f')/255
        safe=adaptive.ramp(cv.distanceTransform((~protected[ix]).astype('uint8'),cv.DIST_L2,5)/3.)
        group=np.zeros((n,n),'f')
        local=np.zeros((n,n),np.uint16)
        for idx,r in items:
            j,weight=brush(r,box)
            weight*=safe[j]*r['strength']
            if r['op']=='copy':
                weight*=evidence[j]
            if r['op']=='tip':
                # Sample the designated donor now. Re-apply the pressure envelope to
                # the chosen ink only after all overlapping paired transfers are resolved.
                tips.append((idx,r,ix,j,im[j].copy(),weight))
                continue
            use=weight>group[j]
            group[j][use]=weight[use]
            local[j][use]=idx
        if not group.any():
            continue
        a,b0,w,h=cv.boundingRect((group>0).astype('uint8'))
        roi=np.s_[b0:b0+h,a:a+w]
        amount=group[roi]
        lift=np.array([False]+[r['op']=='lift' for r in rows])[local[roi]]
        nc,nz=mix(c[ix][roi],z[ix][roi],dc[roi],prem[roi],amount,lift)
        active=(amount>0)&np.any(over(nc,nz)!=b[ix][roi],2)
        score=best[ix][roi]
        dst_c,dst_z=target_c[ix][roi],target_z[ix][roi]
        conflict=active&(score>0)
        if conflict.any():
            f=amount[conflict]**2
            nc[conflict],nz[conflict]=crossfade(dst_c[conflict],dst_z[conflict],
                nc[conflict],nz[conflict],f/(f+score[conflict]**2))
        chosen=active&(amount>score)
        owner[ix][roi][chosen]=local[roi][chosen]
        score[chosen]=amount[chosen]
        dst_c[active]=nc[active]
        dst_z[active]=nz[active]
    for idx,r,ix,j,im,weight in tips:
        color,ink=target_c[ix][j],target_z[ix][j]
        start=over(color,ink)
        blended=shade_tip(r,start,im,color,ink,weight)
        use=(weight>0)&np.any(over(color,blended)!=start,2)
        ink[use]=blended[use]
        owner[ix][j][use]=idx
    result=over(target_c,target_z)
    diff=np.any(result!=b,axis=2)
    cancelled=(~diff)&(owner!=0)
    target_c[cancelled]=c[cancelled]
    target_z[cancelled]=z[cancelled]
    owner[cancelled]=0
    layerdiff=np.any(target_c!=c,axis=2)|np.any(target_z!=z,axis=2)
    require(np.array_equal(diff,owner>0) and np.array_equal(layerdiff,diff),'Change outside accepted stroke')
    require(not np.any(diff&protected),'Protected change')
    counts=np.bincount(owner.ravel(),minlength=len(rows)+1)
    for r,count in zip(rows,counts[1:]):
        r['pixels']=int(count)
    stats=dict(size=data['size'],base=data['files']['base/merged.png'],source=data['source'],
               protected=int(protected.sum()),protected_changed=0,outside_changed=0,
               changed=int(diff.sum()),decisions=rows)
    return dict(result=result,color=target_c,ink=target_z,owner=owner,protected=protected.astype('uint8')*255),stats
