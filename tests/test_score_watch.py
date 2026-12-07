import json
import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'scripts'))
from ocean_sim.config import digest, dump
from ocean_sim.episode import sha256
from score_watch import confirmed_frames, evaluate_predictions, load_json, main, match_truth, predict_windows, read_watch


def frame(i, state='confirmed'):
    return {'t': i/8, 'detections': int(state == 'confirmed'),
            'tracks': [{'id': 1, 'state': state, 'box': [22, 20, 38, 34],
                        'last_seen': i if state == 'confirmed' else i-1,
                        'frames_lost': 0 if state == 'confirmed' else 1}]}


class ScoreWatchTests(unittest.TestCase):
    def test_truth_linkage_does_not_promote_loss_or_switched_identity(self):
        box = (0, 0, 20, 20)
        prediction = {'start_frame': 0, 'end_frame': 3, 'track_id': 1,
                      'label': 'active_drowning', 'drowning_score': .8}
        confirmed = [{1: box}]*4 + [{}]*4
        truth = [{'a00': box}]*4 + [{'a01': box}]*4
        labels = {'a00': 'active_drowning', 'a01': 'passive_drowning'}
        result = evaluate_predictions([prediction], confirmed, truth, labels, threshold=.5)
        self.assertEqual(result['binary_clip_counts'], {'tp': 1, 'tn': 0, 'fp': 0, 'fn': 0})
        self.assertEqual(result['clip_metrics']['count'], 1)
        self.assertEqual(result['actors'][1]['visible_frames'], 4)
        self.assertEqual(result['actors'][1]['matched_confirmed_frames'], 0)
        self.assertIsNone(result['actors'][1]['max_drowning_score'])
        result = evaluate_predictions([prediction], confirmed, truth[2:]+truth[:2], labels, threshold=.5)
        self.assertEqual(result['unmatched_predictions'], 1)
        self.assertEqual(result['clip_metrics']['count'], 0)

    def test_held_out_requires_exact_original_video_and_manifest(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            episode = root/'episodes'/'ep-1'
            episode.mkdir(parents=True)
            video = episode/'clean.mp4'
            video.write_bytes(b'video data')
            config = {'frames': 1, 'fps': 8, 'seed': 1}
            entry = {'episode_id': episode.name, 'seed': 1, 'config_sha256': digest(config)}
            source = {'sha256': sha256(video)}
            dump(episode/'episode.json', {**entry, 'config': config, 'labels': 'labels.jsonl', 'videos': {
                'C-M': {'clean': {'sha256': source['sha256'], 'path': video.name, 'size': [64, 48]}}}})
            (episode/'labels.jsonl').write_text(json.dumps({'frame': 0, 'timestamp_s': 0, 'actors': []})+'\n')
            manifest_path = root/'manifest.json'
            splits = {'test': [episode.name], 'val': [], 'train': []}
            dump(manifest_path, {'splits': splits, 'episodes': [{**entry, 'split': 'test', 'condition': 'holdout',
                                 'metadata': f'episodes/{episode.name}/episode.json'}]})
            settings = {'splits': splits, 'manifest_sha256': sha256(manifest_path)}
            review = {'synthetic': True, 'size': [64, 48], 'frames': [frame(0)]}
            _, _, provenance = match_truth(episode, None, settings, review, source, 'C-M', 'clean')
            self.assertEqual(provenance['split'], 'test')
            with self.assertRaisesRegex(ValueError, 'byte-identical'):
                match_truth(episode, None, settings, review, {'sha256': 'wrong'}, 'C-M', 'clean')
            config['seed'] = 2
            meta = load_json(episode/'episode.json') | {'episode_id': 'ep-2', 'seed': 2, 'config': config,
                                                      'config_sha256': digest(config)}
            dump(episode/'episode.json', meta)
            _, _, provenance = match_truth(episode, manifest_path, settings, review, source, 'C-M', 'clean')
            self.assertEqual(provenance['split'], 'external_test')
            dump(episode/'episode.json', meta | {'episode_id': 'ep-1'})
            with self.assertRaisesRegex(ValueError, 'not an exact held-out'):
                match_truth(episode, manifest_path, settings, review, source, 'C-M', 'clean')

    @unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg/ffprobe required')
    def test_real_video_rgb_crop_and_gap_with_source_hash(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            video = root/'camera.mp4'
            subprocess.run(['ffmpeg', '-nostdin', '-v', 'error', '-f', 'lavfi', '-i',
                            'color=c=red:s=64x48:r=8:d=1', '-c:v', 'libx264', '-threads', '1', str(video)], check=True)
            rows = [frame(i, 'lost' if i == 3 else 'confirmed') for i in range(8)]
            review = {'status': 'complete', 'source': video.name, 'size': [64, 48], 'zone': [0, .25, 1, 1],
                      'synthetic': True, 'events': [{'track_id': 1}],
                      'frames': rows, 'detector': {'name': 'YOLOX-S COCO', 'weights_sha256': 'fixture'}}
            stat = video.stat()
            source = {'path': str(video), 'size': stat.st_size, 'mtime_ns': stat.st_mtime_ns, 'sha256': sha256(video)}
            review['source_sha256'] = source['sha256']
            dump(root/'source.json', source)
            dump(root/'review.json', review)

            def predict(images):
                self.assertEqual([im.size for im in images], [(12, 12)]*3)
                red, green, blue = images[0].getpixel((6, 6))
                self.assertGreater(red, 240)
                self.assertLess(max(green, blue), 10)
                return [.1, .1, .7, .1]

            with patch.dict(sys.modules, station_yolo=SimpleNamespace(MODEL_SHA='fixture')):
                _, _, review = read_watch(root)
                confirmed, roi = confirmed_frames(review)
                predictions = predict_windows(video, review, confirmed, roi, predict, frames=3, size=12, stride=1)
                self.assertEqual([(p['start_frame'], p['end_frame']) for p in predictions], [(0, 2), (4, 6), (5, 7)])
                self.assertEqual(predictions[0]['label'], 'active_drowning')
                self.assertAlmostEqual(predictions[0]['drowning_score'], .8)
                self.assertEqual(predictions[0]['crop_xyxy'], [12, 12, 48, 48])
                self.assertEqual(predict_windows(video, review, confirmed, roi, lambda _: self.fail('short track scored'),
                                                 frames=5, size=12, stride=1), [])
                settings = {'frames': 5, 'size': 12, 'mode': 'finetune', 'model_id': 'fixture', 'revision': 'fixture',
                            'checkpoint_sha256': 'fixture'}
                output = root/'score.json'
                with patch('score_watch.load_classifier', return_value=(predict, settings, 'checkpoint', 1)), patch.object(
                        sys, 'argv', ['score_watch.py', str(root), '--checkpoint', 'fixture', '--output', str(output)]):
                    main()
                report = load_json(output)
                self.assertEqual(report['tracking']['track_loss_events'], 1)
                self.assertEqual(report['tracking']['yolox_detections'], 7)
                self.assertEqual(report['predictions'], [])
                self.assertIsNone(report['classifier']['max_drowning_score'])
                dump(root/'review.json', review | {'source_sha256': '0'*64})
                with self.assertRaisesRegex(ValueError, 'different video hashes'):
                    read_watch(root)
                dump(root/'source.json', source | {'sha256': '0'*64})
                with self.assertRaisesRegex(ValueError, 'original SHA-256'):
                    read_watch(root)
