"""GPU particles: spawned, simulated and drawn entirely on the graphics card.

A ring buffer holds up to ``capacity`` particles. ``emit()`` runs a compute
shader that writes a burst of new particles with randomised position, speed,
life, size, spin and colour; ``update()`` moves every particle (gravity, drag
towards the wind, curl-noise turbulence); ``draw()`` renders them as instanced
quads straight from the same buffer. Python only sends a handful of numbers per
burst, so tens of thousands of particles cost almost nothing on the CPU.

Shapes: ``glow`` (soft light), ``dot`` (crisp disc), ``spark`` (streak along
its velocity), ``shard`` (spinning square) and ``smoke`` (soft noisy puff).
``additive`` blends between light that adds up (1) and paint that covers (0).
Colours are sRGB 0-255; ``intensity`` above 1 makes particles bloom.
"""

from __future__ import annotations

import math

VERSION = "#version 430\n"
GROUP = 256
FLOATS = 24                     # six vec4 per particle

STRUCT = """
struct Particle {
    vec4 p0;   // x, y, vx, vy
    vec4 p1;   // age, life, size, end size
    vec4 c0;   // colour at birth (linear, times intensity), alpha
    vec4 c1;   // colour at death
    vec4 m0;   // rotation, spin, drag, gravity scale
    vec4 m1;   // shape, additive, seed, stretch
};
layout (std430, binding = 0) buffer Particles { Particle ps[]; };

float hash(float n) { return fract(sin(n) * 43758.5453123); }
"""

SPAWN = VERSION + f"layout (local_size_x = {GROUP}) in;\n" + STRUCT + """
uniform uint head;
uniform uint count;
uniform uint capacity;
uniform float seed;
uniform vec2 pos;
uniform vec2 area;            // half size of the spawn box, or radius (x) of the disc
uniform int area_disc;
uniform float angle;
uniform float spread;
uniform vec2 speed;
uniform vec2 life;
uniform vec2 size;
uniform float grow;
uniform vec4 color0;
uniform vec4 color1;
uniform float shade;          // random brightness variation
uniform vec2 spin;
uniform float drag;
uniform float gravity;
uniform float shape;
uniform float additive;
uniform float stretch;
uniform vec2 inherit;         // velocity added to every particle (moving emitters)

float rnd(uint i, float k) { return hash(float(i) * 12.9898 + seed * 78.233 + k * 37.719); }

void main() {
    uint i = gl_GlobalInvocationID.x;
    if (i >= count) return;
    uint idx = (head + i) % capacity;
    vec2 at = pos;
    if (area_disc == 1) {
        float a = rnd(i, 1.0) * 6.2831853;
        at += vec2(cos(a), sin(a)) * area.x * sqrt(rnd(i, 2.0));
    } else {
        at += (vec2(rnd(i, 1.0), rnd(i, 2.0)) * 2.0 - 1.0) * area;
    }
    float dir = angle + (rnd(i, 3.0) - 0.5) * spread;
    float sp = mix(speed.x, speed.y, rnd(i, 4.0));
    float s0 = mix(size.x, size.y, rnd(i, 5.0));
    float b = 1.0 + (rnd(i, 6.0) * 2.0 - 1.0) * shade;
    Particle p;
    p.p0 = vec4(at, vec2(cos(dir), sin(dir)) * sp + inherit);
    p.p1 = vec4(0.0, mix(life.x, life.y, rnd(i, 7.0)), s0, s0 * grow);
    p.c0 = vec4(color0.rgb * b, color0.a);
    p.c1 = vec4(color1.rgb * b, color1.a);
    p.m0 = vec4(rnd(i, 8.0) * 6.2831853, mix(spin.x, spin.y, rnd(i, 9.0)), drag, gravity);
    p.m1 = vec4(shape, additive, rnd(i, 10.0), stretch);
    ps[idx] = p;
}
"""

