import unittest
from pathlib import Path

from ocean_sim.config import load
from ocean_sim.fusion import locate
from ocean_sim.physics import cameras, project


def config():
    return load(Path(__file__).resolve().parents[1] / "configs/scene_defaults.json")


def box_for(cam, point):
    projected = project(cam, point)
    if projected is None:
        raise AssertionError("known point must be in front of camera")
    u, v = projected
    return [u - 5, v - 12, u + 5, v + 12]


class WorldGeometryTests(unittest.TestCase):
    def test_two_measured_views_triangulate_known_point(self):
        cams = cameras(config())
        point = (1.3, -0.7, 0.0)
        rows = [{"camera": name, "box_xyxy_px": box_for(cams[name], point)} for name in ("C-L", "C-R")]
        result = locate(rows, cams)
        self.assertEqual(result["method"], "triangulated")
        for actual, expected in zip(result["xyz_m"], point):
            self.assertAlmostEqual(actual, expected, delta=0.01)

    def test_single_view_is_labeled_water_plane_not_stereo(self):
        cams = cameras(config())
        point = (0.5, 0.0, 0.0)
        result = locate([{"camera": "C-M", "box_xyxy_px": box_for(cams["C-M"], point)}], cams)
        self.assertEqual(result["method"], "water_plane")

    def test_duplicate_camera_observation_is_not_counted_as_stereo(self):
        cams = cameras(config())
        box = box_for(cams["C-L"], (0.0, 0.0, 0.0))
        result = locate([{"camera": "C-L", "box_xyxy_px": box}, {"camera": "C-L", "box_xyxy_px": box}], cams)
        self.assertNotEqual(result["method"], "triangulated")

    def test_missing_views_reports_reason(self):
        result = locate([], cameras(config()))
        self.assertEqual(result["status"], "unavailable")
        self.assertIn("insufficient", result["reason"])


if __name__ == "__main__":
    unittest.main()
