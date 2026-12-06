"""Build the portable simulation and Teachable Machine demo from local artifacts."""
import argparse
import json
from pathlib import Path
import shutil
import sys
import subprocess
import tempfile
from zipfile import ZipFile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from ocean_sim.episode import check_episode, frame_fingerprint, replay_video
from station_tracks import track_and_compare
from ocean_sim.physics import water_render_box
from ocean_sim.triangulate import episode_map
from ocean_sim.ui import pipeline_page

TITLES = ['Ruhige See', 'Bewegte Oberfläche', 'Schwimmen bei wenig Wind', 'Hoher Wellengang',
          'Sichtwechsel am Wellenkamm', 'Wassertreten in der Gruppe', 'Bewegung bei Seitenwellen', 'Verdeckung bei Dünung']
CAMERAS = ['C-L', 'C-M', 'C-R']


def build(output, pilot, package, extra, variants=None, *, provenance=None):
    if output.exists():
        raise FileExistsError(f'Bitte einen neuen Ausgabeordner wählen: {output}')
    manifest = json.loads((pilot/'manifest.json').read_text())
    episodes = [pilot/e['metadata'] for e in manifest['episodes']]
    if not episodes or manifest.get('partial'):
        raise ValueError('Die Station benötigt einen vollständigen Pilot')
    if extra:
        episodes.append(extra/'episode.json')
    variant_titles = {}
    if variants:
        from build_variants import SCENES
        for i, title in enumerate(SCENES, 1):
            file = variants/f'variant-{i:02}'/'episode.json'
            episodes.append(file)
            variant_titles[file] = title
    scenes = []
    detection_counts = {}
    splits = {row['episode_id']: row['split'] for row in manifest['episodes']}
    tracks_path = pilot.parent/'tracks.json'
    tracks = json.loads(tracks_path.read_text()) if tracks_path.is_file() else {}
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as tmp:
        site = Path(tmp)/'site'
        shutil.copytree(ROOT/'src/ocean_sim/station_web', site)
        # Shared design system (tokens, components, font and licence) plus the pipeline explainer page.
        shutil.copytree(ROOT/'src/ocean_sim/ui', site/'ui')
        page, _ = pipeline_page()
        (site/'pipeline.html').write_bytes(page)
        for file in episodes:
            meta = json.loads(file.read_text())
            seed = meta['seed']
            key = file.parent.name
            title = TITLES[seed-200] if 200 <= seed < 208 else f'Küstenszene {seed}'
            if extra and file.parent == extra:
                title = 'Rundblick vom Wachturm'
            title = variant_titles.get(file, title)
            native = meta.get('media_profile') == 'water-frames'
            if native:
                check_episode(file.parent)
            crops = {}
            for cam in CAMERAS:
                dest = site/'media'/key
                dest.mkdir(parents=True, exist_ok=True)
                left, top, right, bottom = water_render_box(meta['cameras'][cam])
                cropped = dest/f'{cam}.mp4'
                if native:
                    replay_video(file.parent, cam, cropped)
                else:
                    source = file.parent/meta['videos'][cam]['clean']['path']
                    size = [right-left, bottom-top]
                    subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', str(source),
                                    '-vf', f'crop={size[0]}:{size[1]}:{left}:{top}', '-an', '-c:v', 'libx264',
                                    '-threads', '2', '-preset', 'veryfast', '-crf', '18', '-movflags', '+faststart', str(cropped)], check=True)
                crops[cam] = (left, top, right, bottom)
                subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', str(cropped), '-frames:v', '1',
                                '-vf', 'scale=600:-2', '-threads', '1', str(dest/f'{cam}.jpg')], check=True)
            geometry = episode_map(file.parent)
            rows = [json.loads(line) for line in (file.parent/meta['labels']).read_text().splitlines()]
            data = {'fps': meta['config']['fps'], 'sizes': {cam: [r-l,b-t] for cam,(l,t,r,b) in crops.items()},
                    'summary': geometry['summary'], 'baseline': geometry['baseline_m'], 'frames': [],
                    'split': splits.get(key, 'Demo'), 'score_labels': tracks.get('labels', []),
                    'score_camera': tracks.get('camera'), 'scores': tracks.get('episodes', {}).get(key, [])}
            for row, mapped in zip(rows, geometry['frames'], strict=True):
                people = []
                for actor, estimate in zip(row['actors'], mapped['people'], strict=True):
                    assert actor['actor_id'] == estimate['actor_id']
                    boxes = {}
                    for cam, (left, top, right, bottom) in crops.items():
                        box = actor['views'][cam]['bbox_xyxy_px']
                        boxes[cam] = None
                        if box:
                            x0, y0 = max(box[0], left), max(box[1], top)
                            x1, y1 = min(box[2], right), min(box[3], bottom)
                            if x0 < x1 and y0 < y1:
                                boxes[cam] = [x0-left, y0-top, x1-left, y1-top]
                    people.append({**estimate, 'boxes': boxes, 'motion': actor.get('motion_profile', actor['motion_state'])})
                data['frames'].append(people)
            prediction_path = file.parent/'yolo.json'
            if native and prediction_path.is_file():
                yolo = json.loads(prediction_path.read_text())
                if yolo['provenance']['input_sha256'] != frame_fingerprint(meta) or set(yolo['frames']) != set(CAMERAS):
                    raise ValueError(f'{prediction_path}: Vorhersagen passen nicht zur Episode')
                yolo['tracks'] = {}
                for cam, detections in yolo['frames'].items():
                    if len(detections) != len(rows):
                        raise ValueError(f'{prediction_path}: falsche Frameanzahl für {cam}')
                    states, counts = track_and_compare(data['frames'], detections, camera=cam,
                                                       reference_box=lambda p, c: p['boxes'][c])
                    yolo['tracks'][cam] = states
                    group = 'preview' if meta['engine'] == 'RASTER_PREVIEW' else 'blender'
                    detection_counts[group] = [a+b for a,b in zip(detection_counts.get(group, [0,0,0]), counts)]
                data['yolo'] = yolo
            (dest/'pipeline.json').write_text(json.dumps(data, separators=(',', ':')))
            scenes.append({'id': key, 'title': title, 'seed': seed, 'hasScores': bool(data['scores']),
                           'seconds': meta['config']['frames']/meta['config']['fps'], 'people': len(meta['config']['actors']),
                           'preview': meta['engine'] == 'RASTER_PREVIEW'})
        examples = json.loads((package/'examples.json').read_text())
        train = [row for row in examples['examples'] if row['split'] == 'train']
        if not train or {r['label'] for r in train} != set(examples['labels']):
            raise ValueError('Beispiele für alle Trainingsklassen erforderlich')
        with ZipFile(site/'Trainingsbilder.zip', 'w') as archive:
            for row in train:
                path = Path(row['path'])
                if path.parts != ('train', row['label'], row['example_id']+'.jpg'):
                    raise ValueError('Ungültiger Trainingspfad')
                archive.write(package/path, path)
        samples = []
        for label in examples['labels']:
            group = [row for row in train if row['label'] == label]
            row = group[len(group)//2]
            shutil.copyfile(package/row['path'], site/f'{label}.jpg')
            samples.append({'label': label, 'count': len(group)})
        metrics = []
        baselines = pilot.parent/'baselines.json'
        if baselines.is_file():
            report = json.loads(baselines.read_text())
            for key, name in [('majority', 'Mehrheitsklasse'), ('kinematic_gt_nearest_centroid', 'Bewegung aus Simulator-Koordinaten')]:
                metrics.append({'name': name, 'unit': 'Clips', **{s: report[key][s]['clip_metrics']['macro_f1'] for s in ('val', 'test')}})
        image_report = pilot.parent/'auto-teachable/results.json'
        if image_report.is_file():
            report = json.loads(image_report.read_text())['reports']
            metrics.append({'name': 'DINOv2 mit trainiertem Bildkopf', 'unit': 'Einzelbilder',
                            **{s: report[s]['clip_metrics']['macro_f1'] for s in ('val', 'test')}})
        (site/'catalog.json').write_text(json.dumps({'scenes': scenes, 'samples': samples, 'metrics': metrics,
                                                       'detection_counts': detection_counts}, ensure_ascii=False))
        if provenance is not None:
            (site/'vision-replay.json').write_text(json.dumps(provenance,ensure_ascii=False),encoding='utf-8')
        site.rename(output)
    print(f'{len(scenes)} Simulationen · {len(train)} Trainingsbilder · {output}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=ROOT/'outputs/strand-demo')
    parser.add_argument('--pilot', type=Path, default=ROOT/'outputs/hd/dataset')
    parser.add_argument('--teachable', type=Path, default=ROOT/'outputs/hd/teachable-machine')
    parser.add_argument('--variants', type=Path, help='Zusätzliche Szenen aus build_variants.py')
    parser.add_argument('--long-episode', type=Path)
    args = parser.parse_args()
    build(args.output, args.pilot, args.teachable, args.long_episode, args.variants)
