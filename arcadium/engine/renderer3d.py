"""The 3D renderer: physically based shading, sun shadows, ambient occlusion, fog and sky.

Each frame:

1. ``begin(camera, environment, lights, fog)`` starts a frame;
2. ``draw()``, ``draw_instanced()`` and ``draw_model()`` queue meshes;
3. ``render(frame)`` draws everything into the frame's HDR scene:

   * shadow maps: the sun's view split into cascades (sharp near the camera,
     wide far away), each fitted around its slice and snapped to whole texels so
     shadows never shimmer as the camera moves;
   * a depth and normal pre-pass, then screen-space ambient occlusion;
   * solid surfaces: Cook-Torrance GGX for the sun and up to 64 point and spot
     lights, plus image-based light from the environment (pre-filtered
     reflections, spherical-harmonic diffuse), occlusion, emissive light and
     height fog;
   * the sky, then see-through surfaces sorted back to front.

Units are metres. Colours are sRGB 0-255 with a separate intensity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import math3d as m3
from .material import Material, srgb_to_linear

VERSION = "#version 430\n"
MAX_LIGHTS = 64
MODES = {"opaque": 0.0, "mask": 1.0, "blend": 2.0, "add": 3.0}
MAX_CASCADES = 4
INSTANCE_FLOATS = 20            # mat4 model + vec4 tint

FRAME_BLOCK = """
layout (std140, binding = 0) uniform FrameData {
    mat4 view;
    mat4 proj;
    mat4 view_proj;
    mat4 inv_view_proj;
    vec4 camera;          // position, time
    vec4 sun_dir;         // towards the sun, shadows on
    vec4 sun_color;       // linear radiance, environment intensity
    vec4 fog_color;       // linear, density
    vec4 fog_params;      // height falloff, base height, sun scatter, max opacity
    vec4 sh[9];           // diffuse irradiance / pi
    mat4 cascade[4];      // world to shadow-atlas uv and depth
    vec4 splits;          // view distance where each cascade ends
    vec4 shadow;          // atlas texel (uv), normal bias, cascade count, softness
    vec4 viewport;        // w, h, 1/w, 1/h
    vec4 env;             // reflection levels - 1, sky rotation, ssao on, sun disc on
    vec4 counts;          // lights, metres of clear air before the fog begins
    vec4 cascade_texel;   // world size of a shadow texel per cascade
};
"""

INSTANCE_BLOCK = """
struct Instance { mat4 model; vec4 tint; };
layout (std430, binding = 2) readonly buffer Instances { Instance instances[]; };
uniform int base;
"""

COMMON = """
const float PI = 3.14159265359;

vec2 env_uv(vec3 d) {
    float c = cos(env.y), s = sin(env.y);
    d = vec3(c * d.x + s * d.z, d.y, -s * d.x + c * d.z);
    return vec2(atan(d.z, d.x) / (2.0 * PI) + 0.5, acos(clamp(d.y, -1.0, 1.0)) / PI);
}

vec3 sh_eval(vec3 n) {
    vec3 r = sh[0].rgb * 0.282095;
    r += sh[1].rgb * 0.488603 * n.y + sh[2].rgb * 0.488603 * n.z + sh[3].rgb * 0.488603 * n.x;
    r += sh[4].rgb * 1.092548 * n.x * n.y + sh[5].rgb * 1.092548 * n.y * n.z;
    r += sh[6].rgb * 0.315392 * (3.0 * n.z * n.z - 1.0);
    r += sh[7].rgb * 1.092548 * n.x * n.z + sh[8].rgb * 0.546274 * (n.x * n.x - n.y * n.y);
    return max(r, vec3(0.0));
}

vec3 apply_fog(vec3 c, vec3 p, float far_dist) {
    float density = fog_color.w;
    if (density <= 0.0) return c;
    vec3 rd = p - camera.xyz;
    float start = counts.y;
    float dist = max(min(length(rd), far_dist) - start, 0.0);
    rd = normalize(rd);
    float falloff = fog_params.x;
    float amount;
    if (falloff > 0.0) {
        float h0 = camera.y + rd.y * start - fog_params.y;
        float k = falloff * rd.y;
        float path = abs(k) > 1e-4 ? (1.0 - exp(-k * dist)) / k : dist;
        amount = density * exp(-falloff * h0) * path;
    } else {
        amount = density * dist;
    }
    float f = clamp(1.0 - exp(-amount), 0.0, fog_params.w);
    float glow = pow(max(dot(rd, sun_dir.xyz), 0.0), 8.0) * fog_params.z;
    return mix(c, fog_color.rgb + sun_color.rgb * glow * 0.05, f);
}
"""

GEOMETRY_VS = VERSION + FRAME_BLOCK + INSTANCE_BLOCK + """
layout (location = 0) in vec3 in_position;
layout (location = 1) in vec3 in_normal;
layout (location = 2) in vec2 in_uv;
layout (location = 3) in vec4 in_tangent;
out vec3 v_world;
out vec3 v_normal;
out vec4 v_tangent;
out vec2 v_uv;
out vec4 v_tint;
out float v_depth;

void main() {
    Instance inst = instances[base + gl_InstanceID];
    vec4 w = inst.model * vec4(in_position, 1.0);
    mat3 nm = transpose(inverse(mat3(inst.model)));
    v_world = w.xyz;
    v_normal = normalize(nm * in_normal);
    v_tangent = vec4(normalize(mat3(inst.model) * in_tangent.xyz + vec3(1e-9)), in_tangent.w);
    v_uv = in_uv;
    v_tint = inst.tint;
    vec4 vp = view * w;
    v_depth = -vp.z;
    gl_Position = proj * vp;
}
"""

DISSOLVE = """
// fades a solid thing out by leaving out more and more of its pixels, in an even, fine-grained pattern
bool dissolved(float alpha) {
    return alpha < 0.999 && fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715)))) >= alpha;
}
"""

MAIN_FS = VERSION + FRAME_BLOCK + COMMON + DISSOLVE + """
layout (std140, binding = 1) uniform LightData { vec4 lights[256]; };
in vec3 v_world;
in vec3 v_normal;
in vec4 v_tangent;
in vec2 v_uv;
in vec4 v_tint;
in float v_depth;
uniform sampler2D base_tex;
uniform sampler2D mr_tex;
uniform sampler2D normal_tex;
uniform sampler2D occ_tex;
uniform sampler2D emissive_tex;
uniform sampler2D brdf_lut;
uniform sampler2D env_spec;
uniform sampler2D env_spec2;      // a second environment's reflections, cross-faded by env_mix (EnvironmentBlend)
uniform float env_mix;
uniform sampler2DShadow shadow_map;
uniform sampler2D ssao_tex;
uniform sampler2D refl_tex;
uniform float refl_strength;  // how much of the planar reflection this surface shows
uniform float fog_amount;     // 1: fogged like everything else, 0: untouched (a sun or moon far away)
uniform float refl_lod;       // mip levels of the reflection, for blurring by roughness
uniform int clip_on;          // reflection pass: drop everything below the mirror
uniform vec4 clip_plane;
uniform vec4 base_factor;
uniform vec3 emissive_factor;
uniform vec4 mparams;      // metallic, roughness, normal scale, occlusion strength
uniform vec4 mflags;         // alpha cutoff, alpha mode (2 blend, 3 add), double sided, single layer
uniform vec4 rim;            // a glow along the silhouette: linear colour, how tightly it hugs the edge
uniform vec2 uv_scale;
out vec4 out_color;

