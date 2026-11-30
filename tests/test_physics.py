import copy
import math
import unittest
from pathlib import Path

from ocean_sim.config import LABELS, load, validate
from ocean_sim.physics import Actor, Ocean, cameras, in_image, project, roi_points

ROOT = Path(__file__).resolve().parents[1]


class PhysicsTests(unittest.TestCase):
    def setUp(self):
        self.cfg = load(ROOT / "configs/scene_defaults.json")

    def test_schema(self):
        for key, value in (("typo", 24), ("fps", True), ("width", 81)):
            with self.subTest(key=key), self.assertRaises(ValueError):
                validate({**self.cfg, key: value})
        self.assertEqual(Ocean(self.cfg).waves, Ocean(copy.deepcopy(self.cfg)).waves)
        self.assertNotEqual(Ocean(self.cfg).waves, Ocean({**self.cfg, "seed": 2}).waves)

    def test_wave_bounds_and_normal(self):
        ocean = Ocean(self.cfg)
        for x in range(-5, 6):
            for t in (0, .5, 1, 2, 3):
                pos, normal = ocean.surface(x, 2, t)
                self.assertTrue(all(math.isfinite(v) for v in (*pos, *normal)))
                self.assertLessEqual(abs(pos[2]), self.cfg["wave"]["amplitude"])
                self.assertAlmostEqual(math.hypot(*normal), 1)
                hp = ocean.surface(x + 0.0001, 2, t)[0][2]
                self.assertAlmostEqual((hp-pos[2])/0.0001, -normal[0]/normal[2], places=3)

    def test_all_actors_and_transitions(self):
        a, b = Ocean(self.cfg), Ocean({**self.cfg, "wave": {**self.cfg["wave"], "amplitude": 0}})
        for index, label in enumerate(LABELS):
            actor = Actor(self.cfg, index)
            states = [actor.sample(a, t) for t in (0, .2, 2.8)]
            self.assertEqual(states, [Actor(self.cfg, index).sample(a, t) for t in (0, .2, 2.8)])
            self.assertEqual(states[0]["label"], label)
            for state in states:
                self.assertLess(math.hypot(*state["velocity_m_s"]), 8)
                self.assertTrue(all(math.isfinite(v) for v in state["orientation_xyz_rad"]))
            self.assertNotEqual(states[1]["world_xyz_gt"][2], actor.sample(b, .2)["world_xyz_gt"][2])
            self.assertEqual(states[0]["motion_state"] == states[-1]["motion_state"], index < 2)

    def test_projection(self):
        for camera in cameras(self.cfg).values():
            with self.subTest(camera=camera["center"]):
                w,h=camera['size']
                self.assertEqual((w,h),(1280,720))
                self.assertLess(math.dist(project(camera, (0,0,self.cfg['camera']['target_height'])), (w/2,h/2)),1e-10)
                uv=[project(camera,p) for p in roi_points(self.cfg)]
                self.assertTrue(all(in_image(camera,p) and camera['water_band_xyxy_px'][1]<=p[1] for p in uv))
                self.assertIsNone(project(camera, camera['center']))
                self.assertFalse(in_image(camera, (w, 10)))
                c, f, r = [camera[k] for k in ('center','forward','right')]
                point = tuple(c[i] + 2*f[i] + .25*r[i] for i in range(3))
                self.assertLess(math.dist(project(camera, point), (w/2 + .125*camera['intrinsics'][0][0], h/2)), 1e-10)
