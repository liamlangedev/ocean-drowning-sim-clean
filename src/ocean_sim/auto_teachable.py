"""Automatic stand-in for the manual Teachable Machine step.

Same recipe as Teachable Machine's standard image model: a frozen pretrained image backbone, a small
trainable head (dense 100 → softmax, Adam, lr 0.001, 50 epochs, batch 16), trained only on the exported
`train/` images. Predictions are written in the manual CSV format and scored with `teachable.evaluate`, so a
later manual browser run can be compared 1:1. Backbone: DINOv2-small (Apache-2.0) instead of MobileNet,
whose Hugging Face checkpoints carry an unclear `other` licence.
"""
import argparse
import csv
import json
from pathlib import Path
import random
import time

from PIL import Image

from .config import LABELS, dump
from .episode import artifact, sha256
from .teachable import evaluate

MODEL = 'facebook/dinov2-small'
REVISION = 'ed25f3a31f01632728cabb09d1542f84ab7b0056'
LICENSE = 'Apache-2.0 (Modellkarte facebook/dinov2-small)'


def fit(package, *, device='auto', epochs=50, batch=16, lr=1e-3, hidden=100, seed=42):
    """Train the head on the exported train images. Returns everything needed to predict and to report."""
    import torch
    from transformers import AutoImageProcessor, AutoModel

    package = Path(package).resolve()
    meta = json.loads(artifact(package, 'examples.json').read_text(encoding='utf-8'))
    rows = {s: [r for r in meta['examples'] if r['split'] == s] for s in ('train', 'val', 'test')}
    dev = torch.device('cuda' if device == 'auto' and torch.cuda.is_available() else ('cpu' if device == 'auto' else device))
    torch.manual_seed(seed)
    started = time.perf_counter()
    processor = AutoImageProcessor.from_pretrained(MODEL, revision=REVISION)
    backbone = AutoModel.from_pretrained(MODEL, revision=REVISION).eval().to(dev)
    for parameter in backbone.parameters():
        parameter.requires_grad_(False)

    @torch.no_grad()
    def embed(images):
        out = []
        for i in range(0, len(images), 32):
            inputs = processor(images=images[i:i+32], return_tensors='pt').to(dev)
            out.append(backbone(**inputs).pooler_output.float().cpu())
        return torch.cat(out)

    def load(items):
        images = []
        for r in items:
            with Image.open(artifact(package, r['path'])) as image:
                images.append(image.convert('RGB'))
        return images

    features = {s: embed(load(items)) for s, items in rows.items()}
    y = torch.tensor([LABELS.index(r['label']) for r in rows['train']])
    head = torch.nn.Sequential(torch.nn.Linear(features['train'].shape[1], hidden), torch.nn.ReLU(),
                               torch.nn.Linear(hidden, len(LABELS)))
    optimizer = torch.optim.Adam(head.parameters(), lr=lr)
    order = list(range(len(y)))
    rng = random.Random(seed)
    curve = []
    for epoch in range(1, epochs+1):
        rng.shuffle(order)
        total = 0.0
        for i in range(0, len(order), batch):
            idx = order[i:i+batch]
            loss = torch.nn.functional.cross_entropy(head(features['train'][idx]), y[idx])
            optimizer.zero_grad()
            loss.backward()
            optimizer.step()
            total += loss.item()*len(idx)
        curve.append({'epoch': epoch, 'train_loss': total/len(order)})
    settings = {'backbone': MODEL, 'revision': REVISION, 'license': LICENSE, 'frozen_backbone': True,
                'head': f'dense {hidden} relu → softmax {len(LABELS)}', 'optimizer': 'Adam', 'lr': lr, 'epochs': epochs,
                'batch': batch, 'seed': seed, 'device': str(dev), 'train_images': len(rows['train']),
                'class_counts': meta['class_counts'], 'examples_sha256': sha256(package/'examples.json'),
                'dataset_manifest_sha256': meta['dataset_manifest_sha256'],
                'seconds': round(time.perf_counter()-started, 1), 'torch': torch.__version__}
    return {'torch': torch, 'embed': embed, 'head': head, 'rows': rows, 'features': features, 'settings': settings,
            'curve': curve, 'package': package}


