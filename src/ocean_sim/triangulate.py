"""Multi-view triangulation of people from their 2D boxes, and the lifeguard map data built from it.

Estimates only: the reference pixel is the box centre of each calibrated view (simulator boxes today, a detector
later). The simulator ground truth is used solely to measure the error; it never enters the estimate.
"""
import argparse
import json
import math
from pathlib import Path
import statistics as st

from .config import CAMERAS, dump
from .dataset import open_manifest
from .episode import read_episode
from .physics import cross, dot, project, sub, unit


def ray(camera, pixel):
    (fx, _, cx), (_, fy, cy), _ = camera['intrinsics']
    a, b = (pixel[0]-cx)/fx, (pixel[1]-cy)/fy
    return unit(tuple(f + a*r - b*u for f, r, u in zip(camera['forward'], camera['right'], camera['up'])))


def det3(m):
    return dot(m[0], cross(m[1], m[2]))


def solve3(m, v):
    """Cramer's rule for a 3x3 system (no numpy dependency)."""
    det = det3(m)
    if abs(det) < 1e-12:
        return None
    return tuple(det3([[v[r] if c == i else m[r][c] for c in range(3)] for r in range(3)]) / det for i in range(3))


def triangulate(observations):
    """Least-squares point closest to all rays. observations: [(camera, (u, v)), ...] with at least two views."""
    if len(observations) < 2:
        return None
    m = [[0.0]*3 for _ in range(3)]
    v = [0.0]*3
    for camera, pixel in observations:
        d, c = ray(camera, pixel), camera['center']
        for i in range(3):
            for j in range(3):
                k = (1.0 if i == j else 0.0) - d[i]*d[j]
                m[i][j] += k
                v[i] += k*c[j]
    return solve3(m, v)


def locate(actor, cameras):
    """Position estimate for one actor in one frame, or the reason why there is none."""
    seen = [(name, actor['views'][name]['bbox_xyxy_px']) for name in CAMERAS if actor['views'][name]['bbox_xyxy_px']]
    observations = [(cameras[name], ((b[0]+b[2])/2, (b[1]+b[3])/2)) for name, b in seen]
    point = triangulate(observations)
    if point is None:
        return {'status': 'insufficient_views', 'views': [name for name, _ in seen]}
    residual = st.mean(math.dist(project(cam, point), pixel) for cam, pixel in observations)
    return {'status': 'ok', 'views': [name for name, _ in seen], 'xyz_m': [round(x, 3) for x in point], 'reprojection_px': round(residual, 3)}


def episode_map(root):
    """Per-frame estimates for every actor plus the error against the simulator ground truth (head position)."""
    meta, rows = read_episode(root)
    cameras = meta['cameras']
    origin = cameras['C-M']['center']
    frames, errors = [], []
    for row in rows:
        people = []
        for actor in row['actors']:
            result = locate(actor, cameras)
            truth = actor['world_xyz_gt']
            entry = {'actor_id': actor['actor_id'], 'label': actor['label'], 'truth_xy_m': [round(truth[0], 3), round(truth[1], 3)], **result}
            if result['status'] == 'ok':
                x, y, _ = result['xyz_m']
                entry['range_m'] = round(math.hypot(x-origin[0], y-origin[1]), 2)
                entry['bearing_deg'] = round(math.degrees(math.atan2(x-origin[0], y-origin[1])), 1)
                entry['error_xy_m'] = round(math.hypot(x-truth[0], y-truth[1]), 3)
                errors.append(entry['error_xy_m'])
            people.append(entry)
        frames.append({'frame': row['frame'], 'timestamp_s': row['timestamp_s'], 'people': people})
    total = sum(len(f['people']) for f in frames)
    summary = {'estimates': len(errors), 'actor_frames': total, 'coverage': round(len(errors)/total, 3) if total else 0,
               'median_error_xy_m': round(st.median(errors), 3) if errors else None,
               'p90_error_xy_m': round(sorted(errors)[int(.9*(len(errors)-1))], 3) if errors else None,
               'max_error_xy_m': round(max(errors), 3) if errors else None}
    return {'episode_id': meta['episode_id'], 'fps': meta['config']['fps'], 'method': 'least-squares rays through box centres, calibrated views',
            'cameras': {name: {'center': cameras[name]['center'], 'forward': cameras[name]['forward']} for name in CAMERAS},
            'fov_degrees': meta['config']['camera']['fov_degrees'], 'roi_m': meta['config']['camera']['roi'],
            'baseline_m': meta['config']['camera']['baseline'], 'summary': summary, 'frames': frames,
            'notes': ['Schätzung aus Kamerabildern; Simulator-Wahrheit dient nur der Fehlermessung.',
                      'Die Wahrheit ist die Kopfposition, der Referenzpixel die Boxmitte: bei liegenden Personen enthält der Fehler diesen Versatz.',
                      'Boxen stammen aus der Simulation, noch nicht aus einem Detektor.']}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('dataset', type=Path)
    p.add_argument('--output', type=Path, required=True)
    a = p.parse_args()
    root, manifest = open_manifest(a.dataset)
    report = {}
    for entry in manifest['episodes']:
        result = episode_map(root/'episodes'/entry['episode_id'])
        report[entry['episode_id']] = {'condition': entry['condition'], **result['summary']}
        dump(a.output/f"{entry['episode_id']}.json", result)
    errors = [r['median_error_xy_m'] for r in report.values() if r['median_error_xy_m'] is not None]
    dump(a.output/'summary.json', {'episodes': report, 'median_of_episode_medians_m': round(st.median(errors), 3) if errors else None})
    print(json.dumps(report, indent=1))


if __name__ == '__main__':
    main()
