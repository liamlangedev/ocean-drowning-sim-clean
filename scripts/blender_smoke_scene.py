"""Entry point for Blender's bundled Python, not the project virtualenv."""

import argparse
import json
import math
import sys
import time
from pathlib import Path

import bpy
from mathutils import Vector


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("engine", choices=("cycles", "eevee"))
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES" if args.engine == "cycles" else "BLENDER_EEVEE"
    if args.engine == "cycles":
        scene.cycles.device = "CPU"
        scene.cycles.samples = 4
    scene.world = bpy.data.worlds.new("Smoke world")
    scene.world.use_nodes = True
    scene.world.node_tree.nodes["Background"].inputs[0].default_value = (0.16, 0.27, 0.5, 1)
    scene.world.node_tree.nodes["Background"].inputs[1].default_value = 0.65

    bpy.ops.mesh.primitive_cube_add()
    cube = bpy.context.object
    cube.rotation_euler.z = math.pi / 7
    material = bpy.data.materials.new("Test orange")
    material.diffuse_color = (0.87, 0.19, 0.03, 1)
    cube.data.materials.append(material)
    bpy.ops.object.light_add(type="AREA", location=(1, -3, 4))
    bpy.context.object.data.energy = 500
    bpy.context.object.rotation_euler = (math.radians(25), 0, 0)
    bpy.ops.object.camera_add(location=(4, -6, 3))
    scene.camera = bpy.context.object
    scene.camera.rotation_euler = (-Vector(scene.camera.location)).to_track_quat("-Z", "Y").to_euler()
    scene.render.resolution_x = 160
    scene.render.resolution_y = 96
    scene.render.resolution_percentage = 100
    scene.render.image_settings.file_format = "PNG"
    scene.render.filepath = str(args.output / "smoke.png")
    start = time.perf_counter()
    bpy.ops.render.render(write_still=True)
    report = {"blender": bpy.app.version_string, "engine": scene.render.engine,
              "device": "CPU" if args.engine == "cycles" else "EGL/Graphics",
              "resolution": [160, 96], "render_seconds": round(time.perf_counter() - start, 3)}
    (args.output / "render.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(report)


if __name__ == "__main__":
    main()
