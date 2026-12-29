"""Deep space behind a scene: worlds with their air, clouds and rings, a far sun, stars and glowing gas.

Everything is worked out for each pixel on the graphics card, so it is as sharp in a 4K window as in a small one, and nothing has
to be painted beforehand but the gas, once for each place:

    volume = NoiseVolume(ctx)                            # one for all
    space = Cosmos(ctx, volume)
    gas = Gas(ctx, volume, GasLook(colours=...))         # and then gas.bake(...) until gas.ready
    space.show(planet, gas=gas, star=star)
    renderer.backdrop = space                            # after begin(); instead of the environment's own sky

A ``Planet`` is a real ball somewhere in the scene, lit by the scene's own sun; its rings throw their shadow on it and stand in
its own. What it is made of (``KINDS``) comes out of noise that never repeats: bands and storms of gas, ice with its cracks,
crust with fire under it, seas and land under clouds. Detail is added until it would be finer than a pixel, and no further.
Whatever is drawn afterwards is hidden behind the ball, as behind any other solid thing.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from . import mesh
from .renderer3d import FRAME_BLOCK, FULLSCREEN_VS, VERSION

F32 = np.float32
KINDS = ("giant", "frozen", "molten", "living")
CELLS, SIDE = 8, 64                      # the noise repeats after so many of its waves; texels along each side of its picture


def noise_block(seed: int = 5) -> np.ndarray:
    """Smooth noise in a cube that tiles in every direction: SIDE x SIDE x SIDE x 4, its slopes along x, y and z (for each wave)
    and its height, about -1 to 1."""
    rng = np.random.default_rng(seed)
    g = rng.normal(size=(CELLS, CELLS, CELLS, 3))
    g /= np.linalg.norm(g, axis=-1, keepdims=True)
    t = np.arange(SIDE) / SIDE * CELLS
    i, f = np.floor(t).astype(int), t % 1.0
    u = f * f * f * (f * (f * 6 - 15) + 10)
    out = np.zeros((SIDE, SIDE, SIDE))
    for a in (0, 1):                                  # z, y, x
        for b in (0, 1):
            for c in (0, 1):
                k = g[(i + a) % CELLS][:, (i + b) % CELLS][:, :, (i + c) % CELLS]
                dot = k[..., 0] * (f - c)[None, None, :] + k[..., 1] * (f - b)[None, :, None] + k[..., 2] * (f - a)[:, None, None]
                w = [(u if s else 1 - u) for s in (a, b, c)]
                out += dot * w[0][:, None, None] * w[1][None, :, None] * w[2][None, None, :]
    out *= 1.45
    step = CELLS / SIDE * 2
    slope = [(np.roll(out, -1, axis) - np.roll(out, 1, axis)) / step for axis in (2, 1, 0)]
    return np.stack([*slope, out], axis=-1).astype(F32)


class NoiseVolume:
    """The noise everything here is made from, on the graphics card. The block itself can be made on any thread."""

    def __init__(self, ctx, block: np.ndarray | None = None, seed: int = 5):
        self.block = noise_block(seed) if block is None else block
        self.ctx, self.gl = ctx, None

    @property
    def uploaded(self) -> bool:
        return self.gl is not None

    def upload(self) -> None:
        """Send it to the graphics card now, if it isn't there yet."""
        if self.gl is None:
            ctx = self.ctx
            self.gl = ctx.texture3d((SIDE,) * 3, 4, self.block.astype(np.float16).tobytes(), dtype="f2")
            self.gl.filter = (ctx.LINEAR, ctx.LINEAR)
            self.gl.repeat_x = self.gl.repeat_y = self.gl.repeat_z = True

    def use(self, unit: int) -> None:
        self.upload()
        self.gl.use(unit)

    def release(self) -> None:
        if self.gl is not None:
            self.gl.release()
            self.gl = None


NOISE = """
uniform sampler3D noise_vol;         // slopes along x, y, z and height, tiling every 8 waves

vec4 noised(vec3 p) { return textureLod(noise_vol, p * 0.125, 0.0); }
float noise(vec3 p) { return textureLod(noise_vol, p * 0.125, 0.0).w; }

const mat3 TWIST = mat3(0.00, 0.80, 0.60, -0.80, 0.36, -0.48, -0.60, -0.48, 0.64);

// layers of noise, each finer and fainter, down to details of ``fine`` (as a share of a wave at p's own scale)
float fbm(vec3 p, int layers, float fall, float fine) {
    float sum = 0.0, k = 1.0, all = 0.0, scale = 1.0;
    for (int i = 0; i < layers; i++) {
        float seen = 1.0 - smoothstep(0.22, 0.6, fine * scale);
        if (seen <= 0.0) break;
        sum += k * seen * noise(p);
        all += k;
        p = TWIST * p * 2.03 + 3.7;
        scale *= 2.03;
        k *= fall;
    }
    return sum / max(all, 1e-4);
}

// the same with its slopes: xyz, height
vec4 fbm_slopes(vec3 p, int layers, float fall, float fine) {
    vec4 sum = vec4(0.0);
    float k = 1.0, all = 0.0, scale = 1.0;
    mat3 back = mat3(1.0);
    for (int i = 0; i < layers; i++) {
        float seen = 1.0 - smoothstep(0.22, 0.6, fine * scale);
        if (seen <= 0.0) break;
        vec4 n = noised(p);
        sum.w += k * seen * n.w;
        sum.xyz += k * seen * (back * n.xyz) * scale;
        all += k;
        p = TWIST * p * 2.03 + 3.7;
        back = back * transpose(TWIST);
        scale *= 2.03;
        k *= fall;
    }
    return sum / max(all, 1e-4);
}

float hash1(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * 0.1031);
    q += dot(q, q.yzx + 33.33);
    return fract((q.x + q.y) * q.z);
}
vec3 hash3(vec2 p) {
    vec3 q = fract(vec3(p.xyx) * vec3(0.1031, 0.1030, 0.0973));
    q += dot(q, q.yxz + 33.33);
    return fract((q.xxy + q.yzz) * q.zyx);
}
"""

