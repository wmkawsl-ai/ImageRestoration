"""Reviewed Paint13 assembly. Coordinates are pixels on the 4x canvas."""
import json
import sys
from pathlib import Path
from urllib.parse import quote
from tempfile import mkdtemp

import cv2 as cv
import numpy as np

from seams import find_cut
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'Paint11'))
from paint import polygon
from evidence import (digest, fingerprint, load, over, read, rect, rel, reopen,
                      require, rgb, save, split, u, write)
from execution import layered, preview, verify_psd

cv.ocl.setUseOpenCL(False)
cv.setNumThreads(3)


def validate(spec, data, binding):
    boxes = data['boxes']
    w, h = data['size']
    require(set(spec) == {'binding', 'windows', 'edits', 'protect'} and spec['binding'] == binding,
            'Use the review.json generated for this input')
    choices = spec['windows']
    require(set(choices) == set(boxes), 'Review all windows')
    for k, entry in choices.items():
        tile = k.startswith('tile')
        require(set(entry) == ({'note','pick','left','top'} if tile else {'note'}), 'Unexpected fields for '+k)
        require(isinstance(entry['note'], str) and entry['note'].strip().lower() not in ('','pending'),
                'Add an observation for '+k)
        if tile:
            pick = entry['pick']
            require(pick == 'base' or (type(pick) is int and pick in data['seeds']), 'Choose a seed or base for '+k)
            for side in ('left','top'):
                require(type(entry[side]) in (int,float) and 0 <= entry[side] <= 1, 'Invalid seam position for '+k)
    require(isinstance(spec['protect'], dict), 'Expected named protected rectangles')
    for name, bounds in spec['protect'].items():
        require(name.strip() and len(bounds)==4 and all(type(i) is int for i in bounds)
                and 0 <= bounds[0] < bounds[2] <= w and 0 <= bounds[1] < bounds[3] <= h,
                'Invalid protection box '+name)
    allowed = {f'{k}/{s}' for k in boxes for s in data['seeds']} | {'base','source'}
    ids = set()
    require(isinstance(spec['edits'],list) and len(spec['edits']) < 65535, 'Invalid edits')
    for e in spec['edits']:
        require(set(e)=={'id','from','feather','path','note'}, 'Unexpected edit fields')
        require(isinstance(e['id'],str) and e['id'].strip() and e['id'] not in ids, 'Unique edit ID required')
        ids.add(e['id'])
        require(e['from'] in allowed and type(e['feather']) in (int,float) and .25 <= e['feather'] <= 80
                and isinstance(e['note'],str) and e['note'].strip().lower() not in ('','pending'),
                'Check donor, feather and reason for '+e['id'])
        points = polygon(e['path'])
        require(np.all(points>=0) and np.all(points < (w,h)), 'Edit outside canvas '+e['id'])


def grid(data):
    """Recover the actual Restore grid, including single-tile and non-square cases."""
    tiles = {(x,y):(k,n) for k,(x,y,n) in data['boxes'].items() if k.startswith('tile')}
    require(tiles and len(tiles)==sum(k.startswith('tile') for k in data['boxes']), 'Missing or duplicate tiles')
    xs, ys = [sorted({p[i] for p in tiles}) for i in (0,1)]
    n = next(iter(tiles.values()))[1]
    require(len(tiles)==len(xs)*len(ys) and all(side==n for _,side in tiles.values()), 'Inconsistent tile grid')
    for axis, size in zip((xs,ys),data['size']):
        require(axis[0]==0 and axis[-1]+n==size and all(r-l<n for l,r in zip(axis,axis[1:])),
                'Expected complete overlapping rows and columns')
    return xs, ys, n, {p:key for p,(key,_) in tiles.items()}


def join(a, b, center, size):
    """Join an overlap in place. Measure the seam at approximately the H3 scale."""
    h, w = a.shape[:2]
    require(a.shape == b.shape and h and w, 'Empty or mismatched overlap')
    span = max(40, round(1024*w/size))
    height = max(2, round(1024*h/size))
    method = cv.INTER_AREA if size > 1024 else cv.INTER_LINEAR
    x = (np.arange(span,dtype='f')+.5)*w/span-.5
    if not np.isscalar(center):
        center = np.interp((np.arange(height)+.5)*h/height, *center)[:,None]
    route = find_cut(cv.resize(a,(span,height),interpolation=method),
                     cv.resize(b,(span,height),interpolation=method),center)
    seam = np.interp((np.arange(h)+.5)*height/h-.5,np.arange(height),route)
    col = (np.arange(w,dtype='f')+.5)*span/w-.5
    for y in range(0,h,256):
        sl = slice(y,y+256)
        weight = np.clip(.5+(col[None,:]-seam[sl,None])/12,0,1).astype('f')
        weight = (weight*weight*(3-2*weight))[:,:,None]
        a[sl] = u(a[sl] + (b[sl].astype('f')-a[sl])*weight)
    return dict(length=h, overlap=w, min=float(x[route.min()]), max=float(x[route.max()]),
                path=fingerprint(route.tolist()))


