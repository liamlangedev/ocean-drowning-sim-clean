import json
from pathlib import Path
import shutil
import tempfile
import unittest

from PIL import Image

from ocean_sim.episode import encode
from ocean_sim.real import assign_splits, check, choose_split, frames, ingest, size_bin, split_score

COLORS = [(i*20 % 256, 255-i*20 % 256, (i*50) % 256) for i in range(12)]


def video(folder, name, n, size=(64, 48)):
    tmp = folder/f'{name}-png'
    tmp.mkdir()
    for i in range(n):
        Image.new('RGB', size, COLORS[i]).save(tmp/f'{i:06d}.png')
    encode(tmp, folder/f'{name}.mp4', 10, 1)
    shutil.rmtree(tmp)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'), 'ffmpeg/ffprobe required')
class RealDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        root = Path(cls.temp.name)
        cls.videos = root/'videos'
        cls.videos.mkdir()
        # six recordings over two altitudes; recording 0001 has two segments that must stay together
        names = ['DJI_0804_0001_30m_1', 'DJI_0804_0001_30m_2', 'DJI_0804_0002_30m', 'DJI_0915_0003_30m',
                 'DJI_0915_0004_50m', 'DJI_0915_0005_50m', 'DJI_0915_0006_50m']
        images, annotations = [], []
        for name in names:
            video(cls.videos, name, 7 if name == 'DJI_0915_0006_50m' else 6)  # one video with an unannotated tail
            for i in range(6):
                images.append({'id': len(images)+1, 'file_name': f'{name}_{i:06d}.PNG', 'width': 64, 'height': 48})
                if i % 2 == 0:
                    annotations.append({'id': len(annotations)+1, 'image_id': len(images), 'category_id': 1,
                                        'bbox': [10+i, 12, 8, 6], 'attributes': {'track_id': 0, 'occluded': False, 'keyframe': True}})
        annotations.append({'id': 999, 'image_id': 1, 'category_id': 9, 'bbox': [0, 0, 5, 5], 'attributes': {}})
        cls.coco = root/'coco.json'
        cls.coco.write_text(json.dumps({'images': images, 'annotations': annotations, 'categories': []}))
        cls.root = root/'index'
        cls.manifest = ingest(cls.coco, cls.videos, cls.root)

    def test_ingest_and_validate(self):
        m = check(self.root, media=True)
        self.assertEqual(len(m['videos']), 7)
        v = m['videos']['DJI_0804_0001_30m_2']
        self.assertEqual((v['group'], v['day'], v['altitude_m'], v['frames'], v['boxes']), ('DJI_0804_0001', '0804', 30, 6, 3))
        tail = m['videos']['DJI_0915_0006_50m']
        self.assertEqual((tail['frames'], tail['video_frames']), (6, 7))
        self.assertEqual(sum(s['boxes'] for s in m['summary'].values()), 21)  # boat (category 9) dropped
        self.assertEqual(sum(s['frames_without_person'] for s in m['summary'].values()), 21)

    def test_splits_keep_recordings_together(self):
        m = self.manifest
        self.assertEqual(m['videos']['DJI_0804_0001_30m_1']['split'], m['videos']['DJI_0804_0001_30m_2']['split'])
        self.assertEqual({v['split'] for v in m['videos'].values()}, {'train', 'val', 'test'})
        self.assertEqual(assign_splits(m['videos'], seed=0), assign_splits(m['videos'], seed=0))
        seed, chosen = choose_split(m['videos'])
        self.assertEqual((seed, chosen), (m['split_seed'], {v['group']: v['split'] for v in m['videos'].values()}))
        self.assertLessEqual(split_score(m['videos'], chosen), split_score(m['videos'], assign_splits(m['videos'], seed=0)))
        broken = json.loads((self.root/'manifest.json').read_text())
        broken['videos']['DJI_0804_0001_30m_2']['split'] = 'val' if broken['videos']['DJI_0804_0001_30m_1']['split'] != 'val' else 'test'
        bad = Path(self.temp.name)/'bad'
        shutil.copytree(self.root, bad)
        (bad/'manifest.json').write_text(json.dumps(broken))
        with self.assertRaisesRegex(ValueError, 'Leakage'):
            check(bad)

    def test_bad_box_rejected(self):
        bad = Path(self.temp.name)/'badbox'
        shutil.copytree(self.root, bad)
        m = json.loads((bad/'manifest.json').read_text())
        name = 'DJI_0915_0004_50m'
        path = bad/m['videos'][name]['labels']
        rows = [json.loads(line) for line in path.read_text().splitlines()]
        rows[0]['boxes'][0]['xyxy'] = [60, 10, 70, 20]
        path.write_text(''.join(json.dumps(r)+'\n' for r in rows))
        with self.assertRaisesRegex(ValueError, 'labels changed'):
            check(bad)
        from ocean_sim.episode import sha256
        m['videos'][name]['labels_sha256'] = sha256(path)
        (bad/'manifest.json').write_text(json.dumps(m))
        with self.assertRaisesRegex(ValueError, 'outside'):
            check(bad)

    def test_frame_access_and_bins(self):
        path = self.videos/'DJI_0915_0004_50m.mp4'
        got = list(frames(path, (64, 48), [4, 1, 4]))
        self.assertEqual([i for i, _ in got], [1, 4])
        for i, image in got:
            pixel = image.getpixel((32, 24))
            self.assertLess(max(abs(a-b) for a, b in zip(pixel, COLORS[i])), 12)
        early = frames(path, (64, 48), [0, 1, 2, 3])
        next(early)
        early.close()  # must not hang
        self.assertEqual([size_bin(w) for w in (3, 16, 40, 64)], ['<16', '16-32', '32-64', '>=64'])


if __name__ == '__main__':
    unittest.main()
