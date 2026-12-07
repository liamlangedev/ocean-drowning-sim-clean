import unittest

from ocean_sim.runtime.events import EventEngine


class EventEngineTests(unittest.TestCase):
    def test_camera_failure_is_not_a_person_loss(self):
        engine = EventEngine(missing_seconds=1.0, fps=8)
        events = engine.step(0.0, tracks={}, technical_errors=[{"camera": "C-L", "reason": "decoder"}])
        self.assertEqual([event["type"] for event in events], ["camera_error"])
        self.assertNotIn("track_lost", [event["type"] for event in events])

    def test_confirmed_track_loss_has_duration_and_last_seen(self):
        engine = EventEngine(missing_seconds=1.0, fps=8)
        engine.step(0.0, tracks={"C-L": [{"id": 4, "state": "confirmed", "last_seen": 0, "frames_lost": 0}]})
        events = engine.step(1.2, tracks={"C-L": [{"id": 4, "state": "lost", "last_seen": 0, "frames_lost": 10}]})
        self.assertEqual(events[0]["type"], "track_lost")
        self.assertEqual(events[0]["track_id"], 4)
        self.assertAlmostEqual(events[0]["duration_s"], 1.2)

    def test_return_closes_open_loss_without_new_alarm(self):
        engine = EventEngine(missing_seconds=1.0, fps=8)
        engine.step(0.0, tracks={"C-L": [{"id": 4, "state": "confirmed", "last_seen": 0, "frames_lost": 0}]})
        engine.step(1.2, tracks={"C-L": [{"id": 4, "state": "lost", "last_seen": 0, "frames_lost": 10}]})
        events = engine.step(1.4, tracks={"C-L": [{"id": 4, "state": "confirmed", "last_seen": 11, "frames_lost": 0}]})
        self.assertEqual(events[0]["type"], "track_reappeared")
        self.assertEqual(events[0]["closes_event_type"], "track_lost")

    def test_model_observation_is_not_drowning_diagnosis(self):
        engine = EventEngine()
        events = engine.step(0.0, tracks={}, model_observations=[{"world_id": 2, "label": "active_drowning", "score": .8}])
        self.assertEqual(events[0]["type"], "model_observation")
        self.assertEqual(events[0]["scope"], "synthetic_scenario_classification")
        self.assertNotIn("diagnosis", events[0])


if __name__ == "__main__":
    unittest.main()
