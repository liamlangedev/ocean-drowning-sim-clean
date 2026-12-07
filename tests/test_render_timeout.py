"""Local timeout must leave no published episode or resumable partial render."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from ocean_sim.config import load
from ocean_sim.episode import render

ROOT = Path(__file__).resolve().parents[1]


class RenderTimeoutTests(unittest.TestCase):
    def test_expired_blender_budget_disposes_staging_keeps_log(self):
        config = load(ROOT / 'configs/scene_defaults.json')
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'episode'

            def sleepy(argv, **kwargs):
                # Use an actual subprocess and the timeout from the canonical caller.
                return run([sys.executable, '-c', 'import time; time.sleep(10)'], **kwargs)

            run = subprocess.run
            with patch('ocean_sim.episode.subprocess.run', side_effect=sleepy):
                with self.assertRaisesRegex(RuntimeError, 'Zeitlimit'):
                    render(config, output, timeout_s=0.1)
            self.assertFalse(output.exists())
            self.assertEqual(list(Path(tmp).iterdir()), [output.with_suffix('.render.log')])
