"""Sample the Paint09 reference windows with the pinned local MiniMax H3 runtime."""
import sys
from settings import *
stage=sys.argv[1];sys.argv=sys.argv[:1]
sys.path.insert(0,str(ENGINE))
import d_model as h
import torch,numpy as np
from PIL import Image
info=read(R/'input.json')
basecheck()
assert info['base']==sha(V) and info['seeds']==seeds
for k in boxes:assert info['refs'][k]==sha(R/k/'base.png') and prompt(k)==info['prompts'][k]
def ref(k,vae):
    t=torch.from_numpy(np.array(Image.open(R/k/'base.png').convert('RGB')))[None].float()/255
    return h._image_refs({'image_1':t},vae,lambda w,h:(1024,1024),lambda w,h:(1024,1024))
@torch.inference_mode()
def run():
    if stage=='encode':
        h.mm.EXTRA_RESERVED_VRAM=8*1024**3
        digest=h.validate(h.text)
        clip=h.sd.load_clip(ckpt_paths=[str(h.text)],disable_dynamic=True)
        for k in boxes:
            _,im,_=ref(k,None)
            cond=clip.encode_from_tokens_scheduled(clip.tokenize(prompt(k),images=im,picture_label='Picture %d: '))
            torch.save(cond,R/k/'context.pt')
            save(R/k/'encoder.json',dict(text=digest,input_sha=sha(R/'input.json'),cond=sha(R/k/'context.pt')))
            print(k,'encoded',cond[0][0].shape,flush=True)
    elif stage=='anchor':
        vae=h.vload()
        for k in boxes:
            _,_,anchor=ref(k,vae)
            assert list(anchor[0]['latent'].shape)==[1,24,1,64,64]
            torch.save(anchor,R/k/'anchor.pt')
            save(R/k/'anchor.json',dict(ref=sha(R/k/'base.png'),latent=sha(R/k/'anchor.pt')))
            print(k,'anchor',flush=True)
    elif stage=='sample':
        modelhash=h.validate(h.diff)
        model=h.sd.load_diffusion_model(str(h.diff),model_options={},disable_dynamic=True)
        assert 'MiniMaxH3Image' in type(model.model).__name__
        for k in boxes:
            d=R/k
            enc=read(d/'encoder.json');anc=read(d/'anchor.json')
            assert enc['input_sha']==sha(R/'input.json') and enc['cond']==sha(d/'context.pt')
            assert anc['ref']==sha(d/'base.png') and anc['latent']==sha(d/'anchor.pt')
            ctx,refs=[torch.load(d/(f+'.pt'),weights_only=True,map_location='cpu') for f in ['context','anchor']]
            pos=h.node_helpers.conditioning_set_values(ctx,{'minimax_refs':refs})
            for seed in seeds:
                a=torch.zeros([1,24,1,64,64])
                noise=h.comfy.sample.prepare_noise(a,seed)
                z=h.comfy.sample.sample(model,noise,6,1.,'euler','simple',pos,pos,a,denoise=1.,seed=seed)
                assert torch.isfinite(z).all()
                torch.save(z.cpu(),d/f'{seed}.pt')
                print('sampled',k,seed,flush=True)
        save(R/'sampler.json',dict(model=modelhash,steps=6,cfg=1,sampler='euler',scheduler='simple',denoise=1,seeds=seeds,input_sha=sha(R/'input.json'),size=[1024,1024]))
    elif stage=='decode':
        vae=h.vload();out={}
        for k in boxes:
            for seed in seeds:
                z=torch.load(R/k/f'{seed}.pt',map_location='cpu',weights_only=True)
                im=vae.decode(z).reshape(-1,1024,1024,3)[0].cpu()
                assert torch.isfinite(im).all()
                arr=(im.numpy().clip(0,1)*255).round().astype('uint8')
                p=R/k/f'{seed}.png'
                Image.fromarray(arr).save(p)
                assert np.array_equal(arr,np.asarray(Image.open(p)))
                # Large blank areas can produce valid low-contrast crops on new images.
                if arr.std()<=6:
                    with Image.open(R/k/'base.png') as base:
                        assert np.asarray(base.convert('L')).std()<=12, 'Unexpected blank generation'
                out[f'{k}/{seed}']=sha(p)
                print('decoded',k,seed,flush=True)
        save(R/'outputs.json',dict(vae=sha(h.vae_file),images=out))
    else:raise ValueError(stage)
run()
