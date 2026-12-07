"""Run detector-driven multiview inference from a truth-free runtime package."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from pathlib import Path
from typing import Protocol

from .source import FrameBundle, FrameSource
from ocean_sim.fusion import associate
from ocean_sim.track import Tracker
from .world_tracking import WorldTracker


class Detector(Protocol):
    def __call__(self, frame, threshold: float) -> list[list[float]]: ...


@dataclass(frozen=True)
class CameraTrack:
    camera: str
    track_id: int
    box_xyxy_px: list[float]
    score: float
    state: str
    last_seen: int
    frames_lost: int


@dataclass(frozen=True)
class FrameResult:
    index: int
    timestamp_s: float
    detections: dict[str, list[list[float]]]
    tracks: dict[str, list[CameraTrack]]
    world: list[dict]

    def as_dict(self) -> dict:
        return {
            "index": self.index,
            "timestamp_s": self.timestamp_s,
            "detections": self.detections,
            "tracks": {camera: [asdict(track) for track in tracks] for camera, tracks in self.tracks.items()},
            "world": self.world,
        }


class Engine:
    """Owns one independent tracker per camera and consumes only observed images."""

    def __init__(self, detector: Detector, *, threshold: float = 0.10, tracker_options: dict | None = None,
                 world_tracker: WorldTracker | None = None):
        if not 0 <= threshold <= 1:
            raise ValueError("threshold must be between 0 and 1")
        self.detector = detector
        self.threshold = threshold
        self.trackers: dict[str, Tracker] = {}
        self.tracker_options = dict(tracker_options or {})
        self.world_tracker = world_tracker or WorldTracker()
        self._last_frame: int | None = None
        self._last_timestamp: float | None = None

    def step(self, bundle: FrameBundle) -> FrameResult:
        if type(bundle.index) is not int or bundle.index < 0:
            raise ValueError("frame index must be a non-negative integer")
        if type(bundle.timestamp_s) not in (int, float) or not math.isfinite(bundle.timestamp_s) or bundle.timestamp_s < 0:
            raise ValueError("frame timestamp must be finite and non-negative")
        if ((self._last_frame is not None and bundle.index <= self._last_frame)
                or (self._last_timestamp is not None and bundle.timestamp_s <= self._last_timestamp)):
            raise ValueError("frame indices and timestamps must be strictly increasing")
        self._last_frame, self._last_timestamp = bundle.index, float(bundle.timestamp_s)
        detections, tracks = {}, {}
        camera = "<unknown>"
        try:
            for camera, image in bundle.images.items():
                detector_input = image
                if image.mode != "RGB":
                    detector_input = image.convert("RGB")
                found = self.detector(detector_input, self.threshold)
                clean = []
                for row in found:
                    if len(row) != 5 or any(not isinstance(value, (int, float)) for value in row):
                        raise ValueError(f"{camera}: detector must return [x0,y0,x1,y1,score]")
                    x0, y0, x1, y1, score = map(float, row)
                    if not all(map(math.isfinite, (x0, y0, x1, y1, score))) or not (0 <= score <= 1):
                        raise ValueError(f"{camera}: invalid detector output")
                    if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height):
                        raise ValueError(f"{camera}: detection outside image bounds")
                    clean.append([x0, y0, x1, y1, score])
                tracker = self.trackers.setdefault(camera, Tracker(**self.tracker_options))
                states = tracker.step(bundle.index, clean)
                detections[camera] = clean
                tracks[camera] = [CameraTrack(camera, state["id"], state["box"], state["score"], state["state"],
                                              state["last_seen"], state["frames_lost"]) for state in states]
        except Exception as exc:
            raise RuntimeError(f"inference failed at frame {bundle.index}, camera {camera}: {exc}") from exc
        observations = []
        for camera, camera_tracks in tracks.items():
            for track in camera_tracks:
                if track.state != "confirmed" or track.frames_lost != 0:
                    continue
                x0, y0, x1, y1 = track.box_xyxy_px
                observations.append({
                    "camera": camera,
                    "track_id": track.track_id,
                    "center_px": [(x0 + x1) / 2, (y0 + y1) / 2],
                    "box_xyxy_px": track.box_xyxy_px,
                })
        groups = associate(observations, bundle.calibration)
        world = self.world_tracker.update(bundle.index, groups)
        return FrameResult(bundle.index, bundle.timestamp_s, detections, tracks, world)

    def run(self, source: FrameSource) -> list[FrameResult]:
        return [self.step(bundle) for bundle in source]


def save_results(results: list[FrameResult], output: str | Path) -> None:
    import json
    from ocean_sim.config import dump

    output = Path(output)
    if output.exists():
        raise FileExistsError(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    rows = [result.as_dict() for result in results]
    dump(output, {"schema_version": 1, "status": "complete", "frames": rows})
