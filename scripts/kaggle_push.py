"""Package a committed revision into a private Kaggle GPU script and start it.

Requires the Kaggle CLI with ~/.kaggle/access_token. Results: kaggle kernels output <user>/<slug> -p <dir>.
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def validate_quality_options(recipe, frames, samples, width):
    path = Path(recipe)
    if path.is_absolute() or '..' in path.parts or not path.parts or not path.as_posix().startswith('configs/'):
        raise ValueError('recipe must be project-relative beneath configs/')
    if not (1 <= frames <= 12 and 1 <= samples <= 8 and width in (640, 960, 1280)):
        raise ValueError('quality preview bounds: frames 1..12, samples 1..8, width 640/960/1280')
    return path.as_posix()


def verify_asset_bundle(root):
    """Require a single self-contained .blend and a strict hash-verified registry."""
    root = Path(root).resolve()
    registry = root/'registry.json'
    try:
        data = json.loads(registry.read_text(encoding='utf-8'))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError('asset bundle requires registry.json') from exc
    if not isinstance(data, dict) or set(data) != {'schema_version', 'assets'} or data['schema_version'] != 1:
        raise ValueError('asset registry schema must be version 1')
    assets = data['assets']
    if not isinstance(assets, list) or len(assets) != 1:
        raise ValueError('asset registry must contain exactly one self-contained asset')
    entry = assets[0]
    if not isinstance(entry, dict) or set(entry) != {'id', 'source', 'license_id', 'path', 'sha256'}:
        raise ValueError('asset registry entry has unexpected fields (external dependencies are forbidden)')
    if any(not isinstance(entry[k], str) or not entry[k].strip() for k in entry):
        raise ValueError('invalid asset registry values')
    rel = Path(entry['path'])
    path = (root/rel).resolve()
    if rel.is_absolute() or '..' in rel.parts or not path.is_relative_to(root) or path.suffix != '.blend' or not path.is_file() or not path.stat().st_size:
        raise ValueError('asset bundle must contain one safe .blend')
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if entry['sha256'] != digest:
        raise ValueError('asset .blend SHA-256 mismatch')
    return {'asset_id': entry['id'], 'asset_sha256': digest, 'entry': entry}


def _read_kaggle_dataset_metadata(dataset_id):
    """Fetch Kaggle's metadata JSON without changing the remote dataset."""
    try:
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(['kaggle', 'datasets', 'metadata', dataset_id, '-p', tmp],
                           check=True, timeout=60, capture_output=True, text=True)
            return json.loads((Path(tmp)/'dataset-metadata.json').read_text(encoding='utf-8'))
    except (OSError, UnicodeError, subprocess.SubprocessError, json.JSONDecodeError) as exc:
        raise ValueError(f'could not verify Kaggle dataset metadata for {dataset_id}') from exc


