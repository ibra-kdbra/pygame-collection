"""The frame: an HDR, multisampled scene target and the post-processing chain.

Scenes draw into a 16-bit float target with 4x MSAA, in linear light, so bright
things can be brighter than white. ``end()`` resolves the samples and runs:

    bright pass (1/2, soft knee, firefly-safe) -> 4 downsamples to 1/32
    -> tent upsamples back to 1/2 -> composite

The composite adds the bloom, applies exposure, filmic tone mapping (ACES fit),
grading (contrast, saturation, tint), a vignette, then encodes to sRGB with a
little dither so gradients never band.

A game can ask for what a lens does as well, by keys in ``post`` that are not
there otherwise (``LENS``): a ``Glare`` round a light that can be seen, with
shafts that whatever is in front of it cuts out of the light; ``Wave``s that
bend the picture as they run through it; and a ``fringe`` of colour towards the
edges. Without any of them nothing is computed and no picture changes. The same
goes for ``focus`` (a ``Focus``): what lies behind it is out of focus.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import NamedTuple

VERSION = "#version 430\n"

FULLSCREEN_VS = VERSION + """
out vec2 v_uv;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

PREFILTER_FS = VERSION + """
uniform sampler2D src;
uniform vec2 texel;          // 1 / source size
uniform float threshold;     // linear luminance where glow starts
uniform float knee;          // softness around the threshold
in vec2 v_uv;
out vec4 out_color;

float luma(vec3 c) { return dot(c, vec3(0.2126, 0.7152, 0.0722)); }

vec3 karis(vec3 c) { return c / (1.0 + luma(c)); }     // tames single-pixel fireflies

// out-of-range values (a stray NaN or infinity from the scene) are dropped before they spread
vec3 safe(vec3 c) { return (any(isnan(c)) || any(isinf(c))) ? vec3(0.0) : min(c, vec3(30000.0)); }

void main() {
    vec3 a = safe(texture(src, v_uv + texel * vec2(-1.0, -1.0)).rgb);
    vec3 b = safe(texture(src, v_uv + texel * vec2(1.0, -1.0)).rgb);
    vec3 c = safe(texture(src, v_uv + texel * vec2(-1.0, 1.0)).rgb);
    vec3 d = safe(texture(src, v_uv + texel * vec2(1.0, 1.0)).rgb);
    vec3 wa = karis(a), wb = karis(b), wc = karis(c), wd = karis(d);
    float sw = 1.0 / (1.0 + luma(a)) + 1.0 / (1.0 + luma(b)) + 1.0 / (1.0 + luma(c)) + 1.0 / (1.0 + luma(d));
    vec3 col = (wa + wb + wc + wd) / max(sw, 1e-4);
    float l = luma(col);
    float soft = clamp(l - threshold + knee, 0.0, 2.0 * knee);
    soft = soft * soft / (4.0 * knee + 1e-4);
    float w = max(soft, l - threshold) / max(l, 1e-4);
    out_color = vec4(col * max(w, 0.0), 1.0);
}
"""

DOWN_FS = VERSION + """
uniform sampler2D src;
uniform vec2 texel;
in vec2 v_uv;
out vec4 out_color;

void main() {
    // 13-tap filter: a wide, smooth downsample without blocky shimmer
    vec3 a = texture(src, v_uv + texel * vec2(-2.0, -2.0)).rgb;
    vec3 b = texture(src, v_uv + texel * vec2(0.0, -2.0)).rgb;
    vec3 c = texture(src, v_uv + texel * vec2(2.0, -2.0)).rgb;
    vec3 d = texture(src, v_uv + texel * vec2(-2.0, 0.0)).rgb;
    vec3 e = texture(src, v_uv).rgb;
    vec3 f = texture(src, v_uv + texel * vec2(2.0, 0.0)).rgb;
    vec3 g = texture(src, v_uv + texel * vec2(-2.0, 2.0)).rgb;
    vec3 h = texture(src, v_uv + texel * vec2(0.0, 2.0)).rgb;
    vec3 i = texture(src, v_uv + texel * vec2(2.0, 2.0)).rgb;
    vec3 j = texture(src, v_uv + texel * vec2(-1.0, -1.0)).rgb;
    vec3 k = texture(src, v_uv + texel * vec2(1.0, -1.0)).rgb;
    vec3 l = texture(src, v_uv + texel * vec2(-1.0, 1.0)).rgb;
    vec3 m = texture(src, v_uv + texel * vec2(1.0, 1.0)).rgb;
    vec3 col = e * 0.125 + (a + c + g + i) * 0.03125 + (b + d + f + h) * 0.0625 + (j + k + l + m) * 0.125;
    out_color = vec4(col, 1.0);
}
"""

