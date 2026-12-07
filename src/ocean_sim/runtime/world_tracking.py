"""Conservative temporal world identities over geometric camera groups."""

from __future__ import annotations

import math


class WorldTracker:
    def __init__(self, max_distance_m: float = 1.5, max_lost_frames: int = 16):
        if (type(max_distance_m) not in (int, float) or not math.isfinite(max_distance_m) or max_distance_m <= 0
                or type(max_lost_frames) is not int or max_lost_frames < 0):
            raise ValueError("invalid world tracker settings")
        self.max_distance_m = float(max_distance_m)
        self.max_lost_frames = max_lost_frames
        self._next_id = 1
        self._tracks: dict[int, dict] = {}
        self._last_frame: int | None = None

    def update(self, frame: int, groups: list[dict]) -> list[dict]:
        if type(frame) is not int or frame < 0:
            raise ValueError("frame must be a non-negative integer")
        if self._last_frame is not None and frame <= self._last_frame:
            raise ValueError("world-tracker frame indices must be strictly increasing")
        self._last_frame = frame
        usable = []
        for group in groups:
            position = group.get("position", {})
            if position.get("status") != "ok" or "xyz_m" not in position:
                usable.append({**group, "world_id": None, "identity_status": "unavailable"})
                continue
            point = tuple(map(float, position["xyz_m"]))
            if len(point) != 3 or not all(math.isfinite(value) for value in point):
                usable.append({**group, "world_id": None, "identity_status": "unavailable"})
                continue
            usable.append({**group, "_point": point})
        candidates = []
        for index, group in enumerate(usable):
            if "_point" not in group:
                continue
            for world_id, track in self._tracks.items():
                if frame - track["last_frame"] > self.max_lost_frames:
                    continue
                distance = math.dist(group["_point"], track["point"])
                if distance <= self.max_distance_m:
                    candidates.append((distance, index, world_id))
        # A match must be uniquely best from both sides. Near-ties deliberately
        # produce a fresh identity instead of silently swapping close people.
        by_group: dict[int, list[tuple[float, int]]] = {}
        by_track: dict[int, list[tuple[float, int]]] = {}
        for distance, index, world_id in candidates:
            by_group.setdefault(index, []).append((distance, world_id))
            by_track.setdefault(world_id, []).append((distance, index))
        def unique_best(rows):
            rows = sorted(rows)
            return rows[0] if len(rows) == 1 or rows[1][0] - rows[0][0] > 0.05 else None
        for index, matches in by_group.items():
            best = unique_best(matches)
            if best is None:
                continue
            distance, world_id = best
            reciprocal = unique_best(by_track[world_id])
            if reciprocal is None or reciprocal[1] != index:
                continue
            group = usable[index]
            group["world_id"] = world_id
            group["identity_status"] = "reidentified" if frame - self._tracks[world_id]["last_frame"] > 1 else "observed"
            self._tracks[world_id] = {"point": group["_point"], "last_frame": frame}
        for index, group in enumerate(usable):
            if "_point" not in group or "world_id" in group:
                continue
            world_id = self._next_id
            self._next_id += 1
            group["world_id"] = world_id
            group["identity_status"] = "new"
            self._tracks[world_id] = {"point": group["_point"], "last_frame": frame}
        result = []
        for group in usable:
            clean = {key: value for key, value in group.items() if key != "_point"}
            result.append(clean)
        self._tracks = {world_id: track for world_id, track in self._tracks.items()
                        if frame - track["last_frame"] <= self.max_lost_frames}
        return result
