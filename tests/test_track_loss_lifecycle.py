import unittest
from ocean_sim.runtime.events import EventEngine
from ocean_sim.track import Tracker

class TrackLossLifecycleTests(unittest.TestCase):
    def test_camera_failure_suppresses_existing_lost_row(self):
        engine = EventEngine(missing_seconds=1.0, fps=2)
        engine.step(0.0, tracks={"C-M": [{"id": 1, "state": "confirmed"}]})
        events = engine.step(1.2, tracks={"C-M": [{"id": 1, "state": "lost"}]},
                             technical_errors=[{"camera": "C-M", "reason": "decode"}])
        self.assertEqual([event["type"] for event in events], ["camera_error"])

    def test_loss_event_survives_tracker_expiring_track(self):
        tracker = Tracker(min_hits=1, max_lost=2)
        engine = EventEngine(missing_seconds=1.0, fps=2)
        tracker.step(0, [[10, 10, 20, 20, .9]])
        first = tracker.step(1, [[10, 10, 20, 20, .9]])
        engine.step(0.5, tracks={"C-M": first})
        emitted = []
        for frame in range(2, 5):
            tracks = tracker.step(frame, [])
            emitted.extend(engine.step(frame / 2, tracks={"C-M": tracks}))
        loss, = [event for event in emitted if event["type"] == "track_lost"]
        self.assertEqual(loss["track_id"], 1)
        self.assertEqual(loss["last_seen_s"], 0.5)

if __name__ == "__main__":
    unittest.main()
