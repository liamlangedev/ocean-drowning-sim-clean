import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from ocean_sim.config import load
from ocean_sim.physics import cameras
from scripts.assist_run import run


class EmptyDetector:
    def __call__(self, image, threshold):
        return []


class AssistRunPathTests(unittest.TestCase):
    def test_run_accepts_runtime_path_and_saves_output(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "runtime"
            root.mkdir()
            config = load(Path(__file__).resolve().parents[1] / "configs/scene_defaults.json")
            config["width"], config["height"] = 640, 360
            calibration = cameras(config)
            entries = {}
            for camera, values in calibration.items():
                frame = root / "frames" / camera / "0.png"
                frame.parent.mkdir(parents=True)
                Image.new("RGB", (640, 360)).save(frame)
                entries[camera] = {
                    "calibration": {
                        "size": [640, 360], "intrinsics": values["intrinsics"],
                        "distortion": [0.0] * 5, "center": values["center"],
                        "forward": values["forward"], "right": values["right"], "up": values["up"],
                    },
                    "frames": [str(frame.relative_to(root))],
                    "sha256": [hashlib.sha256(frame.read_bytes()).hexdigest()],
                }
            (root / "runtime.json").write_text(json.dumps({
                "schema_version": 1, "run_id": "cli-path", "source": "synthetic", "fps": 8,
                "timestamps_s": [0.0], "cameras": entries,
            }), encoding="utf-8")
            output = Path(temporary) / "result.json"
            result = run(root, "unused-weights.onnx", output, detector=EmptyDetector())
            self.assertEqual(len(result), 1)
            self.assertTrue(output.is_file())


if __name__ == "__main__":
    unittest.main()
