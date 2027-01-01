"""Soap bubbles: a film a few hundred millionths of a millimetre thick, round air and whatever is in it.

Each pixel follows its ray into a ball and out again and looks at the film twice. What the film throws back is the scene's own
surroundings, upright on the near side and upside down on the far one, in the colours that light of that film's thickness has: it is
thinnest on top, and it flows. So no two look alike, and none looks like a ball of glass.

    film = Bubbles(ctx)
    film.clear()                                         # each frame
    film.put(places, radii, colours)                     # N x 3, metres; linear colours
    renderer.draw_extra(film)

``colours``' fourth number is how much body a bubble has: 0 is clear water and soap, 1 as good as coloured glass. ``burst`` (0 to 1) is how
far its film has torn, from the side it was hit on. Bubbles also leave their depth behind, so that what blurs the distance leaves
them alone. They are drawn in the order they are given: nothing sorts them.
"""

from __future__ import annotations

import numpy as np

from .renderer3d import COMMON, FRAME_BLOCK, VERSION, _write

F32 = np.float32

VS = VERSION + FRAME_BLOCK + """
in vec4 in_ball;             // its middle and radius
in vec4 in_colour;           // linear, and how much body
in vec4 in_state;            // a number of its own, how far it has burst, how bright, how many metres of film flow past in a second
in vec4 in_tear;             // where it tears first, seen from its middle; w: how much it is stretched upwards (0: round)
out vec3 v_at;
flat out vec4 v_ball;
flat out vec4 v_colour;
flat out vec4 v_state;
flat out vec4 v_tear;
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
    vec3 to = normalize(camera.xyz - in_ball.xyz);
    vec3 right = normalize(cross(vec3(0.0, 1.0, 0.0), to)), up = cross(to, right);
    vec3 p = in_ball.xyz + to * in_ball.w + (right * corner.x + up * corner.y) * in_ball.w * (1.06 + abs(in_tear.w));
    v_at = p;
    v_ball = in_ball;
    v_colour = in_colour;
    v_state = in_state;
    v_tear = in_tear;
    gl_Position = view_proj * vec4(p, 1.0);
}
"""

HIT = """
in vec3 v_at;
flat in vec4 v_ball;
flat in vec4 v_colour;
flat in vec4 v_state;
flat in vec4 v_tear;
vec3 high() { return vec3(1.0, 1.0 / (1.0 + v_tear.w), 1.0); }                 // a stretched ball is a round one in a stretched world
bool hit(out vec3 rd, out vec3 n, out vec3 far, out float edge) {
    rd = normalize(v_at - camera.xyz);
    vec3 m = (camera.xyz - v_ball.xyz) / v_ball.w * high(), d = normalize(rd * high());
    float b = dot(m, d), disc = b * b - dot(m, m) + 1.0;
    float r = sqrt(max(1.0 - disc, 0.0));
    float w = fwidth(r);
    edge = 1.0 - smoothstep(1.0 - 1.5 * w, 1.0, r);
    if (disc <= 0.0) return false;
    float h = sqrt(disc);
    n = m + d * (-b - h);
    far = m + d * (-b + h);
    return true;
}
float wander(vec3 p) {
    float t = v_state.x * 17.0;
    return sin(p.x * 3.1 + t + 1.7 * sin(p.y * 2.3 + t * 0.7)) + 0.6 * sin(p.y * 5.3 - p.z * 4.1 + t * 1.9 + 1.3 * sin(p.x * 3.7)) + 0.35 * sin(p.z * 9.7 + p.x * 7.3 + t * 2.3);
}
float torn(vec3 n) {                                                          // how far from a hole's edge: below 0 there is no film left
    return 1.0 - v_state.y * 2.6 - dot(n, v_tear.xyz) + 0.10 * wander(n * 2.0) * min(1.0, v_state.y * 6.0);
}
"""

