"""The engine host: the desktop window where new engine scenes and classic pygame scenes share one stack.

New scenes (``EngineScene``) draw straight to the GPU at the window's real
resolution. Classic scenes still draw onto a 1280x720 pygame surface; the host
uploads it and shows it with a sharp bicubic upscale, letterboxed, with the
game's glow and vignette preset applied by the engine's post chain. Classic
overlays over a new scene are blended on top of it, so screens can be moved
to the engine one at a time while every game keeps working.

Layout for new scenes is in UI pixels: the window is always 1080 UI pixels
tall and as wide as its shape needs (1920 at 16:9, wider on ultrawide).
"""

from __future__ import annotations

import time

import numpy as np

from ..core.scene import Scene
from .canvas import Canvas
from .frame import QUALITIES, Frame
from .window import Window

UI_HEIGHT = 1080.0

LEGACY_VS = """#version 430
uniform vec4 rect;            // x, y, w, h in window pixels, top-left origin
uniform vec2 window;
out vec2 v_uv;
void main() {
    vec2 c = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1));
    v_uv = c;
    vec2 p = rect.xy + c * rect.zw;
    gl_Position = vec4(p / window * 2.0 - 1.0, 0.0, 1.0);
    gl_Position.y = -gl_Position.y;
}
"""

LEGACY_FS = """#version 430
uniform sampler2D tex;        // sRGB texture: samples arrive in linear light
uniform vec2 tex_size;
uniform int display;          // 1: write sRGB for the final image, 0: linear light for the HDR frame
uniform float opacity;
in vec2 v_uv;
out vec4 out_color;

// Catmull-Rom bicubic from nine bilinear taps: much sharper than plain bilinear upscaling.
vec4 bicubic(vec2 uv) {
    vec2 pos = uv * tex_size;
    vec2 tc1 = floor(pos - 0.5) + 0.5;
    vec2 f = pos - tc1;
    vec2 w0 = f * (-0.5 + f * (1.0 - 0.5 * f));
    vec2 w1 = 1.0 + f * f * (-2.5 + 1.5 * f);
    vec2 w2 = f * (0.5 + f * (2.0 - 1.5 * f));
    vec2 w3 = f * f * (-0.5 + 0.5 * f);
    vec2 w12 = w1 + w2;
    vec2 t0 = (tc1 - 1.0) / tex_size;
    vec2 t3 = (tc1 + 2.0) / tex_size;
    vec2 t12 = (tc1 + w2 / w12) / tex_size;
    vec4 r = vec4(0.0);
    r += texture(tex, vec2(t0.x, t0.y)) * w0.x * w0.y;
    r += texture(tex, vec2(t12.x, t0.y)) * w12.x * w0.y;
    r += texture(tex, vec2(t3.x, t0.y)) * w3.x * w0.y;
    r += texture(tex, vec2(t0.x, t12.y)) * w0.x * w12.y;
    r += texture(tex, vec2(t12.x, t12.y)) * w12.x * w12.y;
    r += texture(tex, vec2(t3.x, t12.y)) * w3.x * w12.y;
    r += texture(tex, vec2(t0.x, t3.y)) * w0.x * w3.y;
    r += texture(tex, vec2(t12.x, t3.y)) * w12.x * w3.y;
    r += texture(tex, vec2(t3.x, t3.y)) * w3.x * w3.y;
    return clamp(r, 0.0, 1.0);
}

vec3 to_srgb(vec3 c) {
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

void main() {
    vec4 c = bicubic(v_uv);
    vec3 rgb = display == 1 ? to_srgb(c.rgb) : c.rgb;
    float a = c.a * opacity;
    out_color = vec4(rgb * a, a);
}
"""

GL_SRGB8_ALPHA8 = 0x8C43


