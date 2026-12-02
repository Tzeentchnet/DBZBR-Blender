"""Merged view of the game's patch folders.

``USRDIR`` contains the base install in ``00.99`` and one folder per patch
(``01.01`` ... ``26.01``).  Each patch only holds the files it replaces, so a
relative path resolves to the copy in the highest-numbered folder that has
it.  Paths are always relative, forward-slashed and lower-case-insensitive.
"""

import os
import re

from .formats import scz

_PATCH_RE = re.compile(r"^\d+\.\d+$")


def find_usrdir(path):
    """Accept USRDIR itself, a patch folder inside it, or a game root."""
    path = os.path.abspath(path)
    candidates = [path, os.path.dirname(path),
                  os.path.join(path, "dev_hdd0", "game", "SCEEXE000", "USRDIR"),
                  os.path.join(path, "USRDIR")]
    for c in candidates:
        if os.path.isdir(c) and any(_PATCH_RE.match(n) for n in os.listdir(c)):
            return c
    return None


class GameFS:
    def __init__(self, usrdir):
        root = find_usrdir(usrdir)
        if root is None:
            raise FileNotFoundError("No patch folders (00.99, 01.01, ...) found under %r" % usrdir)
        self.root = root
        self.patches = sorted((n for n in os.listdir(root) if _PATCH_RE.match(n)),
                              key=lambda n: tuple(int(x) for x in n.split(".")))
        self._index = {}
        for patch in self.patches:  # later patches overwrite earlier entries
            base = os.path.join(root, patch)
            for dirpath, _dirs, files in os.walk(base):
                for f in files:
                    full = os.path.join(dirpath, f)
                    rel = os.path.relpath(full, base).replace(os.sep, "/")
                    self._index[rel.lower()] = (rel, full, patch)

    def list(self, folder=""):
        folder = folder.lower().strip("/")
        out = []
        for key, (rel, _full, _p) in self._index.items():
            if not folder or key.startswith(folder + "/"):
                out.append(rel)
        return sorted(out)

    def exists(self, rel):
        return rel.lower() in self._index

    def path(self, rel):
        return self._index[rel.lower()][1]

    def patch_of(self, rel):
        return self._index[rel.lower()][2]

    def read_raw(self, rel):
        with open(self.path(rel), "rb") as f:
            return f.read()

    def read(self, rel):
        """Read and decompress (if needed) a file."""
        return scz.decompress(self.read_raw(rel))
