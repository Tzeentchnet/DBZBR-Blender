"""STPK archive (``*.pak`` after decompression).

Big-endian.  Header (16 bytes)::

    char[4] "STPK"
    u32     version (1)
    u32     entry_count
    u32     header_size (16)

followed by ``entry_count`` 48-byte entries::

    u32 offset      # relative to the start of this STPK
    u32 size
    u32 pad[2]
    char name[32]

Entries may themselves be STPK archives (e.g. the ``*.pak`` entries inside a
``battle`` pack), so :func:`walk` recurses.
"""

import struct

__all__ = ["STPK", "STPKEntry", "is_stpk", "walk"]


def is_stpk(data, off=0):
    return bytes(data[off:off + 4]) == b"STPK"


class STPKEntry:
    __slots__ = ("name", "offset", "size", "_buf")

    def __init__(self, name, offset, size, buf):
        self.name = name
        self.offset = offset
        self.size = size
        self._buf = buf

    @property
    def data(self):
        return self._buf[self.offset:self.offset + self.size]

    @property
    def is_stpk(self):
        # zero-sized entries may point at the following entry's data
        return self.size >= 16 and is_stpk(self._buf, self.offset)

    def open(self):
        return STPK(self.data)

    def __repr__(self):
        return "STPKEntry(%r, 0x%X, %d)" % (self.name, self.offset, self.size)


class STPK:
    def __init__(self, data):
        if not is_stpk(data):
            raise ValueError("not an STPK archive")
        self.buf = memoryview(data)
        _, self.version, count, _ = struct.unpack_from(">4sIII", data, 0)
        self.entries = []
        for i in range(count):
            off, size = struct.unpack_from(">II", data, 16 + i * 48)
            raw = bytes(data[16 + i * 48 + 16:16 + i * 48 + 48])
            name = raw.split(b"\0", 1)[0].decode("latin-1")
            self.entries.append(STPKEntry(name, off, size, self.buf))

    def __iter__(self):
        return iter(self.entries)

    def __len__(self):
        return len(self.entries)

    def find(self, name):
        for e in self.entries:
            if e.name == name:
                return e
        return None


def walk(data, prefix=""):
    """Yield ``(path, entry)`` for every leaf entry, descending nested STPKs."""
    for e in STPK(data):
        path = prefix + e.name
        if e.is_stpk:
            yield from walk(e.data, path + "/")
        else:
            yield path, e
