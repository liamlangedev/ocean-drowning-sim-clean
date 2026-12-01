"""Render additional demo scenes, independently of the fixed benchmark splits."""
import argparse
from pathlib import Path

from ocean_sim.config import MOTIONS, load
from ocean_sim.episode import render

# Each tuple gives a motion profile per actor. Repeated classes have independent IDs and seeds.
SCENES = {
    'Einzelner Brustschwimmer': ('breaststroke',),
    'Zwei Schwimmstile': ('crawl', 'breaststroke'),
    'Drei beim Wassertreten': ('turn', 'scull', 'steady'),
    'Gleitphase neben Kraulgruppe': ('glide', 'crawl', 'crawl', 'breaststroke', 'glide'),
    'Gruppe mit kurzen Bewegungsstößen': ('scull', 'turn', 'short_bursts', 'glide', 'crawl', 'steady'),
    'Zwei treibende Personen': ('drifting', 'slow_roll'),
    'Sieben in bewegter See': ('turn', 'irregular', 'breaststroke', 'scull', 'slow_roll', 'glide', 'crawl'),
    'Voller Badeabschnitt': ('crawl', 'breaststroke', 'glide', 'turn', 'scull', 'steady', 'short_bursts', 'slow_roll'),
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--engine', choices=['preview','cycles'], default='preview')
    parser.add_argument('--blender', default='blender')
    parser.add_argument('--media-profile', choices=['water-frames','video'], default='water-frames')
    args = parser.parse_args()
    classes = {profile: label for label, profiles in MOTIONS.items() for profile in profiles}
    for i, profiles in enumerate(SCENES.values()):
        cfg = load(Path(__file__).resolve().parents[1]/'configs/scene_defaults.json')
        cfg.update(seed=801+i, actors=[classes[p] for p in profiles], motion_profiles=list(profiles), frames=24, fps=8)
        cfg['wave']['amplitude'] = (.04,.12,.24,.08,.33,.21,.52,.16)[i]
        if args.engine == 'preview':
            cfg.update(width=640, height=360)
        render(cfg, args.output/f'variant-{i+1:02}', engine=args.engine, blender=args.blender, samples=8, media_profile=args.media_profile)


if __name__ == '__main__':
    main()
