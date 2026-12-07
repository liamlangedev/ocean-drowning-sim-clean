"""Observed track crops for temporal models; no simulator truth inputs."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import math
from PIL import Image


@dataclass(frozen=True)
class TrackWindow:
    camera: str
    track_id: int
    start_s: float
    end_s: float
    frames: tuple[Image.Image, ...]
    source_indices: tuple[int, ...]


class TrackWindowBuffer:
    def __init__(self, window_size: int = 16, padding: float = 2.3):
        if type(window_size) is not int or window_size < 1 or not math.isfinite(padding) or padding < 1:
            raise ValueError("window_size must be positive and padding >= 1")
        self.window_size, self.padding = window_size, padding
        self._windows = {}

    def push(self, *, camera: str, track_id: int, frame: int, timestamp_s: float,
             image: Image.Image, box: list[float], image_size: list[int]) -> TrackWindow | None:
        if camera not in ("C-L", "C-M", "C-R") or type(track_id) is not int:
            raise ValueError("invalid camera or track id")
        if type(frame) is not int or frame < 0 or not math.isfinite(timestamp_s) or timestamp_s < 0:
            raise ValueError("invalid frame or timestamp")
        if len(image_size) != 2 or image.size != tuple(image_size):
            raise ValueError("image size does not match declared coordinates")
        if len(box) != 4 or not all(math.isfinite(float(v)) for v in box):
            raise ValueError("box must contain four finite coordinates")
        x0, y0, x1, y1 = map(float, box)
        if x1 <= x0 or y1 <= y0:
            raise ValueError("box has no area")
        width, height = x1 - x0, y1 - y0
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        crop_box = (max(0, int(cx - width * self.padding / 2)),
                    max(0, int(cy - height * self.padding / 2)),
                    min(image.width, math.ceil(cx + width * self.padding / 2)),
                    min(image.height, math.ceil(cy + height * self.padding / 2)))
        crop = image.convert("RGB").crop(crop_box)
        if crop.width == 0 or crop.height == 0:
            return None
        key = (camera, track_id)
        queue = self._windows.setdefault(key, deque(maxlen=self.window_size))
        if queue and (frame != queue[-1][0] + 1 or timestamp_s <= queue[-1][1]):
            queue.clear()
        queue.append((frame, timestamp_s, crop))
        if len(queue) != self.window_size:
            return None
        rows = tuple(queue)
        return TrackWindow(camera, track_id, rows[0][1], rows[-1][1],
                           tuple(row[2].copy() for row in rows), tuple(row[0] for row in rows))

    def clear_track(self, camera: str, track_id: int) -> None:
        self._windows.pop((camera, track_id), None)
