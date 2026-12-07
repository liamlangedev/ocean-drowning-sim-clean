"""Seeded height-field waves and stylized actor kinematics (not medical behavior)."""

import math as m
from random import Random

from .config import camera_names


def dot(a, b):
    return sum(x * y for x, y in zip(a, b))


def sub(a, b):
    return tuple(x - y for x, y in zip(a, b))


def unit(v):
    n = m.sqrt(dot(v, v))
    return tuple(x / n for x in v)


def cross(a, b):
    return (a[1]*b[2] - a[2]*b[1], a[2]*b[0] - a[0]*b[2], a[0]*b[1] - a[1]*b[0])


class Ocean:
    def __init__(self, cfg):
        p = cfg["wave"]
        rng = Random(cfg["seed"] ^ 0x2AB9)
        weights = [rng.uniform(0.5, 1.5) for _ in range(p["components"])]
        self.waves = []
        for weight in weights:
            k = m.tau / rng.uniform(*p["wavelength"])
            angle = rng.uniform(0, m.tau)
            self.waves.append((p["amplitude"] * weight / sum(weights), k*m.cos(angle), k*m.sin(angle),
                               m.sqrt(9.81*k), rng.uniform(0, m.tau)))
        self.drift = p["drift"]
        self.duration = cfg["frames"] / cfg["fps"]

    def regime(self, t):
        # Smooth variation across each episode; both regimes are used by every class.
        return 0.58 + 0.42 * (1 - m.cos(m.pi * min(1, max(0, t / self.duration)))) / 2

    def surface(self, x, y, t):
        h = dx = dy = 0.0
        for a, kx, ky, w, p in self.waves:
            phase = kx*x + ky*y - w*t + p
            h += a * m.sin(phase)
            slope = a * m.cos(phase)
            dx += slope * kx
            dy += slope * ky
        g = self.regime(t)
        return (x, y, g*h), unit((-g*dx, -g*dy, 1))


