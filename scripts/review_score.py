"""Score a finished runtime run (detections, tracks, world positions) against episode labels.

Inference stays truth-free; this script only *evaluates* saved results, so ground truth is read here
and never handed to the detector.

Usage:
    python scripts/review_score.py EPISODE RESULT [RESULT ...] --output report.json
"""

from __future__ import annotations

import argparse
import json
import math
import statistics as st
from pathlib import Path

from ocean_sim.detect import at_threshold, match
from ocean_sim.real import size_bin

MATCH_IOU = 0.3
NEAREST_M = 2.5


def label_rows(episode: Path) -> list[dict]:
    path = episode / 'labels.jsonl'
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines() if line.strip()]


def detection_records(rows: list[dict], frame: dict, iou_threshold: float = MATCH_IOU) -> dict[str, list[dict]]:
    index = frame['index']
    truths = {camera: [] for camera in frame['detections']}
    for actor in rows[index]['actors']:
        for camera, view in actor['views'].items():
            box = view.get('bbox_xyxy_px')
            if camera in truths and view.get('visible') and box:
                truths[camera].append([*box, size_bin(box[2] - box[0]), None])
    records = {}
    for camera, detections in frame['detections'].items():
        assigned, matched = match([d[:5] for d in detections], [t[:4] for t in truths[camera]], iou_threshold)
        records[camera] = {'video': camera, 'frame': index,
                           'detections': [[*d[:5], a] for d, a in zip(detections, assigned)],
                           'truths': [[*t[:4], t[4], m] for t, m in zip(truths[camera], matched)]}
    return records


def world_metrics(rows: list[dict], frames: list[dict]) -> dict:
    errors, single, triangulated = [], [], []
    details = []
    for frame in frames:
        truth = [(a['world_xyz_gt'][0], a['world_xyz_gt'][1], a['actor_id'])
                 for a in rows[frame['index']]['actors']]
        for entry in frame['world']:
            position = entry['position']
            if position.get('status') != 'ok':
                continue
            x, y, _ = position['xyz_m']
            distance, actor = min(((math.hypot(x - tx, y - ty), aid) for tx, ty, aid in truth), default=(None, None))
            if distance is None or distance > NEAREST_M:
                continue
            errors.append(distance)
            bucket = triangulated if len(position.get('views', [])) >= 2 else single
            bucket.append(distance)
            details.append({'frame': frame['index'], 'world_id': entry['world_id'], 'actor': actor,
                            'views': position.get('views'), 'error_m': round(distance, 3),
                            'reprojection_px': position.get('reprojection_px')})
    return {'positions': len(errors),
            'median_error_m': round(st.median(errors), 3) if errors else None,
            'p90_error_m': round(sorted(errors)[int(.9*(len(errors)-1))], 3) if errors else None,
            'triangulated': len(triangulated), 'triangulated_median_error_m': round(st.median(triangulated), 3) if triangulated else None,
            'single_view': len(single), 'single_view_median_error_m': round(st.median(single), 3) if single else None,
            'details': details}


def score(episode: Path, result: Path) -> dict:
    rows = label_rows(episode)
    data = json.loads(result.read_text(encoding='utf-8'))
    frames = data['frames']
    if len(rows) != len(frames):
        raise ValueError(f'{result.name}: {len(frames)} frames in result, {len(rows)} in labels')
    tile = None
    for part in result.stem.split('-'):
        if part.isdigit() and len(part) == 3:
            tile = int(part)
    detection = {}
    for iou_threshold in (0.3, 0.5):
        records = [r for frame in frames for r in detection_records(rows, frame, iou_threshold).values()]
        detection[str(iou_threshold)] = {
            'iou': iou_threshold,
            'detections': sum(len(d) for r in records for d in r['detections']),
            'truths': sum(len(r['truths']) for r in records),
            'at_010': at_threshold(records, 0.10),
            'at_050': at_threshold(records, 0.50),
        }
    trip = world_metrics(rows, frames)
    return {'scene': episode.name, 'episode': str(episode), 'result': str(result), 'tile_size': tile,
            'frames': len(frames),
            'detection': detection,
            'detection_at_010': detection[str(MATCH_IOU)]['at_010'],
            'detection_at_050': detection[str(MATCH_IOU)]['at_050'],
            'world': {k: v for k, v in trip.items() if k != 'details'},
            'world_details': trip['details']}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('episode', type=Path)
    parser.add_argument('results', type=Path, nargs='+')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    report = [score(args.episode, result) for result in args.results]
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps({'reports': report}, indent=1), encoding='utf-8')
    for entry in report:
        ilo, ihi = entry['detection']['0.3']['at_010'], entry['detection']['0.5']['at_010']
        print(f"{entry['scene']:22s} tile={str(entry['tile_size']):4s} "
              f"R@IoU.3/score.1={ilo['recall']} R@IoU.5/score.1={ihi['recall']} "
              f"world n={entry['world']['positions']} med={entry['world']['median_error_m']} "
              f"tri={entry['world']['triangulated']}")


if __name__ == '__main__':
    main()
