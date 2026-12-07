"""Strict, versioned JSON scene configuration (stdlib-only for Blender)."""

import hashlib
import json
import math
from pathlib import Path
from tempfile import NamedTemporaryFile

LABELS = ("swimming", "treading_safe", "active_drowning", "passive_drowning")
MOTIONS = {'swimming': ('crawl', 'breaststroke', 'glide'), 'treading_safe': ('steady', 'turn', 'scull'),
           'active_drowning': ('irregular', 'short_bursts'), 'passive_drowning': ('drifting', 'slow_roll')}
CAMERAS = ("C-L", "C-M", "C-R")


def camera_names(cfg):
    """Camera subset declared by the scene; defaults to the full three-camera cluster."""
    camera = cfg.get("camera") if isinstance(cfg, dict) else None
    return tuple(camera.get("names", CAMERAS)) if isinstance(camera, dict) else CAMERAS


def keys(value, expected, where):
    if not isinstance(value, dict):
        raise ValueError(f"{where}: Objekt erwartet")
    unknown = value.keys() - set(expected)
    missing = set(expected) - value.keys()
    if unknown or missing:
        raise ValueError(f"{where}: unbekannt={sorted(unknown)}, fehlt={sorted(missing)}")


def number(value, lo, hi, where, integer=False):
    if (type(value) not in ((int,) if integer else (int, float)) or
            not lo <= value <= hi or not math.isfinite(value)):
        raise ValueError(f"{where}: {'Ganzzahl' if integer else 'Zahl'} in [{lo}, {hi}] erwartet")


def pair(value, lo, hi, where):
    if not isinstance(value, list) or len(value) != 2:
        raise ValueError(f"{where}: zwei Werte erwartet")
    for i, item in enumerate(value):
        number(item, lo, hi, f"{where}[{i}]")


def validate(cfg):
    optional = ('motion_profiles',) if isinstance(cfg, dict) and 'motion_profiles' in cfg else ()
    keys(cfg, (*optional, "version", "seed", "fps", "frames", "width", "height", "wave", "camera", "light", "actors", "sensor"), "scene")
    for k, lo, hi in (("version", 1, 1), ("seed", 0, 2**32 - 1), ("fps", 1, 60),
                      ("frames", 2, 3600), ("width", 80, 3840), ("height", 48, 2160)):
        number(cfg[k], lo, hi, k, True)
    if cfg["width"] % 2 or cfg["height"] % 2:
        raise ValueError("width/height: gerade Maße für YUV420 erforderlich")
    if not isinstance(cfg["actors"], list) or not cfg["actors"] or len(cfg["actors"]) > 8 or any(
            not isinstance(label, str) or label not in LABELS for label in cfg["actors"]):
        raise ValueError(f"actors: 1–8 Einträge aus {LABELS} erwartet")
    if 'motion_profiles' in cfg:
        profiles = cfg['motion_profiles']
        if not isinstance(profiles, list) or len(profiles) != len(cfg['actors']) or any(
                p not in MOTIONS[label] for p, label in zip(profiles, cfg['actors'])):
            raise ValueError('motion_profiles: ein passendes Bewegungsprofil pro Person erforderlich')
    wave, cam, light, sensor = (cfg[k] for k in ("wave", "camera", "light", "sensor"))
    keys(wave, ("amplitude", "components", "wavelength", "drift"), "wave")
    number(wave["amplitude"], 0, 1.2, "wave.amplitude")
    number(wave["components"], 1, 12, "wave.components", True)
    pair(wave["wavelength"], 1, 30, "wave.wavelength")
    if wave["wavelength"][0] > wave["wavelength"][1]:
        raise ValueError("wave.wavelength: Minimum größer als Maximum")
    pair(wave["drift"], -0.5, 0.5, "wave.drift")
    # Older manifests are still replayable with the original target and full-frame crop.
    cam_keys = ("baseline", "height", "distance", "fov_degrees", "roi")
    keys(cam, (*cam_keys, *(k for k in ("target_height", "water_band_top", "names") if isinstance(cam,dict) and k in cam)), "camera")
    if "names" in cam:
        names = cam["names"]
        if (not isinstance(names, list) or not names or len(names) > len(CAMERAS)
                or len(set(names)) != len(names) or any(n not in CAMERAS for n in names)):
            raise ValueError(f"camera.names: 1–{len(CAMERAS)} eindeutige Einträge aus {CAMERAS} erwartet")
    number(cam.get("target_height",0),-5,8,"camera.target_height")
    number(cam.get("water_band_top",0),0,.8,"camera.water_band_top")
    keys(light, ("energy", "azimuth_degrees", "altitude_degrees"), "light")
    keys(sensor, ("scale", "crf", "noise", "blur", "glare", "contrast"), "sensor")
    for group, vals in (("camera", {"baseline": (0.1, 10), "height": (1, 15), "distance": (6, 80),
                                     "fov_degrees": (15, 85)}),
                        ("light", {"energy": (0, 10), "azimuth_degrees": (-360, 360), "altitude_degrees": (1, 90)}),
                        ("sensor", {"scale": (0.2, 1), "crf": (0, 51), "noise": (0, 40), "blur": (0, 8),
                                     "glare": (0, 1), "contrast": (0.2, 2)})):
        for k, (lo, hi) in vals.items():
            number(cfg[group][k], lo, hi, f"{group}.{k}", k == "crf")
    pair(cam["roi"], 1, 20, "camera.roi")
    if cam["roi"][1] / 2 >= cam["distance"]:
        raise ValueError("camera.roi: ROI muss vor dem Kameracluster liegen")
    return cfg


def load(path):
    return validate(json.loads(Path(path).read_text(encoding="utf-8")))


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()).hexdigest()


def dump(path, value):
    """Atomically save JSON; simultaneous writers never share a staging file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    pending = None
    try:
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                prefix=f".{path.name}.", suffix=".pending", delete=False) as stream:
            pending = Path(stream.name)
            stream.write(raw)
        pending.replace(path)
    finally:
        if pending is not None:
            pending.unlink(missing_ok=True)
