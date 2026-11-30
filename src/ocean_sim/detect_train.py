"""Fine-tune the person detector on real data (`ocean_sim.real` format), roadmap 7.3.

Training uses square tiles cut at native resolution (the same scale the tiled detector sees at inference), so
small people are not downscaled away. Tiles are exported once as JPEG with COCO boxes; training is resumable
from the last finished epoch. Evaluation reuses `ocean_sim.detect` (threshold on val, report on test).
"""
import argparse
import hashlib
import json
from pathlib import Path
import random
import time

from PIL import Image

from .config import dump
from .detect import MODEL, REVISION
from .episode import sha256
from .real import frames, read_labels

PERSON = 0  # COCO `person` in the pretrained RT-DETR label space; the head is kept, only this class is trained


def rng_for(seed, *parts):
    return random.Random(int(hashlib.sha256(':'.join(map(str, (seed, *parts))).encode()).hexdigest()[:16], 16))


def clip_boxes(boxes, x, y, size, min_visible=.5):
    """Boxes (frame xyxy) → tile xywh, keeping those with at least `min_visible` of their area inside the tile."""
    out = []
    for x0, y0, x1, y1 in boxes:
        cx0, cy0, cx1, cy1 = max(x0, x), max(y0, y), min(x1, x+size), min(y1, y+size)
        if cx1 <= cx0 or cy1 <= cy0:
            continue
        if (cx1-cx0)*(cy1-cy0) < min_visible*(x1-x0)*(y1-y0):
            continue
        out.append([round(cx0-x, 2), round(cy0-y, 2), round(cx1-cx0, 2), round(cy1-cy0, 2)])
    return out


def tile_origins(boxes, width, height, size, per_frame, negatives, rng):
    """Tile corners for one frame: around randomly chosen people (person anywhere in the tile), or one random
    background tile with probability `negatives` when the frame has nobody."""
    def place(lo, hi, extent, length):
        # tile start so that [lo, hi] lies inside [start, start+size] and the tile stays in the frame
        a, b = max(0, hi-size), min(lo, length-size)
        return int(rng.uniform(a, b)) if b >= a else int(max(0, min(length-size, (lo+hi-size)/2)))
    if not boxes:
        return [(rng.randint(0, max(0, width-size)), rng.randint(0, max(0, height-size)))] if rng.random() < negatives else []
    chosen = rng.sample(boxes, min(per_frame, len(boxes)))
    return [(place(b[0], b[2], size, width), place(b[1], b[3], size, height)) for b in chosen]


def export_tiles(root, output, split='train', step=10, size=640, per_frame=2, negatives=.3, seed=0, quality=95):
    root, output = Path(root), Path(output)
    manifest = json.loads((root/'manifest.json').read_text(encoding='utf-8'))
    (output/'images').mkdir(parents=True, exist_ok=True)
    images, annotations = [], []
    for name in sorted(n for n, v in manifest['videos'].items() if v['split'] == split):
        v = manifest['videos'][name]
        labels = read_labels(root, v)
        w, h = v['size']
        plans = {}
        for i in range(0, v['frames'], step):
            boxes = [b['xyxy'] for b in labels[i]['boxes']]
            origins = tile_origins(boxes, w, h, size, per_frame, negatives, rng_for(seed, name, i))
            if origins:
                plans[i] = (boxes, origins)
        for index, image in frames(v['path'], v['size'], list(plans)):
            boxes, origins = plans[index]
            for k, (x, y) in enumerate(origins):
                file = f'{name}_{index:06d}_{k}.jpg'
                image.crop((x, y, x+size, y+size)).save(output/'images'/file, quality=quality)
                images.append({'id': len(images)+1, 'file_name': file, 'width': size, 'height': size,
                               'video': name, 'frame': index, 'origin': [x, y]})
                for box in clip_boxes(boxes, x, y, size):
                    annotations.append({'id': len(annotations)+1, 'image_id': len(images), 'category_id': PERSON,
                                        'bbox': box, 'area': round(box[2]*box[3], 2), 'iscrowd': 0})
    coco = {'images': images, 'annotations': annotations, 'categories': [{'id': PERSON, 'name': 'person'}],
            'info': {'source_manifest_sha256': sha256(root/'manifest.json'), 'split': split, 'step': step, 'tile_px': size,
                     'per_frame': per_frame, 'negatives': negatives, 'seed': seed, 'jpeg_quality': quality}}
    dump(output/'annotations.json', coco)
    return {'tiles': len(images), 'boxes': len(annotations),
            'empty_tiles': len(images)-len({a['image_id'] for a in annotations})}


