"""Geometry for detector-coordinate multiview observations.

Single-view intersections are explicitly water-plane estimates, not stereo depth.
"""

from __future__ import annotations

import math
import statistics

from ocean_sim.config import CAMERAS
from ocean_sim.physics import dot, project, unit
from ocean_sim.triangulate import triangulate


def ray(camera: dict, pixel: tuple[float, float]) -> tuple[float, float, float]:
    (fx, _, cx), (_, fy, cy), _ = camera["intrinsics"]
    if fx <= 0 or fy <= 0:
        raise ValueError("focal lengths must be positive")
    a, b = (pixel[0] - cx) / fx, (pixel[1] - cy) / fy
    return unit(tuple(f + a * r - b * u for f, r, u in zip(camera["forward"], camera["right"], camera["up"])))


def intersect_water_plane(camera: dict, pixel: tuple[float, float], *, z: float = 0.0):
    direction = ray(camera, pixel)
    if abs(direction[2]) < 1e-9:
        return None
    distance = (z - camera["center"][2]) / direction[2]
    if distance <= 0:
        return None
    return tuple(camera["center"][axis] + distance * direction[axis] for axis in range(3))


def locate(observations: list[dict], cameras: dict, *, min_angle_degrees: float = 1.0,
           max_reprojection_px: float = 12.0, water_z: float = 0.0) -> dict:
    """Estimate position from measured [x0,y0,x1,y1,score] boxes, grouped by camera."""
    by_camera = {}
    for row in observations:
        camera = row.get("camera")
        box = row.get("box_xyxy_px")
        if camera not in CAMERAS or camera not in cameras or camera in by_camera:
            continue
        if not isinstance(box, list) or len(box) != 4:
            continue
        if not all(math.isfinite(float(value)) for value in box):
            continue
        x0, y0, x1, y1 = map(float, box)
        if x1 <= x0 or y1 <= y0:
            continue
        by_camera[camera] = ((x0 + x1) / 2, (y0 + y1) / 2)
    if len(by_camera) < 2:
        if len(by_camera) == 1:
            camera_name, pixel = next(iter(by_camera.items()))
            point = intersect_water_plane(cameras[camera_name], pixel, z=water_z)
            if point is not None:
                return {"status": "ok", "method": "water_plane", "views": [camera_name],
                        "xyz_m": [round(value, 3) for value in point], "reprojection_px": None}
        return {"status": "unavailable", "method": "none", "views": sorted(by_camera),
                "reason": "insufficient_views_or_ray_above_horizon"}
    items = sorted(by_camera.items())
    rays = [(cameras[name], pixel) for name, pixel in items]
    point = triangulate(rays)
    if point is None or not all(math.isfinite(value) for value in point):
        return {"status": "unavailable", "method": "none", "views": [name for name, _ in items],
                "reason": "ill_conditioned_geometry"}
    directions = [ray(camera, pixel) for camera, pixel in rays]
    angles = [math.degrees(math.acos(min(1.0, max(-1.0, abs(dot(a, b))))))
              for index, a in enumerate(directions) for b in directions[index + 1:]]
    if not angles or max(angles) < min_angle_degrees:
        return {"status": "unavailable", "method": "none", "views": [name for name, _ in items],
                "reason": "insufficient_ray_angle"}
    residuals = []
    for camera, pixel in rays:
        projected = project(camera, point)
        if projected is None:
            return {"status": "unavailable", "method": "none", "views": [name for name, _ in items],
                    "reason": "point_behind_camera"}
        residuals.append(math.dist(projected, pixel))
    residual = statistics.mean(residuals)
    if residual > max_reprojection_px:
        return {"status": "unavailable", "method": "none", "views": [name for name, _ in items],
                "reason": "reprojection_error"}
    return {"status": "ok", "method": "triangulated", "views": [name for name, _ in items],
            "xyz_m": [round(value, 3) for value in point], "reprojection_px": round(residual, 3)}


def associate(observations: list[dict], cameras: dict, *, max_distance_m: float = 2.0) -> list[dict]:
    """Conservative cross-camera grouping by geometric water-plane proximity.

    This is a starter association baseline, not learned re-identification. A camera
    contributes at most one measured track to each group; ambiguous matches remain
    separate rather than being merged.
    """
    if type(max_distance_m) not in (int, float) or not math.isfinite(max_distance_m) or max_distance_m <= 0:
        raise ValueError("max_distance_m must be finite and positive")
    projected = []
    for item in observations:
        camera = item.get("camera")
        if camera not in cameras:
            continue
        point = intersect_water_plane(cameras[camera], tuple(item["center_px"]))
        if point is not None:
            projected.append({**item, "water_xy": point[:2]})
    groups: list[list[dict]] = []
    for item in sorted(projected, key=lambda row: (row["camera"], row["track_id"])):
        candidates = []
        for index, group in enumerate(groups):
            if any(row["camera"] == item["camera"] for row in group):
                continue
            distance = min(math.dist(row["water_xy"], item["water_xy"]) for row in group)
            if distance <= max_distance_m:
                candidates.append((distance, index))
        plausible_same_camera = sum(
            other["camera"] == item["camera"]
            and math.dist(other["water_xy"], item["water_xy"]) <= max_distance_m
            for other in projected
        )
        if len(candidates) == 1 and plausible_same_camera == 1:
            groups[candidates[0][1]].append(item)
        else:
            groups.append([item])
    # Do not promote a close water-plane match to a global identity unless its
    # independently measured rays triangulate to a plausible water-surface point.
    accepted = []
    for group in groups:
        position = locate([{"camera": row["camera"], "box_xyxy_px": row["box_xyxy_px"]} for row in group], cameras)
        if (position.get("method") == "triangulated" and len(position.get("views", [])) >= 2
                and -0.5 <= position.get("xyz_m", [0, 0, float("inf")])[2] <= 3.5):
            accepted.append({"observations": group, "position": position})
        else:
            accepted.extend({"observations": [row], "position": locate([{
                "camera": row["camera"], "box_xyxy_px": row["box_xyxy_px"]
            }], cameras)} for row in group)
    return accepted
