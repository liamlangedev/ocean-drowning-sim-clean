import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from ocean_sim.runtime.source import FrameSource, SourceError


class FrameSourceTests(unittest.TestCase):
    def _runtime(self):
        root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, root)
        cameras = {}
        for camera, color in (("C-L", (255, 0, 0)), ("C-M", (0, 255, 0)), ("C-R", (0, 0, 255))):
            frame = root / "frames" / camera / "000000.png"
            frame.parent.mkdir(parents=True)
            Image.new("RGB", (2, 2), color).save(frame)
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
                "sha256": [hashlib.sha256(frame.read_bytes()).hexdigest()],
            }
        manifest = {
            "schema_version": 1, "run_id": "source-test", "source": "synthetic", "fps": 8,
            "timestamps_s": [0.0], "cameras": cameras,
        }
        (root / "runtime.json").write_text(__import__("json").dumps(manifest), encoding="utf-8")
        return root

    def test_reads_one_synchronized_bundle(self):
        root = self._runtime()
        source = FrameSource(root)
        bundle = source.read(0)
        self.assertEqual(bundle.index, 0)
        self.assertEqual(bundle.timestamp_s, 0.0)
        self.assertEqual(bundle.images["C-M"].size, (2, 2))
        with self.assertRaises(StopIteration):
            source.read(1)

    def test_missing_camera_frame_is_a_source_error(self):
        root = self._runtime()
        (root / "frames/C-R/000000.png").unlink()
        with self.assertRaises(SourceError):
            FrameSource(root)

    def test_runtime_manifest_is_the_only_metadata_input(self):
        root = self._runtime()
        (root / "labels.jsonl").write_text('{"actor_id":"a00"}\n', encoding="utf-8")
        bundle = FrameSource(root).read(0)
        self.assertNotIn("labels", bundle.__dict__)


if __name__ == "__main__":
    unittest.main()
