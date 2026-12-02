"""Direct (in-memory) texture creation: no temp files, pixels via numpy."""

import bpy
import numpy as np


def _set_pixels(img, rgba):
    img.pixels.foreach_set(rgba.ravel())
    img.update()


def dxt5nm_to_rgb(rgba):
    """DXT5nm normal maps: X in alpha, Y in green (+Y up) -> tangent-space RGB."""
    x = rgba[..., 3] * 2.0 - 1.0
    y = rgba[..., 1] * 2.0 - 1.0
    z = np.sqrt(np.clip(1.0 - x * x - y * y, 0.0, 1.0))
    out = np.empty_like(rgba)
    out[..., 0] = x * 0.5 + 0.5
    out[..., 1] = y * 0.5 + 0.5
    out[..., 2] = z * 0.5 + 0.5
    out[..., 3] = 1.0
    return out


def looks_like_dxt5nm(rgba):
    """Zenkai normal maps: Y replicated into R, G and B, X in alpha."""
    r, g, b, a = (rgba[..., i] for i in range(4))
    grey = float(np.abs(r - g).mean()) < 0.02 and float(np.abs(b - g).mean()) < 0.02
    return grey and float(a.std()) > 0.003 and abs(float(a.mean()) - 0.5) < 0.1


class TextureCache:
    """Creates one Blender image per (model, texture, role)."""

    def __init__(self, model, pack=True):
        self.model = model
        self.pack = pack
        self.images = {}
        self.has_alpha = {}

    def get(self, tex_name, role="color"):
        key = (tex_name, role)
        if key in self.images:
            return self.images[key]
        tex = self.model.texture(tex_name)
        if tex is None or not self.model.vram:
            self.images[key] = None
            return None
        try:
            rgba = tex.decode(self.model.vram)
        except Exception as exc:  # unsupported / truncated texture
            print("DBZBR: texture %s: %s" % (tex_name, exc))
            self.images[key] = None
            return None
        name = tex.name
        if role == "normal":
            if tex.format_name == "DXT5" and looks_like_dxt5nm(rgba):
                rgba = dxt5nm_to_rgb(rgba)
            name += "_nrm"
        img = bpy.data.images.new(name, tex.width, tex.height, alpha=True)
        # colour space must be set *before* filling: changing it afterwards
        # regenerates a generated image and discards the pixels
        if role in ("normal", "data"):
            img.colorspace_settings.is_data = True
        _set_pixels(img, rgba)
        img["dbzbr_format"] = tex.format_name
        img["dbzbr_source"] = self.model.name
        if self.pack:
            img.pack()
        self.has_alpha[key] = bool((rgba[..., 3] < 0.99).any())
        self.images[key] = img
        return img
