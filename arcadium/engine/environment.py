"""Image-based lighting: the sky that surrounds a 3D scene and lights it.

An environment is a panorama (equirectangular, linear HDR) plus what the
renderer derives from it on the GPU:

* a pre-filtered copy, one mip level per roughness step, for reflections
  (GGX importance sampling, filtered so bright spots do not sparkle);
* nine spherical-harmonic coefficients for diffuse light from every direction;
* the split-sum BRDF table shared by every environment.

The panorama comes from a physically based sky (Rayleigh and Mie single
scattering through the atmosphere, so dawns and sunsets colour themselves) or
from an HDR photo (``from_hdr``). The sun is kept out of the lighting maps
because the renderer lights with it directly and draws its disc in the sky.
"""

from __future__ import annotations

import math

import numpy as np

VERSION = "#version 430\n"
GL_RGBA16F = 0x881A
GL_RG16F = 0x822F

COMMON = """
const float PI = 3.14159265359;

vec3 uv_to_dir(vec2 uv) {
    float phi = (uv.x - 0.5) * 2.0 * PI;
    float theta = uv.y * PI;
    return vec3(sin(theta) * cos(phi), cos(theta), sin(theta) * sin(phi));
}

vec2 dir_to_uv(vec3 d) {
    return vec2(atan(d.z, d.x) / (2.0 * PI) + 0.5, acos(clamp(d.y, -1.0, 1.0)) / PI);
}

float radical_inverse(uint bits) {
    bits = (bits << 16u) | (bits >> 16u);
    bits = ((bits & 0x55555555u) << 1u) | ((bits & 0xAAAAAAAAu) >> 1u);
    bits = ((bits & 0x33333333u) << 2u) | ((bits & 0xCCCCCCCCu) >> 2u);
    bits = ((bits & 0x0F0F0F0Fu) << 4u) | ((bits & 0xF0F0F0F0u) >> 4u);
    bits = ((bits & 0x00FF00FFu) << 8u) | ((bits & 0xFF00FF00u) >> 8u);
    return float(bits) * 2.3283064365386963e-10;
}

vec3 sample_ggx(vec2 xi, vec3 n, float rough) {
    float a = rough * rough;
    float phi = 2.0 * PI * xi.x;
    float cos_t = sqrt((1.0 - xi.y) / (1.0 + (a * a - 1.0) * xi.y));
    float sin_t = sqrt(1.0 - cos_t * cos_t);
    vec3 h = vec3(cos(phi) * sin_t, sin(phi) * sin_t, cos_t);
    vec3 up = abs(n.z) < 0.999 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0);
    vec3 t = normalize(cross(up, n));
    vec3 b = cross(n, t);
    return normalize(t * h.x + b * h.y + n * h.z);
}
"""

