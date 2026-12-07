"""Build and render one synchronized episode in Blender's embedded Python."""
import argparse
import colorsys
import json
import math
import os
import sys
from pathlib import Path

import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'src'))
from ocean_sim.config import digest, dump, load
from ocean_sim.physics import Actor, Ocean, cameras, cropped_camera, in_image, project, roi_points, water_render_box
from ocean_sim.rendering.contact import hand_contact
from ocean_sim.rendering.human import apply_pose, load_human
from ocean_sim.rendering.materials import wet_swimwear
from ocean_sim.rendering.motion import load_motion, sample_motion
from ocean_sim.rendering.recipe import appearance_parameters, check_budget, resolve_recipe

MOTION_NAMES = dict(swimming='crawl', treading_safe='treading', active_drowning='irregular', passive_drowning='floating')


def material(name, color, roughness=.55, specular=.3):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    p = mat.node_tree.nodes.get('Principled BSDF')
    p.inputs['Base Color'].default_value = (*color, 1)
    p.inputs['Roughness'].default_value = roughness
    p.inputs['Specular IOR Level'].default_value = specular
    return mat


def sphere(name, scale, mat, parent, loc, smooth=1):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=8)
    obj = bpy.context.object
    obj.name, obj.scale, obj.parent, obj.location = name, scale, parent, loc
    obj.data.materials.append(mat)
    for poly in obj.data.polygons:
        poly.use_smooth = True
    if smooth:
        # Identical subdivision for viewport (ray casts used by labels) and render.
        sub = obj.modifiers.new('smooth', 'SUBSURF')
        sub.levels = sub.render_levels = smooth
    return obj


def joint(name, parent, location):
    obj = bpy.data.objects.new(name, None)
    bpy.context.collection.objects.link(obj)
    obj.parent, obj.location = parent, location
    return obj


def rig(actor):
    root = bpy.data.objects.new(actor.id, None)
    bpy.context.collection.objects.link(root)
    root.scale = (actor.scale,) * 3
    s = actor.skin
    # Wet skin and fabric: lower roughness, stronger specular than dry materials.
    skin = material(actor.id+' skin', (s, .6*s, .42*s), .38, .55)
    skin.node_tree.nodes['Principled BSDF'].inputs['Subsurface Weight'].default_value = .12
    suit = material(actor.id+' suit', colorsys.hsv_to_rgb(actor.suit_hue, .72, .34), .3, .5)
    dark = material(actor.id+' hair', (.025, .018, .014), .25, .6)
    parts = [sphere('chest', (.188, .111, .226), suit, root, (0, 0, -.34)),
             sphere('waist', (.141, .095, .247), suit, root, (0, .006, -.51)),
             sphere('hips', (.162, .103, .113), suit, root, (0, .012, -.66)),
             sphere('neck', (.059, .063, .096), skin, root, (0, 0, -.132)),
             sphere('head', (.105, .101, .131), skin, root, (0, 0, 0)),
             sphere('hair', (.107, .104, .079), dark, root, (0, .023, .054)),
             sphere('nose', (.024, .028, .035), skin, root, (0, -.092, -.018))]
    arms, legs = [], []
    for side in (-1, 1):
        shoulder = joint('shoulder', root, (side*.158, 0, -.244))
        elbow = joint('elbow', shoulder, (side*.264, 0, 0))
        hip = joint('hip', root, (side*.082, .009, -.67))
        knee = joint('knee', hip, (0, 0, -.37))
        arms.append((shoulder, elbow))
        legs.append((hip,knee))
        parts += [sphere('upper arm', (.159, .062, .061), skin, shoulder, (side*.123, 0, 0)),
                  sphere('forearm', (.147, .044, .043), skin, elbow, (side*.118, 0, 0)),
                  sphere('hand', (.067, .036, .027), skin, elbow, (side*.267, 0, 0)),
                  sphere('thigh', (.083, .086, .213), suit, hip, (0, 0, -.17)),
                  sphere('shin', (.06, .068, .202), skin, knee, (0, 0, -.17)),
                  sphere('foot', (.052, .096, .039), skin, knee, (0, -.054, -.372))]
    return root, arms, legs, parts


DENSE = (-11.0, 11.0, -9.0, 15.0)  # x0, x1, y0, y1 of the physically displaced patch around the ROI


def axis(lo, hi, step, far):
    inner = [lo + i*step for i in range(round((hi-lo)/step)+1)]
    left = [lo - d for d in far if lo - d < inner[0]]
    right = [hi + d for d in far if hi + d > inner[-1]]
    return sorted(left) + inner + right


def wave_weight(x, y):
    """1 inside the simulated patch, smooth fade to a flat far field (detail there comes from the shader)."""
    x0, x1, y0, y1 = DENSE
    d = max(x0-x, x-x1, y0-y, y-y1, 0)
    k = min(1, d/18)
    return 1 - k*k*(3-2*k)


