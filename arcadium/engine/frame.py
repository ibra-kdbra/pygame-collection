"""The frame: an HDR, multisampled scene target and the post-processing chain.

Scenes draw into a 16-bit float target with 4x MSAA, in linear light, so bright
things can be brighter than white. ``end()`` resolves the samples and runs:

    bright pass (1/2, soft knee, firefly-safe) -> 4 downsamples to 1/32
    -> tent upsamples back to 1/2 -> composite

The composite adds the bloom, applies exposure, filmic tone mapping (ACES fit),
grading (contrast, saturation, tint), a vignette, then encodes to sRGB with a
little dither so gradients never band.
"""

from __future__ import annotations

import struct
from dataclasses import dataclass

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
        # bright pass
        self.down_fbos[0].use()
        ctx.viewport = (0, 0, *self.downs[0].size)
        self.color.use(0)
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
        target.use()
        ctx.viewport = (0, 0, *(self.out_size or target.size))
        self.color.use(0)
        self.ups[0].use(1)
        c = self.composite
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

    def release(self) -> None:
        self._release_targets()
        for vao in self._vao_cache.values():
            vao.release()
        for prog in (self.prefilter, self.down, self.up, self.composite):
            prog.release()


def pack_floats(*values) -> bytes:
    return struct.pack(f"{len(values)}f", *values)
