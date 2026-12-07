import json
from http.client import HTTPConnection
from pathlib import Path
import tempfile
from threading import Thread
import unittest

from ocean_sim.runtime.assist_web.server import serve
from ocean_sim.runtime.storage import RunStore


class AssistServerTests(unittest.TestCase):
    def test_events_can_be_reviewed_and_decision_persisted(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            store = RunStore(root)
            store.write_run({"run_id": "r-1", "status": "complete", "source": "synthetic"})
            store.append("events.jsonl", {"type": "model_observation", "event_id": "evt-1", "timestamp_s": 1.0,
                                           "camera": "C-M", "track_id": 4, "label": "active_drowning", "score": .8,
                                           "scope": "synthetic_scenario_classification"})
            with serve(root, 0) as server:
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                origin = f"http://127.0.0.1:{server.server_port}"
                try:
                    conn.request("GET", "/api/events")
                    response = conn.getresponse()
                    events = json.loads(response.read())
                    self.assertEqual(response.status, 200)
                    self.assertEqual(events["events"][0]["event_id"], "evt-1")
                    body = json.dumps({"event_id": "evt-1", "action": "seen", "comment": "checked"})
                    conn.request("POST", "/api/decisions", body, {"Origin": origin, "Content-Type": "application/json"})
                    response = conn.getresponse()
                    self.assertEqual(response.status, 201)
                    response.read()
                    conn.request("GET", "/api/decisions")
                    response = conn.getresponse()
                    decision = json.loads(response.read())["decisions"][0]
                    self.assertEqual(decision["action"], "seen")
                    self.assertEqual(decision["run_id"], "r-1")
                    self.assertEqual(decision["event_id"], "evt-1")
                finally:
                    conn.close()
                    server.shutdown()
                    worker.join()

    def test_cross_origin_decision_is_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            RunStore(tmp).write_run({"run_id": "r-1"})
            with serve(Path(tmp), 0) as server:
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    conn.request("POST", "/api/decisions", "{}", {"Origin": "http://attacker.invalid", "Content-Type": "application/json"})
                    response = conn.getresponse()
                    self.assertEqual(response.status, 403)
                    response.read()
                finally:
                    conn.close()
                    server.shutdown()
                    worker.join()


if __name__ == "__main__":
    unittest.main()
