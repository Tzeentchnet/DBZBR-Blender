"""Parse every SPA clip of every character and check it against the skeleton."""
import os, sys, time, collections
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from io_import_dbzbr import gamefs, assets
from io_import_dbzbr.formats.anim import decode_quats
fs = gamefs.GameFS(sys.argv[1])
st = collections.Counter(); missing = collections.Counter(); t0 = time.time()
for ch in assets.characters(fs):
    rel = ch.models[min(ch.models)]
    bones = set()
    for m in assets.load_models(fs, rel):
        bones |= {b.name for b in m.bones}
    for pack in assets.character_animation_packs(fs, ch):
        for name, spa in assets.iter_spa(fs.read(pack), pack):
            st["clips"] += 1
            if spa.is_dummy: st["dummy"] += 1; continue
            for tr in spa.tracks:
                st["tracks"] += 1; st["rot_keys"] += len(tr.r_values)
                if len(tr.r_values):
                    q = tr.r_values
                    assert np.isfinite(q).all()
                    st["unit_err>1e-3"] += int((np.abs(np.linalg.norm(q, axis=1) - 1) > 1e-3).sum())
                    # the dropped (reconstructed) component must be the largest in magnitude
                    _q, idx = decode_quats(tr.raw_rot, return_index=True)
                    big = np.abs(q[np.arange(len(q)), idx])
                    st["dropped_not_largest"] += int((np.abs(q).max(1) - big > 1e-4).sum())
                if len(tr.t_times) > 1: st["translated_tracks"] += 1
                if tr.bone not in bones: missing[(ch.key, tr.bone)] += 1
    print("%-14s clips so far %d" % (ch.key, st["clips"]))
print(dict(st), "%.0fs" % (time.time() - t0))
print("tracks whose bone is absent from costume-1 skeleton:", len(missing), list(missing.items())[:15])