UP_FS = VERSION + """
uniform sampler2D low;       // the wider glow, one level smaller
uniform sampler2D same;      // this level's downsample
uniform vec2 texel;          // 1 / low size
uniform float radius;
in vec2 v_uv;
out vec4 out_color;

void main() {
    vec2 r = texel * radius;
    vec3 c = texture(low, v_uv + vec2(-r.x, -r.y)).rgb;
    c += texture(low, v_uv + vec2(0.0, -r.y)).rgb * 2.0;
    c += texture(low, v_uv + vec2(r.x, -r.y)).rgb;
    c += texture(low, v_uv + vec2(-r.x, 0.0)).rgb * 2.0;
    c += texture(low, v_uv).rgb * 4.0;
    c += texture(low, v_uv + vec2(r.x, 0.0)).rgb * 2.0;
    c += texture(low, v_uv + vec2(-r.x, r.y)).rgb;
    c += texture(low, v_uv + vec2(0.0, r.y)).rgb * 2.0;
    c += texture(low, v_uv + vec2(r.x, r.y)).rgb;
    out_color = vec4(texture(same, v_uv).rgb + c / 16.0, 1.0);
}
"""

COMPOSITE_FS = VERSION + """
uniform sampler2D scene;
uniform sampler2D bloom;
uniform float bloom_strength;
uniform float exposure;      // multiplier (2^stops)
uniform float contrast;
uniform float saturation;
uniform vec3 tint;
uniform float vignette;
uniform vec2 size;
uniform float frame_no;
uniform int tonemap;         // 1: filmic (ACES), 0: none (finished pictures keep their exact colours)
in vec2 v_uv;
out vec4 out_color;

// Stephen Hill's fit of the ACES reference rendering and output transforms
const mat3 ACES_IN = mat3(0.59719, 0.07600, 0.02840, 0.35458, 0.90834, 0.13383, 0.04823, 0.01566, 0.83777);
const mat3 ACES_OUT = mat3(1.60475, -0.10208, -0.00327, -0.53108, 1.10813, -0.07276, -0.07367, -0.00605, 1.07602);

vec3 rrt_odt(vec3 v) {
    vec3 a = v * (v + 0.0245786) - 0.000090537;
    vec3 b = v * (0.983729 * v + 0.4329510) + 0.238081;
    return a / b;
}

vec3 aces(vec3 c) {
    return clamp(ACES_OUT * rrt_odt(ACES_IN * c), 0.0, 1.0);
}

vec3 to_srgb(vec3 c) {
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

float hash(vec2 p) {
    p = fract(p * vec2(443.897, 441.423));
    p += dot(p, p.yx + 19.19);
    return fract((p.x + p.y) * p.x);
}

void main() {
    vec3 hdr = texture(scene, v_uv).rgb;
    hdr = (any(isnan(hdr)) || any(isinf(hdr))) ? vec3(0.0) : hdr;       // never let one bad pixel through
    hdr += texture(bloom, v_uv).rgb * bloom_strength;
    vec3 c = tonemap == 1 ? aces(hdr * exposure) : clamp(hdr * exposure, 0.0, 1.0);
    float l = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c = mix(vec3(l), c, saturation) * tint;
    c = clamp((c - 0.18) * contrast + 0.18, 0.0, 1.0);
    vec2 d = v_uv - 0.5;
    d.x *= size.x / size.y;
    c *= 1.0 - vignette * smoothstep(0.35, 1.25, length(d) * 1.35);
    c = to_srgb(c);
    c += (hash(gl_FragCoord.xy + frame_no * 7.31) - 0.5) / 255.0;     // dither: no banding
    out_color = vec4(c, 1.0);
}
"""

