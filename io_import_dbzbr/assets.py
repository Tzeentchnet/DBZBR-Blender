"""Game asset catalogue: pairs ioram/vram packs and finds models/animations.

File conventions (all ``.scz`` compressed STPK packs):

``character/NN_<chara>_modelK_ioram.pak``  SPR + IORAM of costume K
``character/NN_<chara>_modelK_vram.pak``   matching VRAM (textures)
``character/NN_<chara>_battle_ioram.pak``  ``mList.par`` battle animations
``character/NN_<chara>_menu_ioram.pak``    menu/pose ``.spa`` clips
``map/NN_map_ioram.pak`` / ``_vram.pak``   stage geometry (VBUFs live in VRAM)
``effect/<chara>_ioram.pak``                character effect meshes
"""

import os
import re

from .formats import scz, stpk
from .formats.model import Model
from .formats.anim import PAR, SPA

_CHAR_RE = re.compile(r"^(\d+)_(.+?)_model(\d+)_ioram\.pak\.scz$", re.I)
_MAP_RE = re.compile(r"^(\d+)_map_ioram\.pak\.scz$", re.I)


def vram_pack_for(rel):
    """``..._ioram.pak.scz`` -> ``..._vram.pak.scz``."""
    return re.sub(r"_ioram(\.pak(?:\.scz)?)$", r"_vram\1", rel, flags=re.I)


def _leaf_map(data):
    """{basename: bytes-like} for every leaf of an STPK (or {} if not STPK)."""
    out = {}
    if data and stpk.is_stpk(data):
        for path, e in stpk.walk(data):
            out.setdefault(e.name, e.data)
            out.setdefault(path, e.data)
    return out


def load_models_from_packs(ioram_data, vram_data=b"", only=None):
    """Yield :class:`Model` for every SPR with geometry in a pack pair."""
    io = _leaf_map(ioram_data)
    vr = _leaf_map(vram_data)
    for name, data in list(io.items()):
        if "/" in name or not name.lower().endswith(".spr"):
            continue
        if only and only(name) is False:
            continue
        if bytes(data[:4]) != b"SPRP":
            continue
        from .formats.sprp import SPRP
        hdr = SPRP(data)
        if not hdr.get("VBUF") and not any(
                n.name == "[TRANSFORM]" for sc in hdr.get("SCNE") for _d, n in sc.walk()):
            continue  # texture-only / empty resource sets
        ioram = io.get(hdr.ioram_name, b"") if hdr.ioram_name else b""
        if not ioram:
            ioram = io.get(name[:-4] + ".ioram", b"")
        vram = vr.get(hdr.vram_name, b"") if hdr.vram_name else b""
        if not vram:
            vram = io.get(hdr.vram_name, b"") or vr.get(name[:-4] + ".vram", b"")
        yield Model(data, bytes(ioram), bytes(vram), name=name[:-4])


def primary_first(models, rel=""):
    """Main character model first: its name starts with the pack's roster
    number (``16_cell_2_a00`` in ``16_cell2_model1``); props and alternate
    forms (``ring``, ``cell_bomb_a00``, ``*_win_a00``) follow."""
    num = os.path.basename(rel).split("_", 1)[0] + "_"

    def key(m):
        main = m.name.startswith(num) and "_win" not in m.name
        return (not main, -len(m.part_names), -len(m.bones))
    return sorted(models, key=key)


def load_models(fs, rel, only=None):
    """Load models from a game-relative ``*_ioram.pak.scz`` path."""
    ioram = fs.read(rel)
    vrel = vram_pack_for(rel)
    vram = fs.read(vrel) if fs.exists(vrel) else b""
    models = list(load_models_from_packs(ioram, vram, only))
    return primary_first(models, rel) if rel.startswith("character/") else models


def load_models_from_file(path):
    """Load models from a file on disk: a pack (.pak/.scz) or an extracted .spr."""
    low = path.lower()
    if low.endswith(".spr"):
        base = path[:-4]
        with open(path, "rb") as f:
            spr = f.read()
        from .formats.sprp import SPRP
        hdr = SPRP(spr)
        folder = os.path.dirname(path)

        def side(name, ext):
            for cand in ([os.path.join(folder, name)] if name else []) + [base + ext]:
                if os.path.isfile(cand):
                    with open(cand, "rb") as f:
                        return f.read()
            return b""

        return [Model(spr, side(hdr.ioram_name, ".ioram"), side(hdr.vram_name, ".vram"),
                      name=os.path.basename(base))]
    with open(path, "rb") as f:
        ioram = scz.decompress(f.read())
    vpath = vram_pack_for(path)
    vram = b""
    if vpath != path and os.path.isfile(vpath):
        with open(vpath, "rb") as f:
            vram = scz.decompress(f.read())
    return list(load_models_from_packs(ioram, vram))


# --------------------------------------------------------------------------
# animations
# --------------------------------------------------------------------------

def iter_spa(data, source=""):
    """Yield (name, SPA) from raw bytes: a PAR, an STPK, or a single SPA."""
    data = bytes(data)
    if data[:4] == b"PAR\x02":
        for name, blob in PAR(data):
            if name.lower().endswith((".spa", ".sp", ".s")) or blob[:4] == b"\0\0\0\0":
                try:
                    yield name, SPA(blob, name)
                except Exception:
                    continue
    elif stpk.is_stpk(data):
        for path, e in stpk.walk(data):
            low = e.name.lower()
            if low.endswith(".spa") and e.size >= 0x30:
                try:
                    yield e.name, SPA(e.data, e.name)
                except Exception:
                    continue
            elif low.endswith(".par") and bytes(e.data[:4]) == b"PAR\x02":
                yield from iter_spa(e.data, e.name)
    else:
        yield source, SPA(data, source)


def load_animations_from_file(path):
    with open(path, "rb") as f:
        data = scz.decompress(f.read())
    return list(iter_spa(data, os.path.basename(path)))


# --------------------------------------------------------------------------
# catalogue
# --------------------------------------------------------------------------

class Character:
    def __init__(self, number, key):
        self.number = number
        self.key = key            # e.g. "goku0"
        self.models = {}          # costume number -> rel path

    @property
    def label(self):
        return "%02d %s" % (self.number, self.key)


def characters(fs):
    out = {}
    for rel in fs.list("character"):
        m = _CHAR_RE.match(os.path.basename(rel))
        if not m:
            continue
        num, key, k = int(m.group(1)), m.group(2), int(m.group(3))
        ch = out.setdefault((num, key), Character(num, key))
        ch.models[k] = rel
    return [out[k] for k in sorted(out)]


def character_animation_packs(fs, ch):
    """Relative paths of animation packs for a character (existing only)."""
    prefix = "character/%02d_%s_" % (ch.number, ch.key)
    packs = []
    for kind in ("battle", "menu"):
        rel = prefix + kind + "_ioram.pak.scz"
        if fs.exists(rel):
            packs.append(rel)
    return packs


def maps(fs):
    out = []
    for rel in fs.list("map"):
        m = _MAP_RE.match(os.path.basename(rel))
        if m:
            out.append((int(m.group(1)), rel))
    return sorted(out)
