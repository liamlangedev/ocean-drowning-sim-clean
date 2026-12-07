"""Export a self-contained inference package without simulator labels."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from ocean_sim.episode import check_episode, frame_path
from .contracts import validate_manifest


def _hash(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def export_runtime(episode: str | Path, destination: str | Path) -> dict:
    """Copy only camera frames and calibration into a new runtime package."""
    episode, destination = Path(episode).resolve(), Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(destination)
    meta = check_episode(episode, decode=True)
    if meta.get("media_profile") != "water-frames":
        raise ValueError("runtime export requires a water-frames episode")
    cfg = meta["config"]
    timestamps = [index / cfg["fps"] for index in range(cfg["frames"])]
    manifest = {
        "schema_version": 1,
        "run_id": episode.name,
        "source": "synthetic",
        "fps": cfg["fps"],
        "timestamps_s": timestamps,
        "cameras": {},
    }
    cameras_used = list(meta["cameras"])
    for camera in cameras_used:
        calibration = meta["cameras"][camera]
        manifest["cameras"][camera] = {
            "calibration": {
                "size": list(calibration["size"]),
                "intrinsics": calibration["intrinsics"],
                "distortion": calibration["distortion"],
                "center": calibration["center"],
                "forward": calibration["forward"],
                "right": calibration["right"],
                "up": calibration["up"],
            },
            "frames": [frame_path(camera, index) for index in range(cfg["frames"])],
            "sha256": list(meta["images"][camera]["sha256"]),
        }
    validate_manifest(manifest)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".runtime-export-", dir=destination.parent) as temp:
        staging = Path(temp) / destination.name
        for camera in cameras_used:
            for index in range(cfg["frames"]):
                relative = frame_path(camera, index)
                source = episode / relative
                target = staging / relative
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)
                if _hash(target) != manifest["cameras"][camera]["sha256"][index]:
                    raise ValueError(f"copied frame hash mismatch: {relative}")
        (staging / "runtime.json").write_text(
            json.dumps(manifest, indent=2, ensure_ascii=False, allow_nan=False) + "\n",
            encoding="utf-8",
        )
        validate_manifest(manifest, root=staging, decode=True)
        staging.rename(destination)
    return manifest
