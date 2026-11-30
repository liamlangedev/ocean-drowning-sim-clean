"""Real video datasets with COCO box annotations: ingest, video-level splits, validation and frame access.

Works for any source whose COCO `file_name`s look like `<video>_<frame>.<ext>` and whose videos lie as
`<video>.mp4` next to each other (MOBDrone, and our own CVAT exports). Images are never stored: frames are
decoded from the videos on demand. Splits group whole flights/recordings, so neighbouring frames or segments of
the same recording can never land in two splits.
"""
import argparse
import collections
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

from PIL import Image, ImageDraw

from .config import dump
from .episode import sha256

SCHEMA = 'real-video-boxes/v1'
SPLITS = ('train', 'val', 'test')
SIZE_BINS = ((0, 16, '<16'), (16, 32, '16-32'), (32, 64, '32-64'), (64, math.inf, '>=64'))

SOURCES = {
    'mobdrone': {
        'name': 'MOBDrone', 'doi': '10.5281/zenodo.5996890', 'url': 'https://zenodo.org/records/5996890',
        'license': 'CC BY 4.0', 'perspective': 'drone, 10-60 m altitude', 'person_category': 1,
        'citation': 'Cafarelli et al., MOBDrone: a Drone Video Dataset for Man OverBoard Rescue, ICIAP 2022',
        'files_md5': {'MOBDrone_videos.zip': '250c19fdd6fb0b5aa5fa43e5ad140306',
                      'annotations_person_coco_classes.json': 'c3c97f5518440489e686b63525fb6d3e'},
        # DJI_0804_0001_30m_2 → recording DJI_0804_0001 (day 0804), altitude 30 m
        'group': r'^(DJI_(\d{4})_\d{4})', 'altitude': r'_(\d+)m(?:_|$)',
        # known quirks of the published files (checked 2026-11-30)
        'video_alias': {'DJI_0915_0007_40m': 'DJI_0915_0007_40'},
        'max_unannotated_tail': 10,  # DJI_0804_0017_40m: video has 1593 frames, 1589 annotated
    },
}


def size_bin(width):
    return next(name for lo, hi, name in SIZE_BINS if lo <= width < hi)


def probe(path):
    """Width, height, fps and exact frame count (packets) of the first video stream."""
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-select_streams', 'v:0', '-count_packets', '-show_entries',
                                   'stream=width,height,r_frame_rate,nb_read_packets', '-of', 'json', str(path)])
    s = json.loads(out)['streams'][0]
    num, den = s['r_frame_rate'].split('/')
    return {'size': [s['width'], s['height']], 'fps': round(int(num)/int(den), 3), 'frames': int(s['nb_read_packets'])}


def frames(path, size, indices):
    """Yield (index, RGB image) for the requested frame indices, decoded in one ffmpeg pass."""
    wanted = sorted(set(indices))
    if not wanted:
        return
    w, h = size
    expr = '+'.join(f'eq(n\\,{i})' for i in wanted)
    cmd = ['ffmpeg', '-nostdin', '-v', 'error', '-i', str(path), '-map', '0:v:0', '-vf', f'select={expr}',
           '-fps_mode', 'passthrough', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-']
    step = w*h*3
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE)
    try:
        for index in wanted:
            data = proc.stdout.read(step)
            if len(data) != step:
                raise ValueError(f'{path}: frame {index} not decodable')
            yield index, Image.frombytes('RGB', (w, h), data)
        rest = proc.stdout.read()
        if proc.wait() or rest:
            raise ValueError(f'{path}: ffmpeg returned {proc.returncode}, {len(rest)} surplus bytes')
    finally:
        # also runs when the consumer stops early: never leave ffmpeg blocked on a full pipe
        if proc.poll() is None:
            proc.kill()
        proc.stdout.close()
        proc.wait()


