import hashlib
import shutil
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from ocean_sim.runtime.source import FrameBundle
from ocean_sim.runtime.engine import Engine


class ScriptedDetector:
    def __init__(self, boxes_by_color=None):
        self.boxes_by_color = boxes_by_color or {}

    def __call__(self, image, threshold):
        return self.boxes_by_color.get(image.getpixel((0, 0)), [])


class RuntimeEngineTests(unittest.TestCase):
    def test_identical_local_ids_in_cameras_remain_camera_scoped(self):
        image = Image.new("RGB", (16, 16), (1, 2, 3))
        detector = ScriptedDetector({(1, 2, 3): [[1, 1, 8, 8, .9]]})
        engine = Engine(detector, tracker_options={"min_hits": 1})
        first = FrameBundle(0, 0.0, {"C-L": image.copy(), "C-R": image.copy()}, {})
        engine.step(first)
        second = FrameBundle(1, 0.125, {"C-L": image.copy(), "C-R": image.copy()}, {})
        result = engine.step(second).as_dict()
        self.assertEqual(result["tracks"]["C-L"][0]["track_id"], 1)
        self.assertEqual(result["tracks"]["C-R"][0]["track_id"], 1)
        self.assertEqual(result["tracks"]["C-L"][0]["camera"], "C-L")
        self.assertEqual(result["tracks"]["C-R"][0]["camera"], "C-R")

    def test_rejects_non_monotonic_frame_indices(self):
        image = Image.new("RGB", (16, 16))
        engine = Engine(ScriptedDetector())
        engine.step(FrameBundle(2, 0.25, {"C-L": image.copy()}, {}))
        with self.assertRaisesRegex(ValueError, "strictly increasing"):
            engine.step(FrameBundle(2, 0.375, {"C-L": image.copy()}, {}))

    def test_detector_failure_is_an_error_not_empty_tracks(self):
        class Broken:
            def __call__(self, image, threshold):
                raise OSError("model unavailable")

        engine = Engine(Broken())
        bundle = FrameBundle(0, 0.0, {"C-L": Image.new("RGB", (16, 16))}, {})
        with self.assertRaisesRegex(RuntimeError, "inference failed"):
            engine.step(bundle)

    def test_rejects_out_of_bounds_detection(self):
        engine = Engine(ScriptedDetector({(0, 0, 0): [[-1, 0, 4, 4, .9]]}))
        bundle = FrameBundle(0, 0.0, {"C-L": Image.new("RGB", (16, 16))}, {})
        with self.assertRaisesRegex(RuntimeError, "outside image bounds"):
            engine.step(bundle)


if __name__ == "__main__":
    unittest.main()