# What a world is made of. q: a place on it, a unit vector in its own terms (y: its north pole); fine: a pixel's width there.
SURFACES = {
    "giant": """
void surface(vec3 q, float fine, inout Skin s) {
    // everything drifts along its parallels, neighbours at different speeds
    vec3 p = q;
    float lat = q.y;
    // storms wind up the gas about them
    float eye = 0.0, wall = 0.0;
    for (int i = 0; i < 4; i++) {
        vec4 st = storms[i];
        if (st.w == 0.0) continue;
        vec3 c = st.xyz;
        vec3 d = p - c;
        vec3 east = normalize(cross(vec3(0.0, 1.0, 0.0), c));
        vec3 north = cross(c, east);
        vec2 e = vec2(dot(d, east), dot(d, north) * storm_shape.x) / abs(st.w);
        float r = length(e);
        if (r > 4.0 || dot(p, c) < 0.0) continue;
        float turn = storm_shape.y * exp(-r * r * 0.55) * sign(st.w);
        float cs = cos(turn), sn = sin(turn);
        vec2 f = vec2(cs * e.x - sn * e.y, sn * e.x + cs * e.y);
        p = normalize(p + (east * (f.x - e.x) + north * (f.y - e.y) / storm_shape.x) * abs(st.w));
        eye = max(eye, exp(-r * r * 2.2));
        wall = max(wall, exp(-pow((r - 1.0) * 2.4, 2.0)));
    }
    // and eddies fold it, large ones first, each stretched along its way round
    vec3 squash = vec3(1.0, storm_shape.z, 1.0);
    float k = flow.x, f = flow.y;
    float fold = 0.0;
    for (int i = 0; i < 7; i++) {
        if (f * fine > 0.5) break;
        vec4 n = noised(p * squash * f + float(i) * 1.7 + seed + vec3(0.0, time * 0.004 * float(i), 0.0));
        p = normalize(p + cross(p, n.xyz * squash) * k);
        fold += n.w * k * f;
        k *= flow.z;
        f *= 1.9;
    }
    float grain = fbm(p * vec3(9.0, 60.0, 9.0) * flow.w + seed, 5, 0.6, fine * 60.0 * flow.w);
    float at = p.y * 0.5 + 0.5 + grain * 0.006;
    vec3 c = textureLod(ramp, vec2(at, 0.25), 0.0).rgb;
    c *= 1.0 + 0.30 * grain + 0.35 * fold;
    c = mix(c, storm_colour, clamp(eye * 0.85 + wall * 0.25, 0.0, 1.0));
    s.albedo = c;
    s.rough = 1.0;
    float lines = pow(clamp(1.0 - abs(fold * 1.6 + grain * 0.5), 0.0, 1.0), 14.0);
    s.glow = glow_colour * lines * smoothstep(0.0, 0.5, noise(p * 2.3 + 4.0) + 0.2);
    // cloud tops stand a little proud of the gaps between them
    float e = max(fine, 0.0016) * 1.5;
    s.slope = vec3(0.0);
    s.height = grain * 0.5 + fold * 0.5;
}
""",
    "frozen": """
// how far it is to the nearest line where noise is nought, in waves
float line_to(vec4 n) { return abs(n.w) / max(length(n.xyz), 0.35); }

void surface(vec3 q, float fine, inout Skin s) {
    vec4 land = fbm_slopes(q * 1.7 + seed, 9, 0.56, fine * 1.7);
    float broad = noise(q * 1.1 + seed + 9.0);
    vec3 bend = noised(q * 2.1 + seed + 3.0).xyz * 0.10;
    float tone = clamp(land.w * 0.9 + 0.5 + broad * 0.25, 0.0, 1.0);
    vec3 c = textureLod(ramp, vec2(tone, 0.25), 0.0).rgb;
    vec3 slope = land.xyz * 1.7 * 0.40;
    // the ice has broken along arcs that go half round the world: a dark seam between two ridges, the oldest widest
    float stain = 0.0;
    vec3 bent = q + noised(q * 1.6 + seed).xyz * 0.035 + noised(q * 5.0 + seed).xyz * 0.007;
    for (int i = 0; i < 30; i++) {
        vec3 h = hash3(vec2(float(i) * 3.7 + seed.x, 7.1));
        float up = h.x * 2.0 - 1.0, turn = h.y * 6.2832;
        vec3 way = vec3(sqrt(1.0 - up * up) * cos(turn), up, sqrt(1.0 - up * up) * sin(turn));
        float k = dot(bent, way) - (h.z - 0.5) * 1.3;
        float d = abs(k);
        float wide = i < 5 ? 0.017 : i < 14 ? 0.0075 : 0.0032;
        if (d > wide * 9.0) continue;
        float w = max(wide * (0.7 + 0.5 * noise(q * 6.0 + float(i))), fine * 0.8);
        vec3 along = cross(way, vec3(h.z, h.x, h.y) + 0.1);
        float there = min(1.0, wide * 1.3 / w) * smoothstep(-0.45, 0.10, noise(along * dot(q, along) * 2.6 + float(i) * 1.9));
        float seam = exp(-pow(d / (w * 0.34), 2.0)), sides = exp(-pow((d - w * 0.72) / (w * 0.34), 2.0));
        stain = max(stain, (seam + exp(-d / (w * 2.2)) * 0.45) * there * (i < 14 ? 1.0 : 0.6));
        c = mix(c, vec3(1.0), sides * 0.40 * there);
        slope += way * sign(k) * (seam - sides) * there * 0.8;
    }
    // and the plates between them are crazed
    float f = 7.0;
    for (int i = 0; i < 2; i++) {
        vec4 n = noised(q * f + bend * 3.0 + seed + float(i) * 5.3);
        float d = line_to(n) / f, w = max(0.0016, fine * 0.8);
        float there = min(1.0, 0.0022 / w) * smoothstep(0.1, 0.5, noise(q * 2.2 + float(i) * 3.1)) * smoothstep(-0.1, 0.3, noise(q * 9.0 + 2.0));
        stain = max(stain, exp(-d * d / (w * w)) * there * 0.30);
        f *= 2.3;
    }
    c = mix(c, textureLod(ramp, vec2(0.5, 0.75), 0.0).rgb, clamp(stain, 0.0, 1.0) * 0.85);
    // and plains of rubble
    float rubble = smoothstep(0.15, 0.5, noise(q * 2.7 + seed + 1.0));
    vec4 rough = fbm_slopes(q * 26.0 + seed, 5, 0.6, fine * 26.0);
    c *= 1.0 + rubble * rough.w * 0.55;
    slope += rough.xyz * rubble * 0.5;
    s.albedo = c;
    s.rough = mix(0.34, 0.62, clamp(tone + rubble * 0.4, 0.0, 1.0));
    s.slope = slope;
    s.height = tone;
}
""",
    "molten": """
float line_to(vec4 n) { return abs(n.w) / max(length(n.xyz), 0.35); }

void surface(vec3 q, float fine, inout Skin s) {
    vec4 land = fbm_slopes(q * 2.2 + seed, 9, 0.58, fine * 2.2);
    float tone = clamp(land.w * 0.8 + 0.45, 0.0, 1.0);
    vec3 c = textureLod(ramp, vec2(tone, 0.25), 0.0).rgb;
    vec3 slope = land.xyz * 2.2 * 0.8;
    float live = smoothstep(-0.30, 0.55, noise(q * 1.15 + seed + 2.0) + 0.18 * noise(q * 3.1 + 5.0));       // where the crust is thin
    vec3 bend = noised(q * 3.0 + seed).xyz * 0.07 + noised(q * 9.0 + seed).xyz * 0.018;
    float heat = 0.0, f = 1.9, wide = 0.020;
    for (int i = 0; i < 6; i++) {
        vec4 n = noised((q + bend) * f + seed * 0.7 + float(i) * 4.1);
        float d = line_to(n) / f;
        float w = wide * (0.25 + 1.6 * live * live) * (0.8 + 0.5 * noise(q * f * 1.7 + vec3(0.0, time * 0.02, 0.0)));
        float shown = min(1.0, w / max(fine * 0.7, 1e-5));
        w = max(w, fine * 0.7);
        float there = smoothstep(-0.2, 0.35, live + 0.35 * noise(q * 2.4 + float(i) * 2.7) - 0.05 * float(i)) * shown;
        heat = max(heat, exp(-d * d / (w * w)) * there);
        heat = max(heat, 0.42 * exp(-d / (w * 3.0)) * there);
        slope += n.xyz * sign(n.w) / max(length(n.xyz), 0.35) * exp(-d / (w * 2.0)) * there * 1.1;
        f *= 1.7;
        wide *= 0.60;
    }
    // seas of it, with rafts of crust adrift
    float sea = smoothstep(0.60, 0.92, live + 0.22 * land.w);
    float raft = fbm(q * 13.0 + bend * 9.0 + seed + vec3(time * 0.006, 0.0, 0.0), 5, 0.6, fine * 13.0);
    heat = max(heat, sea * smoothstep(0.42, -0.25, raft));
    heat *= 0.90 + 0.10 * sin(time * 0.7 + land.w * 14.0);
    c *= 1.0 - 0.75 * sea;
    s.albedo = c * (1.0 - heat * 0.8);
    s.rough = 0.80;
    s.slope = slope * (1.0 - 0.7 * sea);
    vec3 fire = textureLod(ramp, vec2(clamp(heat, 0.004, 0.996), 0.75), 0.0).rgb;
    s.glow = glow_colour * fire * fire * heat * 3.2;
    s.height = tone;
}
""",
    "living": """
float cover(vec3 q, float fine, int layers) {
    vec3 p = q;
    // weather: the air turns about its lows, and is drawn out along its parallels
    for (int i = 0; i < 4; i++) {
        vec4 st = storms[i];
        if (st.w == 0.0) continue;
        vec3 d = p - st.xyz;
        float r = length(d) / abs(st.w);
        float turn = 3.6 * exp(-r * r * 0.9) * sign(st.w);
        vec3 a = st.xyz;
        p = normalize(p * cos(turn) + cross(a, p) * sin(turn) + a * dot(a, p) * (1.0 - cos(turn)));
    }
    float f = 2.0, k = 0.075;
    for (int i = 0; i < 4; i++) {
        vec4 n = noised(p * vec3(1.0, 1.7, 1.0) * f + seed + float(i) * 2.3 + vec3(time * 0.004, 0.0, 0.0));
        p = normalize(p + cross(p, n.xyz) * k);
        f *= 2.0;
        k *= 0.46;
    }
    float large = noise(p * vec3(1.7, 3.0, 1.7) + seed + 6.0) + 0.25 * cos(q.y * 9.0) * (1.0 - abs(q.y));
    float fine_ = fbm(p * vec3(4.2, 6.4, 4.2) + seed, layers, 0.64, fine * 5.0);
    float c = large * 0.55 + fine_ * 1.25;
    float puffs = fbm(q * vec3(15.0, 19.0, 15.0) + p * 2.0 + seed, max(layers - 2, 1), 0.62, fine * 19.0);      // small ones, in flocks
    c = max(c, puffs * 1.1 + large * 0.35 - 0.16);
    return smoothstep(0.03, 0.50, c + clouds.y);
}

void surface(vec3 q, float fine, inout Skin s) {
    vec3 bend = noised(q * 2.3 + seed).xyz * 0.03;
    vec4 land = fbm_slopes(q * 1.25 + bend + seed, 11, 0.56, fine * 1.25);
    float h = land.w + sea.x;
    float shore = smoothstep(-0.004 - fine * 0.4, 0.004 + fine * 0.4, h);
    float wet = clamp(0.5 + 0.8 * noise(q * 2.6 + seed + 8.0) - 0.35 * cos(q.y * 6.0), 0.0, 1.0);
    float cold = smoothstep(0.70, 0.90, abs(q.y) + 0.35 * land.w + h * 0.25);
    vec3 dry = textureLod(ramp, vec2(clamp(h * 2.1, 0.01, 0.49), 0.25), 0.0).rgb, lush = textureLod(ramp, vec2(0.5 + clamp(h * 2.1, 0.01, 0.49), 0.25), 0.0).rgb;
    vec3 ground = mix(dry, lush, smoothstep(0.35, 0.7, wet)) * (1.0 + 0.5 * fbm(q * 34.0 + seed, 5, 0.6, fine * 34.0));
    float deep = clamp(-h * 3.2, 0.0, 1.0);
    vec3 water = textureLod(ramp, vec2(deep, 0.75), 0.0).rgb;
    ground = mix(ground, vec3(0.86, 0.91, 0.96), cold);
    water = mix(water, vec3(0.80, 0.88, 0.95), smoothstep(0.86, 0.95, abs(q.y) + 0.2 * land.w));
    s.albedo = mix(water, ground, shore);
    s.rough = mix(0.25, 0.95, max(shore, cold));
    s.wet = 1.0 - max(shore, cold);
    s.slope = land.xyz * 1.25 * 1.1 * shore;
    float c = cover(q, fine, 7) * clouds.x;
    float shade = cover(normalize(q + sun_there * 0.018), fine * 2.0, 4) * clouds.x;
    s.albedo *= 1.0 - 0.72 * shade;
    s.wet *= 1.0 - c;
    s.cloud = c;
    s.sunk = clamp(shade * 1.15 - c * 0.45, 0.0, 1.0);
    // towns, where the coast is near, seen at night through gaps in the clouds
    float town = smoothstep(0.34, 0.72, fbm(q * 46.0 + seed, 4, 0.75, fine * 46.0) + 0.55 * noise(q * 5.5 + 3.0) + 0.16 - h * 0.5) * shore * (1.0 - cold);
    s.glow = glow_colour * town * (1.0 - 0.8 * c);
    s.height = h;
}
""",
}

