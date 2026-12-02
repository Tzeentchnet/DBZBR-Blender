"""Import operators (File > Import and the sidebar browser)."""

import os
import time

import bpy
from bpy.props import BoolProperty, CollectionProperty, EnumProperty, FloatProperty, StringProperty
from bpy_extras.io_utils import ImportHelper

from . import assets, gamefs
from .blender import animation, build

ADDON_ID = __package__


def prefs(context):
    addon = context.preferences.addons.get(ADDON_ID)
    return addon.preferences if addon else None


_FS = {"root": None, "fs": None}


def get_fs(context):
    p = prefs(context)
    root = bpy.path.abspath(p.game_path) if p else ""
    if not root:
        raise RuntimeError("Set the game folder (USRDIR) in the add-on preferences or the DBZBR panel")
    if _FS["root"] != root:
        _FS["fs"] = gamefs.GameFS(root)
        _FS["root"] = root
    return _FS["fs"]


def reset_fs():
    _FS["root"] = None
    _FS["fs"] = None


# --------------------------------------------------------------------------
# shared option sets
# --------------------------------------------------------------------------

class ModelOptions:
    scale: FloatProperty(name="Scale", default=1.0, min=0.0001, soft_max=100.0,
                         description="Game units are roughly metres")
    import_armature: BoolProperty(name="Armature", default=True)
    pack_images: BoolProperty(name="Pack Textures", default=True,
                              description="Store decoded textures inside the .blend")
    hide_hidden: BoolProperty(name="Hide Alternate Parts", default=True,
                              description="Hide nodes the game hides by default "
                                          "(spare mouths, swapped items)")
    flip_v: BoolProperty(name="Flip V", default=True,
                         description="Convert the game's top-left UV origin to Blender's")

    def model_options(self):
        return {
            "scale": self.scale,
            "armature": self.import_armature,
            "pack_images": self.pack_images,
            "hide_hidden": self.hide_hidden,
            "flip_v": self.flip_v,
        }


class MapOptions:
    skip_collision: BoolProperty(name="Skip Collision", default=False,
                                 description="Do not import collision layers")
    hide_collision: BoolProperty(name="Hide Collision", default=True,
                                 description="Import collision layers hidden")
    vertex_colors: BoolProperty(name="Vertex Colours", default=True,
                                description="Modulate stage materials by vertex colour "
                                            "(fog, decal fades, baked lighting)")
    vertex_color_scale: FloatProperty(name="Vertex Colour Scale", default=2.0, min=0.0, max=4.0,
                                      description="Multiplier for vertex colours "
                                                  "(the game treats 0.5 as neutral)")
    import_cameras: BoolProperty(name="Intro Cameras", default=True,
                                 description="Create the stage's animated intro cameras")
    camera_sequence: BoolProperty(name="Sequence Cameras", default=True,
                                  description="Play the camera shots back to back with "
                                              "camera-switching timeline markers")
    camera_lens: FloatProperty(name="Camera Lens", default=35.0, min=1.0, max=500.0,
                               subtype="DISTANCE_CAMERA",
                               description="Focal length (not stored in the game data; "
                                           "35 mm is the Maya default)")


class AnimOptions:
    fps: EnumProperty(name="Game FPS", items=[("60", "60", "Game runs at 60 fps"),
                                              ("30", "30", "Treat keys as 30 fps frames")],
                      default="60")
    set_scene_fps: BoolProperty(name="Set Scene FPS", default=True)
    use_translation: BoolProperty(name="Translation", default=True)
    skip_dummy: BoolProperty(name="Skip Empty Clips", default=True,
                             description="Skip placeholder clips (dummy.spa)")


def _map_options(op, base):
    o = dict(base)
    col = ("collision", "_col")
    o["skip_layers"] = col if op.skip_collision else ()
    o["hide_layers"] = col if op.hide_collision else ()
    o["vertex_colors"] = op.vertex_colors
    o["vertex_color_scale"] = op.vertex_color_scale
    o["cameras"] = op.import_cameras
    o["camera_sequence"] = op.camera_sequence
    o["camera_lens"] = op.camera_lens
    return o


def _apply_fps(context, op):
    if op.set_scene_fps:
        context.scene.render.fps = int(op.fps)
        context.scene.render.fps_base = 1.0


def import_clips(context, arm, clips, op, assign_first=True):
    count = 0
    first = None
    for name, spa in clips:
        if op.skip_dummy and (spa.is_dummy or "dummy" in name.lower()):
            continue
        act = animation.apply_spa(arm, spa, name=name.rsplit(".", 1)[0],
                                  use_translation=op.use_translation)
        first = first or act
        count += 1
    if first is not None and assign_first:
        animation.assign_action(arm, first)
        context.scene.frame_start = int(first.frame_range[0])
        context.scene.frame_end = int(first.frame_range[1])
    return count


def find_armature(context):
    obj = context.active_object
    if obj is not None and obj.type == "ARMATURE":
        return obj
    if obj is not None and obj.parent is not None and obj.parent.type == "ARMATURE":
        return obj.parent
    for o in context.selected_objects:
        if o.type == "ARMATURE":
            return o
    return None


