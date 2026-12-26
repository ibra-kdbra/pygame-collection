"""Pictures that take long to paint are painted once and kept on disk.

``@kept`` goes on a painter: a function whose arrays depend on nothing but its arguments. The next time, in this run or
a later one, they are read back in milliseconds. A change to the painter's module, or to the engine's own painting,
makes a new picture. Where nothing can be written, it simply paints.
"""
from __future__ import annotations

import functools
import hashlib
import os
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np


def folder() -> Path:
    """Where they are kept: the system's place for what can be made again."""
    if os.environ.get("ARCADIUM_CACHE"):
        return Path(os.environ["ARCADIUM_CACHE"])
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA")
    elif sys.platform == "darwin":
        base = "~/Library/Caches"
    else:
        base = os.environ.get("XDG_CACHE_HOME") or "~/.cache"
    return Path(base or tempfile.gettempdir()).expanduser() / "arcadium" / "pictures"


@functools.lru_cache(maxsize=64)
def _source(module: str) -> bytes:
    h = hashlib.sha256()
    here = Path(__file__).parent
    for path in (Path(sys.modules[module].__file__), here / "painting.py", here / "procedural.py", here / "textures.py"):
        h.update(path.read_bytes())
    return h.digest()


def kept(paint):
    """The painter, with what it paints kept on disk."""

    @functools.wraps(paint)
    def painter(*args, **kw):
        name = f"{paint.__module__.rsplit('.', 2)[-2]}-{paint.__name__}"
        key = hashlib.sha256(_source(paint.__module__) + repr((args, sorted(kw.items()))).encode()).hexdigest()[:20]
        path = folder() / f"{name}-{key}.npz"
        try:
            with np.load(path, allow_pickle=False) as f:
                got = tuple(f[k] for k in f.files)
            return got if len(got) > 1 else got[0]
        except (OSError, ValueError, EOFError, zipfile.BadZipFile):     # not there yet, or damaged: paint it
            made = paint(*args, **kw)
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            fd, part = tempfile.mkstemp(dir=path.parent, suffix=".part")
            with os.fdopen(fd, "wb") as f:
                np.savez(f, *(made if isinstance(made, tuple) else (made,)))
            os.replace(part, path)
        except OSError:
            pass
        return made

    return painter