def fit(window, frame) -> tuple[float, float, float, float]:
    """Letterboxed rectangle (x, y, w, h) of ``frame`` inside ``window``, top-left origin."""
    ww, wh = max(1, window[0]), max(1, window[1])
    k = min(ww / frame[0], wh / frame[1])
    w, h = round(frame[0] * k), round(frame[1] * k)
    return ((ww - w) // 2, (wh - h) // 2, w, h)


class EngineScene(Scene):
    """A scene drawn by the engine. Implement ``draw_gpu(gfx)`` instead of ``draw(surf)``."""

    native = True

    def draw_gpu(self, gfx: Gfx) -> None:
        pass

    def draw(self, surf) -> None:     # never used by the host; keeps classic code paths safe
        pass


class Gfx:
    """What an engine scene draws with this frame."""

    def __init__(self, host: EngineHost):
        self.host = host
        self.ctx = host.ctx
        self.canvas = host.canvas

    @property
    def size(self) -> tuple[int, int]:
        """Window size in real pixels."""
        return self.host.window_size

    @property
    def screen(self):
        """The final image's framebuffer."""
        return self.host.window.screen

    @property
    def ui_scale(self) -> float:
        return self.size[1] / UI_HEIGHT

    @property
    def ui_size(self) -> tuple[float, float]:
        return (self.size[0] / self.ui_scale, UI_HEIGHT)

    def frame(self, msaa: int = 4) -> Frame:
        """The HDR frame at window size, or for 3D (``msaa`` above 1) at the size the graphics quality allows."""
        return self.host.frame(msaa)

    def begin_ui(self, family: str = ""):
        """Start the canvas on the final image in UI pixels (end it with ``canvas.end()``)."""
        self.canvas.begin(self.screen, self.size, linear=False, scale=self.ui_scale)
        self.canvas.family = family
        return self.canvas

    @property
    def icons(self):
        """The shared interface icon atlas (``shell.kit.Icons``)."""
        return self.host.shared("icons")

    @property
    def blur(self):
        """The shared GPU blur (``engine.blur.Blur``)."""
        return self.host.shared("blur")

    def to_ui(self, x: float, y: float) -> tuple[float, float]:
        return (x / self.ui_scale, y / self.ui_scale)


KEPT_GAMES = 2                      # the one that is played and the one before it


class EngineHost:
    """Owns the engine window and draws the app's scene stack into it each frame."""

    def __init__(self, legacy_size=(1280, 720), *, headless: bool = False, title: str = "Arcadium",
                 size=(1600, 900)):
        import pygame

        self.legacy_size = tuple(legacy_size)
        if headless:
            pygame.display.set_mode(self.legacy_size)       # the dummy driver keeps surface conversions working
        if size is None:
            size = (1280, 720) if headless else _initial_size()
        self.window = Window(size, title=title, headless=headless)
        self.ctx = self.window.ctx
        self.info = self.window.info
        self.headless = headless
        self.canvas = Canvas(self.ctx)
        self.gfx = Gfx(self)
        self.surface = pygame.Surface(self.legacy_size, pygame.SRCALPHA, 32)
        if self.surface.get_pitch() != self.legacy_size[0] * 4:
            raise ValueError("frame rows must be tightly packed")
        rmask, _, bmask, _ = self.surface.get_masks()
        self._bgr = rmask == 0x00FF0000 and bmask == 0x000000FF
        self.legacy_tex = self.ctx.texture(self.legacy_size, 4, internal_format=GL_SRGB8_ALPHA8)
        self.legacy_tex.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
        self.legacy_tex.repeat_x = self.legacy_tex.repeat_y = False
        if self._bgr:
            self.legacy_tex.swizzle = "BGRA"
        self.legacy_prog = self.ctx.program(vertex_shader=LEGACY_VS, fragment_shader=LEGACY_FS)
        self.legacy_vao = self.ctx.vertex_array(self.legacy_prog, [])
        self._frames: dict[int, Frame] = {}
        self.quality = QUALITIES["high"]
        self.post = {}                  # effect preset for classic games (from gfx.gpu.preset_for)
        self.timings = {"upload": 0.0, "gpu": 0.0, "flip": 0.0}
        self._fade_tex = None
        self._fade = 0.0
        self._fade_dur = 0.35
        self.last_legacy_bottom = False
        self.crt = False                # retro scanlines over classic games
        self._shared: dict[str, object] = {}
        self._games: list[str] = []     # the games whose resources may be in there, the one opened last at the end

    def shared(self, name: str, factory=None):
        """Resources made once and shared by every engine scene: the interface's, or ``factory(ctx)``'s. A game calls its own
        "<its id>.<thing>": see ``keep_games``."""
        obj = self._shared.get(name)
        if obj is None:
            if factory is not None:
                obj = factory(self.ctx)
            elif name == "icons":
                from ..shell.kit import Icons

                obj = Icons(self.ctx)
            elif name == "blur":
                from .blur import Blur

                obj = Blur(self.ctx)
            else:
                raise KeyError(name)
            self._shared[name] = obj
        return obj

    def keep_games(self, last: str, running) -> None:
        """``last`` has just been opened: let go of what belongs to games opened before the last ``KEPT_GAMES``, but never of the
        ``running`` ones, or every game played would stay on the graphics card."""
        self._games = [g for g in self._games if g != last] + [last]
        for game in self._games[:-KEPT_GAMES]:
            if game not in running:
                self._games.remove(game)
                for key in [k for k in self._shared if k.startswith(game + ".")][::-1]:
                    self._shared.pop(key).release()

    # ------------------------------------------------------------------ geometry
    @property
    def window_size(self) -> tuple[int, int]:
        return self.window.size

    def legacy_rect(self) -> tuple[float, float, float, float]:
        return fit(self.window_size, self.legacy_size)

    def to_frame(self, pos) -> tuple[float, float]:
        """Window position (top-left origin) to the 1280x720 classic frame."""
        x, y, w, h = self.legacy_rect()
        return ((pos[0] - x) * self.legacy_size[0] / w, (pos[1] - y) * self.legacy_size[1] / h)

    def to_ui(self, pos) -> tuple[float, float]:
        """Window position to UI pixels."""
        k = self.window_size[1] / UI_HEIGHT
        return (pos[0] / k, pos[1] / k)

    def frame(self, msaa: int = 4) -> Frame:
        w, h = size = self.window_size
        if msaa > 1:
            k = min(1.0, self.quality.lines / h)
            size, msaa = (round(w * k), round(h * k)), min(msaa, self.quality.msaa)
        f = self._frames.get(msaa)
        if f is None:
            f = self._frames[msaa] = Frame(self.ctx, size, msaa=msaa)
        f.quality, f.out_size = self.quality, (w, h)
        f.resize(size)
        return f

    def set_quality(self, name: str) -> None:
        """"low", "medium" or "high"; anything else picks one that suits the graphics card."""
        if name not in QUALITIES:
            name = auto_quality(str(self.info.get("GL_RENDERER", "")))
        if self.quality is not QUALITIES[name]:
            self.quality = QUALITIES[name]
            for f in self._frames.values():
                f.release()
            self._frames.clear()

    # ------------------------------------------------------------------ drawing
    def compose(self, scenes, after_legacy=None, on_top=None) -> None:
        """Draw ``scenes`` bottom to top.

        ``after_legacy(surface)`` adds classic extras on the classic layer; ``on_top(gfx)`` draws
        last, above everything and the cross-fade (notifications, the frame-rate counter).
        """
        ctx = self.ctx
        screen = self.window.screen
        screen.use()
        w, h = self.window_size
        ctx.viewport = (0, 0, w, h)
        screen.clear(0.0, 0.0, 0.0, 1.0)
        surf = self.surface
        open_legacy = False
        legacy_bottom = False
        native_below = False
        for i, scene in enumerate(scenes):
            if getattr(scene, "native", False):
                if open_legacy:
                    self._flush_legacy(legacy_bottom)
                    open_legacy = False
                screen.use()
                ctx.viewport = (0, 0, w, h)
                scene.draw_gpu(self.gfx)
                native_below = True
            else:
                if not open_legacy:
                    legacy_bottom = i == 0 or not native_below
                    if not legacy_bottom:
                        surf.fill((0, 0, 0, 0))
                    open_legacy = True
                scene.draw(surf)
        if after_legacy is not None:
            if not open_legacy:
                surf.fill((0, 0, 0, 0))
                legacy_bottom = False
                open_legacy = True
            after_legacy(surf)
        if open_legacy:
            self._flush_legacy(legacy_bottom)
        self.last_legacy_bottom = legacy_bottom
        self._draw_fade()
        if on_top is not None:
            self.window.screen.use()
            ctx.viewport = (0, 0, w, h)
            on_top(self.gfx)

    def _upload(self) -> None:
        t0 = time.perf_counter()
        self.legacy_tex.write(self.surface.get_view("1"))
        self.timings["upload"] += time.perf_counter() - t0

    def _flush_legacy(self, bottom: bool) -> None:
        """Show the classic surface: through the post chain when it is the whole picture, else blended on top."""
        ctx = self.ctx
        self._upload()
        t0 = time.perf_counter()
        prog = self.legacy_prog
        x, y, w, h = self.legacy_rect()
        win = self.window_size
        prog["window"].value = (float(win[0]), float(win[1]))
        prog["rect"].value = (float(x), float(y), float(w), float(h))
        prog["tex_size"].value = (float(self.legacy_size[0]), float(self.legacy_size[1]))
        prog["opacity"].value = 1.0
        self.legacy_tex.use(0)
        prog["tex"].value = 0
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        if bottom:
            frame = self.frame(0)
            frame.post.update(self.post)
            frame.post["tonemap"] = "none"
            frame.begin((0.0, 0.0, 0.0))
            ctx.disable(ctx.BLEND)
            prog["display"].value = 0
            self.legacy_vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4)
            frame.end(self.window.screen)
            if self.crt:
                self._scanlines(x, y, w, h)
        else:
            self.window.screen.use()
            ctx.viewport = (0, 0, *win)
            ctx.enable(ctx.BLEND)
            ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
            prog["display"].value = 1
            self.legacy_vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4)
        self.timings["gpu"] += time.perf_counter() - t0

    def _scanlines(self, x, y, w, h) -> None:
        """Dark lines every third classic pixel, like the classic window's retro option."""
        c = self.canvas
        c.begin(self.window.screen, self.window_size)
        k = h / self.legacy_size[1]
        for row in range(0, self.legacy_size[1], 3):
            c.rect(x, y + row * k, w, max(1.0, k), (0, 0, 0, 46))
        c.end()

    # ------------------------------------------------------------------ fades and pictures
    def begin_fade(self, duration: float = 0.35) -> None:
        """Cross-fade from the current picture to whatever is drawn next."""
        w, h = self.window_size
        if self._fade_tex is None or self._fade_tex.size != (w, h):
            if self._fade_tex is not None:
                self._fade_tex.release()
            self._fade_tex = self.ctx.texture((w, h), 4)
            self._fade_tex.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
        self._fade_tex.write(self.window.screen.read(viewport=(0, 0, w, h), components=4))
        self._fade = 1.0
        self._fade_dur = max(0.05, duration)

    def update(self, dt: float) -> None:
        if self._fade > 0:
            self._fade = max(0.0, self._fade - dt / self._fade_dur)

    def _draw_fade(self) -> None:
        if self._fade <= 0 or self._fade_tex is None:
            return
        k = self._fade
        k = k * k * (3 - 2 * k)
        w, h = self.window_size
        if self._fade_tex.size != (w, h):
            self._fade = 0.0
            return
        c = self.canvas
        c.begin(self.window.screen, (w, h))
        # the old picture is stored bottom row first: flip it while drawing
        c.image(self._fade_tex, 0, 0, w, h, color=(255, 255, 255, int(255 * k)), src=(0.0, 1.0, 1.0, 0.0))
        c.end()

    def read(self) -> np.ndarray:
        """The window's picture as H x W x 3 uint8, top row first."""
        w, h = self.window_size
        return np.frombuffer(self.window.read(), np.uint8).reshape(h, w, 3)

    def snapshot(self):
        """The current picture as a 1280x720 pygame surface (for classic overlays that blur the background)."""
        import pygame

        img = self.read()
        surf = pygame.image.frombytes(np.ascontiguousarray(img).tobytes(), (img.shape[1], img.shape[0]), "RGB")
        x, y, w, h = self.legacy_rect() if self.last_legacy_bottom else (0, 0, img.shape[1], img.shape[0])
        if self.last_legacy_bottom:
            surf = surf.subsurface((int(x), int(y), int(w), int(h)))
        return pygame.transform.smoothscale(surf, self.legacy_size)

    def present(self) -> None:
        t0 = time.perf_counter()
        self.window.present()
        self.timings["flip"] += time.perf_counter() - t0

    def release(self) -> None:
        for obj in self._shared.values():
            obj.release()
        self._shared.clear()
        for f in self._frames.values():
            f.release()
        self.canvas.release()
        self.legacy_vao.release()
        self.legacy_prog.release()
        self.legacy_tex.release()
        if self._fade_tex is not None:
            self._fade_tex.release()


