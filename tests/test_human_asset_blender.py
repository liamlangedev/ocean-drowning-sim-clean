"""Opt-in real Blender/MPFB integration, never a default download."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
BLENDER = os.environ.get('OCEAN_TEST_BLENDER')
MPFB = os.environ.get('OCEAN_TEST_MPFB')

@unittest.skipUnless(BLENDER and MPFB, 'explicit local Blender and MPFB required')
class HumanAssetBlenderTests(unittest.TestCase):
    def test_build_inspect_and_transform_real_human(self):
        assert BLENDER and MPFB  # skipUnless narrows both at runtime
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)/'human'
            env = dict(os.environ, BLENDER_USER_RESOURCES=str(Path(tmp)/'profile'),
                       XDG_CONFIG_HOME=str(Path(tmp)/'config'), HOME=tmp)
            build = subprocess.run([BLENDER, '-b', '--factory-startup', '--disable-autoexec',
                '--python-exit-code', '1', '--python', str(ROOT/'scripts/prepare_human_asset.py'),
                '--', '--mpfb', MPFB, '--output', str(out), '--skin-masks'], env=env, capture_output=True, text=True, timeout=120)
            self.assertEqual(build.returncode, 0, build.stdout[-5000:]+build.stderr[-2000:])
            inspect = subprocess.run([BLENDER, '-b', '--factory-startup', '--disable-autoexec',
                '--python-exit-code', '1', '--python', str(ROOT/'scripts/inspect_human_asset.py'),
                '--', '--asset', str(out/'human.blend'), '--output', str(out/'inspection.json')],
                env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(inspect.returncode, 0, inspect.stdout[-5000:]+inspect.stderr[-2000:])
            report = json.loads((out/'inspection.json').read_text())
            self.assertEqual(report['status'], 'valid')
            self.assertGreater(report['vertices'], 1000)
            self.assertTrue(report['weighted_meshes'])
            self.assertGreaterEqual(report['height_m'], 1.55)
            self.assertLessEqual(report['height_m'], 2.05)
            self.assertFalse(report['missing_textures'])
            provenance = json.loads((out/'provenance.json').read_text())
            self.assertEqual(provenance['source_revision'], 'd0a32e57a7f915cb2f2b95410e2117648c7bbb7e')
            self.assertEqual(provenance['asset_license_id'], 'CC0-1.0')
            self.assertEqual(set(provenance['packed_mpfb_uv_masks_sha256']), {'face', 'lips', 'eyelids'})
            checks = subprocess.run([BLENDER, '-b', '--factory-startup', '--disable-autoexec',
                '--python-exit-code', '1', '--python', str(ROOT/'tests/blender_human_checks.py'),
                '--', '--asset', str(out/'human.blend')], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(checks.returncode, 0, checks.stdout[-5000:]+checks.stderr[-2000:])
            swimwear = subprocess.run([BLENDER, '-b', '--factory-startup', '--disable-autoexec',
                '--python-exit-code', '1', '--python', str(ROOT/'tests/blender_swimwear_checks.py'),
                '--', str(out/'human.blend')], env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(swimwear.returncode, 0, swimwear.stdout[-5000:]+swimwear.stderr[-2000:])

if __name__ == '__main__':
    unittest.main()
