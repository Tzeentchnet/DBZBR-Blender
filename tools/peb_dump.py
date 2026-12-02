"""Dump the tagged tree of a .peb particle-emitter file (exploration aid).

python tools/peb_dump.py file.peb [max_depth]

Layout (big-endian), as far as understood:
    u32 0; u32 size_of_rest
    LIST := "LIST", u32 size (bytes after this field), u32 kind, body
    body := sequence of LISTs and/or records
    record := u32 id, u32 size, payload[size]   (payload may itself hold LISTs)
"""
import struct
import sys


def is_list(d, o):
    return d[o:o + 4] == b"LIST"


def fmt_payload(p):
    if len(p) == 4:
        u = struct.unpack(">I", p)[0]
        f = struct.unpack(">f", p)[0]
        return "u32=%d f32=%g" % (u, f) if 1e-6 < abs(f) < 1e7 else "u32=%d" % u
    if p and p.rstrip(b"\0") and all(32 <= c < 127 for c in p.rstrip(b"\0")):
        return "str=%r" % p.rstrip(b"\0").decode()
    if len(p) % 4 == 0 and 4 < len(p) <= 64:
        fl = struct.unpack(">%df" % (len(p) // 4), p)
        return "f32[%d]=%s" % (len(fl), ", ".join("%g" % x for x in fl))
    return "%d bytes" % len(p)


def walk(d, o, end, depth, maxd, out):
    while o + 8 <= end:
        if is_list(d, o):
            size, kind = struct.unpack_from(">II", d, o + 4)
            out.append("  " * depth + "LIST kind=%d size=%d" % (kind, size))
            if depth < maxd:
                walk(d, o + 12, o + 8 + size, depth + 1, maxd, out)
            o += 8 + size
        else:
            rid, size = struct.unpack_from(">II", d, o)
            if size > end - o - 8:
                out.append("  " * depth + "?? 0x%X" % o)
                return
            p = d[o + 8:o + 8 + size]
            if size >= 12 and is_list(p, 0):
                out.append("  " * depth + "#%d (%d bytes):" % (rid, size))
                if depth < maxd:
                    walk(d, o + 8, o + 8 + size, depth + 1, maxd, out)
            else:
                out.append("  " * depth + "#%d %s" % (rid, fmt_payload(p)))
            o += 8 + size


if __name__ == "__main__":
    data = open(sys.argv[1], "rb").read()
    maxd = int(sys.argv[2]) if len(sys.argv) > 2 else 99
    lines = []
    walk(data, 8, len(data), 0, maxd, lines)
    print("\n".join(lines))
