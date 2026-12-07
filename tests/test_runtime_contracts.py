import copy
import hashlib
import json
import tempfile
import unittest
import shutil
from pathlib import Path

from ocean_sim.runtime.contracts import validate_manifest


def _fixture():
    root = Path(tempfile.mkdtemp())
    cameras = {}
    for camera in ("C-L", "C-M", "C-R"):
        frame = root / "frames" / camera / "000000.png"
        frame.parent.mkdir(parents=True, exist_ok=True)
        frame.write_bytes(b"not-a-real-png")
        cameras[camera] = {
            "calibration": {
                "size": [2, 2],
                "intrinsics": [[1.0, 0.0, 1.0], [0.0, 1.0, 1.0], [0.0, 0.0, 1.0]],
                "distortion": [0.0] * 5,
                "center": [0.0, 0.0, 1.0],
                "forward": [0.0, 0.0, -1.0],
                "right": [1.0, 0.0, 0.0],
                "up": [0.0, 1.0, 0.0],
            },
            "frames": [f"frames/{camera}/000000.png"],
            "sha256": [hashlib.sha256(b"not-a-real-png").hexdigest()],
        }
    return root, {
        "schema_version": 1,
        "run_id": "fixture-1",
        "source": "synthetic",
        "fps": 8,
        "timestamps_s": [0.0],
        "cameras": cameras,
    }


class RuntimeManifestTests(unittest.TestCase):
    def test_accepts_complete_manifest_without_ground_truth(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        actual = validate_manifest(manifest, root=root, decode=False)
        self.assertEqual(actual["run_id"], "fixture-1")

    def test_rejects_ground_truth_keys(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["labels"] = "truth.jsonl"
        with self.assertRaisesRegex(ValueError, "labels"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_nan_time(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["timestamps_s"] = [float("nan")]
        with self.assertRaisesRegex(ValueError, "timestamps_s"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_duplicate_time(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["timestamps_s"] = [0.0, 0.0]
        invalid["cameras"]["C-L"]["frames"].append("frames/C-L/000000.png")
        invalid["cameras"]["C-L"]["sha256"].append(invalid["cameras"]["C-L"]["sha256"][0])
        with self.assertRaisesRegex(ValueError, "timestamps_s"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_left_handed_camera_basis(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["cameras"]["C-M"]["calibration"]["up"] = [0.0, -1.0, 0.0]
        with self.assertRaisesRegex(ValueError, "handed"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_invalid_intrinsic_matrix(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["cameras"]["C-M"]["calibration"]["intrinsics"][0][0] = 0.0
        with self.assertRaisesRegex(ValueError, "intrinsics"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_nonzero_distortion(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["cameras"]["C-M"]["calibration"]["distortion"][0] = 0.1
        with self.assertRaisesRegex(ValueError, "distortion"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_changed_frame_hash(self):
        root, manifest = _fixture()
        self.addCleanup(shutil.rmtree, root)
        invalid = copy.deepcopy(manifest)
        invalid["cameras"]["C-R"]["sha256"][0] = "0" * 64
        with self.assertRaisesRegex(ValueError, "sha256"):
            validate_manifest(invalid, root=root, decode=False)


if __name__ == "__main__":
    unittest.main()
