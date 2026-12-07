"""Bounded Teachable Machine scoring for observed track windows."""

from __future__ import annotations

from typing import Any, Protocol

from .classifiers import average_image_scores
from .windows import TrackWindow, TrackWindowBuffer


class ImageBackend(Protocol):
    def predict(self, image: Any) -> list[dict[str, Any]]: ...


class TeachableMachineWorker:
    """Score only pixels in a confirmed, consecutive observed track window.

    The backend is intentionally injected: a browser-exported TensorFlow.js model
    can implement ``predict`` without making the runtime depend on a JS engine.
    The result is a model observation, never a diagnosis or an alarm decision.
    """

    def __init__(self, backend: ImageBackend, *, labels: list[str], backend_id: str = "teachable_machine"):
        if not labels or len(set(labels)) != len(labels):
            raise ValueError("labels must be non-empty and unique")
        if not isinstance(backend_id, str) or not backend_id.strip():
            raise ValueError("backend_id must be non-empty")
        self.backend = backend
        self.labels = list(labels)
        self.backend_id = backend_id

    def score_window(self, window: TrackWindow) -> dict[str, Any]:
        predictions = [self.backend.predict(image) for image in window.frames]
        probabilities = average_image_scores(predictions, self.labels)
        best_index = max(range(len(probabilities)), key=probabilities.__getitem__)
        return {
            "type": "model_observation",
            "camera": window.camera,
            "track_id": window.track_id,
            "start_s": window.start_s,
            "end_s": window.end_s,
            "frame_indices": list(window.source_indices),
            "label": self.labels[best_index],
            "score": probabilities[best_index],
            "probabilities": dict(zip(self.labels, probabilities, strict=True)),
            "scope": "synthetic_scenario_classification",
            "backend": self.backend_id,
            "evidence": {
                "kind": "observed_track_crops",
                "frames": len(window.frames),
                "temporal_semantics": "image_scores_averaged_over_window",
            },
        }

    def push(self, *, buffer: TrackWindowBuffer, camera: str, track_id: int, frame: int,
             timestamp_s: float, image: Any, box: list[float], image_size: list[int]) -> dict[str, Any] | None:
        window = buffer.push(camera=camera, track_id=track_id, frame=frame, timestamp_s=timestamp_s,
                             image=image, box=box, image_size=image_size)
        return None if window is None else self.score_window(window)
