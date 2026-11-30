import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from ocean_sim import preflight

ROOT = Path(__file__).resolve().parents[1]


class PreflightTests(unittest.TestCase):
    def test_no_gpu_or_blender(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {}, clear=True):
            with patch.object(preflight.shutil, "which", return_value=None):
                report = preflight.collect(Path(temp))
        self.assertEqual(report["nvidia_gpus"], [])
        self.assertIsNone(report["blender"]["version"])
        self.assertTrue(any("CPU" in line for line in report["warnings"]))
        self.assertEqual(report["session"]["runtime"], "local")

    def test_colab_gpu_and_blender_metadata(self):
        probes = [(["Tesla T4, 15360", "malformed row"], None), (["Blender 4.5.3"], None)]
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {"COLAB_RELEASE_TAG": "test"}):
            with patch.object(preflight, "probe", side_effect=probes):
                report = preflight.collect(Path(temp))
        self.assertEqual(report["nvidia_gpus"], [{"name": "Tesla T4", "vram_mib": 15360}])
        self.assertEqual(report["blender"]["version"], "Blender 4.5.3")
        self.assertTrue(report["session"]["ephemeral_workspace"])
        self.assertIsNone(report["session"]["max_duration_minutes"])

    def test_cli_writes_manifest(self):
        with tempfile.TemporaryDirectory() as temp:
            output = Path(temp) / "environment.json"
            result = subprocess.run([sys.executable, "-m", "ocean_sim.preflight", "--output", str(output)],
                                    check=True, capture_output=True, text=True)
            self.assertEqual(json.loads(result.stdout), json.loads(output.read_text(encoding="utf-8")))

    def test_notebook_is_unexecuted_and_compiles(self):
        notebook = json.loads((ROOT / "notebooks/colab_pipeline.ipynb").read_text(encoding="utf-8"))
        self.assertEqual(notebook["nbformat"], 4)
        for cell in notebook["cells"]:
            if cell["cell_type"] == "code":
                self.assertEqual(cell["outputs"], [])
                self.assertIsNone(cell["execution_count"])
                compile("".join(cell["source"]), cell["id"], "exec")