def water_mesh(*, v4=False, foam_enabled=True):
    far = (1.2, 2.6, 4.5, 7, 10, 14, 20, 30, 45, 70, 120, 250, 600, 1500, 4000)
    xs, ys = axis(DENSE[0], DENSE[1], .2, far), axis(DENSE[2], DENSE[3], .2, far)
    verts = [(x, y, 0) for y in ys for x in xs]
    w = len(xs)
    faces = [(j*w+i, j*w+i+1, (j+1)*w+i+1, (j+1)*w+i) for j in range(len(ys)-1) for i in range(w-1)]
    mesh = bpy.data.meshes.new('wave grid')
    mesh.from_pydata(verts, [], faces)
    mesh.update()
    for poly in mesh.polygons:
        poly.use_smooth = True
    body = bpy.data.objects.new('sea volume', mesh)
    bpy.context.collection.objects.link(body)
    # Closed slab so the absorbing water volume has an inside; open top surface follows the physics.
    solid = body.modifiers.new('depth', 'SOLIDIFY')
    solid.thickness, solid.offset, solid.use_even_offset = 7.5, -1, False
    mat = bpy.data.materials.new('sea water')
    mat.use_nodes = True
    nt = mat.node_tree
    nodes, links = nt.nodes, nt.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    coord = nodes.new('ShaderNodeTexCoord')
    mapping = nodes.new('ShaderNodeMapping')
    links.new(coord.outputs['Object'], mapping.inputs['Vector'])
    mapping.inputs['Scale'].default_value = (1, 1.35, 1)  # wind-elongated ripples
    bump_in, animated = None, []
    for scale, detail, strength, distance in ((.045, 4, .55, .9), (.42, 5, .45, .14), (2.3, 4, .32, .03), (7.5, 2, .18, .008)):
        noise = nodes.new('ShaderNodeTexNoise')
        noise.noise_dimensions = '4D'
        noise.inputs['Scale'].default_value = scale
        noise.inputs['Detail'].default_value = detail
        noise.inputs['Roughness'].default_value = .55
        links.new(mapping.outputs['Vector'], noise.inputs['Vector'])
        bump = nodes.new('ShaderNodeBump')
        bump.inputs['Strength'].default_value = strength * (.72 if v4 else 1)
        bump.inputs['Distance'].default_value = distance
        links.new(noise.outputs['Fac'], bump.inputs['Height'])
        if bump_in is not None:
            links.new(bump_in.outputs['Normal'], bump.inputs['Normal'])
        bump_in = bump
        animated.append((noise, .07 + .5/scale**.5))
    surface = nodes.new('ShaderNodeBsdfPrincipled')
    surface.inputs['Base Color'].default_value = (1, 1, 1, 1)
    # Far water reflects blurrier (unresolved capillary waves), avoiding mirror-sharp horizons.
    view = nodes.new('ShaderNodeCameraData')
    far_rough = nodes.new('ShaderNodeMapRange')
    far_rough.inputs['From Min'].default_value, far_rough.inputs['From Max'].default_value = 25, 900
    far_rough.inputs['To Min'].default_value, far_rough.inputs['To Max'].default_value = (.055, .19) if v4 else (.035, .16)
    links.new(view.outputs['View Distance'], far_rough.inputs['Value'])
    links.new(far_rough.outputs['Result'], surface.inputs['Roughness'])
    surface.inputs['IOR'].default_value = 1.333
    surface.inputs['Transmission Weight'].default_value = 1
    links.new(bump_in.outputs['Normal'], surface.inputs['Normal'])
    # Whitecaps: sparse foam where a slow noise peaks; amount scales with the configured sea state.
    caps = nodes.new('ShaderNodeTexNoise')
    caps.noise_dimensions = '4D'
    caps.inputs['Scale'].default_value = .6
    caps.inputs['Detail'].default_value = 6
    links.new(mapping.outputs['Vector'], caps.inputs['Vector'])
    animated.append((caps, .18))
    cap_ramp = nodes.new('ShaderNodeMapRange')
    cap_ramp.name = 'whitecap threshold'
    cap_ramp.inputs['From Max'].default_value = .86
    cap_ramp.inputs['To Max'].default_value = .85 if foam_enabled else 0
    links.new(caps.outputs['Fac'], cap_ramp.inputs['Value'])
    foam = nodes.new('ShaderNodeBsdfDiffuse')
    foam.inputs['Color'].default_value = (.8, .84, .86, 1)
    with_caps = nodes.new('ShaderNodeMixShader')
    links.new(cap_ramp.outputs['Result'], with_caps.inputs['Fac'])
    links.new(surface.outputs['BSDF'], with_caps.inputs[1])
    links.new(foam.outputs['BSDF'], with_caps.inputs[2])
    # Shadow rays pass the interface unrefracted so submerged skin is still sunlit (no caustic solver).
    path = nodes.new('ShaderNodeLightPath')
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    final = nodes.new('ShaderNodeMixShader')
    links.new(path.outputs['Is Shadow Ray'], final.inputs['Fac'])
    links.new(with_caps.outputs['Shader'], final.inputs[1])
    links.new(transparent.outputs['BSDF'], final.inputs[2])
    links.new(final.outputs['Shader'], out.inputs['Surface'])
    absorb = nodes.new('ShaderNodeVolumeAbsorption')
    absorb.inputs['Color'].default_value = (.12, .52, .55, 1)
    absorb.inputs['Density'].default_value = 2.9 if v4 else 2.4
    scatter = nodes.new('ShaderNodeVolumeScatter')
    scatter.inputs['Color'].default_value = (.1, .55, .55, 1)
    scatter.inputs['Density'].default_value = .16
    scatter.inputs['Anisotropy'].default_value = .5
    volume = nodes.new('ShaderNodeAddShader')
    links.new(absorb.outputs['Volume'], volume.inputs[0])
    links.new(scatter.outputs['Volume'], volume.inputs[1])
    links.new(volume.outputs['Shader'], out.inputs['Volume'])
    body.data.materials.append(mat)
    bed = bpy.data.objects.new('sea floor', bpy.data.meshes.new('floor'))
    bed.data.from_pydata([(-5000, -100, -9), (5000, -100, -9), (5000, 6000, -9), (-5000, 6000, -9)], [], [(0, 1, 2, 3)])
    bed.data.materials.append(material('deep floor', (.008, .02, .022), .9, .1))
    bpy.context.collection.objects.link(bed)
    return mesh, verts, animated, cap_ramp


