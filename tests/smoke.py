"""Check Paint13 geometry and layered export without sample pictures or model downloads."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/LineJudge/Paint13"))
from daniya import find_cut, split, over, layered, verify_psd, write
from composition import stitch, correct, validate, grid


class Paint13Checks(unittest.TestCase):
    def test_rectangular_grid_and_single_window(self):
        for width, height in [(256,256), (384,256), (256,400), (420,384)]:
            with self.subTest(size=(width,height)):
                coords = [(x,y) for y in sorted({0,height-256}) for x in sorted({0,width-256})]
                boxes = {f'tile{i}':[x,y,256] for i,(x,y) in enumerate(coords)}
                data = dict(size=[width,height],boxes=boxes)
                plan = dict(windows={k:dict(pick='base', left=.4, top=.6) for k in boxes})
                base = np.random.default_rng(1).integers(256,size=(height,width,4),dtype=np.uint8)
                actual, routes = stitch(None,data,plan,base)
                self.assertTrue(np.array_equal(actual,base))
                self.assertEqual(len(routes),len(boxes)-1)
        del boxes['tile1']
        with self.assertRaises(ValueError):
            grid(data)

    def test_review_and_protection(self):
        data = dict(size=[80,80],boxes={'tile0':[0,0,80]},seeds=[1,2])
        choice = dict(note='Keep right arc',pick=1,top=.5,left=.5)
        edit = dict(id='a',path='11,20 61,20 61,57 11,57',feather=1,note='Restore mark')
        edit['from']='base'
        plan = dict(binding='ok',windows={'tile0':choice},edits=[edit],protect={'eye':[25,25,40,40]})
        validate(plan,data,'ok')
        with self.assertRaises(ValueError):
            validate(plan,data,'wrong')
        for bad in [dict(note='pending'),dict(pick=3),dict(top=-1)]:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                validate(dict(plan,windows={'tile0':dict(choice,**bad)}),data,'ok')
        frame = np.zeros((80,80,4),np.uint8)
        base = np.full_like(frame,230)
        used, protected, stats = correct(None,data,plan,base,frame)
        self.assertFalse(frame[protected].any())
        self.assertFalse(frame[used==0].any())
        self.assertTrue(np.array_equal(frame[35,49],base[35,49]))
        self.assertGreater(stats[0]['changed'],0)
        plan['protect']['eye']=[0,0,80,80]
        with self.assertRaisesRegex(ValueError,'Inactive'):
            correct(None,data,plan,base,frame)

    def test_seam(self):
        a = np.full((200, 132, 4), 230, dtype=np.uint8)
        b = np.full_like(a, 60)
        b[:, 44:58] = a[:, 44:58]
        route = find_cut(a, b, 0.5)
        self.assertEqual(len(route), len(a))
        self.assertTrue(np.all((route >= 44) & (route < 58)))
        self.assertTrue(np.all(np.abs(np.diff(route)) <= 1))

    def test_layers(self):
        pixels = np.full((72, 128, 3), [226, 211, 193], dtype=np.uint8)
        pixels[20:23, 12:92] = [41, 63, 85]
        hint = np.zeros(pixels.shape[:2], np.uint8)
        hint[20:23, 12:92] = 230
        color, ink = split(pixels, hint)
        self.assertTrue(np.array_equal(over(color, ink), pixels))
        self.assertTrue(ink[:, :, 3].any())
        layers = dict(result=pixels, color=color, ink=ink)
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            for name, data in layers.items():
                write(folder / (name + ".png"), data)
            layered.export(folder, "result")
            verify_psd(folder / "result.psd", layers)


if __name__ == "__main__":
    unittest.main(verbosity=2)