# Depth of field: what lies behind the place the lens is set to goes soft. First the background alone, in half the size and with its share
# beside it, so that nothing sharp is ever smeared into it. Then every soft pixel gathers from that, over a circle as wide as it is out of focus.
SOFT_HEAD = """
uniform sampler2D scene, depth_tex;
uniform vec2 planes;         // near and far
uniform vec3 focus;          // metres from the eye: sharp up to here, as soft as it gets from there; and how soft, in picture heights
float softness(vec2 at) {
    float z = textureLod(depth_tex, at, 0.0).r * 2.0 - 1.0;
    float far = 2.0 * planes.x * planes.y / (planes.y + planes.x - z * (planes.y - planes.x));
    return smoothstep(0.0, 1.0, (far - focus.x) / max(focus.y - focus.x, 1e-3));
}
in vec2 v_uv;
out vec4 out_color;
"""
APART_FS = VERSION + SOFT_HEAD + """
void main() {
    float k = softness(v_uv);
    vec3 c = min(textureLod(scene, v_uv, 0.0).rgb, vec3(5.0));              // (a glint stays a soft spot instead of a ring of dots)
    k = (any(isnan(c)) || any(isinf(c))) ? 0.0 : step(0.02, k) * k;
    out_color = vec4((k > 0.0 ? c : vec3(0.0)) * k, k);
}
"""
SOFT_FS = VERSION + SOFT_HEAD + """
uniform sampler2D apart;
void main() {
    vec4 own = textureLod(scene, v_uv, 0.0);
    float k = softness(v_uv);
    if (k < 0.02) { out_color = own; return; }
    vec2 size = vec2(textureSize(scene, 0));
    float wide = focus.z * k;
    float lod = max(0.0, log2(wide * size.y * 0.5 * 0.5));              // each of the 28 stands for its own part of the circle
    vec4 sum = vec4(0.0);
    for (int i = 0; i < 28; i++) {
        float far = sqrt((float(i) + 0.5) / 28.0), a = float(i) * 2.39996;
        sum += textureLod(apart, v_uv + vec2(cos(a) * size.y / size.x, sin(a)) * far * wide, lod);
    }
    out_color = vec4(mix(own.rgb, sum.rgb / max(sum.a, 1e-4), smoothstep(0.02, 0.12, k) * step(1e-3, sum.a)), own.a);
}
"""

# What a light in the picture does in the lens: shafts between whatever stands before it, a streak, a burst and ghosts.
GLARE_VS = VERSION + """
uniform sampler2D depth_tex;
uniform vec2 at;             // where the light is in the picture
uniform vec2 size;
out vec2 v_uv;
flat out float v_seen;       // how much of it is not hidden
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
    float seen = 0.0;
    for (int i = 0; i < 24; i++) {
        float a = float(i) * 2.39996, r = 0.016 * sqrt((float(i) + 0.5) / 24.0);
        vec2 q = clamp(at + vec2(cos(a) * size.y / size.x, sin(a)) * r, vec2(0.001), vec2(0.999));
        seen += step(0.999999, textureLod(depth_tex, q, 0.0).r);
    }
    vec2 past = max(abs(at - 0.5) - 0.5, 0.0);
    v_seen = seen / 24.0 * exp(-12.0 * length(past));
}
"""
GLARE_FS = VERSION + """
uniform sampler2D depth_tex;
uniform vec2 at;
uniform vec2 size;
uniform vec3 light;
uniform vec4 parts;          // how strong: shafts, streak, burst, ghosts
uniform int steps;
in vec2 v_uv;
flat in float v_seen;
out vec4 out_color;

float dither(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }

float ghost(vec2 p, vec2 c, float r) {
    float d = length(p - c) / r;
    return smoothstep(1.0, 0.82, d) * (0.35 + 0.65 * smoothstep(0.55, 1.0, d));
}

void main() {
    vec2 k = vec2(size.x / size.y, 1.0);
    vec2 p = (v_uv - 0.5) * k, s = (at - 0.5) * k;
    vec2 d = p - s;
    float r = length(d);
    vec3 sum = vec3(0.0);
    if (parts.x > 0.0) {
        float open = 0.0, all = 0.0, start = dither(gl_FragCoord.xy);
        for (int i = 0; i < steps; i++) {
            float t = (float(i) + start) / float(steps);
            float w = 1.0 - 0.55 * t;
            open += w * step(0.999999, textureLod(depth_tex, mix(v_uv, at, t), 0.0).r);
            all += w;
        }
        open /= all;
        sum += light * parts.x * open * open * (0.55 * exp(-r * 4.2) + 0.45 * exp(-r * 1.7));
    }
    if (v_seen > 0.0) {
        vec3 lit = light * v_seen;
        sum += lit * vec3(0.72, 0.86, 1.15) * parts.y * exp(-abs(d.y) * 190.0) * exp(-abs(d.x) * 2.6);
        float turn = atan(d.y, d.x);
        float rays = pow(abs(cos(turn * 3.0 + 0.35)), 90.0) + 0.55 * pow(abs(cos(turn * 5.0 + 1.1)), 140.0);
        sum += lit * parts.z * rays * exp(-r * 9.0);
        if (parts.w > 0.0) {
            vec3 g = vec3(0.55, 0.85, 1.0) * ghost(p, -s * 0.38, 0.055) + vec3(1.0, 0.75, 0.5) * 0.8 * ghost(p, -s * 0.62, 0.028)
                   + vec3(0.5, 1.0, 0.75) * 0.55 * ghost(p, -s * 1.05, 0.105) + vec3(0.9, 0.6, 1.0) * 0.6 * ghost(p, s * 0.42, 0.040)
                   + vec3(0.6, 0.7, 1.0) * 0.35 * ghost(p, -s * 1.5, 0.17);
            sum += lit * parts.w * g;
        }
    }
    out_color = vec4(max(sum, vec3(0.0)), 1.0);
}
"""

