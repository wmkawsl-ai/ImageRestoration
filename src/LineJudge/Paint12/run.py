"""Review-bound Qliuying light study. No sampling or automatic review."""
import argparse
from pathlib import Path
import json
import shutil
import cv2 as cv
import numpy as np
from objects import HERE, SHAPE, GROUPS, parse, render, gray
from blocks import (rgb, load, write, over, save, read, digest, fingerprint, require,
                    check_inputs, prepare)
from paint import donor
from execution import verify_psd, preview, layered

cv.setNumThreads(1)
cv.ocl.setUseOpenCL(False)
FILES = ('ink','color','result')
REGIONS = {
    'all': (0,0,1664,1568), 'fringe': (380,0,1280,724),
    'eyes': (330,726,1236,973), 'clothes': (219,1292,1288,1554),
    'mouth': (624,972,972,1201)
}

def difference(img, ref):
    d = img.astype('f')-ref
    return dict(biasRGB=np.round(d.mean((0,1),dtype=np.float64)[::-1],4).tolist(),
                mae=round(float(np.abs(d).mean(dtype=np.float64)),4),
                pixels=int(np.any(d,2).sum()))

def measurements(job, p10, p11, result):
    src = rgb(job/'source.png')
    full = {'Paint10':rgb(p10/'final/result.png'),'Paint11':rgb(p11/'result.png'),'Paint12':result}
    for frame in full.values():
        require(frame.shape[:2]==SHAPE,'Unexpected resolution')
    metrics = {}
    for key,img in full.items():
        small = cv.resize(img,src.shape[1::-1],interpolation=cv.INTER_AREA)
        metrics[key] = difference(small,src)
    sl = np.s_[300:415,650:800]
    guide = gray(donor(job,'Lb',1568)[0][sl])
    high,low = guide>=252,guide<246
    require(high.sum()==7428 and low.sum()==7398, 'Unexpected H24 samples')
    def contrast(img):
        y = gray(img[sl].astype('f'))
        return round(float(y[high].mean()-y[low].mean()),3)
    ref = cv.resize(src,SHAPE[::-1],interpolation=cv.INTER_CUBIC)
    samples = dict(source=contrast(ref), **{k:contrast(im) for k,im in full.items()})
    areas = {}
    for name,(x,y,r,b) in REGIONS.items():
        sl2=np.s_[y:b,x:r]
        areas[name]=difference(result[sl2],full['Paint10'][sl2])
    require(areas['mouth']['pixels']==0, 'Mouth moved')
    return dict(downsampledVsSource=metrics,vsPaint10=areas,H24=samples)

def panels(refs):
    # Same scale for each row in a contact sheet. No enhancement or decoration.
    result = []
    for name,(x,y,r,b) in REGIONS.items():
        if name in ('all','mouth'):
            continue
        if name=='fringe':
            x,y,r,b=506,147,1122,548
        if name=='clothes':
            x,y,r,b=267,1270,1254,1558
        row = [cv.resize(img[y:b,x:r],(524,round(524*(b-y)/(r-x))),interpolation=cv.INTER_AREA)
               for img in refs]
        result.append(np.hstack(row))
    return np.vstack(result)

def review_page(report):
    model = dict(objects=report['objects'],stats=report['metrics'])
    payload=json.dumps(model,ensure_ascii=False).replace('<',r'\u003c')
    return (HERE/'review.html').read_text(encoding='utf8').replace('/*DATA*/{}',payload)

