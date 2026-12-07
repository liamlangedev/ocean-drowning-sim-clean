"""Attributable run and operator-decision persistence."""

from __future__ import annotations

from datetime import datetime, timezone
import json
from pathlib import Path
import re

from ocean_sim.config import digest, dump

_SHA = re.compile(r"^[0-9a-f]{64}$")


def fingerprint(*, manifest_hash: str, settings: dict, code_revision: str,
                detector_hash: str, model_hash: str | None) -> str:
    for value in (manifest_hash, detector_hash):
        if not isinstance(value, str) or not _SHA.fullmatch(value):
            raise ValueError("expected lowercase SHA-256")
    if model_hash is not None and (not isinstance(model_hash, str) or not _SHA.fullmatch(model_hash)):
        raise ValueError("expected model SHA-256 or None")
    if not isinstance(code_revision, str) or not code_revision:
        raise ValueError("missing code revision")
    return digest({"schema_version": 1, "manifest_sha256": manifest_hash, "settings": settings,
                   "code_revision": code_revision, "detector_sha256": detector_hash, "model_sha256": model_hash})


class RunStore:
    def __init__(self, root: str | Path):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def write_run(self, value: dict) -> None:
        if not isinstance(value, dict) or not isinstance(value.get("run_id"), str):
            raise ValueError("run requires run_id")
        dump(self.root / "run.json", value)

    def append(self, filename: str, value: dict) -> dict:
        if filename not in {"frames.jsonl", "events.jsonl", "decisions.jsonl"}:
            raise ValueError("unsupported record file")
        if not isinstance(value, dict):
            raise ValueError("record must be an object")
        target = self.root / filename
        with target.open("a", encoding="utf-8") as stream:
            stream.write(json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True) + "\n")
        return value

    def record_decision(self, event_id: str, action: str, comment: str = "") -> dict:
        if not isinstance(event_id, str) or not event_id or action not in {"seen", "deployed", "dismissed"}:
            raise ValueError("invalid decision")
        if not isinstance(comment, str) or len(comment) > 1000:
            raise ValueError("invalid decision comment")
        run = json.loads((self.root / "run.json").read_text(encoding="utf-8"))
        if not isinstance(run, dict) or not isinstance(run.get("run_id"), str) or not run["run_id"]:
            raise ValueError("missing run_id for decision")
        return self.append("decisions.jsonl", {
            "run_id": run["run_id"],
            "event_id": event_id,
            "action": action,
            "comment": comment,
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        })
