"""SPRP resource container (``*.spr``).

An SPR file is a typed resource table. Big-endian. Layout::

    0x00 char[4] "SPRP"; u16 1; u16 1
    0x08 u32 type_count; u32 0
    0x10 u32 name_off; u32 type_info_size; u32 string_table_size; u32 data_info_size
    0x20 u32 data_block_size; u32 ioram_name_off; u32 ioram_size; u32 vram_name_off
    0x30 u32 vram_size; u32[3] 0
    0x40 type_info[type_count]  (12 bytes: char[4] tag, u32 0, u32 count)
         string table          (NUL separated, offsets are relative to its start)
         data_info             (32 bytes per resource:
                                char[4] tag, u32 index, u32 name_off,
                                u32 offset, u32 size, u32 child_count,
                                u32 child_offset, u32 0)
         data block            (all offsets above are relative to its start)

Every resource may own children described by 20-byte records at
``child_offset`` (``name_off, offset, size, child_count, child_offset``),
recursively.  The binary payload of a resource lives in the companion
``.ioram`` (vertex/index data) and ``.vram`` (texture data) blobs.
"""

import struct

__all__ = ["SPRP", "Resource"]


class Resource:
    __slots__ = ("tag", "name", "offset", "size", "children", "spr")

    def __init__(self, spr, tag, name, offset, size):
        self.spr = spr
        self.tag = tag
        self.name = name
        self.offset = offset  # absolute offset into spr.buf
        self.size = size
        self.children = []

    @property
    def data(self):
        return self.spr.buf[self.offset:self.offset + self.size]

    def child(self, name):
        for c in self.children:
            if c.name == name:
                return c
        return None

    def walk(self, depth=0):
        yield depth, self
        for c in self.children:
            yield from c.walk(depth + 1)

    def __repr__(self):
        return "<%s %r @0x%X size=%d children=%d>" % (
            self.tag, self.name, self.offset, self.size, len(self.children))


class SPRP:
    def __init__(self, data):
        data = bytes(data)
        if data[:4] != b"SPRP":
            raise ValueError("not an SPRP file")
        self.buf = data
        (type_count,) = struct.unpack_from(">I", data, 8)
        (name_off, type_info_size, st_size, data_info_size,
         self.data_block_size, ioram_name_off, self.ioram_size, vram_name_off,
         self.vram_size) = struct.unpack_from(">9I", data, 0x10)
        self.st_off = 0x40 + type_info_size
        self.info_off = self.st_off + st_size
        self.data_off = self.info_off + data_info_size

        self.name = self.string(name_off)
        self.ioram_name = self.string(ioram_name_off) if ioram_name_off else ""
        self.vram_name = self.string(vram_name_off) if vram_name_off else ""

        self.types = {}  # tag -> [Resource]
        info = self.info_off
        for t in range(type_count):
            tag, _, count = struct.unpack_from(">4sII", data, 0x40 + 12 * t)
            tag = tag.decode("latin-1")
            lst = self.types.setdefault(tag, [])
            for i in range(count):
                (rtag, _idx, n_off, off, size, ccount, coff, _u) = struct.unpack_from(
                    ">4s7I", data, info)
                info += 32
                res = Resource(self, tag, self.string(n_off), self.data_off + off, size)
                self._read_children(res, ccount, coff, 0)
                lst.append(res)

    def string(self, off):
        p = self.st_off + off
        end = self.buf.index(b"\0", p)
        return self.buf[p:end].decode("latin-1")

    def _read_children(self, parent, count, coff, depth):
        if depth > 32:
            return
        base = self.data_off + coff
        for i in range(count):
            n_off, off, size, ccount, ccoff = struct.unpack_from(">5I", self.buf, base + 20 * i)
            child = Resource(self, parent.tag, self.string(n_off), self.data_off + off, size)
            parent.children.append(child)
            if ccount:
                self._read_children(child, ccount, ccoff, depth + 1)

    def get(self, tag):
        return self.types.get(tag, [])

    def u32(self, off):
        return struct.unpack_from(">I", self.buf, off)[0]

    def dump(self):
        lines = ["SPRP %r ioram=%r(%d) vram=%r(%d)" % (
            self.name, self.ioram_name, self.ioram_size, self.vram_name, self.vram_size)]
        for tag, lst in self.types.items():
            lines.append("[%s] x%d" % (tag, len(lst)))
            for r in lst:
                for d, n in r.walk():
                    lines.append("  " * (d + 1) + repr(n))
        return "\n".join(lines)
