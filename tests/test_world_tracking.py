import unittest

from ocean_sim.runtime.world_tracking import WorldTracker


def group(x, y=0.0):
    return {"observations": [], "position": {"status": "ok", "method": "triangulated", "xyz_m": [x, y, 0.0]}}


class WorldTrackerTests(unittest.TestCase):
    def test_local_camera_ids_are_not_used_for_world_identity(self):
        tracker = WorldTracker(max_distance_m=1.0)
        first = tracker.update(0, [group(0.0)])[0]["world_id"]
        second = tracker.update(1, [group(0.1)])[0]["world_id"]
        self.assertEqual(first, second)

    def test_neighbours_remain_separate_when_two_groups_are_measured(self):
        tracker = WorldTracker(max_distance_m=0.1)
        result = tracker.update(0, [group(0.0), group(1.0)])
        self.assertEqual({row["world_id"] for row in result}, {1, 2})

    def test_unavailable_geometry_never_gets_fake_world_id(self):
        tracker = WorldTracker()
        result = tracker.update(0, [{"observations": [], "position": {"status": "unavailable"}}])
        self.assertIsNone(result[0]["world_id"])
        self.assertEqual(result[0]["identity_status"], "unavailable")


if __name__ == "__main__":
    unittest.main()
