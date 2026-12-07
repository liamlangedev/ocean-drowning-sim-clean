"""Inspect an actual human asset inside Blender with autoexec disabled."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

REQUIRED = {'Root','pelvis','head','upperarm_l','upperarm_r','lowerarm_l','lowerarm_r',
            'thigh_l','thigh_r','calf_l','calf_r'}


def inspect_asset(path):
    import bpy
    if not path.is_file():
        raise ValueError(f'Asset missing: {path}')
    bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    bpy.context.view_layer.update()
    rigs = [obj for obj in bpy.context.scene.objects if obj.type == 'ARMATURE']
    meshes = [obj for obj in bpy.context.scene.objects if obj.type == 'MESH']
    if len(rigs) != 1 or not meshes:
        raise ValueError('Asset requires one armature and body meshes')
    rig = rigs[0]
    missing = REQUIRED - set(rig.data.bones.keys())
    if missing:
        raise ValueError(f'Missing rig bones: {sorted(missing)}')
    points, weighted = [], []
    deps = bpy.context.evaluated_depsgraph_get()
    for obj in meshes:
        if any(m.type == 'ARMATURE' and m.object == rig for m in obj.modifiers) and any(
                g.weight > 0 and obj.vertex_groups[g.group].name in rig.data.bones
                for v in obj.data.vertices for g in v.groups):
            weighted.append(obj.name)
        evaluated = obj.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            points.extend(evaluated.matrix_world @ v.co for v in mesh.vertices)
        finally:
            evaluated.to_mesh_clear()
    if not points or len(weighted) != len(meshes):
        raise ValueError('Missing evaluated vertices or bound vertex weights')
    height = max(v.z for v in points)-min(v.z for v in points)
    textures = [image.filepath for image in bpy.data.images if image.source == 'FILE' and not image.packed_file]
    missing_textures = [name for name in textures if not Path(bpy.path.abspath(name)).is_file()]
    if not 1.55 <= height <= 2.05 or missing_textures:
        raise ValueError(f'Invalid height/textures: {height}, {missing_textures}')
    return {'status': 'valid', 'height_m': height, 'units': 'm', 'vertices': len(points),
            'meshes': [obj.name for obj in meshes], 'bones': list(rig.data.bones.keys()),
            'weighted_meshes': weighted, 'missing_textures': missing_textures, 'textures': textures,
            'head_anchor_m': list(rig['head_anchor_m']), 'blender': bpy.app.version_string,
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--asset', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    try:
        report = inspect_asset(args.asset.resolve())
    except (ValueError, KeyError) as exc:
        parser.exit(2, f'{exc}\n')
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2)+'\n')
    print(json.dumps(report))

if __name__ == '__main__':
    main()