FS = VERSION + FRAME_BLOCK + COMMON + HIT + """
uniform sampler2D around;
uniform vec4 lamp_at[4];     // where a lamp is; w: how sharp its image
uniform vec3 lamp_light[4];
uniform int lamp_count;
out vec4 out_color;

vec3 colours_of(float cosine, float nanometres) {                             // what a film this thick throws back: red, green and blue
    float inside = sqrt(1.0 - (1.0 - cosine * cosine) / 1.77);
    vec3 phase = 4.0 * PI * 1.33 * nanometres * inside / vec3(640.0, 540.0, 455.0);
    return 0.5 - 0.5 * cos(phase);
}
vec3 seen(vec3 d) {
    vec3 c = textureLod(around, env_uv(d), 0.0).rgb * sun_color.w;
    c += sun_color.rgb * pow(max(dot(d, sun_dir.xyz), 0.0), 900.0) * 3.0 * sun_dir.w;
    for (int i = 0; i < lamp_count; i++) c += lamp_light[i] * pow(max(dot(d, normalize(lamp_at[i].xyz - v_ball.xyz)), 0.0), lamp_at[i].w);
    return c;
}
vec3 side(vec3 n, vec3 rd, float facing, out float thrown, out vec3 film) {
    float flow = camera.w * v_state.w;
    float thick = 360.0 - 210.0 * n.y + 95.0 * wander(n + vec3(0.0, -flow, flow * 0.4));
    thrown = 0.04 + 0.96 * pow(1.0 - facing, 5.0);
    film = mix(vec3(0.5), colours_of(facing, max(thick, 20.0)), 0.92);
    return seen(reflect(rd, n)) * film * (thrown * 2.6);
}
void main() {
    vec3 rd, n, far;
    float edge;
    if (!hit(rd, n, far, edge)) discard;
    float here = torn(n), there = torn(far);
    float a = smoothstep(0.0, 0.05, here), b = smoothstep(0.0, 0.05, there);
    vec3 nn = normalize(n * high()), nf = normalize(far * high());
    float facing = clamp(-dot(rd, nn), 0.0, 1.0), k1, k2;
    vec3 near, back;
    vec3 light = side(nn, rd, facing, k1, near) * a + side(-nf, rd, clamp(dot(rd, nf), 0.0, 1.0), k2, back) * 0.75 * b;
    float body = v_colour.a, rim = pow(1.0 - facing, 1.7);
    float veil = body * (0.26 + 0.64 * rim) * (0.5 * a + 0.5 * b);
    vec3 glow = sh_eval(-rd) * 0.35 * sun_color.w + sh_eval(nn) * 0.65 * sun_color.w;
    vec3 tint = v_colour.rgb * (glow * 0.9 + v_state.z * (0.35 + 0.65 * (1.0 - facing)) * (0.75 + 0.25 * nn.y));
    vec3 swirl = near * a + back * b * 0.7;                                   // its colours show on the body too, and most towards the rim
    light += tint * veil * 1.35 * (0.62 + 0.45 * swirl) + swirl * (0.02 + 0.16 * rim) * (glow + v_state.z * 0.35);
    if (v_state.y > 0.0) light += (v_colour.rgb + 0.35) * v_state.z * 2.2 * (smoothstep(0.10, 0.0, abs(here - 0.03)) * step(0.0, here) + 0.6 * smoothstep(0.10, 0.0, abs(there - 0.03)) * step(0.0, there));      // the film gathers where it draws back
    float cover = clamp(veil + 0.5 * (k1 * a + k2 * b), 0.0, 1.0);
    vec3 p = v_ball.xyz + n * v_ball.w;
    out_color = vec4(apply_fog(light, p, 1e9) * edge, cover * edge);
}
"""

DEPTH_FS = VERSION + FRAME_BLOCK + HIT + """
out vec4 out_color;
void main() {
    vec3 rd, n, far;
    float edge;
    if (!hit(rd, n, far, edge) || v_state.y > 0.3) discard;
    vec4 q = view_proj * vec4(v_ball.xyz + n * v_ball.w / high(), 1.0);
    gl_FragDepth = q.z / q.w * 0.5 + 0.5;
    out_color = vec4(0.0);
}
"""


class Bubbles:
    """See the module. ``lamps``: (place, linear light, how sharp) of up to four lamps that the film mirrors."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.deep = ctx.program(vertex_shader=VS, fragment_shader=DEPTH_FS)
        self.buffer = ctx.buffer(reserve=64 * 256, dynamic=True)
        self._vaos()
        self.lamps: list = []
        self.rows: list = []

    def _vaos(self) -> None:
        layout = [(self.buffer, "4f 4f 4f 4f/i", "in_ball", "in_colour", "in_state", "in_tear")]
        self.vao, self.deep_vao = (self.ctx.vertex_array(p, layout, skip_errors=True) for p in (self.prog, self.deep))

    def clear(self) -> None:
        self.rows = []

    def put(self, places, radii, colours, seeds=0.0, burst=0.0, glow=1.0, flow=0.10, tear=(0.0, 1.0, 0.0), stretch=0.0) -> None:
        """One or many of them. ``glow``: light of their own colour; ``flow``: how quickly the film runs; ``tear``: where they burst first."""
        p = np.asarray(places, F32).reshape(-1, 3)
        rows = np.empty((len(p), 16), F32)
        rows[:, :3] = p
        for i, v in ((3, radii), (8, seeds), (9, burst), (10, glow), (11, flow), (15, stretch)):
            rows[:, i] = v
        rows[:, 4:8] = colours
        rows[:, 12:15] = tear
        self.rows.append(rows)

    def paint(self, renderer, mirrored: bool = False) -> None:
        if not self.rows:
            return
        ctx, rows = self.ctx, np.concatenate(self.rows)
        if rows.nbytes > self.buffer.size:
            for thing in (self.vao, self.deep_vao, self.buffer):
                thing.release()
            self.buffer = ctx.buffer(reserve=rows.nbytes * 2, dynamic=True)
            self._vaos()
        self.buffer.write(rows.tobytes())
        renderer.env.background.use(0)
        p, lamps = self.prog, self.lamps[:4]
        none = [(0.0, 0.0, 0.0)] * (4 - len(lamps))
        p["around"].value, p["lamp_count"].value = 0, len(lamps)
        p["lamp_at"].value = [(*map(float, at), float(k)) for at, _c, k in lamps] + [(*v, 1.0) for v in none]
        p["lamp_light"].value = [tuple(map(float, c)) for _at, c, _k in lamps] + none
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
        self.vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4, instances=len(rows))
        if not mirrored:
            _write(ctx.fbo, colour=False, depth=True)
            self.deep_vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4, instances=len(rows))
            _write(ctx.fbo, colour=True, depth=False)
        ctx.blend_func = ctx.ONE, ctx.ONE

    def release(self) -> None:
        for thing in (self.vao, self.deep_vao, self.buffer, self.prog, self.deep):
            thing.release()
