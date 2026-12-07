"""Explicit real-Blender checks, invoked with --asset (not regular discovery)."""
import argparse
import json
from pathlib import Path
import sys
import bpy
from mathutils import Vector
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from ocean_sim.rendering.human import load_human, apply_pose

p=argparse.ArgumentParser()
p.add_argument('--asset',type=Path,required=True)
p.add_argument('--motion-library', type=Path, default=Path(__file__).resolve().parents[1]/'configs/motions-coastal')
a=p.parse_args(sys.argv[sys.argv.index('--')+1:])
bpy.ops.wm.read_factory_settings(use_empty=True)
first=load_human(a.asset,'person-a',scale=1.1)
second=load_human(a.asset,'person-b',scale=.9)
apply_pose(first,{},[1,2,.3],[0,0,0])
apply_pose(second,{},[-2,1,.1],[0,0,0])
bpy.context.view_layer.update()
for human, target in [(first,(1,2,.3)),(second,(-2,1,.1))]:
    bone=human.armature.pose.bones['head']
    head=human.armature.matrix_world @ ((bone.head+bone.tail)/2)
    assert (head-Vector(target)).length < 1e-5, (head,target)
assert first.armature.data is not second.armature.data
assert first.parts[0].data is not second.parts[0].data
before=second.armature.pose.bones['upperarm_l'].rotation_quaternion.copy()
apply_pose(first,{'upperarm_l':[.9238795325,.3826834324,0,0]},[1,2,.3],[0,0,0])
assert second.armature.pose.bones['upperarm_l'].rotation_quaternion == before
assert tuple(first.root.scale)==tuple([1.1]*3) or abs(first.root.scale[0]-1.1)<1e-6
# The visibility samples must follow a posed mesh rather than its rest vertices.
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from blender_episode import mesh_samples, visibility, water_mesh
from ocean_sim.config import load
from ocean_sim.physics import cameras

for options, expected in (({}, .85), ({'foam_enabled': True}, .85), ({'foam_enabled': False}, 0)):
    wt_mesh, _, _, caps = water_mesh(v4=True, **options)
    assert abs(caps.inputs['To Max'].default_value - expected) < 1e-6
    for obj in list(bpy.data.objects):
        if obj.data == wt_mesh:
            bpy.data.objects.remove(obj, do_unlink=True)

class FlatWater:
    def surface(self, x, y, t):
        return ((x, y, 0), (0, 0, 1))

scene = bpy.context.scene
views = cameras(load(Path(__file__).resolve().parents[1]/'configs/scene_defaults.json'))
deps = bpy.context.evaluated_depsgraph_get()
apply_pose(first, {}, [0,0,2], [0,0,0])
rest = mesh_samples(first.parts, deps)
apply_pose(first, {'upperarm_l':[.7071067812,.7071067812,0,0]}, [0,0,2], [0,0,0])
posed = mesh_samples(first.parts, deps)
assert len(posed[0]) == len(rest[0]) and any((a-b).length > .05 for a,b in zip(rest[0],posed[0]))
for cam in views.values():
    view = visibility(scene, cam, first.parts, FlatWater(), 0, deps, samples=posed)
    assert view['visible'], view
    x0,y0,x1,y1 = view['bbox_xyxy_px']
    assert 0 <= x0 < x1 <= cam['size'][0] and 0 <= y0 < y1 <= cam['size'][1]
    assert view['projected_extent_xyxy_px'] is not None
apply_pose(first, {}, [0,0,-2], [0,0,0])
view = visibility(scene, views['C-M'], first.parts, FlatWater(), 0, deps, samples=mesh_samples(first.parts,deps))
assert not view['visible'] and view['sample_counts']['underwater'] > 0, view
apply_pose(first, {}, [500,0,0], [0,0,0])
view = visibility(scene, views['C-M'], first.parts, FlatWater(), 0, deps, samples=mesh_samples(first.parts,deps))
assert view['visibility'] == 'out_of_frame', view
from ocean_sim.rendering.materials import wet_swimwear

wet_swimwear(first, skin_rgb=(.4,.25,.17), fabric_rgb=(.07,.25,.3))
wet_swimwear(second, skin_rgb=(.4,.25,.17), fabric_rgb=(.22,.12,.14))
for human in (first, second):
    body = human.parts[0]
    assert len(body.data.materials) == 2
    assert {p.material_index for p in body.data.polygons} == {0, 1}
    for material in body.data.materials:
        bsdf = material.node_tree.nodes.get('Principled BSDF')
        assert bsdf.inputs['Roughness'].is_linked
        assert bsdf.inputs['Transmission Weight'].default_value == 0
assert first.parts[0].data.materials[1] is not second.parts[0].data.materials[1]

# Judge the motion on the actual rig, in body coordinates (+Z forward for a
# horizontal swimmer). Both hands must reach past the head, half a cycle apart.
from ocean_sim.rendering.motion import load_motion, sample_motion

crawl = load_motion(a.motion_library/'crawl.json')
def hands(profile, t):
    rotations = {name: (w,x,y,z) for name, (x,y,z,w) in sample_motion(profile, t).items()}
    apply_pose(first, rotations, (0,0,0), (0,0,0))
    rig = first.armature
    return [rig.matrix_world @ rig.pose.bones['hand_'+side].head for side in ('l','r')]

left_at_entry, right_at_pull = hands(crawl, 0)
left_at_pull, right_at_entry = hands(crawl, crawl['period_s']/2)
assert min(left_at_entry.z, right_at_entry.z) > .13, (left_at_entry, right_at_entry)
assert max(left_at_pull.z, right_at_pull.z) < -.45, (left_at_pull, right_at_pull)
assert abs(left_at_entry.x + right_at_entry.x) < .04, (left_at_entry, right_at_entry)
for k in range(16):
    left, right = hands(crawl, crawl['period_s']*k/16)
    assert left.x > .12 and right.x < -.12, (k, left, right)

float_motion = load_motion(a.motion_library/'floating.json')
start = hands(float_motion, 0)
for t in float_motion['keyframes']:
    assert max((a-b).length for a,b in zip(start, hands(float_motion,t))) < .075
print(json.dumps({'status':'passed','head_anchor':True,'independent_instances':True,'scale_once':True,
                  'deformed_visibility':True, 'procedural_swimwear':True, 'body_space_motion':True}))