SPACE_FS = VERSION + FRAME_BLOCK + NOISE + """
in vec2 v_uv;
out vec4 out_color;

uniform float time;
uniform mat3 frame_axes;             // across, up and into the picture: what stars and gas are laid out along
uniform float half_height;           // of the picture, one metre away
uniform float light;                 // how far everything has come out of the dark
uniform float sunlight;              // how much of the sun's light gets to the world

// ---- the world
uniform vec4 ball;                   // its middle and radius; radius 0: none
uniform mat3 axes;                   // its own x, y (its north pole) and z
uniform float spin;                  // radians it has turned
uniform vec3 seed;
uniform vec3 shine;                  // how much of the sunlight it throws back
uniform sampler2D ramp;              // its colours: two rows
uniform vec4 storms[4];              // where each is, and how large (below nought: it turns the other way)
uniform vec4 storm_shape;            // how flat, how far it winds up, how far eddies are stretched
uniform vec3 storm_colour;
uniform vec4 flow;                   // how strong the largest eddies are, how many, how fast they get weaker, how fine the grain
uniform vec4 clouds;                 // how thick, how many, how white
uniform vec4 sea;                    // how high the land stands
uniform vec3 glow_colour;            // of its fire, its towns or its plankton
uniform float relief;
uniform vec3 air;                    // light it scatters
uniform vec4 haze;                   // how thick the air is, how high it reaches (in radii), how much of it the ground is seen through
uniform vec3 dusk;                   // its colour where the sun is low
uniform vec4 ring;                   // the way its ring faces, 1 if it has one
uniform vec4 ring_span;              // from, to (in radii), how bright, how much light comes through it
uniform sampler2D ring_tex;

// ---- the far sun
uniform vec4 star_dir;               // towards it, and the cosine of its size
uniform vec3 star_light;

// ---- stars and gas
uniform vec4 star_field;             // how many, how bright, how far they have slid to the left, how far they are drawn out
uniform vec2 star_band;              // how much thicker they stand along the band, and its slope
uniform sampler2D gas_tex;
uniform vec4 gas_map;                // half its width and height (in half pictures' heights), how much of it is seen, how far it has slid
uniform vec3 veil;                   // gas in front of the world: how much, how much larger, how far it has slid

struct Skin { vec3 albedo; float rough; vec3 slope; vec3 glow; float cloud; float wet; float height; float sunk; };      // sunk: how far a cloud lies in the shadow of others
vec3 sun_there;                      // towards the sun, in the world's own terms

vec3 to_ball(vec3 v) {
    vec3 q = v * axes;               // (transposed: into its own axes)
    float c = cos(spin), s = sin(spin);
    return vec3(c * q.x + s * q.z, q.y, -s * q.x + c * q.z);
}
vec3 from_ball(vec3 q) {
    float c = cos(spin), s = sin(spin);
    return axes * vec3(c * q.x - s * q.z, q.y, s * q.x + c * q.z);
}

//SURFACE

vec4 ring_at(float rho, float fine) {
    float k = (rho - ring_span.x) / (ring_span.y - ring_span.x);
    float there = clamp((rho - ring_span.x) / fine + 0.5, 0.0, 1.0) * clamp((ring_span.y - rho) / fine + 0.5, 0.0, 1.0);        // (its edges are soft over a pixel)
    if (there <= 0.0) return vec4(0.0);
    return textureLod(ring_tex, vec2(k, 0.5), clamp(log2(fine / (ring_span.y - ring_span.x) * float(textureSize(ring_tex, 0).x)), 0.0, 6.0)) * vec4(1.0, 1.0, 1.0, there);
}

// how much of the sun's light gets past the ring to p (from the middle, in radii)
float ring_shade(vec3 p) {
    if (ring.w < 0.5) return 1.0;
    float along = dot(sun_dir.xyz, ring.xyz);
    float t = -dot(p, ring.xyz) / (abs(along) < 0.02 ? 0.02 : along);
    if (t <= 0.0) return 1.0;
    return 1.0 - 0.80 * ring_at(length(p + sun_dir.xyz * t), 0.012).a;
}

vec3 star_colour(float k) {
    return k < 0.55 ? mix(vec3(0.62, 0.76, 1.0), vec3(1.0, 0.98, 0.95), k / 0.55) : mix(vec3(1.0, 0.98, 0.95), vec3(1.0, 0.72, 0.46), (k - 0.55) / 0.45);
}

// one layer of stars: one in a cell at most, drawn out along x when the sky goes by
vec3 star_layer(vec2 p, float cell, float share, float power, float px) {
    vec3 sum = vec3(0.0);
    vec2 g = p / cell;
    float reach = star_field.w * 0.5;
    int side = reach > 0.0 ? 1 : 0;
    for (int i = -side; i <= side; i++) {
        vec2 c = floor(g) + vec2(float(i), 0.0);
        vec3 h = hash3(c + cell * 91.0);
        float thick = share * (1.0 + star_band.x * exp(-pow((c.y * cell - star_band.y * c.x * cell - 0.1) / 0.42, 2.0)));
        if (h.z > thick) continue;
        vec2 d = p - (c + vec2(h.x, 0.2 + 0.6 * h.y)) * cell;
        d.x = max(abs(d.x) - reach, 0.0);
        float b = hash1(c * 1.7 + 11.3);
        float bright = power * (0.06 + pow(b, 7.0));
        float r = px * (0.62 + 0.9 * pow(b, 9.0));
        sum += star_colour(fract(h.x * 7.13 + h.y * 3.1)) * bright * exp(-dot(d, d) / (r * r)) / (1.0 + reach / (r * 3.0));
    }
    return sum;
}

void main() {
    vec4 far = inv_view_proj * vec4(v_uv * 2.0 - 1.0, 1.0, 1.0);
    vec3 rd = normalize(far.xyz / far.w - camera.xyz);
    vec3 ro = camera.xyz;
    vec3 look = rd * frame_axes;
    vec2 p = look.xy / look.z / half_height;                    // where in the sky, in half pictures' heights
    float px = 2.0 * viewport.w;                                // a pixel's height in the same measure
    vec3 sun = sun_color.rgb * sunlight;

    // the gas, and stars through it
    vec4 gas = textureLod(gas_tex, vec2((p.x + gas_map.w) / gas_map.x, p.y / gas_map.y) * 0.5 + 0.5, 0.0);
    vec3 sky = vec3(0.0);
    if (star_field.y > 0.0) {
        vec2 q = p + vec2(star_field.z, 0.0);
        sky = star_layer(q, 0.026, 0.34 * star_field.x, 0.50, px) + star_layer(q + 3.3, 0.079, 0.26 * star_field.x, 1.7, px) + star_layer(q + 7.7, 0.29, 0.30 * star_field.x, 7.0, px * 1.3);
        sky *= star_field.y * (1.0 - gas.a * gas_map.z);
    }
    sky += gas.rgb * gas_map.z;

    // the far sun: a disc too bright to look at, and its light in the lens
    float sd = max(dot(rd, star_dir.xyz), 0.0);
    float off = acos(min(sd, 1.0)) / half_height;               // about half pictures' heights
    vec3 star = vec3(0.0);
    if (star_light.r + star_light.g + star_light.b > 0.0) {
        float r0 = star_dir.w;
        star = star_light * (smoothstep(r0 * 1.08, r0 * 0.92, off) * 26.0 + 0.55 * r0 / (off + r0) * exp(-off * 5.0) + 0.028 * exp(-off * 2.2));
    }

    vec3 c = sky + star;
    float R = ball.w;
    if (R > 0.0) {
        vec3 m = ro - ball.xyz;
        float b = dot(m, rd), cc = dot(m, m) - R * R, disc = b * b - cc;
        float nearest = sqrt(max(dot(m, m) - b * b, 0.0)) / R;                      // how near the ray comes to the middle, in radii
        float dist = -b;
        float pixel = dist * half_height * px / R;                                  // a pixel's width at the world, in radii
        sun_there = to_ball(sun_dir.xyz);

        // the ring, in front of the world or behind it
        vec4 band = vec4(0.0);
        float ring_t = -1.0;
        if (ring.w > 0.5) {
            float down = dot(rd, ring.xyz);
            ring_t = -dot(m, ring.xyz) / (abs(down) < 1e-4 ? 1e-4 : down);
            vec3 x = (m + rd * ring_t) / R;
            float rho = length(x);
            float fine = pixel / max(abs(down), 0.05);
            vec4 it = ring_at(rho, fine);
            if (it.a > 0.0) {
                // grains of it: lumps that go round together, and glitter where a pixel is small enough
                vec3 axis = normalize(cross(ring.xyz, vec3(0.31, 0.2, 0.93)));
                vec2 polar = vec2(atan(dot(x, cross(ring.xyz, axis)), dot(x, axis)), rho);
                float turn = time * 0.004 / rho;
                vec3 at = vec3(cos(polar.x - turn), sin(polar.x - turn), 0.0) * rho;
                float lumps = noise(at * vec3(7.0) + vec3(0.0, 0.0, rho * 170.0)) * (1.0 - smoothstep(0.1, 0.5, fine * 170.0))
                            + noise(at * 40.0 + vec3(0.0, 0.0, rho * 420.0)) * (1.0 - smoothstep(0.1, 0.5, fine * 420.0));
                it.a = clamp(it.a * (1.0 + 0.45 * lumps), 0.0, 1.0);
                it.rgb *= 1.0 + 0.25 * lumps;
                float along = dot(sun_dir.xyz, ring.xyz), eye = -down;
                float back = -dot(x, sun_dir.xyz);                                  // behind the world, as the sun sees it
                float away = length(x + sun_dir.xyz * back);
                float dark = back > 0.0 ? smoothstep(1.03, 0.975, away) : 0.0;
                float face = along * eye > 0.0 ? 1.0 : ring_span.w * (1.0 - 0.6 * it.a);
                float phase = 0.55 + 0.45 * pow(max(dot(rd, sun_dir.xyz), 0.0), 3.0) + 0.6 * pow(max(-dot(rd, sun_dir.xyz), 0.0), 6.0);
                vec3 lit = it.rgb * sun * ring_span.z * face * phase * (0.35 + 0.65 * abs(along)) * (1.0 - 0.985 * dark);
                lit += it.rgb * star_light * 0.35 * pow(sd, 90.0);                  // the far sun shines through it
                band = vec4(lit * it.a, it.a);
            }
        }

        float t = disc > 0.0 ? -b - sqrt(disc) : -1.0;
        bool ring_first = ring_t > 0.0 && (t < 0.0 || ring_t < t);
        float away = nearest - 1.0;
        float solid = t > 0.0 ? smoothstep(0.0, -1.2 * pixel, away) : 0.0;          // the edge of the ball is soft over a pixel
        if (!ring_first && solid < 1.0) c = c * (1.0 - band.a) + band.rgb;
        // air beyond the edge: as thick as the way through it is long
        float high = haze.y;
        vec3 edge = normalize(m + rd * dist);                                       // straight up, where the ray comes nearest
        if (solid < 1.0) {
            float up = dot(edge, sun_dir.xyz);
            float day = smoothstep(-0.32, 0.30, up);
            vec3 tint = mix(dusk, air, smoothstep(-0.12, 0.42, up));
            float thick = haze.x * exp(-max(away, 0.0) / high);
            float veil_ = 1.0 - exp(-thick * 1.6);
            float glare = pow(sd, 60.0) * 0.9 + pow(sd, 900.0) * 2.5;               // the far sun behind the air: it catches fire
            c = c * (1.0 - 0.85 * veil_) + veil_ * (tint * sun * 0.30 * day * (0.75 + 0.5 * pow(max(dot(rd, sun_dir.xyz), 0.0), 2.0)) + (tint + 0.3) * star_light * glare);
        }
        if (solid > 0.0) {
            vec3 n = normalize(m + rd * t);
            float ndv = max(dot(n, -rd), 0.0);
            float fine = pixel / max(ndv, 0.05);
            vec3 q = to_ball(n);
            Skin s = Skin(vec3(0.5), 1.0, vec3(0.0), vec3(0.0), 0.0, 0.0, 0.0, 0.0);
            surface(q, fine, s);
            vec3 slope = s.slope - q * dot(q, s.slope);
            vec3 bumped = normalize(from_ball(normalize(q - slope * relief)));
            float flat_l = dot(n, sun_dir.xyz);
            float l = max(dot(bumped, sun_dir.xyz), 0.0) * smoothstep(-0.10, 0.10, flat_l);
            float shade = ring_shade(n);
            vec3 low = mix(dusk * 1.4 + 0.1, vec3(1.0), smoothstep(-0.02, 0.26, flat_l));   // sunlight that has come a long way through the air
            low = mix(vec3(1.0), low, haze.z);
            vec3 h = normalize(sun_dir.xyz - rd);
            float a2 = pow(s.rough, 4.0);
            float nh = max(dot(mix(bumped, n, s.wet), h), 0.0);
            float glint = a2 / (3.1416 * pow(nh * nh * (a2 - 1.0) + 1.0, 2.0)) * (0.03 + 0.97 * pow(1.0 - max(dot(h, -rd), 0.0), 5.0));
            float sea_glint = 0.13 * glint * (0.55 + 0.9 * smoothstep(-0.5, 0.5, noise(q * vec3(16.0, 26.0, 16.0) + seed)));   // the sun in the sea, broken up by the wind, and faint enough to see what flies before it
            sea_glint /= 1.0 + 0.8 * sea_glint;
            glint /= 1.0 + 1.6 * glint;
            vec3 lit = s.albedo * shine * l + shine * max(flat_l, 0.0) * (sea_glint * s.wet * 1.4 + glint * (1.0 - s.wet) * (1.0 - s.rough) * 0.35);
            // clouds are thick enough to have a day side of their own
            float cl = smoothstep(-0.12, 0.75, flat_l);
            lit = mix(lit, shine * clouds.z * vec3(0.94, 0.96, 1.0) * cl * (0.66 + 0.34 * s.cloud) * (1.0 - 0.52 * s.sunk), s.cloud * 0.94);      // (what stands between them and the sun is mostly more of them)
            vec3 ground = lit * sun * low * shade / 3.1416;
            float night = 1.0 - smoothstep(-0.18, 0.16, flat_l);
            ground += s.glow * (NIGHT_ONLY > 0.5 ? night : 1.0);
            // and the air above it, thickest towards the edge
            float day = smoothstep(-0.30, 0.42, flat_l);
            vec3 tint = mix(dusk, air, smoothstep(-0.05, 0.50, flat_l));
            float path = haze.x * haze.w / (ndv + 0.16);
            float veil_ = 1.0 - exp(-path);
            float rim_ = pow(1.0 - ndv, 5.0);
            vec3 scattered = tint * sun * 0.30 * day * shade;
            float glare = pow(sd, 60.0) * 0.5;
            vec3 body = ground * (1.0 - veil_ * 0.9) + scattered * veil_ * (0.55 + 0.45 * rim_) + (tint + 0.3) * star_light * glare * rim_;
            c = mix(c, body, solid);
        }
        if (ring_first) c = c * (1.0 - band.a) + band.rgb;
        // wisps between here and there
        if (veil.x > 0.0) {
            vec4 w = textureLod(gas_tex, vec2((p.x + veil.z) / gas_map.x, p.y / gas_map.y) * 0.5 / veil.y + 0.5, 0.0);
            c = c * (1.0 - 0.6 * w.a * veil.x) + w.rgb * veil.x * gas_map.z;
        }
    }
    c *= light;
    if (any(isnan(c)) || any(isinf(c))) c = vec3(0.0);
    out_color = vec4(min(c, vec3(20000.0)), 1.0);
}
"""

