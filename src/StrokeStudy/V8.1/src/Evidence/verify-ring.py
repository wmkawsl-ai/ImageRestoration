"""Check a V8.1 run and write verification.json next to its PNGs."""
from pathlib import Path
from hashlib import sha256
import sys
import json
import cv2
import numpy as np

if len(sys.argv) != 2:
    raise SystemExit("Usage: python verify-ring.py path/to/LineStudy/Evidence/V81")
out = Path(sys.argv[1]).resolve()
here = out.parent

def digest(path):
    return sha256(path.read_bytes()).hexdigest()

def read(path, channels=3):
    a = cv2.imread(str(path), cv2.IMREAD_UNCHANGED)
    assert a is not None and a.shape == (7680,3544,channels) and a.dtype == np.uint8, path
    return a

def changes(a,b):
    diff = cv2.absdiff(a,b)
    return np.any(diff != 0, axis=2)

def verify_layer(back, layer, target):
    pic = read(layer,4)
    for y in range(0,7680,128):
        rows = slice(y,y+128)
        a = pic[rows,:,3:4].astype(np.uint16)
        calc = (back[rows]*(255-a) + pic[rows,:,:3]*a + 127)//255
        assert np.array_equal(calc, target[rows]), (layer,y)
    return int(np.count_nonzero(pic[:,:,3]))

if __name__ == '__main__':
    v8path = here / "Final/merged.png"
    old_hash = digest(v8path)
    assert old_hash == "3a8125d2d56e58b91478406bf8381fd686351964efbc270ce5297c19e9540246"
    base = read(here / "../Illumination/Daniya/merged.png")
    old = read(v8path)
    spots = read(out / "noise-only.png")
    new = read(out / "merged.png")
    repair, glint, total = changes(old,spots),changes(spots,new),changes(old,new)
    assert not np.any(repair & glint)
    assert np.array_equal(repair|glint,total)
    assert np.array_equal(base[glint],new[glint])
    assert np.array_equal(old[repair],base[repair])
    assert not np.any(read(here/"Final/inlay.png",4)[repair,3])
    ys,xs = np.where(total)
    assert np.all(((xs-1964)/115)**2 + ((ys-5190)/111)**2 <= 1)
    gy,gx = np.where(glint)
    assert (gx.min(),gy.min(),gx.max(),gy.max()) == (2005,5195,2032,5266)
    assert glint.sum() == 266 and repair.sum() == 41
    assert np.array_equal(cv2.imread(str(out/"focus.png")),new[4440:6280,1160:2640])
    assert verify_layer(old,out/"patch-on-V8.png",new) == int(total.sum())
    verify_layer(base,out/"inlay.png",new)
    sample = []
    for u,v in [(879,770),(880,772),(881,774),(882,777)]:
        i,j = 4440+v,1160+u
        assert repair[i,j]
        sample.append(dict(x=j,y=i, before_rgb=old[i,j,::-1].tolist(),after_rgb=new[i,j,::-1].tolist()))
    report = {
        "size_wh":[new.shape[1],new.shape[0]],
        "v8_sha256":old_hash,
        "noise_only_sha256": digest(out/"noise-only.png"),
        "v81_sha256": digest(out/"merged.png"),
        "speck_pixels":int(repair.sum()),"removed_cyan_pixels":int(glint.sum()),
        "changed_pixels":int(total.sum()),
        "changed_bbox_xyxy_inclusive":[int(xs.min()),int(ys.min()),int(xs.max()),int(ys.max())],
        "changes_outside_upper_link":0,"v6_inlay_exact":True,"v8_patch_exact":True,
        "examples":sample
    }
    (out/"verification.json").write_text(json.dumps(report,indent=2)+"\n",encoding="utf8")
    print(json.dumps(report))
