"""Package a committed revision into a private Kaggle GPU script and start it.

Requires the Kaggle CLI with ~/.kaggle/access_token. Results: kaggle kernels output <user>/<slug> -p <dir>.
"""
import argparse
import base64
import hashlib
import io
import json
from pathlib import Path
import subprocess
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage', choices=('smoke', 'pilot', 'train', 'closeup', 'demo', 'detector', 'showcase', 'showcase-train'), required=True)
    p.add_argument('--slug', required=True, help='Kernel-Slug, z.B. ocean-sim-smoke')
    p.add_argument('--user', required=True, help='Kaggle-Benutzername')
    p.add_argument('--ref', default='HEAD', help='Git-Revision, die in das Skript gepackt wird')
    p.add_argument('--include', action='append', choices=('scripts/kaggle_runner.py', 'scripts/render_showcase.py', 'scripts/watch_video.py'), default=[],
                   help='Explizit freigegebene lokale Skriptdatei zum gepinnten Archiv hinzufügen')
    p.add_argument('--count', type=int, default=8)
    p.add_argument('--frames', type=int, default=18)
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
    a = p.parse_args()
    if a.stage == 'showcase-train' and not a.dataset:
        p.error('--dataset is required for showcase-train')
    if a.timeout is not None and a.timeout < 1:
        p.error('--timeout must be positive')
    commit = subprocess.check_output(['git', 'rev-parse', a.ref], cwd=ROOT, text=True).strip()
    archive = subprocess.check_output(['git', 'archive', '--format=zip', commit], cwd=ROOT)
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
            'dataset_sources': [a.dataset] if a.dataset else [], 'competition_sources': [], 'kernel_sources': []}), encoding='utf-8')
        cap = ['--timeout', str(a.timeout)] if a.timeout else []
        subprocess.run(['kaggle', 'kernels', 'push', '-p', str(folder), '--accelerator', a.accelerator, *cap], check=True)
    print(f'Gestartet: {a.user}/{a.slug} @ {commit[:7]} ({job})')


if __name__ == '__main__':
    main()
