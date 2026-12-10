"""Assets: one place to find, load and cache textures, skies and models.

Names are relative paths such as ``"textures/asphalt_albedo.png"``. They are
looked up in the packaged ``arcadium/assets`` folder first, then in the user's
own asset folder (``ARCADIUM_ASSETS`` or ``~/.arcadium/assets``), so larger
downloads can live outside the package. Names may not leave those folders.

Everything loaded is cached, so asking twice returns the same GPU object.
Every third-party file must be listed in ``assets/CREDITS.md`` with its source
and licence (CC0 or our own work only).
"""

from __future__ import annotations

import os
from pathlib import Path

PACKAGE_ROOT = Path(__file__).resolve().parent.parent / "assets"


def user_root() -> Path:
    env = os.environ.get("ARCADIUM_ASSETS")
    return Path(env).expanduser() if env else Path.home() / ".arcadium" / "assets"


class Assets:
    """Finds asset files and keeps what was loaded from them."""

    def __init__(self, ctx, roots=None):
        self.ctx = ctx
        self.roots = [Path(r).resolve() for r in (roots if roots is not None else (PACKAGE_ROOT, user_root()))]
        self._cache: dict[tuple, object] = {}

    def path(self, name: str) -> Path:
        """The file for ``name``; raises FileNotFoundError, or ValueError for names that leave the asset folders."""
        rel = Path(str(name).replace("\\", "/"))
        if rel.is_absolute() or ".." in rel.parts or (rel.parts and ":" in rel.parts[0]):
            raise ValueError(f"asset names must stay inside the asset folders: {name!r}")
        for root in self.roots:
            p = (root / rel).resolve()
            if root in p.parents and p.is_file():
                return p
        raise FileNotFoundError(f"asset not found: {name}")

    def exists(self, name: str) -> bool:
        try:
            self.path(name)
        except (FileNotFoundError, ValueError):
            return False
        return True

    def texture(self, name: str, *, srgb: bool = True, repeat: bool = True, **kw):
        """An image file as a texture (``srgb=False`` for normal, roughness and other data maps)."""
        key = ("texture", name, srgb, repeat, tuple(sorted(kw.items())))
        tex = self._cache.get(key)
        if tex is None:
            from . import textures

            tex = self._cache[key] = textures.load(self.ctx, self.path(name), srgb=srgb, repeat=repeat, **kw)
        return tex

    def environment(self, name: str, **kw):
        """An HDR panorama as an image-based lighting environment."""
        key = ("environment", name, tuple(sorted(kw.items())))
        env = self._cache.get(key)
        if env is None:
            from .environment import Environment

            env = self._cache[key] = Environment.from_hdr(self.ctx, self.path(name), **kw)
        return env

    def model(self, name: str):
        """A glTF model, uploaded and ready for ``Renderer3D.draw_model``."""
        key = ("model", name)
        model = self._cache.get(key)
        if model is None:
            from . import gltf

            model = self._cache[key] = gltf.load(self.path(name)).upload(self.ctx)
        return model

    def release(self) -> None:
        for obj in self._cache.values():
            obj.release()
        self._cache.clear()
