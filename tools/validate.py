"""Parse every model / map / animation with the addon's readers (no bpy)."""
import os, sys, time, traceback, collections
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from io_import_dbzbr import gamefs, assets
from io_import_dbzbr.formats import anim
fs = gamefs.GameFS(sys.argv[1]); flt = sys.argv[2:] or ["model1_"]
stats = collections.Counter(); t0 = time.time()
for rel in fs.list():
    if not rel.endswith("_ioram.pak.scz") or not any(f in rel for f in flt): continue
    try:
        for m in assets.load_models(fs, rel):
            nv = nt = 0
            for pn in m.part_names:
                p = m.part(pn)
                nv += p.vertex_count; nt += len(p.triangles)
                assert np.isfinite(p.positions).all(), pn
                if p.joints is not None and m.bones: assert p.joints.max() < len(m.bones), (pn, p.joints.max())
                for _, uv in p.uvs: stats["uv_out_of_0_1"] += int((uv < -4).any() or (uv > 5).any())
            for t in m.textures:
                t.decode(m.vram)
            stats["models"] += 1; stats["verts"] += nv; stats["tris"] += nt
            print("%-48s %-28s parts=%4d bones=%3d tex=%3d v=%7d t=%7d nodes=%d" % (rel, m.name, len(m.part_names), len(m.bones), len(m.textures), nv, nt, len(m.nodes)))
    except Exception:
        stats["errors"] += 1; print("ERROR", rel); traceback.print_exc()
print(dict(stats), "%.1fs" % (time.time() - t0))