def parse(coco, source):
    """COCO → {video: {frames: n, rows: {frame: [box…]}}} for the person category only."""
    meta = SOURCES[source]
    images = {}
    videos = collections.defaultdict(lambda: {'indices': set(), 'rows': collections.defaultdict(list)})
    for image in coco['images']:
        video, index = Path(image['file_name']).stem.rsplit('_', 1)
        images[image['id']] = (video, int(index), image['width'], image['height'])
        videos[video]['indices'].add(int(index))
        videos[video]['image_size'] = [image['width'], image['height']]
    for a in coco['annotations']:
        if a['category_id'] != meta['person_category']:
            continue
        video, index, *_ = images[a['image_id']]
        x, y, w, h = a['bbox']
        attrs = a.get('attributes', {})
        videos[video]['rows'][index].append({'xyxy': [round(x, 2), round(y, 2), round(x+w, 2), round(y+h, 2)],
                                             'track_id': attrs.get('track_id'), 'occluded': bool(attrs.get('occluded', False)),
                                             'keyframe': bool(attrs.get('keyframe', False))})
    return videos


def assign_splits(videos, fractions=(.7, .15, .15), seed=0):
    """Whole recordings per split, balanced by frames within each altitude band. Deterministic for a seed."""
    groups = collections.defaultdict(lambda: {'frames': 0, 'videos': []})
    for name, v in videos.items():
        groups[v['group']]['frames'] += v['frames']
        groups[v['group']]['videos'].append(name)
        groups[v['group']]['altitude'] = v['altitude_m']
    bands = collections.defaultdict(list)
    for g, info in groups.items():
        bands[info['altitude']].append(g)
    total = {s: 0 for s in SPLITS}
    assignment = {}
    for band in sorted(bands, key=lambda b: (b is None, b)):
        order = sorted(bands[band], key=lambda g: hashlib.sha256(f'{seed}:{g}'.encode()).hexdigest())
        band_frames = sum(groups[g]['frames'] for g in order)
        got = {s: 0 for s in SPLITS}
        for g in order:
            # the split furthest below its target share (within the band, then overall) takes the next recording
            deficit = {s: f*band_frames - got[s] for s, f in zip(SPLITS, fractions)}
            split = max(SPLITS, key=lambda s: (deficit[s], -total[s]))
            assignment[g] = split
            got[split] += groups[g]['frames']
            total[split] += groups[g]['frames']
    return assignment


def split_score(videos, assignment, fractions=(.7, .15, .15)):
    """Lower is better: deviation of frame shares from the target plus deviation of each split's box-size mix
    from the overall mix. Uses label statistics only, never model results."""
    frames = {s: 0 for s in SPLITS}
    bins = {s: collections.Counter() for s in SPLITS}
    for v in videos.values():
        s = assignment[v['group']]
        frames[s] += v['frames']
        bins[s].update(v['box_bins'])
    total = sum(frames.values())
    overall = collections.Counter()
    for b in bins.values():
        overall.update(b)
    n = sum(overall.values()) or 1
    score = sum(abs(frames[s]/total - f) for s, f in zip(SPLITS, fractions))
    for s in SPLITS:
        m = sum(bins[s].values()) or 1
        score += .5*sum(abs(bins[s][k]/m - overall[k]/n) for *_, k in SIZE_BINS)
    return round(score, 6)


def choose_split(videos, seeds=range(256)):
    """Deterministic: the best-scoring of a fixed seed range (ties → lowest seed)."""
    best = min(seeds, key=lambda seed: (split_score(videos, assign_splits(videos, seed=seed)), seed))
    return best, assign_splits(videos, seed=best)


