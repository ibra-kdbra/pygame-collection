"""Fire that has a body: balls of it that roll and tear as they burn out, flames from engines, bolts, and trails of light.

A ball of fire is no picture on a card: each pixel looks through it step by step, through noise that boils, glows where it is
hot and leaves soot where it has burnt out. The rest are cards that turn about their own length to face the eye, with noise
running along them. All of one frame is drawn in a few calls, whatever there is of it.

    blaze = Blaze(ctx, volume)                           # volume: a cosmos.NoiseVolume, or None for halos and trails alone
    blaze.clear()                                        # each frame
    blaze.halo(at, radius, light, shade)
    blaze.ball(at, radius, age, seed, hot, cool)
    blaze.flame(at, way, width, hot, cool)
    blaze.bolt(at, way, width, hot, cool)
    blaze.trail(points, width, light, eye)
    renderer.draw_extra(blaze)

Places are in metres, light is linear, ``age`` runs from 0 to 1.
"""

from __future__ import annotations

import numpy as np

from .cosmos import NOISE, _set
from .renderer3d import FRAME_BLOCK, VERSION

F32 = np.float32

BALL_VS = VERSION + FRAME_BLOCK + """
in vec4 in_ball;             // its middle and radius
in vec4 in_state;            // age, seed, how bright, how much soot
in vec4 in_hot;              // colour where it is hot, and how fast it boils
in vec4 in_cool;             // ... and where it is not; how many metres nearer than its middle the card stands
out vec3 v_at;
out vec2 v_uv;
flat out vec4 v_ball;
flat out vec4 v_state;
flat out vec4 v_hot;
flat out vec4 v_cool;
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
    vec3 right = vec3(view[0][0], view[1][0], view[2][0]), up = vec3(view[0][1], view[1][1], view[2][1]);
    vec3 to = normalize(camera.xyz - in_ball.xyz);
    vec3 p = in_ball.xyz + to * in_cool.w + (right * corner.x + up * corner.y) * in_ball.w * 1.02;
    v_at = p;
    v_uv = corner;
    v_ball = in_ball;
    v_state = in_state;
    v_hot = in_hot;
    v_cool = in_cool;
    gl_Position = view_proj * vec4(p, 1.0);
}
"""
BALL_FS = VERSION + FRAME_BLOCK + NOISE + """
in vec3 v_at;
flat in vec4 v_ball;
flat in vec4 v_state;
flat in vec4 v_hot;
flat in vec4 v_cool;
uniform int steps;
out vec4 out_color;
void main() {
    vec3 rd = normalize(v_at - camera.xyz);
    vec3 m = (camera.xyz - v_ball.xyz) / v_ball.w;
    float b = dot(m, rd), disc = b * b - dot(m, m) + 1.0;
    if (disc <= 0.0) discard;
    float half_ = sqrt(disc), t = -b - half_;
    float dt = 2.0 * half_ / float(steps);
    t += dt * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    float age = v_state.x, left = 1.0;
    float grown = 1.0 - pow(1.0 - age, 3.5);
    float front = mix(0.30, 0.68, grown), hollow = age * 1.25 - 0.45;
    vec3 seed = vec3(v_state.y, v_state.y * 1.7, v_state.y * 0.6);
    vec3 sum = vec3(0.0);
    float swell = 3.1 / (0.75 + 0.55 * grown + 0.25 * age);          // it grows, and what is on it grows with it
    for (int i = 0; i < steps; i++) {
        vec3 p = m + rd * t;
        t += dt;
        float r = length(p);
        vec3 q = p * swell + seed + vec3(0.0, age, age * 0.6) * v_hot.w;
        vec4 n = noised(q);
        vec3 bent = q + n.xyz * 0.16;
        float billow = 0.42 - abs(noise(bent * 1.9 + 3.0)) * 1.5, small = 0.38 - abs(noise(bent * 4.3 + 1.7)) * 1.5;
        float rag = n.w * 0.55 + billow * 0.55 + small * 0.30;
        float d = smoothstep(0.0, 0.16, front - r + rag * (0.13 + 0.26 * grown));
        d *= smoothstep(hollow - 0.10, hollow + 0.22, r + rag * 0.45);
        d *= smoothstep(1.0, 0.84, r);
        if (d <= 0.002) continue;
        float heat = clamp(1.28 - 1.35 * age + (front - r) * 0.55 + (rag - 0.12) * 1.25, 0.0, 1.5);   // the billows are hot, the folds between them are not
        vec3 glow = mix(v_cool.rgb, v_hot.rgb, smoothstep(0.62, 1.25, heat)) * heat * heat;
        float a = 1.0 - exp(-d * dt * 11.0);
        sum += left * a * glow;
        left *= 1.0 - a;
    }
    float off = 1.0 - half_ * half_;                                  // how far from the middle it is looked at, squared
    float flash = exp(-age * 24.0) * exp(-off * 5.0) * half_ * half_ * half_;       // it begins with nothing but light
    float fade = smoothstep(1.0, 0.40, age);
    out_color = vec4((sum * fade + v_hot.rgb * flash * 2.0) * v_state.z, (1.0 - left) * v_state.w * smoothstep(1.0, 0.30, age));
}
"""

