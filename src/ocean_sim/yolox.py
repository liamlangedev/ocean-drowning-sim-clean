"""Pinned OpenCV-Zoo YOLOX-S COCO person detector adapter."""

from __future__ import annotations

import hashlib
from pathlib import Path

THRESHOLD = 0.10
FRAME_INFERENCE_VERSION = 1
MODEL_SHA = "c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe998063"


class PersonDetector:
    def __init__(self, model: str | Path):
        import cv2
        import numpy as np

        model = Path(model)
        if not model.is_file() or hashlib.sha256(model.read_bytes()).hexdigest() != MODEL_SHA:
            raise ValueError("Unexpected or missing YOLOX weights")
        self.cv2 = cv2
        self.np = np
        self.net = cv2.dnn.readNetFromONNX(str(model))
        grids, strides = [], []
        for stride in (8, 16, 32):
            side = 640 // stride
            yy, xx = np.indices((side, side))
            grids.append(np.stack([xx, yy], axis=-1).reshape(-1, 2))
            strides.extend([stride] * side**2)
        self.grid = np.concatenate(grids)
        self.strides = np.array(strides)[:, None]

    def __call__(self, frame, threshold: float = THRESHOLD):
        cv2, np = self.cv2, self.np
        if hasattr(frame, "convert") and hasattr(frame, "size"):
            frame = cv2.cvtColor(np.asarray(frame.convert("RGB")), cv2.COLOR_RGB2BGR)
        if not hasattr(frame, "shape") or len(frame.shape) != 3 or frame.shape[2] != 3:
            raise ValueError("YOLOX expects an RGB PIL image or 3-channel BGR array")
        h, w = frame.shape[:2]
        ratio = min(640 / w, 640 / h)
        rw, rh = int(w * ratio), int(h * ratio)
        image = np.full((640, 640, 3), 114, np.uint8)
        image[:rh, :rw] = cv2.resize(frame, (rw, rh))
        self.net.setInput(cv2.dnn.blobFromImage(image, swapRB=True))
        pred = self.net.forward()[0]
        score = pred[:, 4] * pred[:, 5]
        keep = score >= threshold
        if not np.any(keep):
            return []
        centers = (pred[keep, :2] + self.grid[keep]) * self.strides[keep] / ratio
        sizes = np.exp(pred[keep, 2:4]) * self.strides[keep] / ratio
        corners = centers - sizes / 2
        scores = score[keep].tolist()
        indices = cv2.dnn.NMSBoxes(np.column_stack([corners, sizes]).tolist(), scores, threshold, 0.45)
        detections = []
        for index in np.asarray(indices, dtype=int).ravel():
            box = np.clip([*corners[index], *(corners[index] + sizes[index])], 0, [w, h, w, h]).round(2).tolist()
            if box[2] > box[0] and box[3] > box[1]:
                detections.append([*box, round(scores[index], 4)])
        return detections


class TiledPersonDetector:
    """Opt-in overlapping image crops for small people, with frame-local NMS."""

    def __init__(self, detector, *, size: int):
        if type(size) is not int or not 256 <= size <= 640:
            raise ValueError('YOLOX tile size must be an integer in [256, 640]')
        self.detector = detector
        self.size = size

    def __call__(self, frame, threshold: float = THRESHOLD) -> list[list[float]]:
        from PIL.Image import Image

        from .detect import nms, tiles

        if not isinstance(frame, Image):
            raise TypeError('YOLOX tiling expects a PIL image')
        w, h = frame.size
        if w <= self.size and h <= self.size:
            return self.detector(frame, threshold)
        # Bound the input before allocating a grid proportional to image size.
        if max(w, h) > 16 * self.size:
            raise ValueError('YOLOX tile budget exceeded')
        offsets = tiles(w, h, self.size, .25)
        if len(offsets) > 16:
            raise ValueError('YOLOX tile budget exceeded')
        found = []
        for x, y in offsets:
            tile = frame.crop((x, y, min(x + self.size, w), min(y + self.size, h)))
            found.extend([x0 + x, y0 + y, x1 + x, y1 + y, score]
                         for x0, y0, x1, y1, score in self.detector(tile, threshold))
        return nms(found, .45)
