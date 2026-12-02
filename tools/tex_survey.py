"""Survey TX2D headers across the game and infer bits/pixel from sizes."""
import os, sys, struct, collections
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from io_import_dbzbr import gamefs
from io_import_dbzbr.formats import stpk
from io_import_dbzbr.formats.sprp import SPRP
fs = gamefs.GameFS(sys.argv[1]); flt = sys.argv[2:] or [""]
def chain(w, h, mips, bpp, block):
    t = 0
    for m in range(mips):
        ww, hh = max(1, w >> m), max(1, h >> m)
        if block: ww, hh = max(4, (ww + 3) // 4 * 4), max(4, (hh + 3) // 4 * 4)
        t += ww * hh * bpp // 8
    return t
stats = collections.defaultdict(collections.Counter); examples = {}
for rel in fs.list():
    if not rel.endswith("ioram.pak.scz") or not any(f in rel for f in flt): continue
    try: d = fs.read(rel)
    except Exception as e: continue
    if not stpk.is_stpk(d): continue
    for p, e in stpk.walk(d):
        if not e.name.endswith(".spr"): continue
        try: spr = SPRP(e.data)
        except Exception: continue
        for t in spr.get("TX2D"):
            u0, voff, u8, vsz, w, h, dep, mips, u18, u1c, fmt = struct.unpack_from(">IIIIHHHHIII", spr.buf, t.offset)
            guess = [n for n, bpp, blk in (("DXT1",4,1),("DXT5",8,1),("RGBA8",32,0),("RGB565/16",16,0),("L8/A8",8,0)) if chain(w,h,mips,bpp,blk) == vsz]
            key = "%08X/%08X" % (fmt, u1c)
            stats[key][tuple(guess)] += 1
            examples.setdefault(key, (rel, t.name, w, h, mips, vsz))
for k, v in sorted(stats.items()):
    print(k, dict(v), examples[k])