BALL_VS = VERSION + FRAME_BLOCK + """
in vec3 in_pos;
uniform vec4 ball;
void main() { gl_Position = view_proj * vec4(ball.xyz + in_pos * ball.w * 0.998, 1.0); }
"""
NOTHING_FS = VERSION + "void main() {}\n"

GAS_FS = VERSION + NOISE + """
in vec2 v_uv;
out vec4 out_color;
uniform vec2 reach;                  // half the picture's width and height, in half pictures' heights
uniform vec3 seed;
uniform vec3 colours[3];             // thin gas, thick gas, and the brightest
uniform vec4 lamps[3];               // young suns inside it: where, and how bright
uniform vec3 lamp_light[3];
uniform vec4 shape;                  // how much there is, how large its folds are, how frayed, the slope of its band
uniform vec2 band;                   // how far it keeps to a band, and how wide that is
uniform int steps;

float there(vec3 p, int layers) {
    vec3 q = p * shape.y + seed;
    q += noised(q * 0.5 + 4.0).xyz * 0.30;
    q += noised(q * 1.3 + 1.0).xyz * 0.10;
    float body = noise(q * 0.75) * 0.80 + noise(q * 1.6 + 2.0) * 0.42;
    float k = 0.46, f = 2.7;
    vec3 r = q;
    for (int i = 0; i < layers; i++) {
        vec4 n = noised(r * f + float(i) * 3.3);
        body += k * (0.36 - abs(n.w) * 1.9);                     // billows with sharp folds between them, finer and finer
        r += n.xyz * 0.030 / f;
        f *= 2.05;
        k *= shape.z;
    }
    float across = (p.y - shape.w * p.x) / band.y;
    body += shape.x - band.x * across * across;
    return clamp(body * 1.2, 0.0, 1.6);
}

void main() {
    vec2 at = (v_uv * 2.0 - 1.0) * reach;
    vec3 sum = vec3(0.0);
    float left = 1.0;
    float dz = 1.6 / float(steps);
    float jitter = hash1(gl_FragCoord.xy);
    for (int i = 0; i < steps; i++) {
        float z = (float(i) + jitter) * dz;
        vec3 p = vec3(at * (1.0 + z * 0.16), z);
        float d = there(p, 5);
        if (d <= 0.004) continue;
        vec3 lit = vec3(0.0);
        for (int k = 0; k < 3; k++) {
            if (lamps[k].w <= 0.0) continue;
            vec3 to = lamps[k].xyz - p;
            float r2 = dot(to, to);
            to /= sqrt(max(r2, 1e-4));
            float shade = exp(-1.5 * max(there(p + to * 0.10, 2), 0.0) - 1.1 * there(p + to * 0.30, 1));       // its near side is lit, its far side is not
            lit += lamp_light[k] * lamps[k].w * shade / (0.06 + r2 * 1.6);
        }
        float skin = smoothstep(0.0, 0.12, d) * (1.0 - smoothstep(0.12, 0.60, d));                         // thin gas glows by itself, thick gas is dust
        vec3 own = mix(colours[0], colours[1], smoothstep(-0.35, 0.45, noise(p * 1.1 + seed.zxy) + d * 0.5 - 0.2));       // two gases, side by side and through each other
        vec3 e = own * (0.08 + 1.10 * skin) + (own * 0.6 + colours[2] * 0.4) * lit * 1.5;
        float a = 1.0 - exp(-d * dz * 4.2);
        sum += left * a * e;
        left *= 1.0 - a * 0.95;
        if (left < 0.02) break;
    }
    out_color = vec4(sum, 1.0 - left);
}
"""