UPDATE = VERSION + f"layout (local_size_x = {GROUP}) in;\n" + STRUCT + """
uniform uint capacity;
uniform float dt;
uniform float time;
uniform vec2 gravity;
uniform vec2 wind;
uniform float turbulence;
uniform float turbulence_scale;

float noise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    vec2 u = f * f * (3.0 - 2.0 * f);
    float a = hash(dot(i, vec2(1.0, 57.0)));
    float b = hash(dot(i + vec2(1.0, 0.0), vec2(1.0, 57.0)));
    float c = hash(dot(i + vec2(0.0, 1.0), vec2(1.0, 57.0)));
    float d = hash(dot(i + vec2(1.0, 1.0), vec2(1.0, 57.0)));
    return mix(mix(a, b, u.x), mix(c, d, u.x), u.y);
}

vec2 curl(vec2 p) {
    const float e = 0.1;
    float n1 = noise(p + vec2(0.0, e)), n2 = noise(p - vec2(0.0, e));
    float n3 = noise(p + vec2(e, 0.0)), n4 = noise(p - vec2(e, 0.0));
    return vec2(n1 - n2, n4 - n3) / (2.0 * e);
}

void main() {
    uint idx = gl_GlobalInvocationID.x;
    if (idx >= capacity) return;
    Particle p = ps[idx];
    if (p.p1.x >= p.p1.y) return;
    vec2 v = p.p0.zw + gravity * p.m0.w * dt;
    if (turbulence > 0.0) {
        v += curl(p.p0.xy * turbulence_scale + vec2(time * 0.3, p.m1.z * 7.0)) * turbulence * dt;
    }
    v = wind + (v - wind) * exp(-p.m0.z * dt);
    p.p0.xy += v * dt;
    p.p0.zw = v;
    p.m0.x += p.m0.y * dt;
    p.p1.x += dt;
    ps[idx] = p;
}
"""

DRAW_VS = VERSION + """
layout (location = 0) in vec4 p0;
layout (location = 1) in vec4 p1;
layout (location = 2) in vec4 c0;
layout (location = 3) in vec4 c1;
layout (location = 4) in vec4 m0;
layout (location = 5) in vec4 m1;
uniform vec2 viewport;
uniform vec3 view;            // offset x, offset y, zoom
out vec2 v_local;             // -1..1 across the quad
flat out vec4 v_color;
flat out vec4 v_info;         // shape, additive, seed, life fraction
flat out vec2 v_px;           // quad half size in screen pixels

void main() {
    if (p1.x >= p1.y) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);          // dead: outside the screen
        return;
    }
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    float t = clamp(p1.x / max(p1.y, 1e-4), 0.0, 1.0);
    float size = mix(p1.z, p1.w, t);
    int shape = int(m1.x + 0.5);
    vec2 half_size = vec2(size);
    float rot = m0.x;
    if (shape == 2) {                                   // spark: stretched along the velocity
        float speed = length(p0.zw);
        half_size = vec2(size + speed * m1.w, size * 0.5);
        rot = atan(p0.w, p0.z);
    } else if (shape == 0 || shape == 1 || shape == 4) {
        rot = shape == 4 ? m0.x : 0.0;
    }
    vec2 local = corner * half_size;
    float c = cos(rot), s = sin(rot);
    vec2 pos = p0.xy + vec2(local.x * c - local.y * s, local.x * s + local.y * c);
    pos = (pos - view.xy) * view.z;
    gl_Position = vec4(pos / viewport * 2.0 - 1.0, 0.0, 1.0);
    gl_Position.y = -gl_Position.y;
    v_local = corner;
    v_color = mix(c0, c1, t);
    v_info = vec4(m1.x, m1.y, m1.z, t);
    v_px = half_size * view.z;
}
"""