ATMOSPHERE = """
// Single scattering through a planet's atmosphere (Rayleigh + Mie), in metres.
const float R_PLANET = 6371e3;
const float R_ATMOS = 6471e3;
const vec3 K_RLH = vec3(5.5e-6, 13.0e-6, 22.4e-6);
const float K_MIE = 21e-6;
const float SH_RLH = 8e3;
const float SH_MIE = 1.2e3;
const float G_MIE = 0.758;

vec2 ray_sphere(vec3 o, vec3 d, float r) {
    float b = 2.0 * dot(d, o);
    float c = dot(o, o) - r * r;
    float disc = b * b - 4.0 * c;
    if (disc < 0.0) return vec2(1e5, -1e5);
    float s = sqrt(disc);
    return vec2((-b - s) * 0.5, (-b + s) * 0.5);
}

vec3 atmosphere(vec3 dir, vec3 sun, float haze) {
    vec3 o = vec3(0.0, R_PLANET + 1.0, 0.0);
    vec2 p = ray_sphere(o, dir, R_ATMOS);
    if (p.x > p.y) return vec3(0.0);
    p.y = min(p.y, ray_sphere(o, dir, R_PLANET).x > 0.0 ? ray_sphere(o, dir, R_PLANET).x : p.y);
    const int STEPS = 16;
    const int LIGHT_STEPS = 8;
    float step_len = (p.y - max(p.x, 0.0)) / float(STEPS);
    float t = max(p.x, 0.0);
    float mu = dot(dir, sun);
    float mumu = mu * mu;
    float gg = G_MIE * G_MIE;
    float ph_r = 3.0 / (16.0 * PI) * (1.0 + mumu);
    float ph_m = 3.0 / (8.0 * PI) * ((1.0 - gg) * (mumu + 1.0)) / (pow(1.0 + gg - 2.0 * mu * G_MIE, 1.5) * (2.0 + gg));
    float k_mie = K_MIE * haze;
    vec3 tot_r = vec3(0.0), tot_m = vec3(0.0);
    float od_r = 0.0, od_m = 0.0;
    for (int i = 0; i < STEPS; i++) {
        vec3 pos = o + dir * (t + step_len * 0.5);
        float h = length(pos) - R_PLANET;
        float dr = exp(-h / SH_RLH) * step_len;
        float dm = exp(-h / SH_MIE) * step_len;
        od_r += dr;
        od_m += dm;
        float ls = ray_sphere(pos, sun, R_ATMOS).y / float(LIGHT_STEPS);
        float lt = 0.0, lr = 0.0, lm = 0.0;
        bool lit = true;
        for (int j = 0; j < LIGHT_STEPS; j++) {
            vec3 lp = pos + sun * (lt + ls * 0.5);
            float lh = length(lp) - R_PLANET;
            if (lh < 0.0) { lit = false; break; }
            lr += exp(-lh / SH_RLH) * ls;
            lm += exp(-lh / SH_MIE) * ls;
            lt += ls;
        }
        if (lit) {
            vec3 att = exp(-(K_MIE * haze * (od_m + lm) + K_RLH * (od_r + lr)));
            tot_r += dr * att;
            tot_m += dm * att;
        }
        t += step_len;
    }
    return tot_r * K_RLH * ph_r + tot_m * k_mie * ph_m;
}
"""

SKY_CS = VERSION + "layout (local_size_x = 8, local_size_y = 8) in;\n" + COMMON + ATMOSPHERE + """
layout (rgba16f, binding = 0) writeonly uniform image2D dst;
uniform ivec2 size;
uniform vec3 sun;
uniform float haze;
uniform float scale;          // radiance multiplier
uniform vec3 ground;          // linear ground albedo
uniform vec3 ground_light;    // light falling on the ground (sun + sky), linear

void main() {
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= size.x || px.y >= size.y) return;
    vec3 d = uv_to_dir((vec2(px) + 0.5) / vec2(size));
    vec3 c;
    if (d.y >= 0.0) {
        c = atmosphere(normalize(vec3(d.x, max(d.y, 0.002), d.z)), sun, haze) * scale;
    } else {
        // the ground, fading into the haze of the horizon
        vec3 horizon = atmosphere(normalize(vec3(d.x, 0.002, d.z)), sun, haze) * scale;
        vec3 floor_c = ground * ground_light / PI;
        c = mix(floor_c, horizon, exp(d.y * 40.0));
    }
    imageStore(dst, px, vec4(c, 1.0));
}
"""

NIGHT_CS = VERSION + "layout (local_size_x = 8, local_size_y = 8) in;\n" + COMMON + """
layout (rgba16f, binding = 0) writeonly uniform image2D dst;
uniform ivec2 size;
uniform vec3 zenith;          // linear sky colours
uniform vec3 horizon;
uniform vec3 glow;            // light from the city along the horizon
uniform vec3 ground;
uniform vec3 moon;            // direction towards the moon
uniform float stars;          // star brightness (0 = none)

float hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

void main() {
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= size.x || px.y >= size.y) return;
    vec2 uv = (vec2(px) + 0.5) / vec2(size);
    vec3 d = uv_to_dir(uv);
    vec3 c;
    if (d.y >= 0.0) {
        float t = pow(1.0 - d.y, 4.0);
        c = mix(zenith, horizon, t);
        // the city's glow: strongest at the horizon, patchy around it
        float patches = 0.65 + 0.35 * sin(uv.x * 37.0) * sin(uv.x * 11.0 + 1.3);
        c += glow * exp(-d.y * 9.0) * patches;
        // starlight as a faint glow (the renderer draws the stars themselves, sharp, per pixel)
        c += vec3(0.6, 0.7, 1.0) * stars * 0.004 * smoothstep(0.0, 0.6, d.y);
        c += vec3(0.6, 0.7, 1.0) * 0.06 * pow(max(dot(d, moon), 0.0), 40.0);    // haze around the moon
    } else {
        c = mix(ground, horizon * 0.4 + glow * 0.3, exp(d.y * 30.0));
    }
    imageStore(dst, px, vec4(c, 1.0));
}
"""

