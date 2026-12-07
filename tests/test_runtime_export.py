import shutil
import tempfile
import unittest
from pathlib import Path

from ocean_sim.config import load
from ocean_sim.episode import render
from ocean_sim.runtime.contracts import load_manifest
from ocean_sim.runtime.exporter import export_runtime


class RuntimeExporterTests(unittest.TestCase):
    def _episode(self, root: Path):
        cfg = load(Path(__file__).resolve().parents[1] / "configs/scene_defaults.json")
        cfg["frames"] = 2
        cfg["width"] = 80
        cfg["height"] = 48
        cfg["camera"]["water_band_top"] = 0.0
        render(cfg, root, engine="preview", media_profile="water-frames")

    def test_export_is_self_contained_without_truth(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            episode = base / "episode-1"
            output = base / "runtime"
            self._episode(episode)
            export_runtime(episode, output)
            shutil.rmtree(episode)
            manifest = load_manifest(output / "runtime.json")
            self.assertEqual(manifest["source"], "synthetic")
            self.assertFalse((output / "labels.jsonl").exists())
            self.assertEqual(len(manifest["cameras"]), 3)

    def test_existing_destination_is_not_overwritten(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            episode = base / "episode-1"
            output = base / "runtime"
            self._episode(episode)
            output.mkdir()
            with self.assertRaises(FileExistsError):
                export_runtime(episode, output)


if __name__ == "__main__":
    unittest.main()