# --------------------------------------------------------------------------
# File > Import
# --------------------------------------------------------------------------

class DBZBR_OT_import_model(bpy.types.Operator, ImportHelper, ModelOptions, MapOptions):
    """Import a DBZBR model or stage (.pak.scz ioram pack, .pak or extracted .spr)"""
    bl_idname = "import_scene.dbzbr_model"
    bl_label = "Import DBZBR Model / Level"
    bl_options = {"REGISTER", "UNDO", "PRESET"}

    filename_ext = ".scz"
    filter_glob: StringProperty(default="*.scz;*.pak;*.spr", options={"HIDDEN"})
    files: CollectionProperty(type=bpy.types.OperatorFileListElement, options={"HIDDEN", "SKIP_SAVE"})
    directory: StringProperty(subtype="DIR_PATH", options={"HIDDEN", "SKIP_SAVE"})

    def execute(self, context):
        paths = [os.path.join(self.directory, f.name) for f in self.files if f.name] or [self.filepath]
        t0 = time.time()
        n = 0
        for path in paths:
            if "_vram." in os.path.basename(path).lower():
                path = path.replace("_vram.", "_ioram.")
            try:
                models = assets.load_models_from_file(path)
            except Exception as exc:
                self.report({"ERROR"}, "%s: %s" % (os.path.basename(path), exc))
                continue
            opts = _map_options(self, self.model_options())
            for m in models:
                build.import_model(m, context, opts)
                n += 1
        self.report({"INFO"}, "Imported %d model(s) in %.1fs" % (n, time.time() - t0))
        return {"FINISHED"} if n else {"CANCELLED"}

    def draw(self, context):
        layout = self.layout
        layout.use_property_split = True
        for p in ("scale", "import_armature", "pack_images", "hide_hidden", "flip_v",
                  "skip_collision", "hide_collision", "vertex_colors", "vertex_color_scale",
                  "import_cameras", "camera_sequence",
                  "camera_lens"):
            layout.prop(self, p)


class DBZBR_OT_import_anim(bpy.types.Operator, ImportHelper, AnimOptions):
    """Import DBZBR animations (battle/menu pack, mList.par or .spa) onto the active armature"""
    bl_idname = "import_anim.dbzbr_spa"
    bl_label = "Import DBZBR Animation"
    bl_options = {"REGISTER", "UNDO"}

    filename_ext = ".scz"
    filter_glob: StringProperty(default="*.scz;*.pak;*.par;*.spa", options={"HIDDEN"})
    name_filter: StringProperty(name="Name Contains", default="",
                                description="Only import clips whose name contains this text")

    @classmethod
    def poll(cls, context):
        return find_armature(context) is not None

    def execute(self, context):
        arm = find_armature(context)
        try:
            clips = assets.load_animations_from_file(self.filepath)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        flt = self.name_filter.lower()
        clips = [c for c in clips if flt in c[0].lower()]
        _apply_fps(context, self)
        n = import_clips(context, arm, clips, self)
        self.report({"INFO"}, "Imported %d action(s)" % n)
        return {"FINISHED"} if n else {"CANCELLED"}


# --------------------------------------------------------------------------
# Game browser
# --------------------------------------------------------------------------

class DBZBR_OT_scan(bpy.types.Operator):
    """Index the game folder (merging patch folders, latest wins)"""
    bl_idname = "dbzbr.scan"
    bl_label = "Scan Game Folder"

    def execute(self, context):
        reset_fs()
        try:
            fs = get_fs(context)
        except Exception as exc:
            self.report({"ERROR"}, str(exc))
            return {"CANCELLED"}
        st = context.scene.dbzbr
        st.characters.clear()
        for ch in assets.characters(fs):
            item = st.characters.add()
            item.name = ch.label
            item.key = ch.key
            item.number = ch.number
            item.costumes = ",".join(str(k) for k in sorted(ch.models))
        st.maps.clear()
        for num, rel in assets.maps(fs):
            item = st.maps.add()
            item.name = os.path.basename(rel).split("_ioram")[0]
            item.path = rel
        self.report({"INFO"}, "%d characters, %d stages, patches %s..%s" % (
            len(st.characters), len(st.maps), fs.patches[0], fs.patches[-1]))
        return {"FINISHED"}


def _current_character(context):
    st = context.scene.dbzbr
    if not (0 <= st.character_index < len(st.characters)):
        return None
    return st.characters[st.character_index]


