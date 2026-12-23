"""Prepare, render, visually approve, or replay the saved Paint13 decisions."""
import argparse
import json
import shutil
from restore import (HERE, Path, cv, np, split, over, load, rgb, preview, prepare,
                     compute, write, read, save, digest, require, fingerprint,
                     layered, verify_psd, NATIVE, DIM)

def compare(job,p12,native,full):
    src=rgb(job/'source.png')
    orig=rgb(job/'candidates/tile000/56983-aligned.png')
    require(np.array_equal(native['result'][:,:1024][native['edits'][:,:1024]==0],
                           native['before'][:,:1024][native['edits'][:,:1024]==0]),'Drift in native')
    def error(img):
        d=cv.resize(img,src.shape[1::-1],interpolation=cv.INTER_AREA).astype('f')-src
        return dict(biasRGB=d.mean((0,1),dtype=np.float64)[::-1].round(4).tolist(),
                    mae=round(float(np.abs(d).mean()),4))
    old=rgb(p12/'result.png')
    metrics={k:error(v) for k,v in [('Paint12',old),('stitched',full['before']),('Paint13',full['result'])]}
    def shrink(im):
        return cv.resize(im,NATIVE,interpolation=cv.INTER_AREA)
    cols=[shrink(old),orig,native['result']]
    rows=[]
    for l,t,r,b in [(250,102,774,322),(225,453,749,697),(240,831,764,1024)]:
        rows.append(np.hstack([im[t:b,l:r] for im in cols]))
    return np.vstack(rows),metrics

def html(spec,stats):
    data=json.dumps(dict(spec=spec,stats=stats),ensure_ascii=False).replace('<',r'\u003c')
    return (HERE/'review.html').read_text(encoding='utf8').replace('/*DATA*/{}',data)

def main(args):
    out=args.path.resolve()
    if args.action=='prepare':
        prepare(out)
        return
    trial,final=out/'trial',out/'final'
    require(args.action=='check' or not final.exists(),'Use a fresh run')
    review=out/'review.json'
    plan=digest(review)
    job,p12,spec,native,full,ns,fs,path=compute(out)
    require(digest(review)==plan,'Review changed during render')
    result=full['result']
    # Decomposition is an export step. It must never feed back into the RGB master.
    color,ink=split(result,full['hint'])
    require(np.array_equal(over(color,ink),result),'Cannot reconstruct original RGB')
    sheet,metrics=compare(job,p12,native,full)
    outputs=dict(result=result,native=native['result'],stitched=native['before'],
                 changes=full['changes'],regions=full['edits'],rightWeight=full['seam'],
                 color=color,ink=ink,compare=sheet,preview=preview(result))
    if args.action=='trial':
        trial.mkdir(exist_ok=True)
        for key,im in outputs.items():
            write(trial/(key+'.png'),im)
    paths=[k+'.png' for k in outputs]
    for name,expected in outputs.items():
        require(np.array_equal(load(trial/(name+'.png')),expected),'Trial mismatch '+name)
    report=dict(input=spec['binding'],reviewSHA256=plan,main='tile000/56983-aligned.png',
                sourceSHA256=digest(job/'source.png'),candidateSHA256=digest(job/'candidates/tile000/56983-aligned.png'),
                native=ns,canvas=fs,nativeSize=list(NATIVE),size=list(DIM),metrics=metrics,
                seamNativeX=[int(path.min()),int(path.max())],layerRoundTrip=True,
                trialFiles={f:digest(trial/f) for f in paths})
    report['trialHash']=fingerprint(report)
    print(args.action,report['trialHash'],flush=True)
    print('Left square unchanged',ns['unchangedLeftRatio'],'corrected',ns['corrected'],fs['corrected'])
    print(metrics)
    if args.action=='trial':
        save(trial/'report.json',report)
        return
    require(read(trial/'report.json')==report,'Stale trial')
    if args.action=='publish':
        require(args.seen==report['trialHash'] and args.note and args.note.strip(),'Review this trial before release')
        folder=out/'publishing'
        folder.mkdir(exist_ok=True)
        for f in paths:
            shutil.copyfile(trial/f,folder/f)
        shutil.copyfile(review,folder/'review.json')
        layered.export(folder,'result')
        (folder/'index.html').write_text(html(spec,report),encoding='utf8')
        note=args.note
    else:
        folder=final
        note=read(final/'audit.json')['visualReview']
    for f in paths:
        require(digest(folder/f)==report['trialFiles'][f],f)
    require(plan==digest(folder/'review.json')==digest(review),'Review record changed')
    verify_psd(folder/'result.psd',outputs)
    require(read(folder/'psd.json')['sha256']==digest(folder/'result.psd'),'PSD digest mismatch')
    require(np.array_equal(over(rgb(folder/'color.png'),load(folder/'ink.png')),rgb(folder/'result.png')),
            'Exported layer mismatch')
    report.update(visualReview=note,psdPlanes=7,files={f:digest(folder/f)
                  for f in paths+['result.psd','psd.json','index.html','review.json']})
    if args.action=='publish':
        save(folder/'audit.json',report)
        folder.rename(final)
    else:
        require(read(final/'audit.json')==report,'Release mismatch')
    print('PASS: exact RGB, reference regions, reconstruction, seven channels and hashes.')

if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('action',choices=['prepare','trial','publish','check'])
    cli.add_argument('path',type=Path)
    cli.add_argument('--seen')
    cli.add_argument('--note')
    main(cli.parse_args())
