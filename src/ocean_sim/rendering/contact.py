"""Small render-only approximation of hand/water contact, not a fluid solver."""
import math


def hand_contact(point, previous, height, dt):
    """Return a local surface point and intensity, independent of class/label."""
    if previous is None:
        return None
    x, y, z = point
    proximity = max(0., 1. - abs(z-height)/.12)
    speed = math.dist(point, previous) / dt
    intensity = proximity * min(1., max(0., (speed-.2)/1.8))
    return ((x, y, height), intensity) if intensity > .02 else None
