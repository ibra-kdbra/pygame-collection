"""The launcher's pictures, each with a light of its own.

A game's picture was rendered twice (``tools/launcher_art.py``): once lit only by the light that belongs to it, a flame, the
evening sun, neon, and once by everything else. Adding the two back together in a shader means that light can be switched on.
A game without such a picture shows the one it has.
"""

from __future__ import annotations

import math
from collections import OrderedDict
from concurrent.futures import Future, ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pygame

F32 = np.float32
FOLDER = Path(__file__).resolve().parent.parent / "assets" / "launcher"
GLOW = (256, 144)                                    # how large the glow round the light is worked out
KEPT = 7                                             # pictures on the graphics card at once


@dataclass(frozen=True)
class Light:
    kind: str = "plain"                              # flame | sun | neon | rooms | plain
    key: float = 1.0
    fill: float = 1.0
    glow: float = 0.0
    at: float = 0.5                                  # where the middle of its square tile is, across the picture


LIGHTS = {
    "lantern_maze": Light("flame", 0.9, 0.9, 0.6, 0.66),
    "marble_tilt": Light("sun", 0.8, 0.62, 0.2, 0.70),
    "hex_pulse": Light("neon", 0.55, 1.0, 0.32, 0.70),
    "gem_cascade": Light("flame", 0.9, 0.9, 0.3, 0.66),
    "four_up": Light("sun", 0.8, 0.8, 0.2, 0.68),
    "flutter": Light("flame", 0.9, 0.9, 0.35, 0.68),
    "neon_highway": Light("neon", 0.8, 0.9, 0.3, 0.70),
    "skyline_stack": Light("rooms", 0.8, 0.85, 0.25, 0.72),
    "word_rescue": Light("sun", 0.72, 0.9, 0.12, 0.62),
    "block_roll": Light("flame", 0.9, 0.9, 0.35, 0.70),
    "hyperdrive": Light("neon", 0.8, 0.9, 0.35, 0.70),
    "dune_runner": Light("sun", 0.8, 0.8, 0.25, 0.68),
    "spectre_hunter": Light("rooms", 0.8, 0.95, 0.16, 0.70),
    "serpent": Light("sun", 0.9, 0.85, 0.2, 0.66),
}
PLAIN = Light(key=0.55, fill=0.25)


def light_of(game: str) -> Light:
    return LIGHTS.get(game, PLAIN)


def ease(v: float) -> float:
    v = min(1.0, max(0.0, v))
    return v * v * (3 - 2 * v)


def strength(kind: str, t: float, calm: bool = False) -> float:
    """How bright a light is ``t`` seconds after it was switched on; near 1 once it burns."""
    if t <= 0:
        return 0.0
    if calm:                                         # nothing flickers
        return ease(t / 0.5)
    if kind == "flame":
        catch = ease(t / 0.45) * (1 + 0.35 * math.exp(-t * 4) * math.sin(t * 16))
        return catch * (1 + 0.05 * math.sin(t * 9) + 0.035 * math.sin(t * 23 + 1) + 0.03 * math.sin(t * 14.3))
    if kind == "sun":
        return ease(t / 1.3) * (1 + 0.05 * math.sin(t * 0.7) * ease(t - 1.3))           # a thin cloud now and then
    if kind == "neon":                               # one stutter, never more than three flashes in a second
        return 0.35 * ease(t / 0.12) if t < 0.2 else 0.35 + 0.65 * ease((t - 0.2) / 0.14) + 0.10 * max(0.0, math.sin(t * 3.2)) ** 6
    return ease(t / (0.8 if kind == "rooms" else 0.35))


# ---------------------------------------------------------------------------- pictures as numbers
def pack(light: np.ndarray) -> np.ndarray:
    """Light (0 to about 60) as 8 bits: fine steps in the dark, and room for a flame."""
    v = np.maximum(light, 0) / (1 + np.maximum(light, 0))
    return (np.where(v <= 0.0031308, v * 12.92, 1.055 * np.maximum(v, 1e-9) ** (1 / 2.4) - 0.055) * 255 + 0.5).astype(np.uint8)


_LINEAR = np.array([v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4 for v in np.arange(256) / 255], F32)
_LIGHT = _LINEAR / np.maximum(1 - _LINEAR, 1 / 64)


def unpack(pixels: np.ndarray) -> np.ndarray:
    return _LIGHT[pixels]


