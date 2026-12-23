"""Two passes over one registered, reviewed set of fresh H3 candidates."""
import numpy as np
import cv2 as cv
from PIL import Image
from settings import JOB, R, Q, V, LINE_WEIGHTS, boxes, seeds, read, save, sha
from common import over, load, rgb
from split_h3 import split
from plate import write
from Paint07 import adaptive
from regions import square, unpack, SAM

def rect(k):
    x,y,n=boxes[k]
    return np.s_[y:y+n,x:x+n]

def changed(a,b):
    return (a!=b).any(axis=2)

def stroke(path):
    return (255-load(path,0)).astype('f')/255

def masks():
    reg=read(R/'registration.json')['fields']
    selected={}
    for k in boxes:
        d=R/k
        base=square(rgb(d/'base.png'))
        src=stroke(d/'base-line.png')
        lines={s:stroke(d/f'{s}-line.png') for s in seeds}
        images={s:rgb(d/f'{s}-aligned.png') for s in seeds}
        seed,scores=adaptive.choose(base,src,images,lines,reg[k])
        parts=read(d/'parts.json')['parts']
        paint,repair,ids=adaptive.support(base,images[seed],src,lines,seed,load(d/'votes.png'),
                                          parts,unpack(k),k.startswith('detail'))
        # Votes can reject the entire crop. Do not force an edit in every window.
        for name,gain in [('canvas',paint),('repair',repair)]:
            write(d/(name+'-weight.png'),np.rint(gain*255).astype('uint8'))
        background,ink=split(images[seed],255-load(d/f'{seed}-line.png',0))
        assert np.array_equal(over(background,ink),images[seed])
        write(d/'donor-color.png',background)
        write(d/'donor-ink.png',ink)
        selected[k]=dict(seed=seed,scores=scores,parts=ids)
    save(JOB/'selection.json',selected)

def winners(phase,guard):
    best=np.zeros_like(guard,'uint8')
    owner=np.zeros_like(guard,'uint16')
    for idx,(k,(_,_,n)) in enumerate(boxes.items(),1):
        w=load(R/k/(phase+'-weight.png'),0)
        w=cv.resize(w,(n,n),interpolation=cv.INTER_LINEAR)
        ix=rect(k)
        m=(w>best[ix])&(w>=5)&~guard[ix]
        owner[ix][m]=idx
        best[ix][m]=w[m]
    return best,owner

def merge(phase,src,dest,name):
    dest.mkdir(exist_ok=True)
    first=rgb(src/'color.png')
    second=load(src/'ink.png')
    start=over(first,second)
    guard=load(JOB/'protected.png',0)>0
    best,owner=winners(phase,guard)
    if phase=='repair':
        # The two passes share a donor. Do not transfer a different stroke onto an occupied pixel.
        previous=load(Q/'owner.png')
        best[(previous!=0)&(previous!=owner)]=0
        owner[best==0]=0
    stats={}
    for idx,k in enumerate(boxes,1):
        ix=rect(k)
        chosen=owner[ix]==idx
        count=int(chosen.sum())
        stats[k]=count
        if not count:
            continue
        w=best[ix].astype('f')/255
        w[~chosen]=0
        d=R/k
        c,z=adaptive.transfer(first[ix],second[ix],rgb(d/'donor-color.png'),
                              load(d/'donor-ink.png'),w,phase=='repair')
        first[ix]=c
        second[ix]=z
    result=over(first,second)
    diff=changed(start,result)
    assert not diff[best==0].any() and not best[guard].any()
    for key,im in [('owner',owner),('density',best),('color',first),('ink',second),(name,result)]:
        write(dest/(key+'.png'),im)
    summary=dict(windows=stats,admitted=int((owner>0).sum()),changed=int(diff.sum()))
    save(dest/'stats.json',summary)
    print(phase,summary,flush=True)

def canvas():
    base=rgb(V)
    guard=adaptive.protect(base,load(V.parent/'patch-on-V8.png'))
    write(JOB/'protected.png',guard.astype('uint8')*255)
    masks()
    merge('canvas',V.parent,Q,'canvas')

