"""Inspect the finished image and prepare comparisons. Paint09 is read here only."""
from render import *
from PIL import Image,ImageDraw,ImageFont
import json
def overview(images,crop,width,dest):
    rows=[]
    for text,arr in images:
        m=size(arr[boxix(crop)],width)
        title=Image.new('RGB',(width,40),'#f4f3ef')
        pen=ImageDraw.Draw(title)
        pen.text((16,5),text,fill='#23363b',font=ImageFont.truetype('msyh.ttc',20))
        rows.extend([np.asarray(title)[:,:,::-1],m])
    write(dest,np.vstack(rows))
def check():
    audit=read(OUT/'audit.json')
    assert audit['sha256']==sha(V) and audit['sourceDecisions']==sha(PLAN)
    for name,value in audit['outputHashes'].items():assert sha(OUT/(name+'.png'))==value
    assert read(OUT/'psd.json')['sha256']==sha(OUT/(STEM+'.psd'))
    b,c,z=layers()
    a=rgb(OUT/(STEM+'.png'))
    cc=rgb(OUT/'color.png');zz=load(OUT/'ink.png')
    assert np.array_equal(over(cc,zz),a)
    allowed=load(PROOF/'allowed.png',0)>0
    guard=protected().astype('uint8')
    anchors(guard)
    assert np.array_equal(guard*255,load(PROOF/'protected.png',0))
    freeze=~allowed|(guard!=0)
    diff=np.any(a!=b,2)
    assert np.array_equal(diff,load(PROOF/'applied.png',0)>0)
    assert not np.any(diff&freeze)
    for l,r in [(cc,c),(zz,z)]:
        assert not np.any(np.any(l!=r,axis=2)&freeze)
    assert int(diff.sum())==audit['changed']
    del c,z,cc,zz
    reference=R/'Final/Daniya-Paint09.png'
    old=rgb(reference)
    assert old.shape==a.shape==b.shape==(7680,3544,3)
    images=[('01   V8.1    /    回填底稿',b),('02   Paint10    /    逐笔回填',a),('03   Paint09    /    仅作对照',old)]
    overview(images,[872,1882,2712,2542],1288,OUT/'eyes.png')
    overview(images,[1530,3480,1850,4100],320,OUT/'key.png')
    eyes={}
    for k,(l,t,r,d) in zip(EYES,[(924,1902,1600,2244),(1990,2164,2636,2530)]):
        i=np.s_[t:d,l:r]
        eyes[k]=dict(rect=[l,t,r,d],pixels=int(diff[i].size),changed=int(diff[i].sum()),
                     protected=int(guard[i].sum()),protectedChanged=int((diff[i]&(guard[i]>0)).sum()),
                     changed09=int(np.any(old[i]!=b[i],axis=2).sum()))
    comparison=dict(eyes=eyes,referenceOnly=str(reference.relative_to(PROJECT).as_posix()),referenceSHA=sha(reference),
         unchanged=int((~diff).sum()),unchangedPercent=round(100*(~diff).mean(),4),lockedLayersChecked=True)
    save(OUT/'comparison.json',comparison)
    print(comparison)
    ind=read(OUT/'inventory.json')
    data={}
    for k,w in audit['windows'].items():
        x,y,n=allboxes[k]
        images={str(s):'../../'+(src(k)/f'{s}-aligned.png').relative_to(PROJECT).as_posix() for s in seeds}
        data[k]=dict(**w,images=images,loc=[x,y,n],bounds=ind['windows'][k]['box'])
    model=dict(windows=data,audit={k:v for k,v in audit.items() if k not in ('history','windows')})
    template=(HERE/'viewer.html').read_text(encoding='utf8')
    (OUT/'index.html').write_text(template.replace('/*DATA*/{}',json.dumps(model,ensure_ascii=False).replace('</','<\\/')),encoding='utf8')
if __name__=='__main__':check()