WAVES = 8
# The composite with a lens in front of it. It takes the place of the two lines that read the picture and its glow.
LENS_READS = """    vec2 at = v_uv, side = vec2(size.y / size.x, 1.0);
    for (int i = 0; i < waves; i++) {
        vec2 d = (v_uv - wave[i].xy) / side;
        float r = length(d), x = (r - wave[i].z) / max(wave[i].w, 1e-4);
        if (abs(x) < 1.0 && r > 1e-4) {
            float k = 1.0 - x * x;
            at -= d / r * side * k * k * force[i];
        }
    }
    vec3 hdr = vec3(0.0);
    if (fringe > 0.0) {                  // a small rainbow of the picture: red furthest out
        vec2 out_ = (v_uv - 0.5) * dot(v_uv - 0.5, v_uv - 0.5) * fringe;
        vec3 all = vec3(0.0);
        for (int i = 0; i < 7; i++) {
            float t = float(i) / 3.0 - 1.0;
            vec3 w = max(1.0 - abs(vec3(t - 0.67, t, t + 0.67)) * 1.5, 0.0);
            hdr += w * texture(scene, at + out_ * t).rgb;
            all += w;
        }
        hdr /= all;
    } else hdr = texture(scene, at).rgb;
    hdr = (any(isnan(hdr)) || any(isinf(hdr))) ? vec3(0.0) : hdr;
    hdr += texture(bloom, at).rgb * bloom_strength + texture(glare, at).rgb;
"""
_PLAIN_READS = COMPOSITE_FS[COMPOSITE_FS.index("    vec3 hdr = texture(scene"):COMPOSITE_FS.index("    vec3 c = tonemap")]
LENS_FS = COMPOSITE_FS.replace(_PLAIN_READS, LENS_READS).replace("in vec2 v_uv;", f"""uniform sampler2D glare;
uniform int waves;
uniform vec4 wave[{WAVES}];         // middle (uv), how far it has come, how wide it is (in pictures' heights)
uniform float force[{WAVES}];       // how far it bends the picture
uniform float fringe;
in vec2 v_uv;""", 1)

class Focus(NamedTuple):
    """What the lens is set to, in metres from the eye: everything is sharp up to ``sharp``, and from ``soft`` on as soft as it gets,
    which is a circle of ``size`` picture heights. ``near`` and ``far`` are the camera's own. Whatever stands in front stays sharp."""

    sharp: float
    soft: float
    size: float = 0.008
    near: float = 0.1
    far: float = 100.0


