"""High level, Blender independent model reader.

Turns an SPRP plus its ``.ioram``/``.vram`` blobs into plain Python/numpy
structures (textures, materials, mesh parts, scene nodes, skeleton) that the
Blender importers consume.  Everything stays in the game's native space
(Y-up, row-vector matrices); axis conversion is done by the importer.
"""

import struct

import numpy as np

from .sprp import SPRP
from .texture import TX2D

# --------------------------------------------------------------------------
# vertex declarations
# --------------------------------------------------------------------------

USAGE_NAMES = {
    0: "POSITION", 1: "COLOR", 2: "NORMAL", 3: "TANGENT", 4: "BINORMAL",
    5: "TEXCOORD", 6: "BLENDWEIGHT", 7: "BLENDINDICES",
}
# format -> (numpy dtype, component count)
VERTEX_FORMATS = {
    2: (">u4", 1),
    7: ("u1", 4),     # packed 8-bit RGBA colour
    8: (">f4", 1),
    9: (">f4", 2),
    10: (">f4", 3),
    11: (">f4", 4),
    14: (">f4", 4),
}

LOC_VRAM = 2


def read_strided(blob, offset, stride, count, dtype, comps):
    """Gather ``count`` elements of ``comps`` x ``dtype`` every ``stride`` bytes."""
    dt = np.dtype(dtype)
    size = dt.itemsize * comps
    if count == 0:
        return np.zeros((0, comps), dt.newbyteorder("="))
    end = offset + stride * (count - 1) + size
    if end > len(blob):
        raise ValueError("vertex stream out of range")
    raw = np.frombuffer(blob, np.uint8, count=end - offset, offset=offset)
    rows = np.lib.stride_tricks.as_strided(raw, shape=(count, size), strides=(stride, 1))
    return np.ascontiguousarray(rows).view(dt).reshape(count, comps).astype(dt.newbyteorder("="))


def strip_to_triangles(strip):
    """Triangle strip -> (M, 3) triangle list, degenerate triangles removed."""
    s = np.asarray(strip, dtype=np.int64)
    if s.size < 3:
        return np.zeros((0, 3), np.int64)
    a, b, c = s[:-2], s[1:-1], s[2:]
    odd = (np.arange(a.size) & 1).astype(bool)
    tri = np.stack([a, np.where(odd, c, b), np.where(odd, b, c)], 1)
    keep = (tri[:, 0] != tri[:, 1]) & (tri[:, 1] != tri[:, 2]) & (tri[:, 0] != tri[:, 2])
    return tri[keep]


class MeshPart:
    """One VBUF: a single-material vertex/index buffer."""

    def __init__(self, name):
        self.name = name
        self.material = name.rsplit(":", 1)[1] if ":" in name else ""
        self.positions = None
        self.normals = None
        self.tangents = []
        self.uvs = []          # [(set_name, (N,2))]
        self.colors = []       # [(set_name, (N,4) uint8)]
        self.weights = None    # (N,k) float
        self.joints = None     # (N,k) int
        self.triangles = None  # (M,3)
        self.missing = False   # data not present in the provided blobs

    @property
    def vertex_count(self):
        return 0 if self.positions is None else len(self.positions)