PREFILTER_CS = VERSION + "layout (local_size_x = 8, local_size_y = 8) in;\n" + COMMON + """
layout (rgba16f, binding = 0) writeonly uniform image2D dst;
uniform sampler2D src;
uniform ivec2 size;
uniform float roughness;
uniform float src_texel_sa;   // solid angle of one source texel at level 0
uniform int samples;

float d_ggx(float ndh, float rough) {
    float a = rough * rough;
    float a2 = a * a;
    float d = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d);
}

void main() {
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= size.x || px.y >= size.y) return;
    vec3 n = uv_to_dir((vec2(px) + 0.5) / vec2(size));
    if (roughness <= 0.0) {
        imageStore(dst, px, vec4(textureLod(src, dir_to_uv(n), 0.0).rgb, 1.0));
        return;
    }
    vec3 sum = vec3(0.0);
    float weight = 0.0;
    for (int i = 0; i < samples; i++) {
        vec2 xi = vec2(float(i) / float(samples), radical_inverse(uint(i)));
        vec3 h = sample_ggx(xi, n, roughness);
        vec3 l = normalize(2.0 * dot(n, h) * h - n);
        float ndl = dot(n, l);
        if (ndl > 0.0) {
            float ndh = max(dot(n, h), 0.0);
            float pdf = d_ggx(ndh, roughness) * 0.25 + 1e-4;
            float sa_sample = 1.0 / (float(samples) * pdf);
            float lod = max(0.5 * log2(sa_sample / src_texel_sa) + 1.0, 0.0);
            sum += textureLod(src, dir_to_uv(l), lod).rgb * ndl;
            weight += ndl;
        }
    }
    imageStore(dst, px, vec4(sum / max(weight, 1e-4), 1.0));
}
"""

BRDF_CS = VERSION + "layout (local_size_x = 8, local_size_y = 8) in;\n" + COMMON + """
layout (rg16f, binding = 0) writeonly uniform image2D dst;
uniform int size;

float g_schlick(float ndv, float rough) {
    float k = rough * rough / 2.0;
    return ndv / (ndv * (1.0 - k) + k);
}

void main() {
    ivec2 px = ivec2(gl_GlobalInvocationID.xy);
    if (px.x >= size || px.y >= size) return;
    float ndv = max((float(px.x) + 0.5) / float(size), 1e-3);
    float rough = (float(px.y) + 0.5) / float(size);
    vec3 v = vec3(sqrt(1.0 - ndv * ndv), 0.0, ndv);
    vec3 n = vec3(0.0, 0.0, 1.0);
    float a = 0.0, b = 0.0;
    const int SAMPLES = 256;
    for (int i = 0; i < SAMPLES; i++) {
        vec2 xi = vec2(float(i) / float(SAMPLES), radical_inverse(uint(i)));
        vec3 h = sample_ggx(xi, n, rough);
        vec3 l = normalize(2.0 * dot(v, h) * h - v);
        float ndl = max(l.z, 0.0);
        float ndh = max(h.z, 0.0);
        float vdh = max(dot(v, h), 0.0);
        if (ndl > 0.0) {
            float g = g_schlick(ndv, rough) * g_schlick(ndl, rough);
            float gv = g * vdh / (ndh * ndv);
            float fc = pow(1.0 - vdh, 5.0);
            a += (1.0 - fc) * gv;
            b += fc * gv;
        }
    }
    imageStore(dst, px, vec4(a / float(SAMPLES), b / float(SAMPLES), 0.0, 0.0));
}
"""

# ---------------------------------------------------------------------------- helpers
SH_A = (1.0, 2.0 / 3.0, 2.0 / 3.0, 2.0 / 3.0, 0.25, 0.25, 0.25, 0.25, 0.25)    # A_l / pi