def ingest(annotations, videos_dir, output, source='mobdrone', seed=None, hashes=True):
    meta = SOURCES[source]
    coco = json.loads(Path(annotations).read_text(encoding='utf-8'))
    parsed = parse(coco, source)
    output = Path(output)
    videos = {}
    for name in sorted(parsed):
        p = parsed[name]
        path = Path(videos_dir)/f"{meta.get('video_alias', {}).get(name, name)}.mp4"
        if not path.exists():
            raise FileNotFoundError(path)
        info = probe(path)
        annotated = len(p['indices'])
        tail = info['frames'] - annotated
        if sorted(p['indices']) != list(range(annotated)) or not 0 <= tail <= meta.get('max_unannotated_tail', 0):
            raise ValueError(f'{name}: annotated frames 0..{annotated-1} do not fit the {info["frames"]} video frames')
        info = {**info, 'video_frames': info['frames'], 'frames': annotated}
        if p['image_size'] != info['size']:
            raise ValueError(f'{name}: annotation size {p["image_size"]} != video {info["size"]}')
        group = re.search(meta['group'], name)
        altitude = re.search(meta['altitude'], name)
        rows = [{'frame': i, 'boxes': p['rows'].get(i, [])} for i in range(info['frames'])]
        labels = output/'labels'/f'{name}.jsonl'
        labels.parent.mkdir(parents=True, exist_ok=True)
        labels.write_text(''.join(json.dumps(r, separators=(',', ':'))+'\n' for r in rows), encoding='utf-8')
        videos[name] = {'path': str(path.resolve()), **info, 'group': group.group(1) if group else name,
                        'day': group.group(2) if group and group.re.groups >= 2 else None,
                        'altitude_m': int(altitude.group(1)) if altitude else None,
                        'boxes': sum(len(r['boxes']) for r in rows), 'labels': f'labels/{name}.jsonl',
                        'box_bins': dict(collections.Counter(size_bin(b['xyxy'][2]-b['xyxy'][0]) for r in rows for b in r['boxes'])),
                        'labels_sha256': sha256(labels), **({'sha256': sha256(path)} if hashes else {})}
    if seed is None:
        seed, splits = choose_split(videos)
        rule = 'best split_score over seeds 0-255 (label statistics only)'
    else:
        splits, rule = assign_splits(videos, seed=seed), 'fixed seed'
    for v in videos.values():
        v['split'] = splits[v['group']]
    manifest = {'schema': SCHEMA, 'source': {'id': source, **{k: v for k, v in meta.items() if k not in ('group', 'altitude')}},
                'annotations': {'file': Path(annotations).name, 'sha256': sha256(annotations)},
                'split_seed': seed, 'split_rule': rule, 'split_score': split_score(videos, splits),
                'split_unit': 'recording (group), balanced per altitude band',
                'notes': ['`frames` = annotated frames (labels cover 0..frames-1); a longer video tail is unannotated, not empty.',
                          'Frames without boxes are annotated as containing no person.'],
                'videos': videos}
    manifest['summary'] = summary(output, manifest)
    dump(output/'manifest.json', manifest)
    return manifest


def split_digest(manifest):
    """Fingerprint of the video → split assignment (to check that another machine built the same split)."""
    return hashlib.sha256(''.join(f'{n}:{v["split"]}\n' for n, v in sorted(manifest['videos'].items())).encode()).hexdigest()


def read_labels(root, video):
    path = Path(root)/video['labels']
    return [json.loads(line) for line in path.read_text(encoding='utf-8').splitlines()]


def summary(root, manifest):
    out = {}
    for split in SPLITS:
        names = [n for n, v in manifest['videos'].items() if v['split'] == split]
        bins = collections.Counter()
        empty = 0
        for n in names:
            for r in read_labels(root, manifest['videos'][n]):
                empty += not r['boxes']
                bins.update(size_bin(b['xyxy'][2]-b['xyxy'][0]) for b in r['boxes'])
        out[split] = {'videos': len(names), 'recordings': len({manifest['videos'][n]['group'] for n in names}),
                      'frames': sum(manifest['videos'][n]['frames'] for n in names), 'frames_without_person': empty,
                      'boxes': sum(bins.values()), 'box_width_px': {name: bins[name] for *_, name in SIZE_BINS},
                      'altitudes_m': sorted({manifest['videos'][n]['altitude_m'] for n in names}, key=lambda a: (a is None, a)),
                      'days': sorted({manifest['videos'][n]['day'] for n in names if manifest['videos'][n]['day']})}
    return out


