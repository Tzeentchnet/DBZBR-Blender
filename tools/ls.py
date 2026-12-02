"""List the STPK tree of game files: python tools/ls.py <USRDIR> <relpath>..."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
from io_import_dbzbr import gamefs
from io_import_dbzbr.formats import stpk
fs = gamefs.GameFS(sys.argv[1])
for rel in sys.argv[2:]:
    d = fs.read(rel)
    print("==", rel, fs.patch_of(rel), len(d))
    if stpk.is_stpk(d):
        for p, e in stpk.walk(d):
            print("  %-60s %9d  %r" % (p, e.size, bytes(e.data[:8])))
    else:
        print("  raw", d[:32])