HALO_FS = VERSION + """
in vec2 v_uv;
flat in vec4 v_state;
flat in vec4 v_hot;
out vec4 out_color;
void main() {
    float r = min(dot(v_uv, v_uv), 1.0), soft = (1.0 - r) * (1.0 - r);
    out_color = vec4(v_hot.rgb * soft * exp(-r * 2.0), v_state.w * soft);
}
"""

CARD_VS = VERSION + FRAME_BLOCK + """
in vec4 in_from;             // where it starts, and its half width
in vec4 in_along;            // which way and how far it goes; w: 0 a flame, 1 a bolt
in vec4 in_hot;              // light where it is hot; w: a number of its own
in vec4 in_cool;
out vec2 v_uv;
flat out float v_kind;
flat out vec4 v_hot;
flat out vec4 v_cool;
flat out float v_long;       // how many times as long as it is wide
void main() {
    vec2 k = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1) * 2.0 - 1.0);
    vec3 mid = in_from.xyz + in_along.xyz * 0.5;
    vec3 side = normalize(cross(in_along.xyz, camera.xyz - mid) + vec3(0.0, 0.0, 1e-6));
    vec3 p = in_from.xyz + in_along.xyz * k.x + side * k.y * in_from.w;
    v_uv = k;
    v_kind = in_along.w;
    v_hot = in_hot;
    v_cool = in_cool;
    v_long = length(in_along.xyz) / max(2.0 * in_from.w, 1e-4);
    gl_Position = view_proj * vec4(p, 1.0);
}
"""
CARD_FS = VERSION + NOISE + """
in vec2 v_uv;
flat in float v_kind;
flat in vec4 v_hot;
flat in vec4 v_cool;
flat in float v_long;
uniform float time;
out vec4 out_color;
void main() {
    float x = v_uv.x, y = v_uv.y;
    vec3 c;
    if (v_kind < 0.5) {                  // a flame: thin where it leaves the nozzle, then full, then torn to a point
        float run = time * 13.0;
        vec3 q = vec3(x * v_long * 1.5 - run, y * 1.5, v_hot.w * 3.7);
        float tear = noise(q) * 0.6 + noise(q * 2.3 + 1.0) * 0.4;
        float wide = (0.30 + 0.62 * smoothstep(0.0, 0.22, x)) * pow(max(1.0 - x, 0.0), 0.60) + 0.02;
        float r = abs(y + tear * 0.20 * x) / (wide * (1.0 + 0.35 * tear * x));
        float body = exp(-r * r * 2.6) * smoothstep(1.0, 0.45, x + tear * 0.30 * x) * smoothstep(0.0, 0.05, x);
        float core = exp(-r * r * 13.0) * pow(max(1.0 - x * 1.25, 0.0), 1.4);
        float knots = pow(0.5 + 0.5 * cos(x * v_long * 5.2 - 0.6), 5.0) * core;       // the shocks an engine makes in thin air
        c = v_cool.rgb * body * (1.0 - 0.55 * x) + v_hot.rgb * (core * 1.1 + knots * 1.5);
        c *= smoothstep(1.0, 0.86, abs(y));
    } else {                             // a bolt: x runs from the end of its tail to its head
        float head = smoothstep(1.0, 0.93, x), tail = pow(x, 2.6);
        float r = abs(y);
        float core = exp(-r * r * 60.0 / (0.35 + 0.65 * x)) * head * tail;
        float halo = exp(-r * r * 7.0) * smoothstep(1.0, 0.72, x) * pow(x, 3.4) * smoothstep(1.0, 0.8, r);
        c = v_hot.rgb * core + v_cool.rgb * halo;
    }
    out_color = vec4(max(c, vec3(0.0)), 0.0);
}
"""