class DBZBR_OT_import_character(bpy.types.Operator, ModelOptions, AnimOptions):
    """Import the selected character costume (and optionally its idle animation)"""
    bl_idname = "dbzbr.import_character"
    bl_label = "Import Character"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        st = context.scene.dbzbr
        item = _current_character(context)
        if item is None:
            self.report({"ERROR"}, "Scan the game folder and pick a character")
            return {"CANCELLED"}
        fs = get_fs(context)
        rel = "character/%02d_%s_model%s_ioram.pak.scz" % (item.number, item.key, st.costume)
        if not fs.exists(rel):
            self.report({"ERROR"}, "Missing %s" % rel)
            return {"CANCELLED"}
        t0 = time.time()
        opts = self.model_options()
        arm = None
        for i, m in enumerate(assets.load_models(fs, rel)):
            # extra models in a costume pack (props, alternate win/bomb forms)
            # are imported hidden so they do not overlap the character
            _coll, a, _objs = build.import_model(m, context, dict(opts, hide_collection=i > 0))
            arm = arm or a
        if arm is not None:
            context.view_layer.objects.active = arm
            arm.select_set(True)
        self.report({"INFO"}, "Imported %s costume %s in %.1fs" % (item.key, st.costume, time.time() - t0))
        return {"FINISHED"}


class DBZBR_OT_list_animations(bpy.types.Operator):
    """List the animation clips of the selected character"""
    bl_idname = "dbzbr.list_animations"
    bl_label = "List Animations"

    def execute(self, context):
        st = context.scene.dbzbr
        item = _current_character(context)
        if item is None:
            return {"CANCELLED"}
        fs = get_fs(context)
        ch = assets.Character(item.number, item.key)
        st.clips.clear()
        for rel in assets.character_animation_packs(fs, ch):
            pack = rel.split("_")[-2]  # battle / menu
            for name, spa in assets.iter_spa(fs.read(rel), rel):
                if spa.is_dummy or "dummy" in name.lower():
                    continue
                c = st.clips.add()
                c.name = name.rsplit(".", 1)[0]
                c.pack = rel
                c.source = name
                c.frames = spa.frame_count
                c.label = pack
        self.report({"INFO"}, "%d clips" % len(st.clips))
        return {"FINISHED"}


class DBZBR_OT_import_clips(bpy.types.Operator, AnimOptions):
    """Import the checked clips (or the highlighted one) onto the active armature"""
    bl_idname = "dbzbr.import_clips"
    bl_label = "Import Clips"
    bl_options = {"REGISTER", "UNDO"}

    only_active: BoolProperty(name="Only Highlighted", default=False)

    @classmethod
    def poll(cls, context):
        return find_armature(context) is not None and len(context.scene.dbzbr.clips)

    def execute(self, context):
        st = context.scene.dbzbr
        arm = find_armature(context)
        fs = get_fs(context)
        if self.only_active:
            wanted = [st.clips[st.clip_index]] if 0 <= st.clip_index < len(st.clips) else []
        else:
            wanted = [c for c in st.clips if c.selected] or \
                     ([st.clips[st.clip_index]] if 0 <= st.clip_index < len(st.clips) else [])
        by_pack = {}
        for c in wanted:
            by_pack.setdefault(c.pack, set()).add(c.source)
        clips = []
        for rel, names in by_pack.items():
            for name, spa in assets.iter_spa(fs.read(rel), rel):
                if name in names:
                    clips.append((name, spa))
        _apply_fps(context, self)
        n = import_clips(context, arm, clips, self)
        self.report({"INFO"}, "Imported %d action(s)" % n)
        return {"FINISHED"} if n else {"CANCELLED"}


class DBZBR_OT_select_clips(bpy.types.Operator):
    """Check or uncheck all listed clips matching the filter"""
    bl_idname = "dbzbr.select_clips"
    bl_label = "Select Clips"

    state: BoolProperty(default=True)

    def execute(self, context):
        st = context.scene.dbzbr
        flt = st.clip_filter.lower()
        for c in st.clips:
            if flt in c.name.lower():
                c.selected = self.state
        return {"FINISHED"}


class DBZBR_OT_import_map(bpy.types.Operator, ModelOptions, MapOptions):
    """Import the selected stage"""
    bl_idname = "dbzbr.import_map"
    bl_label = "Import Stage"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        st = context.scene.dbzbr
        if not (0 <= st.map_index < len(st.maps)):
            self.report({"ERROR"}, "Scan the game folder and pick a stage")
            return {"CANCELLED"}
        fs = get_fs(context)
        rel = st.maps[st.map_index].path
        t0 = time.time()
        n = 0
        opts = _map_options(self, self.model_options())
        for m in assets.load_models(fs, rel):
            build.import_model(m, context, opts)
            n += 1
        self.report({"INFO"}, "Imported %d stage part(s) in %.1fs" % (n, time.time() - t0))
        return {"FINISHED"}


def menu_import(self, context):
    self.layout.operator(DBZBR_OT_import_model.bl_idname, text="DBZ Battle Royale Model / Level")
    self.layout.operator(DBZBR_OT_import_anim.bl_idname, text="DBZ Battle Royale Animation")


classes = (
    DBZBR_OT_import_model,
    DBZBR_OT_import_anim,
    DBZBR_OT_scan,
    DBZBR_OT_import_character,
    DBZBR_OT_list_animations,
    DBZBR_OT_import_clips,
    DBZBR_OT_select_clips,
    DBZBR_OT_import_map,
)