float d_ggx(float ndh, float a) {
    float a2 = a * a;
    float d = ndh * ndh * (a2 - 1.0) + 1.0;
    return a2 / (PI * d * d);
}

float v_smith(float ndv, float ndl, float a) {
    float a2 = a * a;
    float gv = ndl * sqrt(ndv * ndv * (1.0 - a2) + a2);
    float gl = ndv * sqrt(ndl * ndl * (1.0 - a2) + a2);
    return 0.5 / max(gv + gl, 1e-5);
}

vec3 shade(vec3 n, vec3 v, vec3 l, vec3 diffuse, vec3 f0, float a) {
    float ndl = dot(n, l);
    if (ndl <= 0.0) return vec3(0.0);
    vec3 h = normalize(v + l);
    float ndv = max(dot(n, v), 1e-4);
    float ndh = max(dot(n, h), 0.0);
    float vdh = max(dot(v, h), 0.0);
    vec3 f = f0 + (1.0 - f0) * pow(1.0 - vdh, 5.0);
    vec3 spec = d_ggx(ndh, a) * v_smith(ndv, ndl, a) * f;
    return ((1.0 - f) * diffuse / PI + spec) * ndl;
}

float shadow_at(vec3 world, vec3 ng, float depth) {
    int count = int(shadow.z + 0.5);
    if (count == 0 || sun_dir.w < 0.5) return 1.0;
    int c = 0;
    for (; c < count; c++) {
        if (depth < splits[c]) break;
    }
    if (c >= count) return 1.0;
    float ndl = clamp(dot(ng, sun_dir.xyz), 0.0, 1.0);
    vec3 p = world + ng * cascade_texel[c] * shadow.y * (1.5 - ndl);
    vec4 s = cascade[c] * vec4(p, 1.0);
    vec2 tile = vec2(float(c % 2), float(c / 2)) * 0.5;
    float tx = shadow.x;
    vec2 lo = tile + tx * 2.0, hi = tile + 0.5 - tx * 2.0;
    float sum = 0.0;
    float r = shadow.w;
    for (int y = -1; y <= 1; y++) {
        for (int x = -1; x <= 1; x++) {
            vec2 uv = clamp(s.xy + vec2(x, y) * tx * r, lo, hi);
            sum += texture(shadow_map, vec3(uv, s.z));
        }
    }
    float lit = sum / 9.0;
    float fade = smoothstep(splits[count - 1] * 0.85, splits[count - 1], depth);
    return mix(lit, 1.0, fade);
}