def check(root, media=False):
    """Validate manifest, labels and split hygiene. With media=True also re-probe every video."""
    root = Path(root)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    if manifest.get('schema') != SCHEMA:
        raise ValueError(f'unknown schema {manifest.get("schema")}')
    group_split = {}
    for name, v in manifest['videos'].items():
        if v['split'] not in SPLITS:
            raise ValueError(f'{name}: unknown split {v["split"]}')
        if group_split.setdefault(v['group'], v['split']) != v['split']:
            raise ValueError(f'Leakage: recording {v["group"]} in {group_split[v["group"]]} and {v["split"]}')
        if sha256(root/v['labels']) != v['labels_sha256']:
            raise ValueError(f'{name}: labels changed since ingest')
        if media:
            info = probe(v['path'])
            if info['frames'] != v['video_frames'] or info['size'] != v['size']:
                raise ValueError(f'{name}: video differs from manifest ({info})')
        w, h = v['size']
        rows = read_labels(root, v)
        if [r['frame'] for r in rows] != list(range(v['frames'])):
            raise ValueError(f'{name}: frame indices not contiguous')
        for r in rows:
            seen = set()
            for b in r['boxes']:
                x0, y0, x1, y1 = b['xyxy']
                if not (-1 <= x0 < x1 <= w+1 and -1 <= y0 < y1 <= h+1):
                    raise ValueError(f'{name} frame {r["frame"]}: box {b["xyxy"]} outside {w}x{h} or empty')
                if b['track_id'] is not None:
                    if b['track_id'] in seen:
                        raise ValueError(f'{name} frame {r["frame"]}: track {b["track_id"]} twice')
                    seen.add(b['track_id'])
    missing = [s for s in SPLITS if s not in group_split.values()]
    if missing:
        raise ValueError(f'empty splits: {missing}')
    return manifest


def sheet(root, output, per_split=4, width=480):
    """Contact sheet: per split a few videos, the frame with the most boxes, GT boxes drawn."""
    root = Path(root)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    tiles = []
    for split in SPLITS:
        names = sorted(n for n, v in manifest['videos'].items() if v['split'] == split)
        step = max(1, len(names)//per_split)
        for name in names[::step][:per_split]:
            v = manifest['videos'][name]
            rows = read_labels(root, v)
            best = max(rows, key=lambda r: (len(r['boxes']), -r['frame']))
            (_, image), = frames(v['path'], v['size'], [best['frame']])
            draw = ImageDraw.Draw(image)
            for b in best['boxes']:
                draw.rectangle(b['xyxy'], outline=(255, 64, 32), width=3)
            image = image.resize((width, round(width*image.height/image.width)))
            ImageDraw.Draw(image).text((6, 6), f'{split} | {name} | f{best["frame"]} | {len(best["boxes"])} boxes', fill='white')
            tiles.append(image)
    cols = per_split
    rows_n = math.ceil(len(tiles)/cols)
    th = max(t.height for t in tiles)
    canvas = Image.new('RGB', (cols*(width+4), rows_n*(th+4)), 'black')
    for i, t in enumerate(tiles):
        canvas.paste(t, ((i % cols)*(width+4), (i//cols)*(th+4)))
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    canvas.save(output, quality=88)
    return output


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('ingest')
    a.add_argument('--source', choices=sorted(SOURCES), default='mobdrone')
    a.add_argument('--annotations', type=Path, required=True)
    a.add_argument('--videos', type=Path, required=True)
    a.add_argument('--output', type=Path, required=True)
    a.add_argument('--seed', type=int, help='fixed split seed; default: best of seeds 0-255 by split_score')
    a.add_argument('--no-hash', action='store_true', help='skip SHA-256 of the video files')
    v = sub.add_parser('validate')
    v.add_argument('root', type=Path)
    v.add_argument('--media', action='store_true')
    s = sub.add_parser('sheet')
    s.add_argument('root', type=Path)
    s.add_argument('--output', type=Path, required=True)
    args = p.parse_args()
    if args.command == 'ingest':
        manifest = ingest(args.annotations, args.videos, args.output, args.source, args.seed, not args.no_hash)
        print(json.dumps(manifest['summary'], indent=1))
    elif args.command == 'validate':
        manifest = check(args.root, args.media)
        print(json.dumps({'valid': True, 'videos': len(manifest['videos']), 'split_digest': split_digest(manifest),
                          **manifest['summary']}, indent=1))
    else:
        print(sheet(args.root, args.output))


if __name__ == '__main__':
    main()