class Actor:
    def __init__(self, cfg, index):
        self.id = f"a{index:02d}"
        self.label = cfg["actors"][index]
        self.profile = cfg['motion_profiles'][index] if 'motion_profiles' in cfg else None
        self.duration = cfg["frames"] / cfg["fps"]
        rng = Random(cfg["seed"] * 143971 + index)
        slots = list(range(8))
        Random(cfg["seed"] ^ 15873).shuffle(slots)
        slot = slots[index]
        rx, ry = cfg["camera"]["roi"]
        self.x0 = ((slot % 4 - 1.5) * 0.20 + rng.uniform(-0.025, 0.025)) * rx
        self.y0 = ((slot // 4 - 0.5) * 0.55 + rng.uniform(-0.03, 0.03)) * ry
        self.yaw = rng.uniform(-0.6, 0.6)
        self.phase = rng.uniform(0, m.tau)
        self.cadence = rng.uniform(0.84, 1.16)
        self.scale = rng.uniform(0.88, 1.12)
        self.transition = self.duration * rng.uniform(0.42, 0.66)
        self.direction = rng.choice((-1, 1))
        self.skin = rng.uniform(0.37, 0.72)
        self.suit_hue = rng.random()

    def pose(self, ocean, t):
        label = self.label
        f = t / self.duration
        p = m.tau * self.cadence * t + self.phase
        if label == "swimming":
            x, y = self.x0 + self.direction * 0.67 * min(t, 1.8), self.y0 + 0.17*m.sin(p/3)
            depth, tilt, arm, state = -0.005 + 0.035*m.sin(p), 1.42, 0.9, "stroke"
        elif label == "treading_safe":
            x, y = self.x0 + 0.11*m.sin(p/2), self.y0 + 0.10*m.cos(p/2)
            depth, tilt, arm, state = 0.15 + 0.04*m.sin(p), 0.19, 0.38, "steady"
        elif label == "active_drowning":
            onset = t >= self.transition
            x, y = self.x0 + 0.10*m.sin(p), self.y0 + 0.09*m.sin(p*0.72)
            depth = 0.08 + 0.12*m.sin(p*1.3) - (0.19 * (f - self.transition/self.duration) if onset else 0)
            tilt, arm, state = 0.10 + 0.13*m.sin(p), (0.56 if onset else 1.18), ("fatigued" if onset else "irregular")
        else:
            onset = t >= self.transition
            x, y = self.x0, self.y0
            depth = -0.025 - 0.22*min(1, max(0, (t-self.transition) / max(self.duration-self.transition, 0.01)))
            tilt, arm, state = 1.5 + 0.09*m.sin(p/3), 0.05, ("submerging" if onset else "drifting")
        yaw = self.yaw
        roll = 0.09*m.sin(p/2)
        arm_phase = m.pi if label == 'swimming' else 1.4
        if self.profile == 'breaststroke':
            x = self.x0 + self.direction*(.42*t + .06*(m.sin(p)-m.sin(self.phase)))
            depth += .065*m.cos(p)
            tilt, arm, arm_phase = 1.12, .85, 0
        elif self.profile == 'glide':
            x = self.x0 + self.direction*.52*t
            tilt, arm, arm_phase = 1.5, .12, 0
        elif self.profile == 'turn':
            yaw += 1.1*t
            arm = .55
        elif self.profile == 'scull':
            x += self.direction*.18*t
            arm, arm_phase = .72, .3
        elif self.profile == 'short_bursts':
            arm *= .25 + .75*max(0, m.sin(p*.6))
            depth += .08*m.sin(p*1.7)
        elif self.profile == 'slow_roll':
            roll += .7*m.sin(p*.22)
            depth += .025*m.sin(p*.4)
        x += ocean.drift[0]*t
        y += ocean.drift[1]*t
        pos, normal = ocean.surface(x, y, t)
        rotation = (tilt, roll, yaw + (m.pi/2 if self.direction > 0 else -m.pi/2))
        return {"world_xyz_gt": (x, y, pos[2] + depth), "orientation_xyz_rad": rotation,
                "water_height_m": pos[2], "water_normal": normal,
                "head_water_offset_m": depth, "motion_state": state,
                **({'motion_profile': self.profile} if self.profile is not None else {}),
                "arm_angles": [arm*m.sin(p), arm*m.sin(p + arm_phase)]}

    def sample(self, ocean, t):
        result = self.pose(ocean, t)
        eps = 0.001
        xy0 = self.pose(ocean, max(0, t-eps))["world_xyz_gt"]
        xy1 = self.pose(ocean, t+eps)["world_xyz_gt"]
        dt = t+eps-max(0, t-eps)
        velocity = tuple((b-a)/dt for a, b in zip(xy0, xy1))
        return {**result, "actor_id": self.id, "label": self.label, "velocity_m_s": velocity,
                "relative_velocity_m_s": (velocity[0]-ocean.drift[0], velocity[1]-ocean.drift[1], velocity[2]),
                "submerged_head_center": result["head_water_offset_m"] < 0}


def cameras(cfg):
    c = cfg["camera"]
    w, h = cfg["width"], cfg["height"]
    out = {}
    for name, x, extra in (("C-L", -c["baseline"]/2, 0), ("C-M", 0, .4), ("C-R", c["baseline"]/2, 0)):
        if name not in camera_names(cfg):
            continue
        center = (x, -c["distance"], c["height"] + extra)
        forward = unit(sub((0, 0, c.get('target_height',0)), center))
        right = unit(cross(forward, (0, 0, 1)))
        up = cross(right, forward)
        f = w / (2*m.tan(m.radians(c["fov_degrees"])/2))
        out[name] = {"center": center, "forward": forward, "right": right, "up": up,
                     "intrinsics": [[f, 0, w/2], [0, f, h/2], [0, 0, 1]],
                     "size": [w, h], "water_band_xyxy_px": [0, round(c.get('water_band_top',0)*h), w, h],
                     "distortion": [0, 0, 0, 0, 0],
                     "shutter": "global_instantaneous", "fps": cfg["fps"]}
    return out


def water_render_box(camera):
    """Pixel-aligned band used by native PNGs and optional YUV420 replay."""
    w, h = camera['size']
    x0, y0, x1, y1 = camera.get('water_band_xyxy_px', [0, 0, w, h])
    x0, y0 = x0 + x0 % 2, y0 + y0 % 2
    x1, y1 = x1 - x1 % 2, y1 - y1 % 2
    if x1 <= x0 or y1 <= y0:
        raise ValueError('Wasserband ist zu klein zum Rendern')
    return x0, y0, x1, y1


def cropped_camera(camera, box):
    x0, y0, x1, y1 = box
    intrinsics = [list(row) for row in camera['intrinsics']]
    intrinsics[0][2] -= x0
    intrinsics[1][2] -= y0
    w, h = x1-x0, y1-y0
    return {**camera, 'size': [w, h], 'intrinsics': intrinsics,
            'water_band_xyxy_px': [0, 0, w, h], 'render_box_xyxy_px': list(box)}


def project(camera, point):
    v = sub(point, camera["center"])
    z = dot(v, camera["forward"])
    if z <= 1e-8:
        return None
    (fx, _, cx), (_, fy, cy), _ = camera["intrinsics"]
    return cx + fx*dot(v, camera["right"])/z, cy - fy*dot(v, camera["up"])/z


def roi_points(cfg):
    w, h = cfg["camera"]["roi"]
    return [(x*w/2, y*h/2, z) for x in (-1, 1) for y in (-1, 1) for z in (-0.4, 1.0)]


def in_image(camera, uv):
    w, h = camera["size"]
    return uv is not None and 0 <= uv[0] < w and 0 <= uv[1] < h
