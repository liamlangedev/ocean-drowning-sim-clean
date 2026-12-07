import unittest
from PIL import Image

from ocean_sim.runtime.tm_worker import TeachableMachineWorker
from ocean_sim.runtime.windows import TrackWindowBuffer


class FakeBackend:
    def __init__(self):
        self.calls = []

    def predict(self, image):
        self.calls.append(image.size)
        return [
            {"className": "active_drowning", "probability": 0.7},
            {"className": "swimming", "probability": 0.1},
            {"className": "treading_safe", "probability": 0.1},
            {"className": "passive_drowning", "probability": 0.1},
        ]


class TeachableMachineWorkerTests(unittest.TestCase):
    def test_scores_only_observed_consecutive_track_window(self):
        backend = FakeBackend()
        worker = TeachableMachineWorker(backend, labels=["swimming", "treading_safe", "active_drowning", "passive_drowning"])
        buffer = TrackWindowBuffer(window_size=2)
        image = Image.new("RGB", (20, 20))
        self.assertIsNone(worker.push(buffer=buffer, camera="C-M", track_id=3, frame=0,
                                      timestamp_s=0.0, image=image, box=[5, 5, 10, 14], image_size=[20, 20]))
        result = worker.push(buffer=buffer, camera="C-M", track_id=3, frame=1,
                             timestamp_s=0.125, image=image, box=[5, 5, 10, 14], image_size=[20, 20])
        self.assertEqual(result["type"], "model_observation")
        self.assertEqual(result["label"], "active_drowning")
        self.assertEqual(result["camera"], "C-M")
        self.assertEqual(result["track_id"], 3)
        self.assertEqual(len(backend.calls), 2)

    def test_gap_does_not_make_a_window(self):
        worker = TeachableMachineWorker(FakeBackend(), labels=["swimming", "treading_safe", "active_drowning", "passive_drowning"])
        buffer = TrackWindowBuffer(window_size=2)
        image = Image.new("RGB", (20, 20))
        kwargs = dict(buffer=buffer, camera="C-L", track_id=1, timestamp_s=0.0, image=image,
                      box=[1, 1, 5, 8], image_size=[20, 20])
        self.assertIsNone(worker.push(frame=0, **kwargs))
        self.assertIsNone(worker.push(frame=2, **kwargs))


if __name__ == "__main__":
    unittest.main()