def sh_basis(d: np.ndarray) -> np.ndarray:
    """The nine real spherical-harmonic basis values for N x 3 unit directions."""
    x, y, z = d[..., 0], d[..., 1], d[..., 2]
    return np.stack([
        np.full_like(x, 0.282095),
        0.488603 * y, 0.488603 * z, 0.488603 * x,
        1.092548 * x * y, 1.092548 * y * z, 0.315392 * (3.0 * z * z - 1.0),
        1.092548 * x * z, 0.546274 * (x * x - y * y)], axis=-1)


def equirect_dirs(w: int, h: int) -> np.ndarray:
    u = (np.arange(w) + 0.5) / w
    v = (np.arange(h) + 0.5) / h
    phi = (u - 0.5) * 2 * math.pi
    th = v * math.pi
    st = np.sin(th)[:, None]
    return np.stack([st * np.cos(phi)[None, :], np.repeat(np.cos(th)[:, None], w, 1), st * np.sin(phi)[None, :]],
                    axis=-1)


def project_sh(rgb: np.ndarray) -> np.ndarray:
    """Diffuse-irradiance SH (9 x 3) from an equirect panorama, pre-scaled so E(n)/pi = sum(c * Y(n))."""
    h, w = rgb.shape[:2]
    d = equirect_dirs(w, h)
    th = (np.arange(h) + 0.5) / h * math.pi
    sa = (2 * math.pi / w) * (math.pi / h) * np.sin(th)[:, None]
    basis = sh_basis(d)                                       # h x w x 9
    coeffs = np.einsum("hwk,hwc,hw->kc", basis, rgb.astype(np.float64), sa)
    return (coeffs * np.array(SH_A)[:, None]).astype(np.float32)


def sh_irradiance(coeffs: np.ndarray, n) -> np.ndarray:
    """Evaluate pre-scaled SH (E/pi) for unit direction(s) ``n`` (tests and tools)."""
    return sh_basis(np.asarray(n, np.float64)) @ coeffs


def sun_direction(elevation: float, azimuth: float) -> np.ndarray:
    """Unit vector towards the sun from elevation above the horizon and azimuth (radians, 0 = +X, pi/2 = +Z)."""
    ce = math.cos(elevation)
    return np.array([ce * math.cos(azimuth), math.sin(elevation), ce * math.sin(azimuth)], np.float32)


def sun_transmittance(sun, haze: float = 1.0) -> np.ndarray:
    """Colour of sunlight after crossing the atmosphere towards ``sun`` (linear, 1 = unfiltered)."""
    k_r = np.array([5.5e-6, 13.0e-6, 22.4e-6])
    k_m = 21e-6 * haze
    s = np.asarray(sun, np.float64)
    s = s / np.linalg.norm(s)
    o = np.array([0.0, 6371e3 + 1.0, 0.0])
    b = 2 * s @ o
    c = o @ o - 6471e3 ** 2
    t_far = (-b + math.sqrt(max(b * b - 4 * c, 0.0))) / 2
    n = 64
    ts = (np.arange(n) + 0.5) / n * t_far
    pts = o[None, :] + s[None, :] * ts[:, None]
    hgt = np.linalg.norm(pts, axis=1) - 6371e3
    if (hgt < 0).any():
        return np.zeros(3, np.float32)
    od_r = np.exp(-hgt / 8e3).sum() * t_far / n
    od_m = np.exp(-hgt / 1.2e3).sum() * t_far / n
    return np.exp(-(k_r * od_r + k_m * od_m)).astype(np.float32)


_BRDF: dict[int, object] = {}


