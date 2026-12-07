import importlib.util
import unittest
from pathlib import Path

SPEC = importlib.util.spec_from_file_location('quality_cli', Path(__file__).resolve().parents[1]/'scripts/render_quality.py')
assert SPEC and SPEC.loader
quality = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(quality)


class ReviewTests(unittest.TestCase):
    def test_comparison_requires_identical_sampling(self):
        base = {'config': {}, 'cameras': {}, 'samples': 4, 'engine': 'CYCLES'}
        quality.check_control(base, dict(base))
        for updates in ({'samples': 2}, {'engine': 'BLENDER_EEVEE'}, {'cameras': {'C-M': {}}}):
            with self.assertRaises(ValueError):
                quality.check_control(base, dict(base, **updates))

    def test_crop_bounds_identical_for_both_renders(self):
        old = {'views': {'C-M': {'bbox_xyxy_px': [10, 20, 25, 35]}}}
        new = {'views': {'C-M': {'bbox_xyxy_px': [15, 22, 42, 39]}}}
        box = quality.matched_crop([old, new], 'C-M', 160, 90)
        self.assertLessEqual(box[0], 10)
        self.assertGreaterEqual(box[2], 42)
        self.assertEqual(box, quality.matched_crop([new, old], 'C-M', 160, 90))
