"""Bake body-space stroke guides onto the existing MPFB game_engine rig.

Run in Blender with the checked asset; output is local quaternion keyframes,
not a new runtime dependency or imported motion-capture data.
"""
import argparse
import json
from math import cos, radians, tau
from pathlib import Path
import sys

from mathutils import Quaternion, Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'src'))
from ocean_sim.rendering.human import load_human
from ocean_sim.rendering.motion import REQUIRED_BONES

# Body frame: +X left, -Y chest, +Z head. Pairs are upper/forearm directions.
# The opposite crawl arm uses the same cycle, mirrored and half a stroke later.
GUIDES = {
    'crawl': (1.0, (
        ((.23,-.16,.96), (.10,-.07,.99)),  # entry and reach
        ((.23,-.71,.66), (.17,-.98,.03)),   # catch
        ((.24,-.95,-.18), (.13,-.70,-.70)), # pull
        ((.23,-.26,-.94), (.13,-.09,-.99)), # finish by hip
        ((.45,.56,-.70), (.42,-.40,-.82)),  # elbow exits first
        ((.74,.65,.18), (.15,-.51,.85)),    # bent-arm recovery
        ((.54,.29,.79), (.12,-.50,.85)),    # reach forward
        ((.35,-.06,.94), (.07,-.17,.98)),
    ), 4),
    'treading': (1.2, (
        ((.83,-.28,-.49), (.68,-.70,.18)),
        ((.94,-.12,-.31), (.81,-.56,.14)),
        ((.80,-.41,-.43), (.34,-.94,.02)),
        ((.65,-.59,-.48), (.25,-.96,.15)),
    ), 0),
    'irregular': (1.35, (
        ((.62,-.60,-.46), (.44,-.82,.36)),
        ((.79,-.47,.40), (.29,-.54,.79)),
        ((.85,-.51,-.08), (.50,-.85,.16)),
        ((.79,-.13,-.60), (.38,-.91,.18)),
        ((.90,-.35,.26), (.26,-.62,.75)),
        ((.64,-.73,-.24), (.41,-.90,-.13)),
    ), 2),
    'floating': (2.6, (
        ((.52,-.11,-.85), (.53,-.20,-.82)),
        ((.57,-.11,-.82), (.58,-.24,-.78)),
        ((.54,-.09,-.83), (.56,-.18,-.81)),
        ((.50,-.12,-.86), (.50,-.18,-.85)),
    ), 0),
}


def bake(rig, name):
    period, guides, offset = GUIDES[name]
    curves = {bone: [] for bone in REQUIRED_BONES}
    for index in range(len(guides)):
        pose = {}
        for side, sign, shift in (('l', 1, 0), ('r', -1, offset)):
            parent_swing = None
            for part, direction in zip(('upperarm', 'lowerarm'), guides[(index+shift) % len(guides)]):
                bone = rig.data.bones[f'{part}_{side}']
                desired = Vector((sign*direction[0], *direction[1:])).normalized()
                rest = bone.matrix_local.to_quaternion()
                swing = (bone.tail_local-bone.head_local).rotation_difference(desired)
                local = rest.inverted() @ (parent_swing.inverted() @ swing if parent_swing else swing) @ rest
                pose[bone.name] = (local.x, local.y, local.z, local.w)
                parent_swing = swing
            # Alternating modest kick, or relaxed sunken legs when floating.
            kick_phase = tau*(index+shift)/len(guides) + (tau/2 if side == 'r' and not offset else 0)
            kick = .65 if name == 'floating' else .25 + .55*cos(kick_phase)
            for part, degrees in (('thigh', 11), ('calf', 18)):
                bone = rig.data.bones[f'{part}_{side}']
                angle = (degrees if part == 'thigh' else -degrees)*kick
                axis = bone.matrix_local.to_quaternion().inverted() @ Vector((1, 0, 0))
                q = Quaternion(axis, radians(angle))
                pose[bone.name] = (q.x, q.y, q.z, q.w)
        for bone, curve in curves.items():
            curve.append([round(x, 8) for x in pose.get(bone, (0, 0, 0, 1))])
    return {'schema_version': 1, 'name': name, 'period_s': period,
            'keyframes': [round(period*i/len(guides), 6) for i in range(len(guides))], 'bones': curves}


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--asset', required=True, type=Path)
    p.add_argument('--output', required=True, type=Path)
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    args.output.mkdir(parents=True, exist_ok=True)
    rig = load_human(args.asset, 'motion-authoring').armature
    for name in GUIDES:
        motion = bake(rig, name)
        with (args.output/f'{name}.json').open('x', encoding='utf-8') as out:
            curves = motion.pop('bones')
            header = json.dumps(motion, indent=2).removesuffix('\n}')
            rows = [f'    {json.dumps(name)}: {json.dumps(values)}' for name, values in curves.items()]
            out.write(header + ',\n  "bones": {\n' + ',\n'.join(rows) + '\n  }\n}\n')


if __name__ == '__main__':
    main()
