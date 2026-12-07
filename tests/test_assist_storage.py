import json
import tempfile
import unittest
from pathlib import Path

from ocean_sim.runtime.storage import RunStore, fingerprint


class RunStoreTests(unittest.TestCase):
    def test_fingerprint_is_order_independent_and_changes_with_inputs(self):
        hashes = {"a": "a" * 64, "b": "b" * 64}
        first = fingerprint(manifest_hash=hashes["a"], settings={"threshold": .1, "zone": [1, 2]},
                            code_revision="abc", detector_hash=hashes["b"], model_hash=None)
        second = fingerprint(manifest_hash=hashes["a"], settings={"zone": [1, 2], "threshold": .1},
                             code_revision="abc", detector_hash=hashes["b"], model_hash=None)
        self.assertEqual(first, second)
        self.assertNotEqual(first, fingerprint(manifest_hash="c" * 64, settings={}, code_revision="abc",
                                               detector_hash=hashes["b"], model_hash=None))

    def test_decision_persists_and_can_be_read_back(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = RunStore(Path(tmp))
            store.write_run({"run_id": "r1", "fingerprint": "f" * 64})
            event = store.record_decision("event-1", "seen", "operator note")
            self.assertEqual(event["action"], "seen")
            rows = [json.loads(line) for line in (Path(tmp) / "decisions.jsonl").read_text().splitlines()]
            self.assertEqual(rows[0]["event_id"], "event-1")

    def test_invalid_decision_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            store = RunStore(Path(tmp))
            with self.assertRaises(ValueError):
                store.record_decision("event-1", "deploy", "")


if __name__ == "__main__":
    unittest.main()