def _set(prog, name: str, value) -> None:
    if name in prog:
        prog[name].value = value


def _vec(v, n: int = 3) -> tuple:
    return tuple(float(x) for x in v)[:n]


# ---------------------------------------------------------------------------- the gas
@dataclass(frozen=True)
class GasLook:
    """How the gas of one place looks. Colours are linear light."""

    colours: tuple                                   # thin gas, thick gas, and the brightest
    lamps: tuple = ()                                # up to three young suns inside it: (across, up, deep, how bright, colour)
    amount: float = 0.1                              # -0.3 (wisps) to 0.4 (all over)
    folds: float = 1.0                               # how many
    frayed: float = 0.55                             # 0.4 (soft) to 0.7 (torn)
    slope: float = 0.3                               # of the band it keeps to
    band: tuple = (0.35, 0.9)                        # how far it keeps to that band, and how wide it is
    seed: float = 1.0


class Gas:
    """The gas behind one place, as a picture of light and of how much it hides. ``bake`` works it out strip by strip."""

    def __init__(self, ctx, volume: NoiseVolume, look: GasLook, height: int = 768, reach=(3.0, 1.3), steps: int = 30):
        self.ctx, self.volume, self.look, self.reach, self.steps = ctx, volume, look, reach, steps
        h = max(16, int(height))
        self.size = (max(16, round(h * reach[0] / reach[1])), h)
        self.gl = None
        self.done = 0                                # rows

    @property
    def ready(self) -> bool:
        return self.done >= self.size[1]

    def bake(self, prog_vao, rows: int | None = None) -> bool:
        """Work out some more ``rows`` of it (all that are left unless given); True once it is complete. ``prog_vao``: ``Cosmos.gas_program``."""
        ctx = self.ctx
        if self.gl is None:
            self.gl = ctx.texture(self.size, 4, dtype="f2")
            self.gl.filter = (ctx.LINEAR, ctx.LINEAR)
            self.gl.repeat_x = self.gl.repeat_y = False
            self.fbo = ctx.framebuffer(color_attachments=[self.gl])
        if self.ready:
            return True
        prog, vao = prog_vao
        k = self.look
        n = self.size[1] - self.done if rows is None else min(rows, self.size[1] - self.done)
        before = ctx.fbo
        self.volume.use(0)
        _set(prog, "noise_vol", 0)
        _set(prog, "reach", self.reach)
        _set(prog, "seed", (k.seed * 1.37 % 8.0, k.seed * 2.71 % 8.0, k.seed * 0.93 % 8.0))
        _set(prog, "colours", [_vec(c) for c in k.colours])
        lamps = [*k.lamps, *(((0, 0, 0, 0.0, (0, 0, 0)),) * 3)][:3]
        _set(prog, "lamps", [_vec(q[:4], 4) for q in lamps])
        _set(prog, "lamp_light", [_vec(q[4]) for q in lamps])
        _set(prog, "shape", (k.amount, k.folds, k.frayed, k.slope))
        _set(prog, "band", _vec(k.band, 2))
        _set(prog, "steps", int(self.steps))
        self.fbo.use()
        ctx.viewport = (0, 0, *self.size)
        ctx.disable(ctx.DEPTH_TEST | ctx.BLEND | ctx.CULL_FACE)
        self.fbo.scissor = (0, self.done, self.size[0], n)
        vao.render(vertices=3)
        self.fbo.scissor = None
        self.done += n
        if before is not None:
            before.use()
        return self.ready

    def release(self) -> None:
        if self.gl is not None:
            self.fbo.release()
            self.gl.release()
            self.gl = None


