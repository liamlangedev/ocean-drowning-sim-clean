"""Multi-person tracking for the lifeguard pipeline (roadmap 8.1) and its evaluation.

ByteTrack-style two-stage association (confident detections first, then low-confidence ones only for existing
tracks), a constant-velocity filter per track and an explicit `lost` state with the time and place a person was
last seen. "Lost in the water" is the strongest real-world cue for a submerging person, so it is a first-class
output, not just track deletion.
"""
import argparse
import collections
from dataclasses import dataclass, field
import json
from pathlib import Path

from .config import dump
from .detect import iou


@dataclass
class Track:
    id: int
    box: list
    score: float
    first_frame: int
    last_seen: int
    velocity: list = field(default_factory=lambda: [0.0]*4)
    hits: int = 1
    state: str = 'tentative'

    def predicted(self, frame):
        dt = frame - self.last_seen
        return [b + v*dt for b, v in zip(self.box, self.velocity)]


def center_distance(a, b):
    """Centre distance normalised by the mean box size (gating when IoU is 0 for small, fast boxes)."""
    size = max(1e-6, ((a[2]-a[0]) + (a[3]-a[1]) + (b[2]-b[0]) + (b[3]-b[1]))/4)
    return (((a[0]+a[2])-(b[0]+b[2]))**2 + ((a[1]+a[3])-(b[1]+b[3]))**2)**.5/2/size


class Tracker:
    def __init__(self, high=.5, low=.1, iou_min=.2, max_distance=1.5, min_hits=3, max_lost=90, alpha=.6, beta=.2):
        self.high, self.low, self.iou_min, self.max_distance = high, low, iou_min, max_distance
        self.min_hits, self.max_lost, self.alpha, self.beta = min_hits, max_lost, alpha, beta
        self.tracks, self.next_id = [], 1

    def settings(self):
        return {k: getattr(self, k) for k in ('high', 'low', 'iou_min', 'max_distance', 'min_hits', 'max_lost', 'alpha', 'beta')}

    def _associate(self, tracks, detections, frame):
        """Greedy by affinity: IoU when boxes overlap, otherwise a small bonus for close centres."""
        pairs = []
        for ti, t in enumerate(tracks):
            p = t.predicted(frame)
            for di, d in enumerate(detections):
                overlap = iou(p, d)
                if overlap >= self.iou_min:
                    pairs.append((overlap + 1, ti, di))
                else:
                    dist = center_distance(p, d)
                    if dist <= self.max_distance:
                        pairs.append((1 - dist/self.max_distance, ti, di))
        used_t, used_d, out = set(), set(), []
        for _, ti, di in sorted(pairs, reverse=True):
            if ti not in used_t and di not in used_d:
                used_t.add(ti)
                used_d.add(di)
                out.append((ti, di))
        return out, [i for i in range(len(tracks)) if i not in used_t], [i for i in range(len(detections)) if i not in used_d]

    def _update(self, track, det, frame):
        dt = max(1, frame - track.last_seen)
        pred = track.predicted(frame)
        residual = [m - p for m, p in zip(det[:4], pred)]
        track.box = [p + self.alpha*r for p, r in zip(pred, residual)]
        track.velocity = [v + self.beta*r/dt for v, r in zip(track.velocity, residual)]
        track.score, track.last_seen, track.hits = det[4], frame, track.hits + 1
        if track.state == 'lost' or (track.state == 'tentative' and track.hits >= self.min_hits):
            track.state = 'confirmed'

    def step(self, frame, detections):
        """detections: [[x0, y0, x1, y1, score], …] for this frame. Returns the visible and lost tracks."""
        high = [d for d in detections if d[4] >= self.high]
        low = [d for d in detections if self.low <= d[4] < self.high]
        active = [t for t in self.tracks]
        matches, rest_t, rest_d = self._associate(active, high, frame)
        for ti, di in matches:
            self._update(active[ti], high[di], frame)
        # second stage: low-confidence boxes may only continue confirmed/lost tracks, never start new ones
        remaining = [active[i] for i in rest_t if active[i].state != 'tentative']
        matches2, rest_t2, _ = self._associate(remaining, low, frame)
        for ti, di in matches2:
            self._update(remaining[ti], low[di], frame)
        matched = {id(active[ti]) for ti, _ in matches} | {id(remaining[ti]) for ti, _ in matches2}
        for t in self.tracks:
            if id(t) not in matched:
                if t.state == 'confirmed':
                    t.state = 'lost'
        self.tracks = [t for t in self.tracks if not (t.state == 'tentative' and id(t) not in matched)
                       and frame - t.last_seen <= self.max_lost]
        for di in rest_d:
            self.tracks.append(Track(self.next_id, list(high[di][:4]), high[di][4], frame, frame))
            self.next_id += 1
        return [{'id': t.id, 'box': [round(x, 2) for x in t.box], 'state': t.state, 'score': round(t.score, 4),
                 'last_seen': t.last_seen, 'frames_lost': frame - t.last_seen}
                for t in self.tracks if t.state in ('confirmed', 'lost')]


def run(detections_by_frame, frames, tracker):
    """detections_by_frame: {frame: [[x0, y0, x1, y1, score], …]} for frame indices `frames` (sorted)."""
    return {f: tracker.step(f, detections_by_frame.get(f, [])) for f in frames}


