"""Survey the game data: decompress every .scz in the merged patch view and
catalogue STPK entry extensions / magic tags.  Run with Blender's Python:

    "<blender>/5.2/python/bin/python.exe" tools/survey.py <USRDIR> [filter]
"""
import os, sys, time, collections, struct
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from io_import_dbzbr.formats import scz, stpk
from io_import_dbzbr import gamefs

root = sys.argv[1]
flt = sys.argv[2] if len(sys.argv) > 2 else ""
fs = gamefs.GameFS(root)
files = [p for p in fs.list() if p.endswith(".scz") and flt in p]
print(len(files), "files")
exts = collections.Counter(); tags = collections.Counter(); chunks = collections.Counter()
errors = []
t0 = time.time(); total = 0
for rel in files:
    raw = fs.read_raw(rel)
    # chunk kinds
    off = 16 if raw[:4] == b"STPZ" else 0
    if raw[off:off+4] == b"0DCS":
        p = off + 16; end = off + struct.unpack_from("<I", raw, off + 8)[0]
        while p < end:
            m, _, n, _ = struct.unpack_from("<4sIII", raw, p); chunks[m] += 1; p += n
    try:
        data = scz.decompress(raw)
    except Exception as e:
        errors.append((rel, repr(e))); continue
    total += len(data)
    if stpk.is_stpk(data):
        for path, e in stpk.walk(data):
            ext = os.path.splitext(e.name)[1] or "<none>"
            exts[ext] += 1
            tags[(ext, bytes(e.data[:4]))] += 1
    else:
        tags[(os.path.splitext(rel[:-4])[1], data[:4])] += 1
print("time %.1fs, %.1f MB out" % (time.time() - t0, total / 1e6))
print("chunks", dict(chunks))
print("errors", len(errors)); [print(" ", e) for e in errors[:20]]
for k, v in sorted(tags.items(), key=lambda x: -x[1]): print(v, k)
