"""Drive the add-on's operators headlessly.

blender -b --factory-startup --python tools/blender_ui_test.py -- <USRDIR>
"""
import os, sys, time
import addon_utils, bpy
root = sys.argv[sys.argv.index("--") + 1]
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
addon_utils.enable("io_import_dbzbr", default_set=True)
prefs = bpy.context.preferences.addons["io_import_dbzbr"].preferences
prefs.game_path = root
for o in list(bpy.data.objects): bpy.data.objects.remove(o)

def run(label, op, **kw):
    t = time.time(); r = op(**kw); print("%-28s %s %.2fs" % (label, r, time.time() - t))
    assert "FINISHED" in r, label

st = bpy.context.scene.dbzbr
run("scan", bpy.ops.dbzbr.scan)
print("characters", len(st.characters), [c.name for c in st.characters[:5]], "maps", len(st.maps))
idx = [i for i, c in enumerate(st.characters) if c.key == "vegeta1"][0]
st.character_index = idx
print("costumes", st.characters[idx].costumes)
st.costume = st.characters[idx].costumes.split(",")[-1]
run("import_character", bpy.ops.dbzbr.import_character)
arm = bpy.context.view_layer.objects.active
print("active", arm.name, arm.type, len(arm.data.bones))
run("list_animations", bpy.ops.dbzbr.list_animations)
print("clips", len(st.clips))
st.clip_filter = "provocation"
run("select_clips", bpy.ops.dbzbr.select_clips, state=True)
run("import_clips", bpy.ops.dbzbr.import_clips, only_active=False)
print("actions", [a.name for a in bpy.data.actions][:10])
G = root
path = os.path.join(root, "00.99", "character", "03_krillin_model1_ioram.pak.scz")
run("file_import_model", bpy.ops.import_scene.dbzbr_model, filepath=path)
bpy.context.view_layer.objects.active = [o for o in bpy.data.objects if o.type == "ARMATURE" and "krillin" in o.name][0]
path = os.path.join(root, "00.99", "character", "03_krillin_menu_ioram.pak.scz")
run("file_import_anim", bpy.ops.import_anim.dbzbr_spa, filepath=path)
st.map_index = 1
run("import_map", bpy.ops.dbzbr.import_map, skip_collision=True)
print("objects", len(bpy.data.objects), "images", len(bpy.data.images), "materials", len(bpy.data.materials))
print("UI-TEST-OK")