# ---------------------------------------------------------------------------- worlds
@dataclass
class Planet:
    """A world. Colours are linear light; ``ramp`` and ``ring_picture`` come from ``ramp_picture`` and the like."""

    kind: str
    at: tuple                                        # its middle, in metres
    radius: float
    axes: np.ndarray                                 # 3 x 3: its own x, y (north) and z, as columns
    ramp: np.ndarray                                 # 2 x N x 3 colours, 0-255 sRGB: what the rows are for depends on the kind
    shine: tuple = (0.5, 0.5, 0.5)
    sunlight: float = 1.0                            # how much of the sun's light gets to it, its ring and its air: less, and what flies before it stands out
    seed: float = 1.0
    storms: tuple = ()                               # up to four: (latitude, longitude in degrees, radius; below nought it turns the other way)
    storm_shape: tuple = (2.0, 3.0, 2.4)             # how flat a storm is, how far it winds up, how far eddies are stretched
    storm_colour: tuple = (0.5, 0.2, 0.1)
    flow: tuple = (0.05, 2.2, 0.55, 1.0)             # eddies: how strong, how many round, how fast finer ones get weaker; grain
    clouds: tuple = (1.0, 0.0, 1.0)                  # how thick they are, how many more there are of them (-0.2 to 0.2), and how white
    land: float = 0.0
    glow: tuple = (0.0, 0.0, 0.0)
    relief: float = 0.02
    air: tuple = (0.2, 0.4, 1.0)
    dusk: tuple = (1.0, 0.35, 0.12)
    haze: tuple = (0.8, 0.02, 0.5, 0.10)             # how thick, how high (radii), how far it reddens the ground, how much of it lies over the ground
    ring: tuple | None = None                        # (from, to in radii, how bright, how much light comes through)
    ring_picture: np.ndarray | None = None           # N x 4, 0-255: colour and how thick


