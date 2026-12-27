"""The engine's window and OpenGL context.

pygame-ce provides the window, input and audio; all drawing goes through an
OpenGL 4.3 core context driven by moderngl. The window renders at its real
pixel size (no 1280x720 canvas scaled up), so text and edges stay sharp on
high-resolution screens.

``Window(headless=True)`` makes an offscreen context instead (EGL), used by
tests and tools to render and read back frames without a display.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

GL_VERSION = (4, 3)


class Window:
    """A desktop window with an OpenGL 4.3 core context, or an offscreen one."""

    def __init__(self, size=(1600, 900), title: str = "Arcadium", *, vsync: bool = True,
                 fullscreen: bool = False, resizable: bool = True, headless: bool = False):
        import moderngl

        self.headless = headless
        self.title = title
        if headless:
            self.ctx = _standalone_context(moderngl)
            self._size = tuple(size)
            self._offscreen = self.ctx.framebuffer(color_attachments=[self.ctx.texture(self._size, 4)])
        else:
            # Ask Windows for real pixels on high-DPI screens instead of a blurry scaled window.
            os.environ.setdefault("SDL_WINDOWS_DPI_AWARENESS", "permonitorv2")
            import pygame

            _prefer_nvidia()
            pygame.display.init()
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MAJOR_VERSION, GL_VERSION[0])
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_MINOR_VERSION, GL_VERSION[1])
            pygame.display.gl_set_attribute(pygame.GL_CONTEXT_PROFILE_MASK, pygame.GL_CONTEXT_PROFILE_CORE)
            pygame.display.gl_set_attribute(pygame.GL_DOUBLEBUFFER, 1)
            flags = pygame.OPENGL | pygame.DOUBLEBUF
            if resizable:
                flags |= pygame.RESIZABLE
            if fullscreen:
                flags |= pygame.FULLSCREEN
                size = (0, 0)
            pygame.display.set_caption(title)
            try:
                pygame.display.set_mode(size, flags, vsync=1 if vsync else 0)
            except pygame.error:
                pygame.display.set_mode(size, flags)
            self.ctx = moderngl.create_context(require=GL_VERSION[0] * 100 + GL_VERSION[1] * 10)
            self._offscreen = None
            self._size = tuple(pygame.display.get_window_size())
        self.info = dict(self.ctx.info)

    @property
    def size(self) -> tuple[int, int]:
        """Framebuffer size in pixels."""
        if self.headless:
            return self._size
        import pygame

        return tuple(pygame.display.get_window_size())

    @property
    def screen(self):
        """The framebuffer the final image goes to."""
        return self._offscreen if self.headless else self.ctx.screen

    def present(self) -> None:
        if not self.headless:
            import pygame

            pygame.display.flip()

    def read(self) -> bytes:
        """The last frame as RGB rows, top row first (tests and screenshots)."""
        w, h = self.size
        data = self.screen.read(viewport=(0, 0, w, h), components=3)
        row = w * 3
        return b"".join(data[(h - 1 - y) * row:(h - y) * row] for y in range(h))

    def toggle_fullscreen(self) -> None:
        if not self.headless:
            import pygame

            pygame.display.toggle_fullscreen()


def _prefer_nvidia(drm: Path = Path("/sys/class/drm"), driver: Path = Path("/proc/driver/nvidia/version")) -> None:
    """On a Linux laptop with two graphics chips, open the window on the NVIDIA card (what ``prime-run`` does).

    Without this the picture is drawn by the chip built into the processor, several times slower. A choice made
    in the environment is left alone: ``__NV_PRIME_RENDER_OFFLOAD=0`` keeps the built-in chip.
    """
    if not sys.platform.startswith("linux") or "__NV_PRIME_RENDER_OFFLOAD" in os.environ or not driver.exists():
        return
    if "__GLX_VENDOR_LIBRARY_NAME" in os.environ:
        return
    if len({v.read_text().strip() for v in drm.glob("card*/device/vendor")}) > 1:
        os.environ["__NV_PRIME_RENDER_OFFLOAD"] = "1"
        os.environ["__GLX_VENDOR_LIBRARY_NAME"] = "nvidia"


def _standalone_context(moderngl):
    require = GL_VERSION[0] * 100 + GL_VERSION[1] * 10
    try:
        return moderngl.create_standalone_context(require=require, backend="egl")
    except Exception:  # noqa: BLE001 - no EGL: let moderngl pick the platform's default
        return moderngl.create_standalone_context(require=require)
