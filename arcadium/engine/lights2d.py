"""2D lighting: normal-mapped sprites, coloured point and spot lights, soft shadows.

A lit 2D scene is drawn into three layers with the canvas:

* ``albedo``: the scene's colours (linear light);
* ``normals``: normal maps for bumpy surfaces (flat where nothing is drawn);
* ``occluders``: shapes that block light.

``render()`` then turns the occluders into a distance field (jump flooding on
the GPU), and lights the scene into the HDR frame: an ambient pass, then one
additive pass per light with normal-mapped shading and soft shadows traced
through the distance field. Shadow edges sharpen near the caster and soften
with distance.

``view`` sets how occluders take light: ``"side"`` (platformers) lights a band
of ``penetration`` pixels on the faces that see a light; ``"top"`` (top-down
games) lights their tops all over while they still cast shadows.

    with lighting.albedo(canvas): ...      # draw the scene
    with lighting.normals(canvas): ...     # canvas.image(normal_tex, ..., normal_map=True)
    with lighting.occluders(canvas): ...   # walls, crates, characters
    lighting.render(frame.scene_fbo, [Light(400, 300, 350, (255, 190, 120), 3.0)])

Emissive things (flames, screens, particles) are drawn into the frame after.
"""

from __future__ import annotations

import math
from contextlib import contextmanager
from dataclasses import dataclass
from struct import pack

VERSION = "#version 430\n"

FULLSCREEN_VS = VERSION + """
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

JFA_INIT_FS = VERSION + """
uniform sampler2D mask;
out vec2 seed;
void main() {
    ivec2 c = ivec2(gl_FragCoord.xy);
    seed = texelFetch(mask, c, 0).r > 0.5 ? vec2(c) : vec2(-1.0e6);
}
"""

JFA_STEP_FS = VERSION + """
uniform sampler2D src;
uniform int jump;
out vec2 seed;
void main() {
    ivec2 c = ivec2(gl_FragCoord.xy);
    ivec2 size = textureSize(src, 0);
    vec2 best = vec2(-1.0e6);
    float best_d = 1.0e12;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            ivec2 q = c + ivec2(x, y) * jump;
            if (q.x < 0 || q.y < 0 || q.x >= size.x || q.y >= size.y) continue;
            vec2 s = texelFetch(src, q, 0).xy;
            if (s.x < -1.0e5) continue;
            vec2 d = s - vec2(c);
            float dd = dot(d, d);
            if (dd < best_d) { best_d = dd; best = s; }
        }
    }
    seed = best;
}
"""

JFA_DIST_FS = VERSION + """
uniform sampler2D src;
uniform float to_pixels;      // screen pixels per field texel
out float dist;
void main() {
    ivec2 c = ivec2(gl_FragCoord.xy);
    vec2 s = texelFetch(src, c, 0).xy;
    dist = s.x < -1.0e5 ? 1.0e4 : length(s - vec2(c)) * to_pixels;
}
"""

AMBIENT_FS = VERSION + """
uniform sampler2D albedo;
uniform sampler2D normals;
uniform vec3 ambient;         // linear, from above
uniform vec3 ground;          // linear, from below (bounce)
uniform vec2 size;
out vec4 out_color;
void main() {
    vec2 uv = gl_FragCoord.xy / size;
    vec4 a = texture(albedo, uv);
    vec3 n = normalize(texture(normals, uv).xyz * 2.0 - 1.0);
    vec3 amb = mix(ground, ambient, n.y * 0.25 + 0.75);
    out_color = vec4(a.rgb * amb, a.a);
}
"""

LIGHT_VS = VERSION + """
layout (location = 0) in vec4 l0;     // x, y, radius, height
layout (location = 1) in vec4 l1;     // linear colour times intensity, shadow sharpness
layout (location = 2) in vec4 l2;     // cone direction, cone half-width, cone softness, shadows on
uniform vec2 size;
flat out vec4 v_l0;
flat out vec4 v_l1;
flat out vec4 v_l2;
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    vec2 pos = l0.xy + corner * (l0.z + 2.0);
    gl_Position = vec4(pos / size * 2.0 - 1.0, 0.0, 1.0);
    gl_Position.y = -gl_Position.y;
    v_l0 = l0;
    v_l1 = l1;
    v_l2 = l2;
}
"""

LIGHT_FS = VERSION + """
uniform sampler2D albedo;
uniform sampler2D normals;
uniform sampler2D field;      // distance to the nearest occluder, in screen pixels
uniform sampler2D mask;       // occluder coverage
uniform vec2 size;
uniform float texel;          // one field texel in screen pixels
uniform float penetration;    // how deep light reaches into a lit wall
uniform int tops;             // 1: occluders are seen from above and lit all over
flat in vec4 v_l0;
flat in vec4 v_l1;
flat in vec4 v_l2;
out vec4 out_color;

