"""Import one sample (character or stage) and save it as a .blend + preview PNG.

blender -b --factory-startup --python tools/export_samples.py -- <USRDIR> <OUT_DIR> char <key> <costume> [clip substrings...]
blender -b --factory-startup --python tools/export_samples.py -- <USRDIR> <OUT_DIR> map <NN>
"""
import os, sys, time
import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
root, out, kind = argv[0], argv[1], argv[2]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
import io_import_dbzbr
io_import_dbzbr.register()
from io_import_dbzbr import gamefs, assets
from io_import_dbzbr.blender import build, animation

os.makedirs(out, exist_ok=True)
for o in list(bpy.data.objects):
    bpy.data.objects.remove(o)
scene = bpy.context.scene
fs = gamefs.GameFS(root)
log = []


def bounds(objs):
    pts = [o.matrix_world @ Vector(c) for o in objs for c in o.bound_box]
    lo = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def render(path, objs, side=(0.0, -1.0, 0.25), lens=50, res=(800, 800)):
    lo, hi = bounds(objs)
    c = (lo + hi) / 2
    size = (hi - lo).length
    cam = bpy.data.objects.new("PreviewCam", bpy.data.cameras.new("PreviewCam"))
    scene.collection.objects.link(cam)
    cam.data.lens = lens
    cam.data.clip_end = size * 10
    cam.location = c + Vector(side).normalized() * size * (1.3 if lens >= 50 else 0.8)
    cam.rotation_euler = (c - cam.location).to_track_quat("-Z", "Y").to_euler()
    scene.camera = cam
    scene.render.engine = "BLENDER_WORKBENCH"
    scene.display.shading.light = "STUDIO"
    scene.display.shading.color_type = "TEXTURE"
    scene.render.resolution_x, scene.render.resolution_y = res
    tmp = path + ".tmp.png"
    scene.render.filepath = tmp
    bpy.ops.render.render(write_still=True)
    # the preview may be open in an image viewer: retry the replace briefly
    for _ in range(20):
        try:
            os.replace(tmp, path)
            break
        except OSError:
            time.sleep(0.5)


t0 = time.time()
if kind == "char":
    key, costume = argv[3], argv[4]
    clip_subs = argv[5:]
    ch = [c for c in assets.characters(fs) if c.key == key][0]
    rel = ch.models[int(costume)]
    arm = None
    for i, m in enumerate(assets.load_models(fs, rel)):
        _c, a, objs = build.import_model(m, bpy.context, {"hide_collection": i > 0})
        arm = arm or a
        log.append("model %s: %d objects, %d bones, %d textures" % (m.name, len(objs), len(m.bones), len(m.textures)))
    first = None
    if arm is not None and clip_subs:
        for pack in assets.character_animation_packs(fs, ch):
            for name, spa in assets.iter_spa(fs.read(pack), pack):
                if spa.is_dummy or not any(s in name for s in clip_subs):
                    continue
                act = animation.apply_spa(arm, spa, name.rsplit(".", 1)[0])
                first = first or act
                log.append("action %s (%d frames)" % (act.name, spa.frame_count))
    scene.render.fps = 60
    base = "%02d_%s_costume%s" % (ch.number, key, costume)
    meshes = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render
              and not any(c.hide_render for c in o.users_collection)]
    render(os.path.join(out, base + "_rest.png"), meshes)
    if first is not None:
        animation.assign_action(arm, first)
        scene.frame_start, scene.frame_end = int(first.frame_range[0]), int(first.frame_range[1])
        scene.frame_set(int(sum(first.frame_range) / 2))
        render(os.path.join(out, base + "_anim.png"), meshes)
        scene.frame_set(scene.frame_start)
else:
    num = int(argv[3])
    rel = "map/%02d_map_ioram.pak.scz" % num
    for m in assets.load_models(fs, rel):
        coll, _a, objs = build.import_model(m, bpy.context, {"hide_layers": ("collision", "_col")})
        log.append("part %s: %d objects" % (m.name, len(objs)))
    base = "map_%02d" % num

    def size(o):
        lo, hi = bounds([o])
        return (hi - lo).length
    core = [o for o in bpy.data.objects if o.type == "MESH" and not o.hide_render and size(o) < 1500]
    core = core or [o for o in bpy.data.objects if o.type == "MESH"]
    if not core:
        log.append("no mesh geometry on disk for this stage - preview skipped")
    else:
        render(os.path.join(out, base + "_overview.png"), core, side=(0.0, -0.8, 1.0), lens=30, res=(1280, 720))
    # one frame from the middle of each intro camera shot
    for mk in sorted(scene.timeline_markers, key=lambda m: m.frame):
        if mk.camera is None:
            continue
        scene.frame_set(mk.frame + 100)
        scene.render.resolution_x, scene.render.resolution_y = 1280, 720
        tmp = os.path.join(out, "%s_%s.png" % (base, mk.name))
        scene.render.filepath = tmp + ".tmp.png"
        bpy.ops.render.render(write_still=True)
        os.replace(tmp + ".tmp.png", tmp)
        log.append("camera shot %s rendered at frame %d" % (mk.name, mk.frame + 100))
    scene.frame_set(0)

markers = sorted((m for m in scene.timeline_markers if m.camera), key=lambda m: m.frame)
if markers:
    # stage files: drop the preview camera so the intro plays as authored
    for o in [o for o in bpy.data.objects if o.name.startswith("PreviewCam")]:
        bpy.data.objects.remove(o)
    scene.camera = markers[0].camera
    scene.frame_set(0)
blend = os.path.join(out, base + ".blend")
bpy.ops.wm.save_as_mainfile(filepath=blend, compress=True)
log.append("saved %s in %.1fs" % (blend, time.time() - t0))
with open(os.path.join(out, base + ".log.txt"), "w") as f:
    f.write("\n".join(log) + "\n")
print("\n".join(log))