@dataclass
class Star:
    """A far sun that can be seen. ``size`` in half pictures' heights, ``light`` linear."""

    way: tuple
    light: tuple
    size: float = 0.02


class Cosmos:
    """Paints it all, behind everything a renderer has drawn. ``show`` says what is to be seen."""

    def __init__(self, ctx, volume: NoiseVolume):
        self.ctx, self.volume = ctx, volume
        self._programs: dict = {}
        self._pictures: dict = {}                    # what each world is painted from
        self._ball = None
        self._black = None
        self.planet, self.gas, self.star = None, None, None
        self.show()

    # ------------------------------------------------------------------ what there is to see
    def show(self, planet: Planet | None = None, gas: Gas | None = None, star: Star | None = None, axes=None, half_height: float = 0.3, spin: float = 0.0, time: float = 0.0,
             light: float = 1.0, stars: tuple = (1.0, 1.0), slid: float = 0.0, drawn: float = 0.0, band: tuple = (1.2, 0.3), gas_light: float = 1.0, veil: tuple = (0.0, 1.0, 0.0)) -> None:
        """``axes``: 3 x 3, across, up and into the picture, as columns. ``stars``: how many and how bright. ``slid``: how far the sky has gone by to the left, in half pictures'
        heights; ``drawn``: how long that makes each star. ``gas_light``: how much of the gas is seen. ``veil``: how much of it lies in front of the world, how much
        larger, and how far that has slid."""
        self.planet, self.gas, self.star = planet, gas, star
        self.axes = np.eye(3) * (1, 1, -1) if axes is None else np.asarray(axes, np.float64)
        self.half_height, self.spin, self.time, self.light = half_height, spin, time, light
        self.stars, self.slid, self.drawn, self.band, self.gas_light, self.veil = stars, slid, drawn, band, gas_light, veil

    # ------------------------------------------------------------------ programs
    def program(self, kind: str | None):
        """The program that paints a kind of world (None: no world), and its triangle. The first call for each takes a moment."""
        kind = kind or "none"
        if kind not in self._programs:
            body = SURFACES.get(kind, "void surface(vec3 q, float fine, inout Skin s) {}\n")
            source = SPACE_FS.replace("//SURFACE", body).replace("NIGHT_ONLY", "1.0" if kind == "living" else "0.0")
            prog = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=source)
            self._programs[kind] = prog, self.ctx.vertex_array(prog, [])
        return self._programs[kind]

    @property
    def kinds(self) -> set:
        """The kinds of world there is a program for already."""
        return set(self._programs)

    @property
    def gas_program(self):
        if "gas" not in self._programs:
            prog = self.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=GAS_FS)
            self._programs["gas"] = prog, self.ctx.vertex_array(prog, [])
        return self._programs["gas"]

    def _solid(self):
        """The ball alone, for the depth of the picture: what is behind it stays hidden."""
        if self._ball is None:
            ctx, data = self.ctx, mesh.sphere(1.0, 128, 64)
            prog = ctx.program(vertex_shader=BALL_VS, fragment_shader=NOTHING_FS)
            points, idx = ctx.buffer(data.positions.astype(F32).tobytes()), ctx.buffer(data.indices.astype(np.uint32).tobytes())
            self._ball = prog, ctx.vertex_array(prog, [(points, "3f", "in_pos")], index_buffer=idx), points, idx
        return self._ball

    def _painted(self, p: Planet) -> tuple:
        """(its colours, its ring) on the graphics card."""
        key = id(p.ramp), id(p.ring_picture)
        if key not in self._pictures:
            ctx = self.ctx
            ramp = np.asarray(p.ramp, F32)
            tex = ctx.texture((ramp.shape[1], 2), 3, ((ramp / 255.0) ** 2.2).astype(np.float16).tobytes(), dtype="f2", alignment=1)
            tex.filter = (ctx.LINEAR, ctx.LINEAR)
            tex.repeat_x = tex.repeat_y = False
            ring = None
            if p.ring_picture is not None:
                q = np.asarray(p.ring_picture, F32) / 255.0
                q = np.concatenate([q[:, :3] ** 2.2, q[:, 3:]], axis=1)
                ring = ctx.texture((len(q), 1), 4, q.astype(np.float16).tobytes(), dtype="f2")
                ring.build_mipmaps()
                ring.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
                ring.repeat_x = ring.repeat_y = False
            self._pictures[key] = tex, ring, p                       # (p is kept, so that its id stays its own)
        return self._pictures[key][:2]

    # ------------------------------------------------------------------ the picture
    def paint(self, renderer, mirrored: bool = False) -> None:
        """Called by the renderer with its frame's view bound, behind everything solid."""
        ctx, planet = self.ctx, self.planet
        prog, vao = self.program(planet.kind if planet is not None else None)
        if self._black is None:
            self._black = ctx.texture((1, 1), 4, bytes(4))
        self.volume.use(0)
        gas = self.gas.gl if self.gas is not None and self.gas.gl is not None else None
        (gas or self._black).use(3)
        for name, unit in (("noise_vol", 0), ("ramp", 1), ("ring_tex", 2), ("gas_tex", 3)):
            _set(prog, name, unit)
        _set(prog, "time", float(self.time))
        _set(prog, "frame_axes", tuple(self.axes.T.ravel().tolist()))
        _set(prog, "half_height", float(self.half_height))
        _set(prog, "light", float(self.light))
        _set(prog, "star_field", (*_vec(self.stars, 2), float(self.slid), float(self.drawn)))
        _set(prog, "star_band", _vec(self.band, 2))
        _set(prog, "gas_map", (*(self.gas.reach if self.gas is not None else (1.0, 1.0)), float(self.gas_light) if gas is not None else 0.0, float(self.slid)))
        _set(prog, "veil", _vec(self.veil))
        star = self.star
        if star is None:
            _set(prog, "star_dir", (0.0, 1.0, 0.0, 0.0))
            _set(prog, "star_light", (0.0, 0.0, 0.0))
        else:
            way = np.asarray(star.way, np.float64)
            _set(prog, "star_dir", (*_vec(way / np.linalg.norm(way)), float(star.size)))
            _set(prog, "star_light", _vec(star.light))
        if planet is None:
            _set(prog, "ball", (0.0, 0.0, 0.0, 0.0))
        else:
            self._world(prog, planet)
        ctx.disable(ctx.CULL_FACE)
        vao.render(vertices=3)
        if planet is not None and not mirrored:
            self._hide(planet)

    def _world(self, prog, p: Planet) -> None:
        ramp, ring = self._painted(p)
        ramp.use(1)
        (ring or self._black).use(2)
        _set(prog, "ball", (*_vec(p.at), float(p.radius)))
        _set(prog, "axes", tuple(np.asarray(p.axes, np.float64).T.ravel().tolist()))
        _set(prog, "spin", float(self.spin))
        _set(prog, "seed", (p.seed * 1.31 % 8.0, p.seed * 2.17 % 8.0, p.seed * 0.77 % 8.0))
        _set(prog, "shine", _vec(p.shine))
        _set(prog, "sunlight", float(p.sunlight))
        storms = []
        for lat, lon, size in p.storms[:4]:
            a, b = math.radians(lat), math.radians(lon)
            storms.append((math.cos(a) * math.cos(b), math.sin(a), math.cos(a) * math.sin(b), float(size)))
        _set(prog, "storms", [*storms, *(((0.0, 1.0, 0.0, 0.0),) * (4 - len(storms)))])
        _set(prog, "storm_shape", (*_vec(p.storm_shape), 0.0))
        _set(prog, "storm_colour", _vec(p.storm_colour))
        _set(prog, "flow", _vec(p.flow, 4))
        _set(prog, "clouds", (*_vec(p.clouds), 0.0))
        _set(prog, "sea", (float(p.land), 0.0, 0.0, 0.0))
        _set(prog, "glow_colour", _vec(p.glow))
        _set(prog, "relief", float(p.relief))
        _set(prog, "air", _vec(p.air))
        _set(prog, "dusk", _vec(p.dusk))
        _set(prog, "haze", _vec(p.haze, 4))
        n = np.asarray(p.axes, np.float64)[:, 1]
        _set(prog, "ring", (*_vec(n), 1.0 if p.ring and ring is not None else 0.0))
        _set(prog, "ring_span", _vec(p.ring or (1.0, 2.0, 0.0, 0.0), 4))

    def _hide(self, p: Planet) -> None:
        """The world's depth, for whatever is drawn after it."""
        ctx = self.ctx
        prog, vao, *_ = self._solid()
        _set(prog, "ball", (*_vec(p.at), float(p.radius)))
        fbo = ctx.fbo
        mask = fbo.color_mask, fbo.depth_mask
        view = fbo.viewport
        fbo.color_mask, fbo.depth_mask = (False,) * 4, True
        fbo.use()
        fbo.viewport = view
        vao.render(ctx.TRIANGLES)
        fbo.color_mask, fbo.depth_mask = mask
        fbo.use()
        fbo.viewport = view

    def release(self) -> None:
        for prog, vao in self._programs.values():
            vao.release()
            prog.release()
        for tex, ring, _p in self._pictures.values():
            tex.release()
            if ring is not None:
                ring.release()
        for thing in self._ball or ():
            thing.release()
        if self._black is not None:
            self._black.release()
        self._programs, self._pictures, self._ball, self._black = {}, {}, None, None


