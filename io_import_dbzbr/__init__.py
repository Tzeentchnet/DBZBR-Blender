"""Dragon Ball Zenkai Battle Royale importer for Blender 5.2.

Imports character models (meshes, skeletons, skin weights, materials and
textures), SPA animations and stages straight from the game's compressed
``.scz`` packs.  See ``docs/`` for the reverse-engineered formats.
"""

bl_info = {
    "name": "DBZ Zenkai Battle Royale Importer",
    "author": "DBZBR-Blender contributors",
    "version": (1, 0, 0),
    "blender": (5, 2, 0),
    "location": "File > Import, View3D > Sidebar > DBZBR",
    "description": "Import models, animations, materials and stages from "
                   "Dragon Ball Zenkai Battle Royale (Namco System 357)",
    "category": "Import-Export",
}

if "operators" in locals():
    import importlib
    from . import gamefs, assets, operators, ui
    from .formats import scz, stpk, sprp, texture, model, anim
    from .blender import textures, materials, build, animation, cameras
    for _m in (scz, stpk, sprp, texture, model, anim, gamefs, assets,
               textures, materials, build, animation, cameras, operators, ui):
        importlib.reload(_m)

try:
    import bpy
except ImportError:  # used as a plain library (tools/, tests) outside Blender
    bpy = None

if bpy is not None:
    from . import operators, ui


def register():
    for cls in ui.classes:
        bpy.utils.register_class(cls)
    for cls in operators.classes:
        bpy.utils.register_class(cls)
    bpy.types.Scene.dbzbr = bpy.props.PointerProperty(type=ui.DBZBR_State)
    bpy.types.TOPBAR_MT_file_import.append(operators.menu_import)


def unregister():
    bpy.types.TOPBAR_MT_file_import.remove(operators.menu_import)
    del bpy.types.Scene.dbzbr
    for cls in reversed(operators.classes):
        bpy.utils.unregister_class(cls)
    for cls in reversed(ui.classes):
        bpy.utils.unregister_class(cls)
