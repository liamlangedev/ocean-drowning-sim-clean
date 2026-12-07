import unittest

from ocean_sim.fusion import associate
from ocean_sim.physics import cameras, project
from pathlib import Path
from ocean_sim.config import load


class WorldAssociationTests(unittest.TestCase):
    def setUp(self):
        self.cameras = cameras(load(Path(__file__).resolve().parents[1] / "configs/scene_defaults.json"))

    def _obs(self, camera, track_id, point):
        uv = project(self.cameras[camera], point)
        self.assertIsNotNone(uv)
        u, v = uv
        return {"camera": camera, "track_id": track_id, "center_px": [u, v],
                "box_xyxy_px": [u-5, v-10, u+5, v+10]}

    def test_different_camera_local_ids_can_group(self):
        point = (0.4, 0.1, 0.0)
        groups = associate([self._obs("C-L", 7, point), self._obs("C-R", 91, point)], self.cameras)
        self.assertEqual(len(groups), 1)
        self.assertEqual({row["track_id"] for row in groups[0]["observations"]}, {7, 91})
        self.assertEqual(groups[0]["position"]["method"], "triangulated")

    def test_nearby_distinct_people_are_not_forced_into_one_group(self):
        first = (0.0, 0.0, 0.0)
        second = (0.2, 0.0, 0.0)
        groups = associate([self._obs("C-L", 1, first), self._obs("C-R", 2, second)],
                           self.cameras, max_distance_m=0.1)
        self.assertEqual(len(groups), 2)

    def test_geometrically_inconsistent_close_pair_stays_unassociated(self):
        first = (0.0, 0.0, 0.0)
        second = (1.0, 0.0, 0.0)
        groups = associate([self._obs("C-L", 1, first), self._obs("C-R", 2, second)],
                           self.cameras, max_distance_m=2.0)
        self.assertEqual(len(groups), 2)
        self.assertTrue(all(len(group["observations"]) == 1 for group in groups))

    def test_ambiguous_cross_camera_matches_are_kept_separate(self):
        person_a = (0.0, 0.0, 0.0)
        person_b = (0.08, 0.0, 0.0)
        # One C-L track is equally plausible for either C-R track; association
        # must not pick a camera-order-dependent identity.
        groups = associate([self._obs("C-L", 1, person_a), self._obs("C-R", 2, person_a),
                            self._obs("C-R", 3, person_b)], self.cameras, max_distance_m=1.0)
        self.assertEqual(len(groups), 3)
        self.assertTrue(all(len(group["observations"]) == 1 for group in groups))

    def test_rejects_invalid_association_threshold(self):
        with self.assertRaises(ValueError):
            associate([], self.cameras, max_distance_m=float("nan"))

    def test_same_camera_observations_do_not_merge(self):
        groups = associate([self._obs("C-M", 1, (0, 0, 0)), self._obs("C-M", 2, (0.1, 0, 0))], self.cameras)
        self.assertEqual(len(groups), 2)


if __name__ == "__main__":
    unittest.main()
