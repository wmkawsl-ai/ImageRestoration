"""A fresh interpreter for each model so that H3, SAM and registration do not share VRAM."""
import hashlib
import json
from pathlib import Path
import sys
from PIL import Image, ImageOps

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[2]
PAINT = HERE.parent/'Paint09'
STROKES = PROJECT/'src/StrokeStudy'
ENGINE = PROJECT/'src/ComfyUI'
LINE_MODEL = HERE.parent/'line_model'
LINE_WEIGHTS = PROJECT/'data/models/line/chosen.pt'

def sha(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda: f.read(2**20), b''):
            h.update(block)
    return h.hexdigest()

def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix('.writing')
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False, allow_nan=False), encoding='utf8')
    tmp.replace(path)

def read(path):
    return json.loads(path.read_text(encoding='utf8'))

def init(source):
    digest = sha(source)
    if (JOB/'job.json').exists():
        info = read(JOB/'job.json')
        if info['source_sha256'] != digest or info['rgb_sha256'] != sha(JOB/'source.png'):
            raise ValueError('Image changed. Start a fresh job.')
        return
    with Image.open(source) as picture:
        if picture.format not in ('JPEG','PNG') or getattr(picture,'n_frames',1)!=1:
            raise ValueError('Supply one still JPG or PNG.')
        w,h=picture.size
        if min(w,h)<32 or w*h*16>90_000_000 or max(w,h)*4>30000:
            raise ValueError('Input requires sides 32..7500 px and at most 5,625,000 pixels (4x GDI+/PSD).')
        img = ImageOps.exif_transpose(picture)
        if 'A' in img.getbands() or 'transparency' in img.info:
            if img.convert('RGBA').getchannel('A').getextrema()[0] != 255:
                raise ValueError('Input must be opaque. Transparency is not discarded.')
        rgb=img.convert('RGB')
        rgb.save(JOB/'source.png')
    save(JOB/'job.json', dict(version=1, name=source.name, size=rgb.size, source_sha256=digest,
                              rgb_sha256=sha(JOB/'source.png'), scale=4))

def basecheck():
    assert sha(V)==info['base']

def prompt(k):
    return info['prompts'][k]

def main():
    global R,JOB,V,info,boxes,allboxes,old,seeds,extension,P,Q
    step=sys.argv[1]
    JOB=Path(sys.argv[2]).resolve()
    if step=='input':
        init(Path(sys.argv[3]))
        return
    R=JOB/'candidates'
    V=JOB/'base/merged.png'
    P=R
    Q=JOB/'canvas'
    job=read(JOB/'job.json')
    assert job['version']==1 and sha(JOB/'source.png')==job['rgb_sha256']
    sys.path.insert(1,str(PAINT))
    sys.path.insert(2,str(STROKES))
    if step=='base':
        import plate
        return plate.prepare(JOB)
    if step=='windows':
        import plan
        return plan.prepare(JOB)
    info=read(R/'input.json')
    boxes=allboxes=info['xy_square']
    seeds=info['seeds']
    old={'xy_square':{}}
    extension={}
    basecheck()
    # Supply the same interface as Paint09/settings.py, without importing its Daniya fixtures.
    sys.modules['settings']=sys.modules[__name__]
    if step in ('encode','anchor','sample','decode','register'):
        import plan
        return plan.run_stage(step)
    if step=='regions':
        import regions
        net=regions.predictor('cuda')
        for k in boxes:
            regions.propose(net,k,'cuda')
        return
    if step=='layers':
        import layered
        layered.export(JOB, 'result')
        import gallery_new
        return gallery_new.generate(JOB)
    import rebuild_image
    if step=='audit':
        return rebuild_image.check(record=True)
    {'canvas':rebuild_image.canvas, 'compose':rebuild_image.compose,
     'check':rebuild_image.check}[step]()

if __name__=='__main__':
    main()
