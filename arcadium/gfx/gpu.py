"""GPU presenter: show the software-drawn frame through OpenGL shaders.

Games keep drawing into an ordinary 1280x720 pygame surface. Instead of
``pygame.display.flip()``, the presenter uploads that surface to a texture and
runs a post-processing chain on the GPU:

    frame -> bright pass (1/2) -> 3 downsamples (to 1/16) -> 3 upsamples -> composite -> screen

The bloom is a dual-filter blur: each step down halves the size, each step up
blends the wider glow back in, so the glow spreads far for a few cheap passes.
The bright pass weights light by colour saturation, so neon shapes glow while
white interface text stays crisp.

The composite adds the bloom back, then shockwave ripples, a chromatic split,
colour grading, an optional CRT look (curve, scanlines, mask) and a vignette.
Settings ease towards each scene's preset, so moving from the launcher into a
game blends rather than snaps.

The same shaders run on desktop OpenGL 3.3 and on WebGL2 in the browser
(pygbag), through zengl. When OpenGL is missing or fails, the app keeps its
software path. See docs/GPU.md.
"""

from __future__ import annotations

import math
import struct
import time

import pygame

from ..config import IS_WEB

# Effect settings and their defaults. A scene's preset overrides any of them.
DEFAULT_FX = {
    "bloom": 0.6,         # glow strength
    "threshold": 0.6,     # brightness where glow starts (0..1)
    "white": 0.2,         # how much white/grey light glows compared with saturated colour
    "spread": 1.1,        # how far the glow reaches (0.6 tight .. 1.5 wide)
    "vignette": 0.25,
    "crt": 0.0,           # 0..1 curve, scanlines and mask
    "exposure": 1.0,
    "contrast": 1.0,
    "saturation": 1.0,
    "tint": (1.0, 1.0, 1.0),
    "aberration": 0.0,    # constant chromatic split, in pixels at the screen edge
}
WAVES = 4
_CREATED = False      # a presenter was made before (zengl must then be reset for a new GL context)

# Starting points per launcher category; a game's ``post_fx`` refines them.
CATEGORY_FX = {
    "arcade": {"bloom": 0.85, "spread": 1.25, "threshold": 0.55, "white": 0.22, "saturation": 1.06,
               "contrast": 1.03},
    "action": {"bloom": 0.6, "spread": 1.1, "threshold": 0.6, "white": 0.18, "saturation": 1.04, "vignette": 0.3},
    "puzzle": {"bloom": 0.4, "spread": 1.0, "threshold": 0.66, "white": 0.1, "vignette": 0.18},
    "classic": {"bloom": 0.35, "spread": 1.0, "threshold": 0.68, "white": 0.08, "vignette": 0.2},
    "3d": {"bloom": 0.8, "spread": 1.2, "threshold": 0.56, "white": 0.2, "saturation": 1.05, "vignette": 0.3},
}
HUB_FX = {"bloom": 0.45, "spread": 1.05, "threshold": 0.64, "white": 0.08, "vignette": 0.22}


def preset_for(info=None) -> dict:
    """Effect settings for a game (its category's, then its own ``post_fx``), or the launcher's."""
    if info is None:
        return dict(HUB_FX)
    return {**CATEGORY_FX.get(info.category, {}), **(getattr(info, "post_fx", None) or {})}

# GLSL 3.30 and GLSL ES 3.00 differ only in the header for what we use.
HEADER = "#version 300 es\nprecision highp float;\n" if IS_WEB else "#version 330 core\n"

FULLSCREEN_VS = HEADER + """
out vec2 v_uv;
void main() {
    // one triangle that covers the screen, no vertex buffer needed
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

# The frame texture holds pygame's rows top first, so passes reading it flip v.
PREFILTER_FS = HEADER + """
uniform sampler2D Frame;
uniform vec2 texel;          // 1 / frame size
uniform float threshold;
uniform float white;
in vec2 v_uv;
out vec4 out_color;

vec3 fetch(vec2 uv) {
    return texture(Frame, FLIP(uv)).SWIZZLE;
}

