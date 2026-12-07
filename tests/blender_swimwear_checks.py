"""Headless checks for the opt-in material asset, using the real MPFB rig."""
from pathlib import Path
import sys
import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'src'))
from ocean_sim.rendering.human import apply_pose, load_human
from ocean_sim.rendering.materials import wet_swimwear

asset = Path(sys.argv[sys.argv.index('--')+1])
bpy.ops.wm.read_factory_settings(use_empty=True)
humans = [load_human(asset, n) for n in ('a', 'b')]
for index, human in enumerate(humans):
    wet_swimwear(human, skin_rgb=(.42,.25,.17), fabric_rgb=(.06,.12,.28+.1*index),
                 profile='mpfb-uv-swimwear-v1')
    body, suit = human.parts
    assert body is not suit and body.data is not suit.data
    assert suit.parent == human.armature
    assert any(m.type == 'ARMATURE' and m.object == human.armature for m in suit.modifiers)
    assert len(suit.data.polygons) < len(body.data.polygons)
    assert len(suit.data.polygons) > 100
    assert any(m.type == 'SOLIDIFY' and m.thickness > 0 for m in suit.modifiers)
    assert {m.name.rsplit(': ', 1)[-1] for m in suit.data.materials} == {'swimwear', 'swimwear trim'}
    skin, = body.data.materials
    assert skin.node_tree.nodes['Principled BSDF'].inputs['Base Color'].is_linked
    assert len([n for n in skin.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image.packed_file]) == 3
    before = suit.matrix_world.copy()
    apply_pose(human, {}, (index+2, 1, .4), (0,0,0))
    assert (suit.matrix_world.translation-before.translation).length > 1
    point = human.armature.pose.bones['head']
    assert (human.armature.matrix_world @ ((point.head+point.tail)/2) - human.root.location).length < 1e-5
assert humans[0].parts[1].data.materials[0] != humans[1].parts[1].data.materials[0]
print('packed UV skin, independent weighted swimwear and posed head anchors: passed')