def read_vbuf(spr, res, ioram, vram):
    d = res.data
    part = MeshPart(res.name)
    if res.size >= 40:
        (loc, vram_off, io_off, size, nv, ni, _a, _b, ndecl, _n2,
         decl_off, idx_off) = struct.unpack_from(">IIIIIIHHHHII", d, 0)
    else:  # 32-byte (Raging Blast style) header: no index buffer
        (loc, vram_off, io_off, size, nv, _a, _b, ndecl, _n2,
         decl_off) = struct.unpack_from(">IIIIIHHHHI", d, 0)
        ni = 0
        idx_off = 0
    if loc == LOC_VRAM:
        blob = vram[vram_off:vram_off + size]
    elif ioram:
        blob = ioram[io_off:io_off + size]
    else:
        # IORAM-resident buffer without an .ioram blob (test stages 95-97)
        blob = b""
    blob = bytes(blob)
    if len(blob) < size:
        part.positions = np.zeros((0, 3), np.float32)
        part.triangles = np.zeros((0, 3), np.int64)
        part.missing = True
        return part

    for k in range(ndecl):
        _u, name_off, usage, index, fmt, stride, off = struct.unpack_from(
            ">IIHHHHI", spr.buf, spr.data_off + decl_off + 20 * k)
        if fmt not in VERTEX_FORMATS:
            continue
        dtype, comps = VERTEX_FORMATS[fmt]
        try:
            arr = read_strided(blob, off, stride, nv, dtype, comps)
        except ValueError:
            continue
        set_name = spr.string(name_off) if name_off else ""
        if usage == 0 and part.positions is None:
            part.positions = arr[:, :3].astype(np.float32)
        elif usage == 2 and part.normals is None:
            part.normals = arr[:, :3].astype(np.float32)
        elif usage in (3, 4):
            part.tangents.append((set_name, arr.astype(np.float32)))
        elif usage == 5:
            part.uvs.append((set_name or "UVMap", arr[:, :2].astype(np.float32)))
        elif usage == 1:
            part.colors.append((set_name or "Col", arr.astype(np.uint8) if arr.dtype == np.uint8
                                else np.clip(arr * 255, 0, 255).astype(np.uint8)))
        elif usage == 6:
            part.weights = arr if part.weights is None else np.hstack([part.weights, arr])
        elif usage == 7:
            part.joints = arr if part.joints is None else np.hstack([part.joints, arr])

    if part.positions is None:
        part.positions = np.zeros((0, 3), np.float32)
    if ni:
        strip = np.frombuffer(blob, ">u2", count=ni, offset=idx_off).astype(np.int64)
    else:
        strip = np.arange(nv)
    strip = strip[strip < nv]
    part.triangles = strip_to_triangles(strip)
    _fix_winding(part)
    return part


def _fix_winding(part):
    """Strips may start on either parity; orient faces to match the normals."""
    if part.normals is None or len(part.triangles) == 0:
        return
    p = part.positions
    t = part.triangles
    fn = np.cross(p[t[:, 1]] - p[t[:, 0]], p[t[:, 2]] - p[t[:, 0]])
    vn = part.normals[t].sum(1)
    if (np.einsum("ij,ij->i", fn, vn) < 0).mean() > 0.5:
        part.triangles = t[:, [0, 2, 1]]


# --------------------------------------------------------------------------
# materials
# --------------------------------------------------------------------------

class Material:
    def __init__(self, name):
        self.name = name
        self.layers = []   # [(layer_name, texture_name)]
        self.params = None  # AcdbMtrl floats (np.float32) or None
        self.flags = None

    def texture(self, *layer_names):
        for ln, tn in self.layers:
            if ln.lower() in layer_names:
                return tn
        return None