DRAW_FS = VERSION + """
in vec2 v_local;
flat in vec4 v_color;
flat in vec4 v_info;
flat in vec2 v_px;
out vec4 out_color;

float hash2(vec2 p) { return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453); }
float vnoise(vec2 x) {
    vec2 i = floor(x), f = fract(x);
    vec2 u = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash2(i), hash2(i + vec2(1, 0)), u.x), mix(hash2(i + vec2(0, 1)), hash2(i + vec2(1, 1)), u.x), u.y);
}

void main() {
    int shape = int(v_info.x + 0.5);
    float r = length(v_local);
    float a;
    if (shape == 0) {                                   // glow: soft gaussian light
        a = max(exp(-r * r * 4.0) - 0.0183, 0.0) / 0.9817;
    } else if (shape == 1) {                            // dot: crisp disc
        a = clamp((1.0 - r) * v_px.x + 0.5, 0.0, 1.0);
    } else if (shape == 2) {                            // spark: capsule with a hot core
        vec2 p = v_local * v_px;
        p.x -= clamp(p.x, -(v_px.x - v_px.y), v_px.x - v_px.y);
        float d = length(p) / max(v_px.y, 1e-3);
        a = clamp(1.0 - d, 0.0, 1.0);
        a = a * a * (1.0 + 2.0 * a);
    } else if (shape == 3) {                            // shard: square with clean edges
        vec2 q = abs(v_local) * v_px;
        float d = max(q.x - v_px.x, q.y - v_px.y) + 0.0;
        a = clamp(0.5 - (d + 1.0), 0.0, 1.0);
    } else {                                            // smoke: soft, noisy, fades in
        float n = vnoise(v_local * 2.3 + v_info.z * 31.0) * 0.6 + vnoise(v_local * 5.1 + v_info.z * 17.0) * 0.4;
        a = smoothstep(1.0, 0.15, r + (n - 0.5) * 0.45);
        a *= smoothstep(0.0, 0.12, v_info.w);
    }
    a *= v_color.a;
    out_color = vec4(v_color.rgb * a, a * (1.0 - v_info.y));
}
"""

SHAPES = {"glow": 0, "dot": 1, "spark": 2, "shard": 3, "smoke": 4}


def _linear(c, intensity: float = 1.0) -> tuple[float, float, float]:
    def ch(v: float) -> float:
        v /= 255.0
        return v / 12.92 if v <= 0.04045 else ((v + 0.055) / 1.055) ** 2.4
    return (ch(c[0]) * intensity, ch(c[1]) * intensity, ch(c[2]) * intensity)


def _pair(v) -> tuple[float, float]:
    if isinstance(v, (int, float)):
        return (float(v), float(v))
    return (float(v[0]), float(v[1]))


