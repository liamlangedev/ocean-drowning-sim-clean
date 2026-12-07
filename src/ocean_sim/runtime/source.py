"""Synchronized image source for the simulator-free runtime."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PIL import Image

from .contracts import load_manifest


class SourceError(RuntimeError):
    """A media source cannot provide the requested synchronized frame."""

    def __init__(self, camera: str, index: int, path: str, message: str):
        super().__init__(f"{camera} frame {index} ({path}): {message}")
        self.camera, self.index, self.path = camera, index, path


@dataclass(frozen=True)
class FrameBundle:
    index: int
    timestamp_s: float
    images: dict[str, Image.Image]
    calibration: dict[str, dict]


class FrameSource:
    def __init__(self, root: str | Path):
        self.root = Path(root).resolve()
        try:
            self.manifest = load_manifest(self.root / "runtime.json")
        except ValueError as exc:
            raise SourceError("manifest", -1, str(self.root / "runtime.json"), str(exc)) from exc
        self._timestamps = self.manifest["timestamps_s"]

    def __len__(self) -> int:
        return len(self._timestamps)

    def read(self, index: int) -> FrameBundle:
        if type(index) is not int or index < 0 or index >= len(self):
            raise StopIteration
        images: dict[str, Image.Image] = {}
        camera = "<unknown>"
        relative = "<unknown>"
        try:
            for camera, entry in self.manifest["cameras"].items():
                relative = entry["frames"][index]
                path = (self.root / relative).resolve()
                with Image.open(path) as image:
                    images[camera] = image.convert("RGB")
        except Exception as exc:
            for image in images.values():
                image.close()
            path = str(self.root / relative)
            raise SourceError(camera, index, path, str(exc)) from exc
        return FrameBundle(index, self._timestamps[index], images, {
            camera: entry["calibration"] for camera, entry in self.manifest["cameras"].items()
        })

    def __iter__(self):
        for index in range(len(self)):
            yield self.read(index)
