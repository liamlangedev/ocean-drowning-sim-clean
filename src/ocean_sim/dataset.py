"""Seed-disjoint, resumable episode materialization and manifests."""
import argparse
from collections import Counter
import json
from pathlib import Path
import time

from .config import LABELS, digest, dump, load, validate
from .episode import artifact, check_episode, render, render_args

SPLITS = ('train','val','test')
STRATA = ('train','val','test_seen','test_holdout')


def plan(base, count, seed_start, frames=None, small=False):
    """Round-robin strata stay stable when more episodes are appended."""
    for i in range(count):
        seed = seed_start+i
        stratum = STRATA[i % len(STRATA)]
        holdout = stratum == 'test_holdout'
        flat = not holdout and (i//4 + i%4) % 2 == 0
        cfg = json.loads(json.dumps(base))
        cfg['seed'] = seed
        if frames is not None:
            cfg['frames'] = frames
        if small:
            cfg['width'],cfg['height'] = 224,136
        cfg['wave']['amplitude'] = .56 if holdout else (.02 if flat else .18 + .02*(i % 3))
        cfg['light']['energy'] = 1.2 if holdout else (3.0 if flat else 2.0 + (i % 3)*.5)
        cfg['light']['azimuth_degrees'] = 112 if holdout else (-40 if flat else -95 + seed % 105)
        if holdout:
            cfg['camera']['fov_degrees'] = 45.0
            cfg['camera']['distance'] = 17.0
            cfg['sensor']['glare'] = .28
        yield {'episode_id':f'ep-{seed:08d}', 'seed':seed, 'split': stratum.split('_')[0],
               'condition':'holdout' if holdout else ('low_variation' if flat else 'variable'), 'config':validate(cfg)}


def check_manifest(root, manifest, validate_media=False, require_all=True):
    root = Path(root)
    if manifest['schema_version'] != 1 or manifest.get('partial') and require_all:
        raise ValueError('Unvollständiges oder unbekanntes Manifest')
    seeds, episodes, configs, split_labels = set(), set(), set(), {s:set() for s in SPLITS}
    for entry in manifest['episodes']:
        eid, seed, split, cond = (entry[k] for k in ('episode_id','seed','split','condition'))
        if seed in seeds or eid in episodes or entry['config_sha256'] in configs:
            raise ValueError(f'Dataset-Leakage oder Duplikat bei {eid}/{seed}')
        if split not in SPLITS or cond not in ('holdout','low_variation','variable') or (cond == 'holdout' and split != 'test'):
            raise ValueError(f'{eid}: ungültige Split-/Holdout-Zuordnung')
        if entry['metadata'] != f'episodes/{eid}/episode.json' or '/' in eid or '\\' in eid:
            raise ValueError(f'{eid}: ungültige Episode-Referenz')
        meta_path = artifact(root,entry['metadata'])
        meta = check_episode(meta_path.parent, decode=True) if validate_media else json.loads(meta_path.read_text(encoding='utf-8'))
        if (meta['episode_id'],meta['seed'],meta['config_sha256']) != (eid,seed,entry['config_sha256']):
            raise ValueError(f'{eid}: Manifest passt nicht zur Episode')
        if set(entry['labels']) != set(meta['config']['actors']):
            raise ValueError(f'{eid}: Manifestklassen passen nicht')
        if cond == 'holdout' and meta['config']['wave']['amplitude'] < .5:
            raise ValueError(f'{eid}: Holdout-Wellenbedingung fehlt')
        if cond != 'holdout' and meta['config']['wave']['amplitude'] >= .5:
            raise ValueError(f'{eid}: Holdout-Wellenbedingung im übrigen Dataset')
        seeds.add(seed)
        episodes.add(eid)
        configs.add(entry['config_sha256'])
        split_labels[split].update(entry['labels'])
    if require_all and any(set(LABELS) != values for values in split_labels.values()):
        raise ValueError('Train, Val und Test müssen je alle vier Klassen enthalten')
    splits = {split: sorted(e['episode_id'] for e in manifest['episodes'] if e['split'] == split) for split in SPLITS}
    if 'splits' in manifest and manifest['splits'] != splits:
        raise ValueError('Gespeicherte Splitlisten widersprechen den Episode-Einträgen')
    return splits


def open_manifest(root, check=False):
    root = Path(root).resolve()
    manifest = json.loads(artifact(root,'manifest.json').read_text(encoding='utf-8'))
    check_manifest(root,manifest,validate_media=check)
    return root,manifest


def build(root, base, *, count, seed_start, frames, small, blender, engine, samples, shard, shards, scale=False, media_profile='video'):
    if count < 4 or not 0 <= shard < shards or seed_start < 0 or seed_start+count > 2**32:
        raise ValueError('Mindestens 4 Episoden, gültige Seeds und 0 ≤ shard < shards nötig')
    if count > 8 and not scale:
        raise ValueError('Mehr als 8 Episoden erst nach Pilotfreigabe mit --approved-pilot')
    root = Path(root).resolve()
    root.mkdir(parents=True,exist_ok=True)
    entries = list(plan(base,count,seed_start,frames,small))
    published = []
    timings = []
    for i,entry in enumerate(entries):
        path = root/'episodes'/entry['episode_id']
        selected = i % shards == shard
        if not selected and not path.exists():
            continue
        t0 = time.perf_counter()
        cfg = entry['config']
        meta, created = render(cfg,path,blender=blender,engine=engine,samples=samples,media_profile=media_profile)
        derived = {path/'yolo.json', path/'yolo-tracks.json'}
        sizes = sum(p.stat().st_size for p in path.rglob('*') if p.is_file() and p not in derived)
        timings.append({'episode_id':path.name, 'created':created, 'bytes':sizes,
                        'elapsed_seconds':round(time.perf_counter()-t0,3)})
        published.append({k:v for k,v in entry.items() if k != 'config'} | {
            'config_sha256':digest(cfg), 'metadata':f'episodes/{path.name}/episode.json',
            'labels':dict(Counter(cfg['actors'])), 'bytes':sizes, 'render_seconds':meta['elapsed_seconds'],
            'conditions':meta['conditions']})
        print(f'{path.name}: {"gerendert" if created else "Resume/validiert"} | {sizes:,} bytes',flush=True)
    manifest = {'schema_version':1,'partial':len(published) != count,'requested_episodes':count,
                'episodes':published,'holdout_definition':'wave amplitude ≥ 0.5 m, nur Test; zusätzlich Licht und Distanz variiert'}
    manifest['splits'] = check_manifest(root,manifest,require_all=not manifest['partial'])
    manifest['distribution'] = {split: dict(sum((Counter(e['labels']) for e in published if e['split']==split),Counter())) for split in SPLITS}
    dump(root/f'manifest.shard-{shard:03d}.json',manifest)
    dump(root/f'build.shard-{shard:03d}.json',timings)
    if not manifest['partial']:
        dump(root/'manifest.json',manifest)
    return manifest


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest='command',required=True)
    b = sub.add_parser('build')
    b.add_argument('--output',type=Path,default=Path('outputs/pilot'))
    b.add_argument('--config',default='configs/scene_defaults.json')
    b.add_argument('--count',type=int,default=4)
    b.add_argument('--seed-start',type=int,default=200)
    b.add_argument('--frames',type=int)
    b.add_argument('--small',action='store_true')
    b.add_argument('--shard',type=int,default=0)
    b.add_argument('--shards',type=int,default=1)
    b.add_argument('--approved-pilot',type=Path,help='Validiertes, visuell abgenommenes Pilot-Manifest für größere Läufe')
    b.add_argument('--model-smoke',type=Path,help='Erfolgreicher ViViT-Smoke-Bericht für größere Läufe')
    render_args(b)
    v = sub.add_parser('validate')
    v.add_argument('root',type=Path)
    v.add_argument('--decode',action='store_true')
    args = p.parse_args()
    if args.command == 'validate':
        _, manifest = open_manifest(args.root,args.decode)
    else:
        scale = False
        if args.count > 8:
            if not args.approved_pilot or not args.model_smoke:
                p.error('Über 8 Episoden erfordern --approved-pilot und --model-smoke')
            pilot_root,pilot = open_manifest(args.approved_pilot.parent,check=True)
            scale = args.approved_pilot.name=='manifest.json' and len(pilot['episodes'])>=4 and all(
                json.loads(artifact(pilot_root,e['metadata']).read_text(encoding='utf-8'))['engine'] in ('CYCLES','BLENDER_EEVEE')
                for e in pilot['episodes'])
            if not scale or args.engine=='preview':
                p.error('Skalierung erfordert einen vollständigen Blender-Pilot und Blender als Engine')
            smoke=json.loads(args.model_smoke.read_text(encoding='utf-8'))
            if not (smoke.get('updated_backbone_parameter') and smoke.get('optimizer_step_seconds',0)>0):
                p.error('Kein erfolgreicher ViViT-Smoke-Bericht')
        manifest = build(args.output,load(args.config),count=args.count,seed_start=args.seed_start,
                         frames=args.frames,small=args.small,blender=args.blender,engine=args.engine,samples=args.samples,
                         shard=args.shard,shards=args.shards,scale=scale,media_profile=args.media_profile)
    print(json.dumps({'partial':manifest['partial'],'splits':manifest['splits'],'distribution':manifest['distribution']},indent=2))


if __name__ == '__main__':
    main()
