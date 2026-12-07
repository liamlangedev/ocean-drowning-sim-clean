"""Validated input contract for inference media packages.

The runtime contract deliberately excludes simulator truth. Ground truth is read by
an evaluator after inference, never by FrameSource or Engine.
"""

from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path
from typing import Any

from ocean_sim.config import CAMERAS

_ALLOWED_TOP = {"schema_version", "run_id", "source", "fps", "timestamps_s", "cameras"}
_ALLOWED_SOURCES = {"synthetic", "video", "camera"}
_ALLOWED_CALIBRATION = {
    "size", "intrinsics", "distortion", "center", "forward", "right", "up"
}
_FORBIDDEN = {
    "actors", "labels", "truth", "world_xyz_gt", "actor_id", "ground_truth",
}


def _error(path: str, message: str) -> ValueError:
    return ValueError(f"{path}: {message}")


def _finite_number(value: Any, path: str) -> float:
    if type(value) not in (int, float) or not math.isfinite(value):
        raise _error(path, "finite number required")
    return float(value)


def _vector(value: Any, length: int, path: str) -> None:
    if not isinstance(value, list) or len(value) != length:
        raise _error(path, f"list of {length} numbers required")
    for index, item in enumerate(value):
        _finite_number(item, f"{path}[{index}]")


def _matrix(value: Any, rows: int, cols: int, path: str) -> None:
    if not isinstance(value, list) or len(value) != rows:
        raise _error(path, f"{rows}x{cols} matrix required")
    for index, row in enumerate(value):
        _vector(row, cols, f"{path}[{index}]")


def _basis(calibration: dict, path: str) -> None:
    vectors = [calibration[name] for name in ("forward", "right", "up")]
    norms = [math.sqrt(sum(value * value for value in vector)) for vector in vectors]
    if any(norm < 1e-6 for norm in norms):
        raise _error(path, "camera basis vectors must be non-zero")
    normalized = [[value / norm for value in vector] for vector, norm in zip(vectors, norms, strict=True)]
    for index in range(3):
        for other in range(index + 1, 3):
            if abs(sum(a * b for a, b in zip(normalized[index], normalized[other], strict=True))) > 1e-4:
                raise _error(path, "camera basis must be orthogonal")
    handedness = sum(normalized[0][axis] * (normalized[1][(axis + 1) % 3] * normalized[2][(axis + 2) % 3]
                                              - normalized[1][(axis + 2) % 3] * normalized[2][(axis + 1) % 3])
                      for axis in range(3))
    determinant = handedness
    # Runtime camera axes follow the project convention: right × up = -forward.
    if abs(determinant + 1.0) > 1e-4:
        raise _error(path, "camera basis must be orthonormal and right-handed in project convention")


def _sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _relative_file(root: Path, relative: Any, path: str) -> Path:
    if not isinstance(relative, str) or not relative or Path(relative).is_absolute():
        raise _error(path, "relative file path required")
    candidate = (root / relative).resolve()
    if not candidate.is_relative_to(root.resolve()):
        raise _error(path, "path escapes runtime root")
    if not candidate.is_file() or candidate.stat().st_size == 0:
        raise _error(path, "file is missing or empty")
    return candidate