TRAIL_VS = VERSION + FRAME_BLOCK + """
in vec3 in_pos;
in vec4 in_light;            // linear, and how far across it is (-1 to 1)
out vec4 v_light;
void main() {
    v_light = in_light;
    gl_Position = view_proj * vec4(in_pos, 1.0);
}
"""
TRAIL_FS = VERSION + """
in vec4 v_light;
out vec4 out_color;
void main() {
    float a = v_light.w;
    out_color = vec4(v_light.rgb * (exp(-a * a * 5.0) - 0.0067) * 1.007, 0.0);
}
"""


class _Cards:
    """Instances of one card, 16 numbers each."""

    def __init__(self, ctx, vs, fs, names):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=vs, fragment_shader=fs)
        self.room = 0
        self.names = names
        self.buffer = self.vao = None

    def draw(self, rows) -> None:
        ctx, n = self.ctx, len(rows)
        if n > self.room:
            for thing in (self.vao, self.buffer):
                if thing is not None:
                    thing.release()
            self.room = max(16, n * 2)
            self.buffer = ctx.buffer(reserve=self.room * 64, dynamic=True)
            self.vao = ctx.vertex_array(self.prog, [(self.buffer, "4f 4f 4f 4f/i", *self.names)])
        self.buffer.write(np.asarray(rows, F32).tobytes())
        self.vao.render(ctx.TRIANGLE_STRIP, vertices=4, instances=n)

    def release(self) -> None:
        for thing in (self.vao, self.buffer, self.prog):
            if thing is not None:
                thing.release()


