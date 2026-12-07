import unittest
from pathlib import Path

from PIL import Image

from ocean_sim.config import load
from ocean_sim.physics import cameras, project
from ocean_sim.runtime.engine import Engine
from ocean_sim.runtime.source import FrameBundle


class Detector:
    def __init__(self, calibration, point=(0.0, 0.0, 0.0)):
        self.boxes = {}
        for camera, cam in calibration.items():
            uv = project(cam, point)
            if uv is None:
                raise AssertionError("test point must be visible")
            u, v = uv
            self.boxes[camera] = [u - 5, v - 12, u + 5, v + 12, 0.9]
        self.calls = 0

    def __call__(self, image, threshold):
        camera = ("C-L", "C-M", "C-R")[self.calls % 3]
        self.calls += 1
        return [self.boxes[camera]]


class Empty:
    def __call__(self, image, threshold):
        return []


class MultiviewEngineTests(unittest.TestCase):
    def setUp(self):
        cfg = load(Path(__file__).resolve().parents[1] / "configs/scene_defaults.json")
        cfg["width"], cfg["height"] = 640, 360
        self.calibration = cameras(cfg)
        self.images = {camera: Image.new("RGB", (640, 360)) for camera in self.calibration}

    def bundle(self, frame):
        return FrameBundle(frame, frame / 8, self.images, self.calibration)

    def test_engine_returns_world_identity_and_position_from_observed_tracks(self):
        engine = Engine(Detector(self.calibration), tracker_options={"min_hits": 1})
        self.assertEqual(engine.step(self.bundle(0)).world, [])
        result = engine.step(self.bundle(1)).as_dict()
        self.assertEqual(len(result["world"]), 1)
        person = result["world"][0]
        self.assertIsInstance(person["world_id"], int)
        self.assertEqual(person["position"]["method"], "triangulated")
        self.assertEqual(set(person["position"]["views"]), {"C-L", "C-M", "C-R"})

    def test_runtime_source_and_engine_never_open_truth_sidecars(self):
        import builtins
        import json
        import tempfile
        from unittest.mock import patch
        from ocean_sim.runtime.source import FrameSource

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            cfg = load(Path(__file__).resolve().parents[1] / "configs/scene_defaults.json")
            cfg["width"], cfg["height"] = 640, 360
            calibration = cameras(cfg)
            cameras_json = {}
            for camera in calibration:
                frame_path = root / "frames" / camera / "000000.png"
                frame_path.parent.mkdir(parents=True)
                Image.new("RGB", (640, 360)).save(frame_path)
                import hashlib
                cameras_json[camera] = {"calibration": {
                    "size": [640, 360], "intrinsics": calibration[camera]["intrinsics"],
                    "distortion": [0.0] * 5, "center": calibration[camera]["center"],
                    "forward": calibration[camera]["forward"], "right": calibration[camera]["right"],
                    "up": calibration[camera]["up"]}, "frames": [str(frame_path.relative_to(root))],
                    "sha256": [hashlib.sha256(frame_path.read_bytes()).hexdigest()]}
            manifest = {"schema_version": 1, "run_id": "isolation", "source": "synthetic", "fps": 8,
                        "timestamps_s": [0.0], "cameras": cameras_json}
            (root / "runtime.json").write_text(json.dumps(manifest), encoding="utf-8")
            (root / "labels.jsonl").write_text('{"actor_id":"forbidden"}\n', encoding="utf-8")
            real_open = builtins.open
            def guarded_open(file, *args, **kwargs):
                if Path(file).name in {"labels.jsonl", "episode.json", "manifest.json"}:
                    raise AssertionError(f"runtime accessed forbidden truth sidecar: {file}")
                return real_open(file, *args, **kwargs)
            with patch("builtins.open", side_effect=guarded_open):
                source = FrameSource(root)
                result = Engine(Empty(), world_tracker=None).run(source)
            self.assertEqual(len(result), 1)

    def test_engine_does_not_use_lost_tracks_as_fresh_measurements(self):
        engine = Engine(Detector(self.calibration), tracker_options={"min_hits": 1, "max_lost": 4})
        engine.step(self.bundle(0))
        engine.step(self.bundle(1))
        engine.detector = Empty()
        result = engine.step(self.bundle(2)).as_dict()
        self.assertEqual(result["world"], [])
        self.assertEqual(result["tracks"]["C-L"][0]["state"], "lost")


if __name__ == "__main__":
    unittest.main()
