import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from ocean_sim.rendering.assets import validate_asset, load_registry


class RenderAssetTests(unittest.TestCase):
    def test_accepts_verified_asset_and_returns_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = b'fixture asset'
            (root / 'human.blend').write_bytes(data)
            entry = {'id': 'fixture', 'source': 'https://example.invalid/source',
                     'license_id': 'CC0-1.0', 'path': 'human.blend',
                     'sha256': hashlib.sha256(data).hexdigest()}
            self.assertEqual(validate_asset(root, entry), root / 'human.blend')

    def test_rejects_parent_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'assets'
            root.mkdir()
            outside = Path(tmp) / 'outside.blend'
            outside.write_bytes(b'x')
            entry = {'id': 'x', 'source': 'source', 'license_id': 'license',
                     'path': '../outside.blend', 'sha256': hashlib.sha256(b'x').hexdigest()}
            with self.assertRaises(ValueError):
                validate_asset(root, entry)

    def test_rejects_changed_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'asset').write_bytes(b'changed')
            entry = {'id': 'x', 'source': 'source', 'license_id': 'CC0',
                     'path': 'asset', 'sha256': hashlib.sha256(b'original').hexdigest()}
            with self.assertRaises(ValueError):
                validate_asset(root, entry)

    def test_requires_source_license_and_valid_hash(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'asset').write_bytes(b'x')
            entry = {'id': 'x', 'path': 'asset', 'sha256': hashlib.sha256(b'x').hexdigest()}
            with self.assertRaises(ValueError):
                validate_asset(root, entry)
            entry.update(source='source', license_id='   ')
            with self.assertRaises(ValueError):
                validate_asset(root, entry)

    def test_registry_starts_empty(self):
        path = Path(__file__).parents[1] / 'assets' / 'registry.json'
        self.assertEqual(json.loads(path.read_text()), {'schema_version': 1, 'assets': []})


if __name__ == '__main__':
    unittest.main()
