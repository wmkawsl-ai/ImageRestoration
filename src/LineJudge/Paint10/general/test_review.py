"""Run with the project Python. The optional integration test reads PAINT10_TEST_JOB."""
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import numpy as np

from evidence import prepare, read, load
from execution import run
from strokes import parse, compose


class ReviewTests(unittest.TestCase):
    data = dict(size=[80,64], boxes=dict(a=[0,0,64], b=[16,0,64]), seeds=[1,2],
                source='test', files={'base/merged.png': 'test'})
    plan = """@ test
window a retain border
window b second view
p1 copy a 1 6 .9 12,31 58,31 horizontal contour
p2 lock b 2 5 0 41,25 41,38 gap across overlap
"""

    def test_invalid_inputs(self):
        for old,new in [('@ test','@ other'), ('second view','pending'), ('p2','p1'),
                        ('a 1','a 3'), ('12,31','76,31'), ('copy','tip'), ('6 .9','6 0')]:
            with self.subTest(old=old), self.assertRaises(ValueError):
                parse(self.plan.replace(old,new), self.data, 'test')

    def test_cross_window_lock(self):
        bg = np.full((64,80,3), 220, np.uint8)
        ink = np.zeros((64,80,4), np.uint8)
        dc = np.full((64,64,3), 60, np.uint8)
        prem = np.zeros((64,64,4), np.float32)
        for action in ('copy', 'lift'):
            plan,_ = parse(self.plan.replace('copy', action), self.data, 'test')
            with patch('strokes.layers', return_value=(bg,bg,ink,np.zeros((64,80),bool))), \
                 patch('strokes.donor', return_value=(dc,dc,prem)), \
                 patch('strokes.load', return_value=np.full((64,64),255,np.uint8)):
                imgs, stats = compose(None, Path('.'), self.data, plan)
            self.assertGreater(stats['changed'], 0)
            self.assertEqual(imgs['owner'][31,24], 1)
            self.assertEqual(imgs['owner'][31,41], 0)
            self.assertTrue(np.array_equal(imgs['result'][31,41], bg[31,41]))

    @unittest.skipUnless(os.getenv('PAINT10_TEST_JOB'), 'optional cached-job check')
    def test_cached_job(self):
        job=Path(os.environ['PAINT10_TEST_JOB']).resolve()
        with TemporaryDirectory(prefix='paint10-test-') as temp:
            out=Path(temp)/'test'
            prepare(job,out)
            rec=read(out/'review-input.json')
            self.assertFalse((out/'trial').exists())
            with self.assertRaisesRegex(ValueError, 'complete the visual review'):
                run('TrialPaint10',out)
            lines=['@ '+rec['binding']]
            seed=rec['inputs']['seeds'][0]
            for i,(key,(x,y,n)) in enumerate(rec['inputs']['boxes'].items()):
                lines.extend([f'window {key} reject all for control test',
                              f't{i} skip {key} {seed} 1 0 {x},{y} {x+1},{y} test only'])
            plan=out/'decisions.txt'
            plan.write_text('\n'.join(lines), encoding='utf8')
            run('TrialPaint10',out)
            trial=read(out/'trial/trial.json')
            self.assertEqual(trial['changed'], 0)
            self.assertTrue(np.array_equal(load(out/'trial/result.png'), load(job/'base/merged.png')))
            with self.assertRaisesRegex(ValueError,'Wrong trial hash'):
                run('PublishPaint10',out,'stale','test only')
            plan.write_text('\n'.join(lines)+'\n# changed', encoding='utf8')
            with self.assertRaisesRegex(ValueError,'Review changed'):
                run('PublishPaint10',out,trial['trialHash'],'test only')
            self.assertFalse((out/'final').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
