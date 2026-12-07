import copy
import unittest
from test_runtime_contracts import _fixture
from ocean_sim.runtime.contracts import validate_manifest

class CalibrationValidationTests(unittest.TestCase):
    def test_rejects_degenerate_camera_basis(self):
        root, manifest = _fixture()
        self.addCleanup(lambda: __import__('shutil').rmtree(root))
        invalid = copy.deepcopy(manifest)
        invalid["cameras"]["C-M"]["calibration"]["forward"] = [0.0, 0.0, 0.0]
        with self.assertRaisesRegex(ValueError, "basis"):
            validate_manifest(invalid, root=root, decode=False)

    def test_rejects_non_orthogonal_camera_basis(self):
        root, manifest = _fixture()
        self.addCleanup(lambda: __import__('shutil').rmtree(root))
        invalid = copy.deepcopy(manifest)
        invalid["cameras"]["C-M"]["calibration"]["right"] = [1.0, 0.0, -1.0]
        with self.assertRaisesRegex(ValueError, "basis"):
            validate_manifest(invalid, root=root, decode=False)

if __name__ == "__main__":
    unittest.main()
