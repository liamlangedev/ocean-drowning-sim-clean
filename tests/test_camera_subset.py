"""Scenes may declare which cameras they need; the full cluster stays the default."""

import copy
import json
import unittest
from pathlib import Path

from ocean_sim.config import CAMERAS, camera_names, load, validate
from ocean_sim.physics import cameras

SCENE = Path('outputs/quality-v4/m2-autonomous/review-set-v1/treading-calm.json')


def base_config() -> dict:
    if SCENE.exists():
        return load(SCENE)
    return validate(json.loads(json.dumps({
        'version': 1, 'seed': 101, 'fps': 8, 'frames': 16, 'width': 640, 'height': 360,
        'wave': {'amplitude': .08, 'components': 4, 'wavelength': [2.5, 9.], 'drift': [.07, .03]},
        'camera': {'baseline': 2.4, 'height': 3.2, 'distance': 14., 'fov_degrees': 56., 'roi': [8., 6.],
                   'target_height': 2.4, 'water_band_top': .44},
        'light': {'energy': 3., 'azimuth_degrees': -40., 'altitude_degrees': 38.},
        'actors': ['treading_safe'],
        'sensor': {'scale': .5, 'crf': 29, 'noise': 2.8, 'blur': 1.1, 'glare': .18, 'contrast': 1.},
    })))


class CameraSubsetTests(unittest.TestCase):
    def test_default_is_the_full_cluster(self):
        config = base_config()
        self.assertEqual(camera_names(config), CAMERAS)
        self.assertEqual(list(cameras(config)), list(CAMERAS))

    def test_single_camera_scene_builds_one_view(self):
        config = copy.deepcopy(base_config())
        config['camera']['names'] = ['C-M']
        validate(config)
        self.assertEqual(camera_names(config), ('C-M',))
        built = cameras(config)
        self.assertEqual(list(built), ['C-M'])
        self.assertEqual(built['C-M']['size'], [config['width'], config['height']])

    def test_two_camera_scene_keeps_geometry_of_outer_pair(self):
        config = copy.deepcopy(base_config())
        config['camera']['names'] = ['C-L', 'C-R']
        built = cameras(config)
        self.assertEqual(list(built), ['C-L', 'C-R'])
        baseline = built['C-R']['center'][0] - built['C-L']['center'][0]
        self.assertAlmostEqual(baseline, config['camera']['baseline'])

    def test_unknown_camera_name_is_rejected(self):
        config = copy.deepcopy(base_config())
        config['camera']['names'] = ['C-X']
        with self.assertRaises(ValueError):
            validate(config)

    def test_duplicate_camera_name_is_rejected(self):
        config = copy.deepcopy(base_config())
        config['camera']['names'] = ['C-L', 'C-L']
        with self.assertRaises(ValueError):
            validate(config)

    def test_empty_camera_list_is_rejected(self):
        config = copy.deepcopy(base_config())
        config['camera']['names'] = []
        with self.assertRaises(ValueError):
            validate(config)


if __name__ == '__main__':
    unittest.main()
