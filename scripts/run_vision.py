"""Build a local synthetic vision pilot, run YOLOX/tracking, and optionally export the web replay."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))

from ocean_sim.config import CAMERAS, digest, dump, load
from ocean_sim.dataset import open_manifest
from ocean_sim.episode import read_episode, sha256
from ocean_sim.pipeline import build_pilot
from station_tracks import track_and_compare


def run(args, detector):
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    replay = args.replay_output.resolve() if args.replay_output else output/'replay'
    export = bool(args.replay or args.replay_output)
    if export and replay.exists() and not (replay/'vision-replay.json').is_file():
        raise ValueError(f'{replay} existiert und gehört nicht zu diesem Vision-Lauf')
    cfg = load(args.config)
    recipe = {'config_sha256':digest(cfg), 'engine':args.engine, 'frames':args.frames, 'count':args.count,
              'seed_start':args.seed_start, 'samples':args.samples}
    settings = output/'vision-settings.json'
    if settings.is_file() and json.loads(settings.read_text(encoding='utf-8')) != recipe:
        raise ValueError('Ausgabe gehört zu anderen Pilot-Einstellungen; bitte neuen Ausgabeordner wählen')
    if not settings.exists():
        if (output/'dataset').exists():
            raise ValueError('Ausgabe enthält einen anderen Pilot; bitte neuen Ausgabeordner wählen')
        dump(settings,recipe)
    start = time.perf_counter()
    print('[1/3] Wasserband-Frames, Labels, Splits und Teachable-Machine-Bilder', flush=True)
    dataset, package = build_pilot(output,cfg,count=args.count,seed_start=args.seed_start,frames=args.frames,
                             small=args.engine=='preview',blender=args.blender,engine=args.engine,samples=args.samples,
                             media_profile='water-frames')
    prepared = time.perf_counter()
    print('[2/3] YOLOX auf Einzelbildern', flush=True)
    detector.run_dataset(dataset,args.weights)
    inferred = time.perf_counter()
    print('[3/3] Kamera-Tracks und Kurzbericht', flush=True)
    _, manifest = open_manifest(dataset)
    totals = [0,0,0]
    episodes = []
    for entry in manifest['episodes']:
        root = dataset/'episodes'/entry['episode_id']
        meta, rows = read_episode(root)
        yolo = json.loads((root/'yolo.json').read_text(encoding='utf-8'))
        by_camera = {}
        for camera in CAMERAS:
            states, counts = track_and_compare((row['actors'] for row in rows), yolo['frames'][camera],camera=camera,
                                               reference_box=lambda actor, c: actor['views'][c]['bbox_xyxy_px'])
            totals = [a+b for a,b in zip(totals,counts)]
            by_camera[camera] = {'frames':states, 'matches':counts[0], 'detections':counts[1], 'visible_references':counts[2]}
        dump(root/'yolo-tracks.json',{'source_sha256':sha256(root/'yolo.json'),'cameras':by_camera})
        episodes.append({'id':root.name,'split':entry['split'],'frames':len(rows),'image_size':meta['cameras']['C-M']['size']})
    report = {'scope':'synthetic pilot, not a real-world benchmark', 'renderer':args.engine, 'episodes':episodes,
              'dataset_manifest_sha256':sha256(dataset/'manifest.json'),
              'model':'YOLOX-S COCO', 'weights_sha256':detector.MODEL_SHA, 'score_threshold':detector.THRESHOLD,
              'reference_iou':.5,'reference_comparison':dict(zip(('matches','detections','visible_references'),totals)),
              'seconds':{'prepare':round(prepared-start,2),'detect':round(inferred-prepared,2),
                         'track_report':round(time.perf_counter()-inferred,2)}}
    dump(output/'vision-report.json',report)
    if export:
        replay_started = time.perf_counter()
        from build_station import build
        replay_inputs = {'dataset':report['dataset_manifest_sha256'], 'settings':recipe,
                         'predictions':{e['id']:sha256(dataset/'episodes'/e['id']/'yolo.json') for e in episodes},
                         'frontend':{p.name:sha256(p) for p in sorted((ROOT/'src/ocean_sim/station_web').iterdir())},
                         'ui':{str(p.relative_to(ROOT)):sha256(p) for p in sorted((ROOT/'src/ocean_sim/ui').rglob('*')) if p.is_file()},
                         'pipeline_page':sha256(ROOT/'docs/pipeline.html'),
                         'code':{name:sha256(ROOT/name) for name in (
                             'scripts/build_station.py','scripts/station_tracks.py','src/ocean_sim/track.py')}}
        if replay.exists():
            if json.loads((replay/'vision-replay.json').read_text(encoding='utf-8')) != replay_inputs:
                raise ValueError(f'{replay} hat andere Eingaben; --replay-output mit neuem Ziel wählen')
            print(f'Replay wiederverwendet: {replay}')
        else:
            build(replay,dataset,package,None,provenance=replay_inputs)
        report['seconds']['replay'] = round(time.perf_counter()-replay_started,2)
        dump(output/'vision-report.json',report)
        print(f'Replay: python3 -m http.server 8092 --bind 127.0.0.1 --directory "{replay}"')
    print(f'Bericht: {output/"vision-report.json"} · {len(episodes)} Episoden · {totals[1]} YOLO-Boxen', flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--output',type=Path,required=True)
    p.add_argument('--weights',type=Path,default=ROOT/'outputs/models/yolox.onnx')
    p.add_argument('--config',type=Path,default=ROOT/'configs/scene_defaults.json')
    p.add_argument('--engine',choices=('preview','cycles','eevee'),default='preview')
    p.add_argument('--blender',default='blender')
    p.add_argument('--samples',type=int,default=4)
    p.add_argument('--count',type=int,default=4,choices=range(4,9),metavar='4–8')
    p.add_argument('--frames',type=int,default=16)
    p.add_argument('--seed-start',type=int,default=200)
    export = p.add_mutually_exclusive_group()
    export.add_argument('--replay',action='store_true',help='Zusätzlich abspielbares Web-Replay nach <output>/replay exportieren')
    export.add_argument('--replay-output',type=Path,help='Replay in einen anderen, neuen Ordner exportieren')
    args = p.parse_args()
    try:
        import station_yolo as detector
    except ImportError as exc:
        p.error(f'YOLOX benötigt OpenCV: uv pip install opencv-python-headless==4.12.0.88 ({exc})')
    if not args.weights.is_file() or sha256(args.weights) != detector.MODEL_SHA:
        p.error(f'YOLOX-S-Gewichte fehlen oder haben einen anderen Hash: {args.weights} (Download siehe README)')
    if args.frames < 16 or args.samples < 1:
        p.error('Mindestens 16 Frames und mindestens 1 Sample erforderlich')
    if args.engine != 'preview' and not shutil.which(args.blender):
        p.error(f'Blender nicht gefunden: {args.blender}')
    if (args.replay or args.replay_output) and not shutil.which('ffmpeg'):
        p.error('Replay-Export benötigt ffmpeg')
    try:
        run(args,detector)
    except (OSError,ValueError,RuntimeError) as exc:
        p.exit(1,f'Vision-Lauf: {exc}\n')


if __name__ == '__main__':
    main()
