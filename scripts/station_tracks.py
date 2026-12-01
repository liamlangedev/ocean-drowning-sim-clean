"""Associate YOLO detections per camera and measure hits against visible simulator boxes."""
import argparse
import json
from pathlib import Path

from ocean_sim.detect import match
from ocean_sim.track import Tracker


def track_and_compare(frames, detections, *, camera, reference_box):
    """Track per camera and count IoU ≥ 0.5 matches to simulator boxes."""
    tracker = Tracker(high=.15, low=.10, min_hits=2, max_lost=4)
    counts = [0, 0, 0]  # matched, predicted, visible reference
    states = []
    for i, (people, boxes) in enumerate(zip(frames, detections, strict=True)):
        states.append(tracker.step(i, boxes))
        visible = [box for p in people if (box := reference_box(p, camera)) is not None]
        _, scores = match(boxes, visible)
        counts[0] += sum(s is not None for s in scores)
        counts[1] += len(boxes)
        counts[2] += len(visible)
    return states, counts


def enrich(site):
    totals = {'blender': [0, 0, 0], 'preview': [0, 0, 0]}
    catalog = json.loads((site/'catalog.json').read_text())
    for scene in catalog['scenes']:
        path = site/'media'/scene['id']/'pipeline.json'
        data = json.loads(path.read_text())
        yolo = data['yolo']
        yolo['tracks'] = {}
        for camera, detections in yolo['frames'].items():
            states, counts = track_and_compare(data['frames'], detections, camera=camera,
                                               reference_box=lambda p, c: p['boxes'][c])
            group = 'preview' if scene['preview'] else 'blender'
            totals[group] = [a+b for a,b in zip(totals[group], counts)]
            yolo['tracks'][camera] = states
        pending = path.with_suffix('.pending')
        pending.write_text(json.dumps(data, separators=(',', ':')))
        pending.replace(path)
    catalog['detection_counts'] = totals
    (site/'catalog.json').write_text(json.dumps(catalog, ensure_ascii=False))
    print(totals)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    enrich(parser.parse_args().site)