void main() {
    if (clip_on == 1 && dot(vec4(v_world, 1.0), clip_plane) < 0.0) discard;
    vec2 uv = v_uv * uv_scale;
    vec4 base_c = texture(base_tex, uv) * base_factor * v_tint;
    int mode = int(mflags.y + 0.5);
    if (mode == 1 && base_c.a < mflags.x) discard;
    if (mode < 2 && dissolved(v_tint.a)) discard;
    if (mflags.w > 0.5 && base_c.a < 0.02) discard;      // where it has faded away it hides nothing
    vec3 ng = normalize(v_normal);
    if (mflags.z > 0.5 && !gl_FrontFacing) ng = -ng;
    vec3 n = ng;
    vec3 t = v_tangent.xyz - ng * dot(ng, v_tangent.xyz);
    if (dot(t, t) > 1e-8) {
        t = normalize(t);
        vec3 b = cross(ng, t) * (v_tangent.w < 0.0 ? -1.0 : 1.0);
        vec3 tn = texture(normal_tex, uv).xyz * 2.0 - 1.0;
        tn.xy *= mparams.z;
        n = normalize(t * tn.x + b * tn.y + ng * max(tn.z, 1e-3));
    }
    vec4 mr = texture(mr_tex, uv);
    float metallic = clamp(mparams.x * mr.b, 0.0, 1.0);
    float rough = clamp(mparams.y * mr.g, 0.045, 1.0);
    float a = rough * rough;
    vec3 v = normalize(camera.xyz - v_world);
    float ndv = max(dot(n, v), 1e-4);
    vec3 diffuse = base_c.rgb * (1.0 - metallic);
    vec3 f0 = mix(vec3(0.04), base_c.rgb, metallic);

    vec3 color = shade(n, v, sun_dir.xyz, diffuse, f0, a) * sun_color.rgb * shadow_at(v_world, ng, v_depth);

    int count = int(counts.x + 0.5);
    for (int i = 0; i < count; i++) {
        vec4 lp = lights[i * 4];
        vec4 lc = lights[i * 4 + 1];
        vec3 d = lp.xyz - v_world;
        float dist2 = dot(d, d);
        float range = lp.w;
        if (dist2 > range * range) continue;
        vec3 l = d * inversesqrt(max(dist2, 1e-8));
        float x = dist2 / (range * range);
        float window = clamp(1.0 - x * x, 0.0, 1.0);
        float att = window * window / max(dist2, 0.01);
        if (lc.w > 0.5) {
            vec4 ld = lights[i * 4 + 2];
            vec4 le = lights[i * 4 + 3];
            float cd = dot(-l, ld.xyz);
            att *= smoothstep(ld.w, le.x, cd);
        }
        if (att <= 0.0) continue;
        color += shade(n, v, l, diffuse, f0, a) * lc.rgb * att;
    }

    float ao = mix(1.0, texture(occ_tex, uv).r, mparams.w);
    if (env.z > 0.5) ao *= texture(ssao_tex, gl_FragCoord.xy * viewport.zw).r;
    vec3 fr = f0 + (max(vec3(1.0 - rough), f0) - f0) * pow(1.0 - ndv, 5.0);
    vec2 ab = texture(brdf_lut, vec2(ndv, rough)).rg;
    vec3 r = reflect(-v, n);
    vec3 env_r = textureLod(env_spec, env_uv(r), rough * env.x).rgb;
    if (env_mix > 0.0) env_r = mix(env_r, textureLod(env_spec2, env_uv(r), rough * env.x).rgb, env_mix);
    if (refl_strength > 0.0) {
        // the mirrored scene, seen at this pixel; the normal map ripples it, roughness blurs it
        vec2 suv = gl_FragCoord.xy * viewport.zw + (n.xz - ng.xz) * 0.035;
        vec3 mirror = textureLod(refl_tex, suv, rough * refl_lod).rgb / max(sun_color.w, 1e-3);
        env_r = mix(env_r, mirror, refl_strength);
    }
    vec3 spec_ibl = env_r * (fr * ab.x + ab.y);
    vec3 diff_ibl = sh_eval(n) * diffuse * (1.0 - fr);
    float spec_occ = clamp(pow(ndv + ao, exp2(-16.0 * a - 1.0)) - 1.0 + ao, 0.0, 1.0);
    color += (diff_ibl * ao + spec_ibl * spec_occ) * sun_color.w;
    color *= abs(v_tangent.w);               // shade baked into the vertices (MeshData.shaded)
    color += emissive_factor * texture(emissive_tex, uv).rgb * v_tint.rgb;     // tints colour the glow too
    float edge = rim.w > 0.0 ? pow(1.0 - clamp(dot(n, v), 0.0, 1.0), rim.w) : 0.0;
    color += rim.rgb * v_tint.rgb * edge;
    vec3 fogged = apply_fog(color, v_world, 1e9);
    if (mode == 3) fogged -= apply_fog(vec3(0.0), v_world, 1e9);     // added light dims with distance, no more
    color = mix(color, fogged, fog_amount);
    // a light right against a mirror-smooth surface can exceed what a 16-bit target holds; one bad
    // pixel would otherwise smear across the frame through the bloom
    if (any(isnan(color)) || any(isinf(color))) color = vec3(0.0);
    color = min(color, vec3(30000.0));
    float alpha = mode >= 2 ? base_c.a : 1.0;
    // a see-through body turns solid towards its glowing edge, as a soap bubble or a ghost does
    if (mode == 2 && edge > 0.0) alpha = min(alpha * mix(1.0, 1.0 / max(base_factor.a, 0.05), edge), 1.0);
    out_color = vec4(color * alpha, mode == 3 ? 0.0 : alpha);        // 3 (add): light on top of what is behind
}
"""

DEPTH_FS = VERSION + DISSOLVE + """
in vec2 v_uv;
in vec4 v_tint;
uniform sampler2D base_tex;
uniform vec4 base_factor;
uniform vec4 mflags;
uniform vec2 uv_scale;
void main() {
    if (int(mflags.y + 0.5) == 1 && texture(base_tex, v_uv * uv_scale).a * base_factor.a * v_tint.a < mflags.x) discard;
    if (int(mflags.y + 0.5) < 2 && dissolved(v_tint.a)) discard;
}
"""

SHADOW_VS = VERSION + INSTANCE_BLOCK + """
layout (location = 0) in vec3 in_position;
layout (location = 2) in vec2 in_uv;
uniform mat4 light_vp;
out vec2 v_uv;
out vec4 v_tint;
void main() {
    Instance inst = instances[base + gl_InstanceID];
    v_uv = in_uv;
    v_tint = inst.tint;
    gl_Position = light_vp * inst.model * vec4(in_position, 1.0);
}
"""

PREPASS_FS = VERSION + FRAME_BLOCK + DISSOLVE + """
in vec3 v_normal;
in vec2 v_uv;
in vec4 v_tint;
uniform sampler2D base_tex;
uniform vec4 base_factor;
uniform vec4 mflags;
uniform vec2 uv_scale;
out vec4 out_normal;
void main() {
    if (int(mflags.y + 0.5) == 1 && texture(base_tex, v_uv * uv_scale).a * base_factor.a * v_tint.a < mflags.x) discard;
    if (int(mflags.y + 0.5) < 2 && dissolved(v_tint.a)) discard;
    vec3 n = normalize(mat3(view) * normalize(v_normal));
    if (mflags.z > 0.5 && !gl_FrontFacing) n = -n;
    out_normal = vec4(n * 0.5 + 0.5, 1.0);
}
"""

FULLSCREEN_VS = VERSION + """
out vec2 v_uv;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 1.0, 1.0);       // on the far plane
}
"""

SSAO_FS = VERSION + FRAME_BLOCK + """
in vec2 v_uv;
uniform sampler2D depth_tex;
uniform sampler2D normal_tex;
uniform vec3 kernel[16];
uniform float radius;
uniform float strength;
uniform mat4 inv_proj;
out float ao;

vec3 view_pos(vec2 uv) {
    float d = texture(depth_tex, uv).r;
    vec4 p = inv_proj * vec4(uv * 2.0 - 1.0, d * 2.0 - 1.0, 1.0);
    return p.xyz / p.w;
}

