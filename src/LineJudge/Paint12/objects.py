"""Paint12. Joint signed lighting per reviewed object, on the unchanged Paint10 canvas."""
from pathlib import Path
import re
import sys
import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / 'Paint11'))
from blocks import DONORS, require, rgb, load, over, sat, u
from paint import polygon, area_mask, gradient, donor, lockmap

SHAPE = (1568, 1664)
WINDOW = (0, 0, 1664)
GROUPS = ('H', 'E', 'C')

def parse(path, binding):
    lines = [s.strip() for s in path.read_text(encoding='utf-8-sig').splitlines()
             if s.strip() and not s.startswith('#')]
    require(lines and lines.pop(0) == '@ '+binding, 'Wrong binding')
    records = []
    for line in lines:
        if line.startswith(':'):
            header, title, why = (s.strip() for s in line[1:].split('|'))
            code, main, second, amount, limit = header.split()
            require(re.fullmatch('[HEC][0-9]+', code) and title and why, 'Object id or review')
            require(main in DONORS and second in DONORS and main != second, code)
            obj = dict(id=code, main=main, support=second, gain=float(amount), limit=float(limit),
                       label=title, reason=why, shapes=[])
            require(0 < obj['gain'] <= 1.5 and 1 <= obj['limit'] <= 50, code)
            records.append(obj)
            continue
        kind, soft, value, points = line.split(maxsplit=3)
        require(records and kind in ('m','s','r','p') and 0 <= float(soft) <= 30, line)
        v = polygon(points)
        require((v >= 0).all() and (v < SHAPE[::-1]).all(), line)
        if kind == 's':
            value = list(map(float, value.split(',')))
            require(len(value) in (1,3) and max(map(abs,value)) <= 50, line)
        elif kind in ('m','p'):
            require(value=='-', line)
        else:
            require(re.fullmatch(r'\d+,\d+/\d+,\d+(/[a-fA-F0-9]{6}){2,}',value),line)
        obj['shapes'].append(dict(type=kind, sigma=float(soft), value=value, path=points))
    require(len({r['id'] for r in records}) == len(records) and
            {r['id'][0] for r in records} == set(GROUPS), 'Missing or duplicate reviews')
    for row in records:
        require(any(s['type']=='m' for s in row['shapes']),row['id'])
    return records

def plane(row):
    """Only the reviewed silhouette authorizes changes. All internal facets are clipped."""
    masks = [(s,*area_mask(s, WINDOW)[::2]) for s in row['shapes'] if s['type']!='p']
    y,x = np.min([[sl[0].start,sl[1].start] for _,sl,_ in masks],axis=0)
    r,b = np.max([[sl[1].stop,sl[0].stop] for _,sl,_ in masks],axis=0)
    b = min(b, SHAPE[0])
    roi = np.s_[y:b,x:r]
    shape = (b-y,r-x)
    coverage = np.zeros(shape,'f')
    forms = np.zeros((*shape,3),'f')
    repair = []
    for s,sl,m in masks:
        k = s['type']
        rel = np.s_[sl[0].start-y:sl[0].stop-y,sl[1].start-x:sl[1].stop-x]
        m = m[:b-sl[0].start]
        if k == 'm':
            np.maximum(coverage[rel],m,out=coverage[rel])
        elif k == 'r':
            repair.append((rel,m,gradient(s['value'],sl)[:m.shape[0]]))
        else:
            forms[rel] += m[:,:,None] * np.float32(s['value'][::-1])
    return roi,coverage,forms,repair

def blur(x,sigma):
    return cv.GaussianBlur(x,(0,0),sigma)

def weighted(a,w):
    return float(np.sum(a*w,dtype=np.float64)/max(1.e-6,w.sum(dtype=np.float64)))

def gray(bgr):
    return cv.cvtColor(bgr,cv.COLOR_BGR2GRAY)

def evidence(cache, key, roi, matte, ref, cap):
    # Intersect the donor window with the object. No reflected or padded candidate data.
    (x,y,n),guide,conf = cache[key]
    a,b = roi
    yy,xx = max(a.start,y),max(b.start,x)
    end,right = min(a.stop,y+n),min(b.stop,x+n)
    require(yy<end and xx<right, 'Review outside '+key)
    view = np.s_[yy-a.start:end-a.start,xx-b.start:right-b.start]
    patch = np.s_[yy-y:end-y,xx-x:right-x]
    raw = np.zeros_like(matte)
    w = np.zeros_like(matte)
    raw[view] = guide[patch]-ref[view]
    # Ignore line residues, displaced material boundaries and unreliably de-inked pixels.
    w[view] = conf[patch]*sat((cap*2.4+9-np.abs(raw[view]))/(cap*1.55+4))
    w *= matte
    require(w.sum()>20, 'Insufficient overlap '+key)
    raw = np.clip(raw-weighted(raw,w),-cap,cap)
    def band(sigma):
        den = blur(w,sigma)
        return blur(raw*w,sigma)/np.maximum(den,.025),sat(den*3)
    smooth,ok = band(2.05)
    broad,_ = band(13)
    return smooth,broad,ok

