import json
import math
import unittest
from pathlib import Path

from ocean_sim.rendering.motion import load_motion, pose_at, slerp


class MotionTests(unittest.TestCase):
    def test_shortest_path_slerp_handles_antipodal_inputs(self):
        a = (0.0, 0.0, 0.0, 1.0)
        b = tuple(-x for x in a)
        self.assertEqual(slerp(a, b, 0.5), a)

    def test_interpolated_pose_is_normalized_and_periodic(self):
        path = Path(__file__).parents[1] / 'configs/motions/crawl.json'
        motion = load_motion(path)
        pose_start = pose_at(motion, 0.0)
        pose_end = pose_at(motion, motion['period_s'])
        self.assertEqual(pose_start, pose_end)
        for quaternion in pose_at(motion, 0.125).values():
            self.assertAlmostEqual(math.sqrt(sum(v*v for v in quaternion)), 1.0)

    def test_all_profiles_cover_required_bones_and_have_four_keyframes(self):
        folder = Path(__file__).parents[1] / 'configs/motions'
        expected = {'Root', 'pelvis', 'head', 'upperarm_l', 'upperarm_r', 'lowerarm_l',
                    'lowerarm_r', 'thigh_l', 'thigh_r', 'calf_l', 'calf_r'}
        for name in ('crawl', 'treading', 'irregular', 'floating'):
            with self.subTest(name=name):
                data = load_motion(folder / f'{name}.json')
                self.assertEqual(set(data['bones']), expected)
                self.assertEqual(len(data['keyframes']), 4)

    def test_rejects_nonunit_quaternion(self):
        malformed = {'schema_version': 1, 'name': 'bad', 'period_s': 1.0,
                     'bones': {'Root': [[0, [0, 0, 0, 2]]]}, 'keyframes': [0]}
        with self.assertRaises(ValueError):
            pose_at(malformed, 0.0)


if __name__ == '__main__':
    unittest.main()