def clouds(seed):
    bpy.ops.mesh.primitive_plane_add(size=1, location=(0, 1800, 420))
    deck = bpy.context.object
    deck.name, deck.scale = 'cloud deck', (9000, 4200, 1)
    deck.visible_shadow = False  # no moving cloud shadows on the labelled area
    mat = bpy.data.materials.new('cumulus')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.noise_dimensions = '4D'
    noise.inputs['W'].default_value = seed % 997 * .37
    noise.inputs['Scale'].default_value = 5.5
    noise.inputs['Detail'].default_value = 9
    noise.inputs['Roughness'].default_value = .62
    links.new(coord.outputs['Generated'], noise.inputs['Vector'])
    ramp = nodes.new('ShaderNodeMapRange')
    ramp.inputs['From Min'].default_value = .44 + (seed % 7) * .012
    ramp.inputs['From Max'].default_value = .62
    links.new(noise.outputs['Fac'], ramp.inputs['Value'])
    diffuse = nodes.new('ShaderNodeEmission')
    diffuse.inputs['Color'].default_value = (.92, .93, .96, 1)
    diffuse.inputs['Strength'].default_value = .9
    glow = nodes.new('ShaderNodeBsdfTranslucent')
    glow.inputs['Color'].default_value = (.95, .93, .9, 1)
    lit = nodes.new('ShaderNodeMixShader')
    lit.inputs['Fac'].default_value = .55
    links.new(diffuse.outputs['Emission'], lit.inputs[1])
    links.new(glow.outputs['BSDF'], lit.inputs[2])
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    links.new(ramp.outputs['Result'], mix.inputs['Fac'])
    links.new(transparent.outputs['BSDF'], mix.inputs[1])
    links.new(lit.outputs['Shader'], mix.inputs[2])
    links.new(mix.outputs['Shader'], out.inputs['Surface'])
    deck.data.materials.append(mat)


def coastline(seed):
    """Low headlands near the horizon, hazy so they read as kilometres away."""
    haze = material('distant headland', (.2, .25, .27), .95, .05)
    n, m_ = 120, 30
    for i, (x0, y0, sx, sy, h) in enumerate(((-760, 1500, 520, 160, 52), (900, 2100, 700, 200, 44), (-80, 3600, 1500, 200, 40))):
        verts = []
        for j in range(m_+1):
            for k in range(n+1):
                u, v = 2*k/n - 1, 2*j/m_ - 1
                bump = .7 + .18*math.sin(9*u + seed + i) + .12*math.sin(23*u + 2*v + i*3.1)
                z = h * max(0, 1-u*u)**.55 * max(0, 1-v*v)**.4 * bump - 4
                verts.append((x0 + sx*u, y0 + sy*v, z))
        faces = [(j*(n+1)+k, j*(n+1)+k+1, (j+1)*(n+1)+k+1, (j+1)*(n+1)+k) for j in range(m_) for k in range(n)]
        mesh = bpy.data.meshes.new(f'headland {i}')
        mesh.from_pydata(verts, [], faces)
        mesh.materials.append(haze)
        for poly in mesh.polygons:
            poly.use_smooth = True
        bpy.context.collection.objects.link(bpy.data.objects.new(f'headland {i}', mesh))


