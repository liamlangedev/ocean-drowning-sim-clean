"""Person detection on real video datasets (`ocean_sim.real` format) and its evaluation.

Matching is greedy by score at IoU >= 0.5 and done once at a low score floor. Because detections are processed
in descending score order, the matches of all detections above any higher threshold are identical to a fresh
matching at that threshold, so every operating point is computed exactly from one pass. The operating threshold
is chosen on `val` and only then applied to `test`.
"""
import argparse
import collections
import json
import sys
from pathlib import Path
import time

from .config import dump
from .real import SIZE_BINS, frames, read_labels, size_bin

MODEL = 'PekingU/rtdetr_v2_r18vd'
REVISION = '5650961749fa93567c0d46fc7f43ea4f9e914107'
LICENSE = 'Apache-2.0 (Hugging Face model card PekingU/rtdetr_v2_r18vd)'


class HFDetector:
    """COCO-pretrained detector from Hugging Face, restricted to the `person` class."""

    def __init__(self, model=MODEL, revision=REVISION, device='auto', min_score=.05, input_size=None):
        import torch
        from transformers import AutoImageProcessor, AutoModelForObjectDetection
        self.torch = torch
        self.device = torch.device('cuda' if device == 'auto' and torch.cuda.is_available() else ('cpu' if device == 'auto' else device))
        kwargs = {'size': {'height': input_size, 'width': input_size}} if input_size else {}
        self.processor = AutoImageProcessor.from_pretrained(model, revision=revision, **kwargs)
        self.model = AutoModelForObjectDetection.from_pretrained(model, revision=revision).eval().to(self.device)
        self.person = next(int(k) for k, v in self.model.config.id2label.items() if v == 'person')
        self.min_score = min_score
        self.info = {'model': str(model), 'revision': revision, 'license': LICENSE, 'device': str(self.device),
                     'input_size': self.processor.size, 'min_score': min_score, 'class': 'person (COCO)',
                     'torch': torch.__version__}

    def __call__(self, images):
        inputs = self.processor(images=images, return_tensors='pt').to(self.device)
        with self.torch.no_grad():
            out = self.model(**inputs)
        results = self.processor.post_process_object_detection(
            out, target_sizes=[(im.height, im.width) for im in images], threshold=self.min_score)
        return [[[*map(float, box.tolist()), float(score)] for score, label, box in zip(r['scores'], r['labels'], r['boxes'])
                 if int(label) == self.person] for r in results]


