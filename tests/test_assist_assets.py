from http.client import HTTPConnection
from pathlib import Path
import importlib.util
import shutil
import subprocess
import sys
import tempfile
from threading import Thread
import unittest
import zipfile

from ocean_sim.runtime.assist_web.server import serve
from ocean_sim.runtime.storage import RunStore


class AssistAssetTests(unittest.TestCase):
    def test_review_page_serves_design_assets_and_operator_script(self):
        with tempfile.TemporaryDirectory() as tmp:
            RunStore(tmp).write_run({"run_id": "r-1"})
            with serve(Path(tmp), 0) as server:
                worker = Thread(target=server.serve_forever, daemon=True)
                worker.start()
                conn = HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                try:
                    for path, expected in [("/", b"/runtime/assist_web/app.js"),
                                           ("/runtime/assist_web/app.js", b"/api/events"),
                                           ("/ui/tokens.css", b"--c-")]:
                        conn.request("GET", path)
                        response = conn.getresponse()
                        body = response.read()
                        self.assertEqual(response.status, 200, path)
                        self.assertIn(expected, body, path)
                finally:
                    conn.close()
                    server.shutdown()
                    worker.join()

    def test_wheel_contains_assist_web_assets_needed_for_offline_serve(self):
        if importlib.util.find_spec('setuptools') is None:
            self.skipTest('setuptools fehlt; mit `uv sync --group test` installierbar')
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(__file__).resolve().parents[1]
            build = Path(tmp) / 'build-source'
            build.mkdir()
            for name in ('pyproject.toml', 'README.md'):
                shutil.copy2(root / name, build / name)
            shutil.copytree(root / 'src', build / 'src', ignore=shutil.ignore_patterns('__pycache__', '*.egg-info'))
            built = subprocess.run([sys.executable, '-c',
                                    'from setuptools.build_meta import build_wheel; build_wheel("dist")'],
                                   cwd=build, capture_output=True, text=True, timeout=30)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            wheels = list((build / 'dist').glob('*.whl'))
            self.assertEqual(len(wheels), 1)
            with zipfile.ZipFile(wheels[0]) as wheel:
                packaged = set(wheel.namelist())
        expected = {
            "ocean_sim/runtime/assist_web/index.html",
            "ocean_sim/runtime/assist_web/app.js",
        }
        self.assertTrue(expected.issubset(packaged), f"missing wheel assets: {expected - packaged}")


if __name__ == "__main__":
    unittest.main()
