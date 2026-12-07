"""Run RGB ViViT on confirmed watch-video tracks; optionally score synthetic held-out GT."""
import argparse
from collections import Counter, deque
import json
import math
from pathlib import Path
import subprocess

from PIL import Image

from watch_video import decoder, probe
from ocean_sim.clips import crop, crop_box
from ocean_sim.config import CAMERAS, LABELS, digest, dump
from ocean_sim.detect import iou
from ocean_sim.episode import artifact, read_episode, sha256
from ocean_sim.evaluate import metrics


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8'))


def verify_source(video, source):
    stat = video.stat()
    if (stat.st_size != source['size'] or stat.st_mtime_ns != source['mtime_ns']
            or sha256(video) != source.get('sha256')):
        raise ValueError('Watch source changed or has no original SHA-256; rerun watch_video analyze')


def read_watch(path):
    from station_yolo import MODEL_SHA

    review = load_json(path/'review.json')
    source = load_json(path/'source.json')
    video = Path(source['path'])
    if review['status'] != 'complete' or not video.is_absolute() or review['source'] != video.name:
        raise ValueError('A complete watch_video analysis of the source video is required')
    detector = review.get('detector') or {}
    if detector.get('name') != 'YOLOX-S COCO' or detector.get('weights_sha256') != MODEL_SHA:
        raise ValueError('A watch analysis with the pinned YOLOX-S COCO detector is required')
    verify_source(video, source)
    if review.get('source_sha256') != source['sha256']:
        raise ValueError('Watch review and source sidecar refer to different video hashes')
    w, h, times = probe(video)
    if [w, h] != review['size'] or [r['t'] for r in review['frames']] != [round(t, 6) for t in times]:
        raise ValueError('Watch frames do not align with the source video')
    return video, source, review


def load_classifier(checkpoint, device):
    import torch
    from ocean_sim.video_model import CLIP_FRAMES, CLIP_SIZE, MODEL_ID, REVISION, SHA256, create_model

    checkpoint_hash = sha256(checkpoint)
    saved = torch.load(checkpoint, map_location='cpu', weights_only=True)
    if sha256(checkpoint) != checkpoint_hash:
        raise ValueError('ViViT checkpoint changed while loading')
    settings = saved['settings']
    mode = settings['mode']
    if mode not in ('frozen', 'finetune'):
        raise ValueError('An RGB-only frozen or finetune checkpoint is required (no GT fusion)')
    expected = (MODEL_ID, REVISION, SHA256, CLIP_FRAMES, CLIP_SIZE)
    if tuple(settings[k] for k in ('model_id', 'revision', 'checkpoint_sha256', 'frames', 'size')) != expected:
        raise ValueError('Unsupported ViViT backbone, revision or input shape')
    if type(saved['epoch']) is not int or saved['epoch'] < 1:
        raise ValueError('Checkpoint has not completed a training epoch')

    def predict(images):
        nonlocal model
        if model is None:
            model = create_model(train_backbone=mode == 'finetune')
            params = {k: v for k, v in model.named_parameters() if v.requires_grad}
            if params.keys() != saved['trainable'].keys():
                raise ValueError('Checkpoint does not provide exactly the expected trainable tensors')
            with torch.no_grad():
                for name, param in params.items():
                    values = saved['trainable'][name]
                    if values.shape != param.shape or not torch.isfinite(values).all():
                        raise ValueError(f'Invalid checkpoint tensor: {name}')
                    param.copy_(values)
            model = model.to(device).eval()
        # Exactly the RGB path in clips.tensor_example, without its GT feature/label path.
        rgb = torch.frombuffer(bytearray(b''.join(im.tobytes() for im in images)), dtype=torch.uint8)
        rgb = rgb.reshape(CLIP_FRAMES, CLIP_SIZE, CLIP_SIZE, 3).permute(0, 3, 1, 2)
        with torch.inference_mode():
            return model(pixel_values=(rgb.float()/127.5-1).unsqueeze(0).to(device)).logits.softmax(-1)[0].cpu().tolist()

    model = None
    if device == 'cpu':
        torch.set_num_threads(4)
    return predict, settings, checkpoint_hash, saved['epoch']