def validate_manifest(data: Any, *, root: str | Path | None = None, decode: bool = True) -> dict:
    """Validate and return a runtime manifest without reading simulator truth."""
    if not isinstance(data, dict):
        raise _error("manifest", "object required")
    unknown = set(data) - _ALLOWED_TOP
    forbidden = set(data) & _FORBIDDEN
    if unknown:
        raise _error("manifest", f"unknown keys: {sorted(unknown)}")
    if forbidden:
        raise _error("manifest", f"ground-truth key forbidden: {sorted(forbidden)}")
    if set(data) != _ALLOWED_TOP:
        raise _error("manifest", f"required keys: {sorted(_ALLOWED_TOP)}")
    if data["schema_version"] != 1:
        raise _error("schema_version", "must be 1")
    if not isinstance(data["run_id"], str) or not data["run_id"].strip():
        raise _error("run_id", "non-empty string required")
    if data["source"] not in _ALLOWED_SOURCES:
        raise _error("source", f"must be one of {sorted(_ALLOWED_SOURCES)}")
    fps = _finite_number(data["fps"], "fps")
    if fps <= 0:
        raise _error("fps", "must be positive")
    times = data["timestamps_s"]
    if not isinstance(times, list) or not times:
        raise _error("timestamps_s", "non-empty list required")
    previous = None
    for index, timestamp in enumerate(times):
        current = _finite_number(timestamp, f"timestamps_s[{index}]")
        if current < 0 or (previous is not None and current <= previous):
            raise _error("timestamps_s", "must be non-negative and strictly increasing")
        previous = current
    cameras = data["cameras"]
    if (not isinstance(cameras, dict) or not cameras
            or not set(cameras) <= set(CAMERAS) or list(cameras) != [c for c in CAMERAS if c in cameras]):
        raise _error("cameras", f"non-empty subset of {list(CAMERAS)} in source order required")
    root_path = Path(root).resolve() if root is not None else None
    for camera in cameras:
        entry = cameras[camera]
        if not isinstance(entry, dict) or set(entry) != {"calibration", "frames", "sha256"}:
            raise _error(f"cameras.{camera}", "calibration, frames and sha256 required")
        calibration = entry["calibration"]
        if not isinstance(calibration, dict) or set(calibration) != _ALLOWED_CALIBRATION:
            raise _error(f"cameras.{camera}.calibration", "complete calibration required")
        size = calibration["size"]
        if not isinstance(size, list) or len(size) != 2 or any(type(v) is not int or v <= 0 for v in size):
            raise _error(f"cameras.{camera}.calibration.size", "positive integer width and height required")
        intrinsics = calibration["intrinsics"]
        intrinsics_path = f"cameras.{camera}.calibration.intrinsics"
        _matrix(intrinsics, 3, 3, intrinsics_path)
        fx, skew, cx = intrinsics[0]
        lower_skew, fy, cy = intrinsics[1]
        bottom = intrinsics[2]
        if (fx <= 0 or fy <= 0 or abs(skew) > 1e-9 or abs(lower_skew) > 1e-9
                or any(abs(actual - expected) > 1e-9 for actual, expected in zip(bottom, (0.0, 0.0, 1.0), strict=True))):
            raise _error(intrinsics_path, "valid pinhole K requires positive focal lengths and canonical last row")
        if not (0 <= cx < size[0] and 0 <= cy < size[1]):
            raise _error(intrinsics_path, "principal point must lie inside calibrated image")
        distortion = calibration["distortion"]
        _vector(distortion, 5, f"cameras.{camera}.calibration.distortion")
        if any(value != 0.0 for value in distortion):
            raise _error(f"cameras.{camera}.calibration.distortion", "only zero distortion is supported")
        for field in ("center", "forward", "right", "up"):
            _vector(calibration[field], 3, f"cameras.{camera}.calibration.{field}")
        _basis(calibration, f"cameras.{camera}.calibration.basis")
        frames, hashes = entry["frames"], entry["sha256"]
        if not isinstance(frames, list) or len(frames) != len(times):
            raise _error(f"cameras.{camera}.frames", "one frame per timestamp required")
        if not isinstance(hashes, list) or len(hashes) != len(times):
            raise _error(f"cameras.{camera}.sha256", "one hash per timestamp required")
        for index, (relative, expected) in enumerate(zip(frames, hashes, strict=True)):
            if not isinstance(expected, str) or len(expected) != 64 or any(c not in "0123456789abcdef" for c in expected):
                raise _error(f"cameras.{camera}.sha256[{index}]", "lowercase SHA-256 required")
            if root_path is not None:
                actual_path = _relative_file(root_path, relative, f"cameras.{camera}.frames[{index}]")
                if _sha256(actual_path) != expected:
                    raise _error(f"cameras.{camera}.sha256[{index}]", "hash does not match file")
                if decode:
                    try:
                        from PIL import Image
                        with Image.open(actual_path) as image:
                            image.load()
                            if image.size != tuple(size):
                                raise _error(f"cameras.{camera}.frames[{index}]", "image size differs from calibration")
                    except ValueError:
                        raise
                    except Exception as exc:
                        raise _error(f"cameras.{camera}.frames[{index}]", f"image cannot be decoded: {exc}") from exc
    return data


def load_manifest(path: str | Path, *, decode: bool = True) -> dict:
    path = Path(path)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"{path}: cannot read JSON: {exc}") from exc
    return validate_manifest(data, root=path.parent, decode=decode)