def compose():
    merge('repair',Q,JOB,'result')
    w,h=Image.open(JOB/'source.png').size
    for d,name in [(V.parent,'merged'),(Q,'canvas'),(JOB,'result')]:
        write(d/'preview.png',cv.resize(rgb(d/(name+'.png')),(w,h),interpolation=cv.INTER_AREA))

def audit():
    job=read(JOB/'job.json')
    base=rgb(V)
    h,w=base.shape[:2]
    assert [w,h]==[v*4 for v in job['size']]
    info=read(R/'input.json')
    reg=read(R/'registration.json')
    assert reg['checkpoint']==sha(LINE_WEIGHTS)
    assert read(R/'sampler.json')['input_sha']==sha(R/'input.json')
    assert read(R/'sampler.json')['seeds']==seeds
    images=read(R/'outputs.json')['images']
    selected=read(JOB/'selection.json')
    coverage=np.zeros((h,w),bool)
    assert set(boxes)==set(selected)==set(reg['fields'])
    for k in boxes:
        d=R/k
        ix=rect(k)
        if k.startswith('tile'):
            coverage[ix]=True
        assert np.array_equal(rgb(d/'base.png'),base[ix]) and info['refs'][k]==sha(d/'base.png')
        for seed in seeds:
            assert images[f'{k}/{seed}']==sha(d/f'{seed}.png')
        seed=selected[k]['seed']
        assert seed in seeds
        assert np.array_equal(over(rgb(d/'donor-color.png'),load(d/'donor-ink.png')),rgb(d/f'{seed}-aligned.png'))
    assert coverage.all() and len(images)==len(boxes)*3
    guard=adaptive.protect(base,load(V.parent/'patch-on-V8.png'))
    assert np.array_equal(guard,load(JOB/'protected.png',0)>0)
    previous=None
    for d,name in [(V.parent,'merged'),(Q,'canvas'),(JOB,'result')]:
        bg=rgb(d/'color.png')
        ink=load(d/'ink.png')
        result=rgb(d/(name+'.png'))
        assert ink.shape==(h,w,4) and np.array_equal(result,over(bg,ink))
        if previous:
            admitted=load(d/'density.png',0)>0
            assert not admitted[guard].any()
            assert np.array_equal(admitted,load(d/'owner.png')>0)
            for old,new in zip(previous,(bg,ink,result)):
                assert not changed(old,new)[~admitted].any()
            stats=read(d/'stats.json')
            assert int(admitted.sum())==stats['admitted']
            assert int(changed(previous[2],result).sum())==stats['changed']
        previous=bg,ink,result
    delta=changed(base,result)
    assert not delta[guard].any()
    psd=read(JOB/'psd.json')
    assert psd['planes_equal']==7 and psd['composite_equal'] and sha(JOB/'result.psd')==psd['sha256']
    with Image.open(JOB/'result.psd') as f:
        assert np.array_equal(np.asarray(f),result[:,:,::-1])
    return dict(size=[w,h],source=job['source_sha256'],windows=len(boxes),candidates=len(images),
                protected=int(guard.sum()),protected_changed=0,outside_changed=0,
                changed_vs_base=int(delta.sum()),psd_planes=7,SAM=sha(SAM))

def check(record=False):
    if not record and not (JOB/'audit.json').is_file():
        raise ValueError('Incomplete job, resume before verifying.')
    report=audit()
    paths=[f for f in JOB.rglob('*') if f.is_file() and f.name!='audit.json'
           and f.suffix.lower() in ('.png','.json','.psd','.npz','.svg','.html')]
    report['files']={p.relative_to(JOB).as_posix():sha(p) for p in sorted(paths)}
    if record:
        save(JOB/'audit.json',report)
    elif report!=read(JOB/'audit.json'):
        raise ValueError('Files differ from the completed run.')
    print('Recorded' if record else 'Verified',{k:v for k,v in report.items() if k!='files'})