def tiles(width, height, size, overlap):
    """Top-left corners of square tiles covering the image with at least `overlap` (fraction) between neighbours."""
    def starts(length):
        if length <= size:
            return [0]
        n = max(2, -(-(length - size*overlap) // (size*(1-overlap))))
        n = int(n)
        return [round(i*(length-size)/(n-1)) for i in range(n)]
    return [(x, y) for y in starts(height) for x in starts(width)]


def nms(boxes, threshold=.5):
    """Greedy non-maximum suppression; boxes are [x0, y0, x1, y1, score]."""
    kept = []
    for box in sorted(boxes, key=lambda b: -b[4]):
        if all(iou(box, k) < threshold for k in kept):
            kept.append(box)
    return kept


class TiledDetector:
    """Runs a base detector on overlapping full-resolution tiles (plus optionally the whole frame) and merges.

    Small objects keep their native pixel size instead of being downscaled to the model input."""

    def __init__(self, base, size=640, overlap=.2, full_frame=True, nms_iou=.5, batch=8):
        self.base, self.size, self.overlap, self.full_frame, self.nms_iou, self.batch = base, size, overlap, full_frame, nms_iou, batch
        self.min_score = getattr(base, 'min_score', 0)
        self.info = {**getattr(base, 'info', {}), 'tiling': {'tile_px': size, 'overlap': overlap, 'full_frame': full_frame,
                                                             'merge': f'NMS IoU {nms_iou}'}}

    def __call__(self, images):
        jobs = []  # (image index, x offset, y offset, crop)
        for k, image in enumerate(images):
            if self.full_frame:
                jobs.append((k, 0, 0, image))
            for x, y in tiles(image.width, image.height, self.size, self.overlap):
                jobs.append((k, x, y, image.crop((x, y, min(x+self.size, image.width), min(y+self.size, image.height)))))
        found = [[] for _ in images]
        for i in range(0, len(jobs), self.batch):
            chunk = jobs[i:i+self.batch]
            for (k, x, y, _), dets in zip(chunk, self.base([c for *_, c in chunk])):
                found[k].extend([d[0]+x, d[1]+y, d[2]+x, d[3]+y, d[4]] for d in dets)
        return [nms(f, self.nms_iou) for f in found]


def iou(a, b):
    ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
    iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
    inter = ix*iy
    union = (a[2]-a[0])*(a[3]-a[1]) + (b[2]-b[0])*(b[3]-b[1]) - inter
    return inter/union if union > 0 else 0.0


def match(detections, truths, threshold=.5):
    """Greedy by score. Returns (gt index or None per detection, matched score or None per truth)."""
    order = sorted(range(len(detections)), key=lambda i: -detections[i][4])
    assigned = [None]*len(detections)
    matched = [None]*len(truths)
    for i in order:
        best, best_iou = None, threshold
        for j, t in enumerate(truths):
            if matched[j] is None:
                value = iou(detections[i], t)
                if value >= best_iou:
                    best, best_iou = j, value
        if best is not None:
            assigned[i] = best
            matched[best] = detections[i][4]
    return assigned, matched


def average_precision(records):
    """COCO-style 101-point interpolated AP over all frames at the stored IoU threshold."""
    scores = sorted(((d[4], d[5] is not None) for r in records for d in r['detections']), key=lambda x: -x[0])
    total = sum(len(r['truths']) for r in records)
    if not total:
        return None
    tp = fp = 0
    curve = []
    for _, hit in scores:
        tp += hit
        fp += not hit
        curve.append((tp/total, tp/(tp+fp)))
    best = 0.0
    envelope = []
    for recall, precision in reversed(curve):
        best = max(best, precision)
        envelope.append((recall, best))
    envelope.reverse()
    points = []
    k = 0
    for i in range(101):
        r = i/100
        while k < len(envelope) and envelope[k][0] < r:
            k += 1
        points.append(envelope[k][1] if k < len(envelope) else 0.0)
    return sum(points)/101


def at_threshold(records, threshold):
    tp = sum(1 for r in records for d in r['detections'] if d[4] >= threshold and d[5] is not None)
    fp = sum(1 for r in records for d in r['detections'] if d[4] >= threshold and d[5] is None)
    truths = [t for r in records for t in r['truths']]
    bins = {}
    for *_, name in SIZE_BINS:
        group = [t for t in truths if t[4] == name]
        bins[name] = {'truths': len(group), 'recall': round(sum(1 for t in group if t[5] is not None and t[5] >= threshold)/len(group), 4) if group else None}
    empty = [r for r in records if not r['truths']]
    empty_fp = sum(1 for r in empty for d in r['detections'] if d[4] >= threshold)
    return {'threshold': threshold, 'tp': tp, 'fp': fp, 'fn': len(truths)-tp,
            'precision': round(tp/(tp+fp), 4) if tp+fp else None, 'recall': round(tp/len(truths), 4) if truths else None,
            'recall_by_box_width_px': bins, 'frames': len(records), 'frames_without_person': len(empty),
            'false_detections_per_1000_frames': round(1000*fp/len(records), 1) if records else None,
            'false_detections_per_1000_empty_frames': round(1000*empty_fp/len(empty), 1) if empty else None}


def pick_threshold(records, min_precision=.8):
    """Lowest score threshold whose precision reaches min_precision (maximises recall); else best F1."""
    scored = sorted(((d[4], d[5] is not None) for r in records for d in r['detections']), key=lambda x: -x[0])
    total = sum(len(r['truths']) for r in records)
    feasible, best_f1 = None, (-1.0, None)
    tp = fp = 0
    for i, (score, hit) in enumerate(scored):
        tp += hit
        fp += not hit
        if i+1 < len(scored) and scored[i+1][0] == score:
            continue  # evaluate only after the last detection of a tie: threshold t keeps every score >= t
        precision, recall = tp/(tp+fp), (tp/total if total else 0)
        if precision >= min_precision:
            feasible = score  # scores descend, so the last feasible one is the lowest
        f1 = 2*precision*recall/(precision+recall) if precision+recall else 0
        if f1 > best_f1[0]:
            best_f1 = (f1, score)
    if feasible is not None:
        return feasible, f'lowest threshold with precision >= {min_precision} on val'
    return best_f1[1], f'no threshold reaches precision {min_precision} on val; best F1'


def rematch(records, threshold):
    """Re-run the matching of stored detections at another IoU threshold (no model needed)."""
    out = []
    for r in records:
        dets = [d[:5] for d in r['detections']]
        truths = [t[:4] for t in r['truths']]
        assigned, matched = match(dets, truths, threshold)
        out.append({**r, 'detections': [[*d, a] for d, a in zip(dets, assigned)],
                    'truths': [[*t[:5], None if m is None else round(m, 4)] for t, m in zip(r['truths'], matched)]})
    return out


def secondary(records, threshold):
    """Localisation-tolerant view for alerting: IoU >= 0.3 (boxes of swimmers often differ in extent: legs/fins
    under water, interpolated track boxes lagging). Reported next to, never instead of, AP50."""
    loose = rematch(records, .3)
    m = at_threshold(loose, threshold)
    return {'ap30': round(average_precision(loose) or 0, 4), 'precision': m['precision'], 'recall': m['recall'],
            'recall_by_box_width_px': m['recall_by_box_width_px']}


def rescore(run):
    """Add the IoU-0.3 view to an existing evaluation folder (report.json + *-detections.jsonl)."""
    run = Path(run)
    report = json.loads((run/'report.json').read_text(encoding='utf-8'))
    for split in ('val', 'test'):
        records = [json.loads(line) for line in (run/f'{split}-detections.jsonl').read_text(encoding='utf-8').splitlines()]
        report[split]['iou30_at_operating_point'] = secondary(records, report['operating_point']['threshold'])
    dump(run/'report.json', report)
    return report


def run_split(root, manifest, detector, split, step, batch=4, limit=None):
    records, seconds, images_done = [], 0.0, 0
    for name in sorted(n for n, v in manifest['videos'].items() if v['split'] == split):
        v = manifest['videos'][name]
        labels = read_labels(root, v)
        wanted = list(range(0, v['frames'], step))
        pending = []

        def flush():
            nonlocal seconds, images_done
            started = time.perf_counter()
            outputs = detector([im for _, im in pending])
            seconds += time.perf_counter()-started
            images_done += len(pending)
            for (index, _), dets in zip(pending, outputs):
                truths = [b['xyxy'] for b in labels[index]['boxes']]
                assigned, matched = match(dets, truths)
                records.append({'video': name, 'frame': index,
                                'detections': [[*map(lambda x: round(x, 2), d[:4]), round(d[4], 4), a] for d, a in zip(dets, assigned)],
                                'truths': [[*t, size_bin(t[2]-t[0]), None if s is None else round(s, 4)] for t, s in zip(truths, matched)]})
            pending.clear()

        for index, image in frames(v['path'], v['size'], wanted):
            pending.append((index, image))
            if len(pending) == batch:
                flush()
            if limit and len(records)+len(pending) >= limit:
                break
        if pending:
            flush()
        if limit and len(records) >= limit:
            break
    return records, {'images': images_done, 'seconds_per_frame': round(seconds/images_done, 4) if images_done else None}


def evaluate(root, detector, output, val_step=20, test_step=10, batch=4, limit=None, min_precision=.8):
    root, output = Path(root), Path(output)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    results = {}
    for split, step in (('val', val_step), ('test', test_step)):
        records, timing = run_split(root, manifest, detector, split, step, batch, limit)
        output.mkdir(parents=True, exist_ok=True)
        with (output/f'{split}-detections.jsonl').open('w', encoding='utf-8') as stream:
            for r in records:
                stream.write(json.dumps(r, separators=(',', ':'))+'\n')
        results[split] = {'records': records, 'timing': timing, 'step': step}
    threshold, rule = pick_threshold(results['val']['records'], min_precision)
    report = {'source': manifest['source']['id'], 'data': 'real-drohne', 'detector': getattr(detector, 'info', {}),
              'matching': 'greedy by score, IoU >= 0.5', 'operating_point': {'threshold': threshold, 'rule': rule}}
    for split, r in results.items():
        recs = r['records']
        report[split] = {'frame_step': r['step'], 'timing': r['timing'], 'ap50': round(average_precision(recs) or 0, 4),
                         'at_operating_point': at_threshold(recs, threshold),
                         'max_recall_at_min_score': at_threshold(recs, getattr(detector, 'min_score', 0))['recall'],
                         'iou30_at_operating_point': secondary(recs, threshold)}
    report['notes'] = ['Drohnenperspektive (MOBDrone); nicht auf feste Strandkameras übertragbar.',
                       'MOBDrone labelt Personen auch auf Booten und am Strand; ein Detektor-Treffer heißt nicht „im Wasser“.',
                       'Frames werden mit festem Abstand aus jedem Video gezogen; benachbarte Frames sind stark korreliert.']
    dump(output/'report.json', report)
    return report


def error_sheet(root, run, output, split='test', count=24, crop=96, seed=0):
    """Crops of false positives (highest scores above the operating threshold) and missed people (random),
    each centred on the box with context, so error categories can be inspected (roadmap 7.1/7.4)."""
    import random
    from PIL import Image, ImageDraw
    root, run = Path(root), Path(run)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    threshold = json.loads((run/'report.json').read_text(encoding='utf-8'))['operating_point']['threshold']
    records = [json.loads(line) for line in (run/f'{split}-detections.jsonl').read_text(encoding='utf-8').splitlines()]
    fps = sorted(((d[4], r['video'], r['frame'], d[:4]) for r in records for d in r['detections'] if d[4] >= threshold and d[5] is None),
                 reverse=True)[:count]
    missed = [(None, r['video'], r['frame'], t[:4]) for r in records for t in r['truths'] if t[5] is None or t[5] < threshold]
    missed = random.Random(seed).sample(missed, min(count, len(missed)))
    tiles = []
    for kind, items in (('FP', fps), ('FN', missed)):
        wanted = collections.defaultdict(list)
        for item in items:
            wanted[item[1]].append(item)
        for name, group in sorted(wanted.items()):
            v = manifest['videos'][name]
            images = dict(frames(v['path'], v['size'], [g[2] for g in group]))
            for score, _, index, box in group:
                cx, cy = (box[0]+box[2])/2, (box[1]+box[3])/2
                r = max(crop/2, 1.5*max(box[2]-box[0], box[3]-box[1]))
                tile = images[index].crop((int(cx-r), int(cy-r), int(cx+r), int(cy+r))).resize((crop*2, crop*2))
                s = crop*2/(2*r)
                draw = ImageDraw.Draw(tile)
                draw.rectangle(((box[0]-cx+r)*s, (box[1]-cy+r)*s, (box[2]-cx+r)*s, (box[3]-cy+r)*s),
                               outline=(255, 60, 30) if kind == 'FP' else (40, 200, 255), width=2)
                draw.text((4, 4), f'{kind} {"" if score is None else f"{score:.2f} "}{name[4:]} f{index}', fill='white')
                tiles.append(tile)
    cols = 8
    sheet = Image.new('RGB', (cols*(crop*2+4), -(-len(tiles)//cols)*(crop*2+4)), 'black')
    for i, tile in enumerate(tiles):
        sheet.paste(tile, ((i % cols)*(crop*2+4), (i//cols)*(crop*2+4)))
    Path(output).parent.mkdir(parents=True, exist_ok=True)
    sheet.save(output, quality=88)
    return {'false_positives': len(fps), 'missed': len(missed), 'threshold': threshold, 'output': str(output)}


def main():
    if len(sys.argv) > 2 and sys.argv[1] == 'rescore':
        for run in sys.argv[2:]:
            r = rescore(run)
            print(run, json.dumps({s: r[s]['iou30_at_operating_point'] for s in ('val', 'test')}))
        return
    if len(sys.argv) > 1 and sys.argv[1] == 'errors':
        q = argparse.ArgumentParser(description='Error crops from a finished evaluation run')
        q.add_argument('command')
        q.add_argument('root', type=Path)
        q.add_argument('run', type=Path)
        q.add_argument('--output', type=Path, required=True)
        q.add_argument('--split', default='test')
        q.add_argument('--count', type=int, default=24)
        b = q.parse_args()
        print(json.dumps(error_sheet(b.root, b.run, b.output, b.split, b.count)))
        return
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path, help='index folder from `ocean_sim.real ingest`')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--val-step', type=int, default=20)
    p.add_argument('--test-step', type=int, default=10)
    p.add_argument('--batch', type=int, default=4)
    p.add_argument('--limit', type=int, help='at most this many frames per split (smoke runs)')
    p.add_argument('--input-size', type=int, help='square model input in px (default: processor default, 640)')
    p.add_argument('--device', default='auto')
    p.add_argument('--min-precision', type=float, default=.8)
    p.add_argument('--tile', type=int, help='run on overlapping full-resolution tiles of this size (px) plus the whole frame')
    p.add_argument('--overlap', type=float, default=.2)
    p.add_argument('--model', type=Path, help='local fine-tuned model folder (from `detect_train train`); default: pinned COCO model')
    a = p.parse_args()
    if a.model:
        detector = HFDetector(a.model, None, device=a.device, input_size=a.input_size)
        detector.info['license'] = f'fine-tuned from {MODEL}@{REVISION} ({LICENSE}); data MOBDrone CC BY 4.0'
    else:
        detector = HFDetector(device=a.device, input_size=a.input_size)
    if a.tile:
        detector = TiledDetector(detector, a.tile, a.overlap)
    report = evaluate(a.root, detector, a.output, a.val_step, a.test_step, a.batch, a.limit, a.min_precision)
    print(json.dumps({s: {'ap50': report[s]['ap50'], **{k: report[s]['at_operating_point'][k] for k in ('precision', 'recall')},
                          'seconds_per_frame': report[s]['timing']['seconds_per_frame']} for s in ('val', 'test')}, indent=1))


if __name__ == '__main__':
    main()