def start(action,out,args):
    if action=='prepare':
        prepare(out.parent/'Qliuying-Paint10',out)
        (out/'blocks.txt').rename(out/'objects.txt')
        (out/'objects.txt').write_text('@ '+read(out/'inputs.json')['binding']+
            '\n# Paint12 object review\npending\n',encoding='utf8')
        return
    trial,final=out/'trial',out/'final'
    require(action=='check' or not final.exists(),'Use a new run folder')
    sig,p10,job,data = check_inputs(out)
    p11 = out.parent/'Qliuying-Paint11/final'
    ref = p10/'final'
    require(p10==out.parent/'Qliuying-Paint10' and job==out.parent/'Qliuying',
            'This study is limited to Qliuying')
    p11_files=read(p11/'audit.json')['files']
    for k in FILES:
        require(digest(p11/(k+'.png'))==p11_files[k+'.png'],'Reference changed')
    require(digest(p11/'ink.png')==digest(ref/'ink.png'),'Different line reference')
    decisions = out/'objects.txt'
    sha=digest(decisions)
    plan=parse(decisions,sig)
    images,steps,objects=render(p10,job,data,plan)
    require(sha==digest(decisions),'Changed review')
    diff=np.any(images['color']!=rgb(ref/'color.png'),axis=2)
    require(np.array_equal(images['ink'],load(ref/'ink.png')),'Ink mismatch')
    metrics=measurements(job,p10,p11,images['result'])
    report=dict(binding=sig,reviewSHA256=sha,paint11ComparisonSHA256=p11_files['result.png'],
                objects=objects,metrics=metrics,inkSHA256=digest(ref/'ink.png'),
                colorPixels=int(diff.sum()),protectedChanged=int(np.sum(diff & (images['protected']!=0))),
                outsideChanged=int(np.sum(diff & (images['allowed']==0))))
    require(not report['outsideChanged'] and not report['protectedChanged'],'Coverage failure')
    images['preview']=preview(images['result'])
    images['compare']=panels([rgb(ref/'result.png'),rgb(p11/'result.png'),images['result']])
    files={k+'.png':v for k,v in images.items()}
    for key in GROUPS:
        files['steps/'+key+'.png']=over(steps[key],images['ink'])
    if action=='trial':
        (trial/'steps').mkdir(parents=True,exist_ok=True)
        for name,img in files.items():
            if name=='ink.png':
                shutil.copyfile(ref/name,trial/name)
            else:
                write(trial/name,img)
    for name,expected in files.items():
        require(np.array_equal(load(trial/name),expected),'Trial mismatch '+name)
    report['trialFiles']={n:digest(trial/n) for n in files}
    require(report['trialFiles']['ink.png']==report['inkSHA256'],'Ink file changed')
    report['trialHash']=fingerprint(report)
    print(action,report['trialHash'],report['colorPixels'],metrics['H24'])
    print(metrics['downsampledVsSource'])
    if action=='trial':
        save(trial/'report.json',report)
        return
    require(read(trial/'report.json')==report,'Review the current trial')
    if action=='publish':
        require(args.seen==report['trialHash'] and args.note and args.note.strip(),'Need current visual review')
    blank=render(p10,job,data,[])[0]
    for k in FILES:
        require(np.array_equal(blank[k],load(ref/(k+'.png'))),'Empty plan mismatch')
    folder=final if action=='check' else out/'publishing'
    if action=='publish':
        (folder/'steps').mkdir(parents=True,exist_ok=True)
        for name in files:
            shutil.copyfile(trial/name,folder/name)
        shutil.copyfile(decisions,folder/'objects.txt')
        layered.export(folder,'result')
        (folder/'index.html').write_text(review_page(report),encoding='utf8')
        note=args.note
    else:
        note=read(folder/'audit.json')['visualReview']
    require(digest(folder/'objects.txt')==sha==digest(decisions),'Plan mismatch')
    for name in files:
        require(digest(folder/name)==report['trialFiles'][name],name)
    require(np.array_equal(over(rgb(folder/'color.png'),load(folder/'ink.png')),images['result']),'Composite')
    verify_psd(folder/'result.psd',images)
    require(read(folder/'psd.json')['sha256']==digest(folder/'result.psd'),'PSD digest')
    report.update(visualReview=note,emptyPlanEqualsPaint10=True,psdPlanes=7,inkPixelsChanged=0,
                  files={k:digest(folder/k) for k in [*files,'objects.txt','result.psd','psd.json','index.html']})
    if action=='publish':
        save(folder/'audit.json',report)
        folder.rename(final)
    else:
        require(read(folder/'audit.json')==report,'Replay mismatch')
    print('PASS: frozen ink, protected regions, empty review, PSD, digest and replay')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('action',choices=('prepare','trial','publish','check'))
    parser.add_argument('folder',type=Path)
    parser.add_argument('--seen')
    parser.add_argument('--note')
    args=parser.parse_args()
    start(args.action,args.folder.resolve(),args)