def brdf_lut(ctx, size: int = 128):
    """The split-sum BRDF table (scale, bias) by (n.v, roughness), made once per context."""
    tex = _BRDF.get(id(ctx))
    if tex is None:
        tex = ctx.texture((size, size), 2, dtype="f2")
        tex.filter = (ctx.LINEAR, ctx.LINEAR)
        tex.repeat_x = tex.repeat_y = False
        cs = ctx.compute_shader(BRDF_CS)
        cs["size"].value = size
        tex.bind_to_image(0, read=False, write=True, level=0, format=GL_RG16F)
        cs.run((size + 7) // 8, (size + 7) // 8)
        ctx.memory_barrier()
        cs.release()
        _BRDF[id(ctx)] = tex
    return tex


# ---------------------------------------------------------------------------- the environment
class Environment:
    """A sky panorama and its lighting maps.

    ``sun`` is the unit direction towards the sun and ``sun_color`` its linear
    radiance times intensity (used by the renderer as the main light).
    ``intensity`` scales the image-based light; ``rotation`` turns the sky (radians).
    """

    SPEC_SIZE = (512, 256)
    SPEC_LEVELS = 6

    def __init__(self, ctx, panorama, *, sun=(0.3, 0.8, 0.5), sun_color=(3.0, 2.9, 2.7), intensity: float = 1.0,
                 rotation: float = 0.0, background=None, samples: int = 96):
        self.ctx = ctx
        self.panorama = panorama                 # moderngl RGBA16F texture with mipmaps
        self.background = background or panorama
        self.sun = np.asarray(sun, np.float32) / max(float(np.linalg.norm(sun)), 1e-6)
        self.sun_color = tuple(float(c) for c in sun_color)
        self.intensity = float(intensity)
        self.rotation = float(rotation)
        self.sun_disc = True
        self.stars = 0.0                # star brightness drawn by the renderer's sky (night skies)
        self.brdf = brdf_lut(ctx)
        self.specular = self._prefilter(samples)
        self.sh = self._irradiance()

    # ------------------------------------------------------------------ builders
    @classmethod
    def sky(cls, ctx, *, elevation: float = math.radians(35), azimuth: float = math.radians(60), haze: float = 1.0,
            brightness: float = 1.0, sun_intensity: float = 6.0, ground=(90, 84, 76), size=(1024, 512),
            samples: int = 96) -> Environment:
        """A clear sky with the sun at ``elevation``/``azimuth``; ``haze`` thickens the air (1 = clear)."""
        sun = sun_direction(elevation, azimuth)
        tint = sun_transmittance(sun, haze)
        sun_color = tuple(float(c) * sun_intensity for c in tint)
        w, h = size
        tex = _float_texture(ctx, size)
        cs = ctx.compute_shader(SKY_CS)
        gl_lin = [_srgb_lin(c) for c in ground]
        ground_light = [sun_color[i] * max(float(sun[1]), 0.0) + 0.5 * brightness for i in range(3)]
        cs["size"].value = (w, h)
        cs["sun"].value = tuple(float(v) for v in sun)
        cs["haze"].value = float(haze)
        cs["scale"].value = 20.0 * float(brightness)
        cs["ground"].value = tuple(gl_lin)
        cs["ground_light"].value = tuple(ground_light)
        tex.bind_to_image(0, read=False, write=True, level=0, format=GL_RGBA16F)
        cs.run((w + 7) // 8, (h + 7) // 8)
        ctx.memory_barrier()
        cs.release()
        tex.build_mipmaps()
        env = cls(ctx, tex, sun=sun, sun_color=sun_color, samples=samples)
        env.haze = haze
        return env

    @classmethod
    def night(cls, ctx, *, zenith=(6, 8, 22), horizon=(40, 26, 70), glow=(150, 60, 130), ground=(8, 8, 12),
              moon_elevation: float = math.radians(38), moon_azimuth: float = math.radians(-60),
              moon_color=(170, 190, 255), moon_intensity: float = 0.35, stars: float = 1.0, brightness: float = 1.0,
              size=(1024, 512), samples: int = 96) -> Environment:
        """A night sky: a dark gradient, the glow of a city along the horizon, stars and a moon.

        The moon is the main light: a dim, cool directional light that still casts shadows.
        Colours are sRGB; ``brightness`` scales the whole sky.
        """
        moon = sun_direction(moon_elevation, moon_azimuth)
        w, h = size
        tex = _float_texture(ctx, size)
        cs = ctx.compute_shader(NIGHT_CS)
        k = 0.25 * float(brightness)

        def lin(c, scale=k):
            return tuple(_srgb_lin(v) * scale for v in c)

        cs["size"].value = (w, h)
        cs["zenith"].value = lin(zenith)
        cs["horizon"].value = lin(horizon)
        cs["glow"].value = lin(glow)
        cs["ground"].value = lin(ground)
        cs["moon"].value = tuple(float(v) for v in moon)
        cs["stars"].value = float(stars) * 0.5
        tex.bind_to_image(0, read=False, write=True, level=0, format=GL_RGBA16F)
        cs.run((w + 7) // 8, (h + 7) // 8)
        ctx.memory_barrier()
        cs.release()
        tex.build_mipmaps()
        color = tuple(_srgb_lin(c) * moon_intensity for c in moon_color)
        env = cls(ctx, tex, sun=moon, sun_color=color, samples=samples)
        env.stars = float(stars) * 0.5 * float(brightness)
        return env

    @classmethod
    def from_hdr(cls, ctx, image, *, sun=None, sun_intensity: float | None = None, intensity: float = 1.0,
                 max_width: int = 2048, samples: int = 96) -> Environment:
        """From an HDR panorama (H x W x 3 float array or a .hdr path).

        The sun's direction and colour are found from the brightest spot unless given.
        """
        if not isinstance(image, np.ndarray):
            from .hdr import load_hdr

            image = load_hdr(image)
        rgb = np.asarray(image, np.float32)[..., :3]
        while rgb.shape[1] > max_width:
            rgb = 0.25 * (rgb[0::2, 0::2] + rgb[1::2, 0::2] + rgb[0::2, 1::2] + rgb[1::2, 1::2])
        h, w = rgb.shape[:2]
        found_dir, found_color = estimate_sun(rgb)
        sun_dir = found_dir if sun is None else np.asarray(sun, np.float32)
        color = found_color
        if sun_intensity is not None:
            color = found_color / max(float(found_color.max()), 1e-6) * sun_intensity
        clamped = _clamp_sun(rgb)
        tex = _float_texture(ctx, (w, h), np.concatenate([clamped, np.ones((h, w, 1), np.float32)], axis=2))
        tex.build_mipmaps()
        bg = _float_texture(ctx, (w, h), np.concatenate([rgb, np.ones((h, w, 1), np.float32)], axis=2))
        bg.build_mipmaps()
        env = cls(ctx, tex, sun=sun_dir, sun_color=tuple(color), intensity=intensity, background=bg, samples=samples)
        env.sun_disc = False                    # the photo already shows the sun
        return env

    # ------------------------------------------------------------------ derived maps
    def _prefilter(self, samples: int):
        ctx = self.ctx
        w, h = self.SPEC_SIZE
        tex = _float_texture(ctx, (w, h), mipmaps=True, levels=self.SPEC_LEVELS)
        cs = ctx.compute_shader(PREFILTER_CS)
        src = self.panorama
        src.use(0)
        cs["src"].value = 0
        sw, sh = src.size
        cs["src_texel_sa"].value = 4 * math.pi / (sw * sh)
        cs["samples"].value = int(samples)
        for level in range(self.SPEC_LEVELS):
            lw, lh = max(1, w >> level), max(1, h >> level)
            cs["size"].value = (lw, lh)
            cs["roughness"].value = level / (self.SPEC_LEVELS - 1)
            tex.bind_to_image(0, read=False, write=True, level=level, format=GL_RGBA16F)
            cs.run((lw + 7) // 8, (lh + 7) // 8)
        ctx.memory_barrier()
        cs.release()
        tex.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
        return tex

    def _irradiance(self) -> np.ndarray:
        src = self.panorama
        w, h = src.size
        level = 0
        while (w >> level) > 64 and level < 12:
            level += 1
        lw, lh = max(1, w >> level), max(1, h >> level)
        raw = np.frombuffer(src.read(level=level), np.float16).astype(np.float32).reshape(lh, lw, 4)
        return project_sh(raw[..., :3])

    def irradiance(self, n) -> np.ndarray:
        """Diffuse light (E/pi, linear) arriving at a surface facing ``n``."""
        return sh_irradiance(self.sh, n) * self.intensity

    def release(self) -> None:
        for t in {id(self.panorama): self.panorama, id(self.background): self.background}.values():
            t.release()
        self.specular.release()


class EnvironmentBlend:
    """Two environments seen as one, ``t`` of the way from ``a`` to ``b`` (0..1).

    The renderer cross-fades the two skies and their reflections; the diffuse light, the stars and the sun
    blend here. Nothing is copied or baked, so ``t`` can change every frame (a day passing, a storm rolling
    in). The blend owns no textures: release ``a`` and ``b`` themselves. Two skies drawn from the same
    gradient shader blend exactly into the sky between them. ``sun``, ``sun_color`` and ``sun_disc`` may be
    set after ``set``, to move the light on a path of its own.
    """

    SPEC_LEVELS = Environment.SPEC_LEVELS

    def __init__(self, a: Environment, b: Environment, t: float = 0.0):
        self.a, self.b = a, b
        self.ctx = a.ctx
        self.set(t)

    def set(self, t: float) -> EnvironmentBlend:
        a, b = self.a, self.b
        t = self.mix = min(1.0, max(0.0, float(t)))
        self.second = b                              # the renderer reads ``second`` and ``mix``
        self.panorama, self.background, self.specular, self.brdf = a.panorama, a.background, a.specular, a.brdf
        self.rotation = a.rotation
        self.intensity = a.intensity + (b.intensity - a.intensity) * t
        self.sh = np.asarray(a.sh) * (1.0 - t) + np.asarray(b.sh) * t
        sun = np.asarray(a.sun) * (1.0 - t) + np.asarray(b.sun) * t
        self.sun = (sun / max(float(np.linalg.norm(sun)), 1e-6)).astype(np.float32)
        self.sun_color = tuple(x + (y - x) * t for x, y in zip(a.sun_color, b.sun_color, strict=True))
        self.sun_disc = a.sun_disc if t < 0.5 else b.sun_disc
        self.stars = getattr(a, "stars", 0.0) * (1.0 - t) + getattr(b, "stars", 0.0) * t
        return self

    def irradiance(self, n) -> np.ndarray:
        """Diffuse light (E/pi, linear) arriving at a surface facing ``n``."""
        return sh_irradiance(self.sh, n) * self.intensity

    def release(self) -> None:
        """Nothing to free: the two environments belong to whoever made them."""


def _srgb_lin(c: float) -> float:
    c /= 255.0
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _float_texture(ctx, size, data=None, mipmaps: bool = True, levels: int | None = None):
    w, h = size
    raw = None if data is None else np.ascontiguousarray(data, np.float16).tobytes()
    tex = ctx.texture((w, h), 4, raw, dtype="f2")
    if mipmaps:
        if levels is not None:
            tex.build_mipmaps(0, levels - 1)
        else:
            tex.build_mipmaps()
        tex.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
    else:
        tex.filter = (ctx.LINEAR, ctx.LINEAR)
    tex.repeat_x = True
    tex.repeat_y = False
    return tex


def estimate_sun(rgb: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Direction and colour of the brightest light in a panorama (its sun)."""
    small = rgb
    while small.shape[1] > 256:
        small = 0.25 * (small[0::2, 0::2] + small[1::2, 0::2] + small[0::2, 1::2] + small[1::2, 1::2])
    lum = small @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    y, x = np.unravel_index(int(np.argmax(lum)), lum.shape)
    h, w = lum.shape
    d = equirect_dirs(w, h)[y, x].astype(np.float32)
    # colour: the light in the bright spot beyond the sky around it, spread over its solid angle
    mask = lum >= lum[y, x] * 0.5
    th = (np.arange(h) + 0.5) / h * math.pi
    sa = (2 * math.pi / w) * (math.pi / h) * np.sin(th)[:, None]
    around = float(np.median(lum))
    excess = np.clip(small - around, 0.0, None) * mask[..., None] * sa[..., None]
    color = excess.sum(axis=(0, 1)).astype(np.float32)
    return d, color


def _clamp_sun(rgb: np.ndarray) -> np.ndarray:
    """The panorama with its brightest spot flattened, so the sun is not counted twice."""
    lum = rgb @ np.array([0.2126, 0.7152, 0.0722], np.float32)
    limit = max(float(np.percentile(lum, 99.5)) * 4.0, 1.0)
    k = np.minimum(1.0, limit / np.maximum(lum, 1e-6))
    return (rgb * k[..., None]).astype(np.float32)
