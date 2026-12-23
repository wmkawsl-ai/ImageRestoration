"""Offline Paint14 checks. Run with python -B tests/paint14.py."""
import copy
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src/LineJudge/Paint14'))
import continuity as c


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.spec = dict(name='Sample', search=[0,0,112,96], seed=[44,45],
                         view=[22,16,90,80], check=[35,30,65,60], point=[50,46,'x'])
        self.cfg = dict(areas=[self.spec], preserve=[[30,24,37,37]])
        self.base = np.full((384,448,3), 35, np.uint8)
        self.base[40:342,65:382] = [177,189,201]
        self.alpha = np.zeros(self.base.shape[:2], np.uint8)
        self.locked = np.zeros_like(self.alpha)
        self.locked[96:148,120:148] = 255

    def test_correction_and_limits(self):
        c.validate_areas(self.cfg, [448,384])
        before=self.base.copy()
        before[80:295,110:200] -= 24
        mask=c.region(self.spec,self.base,self.alpha,self.locked)
        ink=np.dstack([np.zeros_like(before),self.alpha])
        _,after=c.correct(before,self.base,mask,ink)
        self.assertFalse(mask[self.locked>0].any())
        self.assertFalse(mask[self.base[:,:,0]==35].any())
        np.testing.assert_array_equal(before[mask==0],after[mask==0])
        measure=c.metrics(self.base,dict(A=before,C=after),[self.spec])
        self.assertGreater(measure['A']['areas'][0]['gap'],20)
        self.assertLess(measure['C']['areas'][0]['gap'],2)
        np.testing.assert_array_equal(c.correct(self.base,self.base,mask,ink)[1],self.base)

    def test_bounds_and_units(self):
        for key,value in [('seed',[300,45]),('view',[3,4,3,5]),('check',[0,0,113,20]),
                          ('point',[50,46,'other']),('point',[2,2,'x']),('name','')]:
            bad = copy.deepcopy(self.cfg)
            bad['areas'][0][key]=value
            with self.subTest(key=key), self.assertRaises(ValueError):
                c.validate_areas(bad,[448,384])
        for bad in [dict(areas=[]),dict(areas=[self.spec,self.spec])]:
            with self.assertRaises(ValueError):
                c.validate_areas(bad,[448,384])

    def test_protected_seed_and_leak(self):
        with self.assertRaisesRegex(ValueError,'smooth surface'):
            c.region(dict(self.spec,seed=[33,31]),self.base,self.alpha,self.locked)
        with self.assertRaisesRegex(ValueError,'boundary'):
            c.region(self.spec,np.full_like(self.base,187),self.alpha,self.locked)


if __name__ == '__main__':
    unittest.main(verbosity=2)
