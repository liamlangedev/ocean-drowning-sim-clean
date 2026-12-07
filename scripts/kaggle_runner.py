"""Runs inside a private Kaggle GPU session. The launcher prepends JOB and SRC_B64 (zipped git commit)."""
import base64
import hashlib
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import zipfile

OUT = Path('/kaggle/working')
CODE = Path('/tmp/ocean-drowning-sim')
TOOLS = Path('/tmp/ocean-tools')
LOG = OUT/'job-log.jsonl'


def note(step, **data):
    row = {'t': round(time.time(), 1), 'step': step, **data}
    print(json.dumps(row), flush=True)
    with LOG.open('a') as stream:
        stream.write(json.dumps(row)+'\n')


def sh(*args, env=None, check=True):
    started = time.perf_counter()
    result = subprocess.run([str(a) for a in args], cwd=CODE, env={**os.environ, 'PYTHONPATH': str(CODE/'src'), **(env or {})},
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    tail = result.stdout[-4000:]
    note('run', cmd=' '.join(map(str, args))[:300], code=result.returncode, seconds=round(time.perf_counter()-started, 1), tail=tail)
    if check and result.returncode:
        raise SystemExit(f'Fehlgeschlagen: {args}')
    return result.stdout


def setup():
    OUT.mkdir(parents=True, exist_ok=True)
    shutil.rmtree(CODE, ignore_errors=True)
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(SRC_B64))) as archive:  # noqa: F821
        archive.extractall(CODE)
    note('job', **JOB)  # noqa: F821
    info = sh('bash', '-c', 'nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader 2>&1; ls /dev/nvidia* 2>&1; '
              'nproc; free -g | head -2; python --version; which ffmpeg || true', check=False)
    if 'NVIDIA' not in info.upper() or 'not found' in info.split('\n')[0]:
        note('no_gpu', hint='Kein NVIDIA-Gerät: Kaggle-Konto telefonisch verifizieren und Accelerator (GPU T4 x2) wählen')
        if JOB['stage'] != 'cpu-check':  # noqa: F821
            raise SystemExit('Keine GPU in dieser Kaggle-Session')
    sh('bash', '-c', 'apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y ffmpeg libxi6 libxxf86vm1 libxfixes3 libxrender1 '
       'libgl1 libegl1 libxkbcommon0 libsm6 >/dev/null 2>&1; ffmpeg -version | head -1', check=False)
    if JOB.get('train'):  # noqa: F821
        sh(sys.executable, '-m', 'pip', 'install', '-q', 'transformers==4.57.6', check=False)
        sh(sys.executable, '-c', 'import torch, transformers; print(torch.__version__, torch.cuda.is_available(), transformers.__version__)')
    if JOB['stage'] in ('train', 'showcase-train', 'detector'):  # noqa: F821
        return None
    return sh(sys.executable, '-m', 'ocean_sim.install_blender', '--directory', TOOLS).strip().splitlines()[-1]


ZENODO = 'https://zenodo.org/records/5996890/files/'


def fetch(name, md5, target):
    """Resumable Zenodo download with stall detection; verified against the published MD5."""
    path = target/name
    script = (f'for i in $(seq 1 300); do curl -sSL --fail -C - --speed-limit 20000 --speed-time 45 --connect-timeout 30 '
              f'-o "{path}" "{ZENODO}{name}?download=1" && break; sleep 15; done; md5sum "{path}"')
    out = sh('bash', '-c', script)
    if md5 not in out:
        raise SystemExit(f'MD5 mismatch for {name}: {out[-200:]}')
    return path


