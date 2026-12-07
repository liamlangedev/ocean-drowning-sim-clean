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
        engine.step(self.bundle(0))
        result = engine.step(self.bundle(1)).as_dict()
        self.assertEqual(len(result["world"]), 1)
        person = result["world"][0]
        self.assertIsInstance(person["world_id"], int)
        self.assertEqual(person["position"]["method"], "triangulated")
        self.assertEqual(set(person["position"]["views"]), {"C-L", "C-M", "C-R"})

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