void main() {
    // average a 4x4 block with four bilinear taps
    vec3 c = fetch(v_uv + texel * vec2(-1.0, -1.0)) + fetch(v_uv + texel * vec2(1.0, -1.0))
           + fetch(v_uv + texel * vec2(-1.0, 1.0)) + fetch(v_uv + texel * vec2(1.0, 1.0));
    c *= 0.25;
    float hi = max(c.r, max(c.g, c.b));
    float lo = min(c.r, min(c.g, c.b));
    float sat = (hi - lo) / max(hi, 0.0001);
    float k = smoothstep(threshold, threshold + 0.25, hi) * mix(white, 1.0, sat);
    out_color = vec4(c * k, 1.0);
}
"""

DOWN_FS = HEADER + """
uniform sampler2D Source;
uniform vec2 texel;          // 1 / source size
in vec2 v_uv;
out vec4 out_color;

void main() {
    vec2 h = texel;
    vec3 c = texture(Source, v_uv).rgb * 4.0;
    c += texture(Source, v_uv - h).rgb;
    c += texture(Source, v_uv + h).rgb;
    c += texture(Source, v_uv + vec2(h.x, -h.y)).rgb;
    c += texture(Source, v_uv - vec2(h.x, -h.y)).rgb;
    out_color = vec4(c / 8.0, 1.0);
}
"""

UP_FS = HEADER + """
uniform sampler2D Low;       // the wider glow, one level smaller
uniform sampler2D Same;      // this level's downsample
uniform vec2 texel;          // 1 / low size
uniform float spread;
in vec2 v_uv;
out vec4 out_color;

void main() {
    vec2 h = texel;
    vec3 c = texture(Low, v_uv + vec2(-h.x * 2.0, 0.0)).rgb;
    c += texture(Low, v_uv + vec2(-h.x, h.y)).rgb * 2.0;
    c += texture(Low, v_uv + vec2(0.0, h.y * 2.0)).rgb;
    c += texture(Low, v_uv + vec2(h.x, h.y)).rgb * 2.0;
    c += texture(Low, v_uv + vec2(h.x * 2.0, 0.0)).rgb;
    c += texture(Low, v_uv + vec2(h.x, -h.y)).rgb * 2.0;
    c += texture(Low, v_uv + vec2(0.0, -h.y * 2.0)).rgb;
    c += texture(Low, v_uv + vec2(-h.x, -h.y)).rgb * 2.0;
    out_color = vec4(texture(Same, v_uv).rgb + c / 12.0 * spread, 1.0);
}
"""

COMPOSITE_FS = HEADER + """
uniform sampler2D Frame;
uniform sampler2D Bloom;
uniform float bloom;
uniform float vignette;
uniform float crt;
uniform float exposure;
uniform float contrast;
uniform float saturation;
uniform vec3 tint;
uniform float aberration;    // pixels at the screen edge
uniform vec2 size;           // frame size in pixels
uniform vec4 wave0;          // shockwaves: centre (uv), radius (uv), strength
uniform vec4 wave1;
uniform vec4 wave2;
uniform vec4 wave3;
in vec2 v_uv;
out vec4 out_color;

vec3 frame_at(vec2 uv) {
    return texture(Frame, FLIP(uv)).SWIZZLE;
}

vec2 ripple(vec4 w, vec2 uv, float aspect) {
    if (w.w <= 0.0) return vec2(0.0);
    vec2 d = uv - w.xy;
    d.x *= aspect;
    float r = length(d);
    float x = (r - w.z) / 0.045;
    float push = x * exp(-x * x) * w.w * 0.022;
    return (r > 0.0001) ? (d / r) * push * vec2(1.0 / aspect, 1.0) : vec2(0.0);
}

