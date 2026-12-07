"""Procedural wet skin and opaque swimwear, without external textures."""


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


def wet_swimwear(human, *, skin_rgb, fabric_rgb):
    """Material regions in rest coordinates travel with the deformed mesh.

    This is an opaque painted wetsuit, not independently simulated cloth.
    Use only the canonical metric MPFB asset with feet at ground level.
    """
    skin = _surface(human.root.name + ': wet skin', skin_rgb, (.38, .49), .42,
                    scale=105, bump=.10, subsurface=.075)
    fabric = _surface(human.root.name + ': swimwear', fabric_rgb, (.50, .62), .29,
                      scale=165, bump=.17, subsurface=0)
    for body in human.parts:
        body.data.materials.clear()
        body.data.materials.append(skin)
        body.data.materials.append(fabric)
        for poly in body.data.polygons:
            # Long-sleeved short-leg suit. The underlying asset is fixed;
            # no scenario label, animation state or camera enters this mask.
            x, _, z = poly.center
            torso = abs(x) < .23 and .67 <= z <= 1.37
            sleeves = .23 <= abs(x) < .53 and 1.04 <= z <= 1.37
            poly.material_index = int(torso or sleeves)
