"""Lightweight regressions for configuration errors and JSON persistence."""
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier
import unittest
from unittest.mock import patch

from ocean_sim.config import dump, validate


class ConfigValidationTests(unittest.TestCase):
    def test_non_object_root_is_a_readable_validation_error(self):
        for value in (None, True, 42, 1.5, 'scene', []):
            with self.subTest(value=value):
                with self.assertRaisesRegex(ValueError, 'scene: Objekt erwartet'):
                    validate(value)


class JsonPersistenceTests(unittest.TestCase):
    def test_concurrent_writers_commit_complete_json_without_colliding(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'report.json'
            payloads = [{'writer': i, 'text': 'Wellen 🌊'*100} for i in range(2)]
            ready = Barrier(2)
            replace = Path.replace

            def synchronized_replace(source, target):
                ready.wait(timeout=5)
                return replace(source, target)

            with patch.object(Path, 'replace', synchronized_replace):
                with ThreadPoolExecutor(max_workers=2) as pool:
                    jobs = [pool.submit(dump, path, value) for value in payloads]
                    errors = [job.exception(timeout=10) for job in jobs]
            self.assertEqual(errors, [None, None])
            self.assertIn(json.loads(path.read_text(encoding='utf-8')), payloads)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_failed_replace_preserves_existing_json_and_removes_staging_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'report.json'
            dump(path, {'version': 'original'})
            original = path.read_bytes()
            with patch.object(Path, 'replace', side_effect=OSError('disk unavailable')):
                with self.assertRaisesRegex(OSError, 'disk unavailable'):
                    dump(path, {'version': 'replacement'})
            self.assertEqual(path.read_bytes(), original)
            self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_invalid_json_values_never_replace_existing_document(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'report.json'
            dump(path, {'valid': True})
            original = path.read_bytes()
            for value in (float('nan'), float('inf'), object()):
                with self.subTest(value=value):
                    with self.assertRaises((ValueError, TypeError)):
                        dump(path, value)
                    self.assertEqual(path.read_bytes(), original)
                    self.assertEqual(list(Path(tmp).iterdir()), [path])

    def test_save_does_not_overwrite_an_unrelated_pending_file(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'report.json'
            other = path.with_suffix('.json.pending')
            other.write_text('another process owns this', encoding='utf-8')
            dump(path, {'saved': True})
            self.assertEqual(other.read_text(encoding='utf-8'), 'another process owns this')
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'saved': True})

    def test_save_creates_parent_directories_and_keeps_unicode(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'nested'/'report.json'
            dump(path, {'text': 'Küste 🌊'})
            self.assertEqual(json.loads(path.read_text(encoding='utf-8')), {'text': 'Küste 🌊'})
            self.assertTrue(path.read_bytes().endswith(b'\n'))