void main() {
    vec2 uv = v_uv;
    if (crt > 0.0) {
        vec2 c = uv * 2.0 - 1.0;
        c *= 1.0 + crt * 0.05 * dot(c.yx, c.yx);
        uv = c * 0.5 + 0.5;
        if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) {
            out_color = vec4(0.0, 0.0, 0.0, 1.0);
            return;
        }
    }
    float aspect = size.x / size.y;
    uv += ripple(wave0, uv, aspect) + ripple(wave1, uv, aspect) + ripple(wave2, uv, aspect)
        + ripple(wave3, uv, aspect);

    vec3 col;
    if (aberration > 0.01) {
        vec2 off = (uv - 0.5) * 2.0 * aberration / size;
        col = vec3(frame_at(uv + off).r, frame_at(uv).g, frame_at(uv - off).b);
    } else {
        col = frame_at(uv);
    }
    col += texture(Bloom, uv).rgb * bloom;

    col *= exposure;
    col = (col - 0.5) * contrast + 0.5;
    float l = dot(col, vec3(0.2126, 0.7152, 0.0722));
    col = mix(vec3(l), col, saturation) * tint;

    if (crt > 0.0) {
        float line = 0.5 + 0.5 * cos(uv.y * size.y * 3.14159265);
        col *= 1.0 - crt * 0.24 * line;
        float m = mod(gl_FragCoord.x, 3.0);
        vec3 mask = vec3(m < 1.0 ? 1.0 : 0.82, (m >= 1.0 && m < 2.0) ? 1.0 : 0.82, m >= 2.0 ? 1.0 : 0.82);
        col *= mix(vec3(1.0), mask, crt * 0.5) * (1.0 + crt * 0.12);
    }
    vec2 d = uv - 0.5;
    col *= 1.0 - vignette * dot(d, d) * 1.7;
    out_color = vec4(clamp(col, 0.0, 1.0), 1.0);
}
"""


def _swizzle(surf: pygame.Surface) -> str:
    """Channel order of the surface's raw bytes, as a GLSL swizzle onto RGB."""
    rmask, _gmask, bmask, _amask = surf.get_masks()
    if rmask == 0x000000FF and bmask == 0x00FF0000:
        return "rgb"
    if rmask == 0x00FF0000 and bmask == 0x000000FF:
        return "bgr"
    raise ValueError(f"unsupported pixel layout {surf.get_masks()}")


def fit(window: tuple[int, int], frame: tuple[int, int]) -> tuple[int, int, int, int]:
    """Letterboxed rectangle (x, y, w, h) for the frame inside the window, x/y from the bottom-left."""
    ww, wh = max(1, window[0]), max(1, window[1])
    k = min(ww / frame[0], wh / frame[1])
    w, h = max(1, round(frame[0] * k)), max(1, round(frame[1] * k))
    return (ww - w) // 2, (wh - h) // 2, w, h


