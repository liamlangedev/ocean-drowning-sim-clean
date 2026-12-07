"""Scoring of saved runtime runs against episode labels (no detector, no rendering)."""

import json
import unittest
from pathlib import Path

from scripts.review_score import detection_records, score, world_metrics


def write_episode(root: Path, boxes: dict, world_xy: tuple) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    actor = {'actor_id': 'a00', 'label': 'swimming', 'world_xyz_gt': [world_xy[0], world_xy[1], 0.0],
             'views': {camera: {'bbox_xyxy_px': box, 'visible': True, 'visibility': 'visible'}
                       for camera, box in boxes.items()}}
    (root / 'labels.jsonl').write_text(json.dumps({'frame': 0, 'timestamp_s': 0.0, 'actors': [actor]}) + '\n',
                                       encoding='utf-8')
    return root


def frame_with(detections: dict, world: list) -> dict:
    return {'index': 0, 'timestamp_s': 0.0, 'detections': detections, 'tracks': {}, 'world': world}


class DetectionScoringTests(unittest.TestCase):
    def test_matched_detection_keeps_score_on_both_sides(self):
        frame = frame_with({'C-M': [[10.0, 10.0, 30.0, 30.0, 0.8]]}, [])
        records = detection_records([{'frame': 0, 'actors': [
            {'world_xyz_gt': [0.0, 0.0, 0.0], 'views': {'C-M': {'bbox_xyxy_px': [10.0, 10.0, 30.0, 30.0],
                                                               'visible': True}}}]}], frame)
        self.assertEqual(records['C-M']['truths'][0][5], 0.8)
        self.assertEqual(records['C-M']['detections'][0][5], 0)

    def test_offset_detection_below_threshold_is_unmatched(self):
        records = detection_records([{'frame': 0, 'actors': [
            {'world_xyz_gt': [0.0, 0.0, 0.0], 'views': {'C-M': {'bbox_xyxy_px': [10.0, 10.0, 30.0, 30.0],
                                                               'visible': True}}}]}],
            frame_with({'C-M': [[40.0, 40.0, 60.0, 60.0, 0.9]]}, []))
        self.assertIsNone(records['C-M']['truths'][0][5])
        self.assertIsNone(records['C-M']['detections'][0][5])

    def test_invisible_actor_is_not_a_truth(self):
        records = detection_records([{'frame': 0, 'actors': [
            {'world_xyz_gt': [0.0, 0.0, 0.0], 'views': {'C-M': {'bbox_xyxy_px': [10.0, 10.0, 30.0, 30.0],
                                                               'visible': False}}}]}],
            frame_with({'C-M': []}, []))
        self.assertEqual(records['C-M']['truths'], [])


class WorldScoringTests(unittest.TestCase):
    def test_error_separates_triangulated_from_single_view(self):
        labels = [{'frame': 0, 'actors': [{'actor_id': 'a00', 'world_xyz_gt': [1.0, 2.0, 0.0], 'views': {}}]}]
        frames = [frame_with({}, [
            {'world_id': 1, 'position': {'status': 'ok', 'views': ['C-L', 'C-M'], 'xyz_m': [1.1, 2.0, 0.0],
                                         'reprojection_px': 1.2}},
            {'world_id': 2, 'position': {'status': 'ok', 'views': ['C-L'], 'xyz_m': [1.4, 2.0, 0.0],
                                         'reprojection_px': None}},
        ])]
        result = world_metrics(labels, frames)
        self.assertEqual(result['positions'], 2)
        self.assertEqual((result['triangulated'], result['single_view']), (1, 1))
        self.assertAlmostEqual(result['triangulated_median_error_m'], 0.1)
        self.assertAlmostEqual(result['single_view_median_error_m'], 0.4)

    def test_entry_far_from_every_actor_is_dropped(self):
        labels = [{'frame': 0, 'actors': [{'actor_id': 'a00', 'world_xyz_gt': [0.0, 0.0, 0.0], 'views': {}}]}]
        frames = [frame_with({}, [{'world_id': 1, 'position': {'status': 'ok', 'views': ['C-L'],
                                                               'xyz_m': [9.0, 9.0, 0.0]}}])]
        self.assertEqual(world_metrics(labels, frames)['positions'], 0)


class ScoreTests(unittest.TestCase):
    def test_score_reports_recall_and_tile_size(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            episode = write_episode(base / 'scene', {'C-M': [10.0, 10.0, 30.0, 30.0]}, (0.5, 0.5))
            result = base / 'scene-tile-256.json'
            result.write_text(json.dumps({'frames': [frame_with(
                {'C-M': [[10.0, 10.0, 30.0, 30.0, 0.9]]},
                [{'world_id': 1, 'position': {'status': 'ok', 'views': ['C-L', 'C-M'], 'xyz_m': [0.5, 0.6, 0.0],
                                              'reprojection_px': 0.5}}])]}), encoding='utf-8')
            report = score(episode, result)
            self.assertEqual(report['tile_size'], 256)
            self.assertEqual(report["detection"]["0.5"]["at_050"]["recall"], 1.0)
            self.assertEqual(report['world']['triangulated'], 1)
            self.assertAlmostEqual(report['world']['median_error_m'], 0.1)

    def test_frame_mismatch_is_rejected(self):
        import tempfile
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            episode = write_episode(base / 'scene', {'C-M': [10.0, 10.0, 30.0, 30.0]}, (0.0, 0.0))
            result = base / 'scene-tile-256.json'
            result.write_text(json.dumps({'frames': [frame_with({'C-M': []}, []),
                                                     frame_with({'C-M': []}, [])]}), encoding='utf-8')
            with self.assertRaises(ValueError):
                score(episode, result)


if __name__ == '__main__':
    unittest.main()
