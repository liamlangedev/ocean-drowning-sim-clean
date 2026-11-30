"""Run a headless Blender smoke test and independently decode the output."""

import argparse
import json
import subprocess
from pathlib import Path

from PIL import Image, ImageStat


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--blender", default="blender")
    parser.add_argument("--engine", choices=("cycles", "eevee"), default="cycles")
    parser.add_argument("--output", type=Path, default=Path("outputs/blender-smoke"))
    parser.add_argument("--scene-script", type=Path, default=Path("scripts/blender_smoke_scene.py"))
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    image_path = output / "smoke.png"
    report_path = output / "render.json"
    for artifact in (image_path, report_path):
        artifact.unlink(missing_ok=True)
    with (output / "blender.log").open("w", encoding="utf-8") as log:
        try:
            subprocess.run([args.blender, "-b", "--factory-startup", "--python-exit-code", "1", "-t", "4",
                            "--python", str(args.scene_script.resolve()), "--", str(output), args.engine],
                           stdout=log, stderr=subprocess.STDOUT, check=True, timeout=240)
        except (OSError, subprocess.SubprocessError) as exc:
            raise SystemExit(f"Blender-Smoke fehlgeschlagen; siehe {log.name}: {exc}") from exc
    report = json.loads(report_path.read_text(encoding="utf-8"))
    with Image.open(image_path, formats=["PNG"]) as image:
        image.load()
        if image.size != (160, 96) or max(ImageStat.Stat(image.convert("RGB")).var) < 1:
            raise RuntimeError("Der Smoke-Render hat falsche Masse oder ist leer.")
    report.update(valid_png=True, bytes=image_path.stat().st_size)
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
