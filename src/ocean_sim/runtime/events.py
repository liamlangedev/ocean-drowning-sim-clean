"""Explainable runtime events and technical failure separation."""

from __future__ import annotations


class EventEngine:
    def __init__(self, *, missing_seconds: float = 3.0, fps: float = 8.0):
        if missing_seconds <= 0 or fps <= 0:
            raise ValueError("missing_seconds and fps must be positive")
        self.missing_seconds = missing_seconds
        self.fps = fps
        self._seen: dict[tuple[str, int], float] = {}
        self._open_loss: dict[tuple[str, int], dict] = {}

    def step(self, timestamp_s: float, *, tracks: dict[str, list[dict]], technical_errors: list[dict] | None = None,
             model_observations: list[dict] | None = None) -> list[dict]:
        events = []
        for error in technical_errors or []:
            events.append({"type": error.get("type", "camera_error"), "timestamp_s": timestamp_s,
                           "camera": error.get("camera"), "reason": error.get("reason", "unknown")})
        current = set()
        for camera, rows in tracks.items():
            for row in rows:
                track_id = row.get("id")
                if type(track_id) is not int:
                    continue
                key = (camera, track_id)
                if row.get("state") == "confirmed" and row.get("frames_lost", 0) == 0:
                    current.add(key)
                    previous = self._seen.get(key)
                    self._seen[key] = timestamp_s
                    if key in self._open_loss:
                        opened = self._open_loss.pop(key)
                        events.append({"type": "track_reappeared", "timestamp_s": timestamp_s,
                                       "camera": camera, "track_id": track_id,
                                       "closes_event_type": "track_lost", "started_s": opened["timestamp_s"]})
                elif row.get("state") == "lost":
                    last = self._seen.get(key)
                    if last is not None and timestamp_s - last >= self.missing_seconds and key not in self._open_loss:
                        event = {"type": "track_lost", "timestamp_s": timestamp_s, "camera": camera,
                                 "track_id": track_id, "last_seen_s": last,
                                 "duration_s": round(timestamp_s - last, 3),
                                 "reason": "confirmed_track_missing"}
                        self._open_loss[key] = event
                        events.append(event)
        for observation in model_observations or []:
            events.append({"type": "model_observation", "timestamp_s": timestamp_s,
                           "world_id": observation.get("world_id"), "label": observation.get("label"),
                           "score": observation.get("score"),
                           "scope": observation.get("scope", "synthetic_scenario_classification"),
                           "backend": observation.get("backend")})
        return events