def train(tiles, output, *, epochs=6, batch=8, lr=1e-4, backbone_lr=1e-5, device='auto', resume=False, seed=0, workers=4):
    import torch
    from transformers import AutoImageProcessor, AutoModelForObjectDetection

    tiles, output = Path(tiles), Path(output)
    output.mkdir(parents=True, exist_ok=True)
    coco = json.loads((tiles/'annotations.json').read_text(encoding='utf-8'))
    by_image = {}
    for a in coco['annotations']:
        by_image.setdefault(a['image_id'], []).append(a)
    items = [(im, by_image.get(im['id'], [])) for im in coco['images']]
    dev = torch.device('cuda' if device == 'auto' and torch.cuda.is_available() else ('cpu' if device == 'auto' else device))
    torch.manual_seed(seed)
    size = coco['info']['tile_px']
    processor = AutoImageProcessor.from_pretrained(MODEL, revision=REVISION, size={'height': size, 'width': size})
    model = AutoModelForObjectDetection.from_pretrained(MODEL, revision=REVISION).to(dev)

    class Tiles(torch.utils.data.Dataset):
        def __len__(self):
            return len(items)

        def __getitem__(self, k):
            im, anns = items[k]
            image = Image.open(tiles/'images'/im['file_name']).convert('RGB')
            boxes = [list(a['bbox']) for a in anns]
            r = random.Random(seed*1_000_003 + k + 7919*epoch_now[0])
            if r.random() < .5:  # horizontal flip
                image = image.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
                boxes = [[size-x-w, y, w, h] for x, y, w, h in boxes]
            if r.random() < .5:  # vertical flip: valid for top-down drone views only
                image = image.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
                boxes = [[x, size-y-h, w, h] for x, y, w, h in boxes]
            target = {'image_id': im['id'], 'annotations': [{'bbox': b, 'category_id': PERSON, 'area': b[2]*b[3], 'iscrowd': 0} for b in boxes]}
            enc = processor(images=image, annotations=target, return_tensors='pt')
            return enc['pixel_values'][0], enc['labels'][0]

    def collate(batch_items):
        return torch.stack([p for p, _ in batch_items]), [l for _, l in batch_items]

    epoch_now = [0]
    backbone = [p for n, p in model.named_parameters() if 'backbone' in n]
    rest = [p for n, p in model.named_parameters() if 'backbone' not in n]
    optimizer = torch.optim.AdamW([{'params': backbone, 'lr': backbone_lr}, {'params': rest, 'lr': lr}], weight_decay=1e-4)
    scaler = torch.amp.GradScaler('cuda', enabled=dev.type == 'cuda')
    state_path, curve, start = output/'train-state.pt', [], 1
    if resume and state_path.exists():
        state = torch.load(state_path, map_location=dev, weights_only=False)
        model.load_state_dict(state['model'])
        optimizer.load_state_dict(state['optimizer'])
        scaler.load_state_dict(state['scaler'])
        curve, start = state['curve'], state['epoch']+1
    started = time.perf_counter()
    for epoch in range(start, epochs+1):
        epoch_now[0] = epoch
        loader = torch.utils.data.DataLoader(Tiles(), batch_size=batch, shuffle=True, num_workers=workers, collate_fn=collate,
                                             generator=torch.Generator().manual_seed(seed+epoch), drop_last=True)
        model.train()
        total, steps, t0 = 0.0, 0, time.perf_counter()
        for pixels, labels in loader:
            pixels = pixels.to(dev)
            labels = [{k: v.to(dev) for k, v in l.items()} for l in labels]
            with torch.autocast(dev.type, dtype=torch.float16, enabled=dev.type == 'cuda'):
                loss = model(pixel_values=pixels, labels=labels).loss
            optimizer.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(optimizer)
            torch.nn.utils.clip_grad_norm_(model.parameters(), .1)
            scaler.step(optimizer)
            scaler.update()
            total += loss.item()
            steps += 1
        curve.append({'epoch': epoch, 'train_loss': round(total/max(1, steps), 5), 'steps': steps,
                      'seconds': round(time.perf_counter()-t0, 1)})
        print(json.dumps(curve[-1]), flush=True)
        torch.save({'model': model.state_dict(), 'optimizer': optimizer.state_dict(), 'scaler': scaler.state_dict(),
                    'curve': curve, 'epoch': epoch}, state_path)
    model.save_pretrained(output/'model')
    processor.save_pretrained(output/'model')
    weights = next((output/'model').glob('*.safetensors'))
    report = {'base_model': MODEL, 'base_revision': REVISION, 'trained_class': 'person (COCO id 0), 80-class head kept',
              'tiles': str(tiles), 'tiles_info': coco['info'], 'train_tiles': len(items), 'epochs': epochs, 'batch': batch,
              'lr': lr, 'backbone_lr': backbone_lr, 'optimizer': 'AdamW wd 1e-4, grad clip 0.1, fp16 autocast on CUDA',
              'augmentation': 'horizontal + vertical flip', 'device': str(dev), 'seed': seed, 'curve': curve,
              'weights_sha256': sha256(weights), 'seconds': round(time.perf_counter()-started, 1), 'torch': torch.__version__}
    dump(output/'train-report.json', report)
    return report


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command', required=True)
    e = sub.add_parser('export')
    e.add_argument('root', type=Path)
    e.add_argument('--output', type=Path, required=True)
    e.add_argument('--split', default='train')
    e.add_argument('--step', type=int, default=10)
    e.add_argument('--size', type=int, default=640)
    e.add_argument('--per-frame', type=int, default=2)
    e.add_argument('--negatives', type=float, default=.3)
    t = sub.add_parser('train')
    t.add_argument('tiles', type=Path)
    t.add_argument('--output', type=Path, required=True)
    t.add_argument('--epochs', type=int, default=6)
    t.add_argument('--batch', type=int, default=8)
    t.add_argument('--lr', type=float, default=1e-4)
    t.add_argument('--device', default='auto')
    t.add_argument('--resume', action='store_true')
    t.add_argument('--workers', type=int, default=4)
    a = p.parse_args()
    if a.command == 'export':
        print(json.dumps(export_tiles(a.root, a.output, a.split, a.step, a.size, a.per_frame, a.negatives)))
    else:
        report = train(a.tiles, a.output, epochs=a.epochs, batch=a.batch, lr=a.lr, device=a.device, resume=a.resume, workers=a.workers)
        print(json.dumps({k: report[k] for k in ('train_tiles', 'epochs', 'seconds', 'weights_sha256')}))


if __name__ == '__main__':
    main()