def candidate(job, data, tag):
    k, seed = tag.split('/')
    x, y, n = data['boxes'][k]
    d = job/'candidates'/k
    image = rgb(d/(seed+'-aligned.png'))
    ink = 255-load(d/(seed+'-line.png'),0)
    require(image.shape==(1024,1024,3) and ink.shape==(1024,1024), 'Invalid candidate '+tag)
    both = np.dstack((image,ink))
    return cv.resize(both,(n,n),interpolation=cv.INTER_AREA if n<1024 else cv.INTER_CUBIC), x, y


def stitch(job, data, spec, base):
    xs, ys, n, keys = grid(data)
    width, height = data['size']
    out = np.empty((height,width,4),np.uint8)
    routes = {}
    bottom = 0
    for y in ys:
        row = np.empty((n,width,4),np.uint8)
        end = 0
        tops = []
        for x in xs:
            k = keys[x,y]
            choice = spec['windows'][k]
            tops.append(choice['top'])
            pick = choice['pick']
            a = base[rect(data['boxes'][k])] if pick=='base' else candidate(job,data,f'{k}/{pick}')[0]
            if x:
                routes['left/'+k] = join(row[:,x:end], a[:,:end-x],choice['left'],n)
            row[:,end:x+n] = a[:,end-x:]
            end = x+n
        if y:
            centers = (np.asarray(xs) + n/2,tops)
            routes['top/'+keys[0,y]] = join(out[y:bottom].swapaxes(0,1),row[:bottom-y].swapaxes(0,1),centers,n)
        out[bottom:y+n] = row[bottom-y:]
        bottom = y+n
    return out, routes


def correct(job, data, spec, base, frame):
    """Limit each edit to its actual source and exclude all protected pixels."""
    w, h = data['size']
    locks = np.zeros((h,w),bool)
    used = np.zeros((h,w),np.uint16)
    for l,t,r,b in spec['protect'].values():
        locks[t:b,l:r] = True
    stats = []
    tag = None
    for i,e in enumerate(spec['edits'],1):
        if tag != e['from']:
            tag = e['from']
            x = y = 0
            if tag=='base':
                donor = base
            elif tag=='source':
                donor = np.dstack((cv.resize(rgb(job/'source.png'),(w,h),interpolation=cv.INTER_CUBIC),
                                   np.zeros((h,w),np.uint8)))
            else:
                donor,x,y = candidate(job,data,tag)
        path = polygon(e['path'])
        sigma = e['feather']
        pad = int(4*sigma)+6
        l,t = np.maximum(np.floor(path.min(0)).astype(int)-pad,0)
        r,b = np.minimum(np.ceil(path.max(0)).astype(int)+pad,(w,h))
        region = np.s_[t:b,l:r]
        m = np.zeros((b-t,r-l),np.uint8)
        cv.fillPoly(m,[np.int32(np.rint((path-[l,t])*16))],255,cv.LINE_AA,shift=4)
        m = cv.GaussianBlur(m.astype('f')/255,(0,0),sigma)
        m[locks[region]] = 0
        valid = ((np.arange(t,b)>=y) & (np.arange(t,b)<y+len(donor)))[:,None] & (
            (np.arange(l,r)>=x) & (np.arange(l,r)<x+donor.shape[1]))[None,:]
        require(not np.any((m>0)&~valid),'Feather outside donor for '+e['id'])
        sel = m>0
        dy,dx = np.nonzero(sel)
        a = frame[region][sel]
        patch = donor[dy+t-y,dx+l-x]
        result = u(a+(patch.astype('f')-a)*m[sel,None])
        count = int(np.any(result[:,:3]!=a[:,:3],1).sum())
        require(count, 'Inactive correction '+e['id'])
        frame[region][sel] = result
        used[region][sel] = i
        stats.append(dict(id=e['id'],changed=count))
    return used, locks, stats


def render(job, data, spec):
    base = np.dstack((rgb(job/'base/merged.png'),load(job/'base/ink.png')[:,:,3]))
    frame, routes = stitch(job, data, spec, base)
    before = frame[:,:,:3].copy()
    used, locks, stats = correct(job,data,spec,base,frame)
    result = np.ascontiguousarray(frame[:,:,:3])
    changed = np.any(before!=result,2)
    require(not changed[locks].any() and not changed[used==0].any(),'Out-of-bounds correction')
    color, ink = split(result,frame[:,:,3])
    require(np.array_equal(over(color,ink),result),'Layer composite mismatch')
    images = dict(result=result,preview=preview(result),stitched=before,color=color,ink=ink,
                  changes=changed.astype(np.uint8)*255,regions=used,protected=locks.astype(np.uint8)*255)
    return images,dict(size=data['size'],seams=routes,corrections=stats,changed=int(changed.sum()),
                       outsideChanges=0,protectedChanges=0,layerRoundTrip=True)