class Particles:
    """A pool of GPU particles. Emit bursts, update once per frame, draw into the HDR scene."""

    def __init__(self, ctx, capacity: int = 65536):
        self.ctx = ctx
        self.capacity = int(capacity)
        self.buffer = ctx.buffer(reserve=self.capacity * FLOATS * 4)
        self.buffer.clear()
        self.spawn = ctx.compute_shader(SPAWN)
        self.step = ctx.compute_shader(UPDATE)
        self.prog = ctx.program(vertex_shader=DRAW_VS, fragment_shader=DRAW_FS)
        self.vao = ctx.vertex_array(self.prog, [(self.buffer, "4f 4f 4f 4f 4f 4f/i",
                                                 "p0", "p1", "c0", "c1", "m0", "m1")])
        self.head = 0
        self.time = 0.0
        self._seed = 0.0
        self.spawn["capacity"].value = self.capacity
        self.step["capacity"].value = self.capacity

    def emit(self, count: int, pos, *, area=0.0, disc: bool = False, angle: float = -math.pi / 2,
             spread: float = math.tau, speed=(0.0, 100.0), life=(0.5, 1.0), size=(4.0, 8.0), grow: float = 1.0,
             color=(255, 255, 255), color_end=None, alpha: float = 1.0, alpha_end: float = 0.0,
             intensity: float = 1.0, intensity_end=None, shade: float = 0.0, shape: str = "glow",
             additive: float = 1.0, drag: float = 0.0, gravity: float = 1.0, spin=(0.0, 0.0),
             stretch: float = 0.0, velocity=(0.0, 0.0)) -> None:
        """Add ``count`` particles at ``pos`` (pixels). Ranges are (min, max) pairs or single values.

        ``angle`` and ``spread`` (radians) aim the burst; ``area`` spreads the start
        points over a box (half size) or a disc (``disc=True``, radius).
        ``grow`` scales the size by the end of life; ``stretch`` lengthens sparks with speed.
        """
        count = min(int(count), self.capacity)
        if count <= 0:
            return
        sp = self.spawn
        self._seed = (self._seed + 1.618034) % 1000.0
        ax, ay = _pair(area)
        if disc:
            ay = ax
        end = color if color_end is None else color_end
        i1 = intensity if intensity_end is None else intensity_end
        sp["head"].value = self.head
        sp["count"].value = count
        sp["seed"].value = self._seed
        sp["pos"].value = (float(pos[0]), float(pos[1]))
        sp["area"].value = (ax, ay)
        sp["area_disc"].value = 1 if disc else 0
        sp["angle"].value = float(angle)
        sp["spread"].value = float(spread)
        sp["speed"].value = _pair(speed)
        sp["life"].value = _pair(life)
        sp["size"].value = _pair(size)
        sp["grow"].value = float(grow)
        sp["color0"].value = (*_linear(color, intensity), float(alpha))
        sp["color1"].value = (*_linear(end, i1), float(alpha_end))
        sp["shade"].value = float(shade)
        sp["spin"].value = _pair(spin)
        sp["drag"].value = float(drag)
        sp["gravity"].value = float(gravity)
        sp["shape"].value = float(SHAPES[shape])
        sp["additive"].value = float(additive)
        sp["stretch"].value = float(stretch)
        sp["inherit"].value = (float(velocity[0]), float(velocity[1]))
        self.buffer.bind_to_storage_buffer(0)
        sp.run((count + GROUP - 1) // GROUP)
        self.ctx.memory_barrier()        # the next step must see these particles, not what was there before
        self.head = (self.head + count) % self.capacity

    def update(self, dt: float, gravity=(0.0, 600.0), wind=(0.0, 0.0), turbulence: float = 0.0,
               turbulence_scale: float = 0.01) -> None:
        """Advance every particle by ``dt`` seconds."""
        dt = max(0.0, min(float(dt), 0.1))
        self.time += dt
        st = self.step
        st["dt"].value = dt
        st["time"].value = self.time
        st["gravity"].value = (float(gravity[0]), float(gravity[1]))
        st["wind"].value = (float(wind[0]), float(wind[1]))
        st["turbulence"].value = float(turbulence)
        st["turbulence_scale"].value = float(turbulence_scale)
        self.buffer.bind_to_storage_buffer(0)
        st.run((self.capacity + GROUP - 1) // GROUP)
        self.ctx.memory_barrier()

    def draw(self, fbo, size, offset=(0.0, 0.0), zoom: float = 1.0) -> None:
        """Draw into ``fbo`` (normally the frame's HDR scene). ``offset``/``zoom`` map world to screen."""
        ctx = self.ctx
        fbo.use()
        ctx.viewport = (0, 0, int(size[0]), int(size[1]))
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
        self.prog["viewport"].value = (float(size[0]), float(size[1]))
        self.prog["view"].value = (float(offset[0]), float(offset[1]), float(zoom))
        self.vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4, instances=self.capacity)

    def clear(self) -> None:
        """Remove every particle."""
        self.buffer.clear()
        self.head = 0

    def alive(self) -> int:
        """How many particles are alive (reads the buffer back: for tests and tools, not every frame)."""
        import numpy as np

        self.ctx.memory_barrier()
        data = np.frombuffer(self.buffer.read(), np.float32).reshape(-1, FLOATS)
        return int(np.count_nonzero(data[:, 4] < data[:, 5]))

    def positions(self):
        """Positions of the living particles as an N x 2 array (tests and tools)."""
        import numpy as np

        self.ctx.memory_barrier()
        data = np.frombuffer(self.buffer.read(), np.float32).reshape(-1, FLOATS)
        return data[data[:, 4] < data[:, 5]][:, 0:2].copy()

    def release(self) -> None:
        for obj in (self.vao, self.buffer, self.spawn, self.step, self.prog):
            obj.release()
