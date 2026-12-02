"""Animation containers: PAR archives and SPA clips.

PAR (``mList.par``, ``se.par`` ...), big-endian::

    char[4] "PAR\\x02"; u32 2; u32 count; u32 flags (0x03000000)
    u32 offset[count]                    (16-byte aligned table)
    char name[count][32]
    u32 unknown[count]                   (16-byte aligned, always 0)
    u32 size[count]                      (16-byte aligned)
    data, each entry 0x80-aligned; empty slots have size 0

SPA clip (all offsets relative to the clip start), big-endian::

    0x00 u32 0
    0x04 u32 string_table_offset
    0x08 u32 5 (version)
    0x0C f32 frame_count
    0x10 u32 track_count
    0x14 u32 track_table_offset (0x30)
    0x18 u32[6] (0, data_start, 0, data_start, 0, 0)

    track (48 bytes):
    0x00 u32 bone_name_offset
    0x04 u32 2
    0x08 u32 translation_key_count
    0x0C u32 rotation_key_count
    0x10 u32 scale_key_count
    0x14 u32 translation_times_offset   f32[count]
    0x18 u32 rotation_times_offset      f32[count]
    0x1C u32 scale_times_offset         f32[count]
    0x20 u32 translation_values_offset  f32x4[count]  (x, y, z, 1)
    0x24 u32 rotation_values_offset     u64[count]    smallest-three quaternion
    0x28 u32 scale_values_offset        f32x4[count]
    0x2C u32 0

Rotation keys are "smallest three" quaternions packed in 64 bits: the top 4
bits hold the index (x=0,y=1,z=2,w=3) of the dropped largest component, the
low 60 bits three 20-bit fields ``f`` with value ``(f - 0x7FFFF) / 0x7FFFF /
sqrt(2)``.  The most significant field maps to the highest remaining index.

Keys are local to the joint frame: final local matrix (row vectors) is
``R(key) * rest_local`` and translation is ``rest_translation + key``.
"""

import struct

import numpy as np

_SQRT1_2 = 0.7071067811865476


def _align16(x):
    return (x + 15) & ~15


class PAR:
    def __init__(self, data):
        data = bytes(data)
        if data[:4] != b"PAR\x02":
            raise ValueError("not a PAR archive")
        self.buf = data
        (count,) = struct.unpack_from(">I", data, 8)
        offs = struct.unpack_from(">%dI" % count, data, 16)
        names_off = _align16(16 + 4 * count)
        unk_off = _align16(names_off + 32 * count)
        sizes_off = _align16(unk_off + 4 * count)
        sizes = struct.unpack_from(">%dI" % count, data, sizes_off)
        self.entries = []
        for i in range(count):
            raw = data[names_off + 32 * i:names_off + 32 * i + 32]
            name = raw.split(b"\0", 1)[0].decode("latin-1")
            self.entries.append((name, offs[i], sizes[i]))

    def __iter__(self):
        for name, off, size in self.entries:
            if size:
                yield name, self.buf[off:off + size]


def decode_quats(raw, return_index=False):
    """u64 big-endian smallest-three keys -> (N, 4) float quaternions (x,y,z,w)."""
    v = np.frombuffer(raw, ">u8").astype(np.uint64)
    n = v.size
    idx = (v >> np.uint64(60)).astype(np.int64) & 3
    mask = np.uint64(0xFFFFF)
    f = np.stack([(v >> np.uint64(40)) & mask, (v >> np.uint64(20)) & mask, v & mask], 1)
    s = (f.astype(np.float64) - 0x7FFFF) / 0x7FFFF * _SQRT1_2
    big = np.sqrt(np.clip(1.0 - (s * s).sum(1), 0.0, 1.0))
    q = np.zeros((n, 4))
    # remaining indices in ascending order for each dropped index
    others = np.array([[1, 2, 3], [0, 2, 3], [0, 1, 3], [0, 1, 2]])[idx]
    rows = np.arange(n)
    q[rows, others[:, 2]] = s[:, 0]
    q[rows, others[:, 1]] = s[:, 1]
    q[rows, others[:, 0]] = s[:, 2]
    q[rows, idx] = big
    return (q, idx) if return_index else q


class Track:
    __slots__ = ("bone", "t_times", "t_values", "r_times", "r_values", "s_times", "s_values",
                 "raw_rot")


class SPA:
    def __init__(self, data, name=""):
        d = bytes(data)
        self.name = name
        (_z, self.string_off, self.version, self.frame_count, count,
         table) = struct.unpack_from(">IIIfII", d, 0)
        self.tracks = []
        for i in range(count):
            e = struct.unpack_from(">12I", d, table + 48 * i)
            tr = Track()
            tr.bone = d[e[0]:d.index(b"\0", e[0])].decode("latin-1")
            nt, nr, ns = e[2], e[3], e[4]

            def times(off, n):
                return np.frombuffer(d, ">f4", count=n, offset=off).astype(np.float64) if n else np.zeros(0)

            tr.t_times = times(e[5], nt)
            tr.r_times = times(e[6], nr)
            tr.s_times = times(e[7], ns)
            tr.t_values = (np.frombuffer(d, ">f4", count=4 * nt, offset=e[8]).reshape(nt, 4)[:, :3]
                           .astype(np.float64) if nt else np.zeros((0, 3)))
            tr.raw_rot = d[e[9]:e[9] + 8 * nr]
            tr.r_values = decode_quats(tr.raw_rot) if nr else np.zeros((0, 4))
            tr.s_values = (np.frombuffer(d, ">f4", count=4 * ns, offset=e[10]).reshape(ns, 4)[:, :3]
                           .astype(np.float64) if ns else np.zeros((0, 3)))
            self.tracks.append(tr)

    @property
    def is_dummy(self):
        return self.frame_count <= 0 and all(
            len(t.t_times) <= 1 and len(t.r_times) <= 1 for t in self.tracks)
