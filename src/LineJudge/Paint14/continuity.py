"""Paint14. Correct reviewed color discontinuities with byte-exact Paint13 ink."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2 as cv
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'Paint13'))
import general  # registers the existing project dependencies
import composition as p
sys.path.insert(0, str(HERE.parents[2]/'skills/paint10-restore/scripts'))
from inspect_transitions import scan


def prepare(root, old):
    p.require(root.parent == old.parent and root != old, 'Use a new sibling run directory')
    general.validate_output(root)
    parent = p.read(old/'final/audit.json')
    p.require(parent['version']=='Paint13' and parent.get('psdPlanes')==7 and
              parent['binding']==p.read(old/'review-input.json')['binding'],
              'Finish and check Paint13 before preparing Paint14')
    root.mkdir(exist_ok=False)
    p.save(root/'areas.json', dict(paint13=p.rel(old,root),trialHash=parent['trialHash'],
                                   preserve=[],areas=[]))
    print('Review smooth surfaces and edit', root/'areas.json', 'in original image pixels.')


def coords(values, count, name):
    p.require(isinstance(values,list) and len(values)==count and
              all(type(v) is int for v in values), 'Invalid coordinates: '+name)
    return values


def validate_areas(cfg, size):
    w,h = (v//4 for v in size)
    def bounds(values, name):
        l,t,r,b = coords(values,4,name)
        p.require(0<=l<r<=w and 0<=t<b<=h, 'Invalid bounds: '+name)
        return l,t,r,b
    areas = cfg.get('areas')
    p.require(isinstance(areas,list) and areas, 'Select at least one surface or keep Paint13')
    p.require(isinstance(cfg.get('preserve',[]),list), 'Expected a list of protected boxes')
    for item in cfg.get('preserve',[]):
        bounds(item,'preserve')
    names = set()
    for area in areas:
        keys = {'name','search','view','check','seed','point'}
        p.require(isinstance(area,dict) and set(area)==keys,'Expected fields '+str(sorted(keys)))
        name = area['name']
        p.require(isinstance(name,str) and name.strip() and name not in names,'Use unique area names')
        names.add(name)
        bounds(area['view'],'view')
        l,t,r,b = bounds(area['search'],'search')
        x,y = coords(area['seed'],2,'seed')
        p.require(l<=x<r and t<=y<b,'Seed outside search')
        l,t,r,b = bounds(area['check'],'check')
        pt = area['point']
        p.require(isinstance(pt,list) and len(pt)==3 and pt[2] in ('x','y'),'Use [x,y,"x" or "y"]')
        x,y = coords(pt[:2],2,'point')
        p.require(l<=x<r and t<=y<b and 6<=x<w-6 and 6<=y<h-6, 'Check point outside sampling bounds')


def box(bounds, shape):
    l, t, r, b = (4*i for i in bounds)
    p.require(0 <= l < r <= shape[1] and 0 <= t < b <= shape[0], 'Area outside image')
    return np.s_[t:b, l:r]


def smooth(x):
    t = x.clip(0, 1)
    return t*t*(3-2*t)


def region(spec, base, alpha, locked):
    # Work in output pixels. The user-selected object has a single seed, no painted mask.
    x, y = [4*(val-low) for val, low in zip(spec['seed'], spec['search'])]
    h, w = alpha.shape
    p.require(0 <= x < w and 0 <= y < h, 'Seed outside search bounds')
    def spread(k):
        return cv.morphologyEx(base, cv.MORPH_GRADIENT, np.ones((k,k),'B')).max(2)
    eligible = (alpha < 36) & (locked == 0)
    interior = ((spread(13) < 14) & eligible).astype('B')
    interior = cv.morphologyEx(interior, cv.MORPH_OPEN, cv.getStructuringElement(cv.MORPH_ELLIPSE,(29,29)))
    p.require(interior[y,x] == 1, 'Seed must be on a smooth surface')
    cv.floodFill(interior, None, (x,y), 2, flags=8)
    area = (interior == 2).astype('B')
    # Recover rim shading without walking through the contour or a protected pixel.
    # Permit a bright rim and faint, semi-transparent shading inside this
    # contour. Keep dark outlines, large steps and distant surfaces locked.
    light = cv.cvtColor(base,cv.COLOR_BGR2GRAY)
    low = float(np.median(light[area>0]))-30
    walk = ((spread(3) < 62) & (light>low) & (alpha<150) & (locked==0)).astype('B')
    for _ in range(34):
        area = cv.dilate(area, None) & walk
    p.require(not (area[[0,-1]].any() or area[:,[0,-1]].any()), 'Object touches search boundary')
    edge = cv.distanceTransform(area, cv.DIST_L2, 5)
    return smooth((edge-1)/10)


def estimate(delta, weight, sigma, down=1):
    # Normalize inside each object. Never blur the rendered image or mix across its boundary.
    h,w = weight.shape
    field = np.dstack((delta*weight[:,:,None],weight))
    if down > 1:
        field = cv.resize(field, (w//down, h//down), interpolation=cv.INTER_AREA)
    field = cv.GaussianBlur(field, (0,0), sigma/down)
    if down > 1:
        field = cv.resize(field, (w,h), interpolation=cv.INTER_LINEAR)
    return field[:,:,:3] / np.maximum(field[:,:,3:], 1e-5)


def correct(color, guide, weight, ink):
    delta = color.astype('f')-guide
    broad = estimate(delta, weight, 24, 4)
    mid = estimate(delta, weight, 3.8)
    # A very abrupt change with no matching base edge needs a narrower estimator.
    excess = np.abs(delta-mid).max(2)
    suspect = smooth((cv.dilate(excess, np.ones((9,9),'B'))-2)/5)
    suspect = cv.GaussianBlur(suspect,(0,0),1.5)[:,:,None]
    fine = estimate(delta, weight, 1.0)
    detail = mid + suspect*(fine-mid)
    amount = weight[:,:,None]
    # Compensate the color below faint uncorroborated shading. This never
    # modifies the ink. Taper out when a matching edge exists in the base.
    a = ink[:,:,3:].astype('f')/255
    relief = (guide.astype('f')-ink[:,:,:3])*a/np.maximum(1-a,.4)
    slope = cv.morphologyEx(guide,cv.MORPH_GRADIENT,np.ones((5,5),'B')).max(2)
    strength = smooth((26-slope.astype('f'))/16)[:,:,None]
    offset = np.clip(relief,0,55)*strength
    return (p.u(color - amount*broad),
            p.u(color - amount*(.97*detail + .03*broad - offset)))


def small(image):
    h,w = image.shape[:2]
    return cv.resize(image,(w//4,h//4),interpolation=cv.INTER_AREA)


def metrics(base, rendered, areas):
    ref = small(base)
    result = {}
    for label, frame in rendered.items():
        target = small(frame)
        diff = cv.GaussianBlur(target.astype('f')-ref, (0,0), 1.25)
        observations = []
        for item in areas:
            x,y,axis = item['point']
            dy, dx = (5,0) if axis=='y' else (0,5)
            a = diff[y-dy-1:y-dy+2,x-dx-1:x-dx+2].mean((0,1))
            b = diff[y+dy-1:y+dy+2,x+dx-1:x+dx+2].mean((0,1))
            observations.append(dict(name=item['name'], point=item['point'],
                gap=round(float(np.max(abs(a-b))),2), flags=list(scan(ref,target,3,item['check']))))
        result[label]=dict(areas=observations, globalFlags=list(scan(ref,target,10)))
    return result


def run(root):
    raw = (root/'areas.json').read_bytes()
    cfg = json.loads(raw.decode('utf-8-sig'))
    old = (root/cfg['paint13']).resolve()
    p.require(root.parent == old.parent and root != old, 'Use a new sibling run directory')
    general.validate_output(root)
    p.require(not (root/'job.json').exists() and not (root/'review-input.json').exists(), 'Use a separate Paint14 directory')
    validate_areas(cfg, p.read(old/'review-input.json')['inputs']['size'])
    job,data,binding = p.reopen(old)
    src = old/'final'
    info = p.read(src/'audit.json')
    p.require(info['version']=='Paint13' and binding == info['binding'] and
              cfg['trialHash']==info['trialHash'] and info['reviewSHA256']==p.digest(src/'review.json'),
              'Different Paint13 review')
    trial = p.read(old/'trial/trial.json')
    parent_hash = trial.pop('trialHash')
    p.require(p.fingerprint(trial)==parent_hash==cfg['trialHash'] and
              all(info.get(k)==v for k,v in trial.items()) and data['source']==info['source'] and
              info['reviewSHA256']==p.digest(old/'review.json'), 'Stale Paint13 review')
    for name in ('result.png','color.png','ink.png','protected.png'):
        p.require(info['files'][name] == trial['trialFiles'][Path(name).stem] == p.digest(src/name),
                  'Paint13 changed: '+name)
    base, guide = [p.rgb(job/'base'/f'{s}.png') for s in ('merged','color')]
    ink, locked = p.load(src/'ink.png'), p.load(src/'protected.png',0)
    color, before = p.rgb(src/'color.png'), p.rgb(src/'result.png')
    p.require(np.array_equal(before,p.over(color,ink)), 'Paint13 layers changed')
    coarse, chosen = color.copy(), color.copy()
    mask = np.zeros_like(locked)
    # Fade the correction near protected regions.
    locked = locked.copy()
    for bounds in cfg.get('preserve', []):
        locked[box(bounds,locked.shape)] = 255
    objects = []
    for spec in cfg['areas']:
        r = box(spec['search'], base.shape)
        w = region(spec,base[r],ink[r][:,:,3],locked[r])
        w *= smooth(cv.distanceTransform((locked[r]==0).astype('B'), cv.DIST_L2, 5)/160)
        p.require(not mask[r][w>0].any(), 'Overlapping surfaces')
        broad, narrow = correct(color[r],guide[r],w,ink[r])
        active = w>0
        mask[r][active] = np.maximum(p.u(255*w[active]),1)
        coarse[r][active], chosen[r][active] = broad[active], narrow[active]
        objects.append(dict(name=spec['name'], pixels=int(active.sum())))
    frames = dict(A=before, B=p.over(coarse,ink), C=p.over(chosen,ink))
    changed = (chosen!=color).any(2)
    outside = int(np.count_nonzero(changed & (mask==0)))
    protected = int(np.count_nonzero(changed & (locked>0)))
    p.require(outside==protected==0 and changed.any(),'Change outside approved area or empty')
    report = dict(version='Paint14', size=data['size'], source=data['source'], binding=binding,
        parentHash=info['trialHash'], spec=hashlib.sha256(raw).hexdigest(), inkSHA256=p.digest(src/'ink.png'),
        candidates=len(data['boxes'])*len(data['seeds']), objects=objects, outside=outside,
        protected=protected, changed=int(changed.sum()), measurements=metrics(base,frames,cfg['areas']))
    images = dict(color=chosen, ink=ink, result=frames['C'], mask=mask)
    report['pixels'] = {k:hashlib.sha256(v).hexdigest() for k,v in images.items()}
    report['trialHash'] = p.fingerprint(report)
    p.require(raw==(root/'areas.json').read_bytes(),'Area configuration changed during processing')
    return src,job,cfg,report,frames,images,base


def panel(frames, cfg, labels, width):
    rows=[]
    for area in cfg['areas']:
        l,t,r,b=area['view']
        crop = box(area['view'],frames['A'].shape)
        row=[]
        for label in labels:
            height = max(1, min(2048,round(width*(b-t)/(r-l))))
            scaled = max(1,min(width,round(height*(r-l)/(b-t))))
            img = cv.resize(frames[label][crop], (scaled,height),interpolation=cv.INTER_AREA)
            if scaled < width:
                left = (width-scaled)//2
                img = cv.copyMakeBorder(img,0,0,left,width-scaled-left,cv.BORDER_CONSTANT)
            cv.rectangle(img,(0,0),(102,33),(50,40,35),-1)
            cv.putText(img,dict(A='Paint13', B='LF only', C='Paint14', V='V8.1')[label],(9,23),
                       cv.FONT_HERSHEY_SIMPLEX,.63,(250,250,250),1,cv.LINE_AA)
            row.append(img)
        rows.append(np.hstack(row))
    return np.vstack(rows)


def publish(root,action,src,job,cfg,report,frames,images,approval=None):
    from urllib.parse import quote
    stage = root/'trial'
    folder = root/'final'
    review = approval if approval is not None else p.read(root/'review.json')
    notes = review.get('notes')
    p.require(p.read(stage/'audit.json')==report and review.get('trialHash')==report['trialHash']
              and review.get('selection')=='C' and isinstance(notes,list) and notes
              and all(isinstance(n,str) and n.strip() for n in notes), 'Review this specific trial first')
    p.require(np.array_equal(p.rgb(stage/'result.png'),images['result']), 'Trial image changed')
    p.require(np.array_equal(p.load(stage/'mask.png',0),images['mask']), 'Trial mask changed')
    p.require(np.array_equal(p.rgb(stage/'compare.png'),panel(frames,cfg,'VABC',352)), 'Comparison changed')
    images['preview'] = p.preview(images['result'])
    images['compare'] = panel(frames,cfg,'AC',320)
    params = dict(before=quote(p.rel(src/'result.png',folder),safe='/:'),
                  areas=cfg['areas'],size=report['size'])
    encoded=json.dumps(params,ensure_ascii=False).replace('<',r'\u003c')
    html=(HERE/'compare.html').read_text(encoding='utf8').replace('__SPEC__',encoded)
    if action=='final':
        with TemporaryDirectory(dir=root, prefix='.export-') as tmp:
            target = Path(tmp)/'final'
            target.mkdir()
            for key,arr in images.items():
                if key=='ink':
                    shutil.copyfile(src/'ink.png',target/'ink.png')
                else:
                    p.write(target/f'{key}.png',arr)
            p.layered.export(target,'result')
            (target/'index.html').write_text(html, encoding='utf8')
            verify(target,images,report,review,html,writing=True)
            if approval is not None:
                p.save(root/'review.json',review)
            target.rename(folder)
    else:
        verify(folder,images,report,review,html,writing=False)
    print('PASS', action, report['size'], 'ink identical, outside/locked unchanged, PSD channels and composite verified')


def verify(folder,images,report,review,html,writing):
    for key,arr in images.items():
        p.require(np.array_equal(p.load(folder/f'{key}.png'),arr),'Mismatch '+key)
    p.require((folder/'index.html').read_text(encoding='utf8')==html,'Viewer mismatch')
    p.require(p.digest(folder/'ink.png')==report['inkSHA256'],'Ink changed')
    p.require(np.array_equal(p.over(images['color'],images['ink']),images['result']),'Composite changed')
    p.verify_psd(folder/'result.psd',images)
    p.require(p.read(folder/'psd.json')['sha256']==p.digest(folder/'result.psd'),'PSD metadata mismatch')
    names = [k+'.png' for k in images]+['result.psd','psd.json','index.html']
    report.update(review=review,layerRoundTrip=True,psdPlanes=7,files={k:p.digest(folder/k) for k in names})
    if writing:
        p.save(folder/'audit.json', report)
    p.require(p.read(folder/'audit.json')==report, 'Audit mismatch')


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action', choices=['prepare','trial','final','check'])
    ap.add_argument('folder', type=Path)
    ap.add_argument('--paint13',type=Path)
    ap.add_argument('--trial-hash')
    ap.add_argument('--review-note')
    args = ap.parse_args()
    root = args.folder.resolve()
    if (args.action=='prepare') != (args.paint13 is not None):
        ap.error('Only prepare requires --paint13')
    approval = None
    if args.trial_hash is not None or args.review_note is not None:
        if args.action!='final' or not args.trial_hash or not (args.review_note or '').strip():
            ap.error('Final export requires the inspected hash and a nonempty review note')
        approval = dict(trialHash=args.trial_hash,selection='C',notes=[args.review_note.strip()])
    if args.action=='prepare':
        return prepare(root,args.paint13.resolve())
    p.require(args.action=='check' or not (root/'final').exists(), 'Already published. Use check or a new run.')
    src,job,cfg,report,frames,images,base=run(root)
    frames['V']=base
    stage=root/'trial'
    if args.action=='trial':
        stage.mkdir(exist_ok=True)
        p.write(stage/'compare.png',panel(frames,cfg,'VABC',352))
        p.write(stage/'preview.png',p.preview(images['result']))
        p.write(stage/'mask.png',images['mask'])
        p.write(stage/'result.png',images['result'])
        p.save(stage/'audit.json',report)
    else:
        publish(root,args.action,src,job,cfg,report,frames,images,approval)
    print(report['trialHash'], report['objects'], report['changed'])
    for label, scores in report['measurements'].items():
        print(label, scores['areas'])


if __name__ == '__main__':
    main()