def auto_quality(renderer: str) -> str:
    """Graphics built into the processor (or drawn by it) get the light settings, a card of its own the full ones."""
    weak = ("intel", "llvmpipe", "softpipe", "swiftshader", "radeon graphics", "radeon(tm) graphics", "vega")
    strong = ("arc(tm) a", "arc(tm) b", "vega 56", "vega 64")
    r = renderer.lower()
    return "low" if any(k in r for k in weak) and not any(k in r for k in strong) else "high"


def _initial_size() -> tuple[int, int]:
    """A 16:9 window filling most of the main display (the game can go fullscreen from there)."""
    import pygame

    try:
        pygame.display.init()
        dw, dh = pygame.display.get_desktop_sizes()[0]
    except (pygame.error, IndexError):
        return (1600, 900)
    h = int(min(dh * 0.82, dw * 0.82 * 9 / 16))
    return (max(960, h * 16 // 9), max(540, h))


def legacy_post(preset: dict) -> dict:
    """Translate a classic effect preset (``gfx.gpu.preset_for``) into the engine frame's settings.

    The classic glow worked on display brightness; the engine's works on linear light, so the
    threshold is converted and the strength scaled to give a similar look.
    """
    p = dict(preset)
    threshold = float(p.get("threshold", 0.6))
    return {
        "bloom": 0.09 * float(p.get("bloom", 0.6)),
        "threshold": max(0.02, threshold ** 2.2),
        "knee": 0.25,
        "radius": float(p.get("spread", 1.1)),
        "exposure": float(p.get("exposure", 1.0)),
        "contrast": float(p.get("contrast", 1.0)),
        "saturation": float(p.get("saturation", 1.0)),
        "tint": tuple(p.get("tint", (1.0, 1.0, 1.0))),
        "vignette": float(p.get("vignette", 0.25)),
    }
