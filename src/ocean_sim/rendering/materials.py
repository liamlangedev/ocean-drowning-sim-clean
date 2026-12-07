"""Wet skin and swimwear; optional UV masks packed in the verified MPFB asset."""


def _surface(name, color, roughness, specular, *, scale, bump, subsurface):
    import bpy
    material = bpy.data.materials.new(name)
    material.diffuse_color = (*color, 1)
    material.use_nodes = True
    nodes, links = material.node_tree.nodes, material.node_tree.links
    shader = nodes.get('Principled BSDF')
    shader.inputs['Base Color'].default_value = (*color, 1)
    shader.inputs['Specular IOR Level'].default_value = specular
    shader.inputs['Subsurface Weight'].default_value = subsurface
    noise = nodes.new('ShaderNodeTexNoise')
    noise.inputs['Scale'].default_value = scale
    noise.inputs['Detail'].default_value = 2
    coord = nodes.new('ShaderNodeTexCoord')
    links.new(coord.outputs['Generated'], noise.inputs['Vector'])
    rough = nodes.new('ShaderNodeMapRange')
    rough.inputs['To Min'].default_value, rough.inputs['To Max'].default_value = roughness
    links.new(noise.outputs['Fac'], rough.inputs['Value'])
    links.new(rough.outputs['Result'], shader.inputs['Roughness'])
    grain = nodes.new('ShaderNodeBump')
    grain.inputs['Strength'].default_value = bump
    grain.inputs['Distance'].default_value = .001
    links.new(noise.outputs['Fac'], grain.inputs['Height'])
    links.new(grain.outputs['Normal'], shader.inputs['Normal'])
    return material


def _suit_region(center):
    x, _, z = center
    return (abs(x) < .23 and .67 <= z <= 1.37) or (.23 <= abs(x) < .53 and 1.04 <= z <= 1.37)


def _layered_skin(body, material, base):
    nodes, links = material.node_tree.nodes, material.node_tree.links
    if not body.data.uv_layers.active:
        raise ValueError('MPFB UV skin requires the canonical UV map')
    uv = nodes.new('ShaderNodeUVMap')
    uv.uv_map = body.data.uv_layers.active.name
    color = nodes.new('ShaderNodeRGB')
    color.outputs[0].default_value = (*base, 1)
    source = color.outputs[0]
    for name, mult, weight in (('face', (1.09, .96, .92), .55),
                               ('eyelids', (.68, .64, .67), .40),
                               ('lips', (1.13, .61, .65), .55)):
        image = body.get(f'uv_mask_{name}')
        if image is None or not image.packed_file:
            raise ValueError(f'Missing packed MPFB UV mask: {name}')
        mask = nodes.new('ShaderNodeTexImage')
        mask.image = image
        links.new(uv.outputs[0], mask.inputs['Vector'])
        opacity = nodes.new('ShaderNodeMath')
        opacity.operation = 'MULTIPLY'
        opacity.inputs[1].default_value = weight
        links.new(mask.outputs['Color'], opacity.inputs[0])
        mix = nodes.new('ShaderNodeMixRGB')
        links.new(opacity.outputs[0], mix.inputs[0])
        links.new(source, mix.inputs[1])
        mix.inputs[2].default_value = (*(min(1, c*k) for c, k in zip(base, mult)), 1)
        source = mix.outputs[0]
    links.new(source, nodes['Principled BSDF'].inputs['Base Color'])


def _garment(human, body, fabric, trim):
    import bmesh
    import bpy
    suit = body.copy()
    suit.name = human.root.name + ': suit mesh'
    suit.data = body.data.copy()
    mesh = bmesh.new()
    try:
        mesh.from_mesh(suit.data)
        # Lift each retained point along the original surface normal; preserve
        # deform weights and UVs through Blender's native mesh edit.
        mesh.normal_update()
        remove = [face for face in mesh.faces if not _suit_region(face.calc_center_median())]
        for v in mesh.verts:
            v.co += .004*v.normal
        bmesh.ops.delete(mesh, geom=remove, context='FACES')
        # Hidden MakeHuman helper faces must stay masked by the copied modifier.
        mesh.to_mesh(suit.data)
    finally:
        mesh.free()
    suit.data.materials.clear()
    suit.data.materials.append(fabric)
    suit.data.materials.append(trim)
    for poly in suit.data.polygons:
        poly.material_index = 0
    hem = suit.modifiers.new('Swimwear thickness and binding', 'SOLIDIFY')
    hem.thickness, hem.offset = .0025, 1
    hem.material_offset_rim = 1
    bpy.context.collection.objects.link(suit)
    human.parts.append(suit)


def wet_swimwear(human, *, skin_rgb, fabric_rgb, profile='procedural-v1'):
    """Style the canonical metric MPFB mesh independently of scenario class."""
    skin = _surface(human.root.name + ': wet skin', skin_rgb, (.38, .49), .42,
                    scale=105, bump=.10, subsurface=.075)
    fabric = _surface(human.root.name + ': swimwear', fabric_rgb, (.50, .62), .29,
                      scale=165, bump=.17, subsurface=0)
    if profile == 'mpfb-uv-swimwear-v1':
        body, = human.parts
        _layered_skin(body, skin, skin_rgb)
        body.data.materials.clear()
        body.data.materials.append(skin)
        trim = _surface(human.root.name + ': swimwear trim', tuple(c*.6 for c in fabric_rgb),
                        (.49,.58), .25, scale=165, bump=.12, subsurface=0)
        _garment(human, body, fabric, trim)
        return
    if profile != 'procedural-v1':
        raise ValueError(f'Unknown material profile: {profile}')
    for body in human.parts:
        body.data.materials.clear()
        body.data.materials.append(skin)
        body.data.materials.append(fabric)
        for poly in body.data.polygons:
            # Long-sleeved short-leg suit. The underlying asset is fixed;
            # no scenario label, animation state or camera enters this mask.
            poly.material_index = int(_suit_region(poly.center))