def read_mtrl(spr, res):
    m = Material(res.name)
    for i in range(10):
        lo, to = struct.unpack_from(">II", spr.buf, res.offset + 0x70 + 8 * i)
        if not lo and not to:
            continue
        try:
            m.layers.append((spr.string(lo), spr.string(to)))
        except (ValueError, IndexError):
            pass
    sub = res.child("AcdbMtrl") or res.child("DbzMtrl")
    if sub is not None and sub.size >= 0x6C:
        m.params = np.frombuffer(sub.data, ">f4", count=0x6C // 4).astype(np.float32)
        m.flags = bytes(sub.data[0x6C:])
    return m


# --------------------------------------------------------------------------
# scene graph
# --------------------------------------------------------------------------

class SceneNode:
    def __init__(self, path):
        self.path = path
        self.kind = ""        # transform / shape / mesh
        self.target = ""      # mesh: VBUF name, shape: SHAP name
        self.layer = ""
        self.parent = ""
        self.flags = 0
        self.matrix = None    # 4x4 row-vector local matrix or None
        self.material = None  # (material name, [(layer, uvset)])
        self.node_data = None  # [MAPNODEDATA] u32s (stage locators)

    @property
    def name(self):
        return self.path.rsplit("|", 1)[-1]

    @property
    def hidden(self):
        return bool(self.flags & 2)


def read_scene(spr):
    nodes = []
    layers = []
    for scne in spr.get("SCNE"):
        lay = scne.child("[LAYERS]")
        if lay:
            layers = [c.name for c in lay.children]
        nd = scne.child("[NODES]")
        if not nd:
            continue
        for c in nd.children:
            n = SceneNode(c.name)
            flags, dt, nm, ly, pa = struct.unpack_from(">5I", spr.buf, c.offset)
            n.flags = flags
            n.kind = spr.string(dt) if dt else ""
            n.target = spr.string(nm) if nm else ""
            n.layer = spr.string(ly) if ly else ""
            n.parent = spr.string(pa) if pa else ""
            for sub in c.children:
                if sub.name == "[TRANSFORM]" and sub.size >= 64:
                    n.matrix = np.frombuffer(sub.data, ">f4", count=16).reshape(4, 4).astype(np.float64)
                elif sub.name == "[MATERIAL]" and sub.size >= 12:
                    mo, _u, cnt = struct.unpack_from(">III", spr.buf, sub.offset)
                    links = []
                    for k in range(min(cnt, (sub.size - 12) // 12)):
                        a, b, _c = struct.unpack_from(">III", spr.buf, sub.offset + 12 + 12 * k)
                        links.append((spr.string(a) if a else "", spr.string(b) if b else ""))
                    n.material = (spr.string(mo) if mo else "", links)
                elif sub.name == "[MAPNODEDATA]":
                    n.node_data = list(struct.unpack_from(">%dI" % (sub.size // 4), spr.buf, sub.offset))
            nodes.append(n)
    return nodes, layers


# --------------------------------------------------------------------------
# skeleton
# --------------------------------------------------------------------------

class Bone:
    __slots__ = ("index", "name", "parent", "rel", "abs", "inv", "children")

    def __init__(self):
        self.parent = -1
        self.children = []


def read_skeleton(spr):
    lst = spr.get("BONE")
    if not lst:
        return []
    res = lst[0]
    base = res.offset
    buf = spr.buf
    _u0, count, _u8, entry_off, rel_off, abs_off, inv_off, _h, _u20 = struct.unpack_from(">9I", buf, base)
    # RAM dumps store absolute addresses; rebase on the entry table
    mem = entry_off - 0x24

    def cstr(o):
        o = base + o - mem
        return buf[o:buf.index(b"\0", o)].decode("latin-1")

    def mat(o):
        return np.frombuffer(buf, ">f4", count=16, offset=base + o - mem).reshape(4, 4).astype(np.float64)

    bones = []
    entry_index = {}
    for i in range(count):
        e = base + entry_off - mem + 172 * i
        idx, name_o, nchild, child_o, r_o, a_o, i_o = struct.unpack_from(">7I", buf, e)
        b = Bone()
        b.index = i
        b.name = cstr(name_o)
        b.rel = mat(r_o)
        b.abs = mat(a_o)
        b.inv = mat(i_o)
        b.children = [struct.unpack_from(">I", buf, base + child_o - mem + 4 * k)[0]
                      for k in range(nchild)]
        entry_index[entry_off + 172 * i] = i
        bones.append(b)
    for b in bones:
        b.children = [entry_index[c] for c in b.children if c in entry_index]
        for c in b.children:
            bones[c].parent = b.index
    return bones


# --------------------------------------------------------------------------
# model
# --------------------------------------------------------------------------

class Model:
    def __init__(self, spr_bytes, ioram=b"", vram=b"", name=None):
        self.spr = SPRP(spr_bytes)
        self.name = name or self.spr.name.rsplit(".", 1)[0]
        self.ioram = ioram
        self.vram = vram
        self.textures = [TX2D(r.name, r.data) for r in self.spr.get("TX2D")]
        self.materials = {}
        for r in self.spr.get("MTRL"):
            m = read_mtrl(self.spr, r)
            self.materials[m.name] = m
        self.nodes, self.layers = read_scene(self.spr)
        self.bones = read_skeleton(self.spr)
        self._parts = {r.name: r for r in self.spr.get("VBUF")}
        self._cache = {}

    def texture(self, name):
        for t in self.textures:
            if t.name == name:
                return t
        # material layers sometimes reference "<name>.tga" etc.
        base = name.rsplit(".", 1)[0]
        for t in self.textures:
            if t.name == base:
                return t
        return None

    @property
    def part_names(self):
        return list(self._parts)

    def part(self, name):
        if name not in self._cache:
            self._cache[name] = read_vbuf(self.spr, self._parts[name], self.ioram, self.vram)
        return self._cache[name]

    def has_part(self, name):
        return name in self._parts