def splash(name):
    """Foam disc around an actor; render-only (hidden from the label ray casts)."""
    bpy.ops.mesh.primitive_circle_add(vertices=40, radius=.5, fill_type='TRIFAN')
    disc = bpy.context.object
    disc.name = name+' splash'
    disc.hide_viewport = True
    mat = bpy.data.materials.new(name+' foam')
    mat.use_nodes = True
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    nodes.clear()
    out = nodes.new('ShaderNodeOutputMaterial')
    coord = nodes.new('ShaderNodeTexCoord')
    noise = nodes.new('ShaderNodeTexNoise')
    noise.noise_dimensions = '4D'
    noise.inputs['Scale'].default_value = 16
    noise.inputs['Detail'].default_value = 10
    noise.inputs['Roughness'].default_value = .65
    links.new(coord.outputs['Object'], noise.inputs['Vector'])
    radial = nodes.new('ShaderNodeVectorMath')
    radial.operation = 'LENGTH'
    links.new(coord.outputs['Object'], radial.inputs[0])
    fall = nodes.new('ShaderNodeFloatCurve')
    curve = fall.mapping.curves[0]
    curve.points[0].location = (0, 0)
    curve.points[1].location = (1, 0)
    curve.points.new(.5, 1)
    curve.points.new(.78, .55)
    fall.mapping.clip_max_x = 1
    fall.mapping.update()
    radius = nodes.new('ShaderNodeMath')
    radius.operation = 'DIVIDE'
    radius.inputs[1].default_value = .5
    links.new(radial.outputs['Value'], radius.inputs[0])
    links.new(radius.outputs['Value'], fall.inputs['Value'])
    patchy = nodes.new('ShaderNodeMath')
    patchy.operation = 'MULTIPLY'
    links.new(noise.outputs['Fac'], patchy.inputs[0])
    links.new(fall.outputs['Value'], patchy.inputs[1])
    amount = nodes.new('ShaderNodeMapRange')
    amount.name = 'splash amount'
    amount.inputs['From Min'].default_value, amount.inputs['From Max'].default_value = .5, .2
    amount.clamp = True
    links.new(patchy.outputs['Value'], amount.inputs['Value'])
    white = nodes.new('ShaderNodeBsdfDiffuse')
    white.inputs['Color'].default_value = (.78, .82, .84, 1)
    transparent = nodes.new('ShaderNodeBsdfTransparent')
    mix = nodes.new('ShaderNodeMixShader')
    soft = nodes.new('ShaderNodeMath')
    soft.operation = 'MULTIPLY'
    soft.inputs[1].default_value = .6
    links.new(amount.outputs['Result'], soft.inputs[0])
    links.new(soft.outputs['Value'], mix.inputs['Fac'])
    links.new(transparent.outputs['BSDF'], mix.inputs[1])
    links.new(white.outputs['BSDF'], mix.inputs[2])
    links.new(mix.outputs['Shader'], out.inputs['Surface'])
    disc.data.materials.append(mat)
    return disc, amount, noise


def place_hand_foam(human, patches, previous, ocean, t, dt):
    armature = human.armature
    for side, (disc, amount, noise) in zip(('l', 'r'), patches):
        hand = armature.pose.bones['hand_'+side]
        point = armature.matrix_world @ ((hand.head + hand.tail)/2)
        x, y, _ = point
        surface, normal = ocean.surface(x, y, t)
        contact = hand_contact(point, previous.get(side), surface[2], dt)
        previous[side] = point
        disc.hide_render = contact is None
        if contact is not None:
            (x, y, z), level = contact
            disc.location = (x, y, z + .012)
            disc.rotation_euler = Vector(normal).to_track_quat('Z', 'Y').to_euler()
            disc.scale = (.22 + .30*level, .18 + .22*level, 1)
            amount.inputs['From Min'].default_value = .63 - .18*level
            amount.inputs['From Max'].default_value = .76 - .16*level
            noise.inputs['W'].default_value = t*2.3


def mesh_samples(parts, deps, *, ray_budget=3072):
    """Evaluated world coordinates; full projection, bounded ray-cast samples."""
    if type(ray_budget) is not int or ray_budget < 1:
        raise ValueError('ray_budget must be a positive integer')
    points = []
    for part in parts:
        evaluated = part.evaluated_get(deps)
        mesh = evaluated.to_mesh()
        try:
            points.extend(evaluated.matrix_world @ v.co for v in mesh.vertices)
        finally:
            evaluated.to_mesh_clear()
    if not points:
        raise ValueError('No evaluated mesh vertices')
    # The full mesh is retained for the unoccluded projected extent; the ordered
    # subset is deterministic and only bounds the expensive visibility rays.
    stride = max(1, math.ceil(len(points) / ray_budget))
    return points, stride


