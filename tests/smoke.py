"""Check Paint13 geometry and layered export without sample pictures or model downloads."""
from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src/LineJudge/Paint13"))
from daniya import find_cut, split, over, layered, verify_psd, write


class Paint13Checks(unittest.TestCase):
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
