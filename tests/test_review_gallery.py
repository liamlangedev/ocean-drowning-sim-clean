"""Die Review-Galerie entsteht aus gespeicherten Läufen, ohne Modell und ohne Blender."""

import json
import tempfile
import unittest
from pathlib import Path

from PIL import Image

from scripts.build_review_gallery import build, primary


def make_scene(base: Path, scene: str, tile: int, recall_box=(10.0, 10.0, 30.0, 40.0)) -> None:
    episode = base / 'review-set-v1' / scene
    (episode / 'frames' / 'C-M').mkdir(parents=True, exist_ok=True)
    Image.new('RGB', (64, 48), (40, 60, 90)).save(episode / 'frames' / 'C-M' / '000000.png')
    (episode / 'labels.jsonl').write_text(json.dumps({
        'frame': 0, 'timestamp_s': 0.0,
        'actors': [{'actor_id': 'a00', 'label': 'swimming', 'world_xyz_gt': [0.1, 0.2, 0.0],
                    'views': {'C-M': {'bbox_xyxy_px': list(recall_box), 'visible': True}}}]}) + '\n',
        encoding='utf-8')
    result = base / 'review-inference-v2' / scene / f'tile-{tile}.json'
    result.parent.mkdir(parents=True, exist_ok=True)
    result.write_text(json.dumps({'frames': [{
        'index': 0, 'timestamp_s': 0.0,
        'detections': {'C-M': [[10.0, 10.0, 30.0, 40.0, 0.9]]}, 'tracks': {'C-M': []},
        'world': [{'world_id': 1, 'position': {'status': 'ok', 'views': ['C-L', 'C-M'],
                                               'xyz_m': [0.1, 0.25, 0.0], 'reprojection_px': 0.4}}]}]}),
        encoding='utf-8')
    report = {'scene': scene, 'episode': str(episode), 'result': str(result), 'tile_size': tile, 'frames': 1,
              'detection': {'0.3': {'iou': 0.3, 'detections': 1, 'truths': 1,
                                    'at_010': {'recall': 1.0}, 'at_050': {'recall': 1.0}},
                            '0.5': {'iou': 0.5, 'detections': 1, 'truths': 1,
                                    'at_010': {'recall': 1.0}, 'at_050': {'recall': 1.0}}},
              'world': {'positions': 1, 'median_error_m': 0.05, 'p90_error_m': 0.05, 'triangulated': 1,
                        'triangulated_median_error_m': 0.05, 'single_view': 0, 'single_view_median_error_m': None},
              'world_details': []}
    (result.parent / 'score.json').write_text(json.dumps({'reports': [report]}), encoding='utf-8')


class GalleryTests(unittest.TestCase):
    def test_build_writes_page_and_frame_crops(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            make_scene(base, 'scene-a', 256)
            index = build(base, base / 'gallery')
            page = index.read_text(encoding='utf-8')
            self.assertIn('scene-a', page)
            self.assertIn('Median-Recall', page)
            self.assertIn('Grenze, die offen bleibt', page)
            self.assertTrue((base / 'gallery' / 'tokens.css').is_file())
            self.assertIn('scene-card', page)
            self.assertIn('signal--ok', page)
            self.assertIn('Wie gut der Detektor die Figuren findet', page)
            self.assertTrue(list((base / 'gallery' / 'frames').glob('*.jpg')))

    def test_primary_prefers_256_and_keeps_single_other_runs(self):
        class FakeCard:
            def __init__(self, scene, tile):
                self.series = 'review-inference-v2'
                self.scene = scene
                self.report = {'tile_size': tile}

        cards = [FakeCard('scene-a', 384), FakeCard('scene-a', 256), FakeCard('scene-b', 480)]
        chosen = primary(cards)
        self.assertEqual(sorted(card.scene for card in chosen), ['scene-a', 'scene-b'])
        self.assertEqual(next(card for card in chosen if card.scene == 'scene-a').report['tile_size'], 256)

    def test_empty_root_is_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.assertRaises(ValueError):
                build(Path(directory), Path(directory) / 'gallery')


if __name__ == '__main__':
    unittest.main()
