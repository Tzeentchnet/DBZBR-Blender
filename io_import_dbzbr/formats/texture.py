"""TX2D texture headers and numpy texture decoding.

TX2D record (36 bytes, big-endian)::

    +00 u32 location      2 = VRAM
    +04 u32 vram_offset   offset into the companion .vram blob
    +08 u32 0
    +0C u32 vram_size     size including all mip levels
    +10 u16 width; u16 height
    +14 u16 depth; u16 mip_count
    +18 u32 0
    +1C u32 sampler       (0xA7280A8x - PS3 GCM remap/filter word)
    +20 u32 format        format code in the top 5 bits (see FORMATS)

Block-compressed (DXT) data is stored linearly; uncompressed formats are
Morton (Z-order) swizzled like other PS3 RSX textures.  Each texture holds its
full mip chain; only the top level is decoded here.  Decoders return float32 RGBA arrays, bottom
row first, ready for ``Image.pixels.foreach_set``.
"""

import struct

import numpy as np

# format code (format_word >> 27) -> (name, bits per pixel, block compressed)
FORMATS = {
    0: ("ARGB8", 32, False),   # assumed (not seen in retail data), swizzled
    1: ("DXT1", 4, True),
    2: ("DXT5", 8, True),
    3: ("DXT5", 8, True),      # verified visually: DXT5, not DXT3
    4: ("DXT5", 8, True),
    5: ("RGB565", 16, False),  # verified on 36_gohan7 eye_R, Morton swizzled
}


class TX2D:
    __slots__ = ("name", "location", "offset", "size", "width", "height",
                 "depth", "mips", "sampler", "format_word")

    def __init__(self, name, data):
        (self.location, self.offset, _z, self.size, self.width, self.height,
         self.depth, self.mips, _u18, self.sampler, self.format_word) = struct.unpack_from(
            ">IIIIHHHHIII", data, 0)
        self.name = name

    @property
    def code(self):
        return self.format_word >> 27

    @property
    def format_name(self):
        return FORMATS.get(self.code, ("UNKNOWN_%d" % self.code, 0, False))[0]

    def level0_size(self):
        name, bpp, block = FORMATS.get(self.code, (None, 0, False))
        if block:
            bw = max(1, (self.width + 3) // 4)
            bh = max(1, (self.height + 3) // 4)
            return bw * bh * (8 if name == "DXT1" else 16)
        return self.width * self.height * bpp // 8

    def decode(self, vram):
        """Return (H, W, 4) float32 RGBA, rows flipped for Blender."""
        raw = bytes(vram[self.offset:self.offset + self.level0_size()])
        name = self.format_name
        w, h = self.width, self.height
        if name == "DXT1":
            rgba = decode_dxt1(raw, w, h)
        elif name == "DXT3":
            rgba = decode_dxt3(raw, w, h)
        elif name == "DXT5":
            rgba = decode_dxt5(raw, w, h)
        elif name == "ARGB8":
            a = np.frombuffer(raw, np.uint8).reshape(-1, 4)[morton_index(w, h)]
            rgba = a[..., [1, 2, 3, 0]]  # stored A8R8G8B8 big-endian
        elif name == "RGB565":
            v = np.frombuffer(raw, ">u2").astype(np.uint32)[morton_index(w, h)]
            r, g, b = (v >> 11) & 31, (v >> 5) & 63, v & 31
            rgba = np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2),
                             np.full_like(v, 255)], -1).astype(np.uint8)
        else:
            raise ValueError("unsupported texture format 0x%08X" % self.format_word)
        return np.ascontiguousarray(rgba[::-1]).astype(np.float32) / 255.0


def morton_index(w, h):
    """(h, w) array of source texel indices for an RSX swizzled texture.

    x and y bits are interleaved (x first) while both axes still have bits;
    the remaining bits of the longer axis follow.
    """
    y, x = np.mgrid[:h, :w]
    idx = np.zeros((h, w), np.int64)
    bx, by = w.bit_length() - 1, h.bit_length() - 1
    sx = sy = i = 0
    while sx < bx or sy < by:
        if sx < bx:
            idx |= ((x >> sx) & 1) << i
            sx += 1
            i += 1
        if sy < by:
            idx |= ((y >> sy) & 1) << i
            sy += 1
            i += 1
    return idx


# --------------------------------------------------------------------------
# Block decoders (vectorised over all 4x4 blocks)
# --------------------------------------------------------------------------