# ---------------------------------------------------------------------------- colours
def ramp_picture(*rows, wide: int = 512) -> np.ndarray:
    """Two rows of colour from lists of (place 0 to 1, (r, g, b))."""
    x = (np.arange(wide) + 0.5) / wide
    out = []
    for stops in rows:
        at = [s[0] for s in stops]
        out.append(np.stack([np.interp(x, at, [s[1][i] for s in stops]) for i in range(3)], axis=1))
    return np.stack(out if len(out) == 2 else out * 2).astype(F32)


def bands_picture(colours, seed: int, belts: int = 9, wide: int = 512, soft: float = 0.35) -> np.ndarray:
    """The belts of a gas giant from pole to pole: broad ones, with fine ones within them. ``colours``: from the darkest to the brightest."""
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, wide)
    tone = np.zeros(wide)
    for n, k in ((belts, 1.0), (belts * 3, 0.42), (belts * 9, 0.20)):
        edges = np.sort(np.concatenate([[0, 1], np.clip((np.arange(1, n) + rng.uniform(-0.35, 0.35, n - 1)) / n, 0, 1)]))
        level = rng.uniform(-1, 1, len(edges)) * np.where(np.arange(len(edges)) % 2 == 0, 1, -1) * 0.4 + np.where(np.arange(len(edges)) % 2 == 0, 0.6, -0.6)
        i = np.clip(np.searchsorted(edges, x, side="right") - 1, 0, len(edges) - 2)
        f = np.clip((x - edges[i]) / np.maximum(edges[i + 1] - edges[i], 1e-6), 0, 1)
        f = np.clip(f / soft, 0, 1)
        f = f * f * (3 - 2 * f)
        before = level[np.maximum(i - 1, 0)]
        tone += k * (before + (level[i] - before) * f)
    tone = (tone - tone.min()) / (np.ptp(tone) or 1.0)
    colours = np.asarray(colours, np.float64)
    at = np.linspace(0, 1, len(colours))
    row = np.stack([np.interp(tone, at, colours[:, i]) for i in range(3)], axis=1)
    return np.stack([row, row]).astype(F32)


def ring_bands(colour, seed: int, wide: int = 2048, gaps=((0.42, 0.030), (0.80, 0.012))) -> np.ndarray:
    """A ring from its inner edge to its outer one: (N x 4, 0-255) colour, and how much of it there is."""
    rng = np.random.default_rng(seed)
    x = np.linspace(0, 1, wide)

    def wave(n, k):
        return np.interp(x, np.linspace(0, 1, n), rng.uniform(-1, 1, n)) * k

    thick = 0.60 + wave(9, 0.26) + wave(48, 0.20) + wave(260, 0.20) + wave(1100, 0.16)
    for at, w in gaps:
        thick *= np.clip((np.abs(x - at) - w) / 0.004, 0.02, 1.0)
    thick *= np.clip(x / 0.015, 0, 1) * np.clip((1 - x) / 0.012, 0, 1) * (0.25 + 0.75 * np.clip((x - 0.06) / 0.18, 0, 1))
    thick = np.clip(thick, 0, 1)
    warm = np.clip(0.5 + wave(14, 0.4) + wave(120, 0.25), 0, 1)[:, None]
    c = np.asarray(colour, np.float64) * (0.62 + 0.45 * warm) * (1 - 0.10 * (1 - warm) * np.array((0.0, 0.5, 1.0)))
    return np.concatenate([np.clip(c, 0, 255), thick[:, None] * 255], axis=1).astype(F32)
