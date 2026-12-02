"""Material building: game MTRL layers -> Principled BSDF node tree."""

import bpy

from .textures import TextureCache

COLOR_LAYERS = ("colormap", "colormap0", "diffusemap", "basemap", "diffuse")
NORMAL_LAYERS = ("normalmap", "bumpmap", "normalmap0")
SPECULAR_LAYERS = ("specularmap", "specmap", "specularmap0")

# AcdbMtrl float block, labelled where the meaning is reasonably clear
PARAM_LABELS = [
    "shadow_color", "shadow_color", "shadow_color", "shadow_color",   # 0x00 RGBA
    "p10", "p14", "p18", "specular_power",                             # 0x10
    "diffuse_color", "diffuse_color", "diffuse_color", "diffuse_color",  # 0x20
    "color_30", "color_30", "color_30", "color_30",
    "color_40", "color_40", "color_40", "color_40",
    "outline_color", "outline_color", "outline_color", "outline_width",  # 0x50
    "p60", "p64", "p68",
]


def layer_role(layer):
    low = layer.lower()
    if low.startswith(("normalmap", "bumpmap")):
        return "normal"
    if low.startswith(("colormap", "diffusemap", "basemap", "diffuse")):
        return "color"
    if low.startswith(("specularmap", "specmap")):
        return "specular"
    return "data"


def _uv_for_layer(links, layer):
    for ln, uv in links or ():
        if ln.lower() == layer.lower():
            return uv
    return ""


class MaterialBuilder:
    def __init__(self, model, pack_images=True, prefix=""):
        self.model = model
        self.tex = TextureCache(model, pack=pack_images)
        self.prefix = prefix
        self.cache = {}

    def get(self, name, links=None):
        if name in self.cache:
            return self.cache[name]
        src = self.model.materials.get(name)
        mat = bpy.data.materials.new(self.prefix + name)
        self.cache[name] = mat
        if src is None:
            return mat
        self._build(mat, src, links)
        return mat

    def _build(self, mat, src, links):
        nt = mat.node_tree
        nodes = nt.nodes
        bsdf = nodes.get("Principled BSDF") or nodes.new("ShaderNodeBsdfPrincipled")
        out = nodes.get("Material Output") or nodes.new("ShaderNodeOutputMaterial")
        bsdf.location = (300, 300)
        out.location = (650, 300)
        bsdf.inputs["Roughness"].default_value = 0.75
        bsdf.inputs["Specular IOR Level"].default_value = 0.2

        y = 600
        uses_alpha = False
        color_node = None
        for layer, texname in src.layers:
            low = layer.lower()
            kind = layer_role(layer)
            role = kind if kind in ("normal", "color") else "data"
            img = self.tex.get(texname, role)
            if img is None:
                continue
            node = nodes.new("ShaderNodeTexImage")
            node.image = img
            node.label = "%s: %s" % (layer, texname)
            node.location = (-500, y)
            uv = _uv_for_layer(links, layer)
            if uv:
                uvn = nodes.new("ShaderNodeUVMap")
                uvn.uv_map = uv
                uvn.location = (-750, y - 60)
                nt.links.new(uvn.outputs["UV"], node.inputs["Vector"])
            y -= 300
            if kind == "color" and not bsdf.inputs["Base Color"].is_linked:
                nt.links.new(node.outputs["Color"], bsdf.inputs["Base Color"])
                color_node = node
                if self.tex.has_alpha.get((texname, role)):
                    nt.links.new(node.outputs["Alpha"], bsdf.inputs["Alpha"])
                    uses_alpha = True
            elif kind == "normal" and not bsdf.inputs["Normal"].is_linked:
                nm = nodes.new("ShaderNodeNormalMap")
                nm.location = (0, y + 150)
                nt.links.new(node.outputs["Color"], nm.inputs["Color"])
                nt.links.new(nm.outputs["Normal"], bsdf.inputs["Normal"])
            elif kind == "specular" and not bsdf.inputs["Specular IOR Level"].is_linked:
                nt.links.new(node.outputs["Color"], bsdf.inputs["Specular IOR Level"])

        # the active image node is what Workbench / texture paint display
        if color_node is not None:
            nodes.active = color_node
        if src.params is not None:
            mat["dbzbr_params"] = [float(x) for x in src.params]
            p = src.params
            if not bsdf.inputs["Base Color"].is_linked and len(p) >= 0x2C // 4:
                bsdf.inputs["Base Color"].default_value = (p[8], p[9], p[10], 1.0)
            if len(p) >= 0x60 // 4:
                mat.line_color = (float(p[20]), float(p[21]), float(p[22]), 1.0)
        mat["dbzbr_layers"] = ["%s=%s" % l for l in src.layers]
        if uses_alpha:
            mat.surface_render_method = "DITHERED"
            mat.use_transparent_shadow = True