def detector_stage():
    """Roadmap 7.3: MOBDrone from Zenodo → same index/split as locally → tiles → fine-tune → evaluate."""
    py = sys.executable
    from_src = {'PYTHONPATH': str(CODE/'src')}
    raw = Path('/tmp/mobdrone')
    (raw/'videos').mkdir(parents=True, exist_ok=True)
    sys.path.insert(0, str(CODE/'src'))
    from ocean_sim.real import SOURCES
    md5 = SOURCES['mobdrone']['files_md5']
    archive = fetch('MOBDrone_videos.zip', md5['MOBDrone_videos.zip'], raw)
    coco = fetch('annotations_person_coco_classes.json', md5['annotations_person_coco_classes.json'], raw)
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            if not info.is_dir():
                with z.open(info) as src, open(raw/'videos'/Path(info.filename).name, 'wb') as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
    archive.unlink()
    index = raw/'index'
    sh(py, '-m', 'ocean_sim.real', 'ingest', '--annotations', coco, '--videos', raw/'videos', '--output', index, '--no-hash')
    out = sh(py, '-m', 'ocean_sim.real', 'validate', index)
    if JOB['split_digest'] not in out:  # noqa: F821
        raise SystemExit('Split differs from the local index; refusing to train')
    sh(py, '-m', 'ocean_sim.detect_train', 'export', index, '--output', Path('/tmp/tiles'), '--step', JOB['tile_step'])  # noqa: F821
    run = OUT/'detector'
    sh(py, '-m', 'ocean_sim.detect_train', 'train', Path('/tmp/tiles'), '--output', run, '--epochs', JOB['epochs'],  # noqa: F821
       '--batch', JOB['batch'], '--device', 'cuda')  # noqa: F821
    (run/'train-state.pt').unlink(missing_ok=True)  # resume state only; the exported model folder stays
    evals = {'finetuned-tiled640': ['--model', run/'model', '--tile', 640], 'finetuned-full640': ['--model', run/'model'],
             'zeroshot-tiled640': ['--tile', 640], 'zeroshot-full640': []}
    for name, extra in evals.items():
        sh(py, '-m', 'ocean_sim.detect', index, '--output', OUT/'eval'/name, '--device', 'cuda', '--batch', 8, *extra)
    shutil.copy(index/'manifest.json', OUT/'mobdrone-manifest.json')


def mount_quality_asset(code, data, job):
    """Materialize the registered asset without rewriting the committed recipe."""
    recipe = json.loads((code/job['recipe']).read_text(encoding='utf-8'))
    registry_rel = Path(recipe['human_registry'])
    expected = job['asset']['entry']
    if (registry_rel.is_absolute() or registry_rel.parts[:1] != ('outputs',)
            or '..' in registry_rel.parts or recipe['human_asset_id'] != expected['id']
            or recipe['quality_approved'] is not False):
        raise ValueError('unsafe registry path or mismatched quality recipe')
    registry_target = (code/registry_rel).resolve()
    if not registry_target.is_relative_to(code.resolve()):
        raise ValueError('registry resolves outside source tree')
    for registry in sorted(data.rglob('registry.json')):
        try:
            payload = json.loads(registry.read_text(encoding='utf-8'))
            if set(payload) != {'schema_version', 'assets'} or payload['schema_version'] != 1 or len(payload['assets']) != 1:
                continue
            entry = payload['assets'][0]
            if set(entry) != set(expected) or any(entry[k] != expected[k] for k in expected if k != 'path'):
                continue
            rel = Path(entry['path'])
            asset_path = (registry.parent/rel).resolve()
            if (rel.is_absolute() or '..' in rel.parts or asset_path.suffix != '.blend'
                    or not asset_path.is_relative_to(registry.parent.resolve()) or not asset_path.is_relative_to(data.resolve())):
                continue
            with asset_path.open('rb') as stream:
                digest = hashlib.file_digest(stream, 'sha256').hexdigest()
            if digest != job['asset']['asset_sha256']:
                continue
            break
        except (OSError, ValueError, KeyError, TypeError):
            continue
    else:
        raise ValueError('No mounted registry/.blend matches the pinned SHA-256 and provenance')
    target = (registry_target.parent/'human.blend').resolve()
    if not target.is_relative_to(code.resolve()) or target.exists() or registry_target.exists():
        raise ValueError('unsafe or existing preparation target')
    registry_target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(asset_path, target)
    with target.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise ValueError('Copied asset SHA-256 mismatch')
    copied = dict(expected, path=target.relative_to(code.resolve()).as_posix())
    registry_target.write_text(json.dumps({'schema_version': 1, 'assets': [copied]})+'\n', encoding='utf-8')


