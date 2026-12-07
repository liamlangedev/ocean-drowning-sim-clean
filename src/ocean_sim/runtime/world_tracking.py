"""Conservative temporal world identities over geometric camera groups."""

from __future__ import annotations

import math


class WorldTracker:
    def __init__(self, max_distance_m: float = 1.5, max_lost_frames: int = 16):
        if max_distance_m <= 0 or max_lost_frames < 0:
            raise ValueError("invalid world tracker settings")
        self.max_distance_m = max_distance_m
        self.max_lost_frames = max_lost_frames
        self._next_id = 1
        self._tracks: dict[int, dict] = {}

    def update(self, frame: int, groups: list[dict]) -> list[dict]:
        if type(frame) is not int or frame < 0:
            raise ValueError("frame must be a non-negative integer")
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
        used_groups, used_ids = set(), set()
        for _, index, world_id in sorted(candidates):
            if index in used_groups or world_id in used_ids:
                continue
            group = usable[index]
            group["world_id"] = world_id
            group["identity_status"] = "reidentified" if frame - self._tracks[world_id]["last_frame"] > 1 else "observed"
            self._tracks[world_id] = {"point": group["_point"], "last_frame": frame}
            used_groups.add(index)
            used_ids.add(world_id)
        for index, group in enumerate(usable):
            if "_point" not in group:
                continue
            if index not in used_groups:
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