class Blaze:
    """See the module. ``steps``: how closely a ball of fire is looked through. Making it uses no OpenGL: ``upload`` does, or the
    first frame there is anything to paint in."""

    def __init__(self, ctx, volume):
        self.ctx, self.volume = ctx, volume
        self.fire: _Cards | None = None
        self.cards = self.halos = self.trail_prog = self._trail = None
        self.steps, self.time = 32, 0.0
        self.clear()

    @property
    def uploaded(self) -> bool:
        return self.fire is not None

    def upload(self) -> None:
        """Make its programs now, if they aren't yet."""
        if self.fire is None:
            ctx = self.ctx
            self.trail_prog = ctx.program(vertex_shader=TRAIL_VS, fragment_shader=TRAIL_FS)
            self.halos = _Cards(ctx, BALL_VS, HALO_FS, ("in_ball", "in_state", "in_hot", "in_cool"))
            self.cards = _Cards(ctx, CARD_VS, CARD_FS, ("in_from", "in_along", "in_hot", "in_cool"))
            self.fire = _Cards(ctx, BALL_VS, BALL_FS, ("in_ball", "in_state", "in_hot", "in_cool"))

    def clear(self, time: float = 0.0) -> None:
        self.time = time
        self.balls, self.flames, self.trails, self.soft = [], [], [], []

    # ------------------------------------------------------------------ what there is
    def halo(self, at, radius: float, light, shade: float = 0.0, behind: float = 0.0) -> None:
        """A soft round light, ``behind`` metres behind something, on a ground it darkens by ``shade`` first: whatever is before it
        stands out from the dark and from the bright."""
        self.soft.append((*at, radius, 0.0, 0.0, 1.0, shade, *light[:3], 0.0, 0.0, 0.0, 0.0, -behind))

    def ball(self, at, radius: float, age: float, seed: float, hot, cool, bright: float = 1.0, soot: float = 0.5, boil: float = 1.3) -> None:
        """A burst of fire, ``radius`` metres at its widest. ``soot``: how far it hides what is behind it as it burns out."""
        self.balls.append((*at, radius, age, seed, bright, soot, *hot[:3], boil, *cool[:3], radius))

    def flame(self, at, way, width: float, hot, cool, seed: float = 0.0) -> None:
        """A jet from ``at``, as long as ``way`` is, ``width`` metres across at its widest."""
        self.flames.append((*at, width / 2, *way[:3], 0.0, *hot[:3], seed, *cool[:3], 0.0))

    def bolt(self, at, way, width: float, hot, cool) -> None:
        """A shot whose head is at ``at``, drawn out behind it along ``way`` (from tail to head). ``width``: of its glow."""
        self.flames.append((*(a - w for a, w in zip(at, way, strict=True)), width / 2, *way[:3], 1.0, *hot[:3], 0.0, *cool[:3], 0.0))

    def trail(self, points, width, light, eye) -> None:
        """A ribbon of light through ``points`` (N x 3), as wide (metres) and as bright (linear, N x 3) at each as it says."""
        p = np.asarray(points, np.float64)
        if len(p) < 2:
            return
        way = np.gradient(p, axis=0)
        side = np.cross(way, np.asarray(eye, np.float64) - p)
        side /= np.maximum(np.linalg.norm(side, axis=1, keepdims=True), 1e-9)
        half = np.broadcast_to(np.asarray(width, np.float64), len(p))[:, None] / 2
        light = np.broadcast_to(np.asarray(light, np.float64), (len(p), 3))
        rows = np.empty((len(p), 2, 7), F32)
        rows[:, 0, :3], rows[:, 1, :3] = p - side * half, p + side * half
        rows[:, :, 3:6] = light[:, None]
        rows[:, 0, 6], rows[:, 1, 6] = -1.0, 1.0
        k = np.arange(len(p) - 1)[:, None] * 2 + np.array((0, 1, 2, 2, 1, 3))
        self.trails.append(rows.reshape(-1, 7)[k.reshape(-1)])

    # ------------------------------------------------------------------ the picture
    def paint(self, renderer, mirrored: bool = False) -> None:
        """Called by the renderer with its frame's view bound, adding light."""
        ctx = self.ctx
        if not (self.balls or self.flames or self.trails or self.soft):
            return
        self.upload()
        if self.volume is not None:
            self.volume.use(0)
        if self.soft:
            ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
            self.halos.draw(self.soft)
            ctx.blend_func = ctx.ONE, ctx.ONE
        if self.trails:
            data = np.concatenate(self.trails).tobytes()
            if self._trail is None or self._trail[0].size < len(data):
                for thing in reversed(self._trail or ()):
                    thing.release()
                buffer = ctx.buffer(reserve=max(len(data) * 2, 4096), dynamic=True)
                self._trail = buffer, ctx.vertex_array(self.trail_prog, [(buffer, "3f 4f", "in_pos", "in_light")])
            self._trail[0].write(data)
            self._trail[1].render(ctx.TRIANGLES, vertices=len(data) // 28)
        if self.flames:
            _set(self.cards.prog, "noise_vol", 0)
            _set(self.cards.prog, "time", float(self.time % 512.0))
            self.cards.draw(self.flames)
        if self.balls:
            _set(self.fire.prog, "noise_vol", 0)
            _set(self.fire.prog, "steps", int(self.steps if renderer.quality.ssao else max(8, self.steps * 5 // 8)))
            ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
            self.fire.draw(self.balls)
            ctx.blend_func = ctx.ONE, ctx.ONE

    def release(self) -> None:
        for thing in (self.fire, self.cards, self.halos, *reversed(self._trail or ()), self.trail_prog):
            if thing is not None:
                thing.release()
        self.fire = self.cards = self.halos = self.trail_prog = self._trail = None
