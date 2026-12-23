"""Regression: no accepted decisions reproduces V8.1. Replay without old composites."""
from unittest.mock import patch
import io, contextlib
import render as engine
from study import OUT,PROOF,PROJECT,src,ORDER,cv,np,read,save,V,sha,load,Path,layers,DATA
def check():
    original_read=cv.imread
    def checked_read(name,*args):
        p=Path(name).resolve()
        # Only the four V8.1 inputs and its 307-pixel guard, fresh proposals,
        # the V8.1 crops, and aligned donor/line PNGs are legal during replay.
        allowed=(p.parent==V.parent and p.name in {'merged.png','original-color.png','original-ink.png','inlay.png','patch-on-V8.png'})
        allowed|=(p.parent==PROOF/'gates' and p.stem in ORDER)
        allowed|=any(p.parent==src(k) and (p.name=='base.png' or p.name.endswith(('-aligned.png','-line.png'))) for k in ORDER)
        if not allowed:raise AssertionError(p)
        seen.add(p.relative_to(PROJECT).as_posix())
        return original_read(name,*args)
    baseline=layers()
    seen=set()
    with patch.object(cv,'imread',checked_read),patch.object(engine,'write'),patch.object(engine,'save'),contextlib.redirect_stdout(io.StringIO()):
        with patch.object(engine,'decisions',return_value={k:[] for k in ORDER}):
            blank=engine.render()
            assert all(np.array_equal(x,y) for x,y in zip(blank,baseline))
            del blank
        real=engine.render()
    paths=[OUT/(engine.STEM+'.png'),OUT/'color.png',OUT/'ink.png']
    assert all(np.array_equal(img,load(p)) for img,p in zip(real,paths))
    audit=read(OUT/'audit.json')
    assert sha(V)==audit['sha256'] and sha(engine.PLAN)==audit['sourceDecisions']
    assert all(audit['outputHashes'][p.stem]==sha(p) for p in paths)
    checks=dict(canvas=sha(V),noDecisionCompositeAndLayersMatchV81=True,recordedDecisionCompositeAndLayersMatchExport=True,
        allowedRasterReads=sorted(seen),program={p.name:sha(p) for p in sorted(engine.HERE.glob('*.py'))})
    save(OUT/'isolation.json',checks)
    print('PASS / no decisions = V8.1 / replay = Paint10 / three images each /',len(seen),'allowed raster sources')
if __name__=='__main__':check()