def _unblock(px, w, h):
    """(by, bx, 4, 4, C) block pixels -> (h, w, C) image, cropped."""
    by, bx = px.shape[:2]
    img = px.transpose(0, 2, 1, 3, 4).reshape(by * 4, bx * 4, px.shape[-1])
    return img[:h, :w]


def _color_blocks(cb, dxt1_alpha):
    """cb: (N, 8) uint8 colour blocks -> (N, 16, 4) uint8 RGBA."""
    c0 = cb[:, 0].astype(np.uint32) | (cb[:, 1].astype(np.uint32) << 8)
    c1 = cb[:, 2].astype(np.uint32) | (cb[:, 3].astype(np.uint32) << 8)

    def expand(c):
        r = (c >> 11) & 31
        g = (c >> 5) & 63
        b = c & 31
        return np.stack([(r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2)], -1).astype(np.int32)

    p0 = expand(c0)
    p1 = expand(c1)
    n = cb.shape[0]
    pal = np.empty((n, 4, 4), np.int32)
    pal[:, 0, :3] = p0
    pal[:, 1, :3] = p1
    pal[:, :, 3] = 255
    four = (c0 > c1) | (not dxt1_alpha)
    pal[:, 2, :3] = np.where(four[:, None], (2 * p0 + p1) // 3, (p0 + p1) // 2)
    pal[:, 3, :3] = np.where(four[:, None], (p0 + 2 * p1) // 3, 0)
    if dxt1_alpha:
        pal[:, 3, 3] = np.where(four, 255, 0)
    bits = cb[:, 4].astype(np.uint32) | (cb[:, 5].astype(np.uint32) << 8) | \
        (cb[:, 6].astype(np.uint32) << 16) | (cb[:, 7].astype(np.uint32) << 24)
    idx = (bits[:, None] >> (2 * np.arange(16, dtype=np.uint32))) & 3
    return np.take_along_axis(pal, idx[:, :, None].astype(np.int64), 1).astype(np.uint8)


def _blocks(raw, w, h, bsize):
    bx = max(1, (w + 3) // 4)
    by = max(1, (h + 3) // 4)
    need = bx * by * bsize
    buf = np.frombuffer(raw, np.uint8)
    if buf.size < need:
        buf = np.concatenate([buf, np.zeros(need - buf.size, np.uint8)])
    return buf[:need].reshape(bx * by, bsize), bx, by


def decode_dxt1(raw, w, h):
    b, bx, by = _blocks(raw, w, h, 8)
    px = _color_blocks(b, True).reshape(by, bx, 4, 4, 4)
    return _unblock(px, w, h)


def decode_dxt3(raw, w, h):
    b, bx, by = _blocks(raw, w, h, 16)
    px = _color_blocks(b[:, 8:], False)
    a = b[:, :8]
    alpha = np.empty((b.shape[0], 16), np.uint8)
    alpha[:, 0::2] = (a & 15) * 17
    alpha[:, 1::2] = (a >> 4) * 17
    px[:, :, 3] = alpha
    return _unblock(px.reshape(by, bx, 4, 4, 4), w, h)


def decode_dxt5(raw, w, h):
    b, bx, by = _blocks(raw, w, h, 16)
    px = _color_blocks(b[:, 8:], False)
    a0 = b[:, 0].astype(np.int32)
    a1 = b[:, 1].astype(np.int32)
    k = np.arange(8, dtype=np.int32)
    eight = (a0 > a1)[:, None]
    interp8 = ((7 - k[1:7]) * a0[:, None] + k[1:7] * a1[:, None]) // 7  # k=1..6 -> codes 2..7
    interp6 = ((5 - k[1:5]) * a0[:, None] + k[1:5] * a1[:, None]) // 5  # codes 2..5
    pal = np.empty((b.shape[0], 8), np.int32)
    pal[:, 0] = a0
    pal[:, 1] = a1
    pal[:, 2:8] = np.where(eight, interp8,
                           np.concatenate([interp6, np.zeros_like(a0)[:, None],
                                           np.full_like(a0, 255)[:, None]], 1))
    bits = np.zeros(b.shape[0], np.uint64)
    for i in range(6):
        bits |= b[:, 2 + i].astype(np.uint64) << np.uint64(8 * i)
    idx = (bits[:, None] >> (3 * np.arange(16, dtype=np.uint64))) & np.uint64(7)
    px[:, :, 3] = np.take_along_axis(pal, idx.astype(np.int64), 1).astype(np.uint8)
    return _unblock(px.reshape(by, bx, 4, 4, 4), w, h)