def run(package, output, **options):
    model = fit(package, **options)
    torch, head, rows, package = model['torch'], model['head'], model['rows'], model['package']
    output = Path(output)
    output.mkdir(parents=True, exist_ok=True)
    reports = {}
    with torch.no_grad():
        for split in ('val', 'test'):
            predicted = head(model['features'][split]).argmax(1).tolist()
            path = output/f'{split}-predictions.csv'
            with path.open('w', encoding='utf-8', newline='') as stream:
                writer = csv.writer(stream)
                writer.writerow(['example_id', 'prediction'])
                writer.writerows((r['example_id'], LABELS[k]) for r, k in zip(rows[split], predicted))
            reports[split] = {**evaluate(package, path, split),
                              'scope': 'automatische Bildbaseline nach Teachable-Machine-Rezept; Top-1-Klassen'}
    dump(output/'results.json', {'settings': model['settings'], 'training': model['curve'], 'reports': reports,
                                 'notes': ['Ersetzt vorläufig den manuellen Browserlauf; der manuelle Lauf kann dieselben CSVs nutzen.',
                                           'Einzelbilder ohne zeitlichen Kontext; synthetische Klassen, keine Diagnose.']})
    return reports


def predict_tracks(package, episodes, output, camera='C-M', **options):
    """Class probabilities for every visible person in every frame of the given episode folders (same crop as the export)."""
    from .clips import crop, decoded, water_crop_box
    from .episode import read_episode

    model = fit(package, **options)
    torch, head = model['torch'], model['head']
    result = {}
    for folder in episodes:
        folder = Path(folder)
        meta, rows = read_episode(folder)
        video = meta['videos'][camera]['clean']
        w, h = video['size']
        data = decoded(folder/video['path'], w, h, len(rows))
        step = w*h*3
        crops, keys = [], []
        for row in rows:
            frame = None
            for actor in row['actors']:
                box = water_crop_box([actor['views'][camera]['bbox_xyxy_px']], meta, camera, padding=2.8)
                if box is None:
                    continue
                if frame is None:
                    frame = Image.frombytes('RGB', (w, h), data[row['frame']*step:(row['frame']+1)*step])
                crops.append(crop(frame, box, 224))
                keys.append((row['frame'], actor['actor_id']))
        frames = [{} for _ in rows]
        if crops:
            with torch.no_grad():
                probabilities = torch.softmax(head(model['embed'](crops)), 1).tolist()
            for (index, actor_id), probs in zip(keys, probabilities):
                frames[index][actor_id] = [round(p, 4) for p in probs]
        result[meta['episode_id']] = frames
    output = Path(output)
    output.parent.mkdir(parents=True, exist_ok=True)
    dump(output, {'labels': LABELS, 'camera': camera, 'settings': model['settings'], 'episodes': result,
                  'notes': ['Einzelbild-Wahrscheinlichkeiten pro sichtbarer Person; Trainings-Episoden sind dem Modell bekannt.']})
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('package', type=Path, help='Ordner aus `teachable prepare` (enthält examples.json)')
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--device', choices=('auto', 'cpu', 'cuda'), default='auto')
    p.add_argument('--epochs', type=int, default=50)
    p.add_argument('--tracks', type=Path, nargs='+', help='Episodenordner: schreibt Wahrscheinlichkeiten je Frame und Person nach --output (JSON)')
    a = p.parse_args()
    if a.tracks:
        result = predict_tracks(a.package, a.tracks, a.output, device=a.device, epochs=a.epochs)
        print(json.dumps({k: sum(len(f) for f in v) for k, v in result.items()}))
        return
    reports = run(a.package, a.output, device=a.device, epochs=a.epochs)
    print(json.dumps({s: r['clip_metrics']['macro_f1'] for s, r in reports.items()}))


if __name__ == '__main__':
    main()