def viewer(job, folder, refs):
    urls = {key:quote(rel(job/file, folder),safe='/:') for key,file in refs.items()}
    return (HERE/'compare.html').read_text(encoding='utf8').replace(
        '/*REFS*/{}',json.dumps(urls,ensure_ascii=False).replace('<',r'\u003c'))


def export(folder,job,images,report,refs):
    for name,pixels in images.items():
        write(folder/(name+'.png'),pixels)
    layered.export(folder,'result')
    (folder/'index.html').write_text(viewer(job,folder,refs),encoding='utf8')
    verify(folder,job,images,report,refs)
    save(folder/'audit.json',report)


def verify(folder,job,images,report,refs):
    for name,pixels in images.items():
        require(np.array_equal(load(folder/(name+'.png')),pixels),'Output changed: '+name)
    verify_psd(folder/'result.psd',images)
    require(read(folder/'psd.json')['sha256']==digest(folder/'result.psd'),'PSD metadata mismatch')
    require((folder/'index.html').read_text(encoding='utf8') == viewer(job,folder,refs),'Comparison page changed')
    report['psdPlanes'] = 7
    names = [k+'.png' for k in images]+['result.psd','psd.json','index.html']
    report['files'] = {k:digest(folder/k) for k in names}


def export_base(job, *, checking):
    """Export V8.1 directly, keeping its original Color and Ink planes."""
    final = job/'final'
    meta = read(job/'job.json')
    base = job/'base'
    signed = read(base/'verification.json')
    require(digest(job/'source.png') == meta['rgb_sha256'], 'Source mismatch')
    for name in ('color.png','ink.png','merged.png','patch-on-V8.png'):
        require(digest(base/name)==signed['hashes'][name], 'Base changed: '+name)
    result, color, ink = rgb(base/'merged.png'), rgb(base/'color.png'), load(base/'ink.png')
    size = list(result.shape[1::-1])
    require(size == signed['size'] == [4*i for i in meta['size']], 'Wrong CPU output size')
    require(np.array_equal(over(color,ink),result), 'Base layers changed')
    report = dict(version='V8.1-CPU', source=meta['source_sha256'], size=size,
                  job=digest(job/'job.json'), base=digest(base/'verification.json'), layerRoundTrip=True)
    images = dict(result=result, preview=preview(result), color=color, ink=ink)
    refs = {'Original':'source.png'}
    if checking:
        verify(final,job,images,report,refs)
        require(report==read(final/'audit.json'), 'CPU audit mismatch')
    else:
        require(not final.exists(), 'Use a fresh CPU job')
        folder = Path(mkdtemp(dir=job,prefix='.cpu-'))
        export(folder,job,images,report,refs)
        folder.rename(final)
    print('PASS V8.1 CPU',size,'PSD channels 7',final)


def execute(action, out, *args):
    trial, final = out/'trial',out/'final'
    plan = out/'review.json'
    checking = action=='checkpaint13'
    require(checking or not final.exists(), 'This review has already been exported')
    job, data, binding = reopen(out)
    raw = plan.read_bytes()
    spec = json.loads(raw.decode('utf-8-sig'))
    validate(spec,data,binding)
    review_sha = digest(plan)
    if action=='publishpaint13':
        require(len(args)==2 and args[1].strip(), 'Inspect the trial and give your observations')
        require(read(trial/'trial.json')['trialHash']==args[0], 'Wrong trial hash')
    images, report = render(job,data,spec)
    require(raw==plan.read_bytes() and review_sha==digest(plan),'Review changed during render')
    report.update(version='Paint13',binding=binding,source=data['source'],reviewSHA256=review_sha)
    if action=='trialpaint13':
        trial.mkdir(exist_ok=True)
        for name,pixels in images.items():
            write(trial/(name+'.png'),pixels)
    report['trialFiles'] = {name:digest(trial/(name+'.png')) for name in images}
    report['trialHash'] = fingerprint(report)
    if action=='trialpaint13':
        save(trial/'trial.json',report)
        print('Inspect',trial/'result.png','changed',report['changed'],'trialHash',report['trialHash'])
        return
    require(report==read(trial/'trial.json'),'Stale trial or changed review. Render a new trial.')
    for name,pixels in images.items():
        require(np.array_equal(load(trial/(name+'.png')),pixels),'Trial changed: '+name)
    refs = {'Original':'source.png','Base':'base/merged.png'}
    if checking:
        signed = read(final/'audit.json')
        require((final/'review.json').read_bytes()==raw, 'Published review changed')
        report['review'] = signed['review']
        verify(final,job,images,report,refs)
        require(signed==report,'Audit mismatch')
    else:
        require(action=='publishpaint13' and args[0]==report['trialHash'],'Stale approval')
        report['review'] = args[1].strip()
        folder = Path(mkdtemp(dir=out,prefix='.publish-'))
        (folder/'review.json').write_bytes(raw)
        export(folder,job,images,report,refs)
        require(plan.read_bytes()==raw,'Review changed during export')
        folder.rename(final)
    print('PASS',action,report['size'],'outside and protected changes 0, PSD channels 7',final)