LENS = ("glare", "waves", "fringe")    # the keys that put the lens in front


@dataclass
class Glare:
    """A light in the picture. ``at``: where, 0 to 1 across and up from the bottom left. ``light``: linear. Whatever wrote depth hides it."""

    at: tuple
    light: tuple
    shafts: float = 0.05
    streak: float = 0.05
    burst: float = 0.10
    ghosts: float = 0.006


@dataclass
class Wave:
    """A ring that bends the picture. Everything but ``at`` (as a ``Glare``'s) is in pictures' heights."""

    at: tuple
    radius: float
    wide: float = 0.05
    force: float = 0.02


DEFAULT_POST = {
    "bloom": 0.06,        # share of the blurred light added back
    "threshold": 1.0,     # linear luminance where glow starts (1.0 = brighter than white)
    "knee": 0.5,
    "radius": 1.0,
    "exposure": 1.0,
    "contrast": 1.0,
    "saturation": 1.0,
    "tint": (1.0, 1.0, 1.0),
    "vignette": 0.25,
    "focus": None,        # a ``Focus``: what lies behind it goes soft
    "tonemap": "aces",    # "aces" for lit scenes, "none" for pictures that are already final
}
LEVELS = 5            # bloom levels: 1/2 .. 1/32


@dataclass(frozen=True)
class Quality:
    """How much work a 3D picture may cost. Text and menus are always drawn at the window's full resolution."""

    lines: int             # the 3D picture's height in pixels at most; it is scaled up to the window
    msaa: int              # samples per pixel along edges
    ssao: bool             # soft shading in corners
    shadows: float         # share of the shadow maps' resolution
    reflections: float     # share of the reflections' resolution


QUALITIES = {
    "low": Quality(lines=600, msaa=2, ssao=False, shadows=0.5, reflections=0.5),
    "medium": Quality(lines=1080, msaa=4, ssao=True, shadows=0.5, reflections=0.75),
    "high": Quality(lines=1440, msaa=4, ssao=True, shadows=1.0, reflections=1.0),
}