def confirmed_frames(review):
    w, h = review['size']
    x0, y0, x1, y1 = review['zone']
    left, top, right, bottom = int(w*x0), int(h*y0), int(w*x1), int(h*y1)
    if not (0 <= left < right <= w and 0 <= top < bottom <= h):
        raise ValueError('Invalid watch ROI')
    frames = []
    for i, row in enumerate(review['frames']):
        boxes = {}
        for t in row['tracks']:
            if t['state'] != 'confirmed' or t['last_seen'] != i or t['frames_lost'] != 0:
                continue
            a, b, c, d = t['box']
            if not all(math.isfinite(v) for v in (a, b, c, d)) or t['id'] in boxes:
                raise ValueError('Invalid or duplicate confirmed track box')
            clipped = max(left, a), max(top, b), min(right, c), min(bottom, d)
            if clipped[0] < clipped[2] and clipped[1] < clipped[3]:
                boxes[t['id']] = clipped
        frames.append(boxes)
    return frames, (left, top, right, bottom)


def predict_windows(video, review, confirmed, roi, predict, *, frames, size, stride):
    w, h = review['size']
    left, top, right, bottom = roi
    times = [r['t'] for r in review['frames']]
    history = deque(maxlen=frames)
    run_start, predictions = {}, []
    with decoder(video) as process:
        try:
            for i, boxes in enumerate(confirmed):
                raw = process.stdout.read(w*h*3)
                if len(raw) != w*h*3:
                    raise ValueError(f'Video decode ended at frame {i}')
                history.append(raw)
                run_start = {tid: run_start.get(tid, i) for tid in boxes}
                start = i+1-frames
                images = None
                for tid, first in sorted(run_start.items()):
                    if start < first or (start-first) % stride:
                        continue
                    relative = [(a-left, b-top, c-left, d-top)
                                for a, b, c, d in (f[tid] for f in confirmed[start:i+1])]
                    a, b, c, d = crop_box(relative, right-left, bottom-top)
                    box = a+left, b+top, c+left, d+top
                    if images is None:
                        images = [Image.frombytes('RGB', (w, h), buf, 'raw', 'BGR') for buf in history]
                    scores = predict([crop(im, box, size) for im in images])
                    if (len(scores) != len(LABELS) or any(not math.isfinite(p) or not 0 <= p <= 1 for p in scores)
                            or not math.isclose(sum(scores), 1, abs_tol=1e-5)):
                        raise ValueError('Invalid ViViT probabilities')
                    probs = dict(zip(LABELS, scores))
                    predictions.append({'track_id': tid, 'start_frame': start, 'end_frame': i,
                                        'start_s': times[start], 'end_s': times[i], 'crop_xyxy': list(box),
                                        'label': max(probs, key=probs.get), 'probabilities': probs,
                                        'drowning_score': probs['active_drowning']+probs['passive_drowning']})
            if process.stdout.read(1) or process.wait() != 0:
                raise ValueError('Source decode failed or frame count disagrees with watch analysis')
        finally:
            if process.poll() is None:
                process.kill()
                process.wait()
    return predictions