def design(row, cache, roi, w, corrected):
    y = gray(corrected)
    cap = row['limit']
    f,b,s = evidence(cache,row['main'],roi,w,y,cap)
    g,c,t = evidence(cache,row['support'],roi,w,y,cap)
    # A supporting view can soften a disagreement, never veto the full lit side.
    agreement = 1.-.42*t*sat(np.abs((f-b)-(g-c))/(cap*.73))
    form = .72*b+.28*(t*c+(1-t)*b)
    relief = agreement*(f-b)+.17*t*(g-c)
    return row['gain']*s*np.clip(.85*form+relief,-cap,cap)

def balance(raw, bg, w, cap):
    # One exposure offset ties illuminated and shadowed facets together. Account for
    # highlight clipping while retaining the small authored chromatic differences.
    raw = np.clip(raw,-cap,cap)
    offset = 0.
    headroom = np.maximum(255.-bg,0)
    knee = headroom*.40
    tail = headroom-knee
    near_white = sat((bg-242.)/12.)
    cream = sat((bg[:,:,2]-bg[:,:,0])/12.)*sat((bg[:,:,0]-200.)/30.)
    for _ in range(5):
        diff = np.clip(raw-offset, -cap, cap)
        # Compress only the part of the highlight that approaches the channel limit.
        excess = np.maximum(diff-knee,0)
        delta = np.minimum(knee,diff) + tail*excess/(tail+excess+1.e-6)
        delta = np.minimum(delta,headroom-.62*near_white*np.minimum(headroom,1))
        # For highlights on cream hair, red often has only a few levels left.
        # Reduce the unequal channel lift instead of letting it bleach to blue-white.
        spill = np.maximum(diff-delta,0.)
        delta -= .34*cream[:,:,None]*np.minimum(np.maximum(delta,0.),
                                            np.maximum(spill[:,:,2:]-spill,0.))
        diff = np.maximum(-bg,delta)
        offset += weighted(gray(diff),w)
    return diff

def render(p10, job, data, plan):
    base = rgb(p10/'final/color.png')
    ink = load(p10/'final/ink.png')
    require(base.shape[:2] == SHAPE and np.array_equal(over(base,ink),rgb(p10/'final/result.png')),
            'Input size or composite mismatch')
    protected = lockmap(p10,job,data)
    for row in plan:
        for s in row['shapes']:
            if s['type']=='p':
                sl,_,mask = area_mask(s,WINDOW)
                dst = protected[sl]
                dst |= mask[:len(dst)]>0
    guard = sat(cv.distanceTransform((~protected).astype('uint8'),cv.DIST_L2,5)/5.)
    guard *= 1-(ink[:,:,3].astype('f')/255)**2
    cache = {}
    for key in sorted({r[k] for r in plan for k in ['main','support']}):
        box = data['boxes'][DONORS[key][0]]
        img,conf = donor(job,key,box[2])
        cache[key] = (box,gray(img),conf)
    accum = np.zeros(base.shape,'f')
    ws = np.zeros(SHAPE,'f')
    owner = np.zeros(SHAPE,'uint8')
    peak = np.zeros(SHAPE,'f')
    report,steps = [],{}
    def composite():
        return u(base+accum/np.maximum(1.,ws[:,:,None]))
    for group in GROUPS:
        for row in plan:
            if row['id'][0] != group:
                continue
            roi,m,forms,repairs = plane(row)
            w = m*guard[roi]
            orig = base[roi].astype('f')
            corrected = orig.copy()
            for sl,k,ramp in repairs:
                # Repair low-chroma extraction stairs without whitening the dark band.
                pix = corrected[sl]
                valid = sat((46-np.ptp(pix,axis=2))/16)*sat((gray(pix)-126)/30)
                pix += (ramp-pix)*(k*valid)[:,:,None]
            h3 = design(row,cache,roi,w,corrected)
            delta = balance(forms+h3[:,:,None],corrected,w,row['limit'])
            neutral = balance(forms,corrected,w,row['limit'])
            addition = (corrected-orig+delta)*w[:,:,None]
            accum[roi] += addition
            ws[roi] += w
            owner[roi][w>peak[roi]]=len(report)+1
            np.maximum(peak[roi],w,out=peak[roi])
            count = int(np.any(u(orig+addition)!=orig,2).sum())
            h3count = int(np.any(u(orig+addition)!=u(orig+addition+(neutral-delta)*w[:,:,None]),2).sum())
            require(count and h3count,'Empty object or donor '+row['id'])
            report.append({**{k:v for k,v in row.items() if k!='shapes'},
                           'bbox':[int(roi[j].start) for j in (1,0)]+[int(roi[j].stop) for j in (1,0)],
                           'written':count,'h3_effect':h3count,'luma_shift':round(weighted(gray(delta),w),3)})
        steps[group]=composite()
    color=steps['C']
    merged=over(color,ink)
    change=np.any(color!=base,2)
    require(not np.any(change & ((ws==0)|protected)), 'Unapproved change')
    return dict(color=color,ink=ink,result=merged,protected=255*protected.astype('uint8'),
                allowed=255*(ws>0).astype('uint8'),owner=owner),steps,report
