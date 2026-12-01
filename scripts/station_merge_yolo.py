"""Merge a partial local YOLO pass and a completed Kaggle pass, then update tracking and summary."""
import argparse
import json
from pathlib import Path

from station_tracks import enrich


def merge(site, cloud):
    catalog = json.loads((site/'catalog.json').read_text())
    yolo_root = site/'media'
    count = 0
    for path in Path(cloud).glob('variant-*.json'):
        data_path = yolo_root/path.stem/'pipeline.json'
        data = json.loads(data_path.read_text())
        data['yolo'] = json.loads(path.read_text())
        data_path.write_text(json.dumps(data, separators=(',', ':')))
        count += 1
    print(f'{count} Cloudläufe eingemischt')
    enrich(site)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('site', type=Path)
    parser.add_argument('cloud', type=Path)
    args = parser.parse_args()
    merge(args.site, args.cloud)