vec2 to_uv(vec2 p) { return vec2(p.x, size.y - p.y) / size; }

float shadow(vec2 p, vec2 light, float k) {
    vec2 dir = light - p;
    float total = length(dir);
    if (total < 1.0) return 1.0;
    dir /= total;
    float t = texel;
    if (texture(mask, to_uv(p)).r > 0.5) {               // a wall: walk out towards the light
        if (tops == 1) return 1.0;
        float stride = max(penetration / 12.0, 0.5);
        int i = 0;
        for (; i < 12; i++) {
            t += stride;
            if (texture(mask, to_uv(p + dir * t)).r < 0.5) break;
        }
        if (i == 12) return 0.0;
        t += texel;
    }
    float start = t;
    float res = 1.0;
    for (int i = 0; i < 64; i++) {
        if (t >= total) break;
        float h = texture(field, to_uv(p + dir * t)).r;
        if (h < texel * 0.5) return 0.0;
        res = min(res, k * h / max(t - start + texel, 1.0));
        t += max(h, texel);
    }
    res = clamp(res, 0.0, 1.0);
    return res * res * (3.0 - 2.0 * res);
}

void main() {
    vec2 uv = gl_FragCoord.xy / size;
    vec4 a = texture(albedo, uv);
    if (a.a < 0.002) discard;
    vec2 p = vec2(gl_FragCoord.x, size.y - gl_FragCoord.y);     // y-down screen pixels
    vec2 d = v_l0.xy - p;
    float dist = length(d);
    float x = dist / v_l0.z;
    if (x >= 1.0) discard;
    float att = (1.0 - x * x);
    att = att * att / (1.0 + 3.0 * x * x);
    if (v_l2.y < 3.14) {                                          // spot light
        float ang = abs(atan(-d.y, -d.x) - v_l2.x);
        ang = min(ang, 6.2831853 - ang);
        att *= 1.0 - smoothstep(v_l2.y - v_l2.z, v_l2.y, ang);
        if (att <= 0.0) discard;
    }
    vec3 L = normalize(vec3(d.x, -d.y, v_l0.w));
    vec3 N = normalize(texture(normals, uv).xyz * 2.0 - 1.0);
    float ndl = max(dot(N, L), 0.0);
    float sh = v_l2.w > 0.5 ? shadow(p, v_l0.xy, v_l1.w) : 1.0;
    out_color = vec4(a.rgb * v_l1.rgb * (att * ndl * sh), 0.0);
}
"""


def _linear(c) -> tuple[float, float, float]:
    def ch(v: float) -> float:
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (ch(c[0]), ch(c[1]), ch(c[2]))


@dataclass
class Light:
    """A point light (or a spot light when ``cone`` is set), in screen pixels.

    ``height`` lifts the light above the scene: low lights rake across normal
    maps, high ones light them flat. ``sharpness`` sets how crisp shadows are
    (2 soft, 16 hard). ``cone`` is (direction, half-width, edge softness) in radians.
    """

    x: float
    y: float
    radius: float = 300.0
    color: tuple = (255, 255, 255)
    intensity: float = 1.0
    height: float = 120.0
    sharpness: float = 6.0
    shadows: bool = True
    cone: tuple | None = None

    def pack(self) -> bytes:
        r, g, b = _linear(self.color)
        k = self.intensity
        if self.cone is None:
            cone = (0.0, math.pi * 2, 0.0)
        else:
            cone = (float(self.cone[0]), float(self.cone[1]), float(self.cone[2]) if len(self.cone) > 2 else 0.2)
        return pack("12f", self.x, self.y, self.radius, self.height, r * k, g * k, b * k, self.sharpness,
                    cone[0], cone[1], cone[2], 1.0 if self.shadows else 0.0)


class Lighting2D:
    """The albedo, normal and occluder layers of a lit 2D scene, and the passes that light it."""

    def __init__(self, ctx, size, shadow_scale: float = 0.5):
        self.ctx = ctx
        self.shadow_scale = float(shadow_scale)
        self.penetration = 32.0
        self.view = "side"
        self.jfa_init = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=JFA_INIT_FS)
        self.jfa_step = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=JFA_STEP_FS)
        self.jfa_dist = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=JFA_DIST_FS)
        self.ambient_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=AMBIENT_FS)
        self.light_prog = ctx.program(vertex_shader=LIGHT_VS, fragment_shader=LIGHT_FS)
        self.light_capacity = 64
        self.light_buffer = ctx.buffer(reserve=self.light_capacity * 48, dynamic=True)
        self._light_vao()
        self._empty = {p: ctx.vertex_array(p, []) for p in (self.jfa_init, self.jfa_step, self.jfa_dist,
                                                               self.ambient_prog)}
        self.size = (0, 0)
        self.resize(size)

    def _light_vao(self) -> None:
        self.light_vao = self.ctx.vertex_array(self.light_prog, [(self.light_buffer, "4f 4f 4f/i", "l0", "l1", "l2")])

    # ------------------------------------------------------------------ targets
    def resize(self, size) -> None:
        size = (max(1, int(size[0])), max(1, int(size[1])))
        if size == self.size:
            return
        self._release_targets()
        self.size = size
        ctx = self.ctx
        self.albedo_tex = ctx.texture(size, 4, dtype="f2")
        self.normal_tex = ctx.texture(size, 4)
        for t in (self.albedo_tex, self.normal_tex):
            t.filter = (ctx.NEAREST, ctx.NEAREST)
            t.repeat_x = t.repeat_y = False
        self.albedo_fbo = ctx.framebuffer(color_attachments=[self.albedo_tex])
        self.normal_fbo = ctx.framebuffer(color_attachments=[self.normal_tex])
        ss = (max(1, round(size[0] * self.shadow_scale)), max(1, round(size[1] * self.shadow_scale)))
        self.field_size = ss
        self.mask_tex = ctx.texture(ss, 1)
        self.mask_tex.filter = (ctx.LINEAR, ctx.LINEAR)
        self.mask_tex.repeat_x = self.mask_tex.repeat_y = False
        self.mask_fbo = ctx.framebuffer(color_attachments=[self.mask_tex])
        self.seeds = []
        for _ in range(2):
            t = ctx.texture(ss, 2, dtype="f4")
            t.filter = (ctx.NEAREST, ctx.NEAREST)
            self.seeds.append((t, ctx.framebuffer(color_attachments=[t])))
        self.field_tex = ctx.texture(ss, 1, dtype="f2")
        self.field_tex.filter = (ctx.LINEAR, ctx.LINEAR)
        self.field_tex.repeat_x = self.field_tex.repeat_y = False
        self.field_fbo = ctx.framebuffer(color_attachments=[self.field_tex])

    def _release_targets(self) -> None:
        for name in ("albedo_fbo", "normal_fbo", "mask_fbo", "field_fbo", "albedo_tex", "normal_tex", "mask_tex",
                     "field_tex"):
            obj = getattr(self, name, None)
            if obj is not None:
                obj.release()
        for t, f in getattr(self, "seeds", []):
            f.release()
            t.release()

    # ------------------------------------------------------------------ layers
    @contextmanager
    def albedo(self, canvas, clear=(0.0, 0.0, 0.0, 0.0)):
        """Draw the scene's colours (the canvas works in linear light here)."""
        self.albedo_fbo.clear(*clear)
        canvas.begin(self.albedo_fbo, self.size, linear=True)
        try:
            yield canvas
        finally:
            canvas.end()

    @contextmanager
    def normals(self, canvas):
        """Draw normal maps (``normal_map=True``) or flat colour (128, 128, 255) for flat surfaces."""
        self.normal_fbo.clear(0.5, 0.5, 1.0, 0.0)
        canvas.begin(self.normal_fbo, self.size, linear=False)
        try:
            yield canvas
        finally:
            canvas.end()

    @contextmanager
    def occluders(self, canvas):
        """Draw anything that blocks light, in any colour, in screen pixels."""
        self.mask_fbo.clear(0.0)
        canvas.begin(self.mask_fbo, self.field_size, linear=False, scale=self.shadow_scale)
        try:
            yield canvas
        finally:
            canvas.end()

    # ------------------------------------------------------------------ passes
    def _build_field(self) -> None:
        ctx = self.ctx
        ctx.disable(ctx.BLEND | ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.viewport = (0, 0, *self.field_size)
        (t0, f0), (t1, f1) = self.seeds
        f0.use()
        self.mask_tex.use(0)
        self.jfa_init["mask"].value = 0
        self._empty[self.jfa_init].render(vertices=3)
        jump = 1
        while jump * 2 < max(self.field_size):
            jump *= 2
        src, dst = (t0, f0), (t1, f1)
        while jump >= 1:
            dst[1].use()
            src[0].use(0)
            self.jfa_step["src"].value = 0
            self.jfa_step["jump"].value = jump
            self._empty[self.jfa_step].render(vertices=3)
            src, dst = dst, src
            jump //= 2
        self.field_fbo.use()
        src[0].use(0)
        self.jfa_dist["src"].value = 0
        self.jfa_dist["to_pixels"].value = 1.0 / self.shadow_scale
        self._empty[self.jfa_dist].render(vertices=3)

    def render(self, target, lights, ambient=(70, 78, 104), ambient_intensity: float = 1.0, ground=None) -> None:
        """Light the scene into ``target`` (the frame's scene framebuffer, same size).

        ``ambient`` (sRGB colour times ``ambient_intensity``) is the fill light every
        surface gets from above; ``ground`` (default: half of it) is the bounce from below.
        """
        ctx = self.ctx
        lights = list(lights)
        if any(lt.shadows for lt in lights):
            self._build_field()
        target.use()
        ctx.viewport = (0, 0, *self.size)
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
        amb = tuple(c * ambient_intensity for c in _linear(ambient))
        gnd = tuple(c * 0.5 for c in amb) if ground is None else tuple(c * ambient_intensity for c in _linear(ground))
        self.albedo_tex.use(0)
        self.normal_tex.use(1)
        ap = self.ambient_prog
        ap["albedo"].value = 0
        ap["normals"].value = 1
        ap["ambient"].value = amb
        ap["ground"].value = gnd
        ap["size"].value = (float(self.size[0]), float(self.size[1]))
        self._empty[ap].render(vertices=3)
        if not lights:
            return
        if len(lights) > self.light_capacity:
            while self.light_capacity < len(lights):
                self.light_capacity *= 2
            self.light_vao.release()
            self.light_buffer.release()
            self.light_buffer = ctx.buffer(reserve=self.light_capacity * 48, dynamic=True)
            self._light_vao()
        self.light_buffer.write(b"".join(lt.pack() for lt in lights))
        ctx.blend_func = ctx.ONE, ctx.ONE
        self.field_tex.use(2)
        self.mask_tex.use(3)
        lp = self.light_prog
        lp["albedo"].value = 0
        lp["normals"].value = 1
        lp["field"].value = 2
        lp["mask"].value = 3
        lp["size"].value = (float(self.size[0]), float(self.size[1]))
        lp["texel"].value = 1.0 / self.shadow_scale
        lp["penetration"].value = float(self.penetration)
        lp["tops"].value = 1 if self.view == "top" else 0
        self.light_vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4, instances=len(lights))
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA

    def release(self) -> None:
        self._release_targets()
        for vao in self._empty.values():
            vao.release()
        self.light_vao.release()
        self.light_buffer.release()
        for p in (self.jfa_init, self.jfa_step, self.jfa_dist, self.ambient_prog, self.light_prog):
            p.release()