float hash(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

void main() {
    float d = texture(depth_tex, v_uv).r;
    if (d >= 1.0) { ao = 1.0; return; }
    vec3 p = view_pos(v_uv);
    vec3 n = normalize(texture(normal_tex, v_uv).xyz * 2.0 - 1.0);
    float ang = hash(floor(gl_FragCoord.xy)) * 6.2831853;
    vec3 rv = vec3(cos(ang), sin(ang), 0.0);
    vec3 t = normalize(rv - n * dot(rv, n));
    vec3 b = cross(n, t);
    mat3 tbn = mat3(t, b, n);
    float occ = 0.0;
    for (int i = 0; i < 16; i++) {
        vec3 s = p + tbn * kernel[i] * radius;
        vec4 q = proj * vec4(s, 1.0);
        vec2 suv = q.xy / q.w * 0.5 + 0.5;
        if (suv.x < 0.0 || suv.y < 0.0 || suv.x > 1.0 || suv.y > 1.0) continue;
        float sz = view_pos(suv).z;
        float range = smoothstep(0.0, 1.0, radius / max(abs(p.z - sz), 1e-4));
        occ += (sz >= s.z + 0.02 * radius ? 1.0 : 0.0) * range;
    }
    ao = pow(clamp(1.0 - occ / 16.0, 0.0, 1.0), strength);
}
"""

BLUR_FS = VERSION + """
in vec2 v_uv;
uniform sampler2D src;
uniform sampler2D depth_tex;
uniform vec2 texel;
uniform float near;
uniform float far;
out float ao;

float lin(float d) { float z = d * 2.0 - 1.0; return 2.0 * near * far / (far + near - z * (far - near)); }

void main() {
    float center = lin(texture(depth_tex, v_uv).r);
    float sum = 0.0, wsum = 0.0;
    for (int y = -2; y <= 1; y++) {
        for (int x = -2; x <= 1; x++) {
            vec2 uv = v_uv + (vec2(x, y) + 0.5) * texel;
            float w = 1.0 / (1e-3 + abs(lin(texture(depth_tex, uv).r) - center) / max(center, 1e-3) * 30.0);
            sum += texture(src, uv).r * w;
            wsum += w;
        }
    }
    ao = sum / max(wsum, 1e-5);
}
"""

SKY_FS = VERSION + FRAME_BLOCK + COMMON + """
in vec2 v_uv;
uniform sampler2D sky_tex;
uniform sampler2D sky_tex2;  // a second sky, cross-faded by env_mix (EnvironmentBlend)
uniform float env_mix;
uniform float sun_size;      // cosine of the disc's angular radius
uniform float stars;         // star brightness for night skies (0 = none)
out vec4 out_color;

float star_hash(vec2 p) {
    p = fract(p * vec2(123.34, 456.21));
    p += dot(p, p + 45.32);
    return fract(p.x * p.y);
}

// Stars drawn per pixel, so they stay pin-sharp at any resolution.
vec3 starfield(vec3 dir) {
    vec2 sc = vec2(atan(dir.z, dir.x), asin(clamp(dir.y, -1.0, 1.0))) * 180.0;
    vec2 cell = floor(sc);
    float h = star_hash(cell);
    if (h < 0.985) return vec3(0.0);
    vec2 centre = vec2(star_hash(cell + 3.1), star_hash(cell + 7.7)) * 0.6 + 0.2;
    float px = max(fwidth(sc.x), 1e-4);
    float d = length(fract(sc) - centre) / px;
    float b = star_hash(cell + 1.7);
    vec3 tint = mix(vec3(0.75, 0.82, 1.0), vec3(1.0, 0.9, 0.78), star_hash(cell + 5.3));
    return tint * (0.4 + 2.2 * b * b) * exp(-d * d * 1.6) * smoothstep(0.03, 0.3, dir.y);
}

void main() {
    vec4 p = inv_view_proj * vec4(v_uv * 2.0 - 1.0, 1.0, 1.0);
    vec3 dir = normalize(p.xyz / p.w - camera.xyz);
    vec3 c = textureLod(sky_tex, env_uv(dir), 0.0).rgb;
    if (env_mix > 0.0) c = mix(c, textureLod(sky_tex2, env_uv(dir), 0.0).rgb, env_mix);
    c *= sun_color.w;
    if (stars > 0.0) c += starfield(dir) * stars;
    if (env.w > 0.5) {
        float cd = dot(dir, sun_dir.xyz);
        float edge = 1.0 - sun_size;
        float disc = smoothstep(sun_size - edge * 0.15, sun_size + edge * 0.05, cd);
        float limb = 0.6 + 0.4 * sqrt(clamp((cd - sun_size) / edge, 0.0, 1.0));
        c += sun_color.rgb * disc * limb * 30.0 * smoothstep(-0.02, 0.02, dir.y);
    }
    c = apply_fog(c, camera.xyz + dir * 1e4, 1e4);
    out_color = vec4(c, 1.0);
}
"""


# ---------------------------------------------------------------------------- scene objects
@dataclass
class Camera:
    """A perspective camera (``fov`` is vertical, in degrees).

    ``shift`` slides the picture off the lens axis, right and up, in halves of the frame's width and height: a view
    camera's shift lens. A level camera can so look down on a table while everything upright stays upright.
    """

    position: tuple = (0.0, 2.0, 6.0)
    target: tuple = (0.0, 0.5, 0.0)
    up: tuple = (0.0, 1.0, 0.0)
    fov: float = 60.0
    near: float = 0.1
    far: float = 1000.0
    shift: tuple = (0.0, 0.0)

    def view(self) -> np.ndarray:
        return m3.look_at(self.position, self.target, self.up)

    def projection(self, aspect: float) -> np.ndarray:
        m = m3.perspective(math.radians(self.fov), aspect, self.near, self.far)
        m[0, 2], m[1, 2] = self.shift
        return m


@dataclass
class PointLight:
    position: tuple
    color: tuple = (255, 255, 255)
    intensity: float = 10.0          # brightness at 1 m
    range: float = 10.0              # fades to nothing here


@dataclass
class SpotLight:
    position: tuple
    direction: tuple
    color: tuple = (255, 255, 255)
    intensity: float = 20.0
    range: float = 15.0
    angle: float = math.radians(30)  # half-angle of the cone
    blend: float = 0.25              # share of the cone that fades out


@dataclass
class Fog:
    """Height fog: thick low down, thinning with altitude. ``color`` None follows the sky."""

    density: float = 0.01
    height_falloff: float = 0.08
    base_height: float = 0.0
    color: tuple | None = None
    sun_scatter: float = 1.0
    max_opacity: float = 1.0
    start: float = 0.0               # metres of clear air in front of the camera (a side view's play space)


@dataclass
class _Item:
    mesh: object
    material: Material
    base: int
    count: int
    center: np.ndarray
    radius: float
    sort_key: float = 0.0
    tags: dict = field(default_factory=dict)


def _gl(tex, default):
    if tex is None:
        return default
    return getattr(tex, "gl", tex)


def _plane(p) -> tuple[np.ndarray, float]:
    """A mirror plane as (unit normal, d) with n.p + d = 0, from a height or an (nx, ny, nz, d) tuple."""
    if np.ndim(p) == 0:
        return np.array([0.0, 1.0, 0.0]), -float(p)
    a = np.asarray(p, np.float64)
    k = float(np.linalg.norm(a[:3])) or 1.0
    return a[:3] / k, float(a[3]) / k


def _lin(c) -> tuple[float, float, float]:
    return tuple(srgb_to_linear(v) for v in c[:3])


def _write(fbo, colour: bool, depth: bool) -> None:
    """What drawing into ``fbo`` changes. (The masks belong to the framebuffer, and only a fresh ``use()`` is sure to
    apply them.)"""
    viewport = fbo.viewport
    fbo.color_mask = (colour,) * 4
    fbo.depth_mask = depth
    fbo.use()
    fbo.viewport = viewport


class Renderer3D:
    """Forward PBR renderer drawing into an engine ``Frame``."""

    def __init__(self, ctx, size, *, shadow_size: int = 2048, cascades: int = 3, ssao: bool = True):
        self.ctx = ctx
        self.shadow_size = int(shadow_size)
        self.cascades = max(0, min(MAX_CASCADES, int(cascades)))
        self.ssao = ssao
        self.shadow_near = 0.0           # nothing nearer than this needs a shadow (a side view's empty foreground)
        self.shadow_distance = 120.0
        self.shadow_softness = 1.0
        self.normal_bias = 1.2
        self.ssao_radius = 0.5
        self.ssao_strength = 1.4
        self.time = 0.0
        self.reflection_plane = None     # mirror plane: a height (y up), a plane (nx, ny, nz, d) with n.p + d = 0, or None
        self.reflection_scale = 0.5      # reflection resolution as a share of the frame
        self._refl = None
        self._mirror_on = False          # the reflection texture holds this frame's mirror image
        self._values: dict = {}          # what each program's material uniforms were last set to
        self._forget()
        self._cull = "back"

        self.main = ctx.program(vertex_shader=GEOMETRY_VS, fragment_shader=MAIN_FS)
        self.prepass = ctx.program(vertex_shader=GEOMETRY_VS, fragment_shader=PREPASS_FS)
        self.depth = ctx.program(vertex_shader=SHADOW_VS, fragment_shader=DEPTH_FS)
        self.ssao_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=SSAO_FS)
        self.blur_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=BLUR_FS)
        self.sky_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=SKY_FS)
        self._quad = {p: ctx.vertex_array(p, []) for p in (self.ssao_prog, self.blur_prog, self.sky_prog)}
        for prog, names in ((self.main, ("base_tex", "mr_tex", "normal_tex", "occ_tex", "emissive_tex", "brdf_lut",
                                         "env_spec", "shadow_map", "ssao_tex", "refl_tex")),
                            (self.prepass, ("base_tex",)), (self.depth, ("base_tex",))):
            for unit, name in enumerate(names):
                _set(prog, name, unit)
        self.frame_ubo = ctx.buffer(reserve=FRAME_FLOATS * 4)
        self.frame_ubo_refl = ctx.buffer(reserve=FRAME_FLOATS * 4)
        self.light_ubo = ctx.buffer(reserve=MAX_LIGHTS * 64)
        self.instance_capacity = 1024
        self.instance_ssbo = ctx.buffer(reserve=self.instance_capacity * INSTANCE_FLOATS * 4)
        self.white = ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
        self.flat = ctx.texture((1, 1), 4, bytes((128, 128, 255, 255)))
        self.black = ctx.texture((1, 1), 4, b"\x00\x00\x00\xff")
        self.shadow_tex = ctx.depth_texture((self.shadow_size * 2, self.shadow_size * 2))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (ctx.LINEAR, ctx.LINEAR)
        self.shadow_tex.repeat_x = self.shadow_tex.repeat_y = False
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)
        rng = np.random.default_rng(7)
        kernel = []
        for i in range(16):
            v = rng.normal(size=3)
            v[2] = abs(v[2]) + 0.15
            v /= np.linalg.norm(v)
            s = (i + 1) / 16.0
            kernel.append(v * (0.1 + 0.9 * s * s) * rng.uniform(0.6, 1.0))
        self.ssao_prog["kernel"].write(np.array(kernel, np.float32).tobytes())
        self.size = (0, 0)
        self.resize(size)
        self.items: list[_Item] = []
        self.rows: list[np.ndarray] = []
        self.count = 0
        self.stats = {}

    # ------------------------------------------------------------------ targets
    def resize(self, size) -> None:
        size = (max(1, int(size[0])), max(1, int(size[1])))
        if size == self.size:
            return
        self._release_targets()
        self.size = size
        ctx = self.ctx
        self.pre_depth = ctx.depth_texture(size)
        self.pre_depth.filter = (ctx.NEAREST, ctx.NEAREST)
        self.pre_normal = ctx.texture(size, 4)
        self.pre_normal.filter = (ctx.NEAREST, ctx.NEAREST)
        self.pre_fbo = ctx.framebuffer(color_attachments=[self.pre_normal], depth_attachment=self.pre_depth)
        half = (max(1, size[0] // 2), max(1, size[1] // 2))
        self.ao_raw = ctx.texture(half, 1, dtype="f2")
        self.ao_tex = ctx.texture(half, 1, dtype="f2")
        for t in (self.ao_raw, self.ao_tex):
            t.filter = (ctx.LINEAR, ctx.LINEAR)
            t.repeat_x = t.repeat_y = False
        self.ao_raw_fbo = ctx.framebuffer(color_attachments=[self.ao_raw])
        self.ao_fbo = ctx.framebuffer(color_attachments=[self.ao_tex])
        self.ao_fbo.clear(1.0)

    def _release_targets(self) -> None:
        for name in ("pre_fbo", "pre_depth", "pre_normal", "ao_raw_fbo", "ao_fbo", "ao_raw", "ao_tex"):
            obj = getattr(self, name, None)
            if obj is not None:
                obj.release()

    # ------------------------------------------------------------------ queue
    def begin(self, camera: Camera, environment, lights=(), fog: Fog | None = None, time: float = 0.0) -> None:
        self.camera = camera
        self.env = environment
        self.lights = list(lights)[:MAX_LIGHTS]
        self.fog = fog
        self.time = time
        self.items = []
        self.rows = []
        self.count = 0

    def draw(self, mesh, material: Material, matrix=None, tint=(1.0, 1.0, 1.0, 1.0)) -> None:
        """Queue one mesh with a 4x4 world matrix (default: at the origin)."""
        m = m3.identity() if matrix is None else np.asarray(matrix, np.float32)
        row = np.empty((1, INSTANCE_FLOATS), np.float32)
        row[0, :16] = m.T.ravel()                                      # column-major for GLSL
        row[0, 16:] = 1.0 if tint is None else tint
        turn = m[:3, :3]
        # by plain sums: most scenes queue a hundred or more of these every frame
        (a, b, c), (d, e, f), (g, h, i) = turn.tolist()
        size = math.sqrt(max(a * a + d * d + g * g, b * b + e * e + h * h, c * c + f * f + i * i))
        self.items.append(_Item(mesh, material, self.count, 1, turn @ mesh.center + m[:3, 3], float(mesh.radius * size)))
        self.rows.append(row)
        self.count += 1

    def draw_instanced(self, mesh, material: Material, matrices, tints=None) -> None:
        """Queue many copies of a mesh in one draw (N x 4 x 4 matrices, optional N x 4 linear tints).

        A tint multiplies the base colour and the emissive light, so one glowing material can take many colours.
        Its alpha fades each copy: see-through materials by their opacity, solid ones by dissolving.
        """
        mats = np.asarray(matrices, np.float32).reshape(-1, 4, 4)
        n = len(mats)
        if not n:
            return
        rows = np.empty((n, INSTANCE_FLOATS), np.float32)
        rows[:, :16] = mats.transpose(0, 2, 1).reshape(n, 16)          # column-major for GLSL
        rows[:, 16:] = 1.0 if tints is None else np.asarray(tints, np.float32).reshape(n, 4)
        centers = mats[:, :3, :3] @ mesh.center + mats[:, :3, 3]
        scales = np.sqrt((mats[:, :3, :3] ** 2).sum(axis=1)).max(axis=1)
        if n == 1:
            center, radius = centers[0], float(mesh.radius * scales[0])
        else:
            reach = (mesh.radius * scales)[:, None]
            lo, hi = (centers - reach).min(axis=0), (centers + reach).max(axis=0)
            center = (lo + hi) * 0.5
            radius = math.dist(lo, hi) * 0.5
        self.items.append(_Item(mesh, material, self.count, n, center, radius))
        self.rows.append(rows)
        self.count += n

    def draw_model(self, model, matrix=None) -> None:
        """Queue every part of an uploaded glTF model."""
        m = m3.identity() if matrix is None else np.asarray(matrix, np.float32)
        for part in model.parts:
            if part.gpu is None:
                raise RuntimeError("call model.upload(ctx) before drawing it")
            self.draw(part.gpu, part.material, m @ part.matrix)

    # ------------------------------------------------------------------ frame
    def render(self, frame) -> None:
        """Draw the queued frame into ``frame.scene_fbo`` (after ``frame.begin()``)."""
        ctx = self.ctx
        self.resize(frame.size)
        w, h = self.size
        aspect = w / h
        cam = self.camera
        view = cam.view()
        proj = cam.projection(aspect)
        self._proj = proj
        view_proj = proj @ view
        planes = m3.frustum_planes(view_proj)
        cascades = self._fit_cascades(view, aspect) if self.cascades else []
        self._upload(view, proj, view_proj, cascades)
        self._cascades = cascades
        self.stats = {"items": len(self.items), "instances": self.count, "drawn": 0, "shadow_drawn": 0}
        self.items.sort(key=lambda it: (id(it.material), id(it.mesh)))
        self._forget()
        # every item's bounding sphere in two arrays, so each pass culls them all in one go
        self._centers = np.array([it.center for it in self.items], np.float32).reshape(-1, 3)
        self._radii = np.array([it.radius for it in self.items], np.float32)
        visible = self._visible_items(planes)
        cam_pos = np.asarray(cam.position, np.float32)
        opaque = [it for it in visible if not it.material.transparent]
        clear = [it for it in visible if it.material.transparent]
        opaque.sort(key=lambda it: (id(it.material), id(it.mesh)))
        for it in clear:
            it.sort_key = -float(np.linalg.norm(it.center - cam_pos))
        clear.sort(key=lambda it: it.sort_key)

        ctx.enable(ctx.DEPTH_TEST)
        ctx.depth_func = "<"
        # blending left on by whatever drew last (an interface canvas, say) would add each pass onto the
        # previous frame's targets
        ctx.disable(ctx.BLEND)
        # 1. shadows
        if cascades:
            self._shadow_pass(cascades)
        # 2. pre-pass + ambient occlusion
        if self.ssao:
            self._ssao_pass(opaque)
        # 3. the scene mirrored in the reflection plane, for wet roads and polished floors
        mirrors = self.reflection_plane is not None and any(it.material.planar_reflection > 0 for it in opaque)
        self._mirror_on = False
        if mirrors:
            self._reflection_pass(view, proj, cascades)
            self._mirror_on = True
        # 4. solid surfaces into the HDR frame
        fbo = frame.scene_fbo
        fbo.use()
        ctx.viewport = (0, 0, w, h)
        ctx.enable(ctx.DEPTH_TEST)
        ctx.disable(ctx.BLEND)
        _write(fbo, colour=True, depth=True)
        self._forget()
        self._bind_shared()
        _set(self.main, "clip_on", 0)
        if mirrors:
            self._refl[0].use(10)
            _set(self.main, "refl_tex", 10)
            _set(self.main, "refl_lod", float(self._refl[3]))
        for it in opaque:
            self._draw_item(self.main, it, textures=True)
        # 5. sky behind everything
        ctx.depth_func = "<="
        ctx.disable(ctx.CULL_FACE)
        self._bind_sky()
        self.frame_ubo.bind_to_uniform_block(0)
        self._quad[self.sky_prog].render(vertices=3)
        ctx.depth_func = "<"
        self._forget()
        # 6. see-through surfaces, back to front
        if clear:
            ctx.enable(ctx.BLEND)
            ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
            _write(fbo, colour=True, depth=False)
            self._bind_shared()
            for it in clear:
                if it.material.single_layer:
                    # its depth alone first, so only the nearest surface of the body is painted
                    _write(fbo, colour=False, depth=True)
                    self._draw_item(self.main, it, textures=True)
                    _write(fbo, colour=True, depth=False)
                    ctx.depth_func = "<="
                    self._draw_item(self.main, it, textures=True)
                    ctx.depth_func = "<"
                else:
                    self._draw_item(self.main, it, textures=True)
            _write(fbo, colour=True, depth=True)
            ctx.disable(ctx.BLEND)
        ctx.disable(ctx.CULL_FACE)
        ctx.disable(ctx.DEPTH_TEST)
        self._mirror_on = False

    # ------------------------------------------------------------------ passes
    def _env_mix(self) -> tuple:
        """The environment cross-faded with this one (an EnvironmentBlend's second) and how far, or itself and 0."""
        second = getattr(self.env, "second", None)
        mix = float(getattr(self.env, "mix", 0.0)) if second is not None else 0.0
        return (second if mix > 0.0 else self.env), mix

    def _bind_sky(self) -> None:
        second, mix = self._env_mix()
        self.env.background.use(9)
        second.background.use(12)
        self.sky_prog["sky_tex"].value = 9
        _set(self.sky_prog, "sky_tex2", 12)
        _set(self.sky_prog, "env_mix", mix)
        _set(self.sky_prog, "sun_size", math.cos(math.radians(0.9)))
        _set(self.sky_prog, "stars", float(getattr(self.env, "stars", 0.0)))

    def _bind_shared(self) -> None:
        self.frame_ubo.bind_to_uniform_block(0)
        self.light_ubo.bind_to_uniform_block(1)
        self.instance_ssbo.bind_to_storage_buffer(2)
        self.env.brdf.use(5)
        self.env.specular.use(6)
        second, mix = self._env_mix()
        second.specular.use(11)
        _set(self.main, "env_spec2", 11)
        _set(self.main, "env_mix", mix)
        self.shadow_tex.use(7)
        (self.ao_tex if self.ssao else self.white).use(8)

    def _reflection_pass(self, view, proj, cascades) -> None:
        """Draw everything above the reflection plane, mirrored, into the reflection texture."""
        ctx = self.ctx
        w, hh = self.size
        rs = (max(1, int(w * self.reflection_scale)), max(1, int(hh * self.reflection_scale)))
        if self._refl is None or self._refl[0].size != rs:
            self._release_reflection()
            tex = ctx.texture(rs, 4, dtype="f2")
            tex.repeat_x = tex.repeat_y = False
            depth = ctx.depth_renderbuffer(rs)
            fbo = ctx.framebuffer(color_attachments=[tex], depth_attachment=depth)
            levels = max(1, int(math.log2(max(rs))) - 2)
            tex.build_mipmaps(0, levels)
            tex.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
            self._refl = (tex, depth, fbo, levels)
        tex, _depth, fbo, _levels = self._refl
        n, d = _plane(self.reflection_plane)
        mirror = np.identity(4)
        mirror[:3, :3] -= 2.0 * np.outer(n, n)
        mirror[:3, 3] = -2.0 * d * n
        view_r = (view @ mirror).astype(np.float32)
        vp_r = proj @ view_r
        cam = np.asarray(self.camera.position, np.float64)
        cam_r = cam - 2.0 * (float(n @ cam) + d) * n
        self.frame_ubo_refl.write(self._pack_frame(view_r, proj, vp_r, cascades, tuple(cam_r), False,
                                                   (rs[0], rs[1])))
        planes = m3.frustum_planes(vp_r)
        fbo.use()
        ctx.viewport = (0, 0, *rs)
        fbo.clear(0.0, 0.0, 0.0, 1.0, depth=1.0)
        ctx.enable(ctx.DEPTH_TEST)
        ctx.disable(ctx.BLEND)
        self._bind_shared()
        self.frame_ubo_refl.bind_to_uniform_block(0)
        self.white.use(8)
        _set(self.main, "clip_on", 1)
        _set(self.main, "clip_plane", (float(n[0]), float(n[1]), float(n[2]), d + 0.01))
        self._cull = "front"                      # mirroring turns every triangle inside out
        self._forget()
        seen = self._visible_items(planes, mask=True)
        for i, it in enumerate(self.items):
            m = it.material
            if m.transparent or m.planar_reflection > 0 or not seen[i]:
                continue
            self._draw_item(self.main, it, textures=True, count=False)
        self._cull = "back"
        ctx.depth_func = "<="
        ctx.disable(ctx.CULL_FACE)
        self._bind_sky()
        self._quad[self.sky_prog].render(vertices=3)
        ctx.depth_func = "<"
        tex.build_mipmaps(0, self._refl[3])
        _set(self.main, "clip_on", 0)
        self.stats["reflected"] = True

    def _visible_items(self, planes, mask: bool = False):
        """The items whose bounding spheres touch the frustum ``planes`` (or a mask over ``self.items``)."""
        if not len(self.items):
            return np.zeros(0, bool) if mask else []
        d = self._centers @ planes[:, :3].T + planes[:, 3]
        seen = (d >= -self._radii[:, None]).all(axis=1)
        if mask:
            return seen
        return [it for it, ok in zip(self.items, seen, strict=True) if ok]

    def _release_reflection(self) -> None:
        if self._refl is not None:
            tex, depth, fbo, _levels = self._refl
            fbo.release()
            depth.release()
            tex.release()
            self._refl = None

    def _forget(self) -> None:
        """A new pass: other code has changed the textures and the state since the last material was set."""
        self._bound = None               # (program, material, mirror) whose uniforms are set
        self._units = [None] * 5         # the texture in each of a material's units
        self._face = None                # which side is being left out

    def _texture(self, unit: int, tex, default) -> None:
        tex = _gl(tex, default)
        if self._units[unit] is not tex:
            self._units[unit] = tex
            tex.use(unit)

    def _material_uniforms(self, prog, mat: Material) -> None:
        mode = MODES[mat.alpha_mode]
        # the shadow and depth passes look at a material's picture only to cut holes in it: solid ones are all alike
        plain = prog is not self.main and mode != 1.0
        key = (id(prog), mode, mat.double_sided) if plain else (id(prog), id(mat), self._mirror_on)
        if key == self._bound:              # items are sorted by material: neighbours share it
            return
        self._bound = key
        last = self._values.setdefault(id(prog), {})

        def put(name, value):
            # materials share most of their numbers, and a program keeps what it was given
            if last.get(name) != value:
                last[name] = value
                _set(prog, name, value)

        put("base_factor", mat.base_linear)
        put("mflags", (float(mat.alpha_cutoff), mode, 1.0 if mat.double_sided else 0.0,
                       1.0 if mat.single_layer and mat.alpha_mode == "blend" else 0.0))
        if plain:
            return
        put("uv_scale", (float(mat.uv_scale[0]), float(mat.uv_scale[1])))
        self._texture(0, mat.base_color_tex, self.white)
        if prog is self.main:
            put("emissive_factor", mat.emissive_linear)
            put("mparams", (float(mat.metallic), float(mat.roughness), float(mat.normal_scale),
                            float(mat.occlusion_strength)))
            self._texture(1, mat.metal_rough_tex, self.white)
            self._texture(2, mat.normal_tex, self.flat)
            self._texture(3, mat.occlusion_tex, self.white)
            self._texture(4, mat.emissive_tex, self.white)
            put("refl_strength", float(mat.planar_reflection) if self._mirror_on else 0.0)
            put("fog_amount", float(mat.fog))
            put("rim", (*mat.rim_linear, float(mat.rim_power)))

    def _draw_item(self, prog, it: _Item, textures: bool, count: bool = True) -> None:
        ctx = self.ctx
        face = "neither" if it.material.double_sided else self._cull
        if face != self._face:
            self._face = face
            if face == "neither":
                ctx.disable(ctx.CULL_FACE)
            else:
                ctx.enable(ctx.CULL_FACE)
                ctx.cull_face = face
        self._material_uniforms(prog, it.material)
        prog["base"].value = it.base
        it.mesh.vao(prog).render(instances=it.count)
        if prog is self.main and count:
            self.stats["drawn"] += 1

    def _shadow_pass(self, cascades) -> None:
        ctx = self.ctx
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        ctx.disable(ctx.CULL_FACE | ctx.BLEND)
        ctx.polygon_offset = (2.0, 4.0)
        self.instance_ssbo.bind_to_storage_buffer(2)
        self._forget()
        s = self.shadow_size
        casts = [m.casts_shadow and (not m.transparent or (m.alpha_mode == "blend" and m.alpha >= 0.5))
                 for m in (it.material for it in self.items)]
        for i, (vp, _, planes, _) in enumerate(cascades):
            ctx.viewport = ((i % 2) * s, (i // 2) * s, s, s)
            self.depth["light_vp"].write(m3.gl(vp))
            seen = self._visible_items(planes, mask=True)
            for it, cast, ok in zip(self.items, casts, seen, strict=True):
                if not (cast and ok):
                    continue
                self._material_uniforms(self.depth, it.material)
                self.depth["base"].value = it.base
                it.mesh.vao(self.depth).render(instances=it.count)
                self.stats["shadow_drawn"] += 1
        ctx.polygon_offset = (0.0, 0.0)

    def _ssao_pass(self, opaque) -> None:
        ctx = self.ctx
        self.pre_fbo.use()
        ctx.viewport = (0, 0, *self.size)
        self.pre_fbo.clear(0.5, 0.5, 1.0, 1.0, depth=1.0)
        ctx.enable(ctx.DEPTH_TEST)
        ctx.disable(ctx.BLEND)
        self.frame_ubo.bind_to_uniform_block(0)
        self.instance_ssbo.bind_to_storage_buffer(2)
        self._forget()
        for it in opaque:
            self._draw_item(self.prepass, it, textures=False)
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        half = self.ao_tex.size
        self.ao_raw_fbo.use()
        ctx.viewport = (0, 0, *half)
        self.pre_depth.use(0)
        self.pre_normal.use(1)
        sp = self.ssao_prog
        sp["depth_tex"].value = 0
        sp["normal_tex"].value = 1
        sp["radius"].value = float(self.ssao_radius)
        sp["strength"].value = float(self.ssao_strength)
        sp["inv_proj"].write(m3.gl(np.linalg.inv(self._proj)))
        self._quad[sp].render(vertices=3)
        self.ao_fbo.use()
        self.ao_raw.use(0)
        self.pre_depth.use(1)
        bp = self.blur_prog
        bp["src"].value = 0
        bp["depth_tex"].value = 1
        bp["texel"].value = (1.0 / half[0], 1.0 / half[1])
        bp["near"].value = float(self.camera.near)
        bp["far"].value = float(self.camera.far)
        self._quad[bp].render(vertices=3)
        ctx.enable(ctx.DEPTH_TEST)

    # ------------------------------------------------------------------ data
    def _fit_cascades(self, view, aspect):
        cam = self.camera
        near, far = max(cam.near, self.shadow_near), min(cam.far, self.shadow_distance)
        n = self.cascades
        lam = 0.75
        splits = []
        for i in range(1, n + 1):
            f = i / n
            splits.append(lam * near * (far / near) ** f + (1 - lam) * (near + (far - near) * f))
        sun = np.asarray(self.env.sun, np.float32)
        light_rot = m3.look_at((0.0, 0.0, 0.0), -sun)
        inv_view = np.linalg.inv(view)
        ty = math.tan(math.radians(cam.fov) / 2)
        tx = ty * aspect
        ox, oy = cam.shift
        res = self.shadow_size
        out = []
        start = near
        for end in splits:
            corners = []
            for z in (start, end):
                for sx in (-1, 1):
                    for sy in (-1, 1):
                        corners.append(((sx + ox) * tx * z, (sy + oy) * ty * z, -z, 1.0))
            world = (np.array(corners, np.float32) @ inv_view.T)[:, :3]
            center = world.mean(axis=0)
            radius = float(np.linalg.norm(world - center, axis=1).max())
            radius = math.ceil(radius * 16.0) / 16.0
            texel = 2 * radius / res
            c = light_rot[:3, :3] @ center
            c[0] = math.floor(c[0] / texel) * texel
            c[1] = math.floor(c[1] / texel) * texel
            extra = max(100.0, radius * 2)
            proj = m3.orthographic(c[0] - radius, c[0] + radius, c[1] - radius, c[1] + radius,
                                   -(c[2] + radius + extra), -(c[2] - radius))
            vp = proj @ light_rot
            planes = m3.frustum_planes(vp)
            out.append((vp, end, planes, texel))
            start = end
        return out

    def _upload(self, view, proj, view_proj, cascades) -> None:
        self.frame_ubo.write(self._pack_frame(view, proj, view_proj, cascades, self.camera.position, self.ssao,
                                              self.size))
        self._upload_lights_and_instances()

    def _pack_frame(self, view, proj, view_proj, cascades, cam_pos, ssao, size) -> bytes:
        env = self.env
        data = np.zeros(FRAME_FLOATS, np.float32)
        put = _Packer(data)
        put.mat(view)
        put.mat(proj)
        put.mat(view_proj)
        put.mat(np.linalg.inv(view_proj))
        put.vec((*cam_pos, self.time))
        put.vec((*env.sun, 1.0 if cascades else 0.0))
        put.vec((*env.sun_color, env.intensity))
        fog = self.fog
        if fog is None:
            put.vec((0.0, 0.0, 0.0, 0.0))
            put.vec((0.0, 0.0, 0.0, 1.0))
        else:
            if fog.color is None:
                dirs = np.array([(1, 0, 0), (-1, 0, 0), (0, 0, 1), (0, 0, -1)], np.float32)
                fc = env.irradiance(dirs).mean(axis=0)
            else:
                fc = np.array(_lin(fog.color), np.float32) * env.intensity
            put.vec((*fc, fog.density))
            put.vec((fog.height_falloff, fog.base_height, fog.sun_scatter, fog.max_opacity))
        for k in range(9):
            put.vec((*env.sh[k], 0.0))
        tile = []
        for i in range(MAX_CASCADES):
            if i < len(cascades):
                bias = np.array([[0.25, 0, 0, 0.25 + 0.5 * (i % 2)],
                                 [0, 0.25, 0, 0.25 + 0.5 * (i // 2)],
                                 [0, 0, 0.5, 0.5],
                                 [0, 0, 0, 1]], np.float32)
                put.mat(bias @ cascades[i][0])
                tile.append(cascades[i][3])
            else:
                put.mat(m3.identity())
                tile.append(0.0)
        put.vec([c[1] for c in cascades] + [0.0] * (4 - len(cascades)))
        put.vec((1.0 / (self.shadow_size * 2), self.normal_bias, float(len(cascades)), self.shadow_softness))
        w, h = size
        put.vec((w, h, 1.0 / w, 1.0 / h))
        put.vec((float(getattr(env, "SPEC_LEVELS", 6) - 1), env.rotation, 1.0 if ssao else 0.0,
                 1.0 if env.sun_disc else 0.0))
        put.vec((len(self.lights), 0.0 if fog is None else fog.start, 0.0, 0.0))
        put.vec(tile)
        return data.tobytes()

    def _upload_lights_and_instances(self) -> None:
        if self.lights:
            ld = np.zeros(MAX_LIGHTS * 16, np.float32)
            for i, lt in enumerate(self.lights):
                r, g, b = _lin(lt.color)
                k = lt.intensity
                o = i * 16
                ld[o:o + 4] = (*lt.position, lt.range)
                if isinstance(lt, SpotLight):
                    d = m3.normalize(lt.direction)
                    outer = math.cos(lt.angle)
                    inner = math.cos(lt.angle * (1.0 - lt.blend))
                    ld[o + 4:o + 8] = (r * k, g * k, b * k, 1.0)
                    ld[o + 8:o + 12] = (*d, outer)
                    ld[o + 12:o + 16] = (inner, 0.0, 0.0, 0.0)
                else:
                    ld[o + 4:o + 8] = (r * k, g * k, b * k, 0.0)
            self.light_ubo.write(ld.tobytes())
        if self.count > self.instance_capacity:
            while self.instance_capacity < self.count:
                self.instance_capacity *= 2
            self.instance_ssbo.release()
            self.instance_ssbo = self.ctx.buffer(reserve=self.instance_capacity * INSTANCE_FLOATS * 4)
        if self.rows:
            self.instance_ssbo.write(np.concatenate(self.rows).tobytes())

    def release(self) -> None:
        self._release_targets()
        self._release_reflection()
        for v in self._quad.values():
            v.release()
        for obj in (self.main, self.prepass, self.depth, self.ssao_prog, self.blur_prog, self.sky_prog,
                    self.frame_ubo, self.frame_ubo_refl, self.light_ubo, self.instance_ssbo, self.white, self.flat, self.black,
                    self.shadow_fbo, self.shadow_tex):
            obj.release()


FRAME_FLOATS = (4 * 16) + (6 * 4) + (9 * 4) + (4 * 16) + (6 * 4)


class _Packer:
    def __init__(self, data: np.ndarray):
        self.data = data
        self.i = 0

    def mat(self, m) -> None:
        self.data[self.i:self.i + 16] = np.asarray(m, np.float32).T.reshape(16)
        self.i += 16

    def vec(self, v) -> None:
        v = list(v)[:4]
        self.data[self.i:self.i + len(v)] = v
        self.i += 4


def _set(prog, name, value) -> None:
    """Set a uniform if the compiler kept it."""
    try:
        u = prog[name]
    except KeyError:
        return
    u.value = value