def match_truth(episode, manifest_path, settings, review, source, camera, variant):
    if not review.get('synthetic'):
        raise ValueError('Synthetic GT evaluation requires a watch run marked --synthetic')
    meta, rows = read_episode(episode)
    if meta.get('media_profile', 'video') != 'video':
        raise ValueError('GT evaluation requires the original episode video profile')
    manifest_path = manifest_path or episode.parent.parent/'manifest.json'
    manifest_hash = sha256(manifest_path)
    if manifest_hash != settings['manifest_sha256']:
        raise ValueError('Provide the exact checkpoint dataset manifest with --training-manifest')
    manifest = load_json(manifest_path)
    if manifest['splits'] != settings['splits'] or manifest.get('partial'):
        raise ValueError('Dataset splits disagree with the checkpoint')
    entries = manifest['episodes']
    eid, seed, config_hash = meta['episode_id'], meta['seed'], meta['config_sha256']
    if seed != meta['config']['seed'] or config_hash != digest(meta['config']):
        raise ValueError('Episode seed or configuration hash is invalid')
    overlaps = [e for e in entries if eid == e['episode_id'] or seed == e['seed'] or config_hash == e['config_sha256']]
    if overlaps:
        if (len(overlaps) != 1 or overlaps[0]['split'] != 'test' or eid not in settings['splits']['test']
                or (eid, seed, config_hash) != tuple(overlaps[0][k] for k in ('episode_id', 'seed', 'config_sha256'))
                or (episode/'episode.json').resolve() != artifact(manifest_path.parent, overlaps[0]['metadata'])):
            raise ValueError('Episode is not an exact held-out test split entry')
        split, condition = 'test', overlaps[0]['condition']
    else:
        split, condition = 'external_test', None
    stream = meta['videos'][camera][variant]
    if (source['sha256'] != stream['sha256'] or sha256(artifact(episode, stream['path'])) != stream['sha256']
            or review['size'] != stream['size']):
        raise ValueError('Watch video is not byte-identical to the reference camera stream')
    fps = meta['config']['fps']
    if len(rows) != meta['config']['frames'] or len(rows) != len(review['frames']) or any(
            r['frame'] != i or abs(r['timestamp_s']-i/fps) > 1e-9 or abs(f['t']-i/fps) > 2e-6
            for i, (r, f) in enumerate(zip(rows, review['frames']))):
        raise ValueError('GT frames do not align with watch timestamps')
    sx, sy = stream.get('bbox_scale', (1, 1))
    truth, labels = [], {}
    for row in rows:
        boxes = {}
        for actor in row['actors']:
            aid, label = actor['actor_id'], actor['label']
            if label not in LABELS or labels.setdefault(aid, label) != label:
                raise ValueError('GT labels must be fixed per actor')
            view = actor['views'][camera]
            if view['visible']:
                a, b, c, d = view['bbox_xyxy_px']
                boxes[aid] = a*sx, b*sy, c*sx, d*sy
        truth.append(boxes)
    provenance = {'episode_id': eid, 'seed': seed, 'split': split, 'condition': condition, 'camera': camera,
                  'variant': variant, 'training_manifest_sha256': manifest_hash,
                  'labels_sha256': sha256(artifact(episode, meta['labels']))}
    return truth, labels, provenance


