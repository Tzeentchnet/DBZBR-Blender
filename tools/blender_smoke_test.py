"""Headless end-to-end test inside Blender.

blender -b --factory-startup --python tools/blender_smoke_test.py -- <USRDIR> <out_dir> [character_rel] [clip_substring] [map_rel]
"""
import os, sys, time, math
import bpy
from mathutils import Vector
argv = sys.argv[sys.argv.index("--") + 1:]
root, out = argv[0], argv[1]
char_rel = argv[2] if len(argv) > 2 else "character/00_goku0_model1_ioram.pak.scz"
clip_sub = argv[3] if len(argv) > 3 else "chara_select"
map_rel = argv[4] if len(argv) > 4 else ""
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import io_import_dbzbr
io_import_dbzbr.register()
from io_import_dbzbr import gamefs, assets
from io_import_dbzbr.blender import build, animation
os.makedirs(out, exist_ok=True)

for o in list(bpy.data.objects): bpy.data.objects.remove(o)
fs = gamefs.GameFS(root)
scene = bpy.context.scene

def render(path, cam_loc, target, lens=50, res=(640, 800)):
    cam = bpy.data.objects.get("TestCam")
    if cam is None:
        cam = bpy.data.objects.new("TestCam", bpy.data.cameras.new("TestCam"))
        scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.clip_end = 5000
    cam.location = cam_loc
    d = Vector(target) - Vector(cam_loc)
    cam.rotation_euler = d.to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.render.resolution_x, scene.render.resolution_y = res
    scene.render.filepath = path
    bpy.ops.render.render(write_still=True)

t0 = time.time()
arm = None
for m in assets.load_models(fs, char_rel):
    coll, a, objs = build.import_model(m, bpy.context, {"scale": 1.0})
    arm = arm or a
    print("model", m.name, "objects", len(objs), "bones", len(m.bones))
print("import %.2fs" % (time.time() - t0))
render(os.path.join(out, "rest_front.png"), (0, -3.2, 1.0), (0, 0, 0.9))
render(os.path.join(out, "rest_side.png"), (3.2, 0, 1.0), (0, 0, 0.9))

if arm and clip_sub:
    t0 = time.time()
    ch_prefix = char_rel.split("_model")[0]
    clips = []
    for kind in ("menu", "battle"):
        rel = ch_prefix + "_%s_ioram.pak.scz" % kind
        if fs.exists(rel):
            clips += [(n, s) for n, s in assets.iter_spa(fs.read(rel), rel) if clip_sub in n]
    print("clips", [c[0] for c in clips][:10])
    if clips:
        name, spa = clips[0]
        act = animation.apply_spa(arm, spa, name)
        animation.assign_action(arm, act)
        print("anim %.2fs range" % (time.time() - t0), tuple(act.frame_range), "frames", spa.frame_count)
        for f in (int(act.frame_range[0]), int((act.frame_range[0] + act.frame_range[1]) / 2)):
            scene.frame_set(f)
            render(os.path.join(out, "anim_f%03d.png" % f), (0, -3.2, 1.0), (0, 0, 0.9))

if map_rel:
    for o in list(bpy.data.objects):
        if o.type != "CAMERA": bpy.data.objects.remove(o)
    t0 = time.time()
    n = 0
    for m in assets.load_models(fs, map_rel):
        build.import_model(m, bpy.context, {"scale": 1.0, "hide_layers": ("collision", "_col")})
        n += 1
    print("map import %d parts %.2fs" % (n, time.time() - t0))
    import numpy as np
    def size(o):
        b = [o.matrix_world @ Vector(c) for c in o.bound_box]
        return (Vector(map(max, *b)) - Vector(map(min, *b))).length
    core = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and size(o) < 1500]
    pts = [o.matrix_world @ Vector(c) for o in core for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    print("map bounds", lo, hi)
    c = (lo + hi) / 2; size = (hi - lo).length
    render(os.path.join(out, "map_top.png"), (c.x, c.y - size * 0.35, c.z + size * 0.45), c, lens=30, res=(1024, 640))
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out, "test.blend"))
print("DONE")