def _bounds(pixels, minimum):
    if len(pixels) < 2:
        return None
    u, v = zip(*pixels)
    x0, y0, x1, y1 = min(u), min(v), max(u), max(v)
    if x1 - x0 >= minimum and y1 - y0 >= minimum:
        return [x0, y0, x1, y1]
    return None


def visibility(scene, camera, parts, ocean, t, deps, *, samples=None):
    pixels = []
    outside = blocked = underwater = 0
    center = Vector(camera['center'])
    allowed = frozenset(part.as_pointer() for part in parts)
    extent = None
    if samples is None:
        # Preserve historical V3 sampling to keep existing baselines comparable.
        points = [part.matrix_world @ v.co for part in parts for v in part.data.vertices]
    else:
        full, stride = samples
        extent = _bounds([uv for point in full if (uv := project(camera, point)) is not None], 1e-9)
        points = full[::stride]
    for point in points:
        uv = project(camera, point)
        if not in_image(camera, uv):
            outside += 1
            continue
        if point.z < ocean.surface(point.x, point.y, t)[0][2] - .012:
            underwater += 1
            continue
        ray = point - center
        hit, at, _, _, obj, _ = scene.ray_cast(deps, center, ray.normalized(), distance=ray.length+.025)
        if hit and obj.original.as_pointer() in allowed and (at-point).length < .045:
            pixels.append(uv)
        else:
            blocked += 1
    bbox = _bounds(pixels, .5)
    total = len(points)
    reason = 'visible' if bbox else ('out_of_frame' if outside == total else 'occluded_or_submerged')
    result = {'bbox_xyxy_px': bbox, 'visible': bbox is not None, 'visibility': reason,
              'sample_counts': {'total': total, 'visible': len(pixels), 'outside': outside,
                                'underwater': underwater, 'blocked': blocked}}
    if samples is not None:
        result.update(projected_extent_xyxy_px=extent, label_method='sampled-surface-v1')
    return result


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('config', type=Path)
    parser.add_argument('output', type=Path)
    parser.add_argument('--engine', choices=['cycles','eevee'], default='cycles')
    parser.add_argument('--samples', type=int, default=4)
    parser.add_argument('--recipe', type=Path, help='Explicit V4 quality recipe')
    output_mode = parser.add_mutually_exclusive_group()
    output_mode.add_argument('--still', help='Nur Vorschau: KAMERA[@FRAME] als PNG rendern (Labels unvollständig)')
    output_mode.add_argument('--closeup', help='Präsentation: KAMERA:x0,y0,x1,y1:FAKTOR rendert nur diesen Bildausschnitt aller Frames in FAKTOR-facher Auflösung')
    output_mode.add_argument('--water-frames', action='store_true', help='Nur Wasserband rendern, mit angepasster Kalibrierung')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    cfg = load(args.config)
    quality = None
    contact_foam = False
    foam_enabled = True
    motions = {}
    humans = []
    if args.recipe is not None:
        if not (args.water_frames or args.closeup):
            parser.error('--recipe requires --water-frames or a presentation-only --closeup')
        quality = resolve_recipe(args.recipe, root=Path(__file__).resolve().parents[1])
        check_budget(quality['recipe'], cfg, args.samples)
        motions = {name: load_motion(path) for name, path in quality['motions'].items()}
        contact_foam = quality['recipe']['water_profile'] == 'coastal-v4-contact'
        foam_enabled = quality['recipe'].get('foam_enabled', True)
    out = args.output
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES' if args.engine == 'cycles' else 'BLENDER_EEVEE'
    scene.cycles.device, scene.cycles.samples = 'CPU', args.samples
    device = 'CPU'
    if os.environ.get('OCEAN_CYCLES_DEVICE', 'cpu').lower() == 'gpu':
        # Free GPU runtimes (Colab/Kaggle T4, P100): OptiX first, CUDA as fallback; CPU stays the reference path.
        prefs = bpy.context.preferences.addons['cycles'].preferences
        for kind in ('OPTIX', 'CUDA'):
            try:
                prefs.compute_device_type = kind
            except TypeError:
                continue
            prefs.get_devices()
            gpus = [d for d in prefs.devices if d.type == kind]
            if gpus:
                for d in prefs.devices:
                    d.use = d.type == kind
                scene.cycles.device, device = 'GPU', kind
                break
        if device == 'CPU':
            raise RuntimeError('OCEAN_CYCLES_DEVICE=gpu, aber kein OptiX/CUDA-Gerät gefunden')
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.seed = cfg['seed'] % 100003
    # Interface water: reflection + refraction + absorbing volume; no caustics, few bounces.
    scene.cycles.max_bounces, scene.cycles.glossy_bounces = 8, 3
    scene.cycles.transmission_bounces, scene.cycles.volume_bounces = 6, 1
    scene.cycles.diffuse_bounces, scene.cycles.transparent_max_bounces = 2, 8
    scene.cycles.caustics_reflective = scene.cycles.caustics_refractive = False
    scene.cycles.blur_glossy = 1.0
    scene.cycles.volume_step_rate = 4
    if args.engine == 'eevee':
        scene.eevee.taa_render_samples = max(4, args.samples)
    scene.render.resolution_x, scene.render.resolution_y = cfg['width'], cfg['height']
    scene.render.resolution_percentage, scene.render.fps = 100, cfg['fps']
    scene.render.image_settings.file_format = 'PNG'
    scene.view_settings.view_transform = 'AgX'
    try:
        scene.view_settings.look = 'AgX - Punchy'
    except TypeError:
        pass
    scene.world = bpy.data.worlds.new('Blue coastal sky')
    scene.world.use_nodes = True
    bg = scene.world.node_tree.nodes['Background']
    light = cfg['light']
    altitude, azimuth = map(math.radians, (light['altitude_degrees'],light['azimuth_degrees']))
    if args.engine == 'cycles':
        sky = scene.world.node_tree.nodes.new('ShaderNodeTexSky')
        sky.sky_type = 'NISHITA'
        # Measured in Blender 4.5: Nishita sun_rotation = 90° − physics azimuth (from +X, counter-clockwise).
        sky.sun_elevation, sky.sun_rotation, sky.sun_disc = altitude, math.pi/2 - azimuth, False
        sky.air_density, sky.dust_density, sky.ozone_density = 1.0, .25, 1.4
        sky.altitude = 40
        scene.world.node_tree.links.new(sky.outputs['Color'], bg.inputs['Color'])
        bg.inputs[1].default_value = .22
    else:
        bg.inputs[0].default_value = (.26, .43, .69, 1)
        bg.inputs[1].default_value = .48
    bpy.ops.object.light_add(type='SUN')
    sun = bpy.context.object
    direction = Vector((math.cos(azimuth)*math.cos(altitude), math.sin(azimuth)*math.cos(altitude), math.sin(altitude)))
    sun.rotation_euler = (-direction).to_track_quat('-Z','Y').to_euler()
    sun.data.energy, sun.data.angle = light['energy'], math.radians(.9)
    sun.data.color = (1, .96, .9)
    coastline(cfg['seed'])
    clouds(cfg['seed'])
    views = cameras(cfg)
    objects = {}
    for name, data in views.items():
        bpy.ops.object.camera_add(location=data['center'])
        obj = bpy.context.object
        obj.name = name
        obj.rotation_euler = Vector(data['forward']).to_track_quat('-Z','Y').to_euler()
        obj.data.sensor_fit = 'HORIZONTAL'
        obj.data.sensor_width = 36
        obj.data.lens = data['intrinsics'][0][0] * 36 / cfg['width']
        obj.data.clip_end = 12000
        objects[name] = obj
        (out/'frames'/name).mkdir(parents=True, exist_ok=True)
    bpy.context.view_layer.update()
    projection = {}
    for name, data in views.items():
        points = roi_points(cfg) + [(0,0,0),(0,2,.4)]
        uv = [project(data,p) for p in points]
        ref = [world_to_camera_view(scene, objects[name], Vector(p)) for p in points]
        error = max(math.dist(a, (b.x*cfg['width'], (1-b.y)*cfg['height'])) for a,b in zip(uv,ref))
        x0,y0,x1,y1 = data['water_band_xyxy_px']
        projection[name] = {'max_error_px': error, 'roi_inside': all(in_image(data,p) for p in uv[:8]),
                            'roi_inside_water_band': all(x0<=x<x1 and y0<=y<y1 for x,y in uv[:8]),
                            'head_diameter_px_center': .21*data['intrinsics'][0][0]/Vector(data['center']).length}
    if args.water_frames:
        views = {name: cropped_camera(camera, water_render_box(camera)) for name, camera in views.items()}
        for name, camera in views.items():
            projection[name]['roi_inside_water_band'] = all(in_image(camera, project(camera, p)) for p in roi_points(cfg))
    if not all(r['roi_inside'] and r['roi_inside_water_band'] and r['max_error_px'] < .025 for r in projection.values()):
        raise ValueError(f'ROI/Projektionsprüfung fehlgeschlagen: {projection}')
    ocean = Ocean(cfg)
    actors = [Actor(cfg, i) for i in range(len(cfg['actors']))]
    if quality is None:
        rigs = [rig(actor) for actor in actors]
    else:
        for index, actor in enumerate(actors):
            style = appearance_parameters((cfg['seed'] << 8) + index)
            human = load_human(quality['asset'], actor.id, scale=style['body_scale'][2])
            tone = style['skin_tone']
            fabric = colorsys.hsv_to_rgb(style['clothing_tone'], .66, .29)
            wet_swimwear(human, skin_rgb=(.65*tone, .40*tone, .27*tone), fabric_rgb=fabric,
                         profile=quality['recipe'].get('material_profile', 'procedural-v1'))
            humans.append(human)
        rigs = [(human.root, (), (), human.parts) for human in humans]
    mesh, positions, ripples, whitecaps = water_mesh(v4=quality is not None, foam_enabled=foam_enabled)
    weights = [wave_weight(x, y) for x, y, _ in positions]
    # Whitecaps only appear in rougher seas.
    whitecaps.inputs['From Min'].default_value = max(.6, .84 - .4*cfg['wave']['amplitude'])
    splashes = [splash(actor.id) for actor in actors] if foam_enabled and not contact_foam else []
    hand_patches = [[splash(f'{actor.id}-{side}') for side in ('l', 'r')]
                    for actor in actors] if foam_enabled and contact_foam else []
    previous_hands = [{} for _ in hand_patches]
    metadata = {'schema_version':1, 'episode_id':out.name, 'seed':cfg['seed'], 'config':cfg,
                'config_sha256':digest(cfg), 'simulator':'ocean-drowning-sim/0.1', 'asset_version':'procedural-coast-v3',
                'blender':bpy.app.version_string, 'engine':scene.render.engine, 'samples':args.samples, 'cycles_device':device,
                'projection':projection, 'cameras':views, 'labels':'labels.jsonl', 'videos':{},
                'conditions':{'wave_amplitude':cfg['wave']['amplitude'], 'light_energy':light['energy'],
                              'distance_m':cfg['camera']['distance'], 'fov_degrees':cfg['camera']['fov_degrees']}}
    if quality is not None:
        metadata.update(asset_version=quality['recipe']['asset_version'],
                        render_recipe_sha256=quality['fingerprint'], human_asset_sha256=quality['asset_sha256'],
                        motion_sha256=quality['motion_sha256'], label_visibility=quality['recipe']['label_visibility'],
                        quality_status='preview_unapproved', foam_enabled=foam_enabled,
                        foam_source='posed_hands' if contact_foam else 'legacy_arm_proxy',
                        appearance_seed=cfg['seed'] << 8)
        if 'material_profile' in quality['recipe']:
            metadata['material_profile'] = quality['recipe']['material_profile']
    frames = range(cfg['frames'])
    if args.still:
        name, _, index = args.still.partition('@')
        views, frames = {name: views[name]}, [int(index or 0)]
    if args.water_frames:
        scene.render.use_border = scene.render.use_crop_to_border = True
    if args.closeup:
        # Same scene and labels; only the pixel region is re-sampled more densely (render border + crop).
        try:
            name, box, factor = args.closeup.split(':')
            x0, y0, x1, y1 = map(int, box.split(','))
            zoom = int(factor)
            if (name not in views or not 0 <= x0 < x1 <= cfg['width'] or not 0 <= y0 < y1 <= cfg['height']
                    or not 1 <= zoom <= 4 or (x1-x0)*(y1-y0)*zoom**2 > 1280*720):
                raise ValueError('out of budget')
        except ValueError:
            parser.error('--closeup expects KAMERA:x0,y0,x1,y1:FAKTOR, factor 1–4 and ≤921600 crop pixels')
        views = {name: views[name]}
        scene.render.use_border = scene.render.use_crop_to_border = True
        scene.render.border_min_x, scene.render.border_max_x = x0/cfg['width'], x1/cfg['width']
        scene.render.border_min_y, scene.render.border_max_y = 1 - y1/cfg['height'], 1 - y0/cfg['height']
        scene.render.resolution_percentage = zoom*100
        metadata['presentation_only'] = True
        metadata['closeup'] = {'camera':name, 'box_in_full_frame':[x0,y0,x1,y1], 'pixel_density_factor':zoom}
    with (out/'labels.jsonl').open('w', encoding='utf-8') as stream:
        for frame in frames:
            t = frame / cfg['fps']
            scene.frame_set(frame+1)
            coords = []
            for (x, y, _), wgt in zip(positions, weights):
                coords += (x, y, ocean.surface(x, y, t)[0][2]*wgt) if wgt > 0 else (x, y, 0)
            mesh.vertices.foreach_set('co', coords)
            mesh.update()
            for noise, speed in ripples:
                noise.inputs['W'].default_value = cfg['seed'] % 991 + speed*t
            tracks = []
            for index, (actor, (root, arms, legs, parts)) in enumerate(zip(actors, rigs)):
                sample = actor.sample(ocean,t)
                if quality is None:
                    root.location = sample['world_xyz_gt']
                    root.rotation_euler = sample['orientation_xyz_rad']
                else:
                    motion = motions[MOTION_NAMES[actor.label]]
                    phase = t*actor.cadence + motion['period_s'] * (actor.phase / math.tau)
                    pose = {name: (w,x,y,z) for name, (x,y,z,w) in sample_motion(motion, phase).items()}
                    apply_pose(humans[index], pose, sample['world_xyz_gt'], sample['orientation_xyz_rad'])
                for side, (shoulder,elbow), (hip,knee), angle in zip((-1,1), arms, legs, sample['arm_angles']):
                    label=actor.label
                    if actor.profile == 'breaststroke':
                        shoulder.rotation_euler = (-.65+.55*angle, side*(.8+.5*angle), side*.45*angle)
                        elbow.rotation_euler.z = side*(.65-.45*angle)
                    elif actor.profile == 'glide':
                        shoulder.rotation_euler = (-1.4, -side*1.1, side*.08*angle)
                        elbow.rotation_euler.z = side*.08
                    elif label == 'swimming':
                        # Front-crawl circle from the physics phase: overhead → pull (down/front) → past hip → recovery.
                        stroke = math.tau*actor.cadence*t + actor.phase + (math.pi if side > 0 else 0)
                        shoulder.rotation_mode = 'YXZ'
                        shoulder.rotation_euler = (stroke, -side*math.pi/2, 0)
                        elbow.rotation_euler.x = 0
                        elbow.rotation_euler.z = side*(.15 + .55*max(0, -math.cos(stroke)))
                    else:
                        rest = .58 if label in ('treading_safe','passive_drowning') else .28
                        shoulder.rotation_euler = (angle*.30, side*(rest-angle), side*angle*.62)
                        elbow.rotation_euler.x = -.28 - .25*abs(angle)
                        elbow.rotation_euler.z = side*(.31+.35*max(0,angle))
                    kick = math.sin(math.tau*actor.cadence*t*1.7+actor.phase+side*math.pi/2)
                    # Lying bodies: legs sink below the torso (negative hip pitch points them to the front/down).
                    sink = {'swimming': -.32, 'passive_drowning': -.5}.get(label, 0)
                    hip.rotation_euler.x = sink + kick * (.29 if label == 'swimming' else .12)
                    knee.rotation_euler.x = .32 + .18*kick
                sample['views'] = {}
                tracks.append(sample)
            for human, patches, previous in zip(humans, hand_patches, previous_hands):
                place_hand_foam(human, patches, previous, ocean, t, 1/cfg['fps'])
            for actor, track, (disc, amount, noise) in zip(actors, tracks, splashes):
                # Foam follows arm/leg activity at the surface (render cue only, not a label input).
                before = actor.pose(ocean, t - 1/cfg['fps'])
                speed = sum(abs(a-b) for a, b in zip(track['arm_angles'], before['arm_angles']))*cfg['fps']
                near = max(0, 1 - abs(track['head_water_offset_m'] - .05)/.35)
                level = min(1, speed/9) * near
                x, y, _ = track['world_xyz_gt']
                disc.location = (x, y, track['water_height_m'] + .025)
                disc.rotation_euler = Vector(track['water_normal']).to_track_quat('Z', 'Y').to_euler()
                disc.scale = (actor.scale*(.8 + .4*level),)*3
                amount.inputs['From Min'].default_value = .64 - .2*level
                amount.inputs['From Max'].default_value = .72 - .2*level
                noise.inputs['W'].default_value = t*2.3 + actor.phase
            bpy.context.view_layer.update()
            deps = bpy.context.evaluated_depsgraph_get()
            sampled = [None if quality is None else mesh_samples(parts, deps) for _, _, _, parts in rigs]
            for name, data in views.items():
                for track, (_, _, _, parts), points in zip(tracks, rigs, sampled):
                    track['views'][name] = visibility(scene, data, parts, ocean, t, deps, samples=points)
                scene.camera = objects[name]
                if args.water_frames:
                    x0, y0, x1, y1 = data['render_box_xyxy_px']
                    scene.render.border_min_x, scene.render.border_max_x = x0/cfg['width'], x1/cfg['width']
                    scene.render.border_min_y, scene.render.border_max_y = 1-y1/cfg['height'], 1-y0/cfg['height']
                scene.render.filepath = str(out/'frames'/name/f'{frame:06d}.png')
                bpy.ops.render.render(write_still=True)
            stream.write(json.dumps({'frame':frame,'timestamp_s':t,'wave_regime':ocean.regime(t),'actors':tracks}, allow_nan=False)+'\n')
    dump(out/'episode.json', metadata)


if __name__ == '__main__':
    main()