def verify_private_dataset(dataset_id):
    """Require exact owner/slug match and an explicitly private dataset."""
    owner, slug = dataset_id.split('/', 1)
    metadata = _read_kaggle_dataset_metadata(dataset_id)
    info = metadata.get('info') if isinstance(metadata, dict) else None
    if (not isinstance(info, dict) or info.get('datasetSlug') != slug
            or info.get('ownerUser') != owner or info.get('isPrivate') is not True):
        raise ValueError(f'Kaggle dataset must exist, match {dataset_id}, and be explicitly private')


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage', choices=('smoke', 'pilot', 'train', 'closeup', 'demo', 'detector', 'showcase', 'showcase-train', 'quality'), required=True)
    p.add_argument('--slug', required=True, help='Kernel-Slug, z.B. ocean-sim-smoke')
    p.add_argument('--user', required=True, help='Kaggle-Benutzername')
    p.add_argument('--ref', default='HEAD', help='Git-Revision, die in das Skript gepackt wird')
    p.add_argument('--include', action='append', choices=('scripts/kaggle_runner.py', 'scripts/render_showcase.py', 'scripts/watch_video.py'), default=[],
                   help='Explizit freigegebene lokale Skriptdatei zum gepinnten Archiv hinzufügen')
    p.add_argument('--count', type=int, default=8)
    p.add_argument('--frames', type=int, default=None)
    p.add_argument('--samples', type=int, default=8)
    p.add_argument('--seed-start', type=int, default=200)
    p.add_argument('--train', action='store_true')
    p.add_argument('--epochs', type=int, default=4)
    p.add_argument('--batch', type=int, default=4)
    p.add_argument('--accelerator', default='NvidiaTeslaT4')
    p.add_argument('--timeout', type=int, help='Kaggle-Laufzeitlimit in Sekunden')
    p.add_argument('--dataset', help='Privates Kaggle-Dataset <user>/<slug> mit vorgerendertem Pilot (Stage train)')
    p.add_argument('--split-digest', help='Stage detector: expected `ocean_sim.real` split fingerprint')
    p.add_argument('--tile-step', type=int, default=10, help='Stage detector: every n-th train frame becomes tiles')
    p.add_argument('--closeups', help='Stage closeup: EPISODE=x0,y0,x1,y1;EPISODE=… (siehe build_deck.py --regions)')
    p.add_argument('--recipe', help='Quality: explicit project-relative render recipe')
    p.add_argument('--asset-bundle', type=Path, help='Private mounted dataset directory containing registry.json and one .blend')
    p.add_argument('--asset-dataset', help='Optional Kaggle dataset id, e.g. user/slug; required for submission')
    p.add_argument('--width', type=int, choices=(640, 960, 1280), default=1280)
    p.add_argument('--prepare', type=Path, help='Prepare kernel files locally only; never push')
    a = p.parse_args(argv)
    if a.frames is None:
        a.frames = 12 if a.stage == 'quality' else 18
    recipe, asset = None, None
    if a.stage == 'quality':
        if not a.recipe or not a.asset_bundle:
            p.error('quality requires --recipe and --asset-bundle')
        try:
            recipe = validate_quality_options(a.recipe, a.frames, a.samples, a.width)
            asset = verify_asset_bundle(a.asset_bundle)
        except (OSError, ValueError) as exc:
            p.error(str(exc))
        if not a.prepare and not a.asset_dataset:
            p.error('quality submission requires --asset-dataset; use --prepare for offline preparation')
        if a.asset_dataset and not re.fullmatch(r'[a-z0-9_-]+/[a-z0-9_-]+', a.asset_dataset):
            p.error('--asset-dataset must be a Kaggle user/slug')
        a.timeout = 600 if a.timeout is None else a.timeout
        if not 1 <= a.timeout <= 900:
            p.error('quality job timeout must be in [1, 900] seconds')
        if a.include or a.train or a.dataset:
            p.error('quality uses a committed revision and --asset-dataset only; no overrides or training')
    if a.stage == 'showcase-train' and not a.dataset:
        p.error('--dataset is required for showcase-train')
    if a.timeout is not None and a.timeout < 1:
        p.error('--timeout must be positive')
    commit = subprocess.check_output(['git', 'rev-parse', '--verify', '--end-of-options', a.ref+'^{commit}'], cwd=ROOT, text=True).strip()
    archive = subprocess.check_output(['git', 'archive', '--format=zip', commit], cwd=ROOT)
    if a.stage == 'quality':
        assert recipe is not None and asset is not None
        try:
            with zipfile.ZipFile(io.BytesIO(archive)) as snapshot:
                config = json.loads(snapshot.read(recipe))
                if 'def quality_stage(blender, job):' not in snapshot.read('scripts/kaggle_runner.py').decode('utf-8'):
                    raise ValueError('revision does not contain the quality runner')
            if config['human_asset_id'] != asset['asset_id'] or config['quality_approved'] is not False:
                raise ValueError('quality preview requires the matching asset id and an unapproved recipe')
        except (KeyError, TypeError, ValueError) as exc:
            p.error(f'invalid committed recipe: {exc}')
    if a.include:
        snapshot = io.BytesIO()
        with zipfile.ZipFile(io.BytesIO(archive)) as original, zipfile.ZipFile(snapshot, 'w', zipfile.ZIP_DEFLATED) as bundled:
            for entry in original.infolist():
                if entry.filename not in a.include:
                    bundled.writestr(entry, original.read(entry))
            for name in sorted(set(a.include)):
                bundled.writestr(name, (ROOT/name).read_bytes())
        archive = snapshot.getvalue()
    job = {'stage': a.stage, 'commit': commit, 'count': a.count, 'frames': a.frames, 'samples': a.samples,
           'seed_start': a.seed_start, 'train': a.train or a.stage == 'showcase-train', 'epochs': a.epochs, 'batch': a.batch,
           'source_sha256': hashlib.sha256(archive).hexdigest()}
    if a.stage == 'quality' and asset:
        job.update(recipe=recipe, frames=a.frames, samples=a.samples, width=a.width,
                   asset=asset, asset_dataset=a.asset_dataset or None)
    if a.stage == 'detector':
        if not a.split_digest:
            p.error('--split-digest is required for the detector stage')
        job.update(split_digest=a.split_digest, tile_step=a.tile_step, train=True)
    if a.closeups:
        job['closeups'] = dict(item.split('=') for item in a.closeups.split(';'))
    with zipfile.ZipFile(io.BytesIO(archive)) as snapshot:
        runner = snapshot.read('scripts/kaggle_runner.py').decode('utf-8')
    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        (folder/'kernel.py').write_text(f'JOB = {json.dumps(job)!r}\nimport json as _j\nJOB = _j.loads(JOB)\n'
                                        f'SRC_B64 = {base64.b64encode(archive).decode()!r}\n' + runner, encoding='utf-8')
        (folder/'kernel-metadata.json').write_text(json.dumps({
            'id': f'{a.user}/{a.slug}', 'title': a.slug, 'code_file': 'kernel.py', 'language': 'python',
            'kernel_type': 'script', 'is_private': True, 'enable_gpu': True, 'enable_internet': True,
            'dataset_sources': ([a.asset_dataset] if a.stage == 'quality' and a.asset_dataset else ([a.dataset] if a.dataset else [])),
            'competition_sources': [], 'kernel_sources': []}), encoding='utf-8')
        if a.prepare:
            a.prepare.mkdir(parents=True, exist_ok=False)
            shutil.copy2(folder/'kernel.py', a.prepare/'kernel.py')
            shutil.copy2(folder/'kernel-metadata.json', a.prepare/'kernel-metadata.json')
            print(f'Prepared offline: {a.prepare.resolve()} (no Kaggle command invoked)')
            return
        if a.stage == 'quality':
            try:
                verify_private_dataset(a.asset_dataset)
            except ValueError as exc:
                p.error(str(exc))
        cap = ['--timeout', str(a.timeout)] if a.timeout else []
        subprocess.run(['kaggle', 'kernels', 'push', '-p', str(folder), '--accelerator', a.accelerator, *cap], check=True)
    print(f'Gestartet: {a.user}/{a.slug} @ {commit[:7]} ({job})')


if __name__ == '__main__':
    main()
