"""Survey VBUF vertex declarations (usage/format/name) across the game."""
import os, sys, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from io_import_dbzbr import gamefs
from io_import_dbzbr.formats import stpk
from io_import_dbzbr.formats.sprp import SPRP
fs = gamefs.GameFS(sys.argv[1]); flt = sys.argv[2:] or [""]
c = collections.Counter(); loc = collections.Counter(); ex = {}
for rel in fs.list():
    if not rel.endswith("ioram.pak.scz") or not any(f in rel for f in flt): continue
    d = fs.read(rel)
    if not stpk.is_stpk(d): continue
    for p, e in stpk.walk(d):
        if not e.name.endswith(".spr"): continue
        spr = SPRP(e.data)
        for r in spr.get("VBUF"):
            if r.size < 40:
                loc[("short", r.size, rel)] += 1; continue
            h = struct.unpack_from(">IIIIIIHHHHII", r.data, 0)
            loc[(h[0], h[6], h[7])] += 1
            for k in range(h[8]):
                u, no, us, ix, fm, st, of = struct.unpack_from(">IIHHHHI", spr.buf, spr.data_off + h[10] + 20 * k)
                key = (us, fm, spr.string(no) if no else "")
                c[key] += 1; ex.setdefault(key, rel + ":" + r.name)
print("location/flags", loc)
for k, v in sorted(c.items()): print(v, k, ex[k])