def shown(key: np.ndarray, fill: np.ndarray, light: Light) -> np.ndarray:
    """What the shader shows with the light full on, without glow or the shade under the words (0..1, for tiles)."""
    c = (key * light.key + fill * light.fill) * 1.25
    p = c.max(axis=2, keepdims=True)
    s = np.where(p < 0.6, p, 0.6 + 0.4 * (1 - np.exp(-(p - 0.6) / 0.55)))
    c = c * s / np.maximum(p, 1e-5)
    return np.clip(c + (s - c) * np.clip((p - s) * 0.1, 0, 0.18 if light.kind == "neon" else 0.55), 0, 1) ** (1 / 2.2)


def _soften(a: np.ndarray, sigma: float) -> np.ndarray:
    r = math.ceil(sigma * 2.6)
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k = (k / k.sum()).astype(F32)
    for axis in (0, 1):
        wide = np.pad(a, [(r, r) if i == axis else (0, 0) for i in range(3)], mode="edge")
        a = sum(w * np.take(wide, range(i, i + a.shape[axis]), axis) for i, w in enumerate(k))
    return a


def glow(key: np.ndarray) -> np.ndarray:
    """The glow round what is bright in a picture of ``GLOW`` pixels."""
    bright = np.maximum(key - 0.25, 0)
    return 0.5 * _soften(bright, 1.6) + 0.35 * _soften(bright, 5.0) + 0.3 * _soften(bright, 14.0)


def read(game: str) -> list:
    """A picture's two lights and its glow. Safe on any thread."""
    return [pygame.image.load(str(FOLDER / f"{game}-{part}.jpg")) for part in ("key", "fill", "glow")]


# ---------------------------------------------------------------------------- on the graphics card
VS = """#version 430
out vec2 uv;
void main() { vec2 p = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2); uv = p; gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0); }
"""
FS = """#version 430
in vec2 uv;
out vec4 o;
uniform sampler2D key, fil, glo;
uniform float k, f, g, white, level, words;
uniform int plain;
uniform vec2 crop, pan;
vec3 light(vec3 v) { v = mix(v / 12.92, pow((v + 0.055) / 1.055, vec3(2.4)), step(0.04045, v)); return plain == 1 ? v : v / max(1.0 - v, 1.0 / 64.0); }
void main() {
    vec2 a = (uv - 0.5) * crop + 0.5 + pan;
    a.y = 1.0 - a.y;
    vec3 c = light(texture(key, a).rgb) * k + light(texture(fil, a).rgb) * f + light(texture(glo, a).rgb) * g * k;
    c *= 1.0 - words * smoothstep(0.66, 0.02, uv.x) * smoothstep(0.85, 0.42, uv.y);        // under the words
    c *= mix(1.0, mix(0.2, 1.0, smoothstep(0.06, 0.46, uv.y)), min(1.0, words * 1.2));
    c *= 1.0 - 0.6 * words * smoothstep(0.82, 1.0, uv.y);
    c *= 1.25;
    float p = max(c.r, max(c.g, c.b));
    float s = p < 0.6 ? p : 0.6 + 0.4 * (1.0 - exp(-(p - 0.6) / 0.55));
    c = mix(c * s / max(p, 1e-5), vec3(s), clamp((p - s) * 0.1, 0.0, white));
    c = pow(c, vec3(1.0 / 2.2)) * level;
    float n = fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    o = vec4(c + (n - 0.5) / 255.0, 1.0);                       // no bands in the dark
}
"""


