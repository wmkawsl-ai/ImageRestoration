"""Trial, visual sign-off, release, and independent replays for arbitrary image jobs."""
from collections import Counter
import json
from pathlib import Path
import re
import cv2 as cv
import numpy as np
from PIL import Image
from evidence import (HERE, require, read, save, write, digest, fingerprint, reopen,
                      rgb, load, over, rel)
from strokes import parse, compose
import layered

def verify_psd(p, images):
    # Re-open the actual release in a new process during CheckPaint10.
    with p.open('rb') as f:
        psd=layered.core.PsdFile.read(f)
        records=psd.layer_and_mask_info.layer_info.layer_records
        require(len(records)==2,'Wrong layer count')
        for rec,label,name,channels in [(records[0],'Color','color',[0,1,2]),(records[1],'Ink','ink',[0,1,2,-1])]:
            require(rec.name==label and rec.visible and rec.opacity==255 and
                    rec.blend_mode==layered.enums.BlendMode.normal and set(rec.channels)==set(channels),label)
            for i in channels:
                expected=images[name][:,:,3 if i==-1 else 2-i]
                require(np.array_equal(rec.channels[i].image,expected),'PSD channel mismatch')
        require(np.array_equal(psd.image_data.channels,images['result'][:,:,::-1].transpose(2,0,1)),'PSD composite mismatch')
    with Image.open(p) as im:
        require(np.array_equal(np.asarray(im),images['result'][:,:,::-1]),'PSD viewer mismatch')

def preview(result):
    h,w=result.shape[:2]
    s=min(1,900/w,1350/h)
    return cv.resize(result,None,fx=s,fy=s,interpolation=cv.INTER_AREA)

def same(path,img):
    require(np.array_equal(load(path),img),'File differs from replay: '+str(path))

def gallery(job,data,stats,path):
    # The automatic image is optional, and is only a URL for the post-render comparison.
    ref={'底图':'base/merged.png','原图':'source.png'}
    if (job/'result.png').is_file():
        ref['自动稿']='result.png'
    def url(p):
        name=rel(p,path.parent)
        return p.as_uri() if Path(name).is_absolute() else name
    from urllib.parse import quote
    refs={k:quote(url(job/v),safe='/:') for k,v in ref.items()}
    donors={f'{k}/{s}':quote(url(job/'candidates'/k/f'{s}-aligned.png'),safe='/:')
            for k in data['boxes'] for s in data['seeds']}
    model=dict(refs=refs,donors=donors,boxes=data['boxes'],size=data['size'],rows=stats['decisions'],
               report=stats['notes'],changed=stats['changed'])
    src=(HERE/'viewer.html').read_text(encoding='utf8')
    html=src.replace('/*MODEL*/{}',json.dumps(model,ensure_ascii=False).replace('<',r'\u003c'))
    path.write_text(html,encoding='utf8')

def run(action,out,*args):
    job,data,binding=reopen(out)
    planfile=out/'decisions.txt'
    decision_sha=digest(planfile)
    plan,notes=parse(planfile.read_text(encoding='utf-8-sig'),data,binding)
    trial=out/'trial'
    final=out/'final'
    if action!='CheckPaint10':
        require(not final.exists(),'This release already exists. Prepare another review to revise it.')
    if action=='PublishPaint10':
        require(len(args)==2 and len(args[1].strip())>=4,'Inspect the trial first and record your conclusion.')
        require(read(trial/'trial.json')['trialHash']==args[0],'Wrong trial hash')
    images,stats=compose(job,out,data,plan)
    require(decision_sha==digest(planfile),'The plan was modified during replay')
    stats.update(binding=binding,planSHA256=decision_sha,notes=notes,
                 candidates=len(data['boxes'])*len(data['seeds']),windows=len(data['boxes']),
                 counts=dict(Counter(r['op'] for r in plan)))
    inactive=[r['id'] for r in stats['decisions'] if not r['pixels'] and r['op'] not in ('lock','skip')]
    if inactive:
        print('Accepted paths with no visible effect (locked, hidden or redundant):',inactive)
    if action=='TrialPaint10':
        trial.mkdir(exist_ok=True)
        for name,img in images.items():
            write(trial/(name+'.png'),img)
        write(trial/'preview.png',preview(images['result']))
        hashes={name:digest(trial/(name+'.png')) for name in images}
        stats['trialHash']=fingerprint([binding,decision_sha,hashes])
        stats['images']=hashes
        save(trial/'trial.json',stats)
        print(stats['counts'],'changed',stats['changed'],'trialHash',stats['trialHash'])
        print('Inspect',trial/'result.png')
        return
    require(action in ('PublishPaint10','CheckPaint10'),'Unknown action')
    approved=read(trial/'trial.json')
    signature=approved['trialHash']
    require(approved==dict(stats,images=approved['images'],trialHash=signature) and
            signature==fingerprint([binding,decision_sha,approved['images']]),'Review changed. Inspect a fresh trial.')
    for name,img in images.items():
        p=trial/(name+'.png')
        require(digest(p)==approved['images'][name],'Trial file changed')
        same(p,img)
    require(not inactive,'Resolve or explicitly drop inactive paths before publication')
    blank,zero=compose(job,out,data,[])
    require(zero['changed']==0,'No-operation control failed')
    for name,file in [('result','merged'),('color','color'),('ink','ink')]:
        same(job/'base'/(file+'.png'),blank[name])
    del blank
    stats.update(emptyPlanMatchesBaseAndLayers=True,trialHash=signature,psdPlanes=7)
    if action=='PublishPaint10':
        temp=out/'publishing'
        temp.mkdir(exist_ok=True)
        for name,img in images.items():
            write(temp/(name+'.png'),img)
        write(temp/'preview.png',preview(images['result']))
        layered.export(temp,'result')
        gallery(job,data,stats,temp/'index.html')
        (temp/'decisions.txt').write_bytes(planfile.read_bytes())
        stats['review']=args[1].strip()
    else:
        temp=final
        report=read(final/'audit.json')
        stats['review']=report['review']
    for name,img in images.items():
        same(temp/(name+'.png'),img)
    same(temp/'preview.png',preview(images['result']))
    require(digest(temp/'decisions.txt')==decision_sha,'Release plan mismatch')
    require(np.array_equal(over(rgb(temp/'color.png'),load(temp/'ink.png')),images['result']),'Wrong layer composite')
    verify_psd(temp/'result.psd',images)
    require(read(temp/'psd.json')['sha256']==digest(temp/'result.psd'),'PSD metadata mismatch')
    files=['result.png','result.psd','color.png','ink.png','owner.png','protected.png',
           'psd.json','decisions.txt','preview.png','index.html']
    stats['files']={f:digest(temp/f) for f in files}
    if action=='PublishPaint10':
        save(temp/'audit.json',stats)
        temp.rename(final)
    else:
        require(stats==report,'Audit or output mismatch')
    print('PASS',action,stats['size'],stats['counts'],'changed',stats['changed'],
          'outside/locked 0, blank=base, replay=trial=export, PSD 7 channels')
