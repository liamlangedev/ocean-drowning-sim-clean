"""Blender-only adapter for a verified, append-only MPFB game_engine asset."""
from dataclasses import dataclass
import math
from pathlib import Path


@dataclass
class HumanRig:
    root: object
    armature: object
    parts: list


def load_human(asset: Path, name: str, *, scale: float = 1.0) -> HumanRig:
    import bpy
    from mathutils import Vector
    if not math.isfinite(scale) or scale <= 0:
        raise ValueError('Human scale must be finite and positive')
    if not Path(asset).is_file():
        raise ValueError(f'Human asset missing: {asset}')
    # Append data only; never load the asset scene or run text blocks/drivers.
    with bpy.data.libraries.load(str(asset), link=False) as (source, target):
        target.objects = [n for n in source.objects if n in ('HumanBody','HumanRig')]
    objects = [obj for obj in target.objects if obj is not None]
    rigs = [obj for obj in objects if obj.type == 'ARMATURE']
    parts = [obj for obj in objects if obj.type == 'MESH']
    if len(rigs) != 1 or len(parts) != 1:
        raise ValueError('Expected canonical HumanBody + HumanRig')
    rig = rigs[0]
    for obj in objects:
        if obj.animation_data:
            obj.animation_data_clear()
        if obj.data.animation_data:
            obj.data.animation_data_clear()
        if obj.type == 'MESH' and obj.data.shape_keys and obj.data.shape_keys.animation_data:
            obj.data.shape_keys.animation_data_clear()
        bpy.context.collection.objects.link(obj)
        obj.name = name + ':' + obj.name
    root = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(root)
    root.scale = (scale,)*3
    rig.parent = root
    rig.location = -Vector(rig['head_anchor_m'])
    for bone in rig.pose.bones:
        bone.rotation_mode = 'QUATERNION'
    return HumanRig(root, rig, parts)


def apply_pose(human: HumanRig, pose: dict, position, orientation) -> None:
    import bpy
    from mathutils import Quaternion
    rig = human.armature
    if len(position) != 3 or len(orientation) != 3 or not all(math.isfinite(v) for v in [*position,*orientation]):
        raise ValueError('Invalid human transform')
    for name, rotation in pose.items():
        if name not in rig.pose.bones:
            raise ValueError(f'Unknown rig bone {name}')
        if len(rotation) != 4 or not all(math.isfinite(v) for v in rotation):
            raise ValueError(f'Invalid quaternion for {name}')
        norm = sum(v*v for v in rotation)**.5
        if abs(norm-1) > 1e-5:
            raise ValueError(f'Non-unit quaternion for {name}')
    for bone in rig.pose.bones:
        bone.rotation_quaternion = Quaternion(pose.get(bone.name,(1,0,0,0)))
    human.root.location = position
    human.root.rotation_euler = orientation
    bpy.context.view_layer.update()
    # Keep simulator's moving head reference attached even if torso bones bend.
    head = rig.pose.bones['head']
    rig.location = -(head.head+head.tail)/2
    bpy.context.view_layer.update()