class Pictures:
    """The full-screen picture: the chosen game's on top of the one that is going out."""

    def __init__(self, ctx, plain):
        """``plain(game)`` gives the picture of a game that has no light of its own."""
        self.ctx, self.plain = ctx, plain
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.vao = ctx.vertex_array(self.prog, [])
        self.pool = ThreadPoolExecutor(2)
        self.coming: dict = {}
        self.half: dict = {}                         # textures of a picture that is not all there yet
        self.ready: OrderedDict = OrderedDict()
        self.layers: list[list] = []                 # [game, how much of it is left, seconds since its light came on]
        self.want = ""
        self.pan = [0.0, 0.0]

    def ask(self, game: str) -> None:
        if game not in self.ready and game not in self.coming:
            if game in LIGHTS:
                self.coming[game] = self.pool.submit(read, game)
            else:
                self.coming[game] = Future()
                self.coming[game].set_result([self.plain(game)])

    def choose(self, game: str, near=()) -> None:
        self.want = game
        for g in list(self.coming):                  # what was passed on the way is not needed any more
            if g != game and g not in near and g not in self.half and self.coming[g].cancel():
                del self.coming[g]
        for g in (game, *near):
            self.ask(g)

    def _texture(self, picture: pygame.Surface):
        """The surface's own memory goes to the graphics card as it is; only the order of its colours is told."""
        n = picture.get_bytesize()
        t = self.ctx.texture(picture.get_size(), n, picture.get_view("0"), alignment=1 if picture.get_pitch() == picture.get_width() * n else 4)
        order = [shift // 8 for shift in picture.get_shifts()[:3]]
        t.swizzle = "".join("RGBA"[i] for i in order) + "1"
        t.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
        t.repeat_x = t.repeat_y = False
        return t

    def _take(self) -> None:
        """At most one texture in a frame, the chosen game's first."""
        for g in sorted(self.coming, key=lambda g: g != self.want):
            if self.coming[g].done():
                parts, made = self.coming[g].result(), self.half.setdefault(g, [])
                made.append(self._texture(parts[len(made)]))
                if len(made) == len(parts):
                    del self.coming[g]
                    self.ready[g] = self.half.pop(g)
                break
        on = {g for g, _left, _t in self.layers} | {self.want}
        for g in [g for g in self.ready if g not in on][:max(0, len(self.ready) - KEPT)]:
            for t in self.ready.pop(g):
                t.release()

    def update(self, dt: float, pointer=(0.0, 0.0)) -> None:
        self._take()
        for layer in self.layers:
            layer[2] += dt
            if layer[0] != self.want:
                layer[1] -= dt / 0.22
        self.layers = [v for v in self.layers if v[1] > 0]
        if self.want in self.ready:
            self.ready.move_to_end(self.want)
            if all(v[0] != self.want for v in self.layers):
                self.layers = [*self.layers[-2:], [self.want, 1.0, 0.0]]
            for layer in self.layers:
                if layer[0] == self.want:
                    layer[1] = min(1.0, layer[1] + dt / 0.22)
        k = 1 - math.exp(-3.5 * dt)
        self.pan = [a + (b - a) * k for a, b in zip(self.pan, pointer, strict=True)]

    @property
    def lit(self) -> bool:
        return any(v[0] == self.want and v[2] > 0 for v in self.layers)

    def draw(self, screen, size, *, lift: float = 0.0, words: float = 1.0, calm: bool = False) -> None:
        """``lift``: how far Play has come, 0 to 1: closer, brighter, then dark. ``words``: the shade under the words."""
        ctx, u = self.ctx, self.prog
        screen.use()
        ctx.viewport = (0, 0, *size)
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE
        for i, name in enumerate(("key", "fil", "glo")):
            u[name].value = i
        for game, left, t in self.layers:
            light, tex = light_of(game), self.ready[game]
            for i in range(3):                       # a plain picture is all three
                tex[min(i, len(tex) - 1)].use(i)
            u["plain"].value = int(light.kind == "plain")
            near = 1.05 if calm else 1.05 + 0.02 * (1 - math.exp(-t / 5)) + 0.16 * lift * lift
            shape, own = size[0] / size[1], tex[0].size[0] / tex[0].size[1]
            u["crop"].value = (min(1.0, shape / own) / near, min(1.0, own / shape) / near)
            sway = 0.0 if calm else 0.005 * math.sin(t * 0.5)
            aside = 0.25 * max(0.0, 1.0 - shape / own)               # a narrow window moves the picture out from under the words
            u["pan"].value = (sway - aside + 0.006 * self.pan[0] * (not calm), 0.006 * self.pan[1] * (not calm))
            u["k"].value = strength(light.kind, t - 0.10, calm) * light.key * (1 + 0.9 * ease(lift * 2))
            u["f"].value = ease(t / 0.4) * light.fill
            u["g"].value = light.glow
            u["white"].value = 0.18 if light.kind == "neon" else 0.55
            u["words"].value = words * (0.93 if light.kind == "plain" else 0.84)
            u["level"].value = max(0.0, left) * (1 - ease((lift - 0.45) / 0.5))
            self.vao.render(vertices=3)
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA

    def release(self) -> None:
        self.pool.shutdown(wait=True, cancel_futures=True)
        for made in (*self.ready.values(), *self.half.values()):
            for t in made:
                t.release()
        self.vao.release()
        self.prog.release()