class Frame:
    """HDR scene target plus the post chain that turns it into the final image."""

    def __init__(self, ctx, size, msaa: int = 4):
        self.ctx = ctx
        self.msaa = max(0, int(msaa))
        self.quality = QUALITIES["high"]
        self.out_size = None         # the finished picture's size, where it is not the target framebuffer's own
        self.post = dict(DEFAULT_POST)
        self.frame_no = 0
        self._vao_cache = {}
        self.prefilter = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=PREFILTER_FS)
        self.down = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=DOWN_FS)
        self.up = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=UP_FS)
        self.composite = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=COMPOSITE_FS)
        self.lens = self.glare = None    # programs and target of the lens, made when a game first asks for one
        self._glare_target = None
        self._apart = self._soften = self._soft_targets = None       # the same for depth of field
        self.size = (0, 0)
        self.resize(size)

    # ------------------------------------------------------------------ targets
    def resize(self, size) -> None:
        size = (max(1, int(size[0])), max(1, int(size[1])))
        if size == self.size:
            return
        self._release_targets()
        self.size = size
        ctx = self.ctx
        if self.msaa > 1:
            self._ms_color = ctx.renderbuffer(size, 4, samples=self.msaa, dtype="f2")
            self._ms_depth = ctx.depth_renderbuffer(size, samples=self.msaa)
            self.scene_fbo = ctx.framebuffer(color_attachments=[self._ms_color], depth_attachment=self._ms_depth)
        else:
            self._ms_color = self._ms_depth = None
        self.color = ctx.texture(size, 4, dtype="f2")
        self.color.filter = (ctx.LINEAR, ctx.LINEAR)
        self.color.repeat_x = self.color.repeat_y = False
        self.depth = ctx.depth_texture(size)
        self.depth.compare_func = ""     # (read as plain depths)
        self.depth.filter = (ctx.NEAREST, ctx.NEAREST)
        self.depth.repeat_x = self.depth.repeat_y = False
        self.resolved_fbo = ctx.framebuffer(color_attachments=[self.color], depth_attachment=self.depth)
        if self.msaa <= 1:
            self.scene_fbo = self.resolved_fbo
        self.downs, self.ups, self.down_fbos, self.up_fbos = [], [], [], []
        w, h = size
        for i in range(LEVELS):
            s = (max(1, w >> (i + 1)), max(1, h >> (i + 1)))
            t = ctx.texture(s, 3, dtype="f2")
            t.filter = (ctx.LINEAR, ctx.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.downs.append(t)
            self.down_fbos.append(ctx.framebuffer(color_attachments=[t]))
        for i in range(LEVELS - 1):
            s = self.downs[i].size
            t = ctx.texture(s, 3, dtype="f2")
            t.filter = (ctx.LINEAR, ctx.LINEAR)
            t.repeat_x = t.repeat_y = False
            self.ups.append(t)
            self.up_fbos.append(ctx.framebuffer(color_attachments=[t]))

    def _release_targets(self) -> None:
        for name in ("scene_fbo", "resolved_fbo", "_ms_color", "_ms_depth", "color", "depth"):
            obj = getattr(self, name, None)
            if obj is not None:
                obj.release()
                setattr(self, name, None)
        for group in ("down_fbos", "up_fbos", "downs", "ups"):
            for obj in getattr(self, group, []):
                obj.release()
        for obj in (*(self._glare_target or ()), *(self._soft_targets or ())):
            obj.release()
        self._glare_target = self._soft_targets = None

    # ------------------------------------------------------------------ frame
    def begin(self, clear=(0.0, 0.0, 0.0)) -> None:
        """Bind the scene target and clear it (``clear`` is linear RGB)."""
        fbo = self.scene_fbo
        fbo.use()
        self.ctx.viewport = (0, 0, *self.size)
        fbo.clear(clear[0], clear[1], clear[2], 1.0, depth=1.0)

    def _quad(self, prog):
        vao = self._vao_cache.get(id(prog))
        if vao is None:
            vao = self._vao_cache[id(prog)] = self.ctx.vertex_array(prog, [])
        vao.render(vertices=3)

    def end(self, target) -> None:
        """Resolve, run the post chain and draw the final image into ``target`` (a framebuffer)."""
        ctx = self.ctx
        if self.msaa > 1:
            ctx.copy_framebuffer(self.resolved_fbo, self.scene_fbo)
        ctx.disable(ctx.DEPTH_TEST | ctx.BLEND | ctx.CULL_FACE)
        p = self.post
        color = self._soft(p["focus"]) if p.get("focus") else self.color
        # bright pass
        self.down_fbos[0].use()
        ctx.viewport = (0, 0, *self.downs[0].size)
        color.use(0)
        self.prefilter["src"].value = 0
        self.prefilter["texel"].value = (1.0 / self.size[0], 1.0 / self.size[1])
        self.prefilter["threshold"].value = float(p["threshold"])
        self.prefilter["knee"].value = max(1e-3, float(p["knee"]))
        self._quad(self.prefilter)
        # downsamples
        for i in range(1, LEVELS):
            src = self.downs[i - 1]
            self.down_fbos[i].use()
            ctx.viewport = (0, 0, *self.downs[i].size)
            src.use(0)
            self.down["src"].value = 0
            self.down["texel"].value = (1.0 / src.size[0], 1.0 / src.size[1])
            self._quad(self.down)
        # upsamples: each level adds the wider glow from the level below
        for i in range(LEVELS - 2, -1, -1):
            low = self.downs[LEVELS - 1] if i == LEVELS - 2 else self.ups[i + 1]
            self.up_fbos[i].use()
            ctx.viewport = (0, 0, *self.ups[i].size)
            low.use(0)
            self.downs[i].use(1)
            self.up["low"].value = 0
            self.up["same"].value = 1
            self.up["texel"].value = (1.0 / low.size[0], 1.0 / low.size[1])
            self.up["radius"].value = float(p["radius"])
            self._quad(self.up)
        # composite
        c = self._put_lens_on(p) if any(p.get(k) for k in LENS) else self.composite
        target.use()
        ctx.viewport = (0, 0, *(self.out_size or target.size))
        color.use(0)
        self.ups[0].use(1)
        c["scene"].value = 0
        c["bloom"].value = 1
        c["bloom_strength"].value = float(p["bloom"])
        c["exposure"].value = float(p["exposure"])
        c["contrast"].value = float(p["contrast"])
        c["saturation"].value = float(p["saturation"])
        c["tint"].value = tuple(float(v) for v in p["tint"])
        c["vignette"].value = float(p["vignette"])
        c["size"].value = (float(self.size[0]), float(self.size[1]))
        c["frame_no"].value = float(self.frame_no % 4096)
        c["tonemap"].value = 0 if p.get("tonemap", "aces") == "none" else 1
        self._quad(c)
        self.frame_no += 1

    def _soft(self, focus: Focus):
        """The scene with its background out of focus: a texture to go on with."""
        ctx = self.ctx
        if self._soften is None:
            self._apart = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=APART_FS)
            self._soften = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=SOFT_FS)
        if self._soft_targets is None:
            half = ctx.texture((max(1, self.size[0] // 2), max(1, self.size[1] // 2)), 4, dtype="f2")
            full = ctx.texture(self.size, 4, dtype="f2")
            for t in (half, full):
                t.repeat_x = t.repeat_y = False
            self._soft_targets = (half, full, ctx.framebuffer([half]), ctx.framebuffer([full]))
        half, full, to_half, to_full = self._soft_targets
        self.color.use(0)
        self.depth.use(1)
        for prog, fbo, t in ((self._apart, to_half, half), (self._soften, to_full, full)):
            fbo.use()
            ctx.viewport = (0, 0, *t.size)
            prog["scene"].value, prog["depth_tex"].value = 0, 1
            prog["planes"].value, prog["focus"].value = (focus.near, focus.far), (focus.sharp, focus.soft, focus.size)
            if prog is self._soften:
                half.build_mipmaps()
                half.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
                half.use(2)
                prog["apart"].value = 2
            self._quad(prog)
        return full

    def _put_lens_on(self, p: dict):
        """The composite with a lens, ready to use: its light in the glare target, its waves and its fringe set."""
        ctx = self.ctx
        if self.lens is None:
            self.lens = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=LENS_FS)
            self.glare = ctx.program(vertex_shader=GLARE_VS, fragment_shader=GLARE_FS)
        if self._glare_target is None:
            size = max(1, self.size[0] // 2), max(1, self.size[1] // 2)
            tex = ctx.texture(size, 3, dtype="f2")
            tex.filter = (ctx.LINEAR, ctx.LINEAR)
            tex.repeat_x = tex.repeat_y = False
            self._glare_target = ctx.framebuffer(color_attachments=[tex]), tex
        fbo, tex = self._glare_target
        fbo.use()
        ctx.viewport = (0, 0, *tex.size)
        glare = p.get("glare")
        if glare:
            g = self.glare
            self.depth.use(0)
            g["depth_tex"].value = 0
            g["at"].value = tuple(float(v) for v in glare.at)
            g["size"].value = (float(self.size[0]), float(self.size[1]))
            g["light"].value = tuple(float(v) for v in glare.light)
            g["parts"].value = (float(glare.shafts), float(glare.streak), float(glare.burst), float(glare.ghosts))
            g["steps"].value = 36 if self.quality.ssao else 20
            self._quad(g)
        else:
            fbo.clear(0.0, 0.0, 0.0, 1.0)
        c = self.lens
        waves = list(p.get("waves") or ())[-WAVES:]
        idle = [(0.0, 0.0, 0.0, 1.0)] * (WAVES - len(waves))
        c["waves"].value = len(waves)
        c["wave"].value = [*((float(w.at[0]), float(w.at[1]), float(w.radius), float(w.wide)) for w in waves), *idle]
        c["force"].value = [*(float(w.force) for w in waves), *(0.0,) * len(idle)]
        c["fringe"].value = float(p.get("fringe") or 0.0)
        tex.use(2)
        c["glare"].value = 2
        return c

    def release(self) -> None:
        self._release_targets()
        for vao in self._vao_cache.values():
            vao.release()
        for prog in (self.prefilter, self.down, self.up, self.composite, self.lens, self.glare, self._apart, self._soften):
            if prog is not None:
                prog.release()


def pack_floats(*values) -> bytes:
    return struct.pack(f"{len(values)}f", *values)
