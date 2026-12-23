"""Review a Paint11 trial, publish a matched trial, or verify a local release."""
import argparse
import json
import shutil
from collections import Counter
from urllib.parse import quote
from paint import *
from execution import preview, verify_psd, layered

def compare(src,a,b):
    def delta(x,y):
        dif=x.astype('f')-y
        return dict(rgb_bias=np.round(dif.mean((0,1),dtype=np.float64)[::-1],4).tolist(),
                    mae=round(float(np.mean(np.abs(dif),dtype=np.float64)),4))
    def small(x):
        return cv.resize(x,src.shape[1::-1],interpolation=cv.INTER_AREA)
    areas={'whole':(0,0,1664,1568),'fringe':(380,0,1280,724),'eyes':(330,726,1236,973),
           'clothes':(219,1292,1288,1554),'mouth':(624,972,972,1201)}
    stats={}
    for name,(x,y,r,bottom) in areas.items():
        sl=np.s_[y:bottom,x:r]
        stats[name]=delta(b[sl],a[sl])
        stats[name]['pixels']=int(np.any(b[sl]!=a[sl],2).sum())
    return dict(vsPaint10=stats,downsampledVsSource={'Paint10':delta(small(a),src),'Paint11':delta(small(b),src)})

def page(out,p10,job,data,info):
    def url(p):
        return quote(rel(p,out/'final'),safe='/:')
    donors={k:url(job/f'candidates/{name}/{s}-aligned.png') for k,(name,s) in DONORS.items()}
    model=dict(size=data['size'],boxes=data['boxes'],keys=DONORS,urls=donors,rows=info['blocks'],
               p10=url(p10/'final'),original=url(job/'source.png'))
    html=(HERE/'review.html').read_text(encoding='utf8')
    return html.replace('/*MODEL*/{}',json.dumps(model,ensure_ascii=False).replace('<',r'\u003c'))

def main(action,out,seen,note):
    out=out.resolve()
    sig,p10,job,data=check_inputs(out)
    file=out/'blocks.txt'
    sha=digest(file)
    plan=parse(file.read_text(encoding='utf-8-sig'),sig,data)
    final=out/'final'
    trial=out/'trial'
    require(action=='check' or not final.exists(),'Already exported')
    require(data['size']==[1664,1568],'This study uses the Qliuying canvas')
    if action=='publish':
        require(seen and read(trial/'report.json')['trialHash']==seen and note and len(note.strip())>=5,
                'Inspect the current trial and record the conclusion')
    images,steps,rows=render(p10,job,data,plan)
    require(digest(file)==sha,'Plan changed while running')
    active=[r for r in rows if r['gain']>0]
    no_effect=[r['id'] for r in active if not r['written']]
    ref=p10/'final'
    old=rgb(ref/'result.png')
    diff=np.any(images['color']!=rgb(ref/'color.png'),2)
    require(np.array_equal(images['ink'],load(ref/'ink.png')),'Line changed')
    stats=dict(binding=sig,planHash=sha,steps=list(STEPS),counts=dict(Counter(r['phase'] for r in rows)),
        regions=dict(Counter(r['id'][0] for r in active)),donors=dict(Counter(r['key'] for r in active)),
        keys={k:list(v) for k,v in DONORS.items()},inactive=no_effect,inkSHA256=digest(ref/'ink.png'),colorPixels=int(diff.sum()),
        protectedChanged=int(np.count_nonzero(diff & (images['protected']!=0))),
        outsideChanged=int(np.count_nonzero(diff & (images['allowed']==0))),
        palette=compare(rgb(job/'source.png'),old,images['result']),blocks=rows)
    images['preview']=preview(images['result'])
    files={k+'.png':v for k,v in images.items()}
    for i,(k,col) in enumerate(steps.items(),1):
        files['steps/'+str(i)+'-'+k+'.png']=col
    if action=='trial':
        folder=trial
        (folder/'steps').mkdir(parents=True,exist_ok=True)
        for name,img in files.items():
            if name=='ink.png':
                shutil.copyfile(ref/name,folder/name)
            else:
                write(folder/name,img)
    for name,img in files.items():
        require(np.array_equal(load(trial/name),img),'Trial mismatch: '+name)
    stats['trialFiles']={n:digest(trial/n) for n in files}
    require(stats['trialFiles']['ink.png']==stats['inkSHA256'],'Ink file changed')
    stats['trialHash']=fingerprint(stats)
    print(action,stats['trialHash'],'inactive',no_effect,'changes',stats['colorPixels'])
    print(stats['palette'])
    if action=='trial':
        save(trial/'report.json',stats)
        return
    require(stats==read(trial/'report.json') and not no_effect,'New trial or review required')
    no_edits=render(p10,job,data,[])[0]
    for k in ('color','ink','result'):
        require(np.array_equal(no_edits[k],load(ref/(k+'.png'))),'Empty review mismatch')
    folder=out/'publishing' if action=='publish' else final
    if action=='publish':
        (folder/'steps').mkdir(parents=True,exist_ok=True)
        for n in files:
            shutil.copyfile(trial/n,folder/n)
        shutil.copyfile(file,folder/'blocks.txt')
        layered.export(folder,'result')
        (folder/'index.html').write_text(page(out,p10,job,data,stats),encoding='utf8')
    else:
        audit=read(final/'audit.json')
        note=audit['visualReview']
    require(digest(folder/'blocks.txt')==sha and digest(file)==sha,'Plan mismatch')
    for n in files:
        require(digest(folder/n)==stats['trialFiles'][n],'Mismatch: '+n)
    require(np.array_equal(over(rgb(folder/'color.png'),load(folder/'ink.png')),images['result']),'Bad composite')
    verify_psd(folder/'result.psd',images)
    require(read(folder/'psd.json')['sha256']==digest(folder/'result.psd'),'Invalid PSD metadata')
    stats.update(visualReview=note,inkPixelsChanged=0,emptyPlanEqualsPaint10=True,psdPlanes=7,
                 files={n:digest(folder/n) for n in [*files,'result.psd','psd.json','index.html','blocks.txt']})
    if action=='publish':
        save(folder/'audit.json',stats)
        folder.rename(final)
    else:
        require(audit==stats,'Release record mismatch')
    print('PASS: ink unchanged, PSD 7 planes, empty review, trial, replay and release verified.')

if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('action',choices=('trial','publish','check'))
    ap.add_argument('directory',type=Path)
    ap.add_argument('--seen')
    ap.add_argument('--note')
    args=ap.parse_args()
    main(args.action,args.directory,args.seen,args.note)