class GLPresenter:
    """Owns the OpenGL window and turns each software frame into the final image."""

    def __init__(self, size: tuple[int, int], *, window: bool = True, loader=None, flags: int = 0):
        import zengl

        self.size = w, h = size
        self.window = window
        if window:
            pygame.display.set_mode(size, pygame.OPENGL | pygame.DOUBLEBUF | flags)
        global _CREATED
        if _CREATED:
            # zengl keeps one context; a new window means a new GL context, so start zengl afresh
            zengl.cleanup()
            zengl.init(loader)
        elif loader is not None:
            zengl.init(loader)
        _CREATED = True
        self.ctx = ctx = zengl.context()
        self.info = dict(ctx.info)
        # What the app draws into: a 32-bit surface with alpha, uploaded as raw bytes. Games draw it
        # opaque; the alpha only matters after a 3D flush, when the frame becomes the over layer.
        self.surface = pygame.Surface(size, pygame.SRCALPHA, 32)
        if self.surface.get_pitch() != w * 4:
            raise ValueError("frame rows must be tightly packed")
        self.swizzle = swz = _swizzle(self.surface)

        self.frame = ctx.image(size, "rgba8unorm")
        sizes = [(max(1, w >> i), max(1, h >> i)) for i in range(1, 5)]      # 1/2, 1/4, 1/8, 1/16
        self.down = [ctx.image(s, "rgba8unorm") for s in sizes]
        self.up = [ctx.image(s, "rgba8unorm") for s in sizes[:-1]]          # 1/2, 1/4, 1/8
        self.output = ctx.image(size, "rgba8unorm")

        def sampler(binding, image):
            return {"type": "sampler", "binding": binding, "image": image, "min_filter": "linear",
                    "mag_filter": "linear", "wrap_x": "clamp_to_edge", "wrap_y": "clamp_to_edge"}

        def pipeline(fs, inputs, target, uniforms, swizzle=swz, flip=True):
            return ctx.pipeline(
                vertex_shader=FULLSCREEN_VS,
                fragment_shader=fs.replace("SWIZZLE", swizzle).replace(
                    "FLIP(uv)", "vec2(uv.x, 1.0 - uv.y)" if flip else "uv"),
                layout=[{"name": name, "binding": i} for i, (name, _img) in enumerate(inputs)],
                resources=[sampler(i, img) for i, (_name, img) in enumerate(inputs)],
                uniforms=uniforms,
                framebuffer=[target],
                topology="triangles",
                vertex_count=3,
            )

        self._pipeline = pipeline
        fx = DEFAULT_FX
        self.passes = []                        # downsamples and upsamples, shared by both sources
        for i in range(1, 4):
            src = self.down[i - 1]
            self.passes.append(pipeline(DOWN_FS, [("Source", src)], self.down[i],
                                        {"texel": (1.0 / src.size[0], 1.0 / src.size[1])}))
        self.ups = []
        for i in (2, 1, 0):                     # 1/8, 1/4, 1/2
            low = self.down[3] if i == 2 else self.up[i + 1]
            p = pipeline(UP_FS, [("Low", low), ("Same", self.down[i])], self.up[i],
                         {"texel": (1.0 / low.size[0], 1.0 / low.size[1]), "spread": fx["spread"]})
            self.ups.append(p)
            self.passes.append(p)
        # The effect chain reads either the uploaded frame or, after a GPU 3D frame, the composed scene.
        self.prefilter, self.composite = self._chain(self.frame, swz)
        self.chains = {"frame": (self.prefilter, self.composite)}
        self.scene3d = None             # GPU 3D drawing, made on the first 3D flush
        self._3d_frame = False          # a renderer flushed onto this frame
        self.drew_3d = False            # the last presented frame had GPU 3D

        self.current = {k: (list(v) if isinstance(v, tuple) else v) for k, v in DEFAULT_FX.items()}
        self.target = dict(DEFAULT_FX)
        self.kick = 0.0                 # extra chromatic split that fades out (hits, shakes)
        self.waves: list[list[float]] = []    # [x_uv, y_uv, age, strength, duration]
        self.bloom_passes = True        # False: skip the bloom passes (composite only)
        self.timings = {"upload": 0.0, "gpu": 0.0, "flip": 0.0}

    def _chain(self, source, swizzle: str, flip: bool = True):
        """Prefilter and composite pipelines reading ``source`` (``flip``: rows stored top first)."""
        w, h = self.size
        fx = DEFAULT_FX
        waves = {f"wave{i}": (0.0, 0.0, 0.0, 0.0) for i in range(WAVES)}
        pre = self._pipeline(PREFILTER_FS, [("Frame", source)], self.down[0],
                             {"texel": (1.0 / w, 1.0 / h), "threshold": fx["threshold"], "white": fx["white"]},
                             swizzle, flip)
        comp = self._pipeline(COMPOSITE_FS, [("Frame", source), ("Bloom", self.up[0])], self.output,
                              {"bloom": fx["bloom"], "vignette": fx["vignette"], "crt": fx["crt"],
                               "exposure": fx["exposure"], "contrast": fx["contrast"],
                               "saturation": fx["saturation"], "tint": fx["tint"],
                               "aberration": fx["aberration"], "size": (float(w), float(h)), **waves},
                              swizzle, flip)
        return pre, comp

    # ------------------------------------------------------------------ GPU 3D
    @property
    def can_draw_3d(self) -> bool:
        return True

    def draw_3d(self, renderer, records, offset, surf) -> int | None:
        """Take a ``three.Renderer``'s records for this frame; None asks it to draw in software instead."""
        if self._3d_frame or tuple(renderer.size) != tuple(self.size) or surf is not self.surface:
            return None
        if self.scene3d is None:
            from .gpu3d import Scene3D

            self.scene3d = Scene3D(self.ctx, self.size, HEADER, self.swizzle)
            self.scene3d.bind_over(self.frame)
            self.chains["scene"] = self._chain(self.scene3d.resolved, "rgb", flip=False)
        sprites = self.scene3d.prepare(renderer, records, offset)
        self.scene3d.under.write(surf.get_view("1"))      # what is drawn so far sits under the 3D
        surf.fill((0, 0, 0, 1))                           # what is drawn next sits over it (see gpu3d)
        for _layer, _key, x, y, ppu, depth, fn in sprites:
            fn(surf, x, y, ppu, depth)
        self._3d_frame = True
        return renderer.faces_drawn

    def read_scene(self) -> pygame.Surface | None:
        """The last composed frame before effects (for screen fades), or None without GPU 3D."""
        if not self.drew_3d or self.scene3d is None:
            return None
        raw = self.scene3d.resolved.read()
        img = pygame.image.frombytes(bytes(raw), self.size, "RGBA")
        return pygame.transform.flip(img, False, True)

    # ------------------------------------------------------------------ effects
    def apply(self, preset: dict | None = None, instant: bool = False) -> None:
        """Ease towards ``DEFAULT_FX`` overridden by ``preset``."""
        target = dict(DEFAULT_FX)
        for k, v in (preset or {}).items():
            if k in target:
                target[k] = tuple(v) if isinstance(v, list | tuple) else float(v)
        self.target = target
        if instant:
            self.current = {k: (list(v) if isinstance(v, tuple) else v) for k, v in target.items()}

    def set(self, **values) -> None:
        """Set effects at once (tests, tools); unknown names are ignored."""
        self.apply({**self.target, **values}, instant=True)

    def shockwave(self, x: float, y: float, strength: float = 1.0, duration: float = 0.7) -> None:
        """A ripple spreading from (x, y) in frame pixels."""
        w, h = self.size
        self.waves.append([x / w, 1.0 - y / h, 0.0, max(0.0, min(2.0, strength)), duration])
        del self.waves[:-WAVES]

    def jolt(self, amount: float) -> None:
        """A short chromatic split (pixels) that fades out."""
        self.kick = max(self.kick, min(8.0, amount))

    def update(self, dt: float) -> None:
        k = 1.0 - math.exp(-6.0 * dt)
        cur = self.current
        for name, goal in self.target.items():
            if isinstance(goal, tuple):
                cur[name] = [c + (g - c) * k for c, g in zip(cur[name], goal, strict=True)]
            else:
                cur[name] += (goal - cur[name]) * k
        self.kick = max(0.0, self.kick - dt * 14.0)
        for wv in self.waves:
            wv[2] += dt
        self.waves = [wv for wv in self.waves if wv[2] < wv[4]]

    def _push_uniforms(self) -> None:
        cur = self.current
        u = self.composite.uniforms
        for name in ("bloom", "vignette", "crt", "exposure", "contrast", "saturation"):
            u[name][:] = struct.pack("f", cur[name])
        u["tint"][:] = struct.pack("3f", *cur["tint"])
        u["aberration"][:] = struct.pack("f", cur["aberration"] + self.kick)
        for i in range(WAVES):
            if i < len(self.waves):
                x, y, age, strength, dur = self.waves[i]
                life = age / dur
                data = (x, y, age * 0.95, strength * (1.0 - life) ** 2)
            else:
                data = (0.0, 0.0, 0.0, 0.0)
            u[f"wave{i}"][:] = struct.pack("4f", *data)
        self.prefilter.uniforms["threshold"][:] = struct.pack("f", cur["threshold"])
        self.prefilter.uniforms["white"][:] = struct.pack("f", cur["white"])
        for p in self.ups:
            p.uniforms["spread"][:] = struct.pack("f", cur["spread"])

    # ------------------------------------------------------------------ frame
    def window_rect(self) -> tuple[int, int, int, int]:
        """Where the frame sits in the window (x, y from the bottom-left, w, h)."""
        try:
            win = pygame.display.get_window_size()
        except pygame.error:
            win = self.size
        return fit(win, self.size)

    def to_frame(self, pos: tuple[float, float]) -> tuple[float, float]:
        """Map a window position (top-left origin) onto the 1280x720 frame."""
        try:
            ww, wh = pygame.display.get_window_size()
        except pygame.error:
            return pos
        x, y, w, h = fit((ww, wh), self.size)
        top = wh - y - h
        return ((pos[0] - x) * self.size[0] / w, (pos[1] - top) * self.size[1] / h)

    def present(self, surf: pygame.Surface | None = None) -> None:
        surf = surf or self.surface
        t0 = time.perf_counter()
        self.frame.write(surf.get_view("1"))
        t1 = time.perf_counter()
        three_d = self._3d_frame
        self.prefilter, self.composite = self.chains["scene" if three_d else "frame"]
        self._push_uniforms()
        self.ctx.new_frame()
        if three_d:
            self.scene3d.render()
        if self.bloom_passes and self.current["bloom"] > 0.001:
            self.prefilter.render()
            for p in self.passes:
                p.render()
        self.composite.render()
        self._3d_frame = False
        self.drew_3d = three_d
        if self.window:
            x, y, w, h = self.window_rect()
            self.output.blit(None, (x, y), (w, h), filter=True)
        self.ctx.end_frame()
        t2 = time.perf_counter()
        if self.window:
            pygame.display.flip()
        t3 = time.perf_counter()
        tm = self.timings
        tm["upload"] += t1 - t0
        tm["gpu"] += t2 - t1
        tm["flip"] += t3 - t2

    def read(self) -> pygame.Surface:
        """The processed frame as a surface (tests and screenshots)."""
        raw = self.output.read()
        img = pygame.image.frombytes(bytes(raw), self.size, "RGBA")
        return pygame.transform.flip(img, False, True)