def evaluate_predictions(predictions, confirmed, truth, labels, *, threshold):
    matches = []
    visible, tracked = Counter(), Counter()
    for tracks, actors in zip(confirmed, truth, strict=True):
        visible.update(actors.keys())
        selected, used = {}, set()
        pairs = sorted(((iou(box, gt), tid, aid) for tid, box in tracks.items() for aid, gt in actors.items()), reverse=True)
        for overlap, tid, aid in pairs:
            if overlap >= .5 and tid not in selected and aid not in used:
                selected[tid] = aid
                used.add(aid)
        tracked.update(used)
        matches.append(selected)

    linked, max_scores = [], {}
    binary = dict(tp=0, tn=0, fp=0, fn=0)
    for idx, pred in enumerate(predictions):
        start, end, tid = (pred[k] for k in ('start_frame', 'end_frame', 'track_id'))
        votes = Counter(f[tid] for f in matches[start:end+1] if tid in f)
        # Reject identity switches, and require at least half the window matched to one actor.
        if len(votes) != 1 or 2*sum(votes.values()) < end-start+1:
            continue
        aid, count = next(iter(votes.items()))
        score, label = pred['drowning_score'], labels[aid]
        expected, classified = label.endswith('_drowning'), score >= threshold
        binary[{(True, True): 'tp', (False, False): 'tn', (False, True): 'fp', (True, False): 'fn'}[expected, classified]] += 1
        max_scores[aid] = max(score, max_scores.get(aid, 0))
        linked.append({'prediction_index': idx, 'actor_id': aid, 'label': label,
                       'prediction': pred['label'], 'matched_frames': count})
    return {'scope': 'synthetic scoring only; track loss is not a classifier prediction',
            'match_iou': .5, 'min_matched_fraction': .5, 'matches': linked,
            'unmatched_predictions': len(predictions)-len(linked), 'clip_metrics': metrics(linked),
            'binary_clip_counts': binary,
            'actors': [{'actor_id': aid, 'label': label, 'visible_frames': visible[aid],
                        'matched_confirmed_frames': tracked[aid], 'max_drowning_score': max_scores.get(aid)}
                       for aid, label in sorted(labels.items())]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('watch', type=Path)
    parser.add_argument('--checkpoint', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--episode', type=Path, help='Optional synthetic reference episode for post-prediction evaluation')
    parser.add_argument('--training-manifest', type=Path, help='Exact training dataset manifest (default: episode dataset)')
    parser.add_argument('--camera', choices=CAMERAS, default='C-M')
    parser.add_argument('--variant', choices=('clean', 'degraded'), default='clean')
    parser.add_argument('--stride', type=int, default=8)
    parser.add_argument('--threshold', type=float, default=.5, help='Uncalibrated binary scoring cutoff')
    parser.add_argument('--device', choices=('cpu', 'cuda'), default='cpu')
    args = parser.parse_args()
    if args.stride < 1 or not 0 <= args.threshold <= 1:
        parser.error('Positive stride and threshold in [0, 1] required')
    try:
        video, source, review = read_watch(args.watch)
        predict, settings, checkpoint_hash, epoch = load_classifier(args.checkpoint, args.device)
        confirmed, roi = confirmed_frames(review)
        predictions = predict_windows(video, review, confirmed, roi, predict, frames=settings['frames'],
                                      size=settings['size'], stride=args.stride)
        verify_source(video, source)
        evaluation = None
        if args.episode:
            truth, labels, provenance = match_truth(args.episode, args.training_manifest, settings, review,
                                                   source, args.camera, args.variant)
            evaluation = evaluate_predictions(predictions, confirmed, truth, labels, threshold=args.threshold)
            evaluation.update(provenance)
        result = {'schema_version': 1, 'status': 'complete', 'source': source, 'synthetic': review['synthetic'],
                  'detector': review['detector'], 'zone': review['zone'],
                  'watch_review_sha256': sha256(args.watch/'review.json'),
                  'classifier': {'name': 'ViViT RGB', 'checkpoint_sha256': checkpoint_hash,
                                 'model_id': settings['model_id'], 'revision': settings['revision'],
                                 'backbone_sha256': settings['checkpoint_sha256'],
                                 'mode': settings['mode'], 'epoch': epoch, 'frames': settings['frames'],
                                 'size': settings['size'], 'stride': args.stride, 'threshold': args.threshold,
                                 'score': 'P(active_drowning) + P(passive_drowning)', 'calibrated': False,
                                 'max_drowning_score': max((p['drowning_score'] for p in predictions), default=None)},
                  'tracking': {'yolox_detections': sum(f['detections'] for f in review['frames']),
                               'confirmed_observations': sum(map(len, confirmed)),
                               'confirmed_tracks': len({tid for frame in confirmed for tid in frame}),
                               'lost_observations': sum(t['state'] == 'lost' for f in review['frames'] for t in f['tracks']),
                               'track_loss_events': len(review['events'])},
                  'predictions': predictions, 'evaluation': evaluation}
        dump(args.output, result)
        print(f'{args.output}: {len(predictions)} RGB predictions, {len(review["events"])} separate track-loss events')
    except (OSError, ValueError, TypeError, KeyError, RuntimeError, ImportError, subprocess.SubprocessError) as exc:
        parser.exit(1, f'Watch scoring: {exc}\n')


if __name__ == '__main__':
    main()
