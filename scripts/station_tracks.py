"""Associate YOLO detections per camera and measure hits against visible simulator boxes."""
import argparse
import json
from pathlib import Path

from ocean_sim.detect import match
from ocean_sim.track import Tracker


def enrich(site):
    totals = {'blender': [0, 0, 0], 'preview': [0, 0, 0]}
    catalog = json.loads((site/'catalog.json').read_text())
    for scene in catalog['scenes']:
        path = site/'media'/scene['id']/'pipeline.json'
        data = json.loads(path.read_text())
        yolo = data['yolo']
        yolo['tracks'] = {}
        for camera, detections in yolo['frames'].items():
            tracker = Tracker(high=.15, low=.1, min_hits=2, max_lost=4)
            states = []
            counts = totals['preview' if scene['preview'] else 'blender']
            for i, (people, boxes) in enumerate(zip(data['frames'], detections, strict=True)):
                states.append(tracker.step(i, boxes))
                visible = [p['boxes'][camera] for p in people if p['boxes'][camera]]
                _, scores = match(boxes, visible)
                counts[0] += sum(s is not None for s in scores)
                counts[1] += len(boxes)
                counts[2] += len(visible)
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
