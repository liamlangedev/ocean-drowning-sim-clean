import copy
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from ocean_sim.rendering.recipe import validate_recipe, recipe_fingerprint, validate_approval


class RenderRecipeTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / 'assets').mkdir()
        (self.root / 'motions').mkdir()
        payload = b'fixture mesh'
        (self.root / 'assets/human.blend').write_bytes(payload)
        self.asset_hash = hashlib.sha256(payload).hexdigest()
        self.entry = {'id': 'human-v4', 'source': 'fixture source', 'license_id': 'CC0-1.0',
                      'path': 'assets/human.blend', 'sha256': self.asset_hash}
        (self.root / 'assets/registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [self.entry]}))
        for name in ('crawl', 'treading', 'irregular', 'floating'):
            (self.root / 'motions' / f'{name}.json').write_text('{}')
        self.recipe = {'schema_version': 1, 'asset_version': 'coast-human-v4',
                       'human_asset_id': 'human-v4', 'human_registry': 'assets/registry.json',
                       'motion_library': 'motions', 'water_profile': 'coastal-v4',
                       'label_visibility': 'sampled-surface-v1', 'quality_approved': False,
                       'budgets': {'max_cameras': 3, 'max_frames': 32, 'max_samples': 8}}

    def tearDown(self):
        self.tmp.cleanup()

    def test_validates_recipe_and_asset_provenance(self):
        result = validate_recipe(self.root, self.recipe)
        self.assertEqual(result['human_asset_id'], 'human-v4')

    def test_recipe_fingerprint_changes_with_recipe(self):
        first = recipe_fingerprint(self.root, self.recipe)
        changed = copy.deepcopy(self.recipe)
        changed['water_profile'] = 'other'
        self.assertNotEqual(first, recipe_fingerprint(self.root, changed))

    def test_v4_requires_verified_asset(self):
        (self.root / 'assets/human.blend').unlink()
        with self.assertRaises(ValueError):
            validate_recipe(self.root, self.recipe)

    def test_rejects_unknown_fields_and_oversized_budget(self):
        changed = dict(self.recipe, legacy_scene_config={})
        with self.assertRaises(ValueError):
            validate_recipe(self.root, changed)
        changed = copy.deepcopy(self.recipe)
        changed['budgets']['max_frames'] = 33
        with self.assertRaises(ValueError):
            validate_recipe(self.root, changed)

    def test_approval_binds_exact_fingerprint(self):
        fingerprint = recipe_fingerprint(self.root, self.recipe)
        approval = {'schema_version': 1, 'recipe_sha256': fingerprint,
                    'approved_by': 'user', 'approved_at': '2026-12-07T00:00:00Z'}
        self.assertTrue(validate_approval(approval, fingerprint))
        with self.assertRaises(ValueError):
            validate_approval(approval, '0' * 64)

    def test_foam_ablation_is_boolean_and_fingerprinted(self):
        with self.assertRaisesRegex(ValueError, 'foam_enabled'):
            validate_recipe(self.root, dict(self.recipe, foam_enabled='false'))
        self.assertNotEqual(recipe_fingerprint(self.root, dict(self.recipe, foam_enabled=True)),
                            recipe_fingerprint(self.root, dict(self.recipe, foam_enabled=False)))

    def test_material_profile_is_explicit_and_fingerprinted(self):
        with self.assertRaisesRegex(ValueError, 'material_profile'):
            validate_recipe(self.root, dict(self.recipe, material_profile='inexistent'))
        self.assertNotEqual(recipe_fingerprint(self.root, self.recipe), recipe_fingerprint(
            self.root, dict(self.recipe, material_profile='mpfb-uv-swimwear-v1')))


if __name__ == '__main__':
    unittest.main()
