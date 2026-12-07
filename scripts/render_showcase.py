"""Render synthetic camera scenarios and run the same MP4 analysis as the Wache."""
import argparse
from pathlib import Path
import subprocess

from watch_video import ROOT, analyze
from ocean_sim.config import dump, load
from ocean_sim.episode import render, sha256


def scenario(base, index, seed):
    cfg = load(base)
    # Adjacent episodes share the same sea/light settings but use independent seeds.
    label, profile = (
        ('passive_drowning', 'drifting'), ('treading_safe', 'steady'),
        ('active_drowning', 'irregular'), ('swimming', 'breaststroke'),
    )[index % 4]
    cfg.update(seed=seed, frames=64 if index % 4 < 2 else 32,
               actors=[label], motion_profiles=[profile])
    cfg['wave']['amplitude'] = (.08, .22, .38, .52)[(index // 2) % 4]
    cfg['camera']['distance'] = 10.0 if index // 4 % 2 == 0 else 14.0
    return cfg


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--weights', type=Path, required=True)
    parser.add_argument('--blender', default='blender')
    parser.add_argument('--engine', choices=('cycles', 'preview'), default='cycles')
    parser.add_argument('--count', type=int, default=4)
    parser.add_argument('--seed-start', type=int, default=208)
    parser.add_argument('--samples', type=int, default=4)
    args = parser.parse_args()
    if not 1 <= args.count <= 16 or args.seed_start < 208:
        parser.error('Expected 1–16 episodes with seeds after the existing 720p pilot')
    from station_yolo import MODEL_SHA, THRESHOLD, PersonDetector, cv2

    cv2.setNumThreads(1)
    detect = PersonDetector(args.weights)
    args.output.mkdir(parents=True, exist_ok=False)
    records = []
    for i in range(args.count):
        cfg = scenario(ROOT/'configs/scene_defaults.json', i, args.seed_start+i)
        if args.engine == 'preview':
            cfg.update(width=640, height=360)
        eid = f"ep-{cfg['seed']:08d}"
        episode = args.output/'episodes'/eid
        meta, _ = render(cfg, episode, blender=args.blender, engine=args.engine, samples=args.samples)
        camera = 'C-M'
        video = episode/meta['videos'][camera]['clean']['path']
        review = args.output/'reviews'/eid
        result = analyze(video, review, lambda frame: detect(frame, THRESHOLD),
                         zone=[0, cfg['camera']['water_band_top'], 1, 1], missing_seconds=1.0,
                         synthetic=True, model={'name':'YOLOX-S COCO', 'weights_sha256':MODEL_SHA,
                                                'threshold':THRESHOLD})
        records.append({'episode_id':eid, 'seed':cfg['seed'], 'label':cfg['actors'][0],
                        'episode':episode.relative_to(args.output).as_posix(),
                        'review':review.relative_to(args.output).as_posix(), 'camera':camera,
                        'video_sha256':sha256(video), 'status':result['status'],
                        'hint_count':len(result['events']) if result['status']=='complete' else None})
        dump(args.output/'scenarios.json', {'split':'synthetic_external', 'scenarios':records})
        print(eid, result['status'], records[-1]['hint_count'], 'hints', flush=True)
        if i == 0:
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-threads', '1', '-i', str(video),
                            '-frames:v', '1', str(args.output/'render-smoke.jpg')], check=True)
            if result['status'] != 'complete':
                raise RuntimeError('First rendered clip failed analysis; refusing to scale')


if __name__ == '__main__':
    main()