def mot_metrics(truth, hypotheses, threshold=.5):
    """CLEAR-MOT (MOTA, ID switches) and IDF1 over frames. truth/hypotheses: {frame: [(id, box), …]}; only
    visible hypotheses (state confirmed and seen this frame) should be passed."""
    from scipy.optimize import linear_sum_assignment

    fn = fp = switches = tp = 0
    last = {}
    pair_counts = collections.Counter()
    gt_total = collections.Counter()
    hyp_total = collections.Counter()
    for f in sorted(set(truth) | set(hypotheses)):
        gts, hyps = truth.get(f, []), hypotheses.get(f, [])
        gt_total.update(g for g, _ in gts)
        hyp_total.update(h for h, _ in hyps)
        for g, gb in gts:
            for h, hb in hyps:
                if iou(gb, hb) >= threshold:
                    pair_counts[(g, h)] += 1  # IDF1 counts a pair whenever the boxes overlap enough
        # CLEAR-MOT: keep last frame's correspondences when still valid, then greedy by IoU
        mapping, used_h = {}, set()
        for g, gb in gts:
            h = last.get(g)
            hb = next((b for i, b in hyps if i == h), None)
            if hb is not None and h not in used_h and iou(gb, hb) >= threshold:
                mapping[g] = h
                used_h.add(h)
        candidates = sorted(((iou(gb, hb), g, h) for g, gb in gts if g not in mapping for h, hb in hyps if h not in used_h), reverse=True)
        for value, g, h in candidates:
            if value >= threshold and g not in mapping and h not in used_h:
                mapping[g] = h
                used_h.add(h)
        for g, h in mapping.items():
            if g in last and last[g] != h:
                switches += 1
            last[g] = h
        tp += len(mapping)
        fn += len(gts) - len(mapping)
        fp += len(hyps) - len(mapping)
    total = sum(gt_total.values())
    g_ids, h_ids = sorted(gt_total, key=repr), sorted(hyp_total, key=repr)
    if g_ids and h_ids:
        cost = [[-pair_counts[(g, h)] for h in h_ids] for g in g_ids]
        rows, cols = linear_sum_assignment(cost)
        idtp = sum(pair_counts[(g_ids[r], h_ids[c])] for r, c in zip(rows, cols))
    else:
        idtp = 0
    idf1 = 2*idtp/(total + sum(hyp_total.values())) if total + sum(hyp_total.values()) else None
    return {'mota': round(1 - (fn + fp + switches)/total, 4) if total else None, 'idf1': None if idf1 is None else round(idf1, 4),
            'id_switches': switches, 'tp': tp, 'fn': fn, 'fp': fp, 'gt_boxes': total, 'gt_tracks': len(g_ids),
            'hyp_tracks': len(h_ids)}


def evaluate_detections(root, run_dir, split='test', iou_threshold=.5, **tracker_options):
    """Track the stored detections of an evaluation run (`ocean_sim.detect`) per video and score against GT."""
    root, run_dir = Path(root), Path(run_dir)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    from .real import read_labels
    records = collections.defaultdict(dict)
    for line in (run_dir/f'{split}-detections.jsonl').read_text(encoding='utf-8').splitlines():
        r = json.loads(line)
        records[r['video']][r['frame']] = [d[:5] for d in r['detections']]
    per_video, truth_all, hyp_all, offset = {}, {}, {}, 0
    for name, dets in sorted(records.items()):
        frames = sorted(dets)
        tracker = Tracker(**tracker_options)
        run_tracks = run(dets, frames, tracker)
        labels = read_labels(root, manifest['videos'][name])
        # boxes without track_id (1.2 % in MOBDrone) become one-frame GT tracks of their own
        truth = {f: [(b['track_id'] if b['track_id'] is not None else ('untracked', f, k), b['xyxy'])
                     for k, b in enumerate(labels[f]['boxes'])] for f in frames}
        hyps = {f: [(t['id'], t['box']) for t in run_tracks[f] if t['frames_lost'] == 0] for f in frames}
        per_video[name] = mot_metrics(truth, hyps, iou_threshold)
        # pool all videos with disjoint ids/frames for an overall score
        for f in frames:
            truth_all[offset+f] = [((name, g), b) for g, b in truth[f]]
            hyp_all[offset+f] = [((name, h), b) for h, b in hyps[f]]
        offset += 10**7
    step = None
    if records:
        some = sorted(next(iter(records.values())))
        step = some[1]-some[0] if len(some) > 1 else None
    return {'split': split, 'frame_step': step, 'iou_threshold': iou_threshold, 'tracker': Tracker(**tracker_options).settings(),
            'overall': mot_metrics(truth_all, hyp_all, iou_threshold), 'per_video': per_video}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('root', type=Path, help='`ocean_sim.real` index')
    p.add_argument('run', type=Path, help='evaluation folder of `ocean_sim.detect` (with *-detections.jsonl)')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--split', default='test')
    p.add_argument('--high', type=float, default=.5)
    a = p.parse_args()
    report = evaluate_detections(a.root, a.run, a.split, high=a.high)
    dump(a.output, report)
    print(json.dumps(report['overall'], indent=1))


if __name__ == '__main__':
    main()
