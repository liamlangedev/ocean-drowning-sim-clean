"""Run inside isolated Blender to export the pinned MPFB base mesh and rig.

No network, global addon installation, arbitrary blend scripts or external textures.
Use BLENDER_USER_RESOURCES/XDG_CONFIG_HOME pointing at a project-local profile.
"""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

PIN = 'd0a32e57a7f915cb2f2b95410e2117648c7bbb7e'
SKIN_MASKS = ('face', 'lips', 'eyelids')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--mpfb', type=Path, required=True)
    p.add_argument('--output', type=Path, required=True)
    p.add_argument('--project-root', type=Path, help='Emit a local asset registry relative to this root')
    p.add_argument('--skin-masks', action='store_true', help='Pack the pinned MPFB UV masks')
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    source, output = args.mpfb.resolve(), args.output.resolve()
    registry_path = (output/'human.blend').relative_to(args.project_root.resolve()).as_posix() if args.project_root else None
    revision = subprocess.check_output(['git', '-C', str(source), 'rev-parse', 'HEAD'], text=True).strip()
    if revision != PIN or subprocess.check_output(['git', '-C', str(source), 'status', '--porcelain'], text=True).strip():
        raise ValueError('MPFB must be the clean pinned source checkout')
    for name in ('LICENSE.md', 'LICENSE.CODE.md', 'LICENSE.ASSETS.md'):
        if not (source/name).is_file():
            raise ValueError(f'Missing MPFB license: {name}')
    if output.exists():
        raise FileExistsError(output)
    import bpy
    import addon_utils
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.extensions.repos.new(name='Seewacht isolated source', module='seewacht',
                                                 custom_directory=str(source/'src'))
    module = 'bl_ext.seewacht.mpfb'
    addon_utils.enable(module, default_set=True, persistent=False)
    import importlib
    mpfb = importlib.import_module(module)
    if mpfb.VERSION != (2, 0, 18):
        raise ValueError('Unexpected MPFB version')
    HumanService = importlib.import_module(module+'.services.humanservice').HumanService
    human = HumanService.create_human(mask_helpers=True, detailed_helpers=True,
                                     extra_vertex_groups=True, feet_on_ground=True, scale=0.1)
    armature = HumanService.add_builtin_rig(human, 'game_engine', import_weights=True)
    if armature is None:
        raise RuntimeError('MPFB game_engine rig was not created')
    human.name, armature.name = 'HumanBody', 'HumanRig'
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.scene.unit_settings.scale_length = 1.0
    for poly in human.data.polygons:
        poly.use_smooth = True
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    evaluated = human.evaluated_get(deps)
    mesh = evaluated.to_mesh()
    try:
        zs = [(evaluated.matrix_world @ v.co).z for v in mesh.vertices]
        height = max(zs)-min(zs)
    finally:
        evaluated.to_mesh_clear()
    if not 1.55 <= height <= 2.05:
        raise ValueError(f'Unexpected metric human height {height}; not silently rescaled')
    # Store a geometric head reference in armature rest coordinates, not feet.
    head = armature.data.bones.get('head')
    if head is None:
        raise ValueError('Missing head bone')
    anchor = armature.matrix_world @ ((head.head_local + head.tail_local)/2)
    armature['head_anchor_m'] = list(anchor)
    armature['source_revision'] = PIN
    armature['asset_license_id'] = 'CC0-1.0'
    output.mkdir(parents=True)
    skin_masks = {}
    if args.skin_masks:
        for region in SKIN_MASKS:
            path = source/'src/mpfb/data/textures'/f'mpfb_{region}.jpg'
            image = bpy.data.images.load(str(path))
            image.name = 'MPFB UV '+region
            image.colorspace_settings.name = 'Non-Color'
            image.pack()
            # Bind the packed data to the appended mesh, not only the source scene.
            human[f'uv_mask_{region}'] = image
            skin_masks[region] = hashlib.sha256(path.read_bytes()).hexdigest()
    bpy.ops.file.pack_all()
    bpy.ops.wm.save_as_mainfile(filepath=str(output/'human.blend'))
    file_hash = hashlib.sha256((output/'human.blend').read_bytes()).hexdigest()
    provenance = {'schema_version': 1, 'source': 'https://github.com/makehumancommunity/mpfb2',
                  'source_revision': PIN, 'source_license_id': 'GPL-3.0-or-later',
                  'asset_license_id': 'CC0-1.0', 'external_textures': [], 'sha256': file_hash,
                  'blender': bpy.app.version_string, 'rig': 'game_engine', 'units': 'm',
                  'height_m': height, 'head_anchor_m': list(anchor),
                  'licenses_sha256': {name: hashlib.sha256((source/name).read_bytes()).hexdigest()
                                     for name in ('LICENSE.md', 'LICENSE.CODE.md', 'LICENSE.ASSETS.md')}}
    if skin_masks:
        provenance['packed_mpfb_uv_masks_sha256'] = skin_masks
    (output/'provenance.json').write_text(json.dumps(provenance, indent=2)+'\n')
    if registry_path is not None:
        entry = {'id': 'human-v4', 'source': provenance['source']+'/tree/'+PIN,
                 'license_id': provenance['asset_license_id'], 'path': registry_path, 'sha256': file_hash}
        (output/'registry.json').write_text(json.dumps({'schema_version': 1, 'assets': [entry]}, indent=2)+'\n')
    print(json.dumps(provenance))


if __name__ == '__main__':
    main()
