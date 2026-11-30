import json
from pathlib import Path
import shutil
import tempfile
import unittest

from PIL import Image

from ocean_sim.detect import TiledDetector, at_threshold, average_precision, evaluate, iou, match, nms, pick_threshold, rematch, tiles
from ocean_sim.detect_train import clip_boxes, export_tiles, rng_for, tile_origins
from ocean_sim.real import ingest

try:
    from test_real import video
except ImportError:
    from tests.test_real import video


def record(detections, truths):
    assigned, matched = match(detections, truths)
    return {'detections': [[*d, a] for d, a in zip(detections, assigned)],
            'truths': [[*t, '16-32', s] for t, s in zip(truths, matched)]}


class MetricTests(unittest.TestCase):
    def test_iou_and_greedy_match(self):
        self.assertAlmostEqual(iou([0, 0, 10, 10], [5, 0, 15, 10]), 1/3)
        self.assertEqual(iou([0, 0, 1, 1], [2, 2, 3, 3]), 0)
        # the higher-scoring detection takes the truth even though the lower one overlaps it better
        assigned, matched = match([[0, 0, 10, 10, .4], [1, 0, 11, 10, .9]], [[0, 0, 10, 10]])
        self.assertEqual((assigned, matched), ([None, 0], [.9]))

    def test_ap_and_thresholds(self):
        perfect = [record([[0, 0, 10, 10, .9]], [[0, 0, 10, 10]]), record([], [])]
        self.assertAlmostEqual(average_precision(perfect), 1.0)
        # one false positive ranked above the only true positive: precision 0.5 at full recall
        mixed = [record([[50, 50, 60, 60, .95], [0, 0, 10, 10, .6]], [[0, 0, 10, 10]]), record([[0, 0, 5, 5, .3]], [])]
        self.assertAlmostEqual(average_precision(mixed), .5)
        high = at_threshold(mixed, .9)
        low = at_threshold(mixed, .3)
        self.assertEqual((high['tp'], high['fp'], high['recall']), (0, 1, 0))
        self.assertEqual((low['tp'], low['fp'], low['false_detections_per_1000_empty_frames']), (1, 2, 1000.0))
        self.assertEqual(pick_threshold(mixed, .5)[0], .6)
        self.assertIn('best F1', pick_threshold(mixed, .9)[1])
        self.assertIsNone(average_precision([record([[0, 0, 1, 1, .5]], [])]))
        # a detection covering only the upper 45 % of a tall box (IoU 0.45): miss at IoU .5, hit at IoU .3
        shifted = [record([[0, 0, 10, 9, .9]], [[0, 0, 10, 20]])]
        self.assertEqual(at_threshold(shifted, .5)['recall'], 0)
        self.assertEqual(at_threshold(rematch(shifted, .3), .5)['recall'], 1)
        self.assertEqual(rematch(rematch(shifted, .3), .5), shifted)

    def test_tiles_cover_and_merge(self):
        corners = tiles(1920, 1012, 640, .2)
        self.assertEqual(sorted({x for x, _ in corners}), [0, 427, 853, 1280])
        self.assertEqual(sorted({y for _, y in corners}), [0, 372])
        for x in range(0, 1920, 7):  # every column is covered, neighbours overlap by >= 20 %
            self.assertTrue(any(cx <= x < cx+640 for cx, _ in corners))
        xs = sorted({x for x, _ in corners})
        self.assertTrue(all(b-a <= 640*.8 for a, b in zip(xs, xs[1:])))
        self.assertEqual(tiles(500, 300, 640, .2), [(0, 0)])
        self.assertEqual(len(nms([[0, 0, 10, 10, .9], [1, 0, 11, 10, .8], [30, 30, 40, 40, .7]])), 2)

    def test_tiled_detector_maps_back_to_frame(self):
        # the fake base sees a dark square at (900..920, 500..520) in frame coordinates and reports it per crop
        frame = Image.new('L', (1920, 1012), 255)
        frame.paste(0, (900, 500, 920, 520))

        def base(crops):
            out = []
            for c in crops:
                box = Image.eval(c, lambda v: 255-v).getbbox()
                out.append([[*box, .9]] if box and c.size != frame.size else [])
            return out
        found = TiledDetector(base, 640, .2, full_frame=True)([frame])[0]
        self.assertEqual(found, [[900, 500, 920, 520, .9]])

    def test_tile_sampling(self):
        self.assertEqual(clip_boxes([[0, 0, 10, 10], [95, 0, 105, 10], [99, 0, 140, 10]], 0, 0, 100), [[0, 0, 10, 10], [95, 0, 5, 10]])
        boxes = [[900, 500, 930, 530], [10, 10, 40, 40]]
        for k in range(50):
            origins = tile_origins(boxes, 1920, 1012, 640, 2, .3, rng_for(0, k))
            self.assertEqual(len(origins), 2)
            self.assertTrue(all(0 <= x <= 1280 and 0 <= y <= 372 for x, y in origins))
            self.assertTrue(all(any(x <= b[0] and b[2] <= x+640 and y <= b[1] and b[3] <= y+640 for b in boxes) for x, y in origins))
        self.assertEqual(tile_origins([], 1920, 1012, 640, 2, 0, rng_for(0, 1)), [])
        self.assertEqual(tile_origins([[0, 0, 5, 5]], 1920, 1012, 640, 2, 0, rng_for(3, 'v', 7)),
                         tile_origins([[0, 0, 5, 5]], 1920, 1012, 640, 2, 0, rng_for(3, 'v', 7)))


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg/ffprobe required')
class EvaluateTests(unittest.TestCase):
    def test_evaluate_with_fake_detector(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/'videos').mkdir()
            names = [f'DJI_0804_{i:04d}_30m' for i in range(1, 9)]  # eight recordings → all three splits filled
            images, annotations = [], []
            for name in names:
                video(root/'videos', name, 6)
                for i in range(6):
                    images.append({'id': len(images)+1, 'file_name': f'{name}_{i:06d}.PNG', 'width': 64, 'height': 48})
                    if i < 3:
                        annotations.append({'id': len(annotations)+1, 'image_id': len(images), 'category_id': 1,
                                            'bbox': [10, 12, 8, 6], 'attributes': {'track_id': 0}})
            (root/'coco.json').write_text(json.dumps({'images': images, 'annotations': annotations}))
            manifest = ingest(root/'coco.json', root/'videos', root/'index', seed=0, hashes=False)
            self.assertEqual({v['split'] for v in manifest['videos'].values()}, {'train', 'val', 'test'})
            calls = []

            def fake(batch):
                calls.append(len(batch))
                return [[[10, 12, 18, 18, .9], [40, 30, 50, 40, .2]] for _ in batch]

            report = evaluate(root/'index', fake, root/'out', val_step=1, test_step=2, batch=4)
            self.assertLessEqual(max(calls), 4)
            test = report['test']['at_operating_point']
            self.assertEqual(report['operating_point']['threshold'], .9)
            # test frames 0, 2, 4 per test video: truths in 0 and 2, frame 4 empty → one false detection there
            self.assertEqual(test['precision'], round(test['tp']/(test['tp']+test['fp']), 4))
            self.assertEqual(test['recall'], 1.0)
            self.assertEqual(test['false_detections_per_1000_empty_frames'], 1000.0)
            lines = (root/'out'/'test-detections.jsonl').read_text().splitlines()
            self.assertEqual(len(lines), test['frames'])
            stats = export_tiles(root/'index', root/'tiles', step=1, size=32, per_frame=1, negatives=1.0)
            coco = json.loads((root/'tiles'/'annotations.json').read_text())
            self.assertEqual(stats['tiles'], len(coco['images']))
            for a in coco['annotations']:  # the 8x6 person box lies fully inside each 32 px tile at its offset
                im = coco['images'][a['image_id']-1]
                self.assertEqual(a['bbox'][2:], [8, 6])
                self.assertEqual([a['bbox'][0]+im['origin'][0], a['bbox'][1]+im['origin'][1]], [10, 12])
            with Image.open(root/'tiles'/'images'/coco['images'][0]['file_name']) as tile:
                self.assertEqual(tile.size, (32, 32))
            self.assertEqual(export_tiles(root/'index', root/'tiles2', step=1, size=32, per_frame=1, negatives=1.0), stats)


if __name__ == '__main__':
    unittest.main()
