"""Full field H3 input grid and additional zoom references for Daniya."""
import json,hashlib
from pathlib import Path
PROJECT=Path(__file__).resolve().parents[3]
R=PROJECT/'runs/daniya'
STROKES=PROJECT/'src/StrokeStudy'
ENGINE=PROJECT/'src/ComfyUI'
LINE_MODEL=PROJECT/'src/LineJudge/line_model'
LINE_WEIGHTS=PROJECT/'data/models/line/chosen.pt'
DATA=PROJECT/'data/daniya'
P=DATA/'references'
Q=DATA/'layers'
V=DATA/'base/merged.png'
def read(p):return json.loads(p.read_text(encoding='utf8'))
def save(p,d):p.write_text(json.dumps(d,indent=2,ensure_ascii=False,allow_nan=False),encoding='utf8')
def sha(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
old=read(P/'input.json')
seeds=old['seeds']
boxes={'leftEye':(896,1632,896),'chain':(1392,4704,1200),'leftHair':(240,570,1344)}
for i in range(5):
    for j in range(2):
        boxes['tile%d%d'%(i,j)]=(1560*j,1424*i,1984)
extension={'lowChain':(1440,5376,1152)}
allboxes={**old['xy_square'],**boxes,**extension}
import os
if os.environ.get('PAINT09_LOWER')=='1':
    boxes=extension
    R=R/'extra'
def basecheck():
    assert sha(V)==old['base']==read(V.with_name('verification.json'))['v81_sha256']
def prompt(k):
    if k=='leftEye':return old['prompts']['eye']
    if k=='leftHair':return old['prompts']['hair'].replace('Keep the blue hair ornament intact','Keep all existing accessories intact')
    topic='the interlocking pale silver chain and its reflections, preserving the holes, the original number and order of links, joints and ribbon gaps' if k in ('chain','lowChain') else 'the visible existing forms with tapered delicate outlines and restrained interior shading'
    return ('Edit <Picture 1>. Carefully redraw this exact crop of a pastel anime illustration in a finished illustrator style. Clarify '+topic+'. Match the exact crop, contour positions, scale, color palette, light and shadows. Keep the soft highlights, empty space and intentional breaks in the line art. No additional objects, patterns, grids, text, frame or lettering.')
if __name__=='__main__':
    from PIL import Image
    basecheck()
    a=Image.open(V).convert('RGB')
    assert a.size==(3544,7680)
    for k,(x,y,n) in boxes.items():
        d=R/k;d.mkdir(exist_ok=True,parents=True)
        assert x+n<=a.width and y+n<=a.height
        a.crop((x,y,x+n,y+n)).save(d/'base.png')
    save(R/'input.json',dict(base=sha(V),xy_square=boxes,refs={k:sha(R/k/'base.png') for k in boxes},prompts={k:prompt(k) for k in boxes},seeds=seeds))
