"""Render wave height profiles for multiple times, without Blender."""
import argparse
from pathlib import Path

from PIL import Image, ImageDraw

from .config import load
from .physics import Ocean


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", default="configs/scene_defaults.json")
    parser.add_argument("--output", type=Path, default=Path("outputs/wave-profiles.png"))
    args = parser.parse_args()
    cfg = load(args.config)
    ocean = Ocean(cfg)
    image = Image.new("RGB", (850, 320), "white")
    draw = ImageDraw.Draw(image)
    draw.rectangle((42, 30, 810, 272), outline="#999999")
    draw.line((42, 151, 810, 151), fill="#999999")
    draw.text((44, 10), f"Wellenprofil y=0, z in m (±{cfg['wave']['amplitude']}), Seed {cfg['seed']}", fill="black")
    amplitude = max(0.01, cfg["wave"]["amplitude"])
    for index, (fraction, color) in enumerate(zip((0, .25, .5, .9), ("#1571a1", "#d04835", "#519926", "#783fb6"))):
        t = ocean.duration*fraction
        profile = [ocean.surface(-6 + 12*i/768, 0, t)[0][2] for i in range(769)]
        draw.line([(42+i, 151-119*z/amplitude) for i, z in enumerate(profile)], fill=color, width=2)
        draw.text((48+170*index, 288), f"t = {t:.2f} s", fill=color)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    image.save(args.output)


if __name__ == "__main__":
    main()
