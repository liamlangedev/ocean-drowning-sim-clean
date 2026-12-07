"""Blender-independent periodic pose sampling using shortest-path quaternion SLERP."""

import json
import math
from pathlib import Path

REQUIRED_BONES = ('Root', 'pelvis', 'head', 'upperarm_l', 'upperarm_r', 'lowerarm_l',
                  'lowerarm_r', 'thigh_l', 'thigh_r', 'calf_l', 'calf_r')


def _unit(q):
    if not isinstance(q, (list, tuple)) or len(q) != 4 or any(type(v) not in (int, float) or not math.isfinite(v) for v in q):
        raise ValueError('quaternion must contain four finite numbers')
    norm = math.sqrt(sum(v * v for v in q))
    if norm < 1e-12 or abs(norm - 1.0) > 1e-5:
        raise ValueError('quaternion must be normalized')
    return tuple(v / norm for v in q)


def _normalized(values):
    norm = math.sqrt(sum(v * v for v in values))
    if norm < 1e-12 or not math.isfinite(norm):
        raise ValueError('cannot normalize quaternion')
    return tuple(v / norm for v in values)


def slerp(a, b, t):
    """Interpolate unit (x,y,z,w) quaternions on the shortest arc."""
    if type(t) not in (int, float) or not math.isfinite(t) or not 0 <= t <= 1:
        raise ValueError('interpolation fraction must be finite and in [0, 1]')
    a, b = _unit(a), _unit(b)
    dot = sum(x * y for x, y in zip(a, b))
    if dot < 0:
        b = tuple(-v for v in b)
        dot = -dot
    dot = min(1.0, max(-1.0, dot))
    if dot > 0.9995:
        return _normalized(tuple(x + t * (y - x) for x, y in zip(a, b)))
    theta = math.acos(dot)
    scale_a = math.sin((1 - t) * theta) / math.sin(theta)
    scale_b = math.sin(t * theta) / math.sin(theta)
    return _unit(tuple(scale_a * x + scale_b * y for x, y in zip(a, b)))


def _validate(motion):
    if not isinstance(motion, dict) or set(motion) != {'schema_version', 'name', 'period_s', 'keyframes', 'bones'}:
        raise ValueError('motion requires schema_version, name, period_s, keyframes, bones')
    if type(motion['schema_version']) is not int or motion['schema_version'] != 1:
        raise ValueError('motion schema_version must be 1')
    period = motion['period_s']
    if type(period) not in (int, float) or not math.isfinite(period) or period <= 0:
        raise ValueError('period_s must be finite and positive')
    times = motion['keyframes']
    if not isinstance(times, list) or len(times) < 2 or times[0] != 0 or times[-1] >= period:
        raise ValueError('keyframes must begin at zero and lie within the cycle')
    if any(type(t) not in (int, float) or not math.isfinite(t) for t in times) or any(b <= a for a, b in zip(times, times[1:])):
        raise ValueError('keyframe times must be finite and strictly increasing')
    bones = motion['bones']
    if not isinstance(bones, dict) or set(bones) != set(REQUIRED_BONES):
        raise ValueError('motion must provide every required rig bone exactly')
    for bone, rotations in bones.items():
        if not isinstance(rotations, list) or len(rotations) != len(times):
            raise ValueError(f'{bone} must have one quaternion per keyframe')
        for q in rotations:
            _unit(q)
    return motion


def load_motion(path):
    try:
        return _validate(json.loads(Path(path).read_text(encoding='utf-8')))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f'cannot load motion profile {path}') from exc


def sample_motion(profile, time_s):
    """Sample a motion mapping or JSON path into per-bone local (x,y,z,w) quaternions."""
    motion = load_motion(profile) if isinstance(profile, (str, Path)) else _validate(profile)
    return pose_at(motion, time_s)


def pose_at(motion, time_s):
    """Return per-bone (x,y,z,w) pose at periodic time; root translation is separate."""
    _validate(motion)
    if type(time_s) not in (int, float) or not math.isfinite(time_s):
        raise ValueError('time_s must be finite')
    period, times = motion['period_s'], motion['keyframes']
    phase = time_s % period
    for i, right in enumerate(times[1:], start=1):
        if phase <= right:
            left = times[i - 1]
            fraction = (phase - left) / (right - left)
            return {bone: slerp(values[i - 1], values[i], fraction)
                    for bone, values in motion['bones'].items()}
    left = times[-1]
    fraction = (phase - left) / (period - left)
    return {bone: slerp(values[-1], values[0], fraction)
            for bone, values in motion['bones'].items()}
