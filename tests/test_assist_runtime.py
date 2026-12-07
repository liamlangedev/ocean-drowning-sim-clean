import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from ocean_sim.runtime.assist import run_assist
from ocean_sim.runtime.engine import CameraTrack, FrameResult
from ocean_sim.runtime.storage import RunStore
from ocean_sim.runtime.tm_worker import TeachableMachineWorker
from ocean_sim.runtime.windows import TrackWindowBuffer


class Source:
    manifest = {"fps": 8, "run_id": "r-1"}
    images = {"C-M": Image.new("RGB", (20, 20))}

    def __iter__(self):
        return iter([type("Bundle", (), {"index": 0, "timestamp_s": 0.0, "images": self.images})()])


class Engine:
    def step(self, bundle):
        return FrameResult(
            index=bundle.index, timestamp_s=bundle.timestamp_s, detections={"C-M": [[2, 2, 8, 12, .9]]},
            tracks={"C-M": [CameraTrack("C-M", 2, [2, 2, 8, 12], .9, "confirmed", 0, 0)]}, world=[]
        )


class Backend:
    def predict(self, image):
        return [
            {"className": "swimming", "probability": .1},
            {"className": "treading_safe", "probability": .1},
            {"className": "active_drowning", "probability": .7},
            {"className": "passive_drowning", "probability": .1},
        ]


class AssistRunTests(unittest.TestCase):
    def test_runtime_observation_is_persisted_with_frame(self):
        worker = TeachableMachineWorker(Backend(), labels=["swimming", "treading_safe", "active_drowning", "passive_drowning"])
        with tempfile.TemporaryDirectory() as tmp:
            result = run_assist(Source(), Engine(), worker=worker, window_buffer=TrackWindowBuffer(window_size=1),
                                store=RunStore(Path(tmp)))
            self.assertEqual(len(result.frames), 1)
            self.assertEqual(result.events[0]["type"], "model_observation")
            self.assertIn("frame", (Path(tmp) / "frames.jsonl").read_text())
            self.assertIn("model_observation", (Path(tmp) / "events.jsonl").read_text())


if __name__ == "__main__":
    unittest.main()
