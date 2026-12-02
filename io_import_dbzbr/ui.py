"""Preferences, scene state and the View3D sidebar browser."""

import bpy
from bpy.props import (BoolProperty, CollectionProperty, EnumProperty, FloatProperty,
                       IntProperty, PointerProperty, StringProperty)

from . import operators

ADDON_ID = __package__


def _rescan(self, context):
    operators.reset_fs()


class DBZBR_Preferences(bpy.types.AddonPreferences):
    bl_idname = ADDON_ID

    game_path: StringProperty(
        name="Game Folder (USRDIR)",
        description="Folder containing the 00.99, 01.01, ... patch folders",
        subtype="DIR_PATH",
        update=_rescan,
    )

    def draw(self, context):
        self.layout.prop(self, "game_path")
        self.layout.label(text="Later patch folders override earlier ones.", icon="INFO")


class DBZBR_Character(bpy.types.PropertyGroup):
    key: StringProperty()
    number: IntProperty()
    costumes: StringProperty()


class DBZBR_Map(bpy.types.PropertyGroup):
    path: StringProperty()


class DBZBR_Clip(bpy.types.PropertyGroup):
    selected: BoolProperty(name="", default=False)
    pack: StringProperty()
    source: StringProperty()
    label: StringProperty()
    frames: FloatProperty()


def _costume_items(self, context):
    items = []
    if 0 <= self.character_index < len(self.characters):
        for k in self.characters[self.character_index].costumes.split(","):
            if k:
                items.append((k, "Costume %s" % k, ""))
    if not items:
        items = [("1", "Costume 1", "")]
    _costume_items.cache = items  # keep strings alive (Blender enum quirk)
    return items


class DBZBR_State(bpy.types.PropertyGroup):
    characters: CollectionProperty(type=DBZBR_Character)
    character_index: IntProperty()
    costume: EnumProperty(name="Costume", items=_costume_items)
    maps: CollectionProperty(type=DBZBR_Map)
    map_index: IntProperty()
    clips: CollectionProperty(type=DBZBR_Clip)
    clip_index: IntProperty()
    clip_filter: StringProperty(name="Filter", default="",
                                options={"TEXTEDIT_UPDATE"})


class DBZBR_UL_characters(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        n = len(item.costumes.split(",")) if item.costumes else 0
        layout.label(text=item.name, icon="ARMATURE_DATA")
        layout.label(text="%d" % n)


class DBZBR_UL_maps(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        layout.label(text=item.name, icon="WORLD")


class DBZBR_UL_clips(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, "selected", text="")
        row.label(text=item.name)
        sub = row.row()
        sub.alignment = "RIGHT"
        sub.label(text="%s %d" % (item.label, item.frames))

    def filter_items(self, context, data, propname):
        items = getattr(data, propname)
        flt = context.scene.dbzbr.clip_filter.lower()
        flags = [self.bitflag_filter_item if flt in it.name.lower() else 0 for it in items]
        return flags, []


class DBZBR_PT_browser(bpy.types.Panel):
    bl_label = "DBZ Battle Royale"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "DBZBR"

    def draw(self, context):
        layout = self.layout
        addon = context.preferences.addons.get(ADDON_ID)
        if addon:
            layout.prop(addon.preferences, "game_path", text="")
        layout.operator("dbzbr.scan", icon="FILE_REFRESH")


class DBZBR_PT_characters(bpy.types.Panel):
    bl_label = "Characters"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "DBZBR"
    bl_parent_id = "DBZBR_PT_browser"

    def draw(self, context):
        st = context.scene.dbzbr
        layout = self.layout
        layout.template_list("DBZBR_UL_characters", "", st, "characters", st, "character_index", rows=6)
        row = layout.row(align=True)
        row.prop(st, "costume", text="")
        row.operator("dbzbr.import_character", icon="IMPORT")


class DBZBR_PT_animations(bpy.types.Panel):
    bl_label = "Animations"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "DBZBR"
    bl_parent_id = "DBZBR_PT_browser"

    def draw(self, context):
        st = context.scene.dbzbr
        layout = self.layout
        layout.operator("dbzbr.list_animations", icon="ACTION")
        layout.prop(st, "clip_filter", icon="VIEWZOOM")
        layout.template_list("DBZBR_UL_clips", "", st, "clips", st, "clip_index", rows=8)
        row = layout.row(align=True)
        row.operator("dbzbr.select_clips", text="Check Filtered").state = True
        row.operator("dbzbr.select_clips", text="Uncheck").state = False
        row = layout.row(align=True)
        row.operator("dbzbr.import_clips", text="Import Highlighted").only_active = True
        row.operator("dbzbr.import_clips", text="Import Checked").only_active = False
        if operators.find_armature(context) is None:
            layout.label(text="Select an imported armature", icon="ERROR")


class DBZBR_PT_maps(bpy.types.Panel):
    bl_label = "Stages"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "DBZBR"
    bl_parent_id = "DBZBR_PT_browser"
    bl_options = {"DEFAULT_CLOSED"}

    def draw(self, context):
        st = context.scene.dbzbr
        self.layout.template_list("DBZBR_UL_maps", "", st, "maps", st, "map_index", rows=5)
        self.layout.operator("dbzbr.import_map", icon="IMPORT")


classes = (
    DBZBR_Preferences,
    DBZBR_Character,
    DBZBR_Map,
    DBZBR_Clip,
    DBZBR_State,
    DBZBR_UL_characters,
    DBZBR_UL_maps,
    DBZBR_UL_clips,
    DBZBR_PT_browser,
    DBZBR_PT_characters,
    DBZBR_PT_animations,
    DBZBR_PT_maps,
)
