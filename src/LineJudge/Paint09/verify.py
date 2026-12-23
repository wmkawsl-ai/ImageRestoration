"""Read-only result/system checks. Paint08 boxes enter only in this post-render regression test."""
import sys
from regions import *
from PIL import Image
def arr(p):
    with Image.open(p) as image:return np.asarray(image).copy()
def main(check_only=False):
    basecheck()
    h=read(Q/'sources.json')
    assert all(sha(PROJECT/p)==v for p,v in h.items())
    assert all(sha(Q/p)==v for p,v in read(Q/'checks.json')['sha256'].items())
    assert sha(Q/'canvas.psd')==read(Q/'psd.json')['sha256']
    files=['Daniya-Paint09.png','ink.png','color.png','density.png','votes.png','Daniya-Paint09.psd','summary.png','focus.png']
    hashes={p:sha(R/p) for p in files}
    assert hashes[files[5]]==read(R/'psd.json')['sha256']
    count=[]
    for folder in [P,R,R/'extra']:
        outputs=read(folder/'outputs.json')['images']
        assert all(sha(folder/(tag+'.png'))==digest for tag,digest in outputs.items())
        count.append(len(outputs))
    assert count==[12,39,3]
    fg=Image.open(R/'ink.png');bg=Image.open(R/'color.png')
    curr=arr(R/files[0]);prior=arr(Q/'canvas.png')
    assert curr.shape==(7680,3544,3) and fg.mode=='RGBA' and bg.mode=='RGB'
    assert np.array_equal(curr,np.asarray(Image.alpha_composite(bg.convert('RGBA'),fg).convert('RGB')))
    diff=(prior!=curr).any(axis=2)
    w=arr(R/'density.png');applied=w>0
    assert not diff[~applied].any()
    for name in ['color.png','ink.png']:
        first=arr(Q/name);last=arr(R/name)
        assert not ((first!=last).any(2)&~applied).any()
        del first,last
    fixed=arr(V.with_name('patch-on-V8.png'))[:,:,3]>0
    assert fixed.sum()==307 and not applied[fixed].any() and np.array_equal(curr[fixed],arr(V)[fixed])
    ring=read(R/'stats.json')
    assert diff.sum()==ring['changed'] and applied.sum()==ring['admitted']
    visited=np.zeros_like(w);all_gates=np.zeros_like(w)
    audit={};allparts={}
    original=Image.open(V)
    for k,(x,y,n) in allboxes.items():
        ix=np.s_[y:y+n,x:x+n]
        assert np.array_equal(arr(src(k)/'base.png'),np.asarray(original.crop((x,y,x+n,y+n))))
        assert np.array_equal(arr(out(k)/'final.png'),curr[ix])
        if k.startswith('tile'):visited[ix]+=1
        all_gates[ix]=np.maximum(all_gates[ix],arr(out(k)/'accepted.png'))
        a=read(out(k)/'parts.json')
        allparts[k]=[len(a['points']),len(a['parts'])]
        if k in ['eye','leftEye']:
            b,g,r=cv.split(im(src(k)/'base.png').astype('f'))
            comp=((r>g+50)&(b>g+14)&(g>60)).astype('uint8')
            num,lab,st,_=cv.connectedComponentsWithStats(comp)
            pupil=lab==(np.argmax(st[1:,-1])+1)
            audit[k+'_pupil_core']=[int(diff[ix][pupil].sum()),int(pupil.sum())]
    assert visited.min()>=1 and np.array_equal(all_gates,w)
    test=read(DATA/'regression.json')
    for k,tags in [('key',['tip','blank','clear_arc']),('bow',['left_gap','right_gap'])]:
        x,y,n=allboxes[k]
        for tag in tags:
            i,j,l,t=test[k][tag]
            z=diff[y+j:y+t,x+i:x+l]
            audit[tag]=[int(z.sum()),int(z.size)]
    row=read(R/'join.json')['cut']
    changes=np.mean(np.abs(curr[row-15:row+15].astype('f')-curr[row-16:row+14]),axis=2)
    local=changes[:,np.any(applied[row-15:row+15],axis=0)].mean(axis=1)
    assert all(audit[p][0]==0 for p in ('blank','clear_arc','eye_pupil_core','leftEye_pupil_core'))
    report=dict(grid_pixels=int((visited>0).sum()),total=int(curr.shape[0]*curr.shape[1]),sources=count,old_inputs=len(h),
       adopted=int(applied.sum()),changed=int(diff.sum()),outside=0,protected=307,protected_changed=0,
       png_exact=True,psd=read(R/'psd.json'),checks_changed_total=audit,sha256=hashes,
       sam_sha=sha(SAM),proposals=allparts,join_row=row,join_step=float(local[15]),join_max=float(local.max()))
    if check_only:
        frozen=read(R/'Final/audit.json')
        for field in ('sha256','grid_pixels','total','sources','old_inputs','adopted','changed',
                      'outside','protected','protected_changed','png_exact','sam_sha',
                      'checks_changed_total','proposals','psd'):
            if report[field]!=frozen[field]:
                raise ValueError(f'Paint09 differs from Final: {field}')
        print('Verified',sum(count),'candidates,',len(h),'inputs,',report['total'],'pixels')
    else:
        save(R/'audit.json',report)
    print('checks',audit,'join',local[15],local.max())
if __name__=='__main__':main(check_only='--check' in sys.argv)
