"""End-to-end runtime orchestration: detection, tracking, scoring and events."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator, Protocol

from .engine import Engine, FrameResult
from .events import EventEngine
from .source import FrameSource
from .storage import RunStore
from .tm_worker import TeachableMachineWorker
from .windows import TrackWindowBuffer


class FrameSourceLike(Protocol):
    manifest: dict

    def __iter__(self) -> Iterator[Any]: ...
    def read(self, index: int) -> Any: ...


class EngineLike(Protocol):
    def step(self, bundle: Any) -> FrameResult: ...


@dataclass(frozen=True)
class AssistRun:
    frames: list[FrameResult]
    events: list[dict]


def run_assist(source: FrameSourceLike, engine: EngineLike, *, worker: TeachableMachineWorker | None = None,
               window_buffer: TrackWindowBuffer | None = None, event_engine: EventEngine | None = None,
               store: RunStore | None = None) -> AssistRun:
    """Run only on runtime media and persist observations if a store is supplied."""
    buffer = window_buffer or TrackWindowBuffer()
    events_engine = event_engine or EventEngine(fps=source.manifest["fps"])
    frames: list[FrameResult] = []
    events: list[dict[str, Any]] = []
    for bundle in source:
        result = engine.step(bundle)
        frames.append(result)
        frame_events = events_engine.step(result.timestamp_s, tracks={
            camera: [{"id": track.track_id, "state": track.state, "last_seen": track.last_seen,
                      "frames_lost": track.frames_lost} for track in tracks]
            for camera, tracks in result.tracks.items()
        })
        if worker is not None:
            for camera, tracks in result.tracks.items():
                for track in tracks:
                    if track.state != "confirmed" or track.frames_lost != 0:
                        continue
                    image = bundle.images[camera]
                    observation = worker.push(buffer=buffer, camera=camera, track_id=track.track_id,
                                              frame=result.index, timestamp_s=result.timestamp_s, image=image,
                                              box=track.box_xyxy_px, image_size=[image.width, image.height])
                    if observation is not None:
                        frame_events.append(observation)
        for event in frame_events:
            event.setdefault("run_id", source.manifest["run_id"])
            identity = json.dumps({key: value for key, value in event.items() if key != "event_id"},
                                  sort_keys=True, separators=(",", ":"), ensure_ascii=False)
            event.setdefault("event_id", hashlib.sha256(identity.encode("utf-8")).hexdigest()[:24])
        events.extend(frame_events)
        if store is not None:
            store.append("frames.jsonl", {"frame": result.as_dict(), "events": frame_events})
            for event in frame_events:
                store.append("events.jsonl", event)
    return AssistRun(frames, events)