def quality_stage(blender, job):
    """Render one bounded preview, not a new control render or a dataset."""
    mount_quality_asset(CODE, Path('/kaggle/input'), job)
    result = OUT/'quality-preview'
    code = ('import sys; from ocean_sim.config import load; from ocean_sim.episode import render; '
            'c=load("configs/scene_defaults.json"); w,n,s=map(int,sys.argv[4:]); '
            'c.update(width=w,height=w*9//16,frames=n); '
            'm,_=render(c,sys.argv[1],blender=sys.argv[2],recipe=sys.argv[3],samples=s,'
            'media_profile="water-frames",timeout_s=240); '
            'assert m["cycles_device"] in ("OPTIX","CUDA"), m["cycles_device"]')
    sh(sys.executable, '-c', code, result/'episode', blender, job['recipe'],
       job['width'], job['frames'], job['samples'], env={'OCEAN_CYCLES_DEVICE': 'gpu'})
    sh(sys.executable, 'scripts/render_quality.py', result/'review', '--existing', result/'episode')


def main():
    if JOB['stage'] == 'quality':  # noqa: F821
        blender = setup()
        quality_stage(blender, JOB)  # noqa: F821
        return
    if JOB['stage'] == 'detector':  # noqa: F821
        setup()
        return detector_stage()
    blender = setup()
    gpu = {'OCEAN_CYCLES_DEVICE': 'gpu'}
    py = sys.executable
    if JOB['stage'] == 'showcase':  # noqa: F821
        sh(py, '-m', 'pip', 'install', '-q', '--no-deps', 'opencv-python-headless==4.12.0.88')
        weights = TOOLS/'yolox.onnx'
        sh('curl', '--fail', '-LsS', '--retry', '3', '--max-time', '180', '-o', weights,
           'https://huggingface.co/opencv/object_detection_yolox/resolve/78c368f74ce73ee28fc7a1be418a598c71b58b52/object_detection_yolox_2022nov.onnx')
        sh(py, 'scripts/render_showcase.py', '--blender', blender, '--samples', JOB['samples'], '--count', JOB['count'],  # noqa: F821
           '--seed-start', JOB['seed_start'], '--output', OUT/'showcase', '--weights', weights, env=gpu, stream=True)  # noqa: F821
        return
    if JOB['stage'] == 'smoke':  # noqa: F821
        out = OUT/'smoke'
        for samples in (8, 32):
            target = Path('/tmp/still')/str(samples)
            target.mkdir(parents=True, exist_ok=True)
            sh(blender, '-b', '--factory-startup', '--python-exit-code', '1', '--python', CODE/'scripts/blender_episode.py', '--',
               CODE/'configs/scene_defaults.json', target, '--samples', samples, '--still', 'C-M@3', env=gpu)
            out.mkdir(exist_ok=True)
            shutil.copy(target/'frames/C-M/000003.png', out/f'C-M-3-{samples}spp.png')
        sh(py, '-m', 'ocean_sim.pipeline', 'demo', '--blender', blender, '--frames', '16', '--samples', '8',
           '--output', OUT/'demo-gpu', env=gpu)
        sh(py, '-m', 'ocean_sim.episode', 'validate', '--decode', OUT/'demo-gpu')
        return
    if JOB['stage'] == 'closeup':  # noqa: F821
        # Presentation close-ups: same seeds/configs as the pilot plan, only a denser render of the people region.
        code = ("import json,sys;from ocean_sim.config import load,dump;from ocean_sim.dataset import plan;"
                "j=json.loads(sys.argv[1]);"
                "[dump(f'/tmp/{e[\"episode_id\"]}.json',e['config']) for e in plan(load('configs/scene_defaults.json'),j['count'],j['seed_start'],j['frames'])]")
        sh(py, '-c', code, json.dumps(JOB))  # noqa: F821
        for eid, box in JOB['closeups'].items():  # noqa: F821
            target = OUT/'closeup'/eid
            target.mkdir(parents=True, exist_ok=True)
            sh(blender, '-b', '--factory-startup', '--python-exit-code', '1', '--python', CODE/'scripts/blender_episode.py', '--',
               f'/tmp/{eid}.json', target, '--samples', JOB['samples'], '--closeup', f'C-M:{box}:3', env=gpu)  # noqa: F821
        return
    if JOB['stage'] == 'demo':  # noqa: F821
        # One longer episode for the interactive console: default seed, three cameras, JOB frames.
        sh(py, '-m', 'ocean_sim.pipeline', 'demo', '--blender', blender, '--frames', JOB['frames'], '--samples', JOB['samples'],  # noqa: F821
           '--output', OUT/'demo-long', env=gpu)
        sh(py, '-m', 'ocean_sim.episode', 'validate', '--decode', OUT/'demo-long')
        return
    data = OUT/'pilot'
    if JOB['stage'] in ('train', 'showcase-train'):  # noqa: F821
        # Pre-rendered pilot attached as private Kaggle dataset (tar or extracted folder).
        found = sorted(Path('/kaggle/input').rglob('manifest.json')) + sorted(Path('/kaggle/input').rglob('pilot*.tar*'))
        note('input', candidates=[str(f) for f in found[:10]])
        source = next((f for f in found if f.name == 'manifest.json' and f.parent.name == 'dataset'), None)
        data = Path('/tmp/pilot')
        if source is None:
            archive = next(f for f in found if '.tar' in f.name)
            data.mkdir(parents=True, exist_ok=True)
            sh('tar', '-xf', archive, '-C', data)
        else:
            shutil.copytree(source.parent.parent, data)
        sh(py, '-m', 'ocean_sim.dataset', 'validate', data/'dataset', '--decode')
    else:
        args = ['--count', JOB['count'], '--frames', JOB['frames'], '--samples', JOB['samples'], '--seed-start', JOB.get('seed_start', 200)]  # noqa: F821
        sh(py, '-m', 'ocean_sim.pipeline', 'pilot', '--blender', blender, *args, '--output', data, env=gpu)
        sh(py, '-m', 'ocean_sim.dataset', 'validate', data/'dataset', '--decode')
        sh(py, '-m', 'ocean_sim.contact_sheet', data/'dataset', '--output', data/'contact-sheet.jpg')
    if not JOB.get('train'):  # noqa: F821
        return
    sh(py, '-m', 'ocean_sim.model_smoke', '--device', 'cuda', '--output', OUT/'model-smoke.json', check=False)

    def train(*extra):
        sh(py, '-m', 'ocean_sim.train', data/'dataset', '--device', 'cuda', '--batch', JOB.get('batch', 4), *extra)  # noqa: F821
    epochs = JOB.get('epochs', 4)  # noqa: F821
    train('--mode', 'frozen', '--epochs', epochs, '--output', OUT/'frozen')
    if JOB['stage'] == 'showcase-train':  # noqa: F821
        train('--mode', 'finetune', '--epochs', epochs, '--output', OUT/'finetune')
        shutil.copy(data/'dataset'/'manifest.json', OUT/'training-manifest.json')
        return
    train('--mode', 'finetune', '--epochs', 1, '--output', OUT/'finetune')
    train('--mode', 'finetune', '--epochs', epochs, '--resume', '--output', OUT/'finetune')
    train('--mode', 'fusion', '--epochs', epochs, '--output', OUT/'fusion')
    train('--mode', 'finetune', '--train-condition', 'low_variation', '--epochs', epochs, '--output', OUT/'low-variation')
    sh(py, '-m', 'ocean_sim.ablate', data/'dataset', *[OUT/n/'results.json' for n in ('frozen', 'finetune', 'fusion', 'low-variation')],
       '--output', OUT/'ablation')
    for run in ('frozen', 'finetune', 'fusion', 'low-variation'):
        for weights in (OUT/run).glob('*.pt'):
            weights.unlink()  # keep metrics/curves, not checkpoints, in the downloadable output


if __name__ == '__main__':
    try:
        main()
        note('done')
    except BaseException as exc:
        note('failed', error=repr(exc))
        raise
