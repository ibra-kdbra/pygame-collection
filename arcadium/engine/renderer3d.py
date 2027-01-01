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
     height fog. Varnish, cloth, brushed metal and fur are kinds of ``Material``;
   * the sky, then see-through surfaces sorted back to front, with the finished
     solid scene bent through those that are clear bodies (``Material.refraction``);
   * with ``dust``, the light of every lamp hanging in the air, and with
     ``beams`` the sun's.

A game seen from above can light its floor with any number of lamps
(``ground``, a ``groundlight.GroundLight``), and ``draw_extra()`` takes things
that draw themselves, such as a ``wires.WireNet``. ``draw_solid()`` does the same
for solid things, such as ``cutstone.Gems``.
``pulses`` are circles of
light that run outwards through the metal of whatever answers to them
(``Material.pulse``). A second mirror, ``floor_plane``, is for a polished floor
under something that mirrors as well (``Material.mirror`` says which one).

Up to four point lights can cast shadows (``PointLight.shadows``), all round
them: sharp where a thing touches what it shades and softer further away, the
more so the bigger the lamp.

Units are metres. Colours are sRGB 0-255 with a separate intensity.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from . import math3d as m3
from .gems import MOST as MAX_FACETS
from .material import Material, srgb_to_linear

VERSION = "#version 430\n"
MAX_LIGHTS = 64
MODES = {"opaque": 0.0, "mask": 1.0, "blend": 2.0, "add": 3.0}
MAX_CASCADES = 4
MAX_LAMPS = 4                   # point lights with shadows
MAX_PULSES = 4                  # circles of light running through metal
CULL_FROM = 16                  # groups of this many copies or more are looked through one by one
ALPHA_TO_COVERAGE = 0x809E      # OpenGL's name for it
LAMP_NEAR = 0.05                # what is nearer to a lamp than this casts no shadow
LAMP_GUARD = 0.05               # share of each of a lamp's views kept beyond its quarter turn, for soft edges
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

# A lamp sees all round itself through six square views, laid out three across and two down in the atlas, one lamp
# below another. Each view reaches a little past its quarter turn, so soft edges never run out of picture.
# (forward, up) of each; the right-hand side is their cross product.
LAMP_VIEWS = (((1, 0, 0), (0, 1, 0)), ((-1, 0, 0), (0, 1, 0)), ((0, 1, 0), (0, 0, 1)),
              ((0, -1, 0), (0, 0, 1)), ((0, 0, 1), (0, 1, 0)), ((0, 0, -1), (0, 1, 0)))

LAMPS = """
layout (std140, binding = 1) uniform LightData { vec4 lights[256]; };
uniform sampler2DShadow lamp_shadow;
uniform sampler2D lamp_depth;        // the same atlas, read as plain depths
uniform vec4 lamp_atlas;             // size of one view (uv), texels along one, tangent of half its angle

float lamp_view(vec3 d, out int face, out vec2 p) {
    vec3 a = abs(d);
    if (a.x >= a.y && a.x >= a.z) {
        face = d.x > 0.0 ? 0 : 1;
        p = vec2(d.x > 0.0 ? d.z : -d.z, d.y) / a.x;
        return a.x;
    }
    if (a.y >= a.z) {
        face = d.y > 0.0 ? 2 : 3;
        p = vec2(d.y > 0.0 ? d.x : -d.x, d.z) / a.y;
        return a.y;
    }
    face = d.z > 0.0 ? 4 : 5;
    p = vec2(d.z > 0.0 ? -d.x : d.x, d.y) / a.z;
    return a.z;
}

vec3 lamp_axes(int face, vec3 n) {
    if (face < 2) return face == 0 ? vec3(n.z, n.y, n.x) : vec3(-n.z, n.y, -n.x);
    if (face < 4) return face == 2 ? vec3(n.x, n.z, n.y) : vec3(-n.x, n.z, -n.y);
    return face == 4 ? vec3(-n.x, n.y, n.z) : vec3(n.x, n.y, -n.z);
}

vec2 lamp_uv(int slot, int face, vec2 p) {
    vec2 q = clamp(p / lamp_atlas.w * 0.5 + 0.5, 1.5 / lamp_atlas.z, 1.0 - 1.5 / lamp_atlas.z);
    return (vec2(float(face % 3), float(slot * 2 + face / 3)) + q) * lamp_atlas.xy;
}

float lamp_z(float m, float far) {
    return 0.5 * ((far + LAMP_NEAR) / (far - LAMP_NEAR) - 2.0 * far * LAMP_NEAR / ((far - LAMP_NEAR) * m)) + 0.5;
}

float lamp_m(float z, float far) {
    return 2.0 * far * LAMP_NEAR / ((far + LAMP_NEAR) - (z * 2.0 - 1.0) * (far - LAMP_NEAR));
}
""".replace("LAMP_NEAR", str(LAMP_NEAR))

STAIN = """
uniform sampler2D stain_tex;         // a coloured pane that the sun's light comes through (Stain)
uniform vec4 stain_plane;            // where it is: which way is inside, and how far off (0: there is none)
uniform vec4 stain_across;           // where on it a point is, from its left edge to its right,
uniform vec4 stain_high;             // and from its lower edge to its upper
uniform float stain_blur;            // texels that the light spreads over for each metre it has come

// what is left of the sun's light at p, if it came through the pane
vec3 stained(vec3 p) {
    float in_front = dot(stain_plane, vec4(p, 1.0)), slope = -dot(stain_plane.xyz, sun_dir.xyz);
    if (in_front <= 0.0 || slope < 1e-3) return vec3(1.0);
    float way = in_front / slope;
    vec4 q = vec4(p + sun_dir.xyz * way, 1.0);
    vec2 uv = vec2(dot(stain_across, q), dot(stain_high, q));
    if (uv != clamp(uv, 0.0, 1.0)) return vec3(1.0);
    return textureLod(stain_tex, uv, log2(max(way * stain_blur, 1.0))).rgb;
}
"""

GEOMETRY_VS = VERSION + FRAME_BLOCK + INSTANCE_BLOCK + """
layout (location = 0) in vec3 in_position;
layout (location = 1) in vec3 in_normal;
layout (location = 2) in vec2 in_uv;
layout (location = 3) in vec4 in_tangent;
out vec3 v_world;
centroid out vec3 v_normal;
centroid out vec4 v_tangent;        // centroid: kept inside its triangle, or a sliver seen edge-on would take a shade from far outside it
out vec2 v_uv;
out vec4 v_tint;
out float v_depth;
uniform vec4 fur;            // how long it is in metres (0: none), in how many layers, how many hairs to a metre, how far it is combed along the picture
flat out float v_layer;      // which layer of the fur this is: 0 the skin, 1 the tips
out vec3 v_root;             // where on the thing itself its hairs grow, and where light enters a cut stone
out vec3 v_eye;              // the eye as the thing itself sees it,
flat out mat3 v_turn;        // and which way its own axes point in the world
uniform vec2 plant;          // how far the wind carries its tips in metres (0: not a plant), how much darker it is trodden down
uniform vec4 wind;           // which way it blows, and how hard (x, z); how far everything leans just now (x, z)
uniform vec4 tread;          // the ground the trodden places are mapped over: its corner and one over its size, in the mesh's own frame
uniform sampler2D tread_tex; // which way and how far down (rg: way, b: how far)

// gusts travel over the ground, and every blade trembles a little in time of its own
float gust(vec2 at, vec2 way, float t) {
    float along = dot(at, way), across = dot(at, vec2(-way.y, way.x));
    float g = sin(along * 0.85 - t * 1.9 + 1.3 * sin(across * 0.45 + t * 0.21)) + 0.8 * sin(along * 0.31 - t * 0.8 + across * 0.24);
    return smoothstep(0.0, 1.7, g) + 0.22 * sin(t * 7.0 + dot(at, vec2(12.9, 7.3))) * smoothstep(-0.6, 1.2, g);
}

invariant gl_Position;       // the same depth to the last bit in every pass (``depth_first``)
void main() {
    int layers = max(int(fur.y + 0.5), 1);
    Instance inst = instances[base + gl_InstanceID / layers];
    v_layer = float(gl_InstanceID % layers) / float(max(layers - 1, 1));
    v_root = in_position;
    vec3 at = in_position;
    vec3 n = in_normal;
    float dark = 1.0;
    if (plant.x > 0.0) {
        float tip = 1.0 - in_uv.y;
        vec2 map = (at.xz - tread.xy) * tread.zw;
        if (plant.y > 0.0 && tread.z > 0.0 && map == clamp(map, 0.0, 1.0)) {
            vec3 k = textureLod(tread_tex, map, 0.0).rgb;
            vec2 way = k.rg * 2.0 - 1.0;
            at.xz += way * k.b * tip * plant.x * 2.0;
            at.y *= 1.0 - 0.7 * k.b * tip;
            n.xz += way * k.b * 0.45;
            dark = 1.0 - plant.y * k.b;
        }
        vec2 push = wind.zw;
        float hard = length(wind.xy);
        if (hard > 0.0) push += wind.xy * gust((inst.model * vec4(at, 1.0)).xz, wind.xy / hard, camera.w);
        at.xz += push * tip * plant.x;
        n.xz += push * 0.3;
    }
    vec4 w = inst.model * vec4(at, 1.0);
    mat3 nm = transpose(inverse(mat3(inst.model)));
    v_eye = (camera.xyz - inst.model[3].xyz) * nm;
    v_turn = mat3(inst.model);
    v_world = w.xyz;
    v_normal = normalize(nm * n);
    v_tangent = vec4(normalize(mat3(inst.model) * in_tangent.xyz + vec3(1e-9)), in_tangent.w * dark);
    if (v_layer > 0.0) {
        // every layer lies a little further out, combed along the picture and hanging the more the longer it is
        vec3 way = v_normal * v_layer + (v_tangent.xyz * fur.w - vec3(0.0, 0.32, 0.0)) * v_layer * v_layer;
        w.xyz += way * fur.x;
        v_world = w.xyz;
    }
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

MAIN_FS = VERSION + FRAME_BLOCK + COMMON + DISSOLVE + LAMPS + STAIN + """
in vec3 v_world;
centroid in vec3 v_normal;
centroid in vec4 v_tangent;
in vec2 v_uv;
in vec4 v_tint;
in float v_depth;
flat in float v_layer;
in vec3 v_root;
in vec3 v_eye;
flat in mat3 v_turn;
uniform int facets;                  // a cut stone: how many flat faces it has (0: not one),
uniform vec4 facet[MAX_FACETS];      // which way each of them looks and how far out it lies, in the stone's own frame,
uniform vec4 stone;                  // how strongly it bends light, how much more it bends blue than red, how far light goes until it has the stone's colour, how much it shines by itself
uniform float brilliance;            // how much brighter than in nature it is what it shows of its surroundings
uniform ivec2 stone_work;            // how many rays are followed for a pixel, and how often each may bounce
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
uniform vec2 coat;           // a layer of clear varnish: how much of it, and how rough it is
uniform vec2 shimmer;        // thin layers one over the other: how much of the surface they are, and how thick
uniform vec4 sheen;          // light caught by the fibres of cloth: linear colour, how rough they stand
uniform float brushed;       // metal with fine lines along its picture (1) or across it (-1)
uniform vec4 fur;            // see the vertex shader
uniform float pulse;         // how much the metal in it answers to the circles of light that run over it:
uniform int pulses;          // how many there are,
uniform vec4 pulse_at[MAX_PULSES];       // their middles (x, z), how far they have come, how wide they are,
uniform vec3 pulse_light[MAX_PULSES];    // and their light
uniform vec4 rim;            // a glow along the silhouette: linear colour, how tightly it hugs the edge
uniform vec2 uv_scale;
uniform vec2 uv_shift;
uniform vec3 glass;          // a clear body: index of refraction (0: not one), its width, mip levels of what is behind
uniform sampler2D ground_tex; // light on the floor from any number of lamps (GroundLight)
uniform vec4 ground;         // the floor it is a picture of: its corner and one over its size
uniform float ground_light;  // how much of it this surface shows
uniform float sunlit;        // how much of the sun it throws back
uniform float ground_wrap;   // how much of it reaches round to what stands upright or faces away (GroundLight.wrap)
uniform float ground_veil;   // how far that picture's alpha hides what is not to be seen yet (GroundLight.veil)
uniform float translucency;  // light coming through a thin thing from its other side
uniform float soft;          // how far off a solid thing a see-through surface begins to fade, or 0
uniform vec3 back_dir;       // a second sun, without shadows: towards it,
uniform vec3 back_light;     // and its light (0: there is none)
uniform sampler2D behind_tex;        // the solid scene and the sky, for seeing through clear bodies
uniform sampler2D behind_depth;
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

vec3 line_t = vec3(1.0, 0.0, 0.0), line_b = vec3(0.0, 0.0, 1.0);      // which way a brushed surface's lines run, and across them

vec3 shade(vec3 n, vec3 v, vec3 l, vec3 diffuse, vec3 f0, float a) {
    float ndl = dot(n, l);
    if (ndl <= 0.0) return vec3(0.0);
    vec3 h = normalize(v + l);
    float ndv = max(dot(n, v), 1e-4);
    float ndh = max(dot(n, h), 0.0);
    float vdh = max(dot(v, h), 0.0);
    vec3 f = f0 + (1.0 - f0) * pow(1.0 - vdh, 5.0);
    float dv;
    if (brushed != 0.0) {                                    // light drawn out across the lines
        float at = max(a * (1.0 - brushed), 2e-3), ab = max(a * (1.0 + brushed), 2e-3);
        vec3 k = vec3(ab * dot(line_t, h), at * dot(line_b, h), at * ab * ndh);
        float w2 = at * ab / max(dot(k, k), 1e-12);
        float gv = ndl * length(vec3(at * dot(line_t, v), ab * dot(line_b, v), ndv));
        float gl = ndv * length(vec3(at * dot(line_t, l), ab * dot(line_b, l), ndl));
        dv = at * ab * w2 * w2 / PI * 0.5 / max(gv + gl, 1e-5);
    } else dv = d_ggx(ndh, a) * v_smith(ndv, ndl, a);
    vec3 lit = (1.0 - f) * diffuse / PI + dv * f;
    if (sheen.a > 0.0) {                                     // fibres that stand up catch it at a slant
        float k = 1.0 / sheen.a;
        lit += sheen.rgb * (2.0 + k) * pow(max(1.0 - ndh * ndh, 1e-3), k * 0.5) / (2.0 * PI) / (4.0 * (ndl + ndv - ndl * ndv) + 1e-3);
    }
    return lit * ndl;
}

// the light a coat of varnish throws back before anything reaches what is under it; ``kept``: how much of the rest gets through
vec3 varnish(vec3 n, vec3 v, vec3 l, out float kept) {
    vec3 h = normalize(v + l);
    float f = (0.04 + 0.96 * pow(1.0 - max(dot(v, h), 0.0), 5.0)) * coat.x;
    kept = 1.0 - f;
    float ndl = dot(n, l);
    if (ndl <= 0.0) return vec3(0.0);
    float a = coat.y * coat.y;
    return vec3(d_ggx(max(dot(n, h), 0.0), a) * v_smith(max(dot(n, v), 1e-4), ndl, a) * f * ndl);
}

// one hair of a coat of fur: every little cell of the space it grows in has one, of its own length and thickness
float hair(vec3 root, float layer, out float tone) {
    vec3 cell = floor(root * fur.z);
    vec3 dice = fract(sin(vec3(dot(cell, vec3(127.1, 311.7, 74.7)), dot(cell, vec3(269.5, 183.3, 246.1)), dot(cell, vec3(113.5, 271.9, 124.6)))) * 43758.5453);
    float far = length(fract(root * fur.z) - 0.5 - (dice - 0.5) * 0.5);
    float tall = 0.45 + 0.55 * dice.x;
    tone = 0.82 + 0.36 * dice.y;
    float thick = 0.74 * (1.0 - layer / tall * 0.72);
    float soft = clamp(length(fwidth(root)) * fur.z, 0.05, 0.6);
    return layer > tall ? 0.0 : clamp((thick - far) / soft + 0.5, 0.0, 1.0);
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

// how much of a lamp of radius ``size`` can be seen from ``world``, on a surface facing ng
float lamp_seen(int slot, vec3 lamp, vec3 world, vec3 ng, float far, float size) {
    vec3 d = world - lamp;
    int face;
    vec2 p;
    float m = lamp_view(d, face, p);
    // a step off the surface, as wide as a texel is there
    float texel = 2.0 * m * lamp_atlas.w / lamp_atlas.z;
    vec3 to = normalize(-d);
    d += ng * texel * (1.0 + 1.5 * (1.0 - clamp(dot(ng, to), 0.0, 1.0)));
    m = lamp_view(d, face, p);
    if (m >= far) return 1.0;
    // the surface goes on as a plane: where each sample's line of sight meets it, not just how far this pixel is
    vec3 n = lamp_axes(face, ng);
    float c = dot(n, vec3(p, 1.0)) * m;
    float turn = 6.2831853 * fract(52.9829189 * fract(dot(gl_FragCoord.xy, vec2(0.06711056, 0.00583715))));
    float widest = lamp_atlas.w - 1.0;
    float reach = clamp(size * (3.0 - 1.0 / m), 0.0, widest);
    float near_sum = 0.0, found = 0.0;
    for (int i = 0; i < 10; i++) {
        float a = float(i) * 2.3999632 + turn;
        vec2 q = p + vec2(cos(a), sin(a)) * sqrt((float(i) + 0.5) / 10.0) * reach;
        float there = c / dot(n, vec3(q, 1.0));
        there = there > 0.0 ? clamp(there, m * 0.6, m * 1.6) : m;
        float z = lamp_m(textureLod(lamp_depth, lamp_uv(slot, face, q), 0.0).r, far);
        if (z < there - texel * 2.0 - 0.01) { near_sum += z; found += 1.0; }
    }
    if (found < 0.5) return 1.0;
    float blocker = near_sum / found;
    float r = clamp(size * (m - blocker) / (m * blocker), 1.2 * lamp_atlas.w / lamp_atlas.z * 2.0, widest);
    float lit = 0.0;
    for (int i = 0; i < 16; i++) {
        float a = float(i) * 2.3999632 + turn;
        vec2 q = p + vec2(cos(a), sin(a)) * sqrt((float(i) + 0.5) / 16.0) * r;
        float there = c / dot(n, vec3(q, 1.0));
        there = there > 0.0 ? clamp(there, m * 0.6, m * 1.6) : m;
        lit += texture(lamp_shadow, vec3(lamp_uv(slot, face, q), lamp_z(there, far)));
    }
    return lit / 16.0;
}

// where a point is in the picture (uv, distance in front of the eye)
vec3 in_picture(vec3 p) {
    vec4 q = view_proj * vec4(p, 1.0);
    return vec3(q.xy / max(q.w, 1e-4) * 0.5 + 0.5, q.w);
}

float eye_distance(float d) {
    float z = d * 2.0 - 1.0;
    return proj[3][2] / (z + proj[2][2]);
}

// follows a ray through the picture until it goes behind something solid; w: 1 if it did
vec4 follow(vec3 from, vec3 dir, float reach, int steps, float lod) {
    float before = 0.0;
    for (int i = 1; i <= steps; i++) {
        float t = reach * float(i) / float(steps);
        vec3 q = in_picture(from + dir * t);
        if (q.x < 0.0 || q.y < 0.0 || q.x > 1.0 || q.y > 1.0 || q.z < 0.0) break;
        float under = q.z - eye_distance(textureLod(behind_depth, q.xy, 0.0).r);
        if (under > 0.0 && under < reach / float(steps) * 2.0) {   // deeper than that, it passes behind the thing
            float lo = before, hi = t;                             // between the last two points: closer still
            for (int k = 0; k < 4; k++) {
                float mid = (lo + hi) * 0.5;
                vec3 m = in_picture(from + dir * mid);
                if (m.z > eye_distance(textureLod(behind_depth, m.xy, 0.0).r)) { hi = mid; q = m; } else lo = mid;
            }
            return vec4(textureLod(behind_tex, q.xy, lod).rgb, 1.0);
        }
        before = t;
    }
    return vec4(0.0);
}

// what is seen through a clear body, whose far side is taken to curve back as a ball's does
vec3 seen_through(vec3 n, vec3 ng, vec3 v, vec3 tint, float rough) {
    float lod = rough * glass.z;
    float r = glass.y * 0.5;
    vec3 d = refract(-v, n, 1.0 / glass.x);
    float way = max(-2.0 * r * dot(ng, d), 0.0);
    vec3 dye = pow(max(tint, vec3(1e-3)), vec3(way / glass.y));
    vec4 hit = follow(v_world, d, way, 16, lod);                    // something inside it
    if (hit.w < 0.5) {
        vec3 out_n = normalize(ng * r + d * way);
        vec3 p = v_world + d * way;
        vec3 o = refract(d, -out_n, glass.x);
        if (dot(o, o) < 0.5) o = reflect(d, -out_n);
        hit = follow(p, o, glass.y * 6.0, 14, lod);
        if (hit.w < 0.5) {                                          // nothing near: what is far away that way
            vec3 q = in_picture(p + o * 500.0);
            bool shown = q.z > 0.0 && q.x > 0.0 && q.y > 0.0 && q.x < 1.0 && q.y < 1.0;
            hit.rgb = shown ? textureLod(behind_tex, q.xy, lod).rgb
                            : textureLod(env_spec, env_uv(o), rough * env.x).rgb * sun_color.w;
        }
    }
    return hit.rgb * dye;
}

// what a ray sees that has left a stone: its surroundings, and the sun itself as a spark
vec3 beyond(vec3 o) {
    vec3 c = textureLod(env_spec, env_uv(o), 0.6).rgb;
    if (env_mix > 0.0) c = mix(c, textureLod(env_spec2, env_uv(o), 0.6).rgb, env_mix);
    return (c * sun_color.w + sun_color.rgb * 1.6 * pow(max(dot(o, sun_dir.xyz), 0.0), 90.0)) * brilliance;
}

// how much of the light that reaches a facet from inside is thrown back; o: where the rest goes
float held(vec3 d, vec3 m, float bends, out vec3 o) {
    o = refract(d, -m, bends);
    if (dot(o, o) < 0.5) return 1.0;
    float f0 = (bends - 1.0) / (bends + 1.0);
    return f0 * f0 + (1.0 - f0 * f0) * pow(1.0 - dot(o, m), 5.0);
}

// a ray's way through a cut stone, from facet to facet, and all the light that leaves it along the way
vec3 through_stone(vec3 p, vec3 n, vec3 tint) {
    vec3 d = refract(normalize(p - v_eye), n, 1.0 / stone.x);
    vec3 sum = vec3(0.0), dyed = max(tint, vec3(2e-3));
    float left = 1.0, way = 0.0;
    for (int b = 0; b < stone_work.y; b++) {
        float t = 1e9;
        vec3 m = n;
        for (int i = 0; i < facets; i++) {
            float towards = dot(facet[i].xyz, d);
            if (towards < 1e-4) continue;
            float far = (facet[i].w - dot(facet[i].xyz, p)) / towards;
            if (far < t) { t = far; m = facet[i].xyz; }
        }
        t = max(t, 0.0);
        p += d * t;
        way += t;
        vec3 o, dye = pow(dyed, vec3(way / stone.z));
        float back = held(d, m, stone.x, o);
        if (back < 1.0) {
            vec3 seen = beyond(normalize(v_turn * o));
            if (stone.y > 0.0) {                             // its fire: red leaves a little steeper than blue
                vec3 r, u;
                if (held(d, m, stone.x - stone.y, r) < 1.0) seen.r = beyond(normalize(v_turn * r)).r;
                if (held(d, m, stone.x + stone.y, u) < 1.0) seen.b = beyond(normalize(v_turn * u)).b;
            }
            sum += left * (1.0 - back) * dye * seen;
        }
        left *= back;
        if (left < 0.04) return sum;
        d = reflect(d, m);
    }
    return sum + left * pow(dyed, vec3(way / stone.z)) * sh_eval(v_turn * d) * 0.5 * sun_color.w * brilliance;         // (what is still in there comes out somewhere)
}

void main() {
    if (clip_on == 1 && dot(vec4(v_world, 1.0), clip_plane) < 0.0) discard;
    vec2 uv = v_uv * uv_scale + uv_shift;
    vec4 base_c = texture(base_tex, uv) * base_factor * v_tint;
    int mode = int(mflags.y + 0.5);
    if (mode == 1 && base_c.a < mflags.x) discard;
    if (mode < 2 && dissolved(v_tint.a)) discard;
    if (mflags.w > 0.5 && base_c.a < 0.02) discard;      // where it has faded away it hides nothing
    float cover = 1.0;
    if (fur.x > 0.0) {
        float tone = 0.9;
        if (v_layer > 0.0) cover = hair(v_root, v_layer, tone);
        if (cover < 0.03) discard;
        base_c.rgb *= tone * mix(0.42, 1.12, sqrt(v_layer));      // dark between the roots
    }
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
        line_t = normalize(t - n * dot(n, t));
        line_b = cross(n, line_t);
    }
    vec4 mr = texture(mr_tex, uv);
    float metallic = clamp(mparams.x * mr.b, 0.0, 1.0);
    float rough = clamp(mparams.y * mr.g, 0.045, 1.0);
    float a = rough * rough;
    vec3 v = normalize(camera.xyz - v_world);
    float ndv = max(dot(n, v), 1e-4);
    vec3 diffuse = base_c.rgb * (1.0 - metallic);
    vec3 f0 = mix(vec3(0.04 - 0.025 * coat.x), base_c.rgb, metallic);        // (under varnish the step down into a paint is a small one)
    bool clear_body = glass.x > 1.0 && mode == 2;
    if (clear_body) {
        diffuse = vec3(0.0);
        f0 = vec3(pow((glass.x - 1.0) / (glass.x + 1.0), 2.0));
    }
    if (facets > 0) {
        diffuse = vec3(0.0);
        f0 = vec3(pow((stone.x - 1.0) / (stone.x + 1.0), 2.0));
    }

    if (shimmer.x > 0.0) {                                   // what each layer throws back is in step for one colour only, and the angle says which
        float slant = sqrt(1.0 - (1.0 - ndv * ndv) * 0.42);
        vec3 film = 0.5 + 0.5 * cos(2.0 * PI * shimmer.y * slant / vec3(0.63, 0.53, 0.45));
        f0 = mix(f0, film * film * 0.72, shimmer.x);
        diffuse *= 1.0 - 0.45 * shimmer.x;
    }

    vec3 color = shade(n, v, sun_dir.xyz, diffuse, f0, a);
    float kept = 1.0;
    if (coat.x > 0.0) {
        vec3 over = varnish(ng, v, sun_dir.xyz, kept);
        color = color * kept + over;
    }
    vec3 sunshine = sun_color.rgb * stained(v_world);
    color *= sunshine * sunlit;
    if (color.r + color.g + color.b > 0.0) color *= shadow_at(v_world, ng, v_depth);       // (nothing to darken where the sun is behind)
    float behind = max(-dot(n, sun_dir.xyz), 0.0);
    if (translucency > 0.0 && behind > 0.0)
        color += diffuse / PI * translucency * behind * sunshine * shadow_at(v_world, -ng, v_depth);
    if (back_light.r + back_light.g + back_light.b > 0.0) {
        color += min(shade(n, v, back_dir, diffuse, f0, max(a, 0.18)), vec3(0.32)) * back_light;       // (never more than something white throws back: at this angle a mirror would only blind)
        if (translucency > 0.0) color += diffuse / PI * translucency * max(-dot(n, back_dir), 0.0) * back_light;
    }

    int count = int(counts.x + 0.5);
    for (int i = 0; i < count; i++) {
        vec4 lp = lights[i * 4];
        vec4 lc = lights[i * 4 + 1];
        vec3 d = lp.xyz - v_world;
        float dist2 = dot(d, d);
        float range = lp.w;
        if (dist2 > range * range || (lc.w < 0.5 && v_world.y < lights[i * 4 + 2].z)) continue;
        vec3 l = d * inversesqrt(max(dist2, 1e-8));
        float x = dist2 / (range * range);
        float window = clamp(1.0 - x * x, 0.0, 1.0);
        vec4 le = lights[i * 4 + 3];
        float att = window * window / max(dist2 + le.y, 0.01);
        if (lc.w > 0.5) {
            vec4 ld = lights[i * 4 + 2];
            float cd = dot(-l, ld.xyz);
            att *= smoothstep(ld.w, le.x, cd);
        }
        if (att <= 0.0) continue;
        // a lamp whose glowing body is in the scene: a mirror shows that body, and no highlight on top of it
        bool shown = lc.w < 0.5 && refl_strength > 0.0 && lights[i * 4 + 2].y > 0.5;
        vec3 light;
        if (coat.x > 0.0) {                                  // (what lies under the varnish is never a mirror itself)
            vec3 over = varnish(ng, v, l, kept);
            light = (shade(n, v, l, diffuse, f0, a) * kept + (shown ? vec3(0.0) : over)) * lc.rgb * att;
        } else light = (shown ? diffuse / PI * max(dot(n, l), 0.0) : shade(n, v, l, diffuse, f0, a)) * lc.rgb * att;
        if (translucency > 0.0) light += diffuse / PI * translucency * max(-dot(n, l), 0.0) * lc.rgb * att;
        if (le.z > 0.5 && dot(light, light) > 0.0)
            light *= lamp_seen(int(le.z + 0.5) - 1, lp.xyz, v_world, ng, range, le.w);
        color += light;
    }

    if (ground_light > 0.0) {
        vec2 at = (v_world.xz - ground.xy) * ground.zw;
        vec3 lit = textureLod(ground_tex, at, 0.0).rgb;
        // the light gets brighter towards the lamp: so that is where it comes from
        vec2 near = 1.0 / vec2(textureSize(ground_tex, 0));
        vec2 slope = vec2(dot(textureLod(ground_tex, at + vec2(near.x, 0.0), 0.0).rgb - textureLod(ground_tex, at - vec2(near.x, 0.0), 0.0).rgb, vec3(1.0)),
                          dot(textureLod(ground_tex, at + vec2(0.0, near.y), 0.0).rgb - textureLod(ground_tex, at - vec2(0.0, near.y), 0.0).rgb, vec3(1.0)));
        slope *= ground.zw / near * 0.5 / max(dot(lit, vec3(1.0)), 1e-5);
        vec3 from = normalize(vec3(slope.x, 1.1, slope.y));
        // these lamps are things that can be seen: where the floor mirrors them, it shows no highlight on top of that
        vec3 fallen = refl_strength > 0.0 ? diffuse / PI * max(dot(n, from), 0.0) : shade(n, v, from, diffuse, f0, a);
        if (ground_wrap > 0.0) fallen = mix(fallen, diffuse / PI * (0.5 + 0.5 * dot(n, from)), ground_wrap);
        color += fallen * lit * ground_light / from.y;
    }

    float ao = mix(1.0, texture(occ_tex, uv).r, mparams.w);
    if (env.z > 0.5) ao *= texture(ssao_tex, gl_FragCoord.xy * viewport.zw).r;
    vec3 fr = f0 + (max(vec3(1.0 - rough), f0) - f0) * pow(1.0 - ndv, 5.0);
    vec2 ab = texture(brdf_lut, vec2(ndv, rough)).rg;
    vec3 r = reflect(-v, n);
    if (brushed != 0.0) {                                    // it mirrors what lies across its lines, drawn out
        vec3 line = brushed > 0.0 ? line_t : line_b;
        vec3 bent = cross(cross(line, v), line);
        r = reflect(-v, normalize(mix(n, bent, abs(brushed) * 0.8)));
    }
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
    vec3 round_ = diff_ibl * ao + spec_ibl * spec_occ;
    if (sheen.a > 0.0) round_ += sheen.rgb * sh_eval(n) * (0.10 + 0.62 * pow(1.0 - ndv, 3.0)) * ao;
    if (coat.x > 0.0) {
        float cv = max(dot(ng, v), 1e-4);
        float fc = (0.04 + 0.96 * pow(1.0 - cv, 5.0)) * coat.x;
        vec3 rc = reflect(-v, ng);
        vec3 over = textureLod(env_spec, env_uv(rc), coat.y * env.x).rgb;
        if (env_mix > 0.0) over = mix(over, textureLod(env_spec2, env_uv(rc), coat.y * env.x).rgb, env_mix);
        if (refl_strength > 0.0)
            over = mix(over, textureLod(refl_tex, gl_FragCoord.xy * viewport.zw, coat.y * refl_lod).rgb / max(sun_color.w, 1e-3), refl_strength);
        round_ = round_ * (1.0 - fc) + over * fc * mix(0.35, 1.0, ao);
    }
    color += round_ * sun_color.w;
    if (clear_body) color += seen_through(n, ng, v, base_c.rgb, rough) * (1.0 - fr);
    if (facets > 0) {
        vec3 inside = vec3(0.0), nl = normalize(ng * v_turn), dx = dFdx(v_root), dy = dFdy(v_root);
        for (int i = 0; i < stone_work.x; i++) {             // several rays for a pixel, or its fine facets would flicker
            vec2 at = stone_work.x == 1 ? vec2(0.0) : vec2(float(i % 2) - 0.5, float(i / 2) - (stone_work.x > 2 ? 0.5 : 0.0)) * 0.5;
            inside += through_stone(v_root + dx * at.x + dy * at.y, nl, base_c.rgb);
        }
        inside /= float(stone_work.x);
        // its own light sits in the depth of it: brightest where most of its colour is
        color += inside * (1.0 - fr) + base_c.rgb * stone.w * (0.35 + 0.65 * ndv) * (0.55 + 0.9 * dot(inside, vec3(0.3, 0.5, 0.2)));
    }
    color *= abs(v_tangent.w);               // shade baked into the vertices (MeshData.shaded)
    color += emissive_factor * texture(emissive_tex, uv).rgb * v_tint.rgb;     // tints colour the glow too
    if (pulse > 0.0) {
        vec3 run = vec3(0.0);
        for (int i = 0; i < pulses; i++) {
            float d = (length(v_world.xz - pulse_at[i].xy) - pulse_at[i].z) / pulse_at[i].w;
            run += pulse_light[i] * exp(-d * d);
        }
        color += run * pulse * metallic * (0.25 + base_c.rgb);
    }
    float edge = rim.w > 0.0 ? pow(1.0 - clamp(dot(n, v), 0.0, 1.0), rim.w) : 0.0;
    color += rim.rgb * v_tint.rgb * edge;
    if (ground_veil > 0.0 && ground_light > 0.0) color *= mix(1.0, textureLod(ground_tex, (v_world.xz - ground.xy) * ground.zw, 0.0).a, ground_veil);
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
    if (soft > 0.0 && mode >= 2)
        alpha *= clamp((eye_distance(texture(behind_depth, gl_FragCoord.xy * viewport.zw).r) - v_depth) / soft, 0.0, 1.0);
    out_color = vec4(color * alpha, mode == 3 ? 0.0 : alpha * cover);        // 3 (add): light on top of what is behind; fur: how much of the pixel a hair covers
}
""".replace("MAX_PULSES", str(MAX_PULSES)).replace("MAX_FACETS", str(MAX_FACETS))

DEPTH_FS = VERSION + DISSOLVE + """
in vec2 v_uv;
in vec4 v_tint;
uniform sampler2D base_tex;
uniform vec4 base_factor;
uniform vec4 mflags;
uniform vec2 uv_scale;
uniform vec2 uv_shift;
void main() {
    if (int(mflags.y + 0.5) == 1 && texture(base_tex, v_uv * uv_scale + uv_shift).a * base_factor.a * v_tint.a < mflags.x) discard;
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
centroid in vec3 v_normal;
in vec2 v_uv;
in vec4 v_tint;
uniform sampler2D base_tex;
uniform vec4 base_factor;
uniform vec4 mflags;
uniform vec2 uv_scale;
uniform vec2 uv_shift;
out vec4 out_normal;
void main() {
    if (int(mflags.y + 0.5) == 1 && texture(base_tex, v_uv * uv_scale + uv_shift).a * base_factor.a * v_tint.a < mflags.x) discard;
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

DUST_FS = VERSION + FRAME_BLOCK + LAMPS + STAIN + """
// the light of the lamps hanging in dusty air, between the eye and the first solid thing
in vec2 v_uv;
uniform sampler2D depth_tex;
uniform float dust;
uniform float beams;                 // how much of the sun's light the air shows
uniform sampler2DShadow shadow_map;
out vec4 out_color;
const int STEPS = 14;
const int BEAM_STEPS = 24;
const float PI = 3.14159265359;

// how thick the dust hangs: slow clouds of it, drifting
float cloud(vec3 p) {
    p = p * 1.7 + vec3(camera.w * 0.045, -camera.w * 0.02, camera.w * 0.03);
    return 0.62 + 0.38 * (sin(p.x * 2.1 + 1.7 * sin(p.y * 1.3 + p.z)) * sin(p.y * 2.7 + 1.3 * sin(p.z * 1.9 - p.x)) + 0.5 * sin(p.z * 5.3 + p.x * 3.1 + 2.0 * sin(p.y * 2.2)));
}

// the sun's light between the eye and what it sees, where nothing stands in its way
vec3 sunlit(vec3 ro, vec3 rd, float len, float jitter) {
    int count = int(shadow.z + 0.5);
    if (beams <= 0.0 || count == 0 || sun_dir.w < 0.5) return vec3(0.0);
    float ahead = -dot(rd, vec3(view[0][2], view[1][2], view[2][2]));         // distances in the shadow map are measured straight ahead
    float t0 = 0.0, t1 = min(len, splits[count - 1] / max(ahead, 0.1));
    float side = dot(stain_plane, vec4(ro, 1.0)), nearer = -dot(stain_plane.xyz, rd);
    if (side > 0.0 && nearer > 1e-4) t1 = min(t1, side / nearer);            // only the air inside: what is beyond the coloured pane is another place
    vec3 acc = vec3(0.0);
    for (int k = 0; k < BEAM_STEPS; k++) {
        float t = mix(t0, t1, (float(k) + jitter) / float(BEAM_STEPS));
        vec3 p = ro + rd * t;
        int c = 0;
        while (c < count - 1 && t * ahead > splits[c]) c++;
        vec4 s = cascade[c] * vec4(p, 1.0);
        vec2 tile = vec2(float(c % 2), float(c / 2)) * 0.5;
        if (any(lessThan(s.xy, tile)) || any(greaterThan(s.xy, tile + 0.5))) { acc += stained(p); continue; }
        float open = texture(shadow_map, vec3(s.xy, s.z));
        if (open > 0.0) acc += open * cloud(p) * stained(p);
    }
    float mu = dot(rd, sun_dir.xyz);
    float phase = 0.7 / (4.0 * PI) + 0.3 * (1.0 - 0.36) / (4.0 * PI * pow(1.36 - 1.2 * mu, 1.5));
    return sun_color.rgb * beams * phase * acc / float(BEAM_STEPS) * (t1 - t0);
}

void main() {
    vec4 p = inv_view_proj * vec4(v_uv * 2.0 - 1.0, texture(depth_tex, v_uv).r * 2.0 - 1.0, 1.0);
    vec3 ro = camera.xyz, rd = p.xyz / p.w - ro;
    float len = length(rd);
    rd /= len;
    ivec2 cell = ivec2(gl_FragCoord.xy) & 3;             // the 16 steps of this pattern even out under the blur
    int bayer = (((cell.x ^ cell.y) & 1) << 3) | ((cell.y & 1) << 2) | (((cell.x ^ cell.y) & 2)) | ((cell.y & 2) >> 1);
    float jitter = (float(bayer) + 0.5) / 16.0;
    vec3 sum = vec3(0.0);
    int count = int(counts.x + 0.5);
    for (int i = 0; i < count; i++) {
        vec4 lp = lights[i * 4], lc = lights[i * 4 + 1], le = lights[i * 4 + 3];
        float haze = lights[i * 4 + 2].x;
        if (lc.w > 0.5 || haze <= 0.0) continue;                       // spot lights are left out
        vec3 q = lp.xyz - ro;
        float b = dot(q, rd);
        float h2 = max(dot(q, q) - b * b, 0.0);
        float half2 = lp.w * lp.w - h2;
        if (half2 <= 0.0) continue;
        float t0 = max(b - sqrt(half2), 0.0), t1 = min(b + sqrt(half2), len);
        if (t1 <= t0) continue;
        // steps set closer together near the lamp, where the light is strongest: equal turns seen from it
        float D = sqrt(h2 + le.y + 1e-3);
        float a0 = atan((t0 - b) / D), a1 = atan((t1 - b) / D);
        int slot = int(le.z + 0.5) - 1;
        int steps = slot >= 0 ? STEPS : 3;
        float acc = 0.0;
        for (int k = 0; k < steps; k++) {
            float t = b + D * tan(mix(a0, a1, (float(k) + jitter) / float(steps)));
            vec3 d = ro + rd * t - lp.xyz;
            float x = dot(d, d) / (lp.w * lp.w);
            float w = clamp(1.0 - x * x, 0.0, 1.0);
            if (slot >= 0) {
                int face;
                vec2 f;
                float m = lamp_view(d, face, f);
                if (m > LAMP_START) w *= texture(lamp_shadow, vec3(lamp_uv(slot, face, f), lamp_z(m, lp.w)));
            }
            acc += w * w;
        }
        sum += lc.rgb * haze * acc / float(steps) * (a1 - a0) / D;
    }
    out_color = vec4(min(sum * dust + sunlit(ro, rd, len, jitter), vec3(60.0)), 1.0);
}
""".replace("LAMP_START", str(LAMP_NEAR * 1.02))

# 4 x 4 pixels averaged, leaving out those of other surfaces: once to clear the pattern, then to lay it over the frame
DUST_BLUR_FS = VERSION + """
in vec2 v_uv;
uniform sampler2D src;
uniform sampler2D depth_tex;
uniform vec2 texel;
uniform vec2 near_far;
uniform float spread;
out vec4 out_color;

float lin(float d) { float z = d * 2.0 - 1.0; return 2.0 * near_far.x * near_far.y / (near_far.y + near_far.x - z * (near_far.y - near_far.x)); }

void main() {
    float center = lin(texture(depth_tex, v_uv).r);
    vec3 sum = vec3(0.0);
    float wsum = 0.0;
    for (int y = 0; y < 4; y++) {
        for (int x = 0; x < 4; x++) {
            vec2 uv = v_uv + (vec2(x, y) - 1.5) * spread * texel;
            float w = 1.0 / (0.02 + abs(lin(texture(depth_tex, uv).r) - center) / center);
            sum += texture(src, uv).rgb * w;
            wsum += w;
        }
    }
    out_color = vec4(sum / wsum, 0.0);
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
    soft: float = 0.0                # metres: evens the light out, so what is much nearer than this doesn't burn out
    shadows: bool = False            # casts shadows all round (the first MAX_LAMPS of a frame's lights that ask)
    size: float = 0.04               # the flame's radius: the bigger, the sooner a shadow's edge goes soft
    haze: float = 1.0                # how much of its light the renderer's dust picks up
    seen: bool = False               # what glows is drawn too: mirrors show that, and no highlight on top of it
    above: float = -1e9              # lights nothing below this height: for a lamp over a table, which without shadows would shine through it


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
    spread: tuple | None = None          # many copies: (each one's row, centre, radius and scale), to leave out those not seen
    spans: dict | None = None            # and then (first row, how many) for each view

    def span(self, view) -> tuple[int, int]:
        """The instances to draw for a view: 0 the camera, 1 and up the cascades, "mirror0" and "mirror1", None any other."""
        return (self.base, self.count) if view is None or self.spans is None else self.spans[view]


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
        self.full_shadow_size = int(shadow_size)      # at the highest graphics quality
        self.shadow_size = 0
        self.cascades = max(0, min(MAX_CASCADES, int(cascades)))
        self.ssao = ssao
        self.sky = True                  # False: what the frame already holds stays behind the scene
        self.shadow_near = 0.0           # nothing nearer than this needs a shadow (a side view's empty foreground)
        self.shadow_distance = 120.0
        self.shadow_softness = 1.0
        self.normal_bias = 1.2
        self.ssao_radius = 0.5
        self.ssao_strength = 1.4
        self.lamp_shadow_size = 1024     # texels along each of the six views of a light that casts shadows
        self.dust = 0.0                  # how much the air shows the light of the lamps (0: clear air)
        self.beams = 0.0                 # and that of the sun: shafts of it, wherever something stands in its way
        self.stain = None                # a coloured pane that the sun shines through (``stain.Stain``), or None
        self.pulses: list = []           # circles of light that run through metal: ((x, z), how far, how wide, linear light) each, MAX_PULSES at most
        self.time = 0.0
        self.wind = (0.0, 0.0)           # which way and how hard it blows (x, z), for plants (``Material.sway``)
        self.lean = (0.0, 0.0)           # how far every plant leans just now, wind or no wind: whatever it stands on was moved
        self.tread = None                # what has been rolled over: (picture, (x, z, width, depth)), the place it covers in the plants' own frame
        self.back_light = None           # a second sun that casts no shadows, for the edges of things: (towards it, its linear light), or None
        self.ground = None               # a GroundLight: what glows lights the floor (``Material.ground_light``)
        self.reflection_plane = None     # mirror plane: a height (y up), a plane (nx, ny, nz, d) with n.p + d = 0, or None
        self.floor_plane = None          # a second one, for materials whose ``mirror`` is 1 (not at the lowest graphics quality)
        self.reflection_scale = 0.5      # reflection resolution as a share of the frame
        self._refl: dict = {}            # each mirror's picture: (texture, depth, framebuffer, mip levels)
        self.depth_first = False         # lay down the depths of the solid things before their colours: pays where much hides behind much and is dear to paint
        self._mirrors: dict = {}         # and those that show this frame
        self._behind = None              # what clear bodies show: (picture, framebuffer, mip levels), made when needed
        self._looks: dict = {}           # what each material of this frame sets
        self._values: dict = {}          # what each program's material uniforms were last set to
        self._forget()
        self._cull = "back"

        self.main = ctx.program(vertex_shader=GEOMETRY_VS, fragment_shader=MAIN_FS)
        self.prepass = ctx.program(vertex_shader=GEOMETRY_VS, fragment_shader=PREPASS_FS)
        self.depth = ctx.program(vertex_shader=SHADOW_VS, fragment_shader=DEPTH_FS)
        self.ssao_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=SSAO_FS)
        self.blur_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=BLUR_FS)
        self.sky_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=SKY_FS)
        self.dust_prog = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=DUST_FS)
        self.dust_blur = ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=DUST_BLUR_FS)
        self._quad = {p: ctx.vertex_array(p, []) for p in (self.ssao_prog, self.blur_prog, self.sky_prog, self.dust_prog,
                                                           self.dust_blur)}
        for prog, names in ((self.main, ("base_tex", "mr_tex", "normal_tex", "occ_tex", "emissive_tex", "brdf_lut",
                                         "env_spec", "shadow_map", "ssao_tex")),
                            (self.prepass, ("base_tex",)), (self.depth, ("base_tex",))):
            for unit, name in enumerate(names):
                _set(prog, name, unit)
        _set(self.main, "refl_tex", 10)
        _set(self.main, "behind_tex", 15)
        _set(self.main, "behind_depth", 16)
        for prog in (self.main, self.prepass):
            _set(prog, "tread_tex", 17)
        _set(self.main, "ground_tex", 18)
        for prog in (self.main, self.dust_prog):
            _set(prog, "stain_tex", 19)
        for prog in (self.main, self.dust_prog):
            _set(prog, "lamp_shadow", 13)
            _set(prog, "lamp_depth", 14)
        _set(self.dust_prog, "shadow_map", 7)
        self.frame_ubo = ctx.buffer(reserve=FRAME_FLOATS * 4)
        self.frame_ubo_refl = ctx.buffer(reserve=FRAME_FLOATS * 4)
        self.light_ubo = ctx.buffer(reserve=MAX_LIGHTS * 64)
        self.instance_capacity = 1024
        self.instance_ssbo = ctx.buffer(reserve=self.instance_capacity * INSTANCE_FLOATS * 4)
        self.white = ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
        self.flat = ctx.texture((1, 1), 4, bytes((128, 128, 255, 255)))
        self.black = ctx.texture((1, 1), 4, b"\x00\x00\x00\xff")
        self._shadow_target(self.full_shadow_size)
        self._lamp_atlas = None          # (texture, framebuffer, texels along a view, lamps it holds), made when needed
        self._no_lamps = ctx.depth_texture((1, 1))
        self._no_lamps.compare_func = "<="
        self._plain = ctx.sampler(filter=(ctx.NEAREST, ctx.NEAREST), repeat_x=False, repeat_y=False)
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
        self.extras: list = []
        self.solids: list = []
        self.backdrop = None             # paints what is behind everything instead of the environment (``cosmos.Cosmos``); set it after begin()
        self.rows: list[np.ndarray] = []
        self.count = 0
        self.stats = {}

    # ------------------------------------------------------------------ targets
    def _shadow_target(self, texels: int) -> None:
        """The sun's shadow atlas: up to four cascades of ``texels`` along each side."""
        if texels == self.shadow_size:
            return
        if self.shadow_size:
            self.shadow_fbo.release()
            self.shadow_tex.release()
        self.shadow_size = texels
        ctx = self.ctx
        self.shadow_tex = ctx.depth_texture((texels * 2, texels * 2))
        self.shadow_tex.compare_func = "<="
        self.shadow_tex.filter = (ctx.LINEAR, ctx.LINEAR)
        self.shadow_tex.repeat_x = self.shadow_tex.repeat_y = False
        self.shadow_fbo = ctx.framebuffer(depth_attachment=self.shadow_tex)

    def resize(self, size) -> None:
        size = (max(1, int(size[0])), max(1, int(size[1])))
        if size == self.size:
            return
        self._release_targets()
        self.size = size
        ctx = self.ctx
        self.pre_depth = ctx.depth_texture(size)
        self.pre_depth.filter = (ctx.NEAREST, ctx.NEAREST)
        self.pre_depth.compare_func = ""                 # read as plain depths, not compared as a shadow map is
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
        for obj in getattr(self, "_dust_targets", None) or ():
            obj.release()
        self._dust_targets = None        # made when there is dust to draw
        for obj in (getattr(self, "_behind", None) or ())[:2]:
            obj.release()
        self._behind = None

    # ------------------------------------------------------------------ queue
    def begin(self, camera: Camera, environment, lights=(), fog: Fog | None = None, time: float = 0.0) -> None:
        self.camera = camera
        self.env = environment
        self.lights = list(lights)[:MAX_LIGHTS]
        self._lamps = [lt for lt in self.lights if getattr(lt, "shadows", False)][:MAX_LAMPS]
        self.fog = fog
        self.time = time
        self.items = []
        self.extras = []
        self.solids = []
        self.backdrop = self.back_light = None
        self.rows = []
        self.count = 0

    def draw_extra(self, thing) -> None:
        """Queue something that draws itself: ``thing.paint(renderer, mirrored)`` is called among the see-through surfaces
        and again for the mirror, with the frame's view bound (``FRAME_BLOCK``) and whatever it draws added as light."""
        self.extras.append(thing)

    def draw_solid(self, thing) -> None:
        """Queue something solid that draws itself: ``thing.paint(renderer, mirrored)`` is called after the other solid things, and
        again for the mirror. It casts no shadow: a ``shadow_only`` stand-in can."""
        self.solids.append(thing)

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

    def draw_instanced(self, mesh, material: Material, matrices, tints=None, still: dict | None = None) -> None:
        """Queue many copies of a mesh in one draw (N x 4 x 4 matrices, optional N x 4 linear tints).

        A tint multiplies the base colour and the emissive light, so one glowing material can take many colours.
        Its alpha fades each copy: see-through materials by their opacity, solid ones by dissolving.
        ``still``: a dict of the caller's own, for copies that are drawn again and again without a change. What is worked out about
        them the first time is kept in it: hand in an empty one when anything about them has changed.
        """
        if still:
            center, radius, spread, rows = still["kept"]
            self.items.append(_Item(mesh, material, self.count, len(rows), center, radius, spread=spread))
            self.rows.append(rows)
            self.count += len(rows)
            return
        mats = np.asarray(matrices, np.float32).reshape(-1, 4, 4)
        n = len(mats)
        if not n:
            return
        rows = np.empty((n, INSTANCE_FLOATS), np.float32)
        rows[:, :16] = mats.transpose(0, 2, 1).reshape(n, 16)          # column-major for GLSL
        rows[:, 16:] = 1.0 if tints is None else np.asarray(tints, np.float32).reshape(n, 4)
        centers = mats[:, :3, :3] @ mesh.center + mats[:, :3, 3]
        turns = mats[:, :3, :3]
        scales = np.sqrt(np.einsum("nij,nij->nj", turns, turns)).max(axis=1)
        if n == 1:
            center, radius = centers[0], float(mesh.radius * scales[0])
        else:
            reach = mesh.radius * scales
            lo, hi = (centers - reach[:, None]).min(axis=0), (centers + reach[:, None]).max(axis=0)
            center = (lo + hi) * 0.5
            radius = math.dist(lo, hi) * 0.5
        spread = (rows, centers, reach, scales) if n >= CULL_FROM else None
        if still is not None:
            still["kept"] = center, radius, spread, rows
        self.items.append(_Item(mesh, material, self.count, n, center, radius, spread=spread))
        self.rows.append(rows)
        self.count += n

    def draw_groups(self, groups) -> None:
        """Queue many small draws at once: (mesh, material, [4 x 4 matrices], [linear tints]) each. The same as ``draw_instanced`` for
        every one of them, but the arithmetic is done for all together: figures are made of dozens of pieces."""
        groups = [g for g in groups if len(g[2])]
        if not groups:
            return
        sizes = [len(g[2]) for g in groups]
        mats = np.array([m for g in groups for m in g[2]], np.float32)
        total = len(mats)
        rows = np.empty((total, INSTANCE_FLOATS), np.float32)
        rows[:, :16] = mats.transpose(0, 2, 1).reshape(total, 16)
        rows[:, 16:] = np.array([t for g in groups for t in g[3]], np.float32)
        turns = mats[:, :3, :3]
        middle = np.repeat(np.array([g[0].center for g in groups], np.float32), sizes, axis=0)
        centers = (turns @ middle[:, :, None])[:, :, 0] + mats[:, :3, 3]
        scales = np.sqrt(np.einsum("nij,nij->nj", turns, turns)).max(axis=1)
        reach = np.repeat(np.array([g[0].radius for g in groups], np.float32), sizes) * scales
        lo, hi = centers - reach[:, None], centers + reach[:, None]
        at = 0
        for (mesh, material, _m, _t), n in zip(groups, sizes, strict=True):
            end = at + n
            if n == 1:
                center, radius = centers[at], float(reach[at])
            else:
                a, b = lo[at:end].min(axis=0), hi[at:end].max(axis=0)
                center, radius = (a + b) * 0.5, math.dist(a, b) * 0.5
            self.items.append(_Item(mesh, material, self.count + at, n, center, radius,
                                    spread=(rows[at:end], centers[at:end], reach[at:end], scales[at:end]) if n >= CULL_FROM else None))
            at = end
        self.rows.append(rows)
        self.count += total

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
        self.quality = q = frame.quality
        self._looks = {}
        self._shadow_target(max(16, int(self.full_shadow_size * q.shadows)))
        self._ao = self.ssao and q.ssao
        w, h = self.size
        aspect = w / h
        cam = self.camera
        view = cam.view()
        proj = cam.projection(aspect)
        self._proj = proj
        view_proj = proj @ view
        planes = m3.frustum_planes(view_proj)
        cascades = self._fit_cascades(view, aspect) if self.cascades else []
        self.stats = {"items": len(self.items), "instances": self.count, "drawn": 0, "shadow_drawn": 0}
        mirrors = {0: self.reflection_plane, 1: self.floor_plane if q.ssao else None}
        used = {it.material.mirror for it in self.items if it.material.planar_reflection > 0}
        mirrors = {slot: self._mirrored(view, proj, plane) for slot, plane in mirrors.items() if plane is not None and slot in used}
        views = {0: planes, **{i + 1: c[2] for i, c in enumerate(cascades)}, **{f"mirror{slot}": m[4] for slot, m in mirrors.items()}}
        self._cull_instances(views)
        self._upload(view, proj, view_proj, cascades)
        self._cascades = cascades
        self.items.sort(key=lambda it: (id(it.material), id(it.mesh)))
        self._forget()
        # every item's bounding sphere in two arrays, so each pass culls them all in one go
        self._centers = np.array([it.center for it in self.items], np.float32).reshape(-1, 3)
        self._radii = np.array([it.radius for it in self.items], np.float32)
        visible = [it for it in self._visible_items(planes) if not it.material.shadow_only]
        cam_pos = np.asarray(cam.position, np.float32)
        opaque = [it for it in visible if not it.material.transparent]
        clear = [it for it in visible if it.material.transparent]
        opaque.sort(key=lambda it: (id(it.material), id(it.mesh)))
        for it in clear:
            it.sort_key = -float(np.linalg.norm(it.center - cam_pos))
        clear.sort(key=lambda it: it.sort_key)

        self._cull = "back"                       # (an error halfway through the last frame may have left these)
        ctx.disable_direct(ALPHA_TO_COVERAGE)
        ctx.enable(ctx.DEPTH_TEST)
        ctx.depth_func = "<"
        # blending left on by whatever drew last (an interface canvas, say) would add each pass onto the
        # previous frame's targets
        ctx.disable(ctx.BLEND)
        # 1. shadows
        if cascades:
            self._shadow_pass(cascades)
        if self._lamps:
            self._lamp_pass()
        # 2. pre-pass + ambient occlusion
        see_through = any(it.material.clear for it in clear)
        soft = any(it.material.soft > 0.0 for it in clear)
        if self._ao or self.dust > 0 or self.beams > 0 or see_through or soft:
            self._prepass(opaque)
        if self._ao:
            self._ssao_pass()
        # 3. the scene mirrored in the reflection plane, for wet roads and polished floors
        self._mirrors = {}
        shown = {}
        for slot, mirror in mirrors.items():
            if any(it.material.planar_reflection > 0 and it.material.mirror == slot for it in visible):
                shown[slot] = self._reflection_pass(proj, cascades, slot, mirror)
        self._mirrors = shown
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
        furry = [it for it in opaque if it.material.fur > 0.0]
        solid = [it for it in opaque if it.material.fur <= 0.0]
        if self.depth_first:
            _write(fbo, colour=False, depth=True)
            for it in solid:
                self._draw_item(self.prepass, it, textures=False)
            _write(fbo, colour=True, depth=True)
            ctx.depth_func = "<="
            self._forget()
            self._bind_shared()
        for it in solid:
            self._draw_item(self.main, it, textures=True)
        ctx.depth_func = "<"
        if furry:
            # the samples of a pixel are shared out between its hairs, as they are along an edge
            ctx.enable_direct(ALPHA_TO_COVERAGE)
            for it in furry:
                self._draw_item(self.main, it, textures=True)
            ctx.disable_direct(ALPHA_TO_COVERAGE)
        self._paint_solids(mirrored=False)
        # 5. sky behind everything
        ctx.depth_func = "<="
        ctx.disable(ctx.CULL_FACE)
        if self.sky or self.backdrop is not None:
            self.frame_ubo.bind_to_uniform_block(0)
            self._paint_sky(mirrored=False)
        ctx.depth_func = "<"
        self._forget()
        # 6. see-through surfaces, back to front
        if clear:
            if see_through:
                self._copy_behind(fbo)
                fbo.use()
                ctx.viewport = (0, 0, w, h)
            ctx.enable(ctx.BLEND)
            ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
            _write(fbo, colour=True, depth=False)
            self._bind_shared()
            if soft:
                self.pre_depth.use(16)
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
        if self.extras:
            self._paint_extras(fbo, mirrored=False)
        ctx.disable(ctx.CULL_FACE)
        ctx.disable(ctx.DEPTH_TEST)
        # 7. the lamps' light in the air
        if (self.dust > 0 and self.lights) or (self.beams > 0 and cascades):
            self._dust_pass(fbo)
        self._mirrors = {}

    # ------------------------------------------------------------------ passes
    def _copy_behind(self, fbo) -> None:
        """Keeps the solid scene as a picture, with blurred copies for frosted glass."""
        ctx = self.ctx
        if self._behind is None:
            tex = ctx.texture(self.size, 4, dtype="f2")
            tex.repeat_x = tex.repeat_y = False
            levels = max(1, int(math.log2(max(self.size))) - 2)
            tex.build_mipmaps(0, levels)
            tex.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
            self._behind = (tex, ctx.framebuffer(color_attachments=[tex]), levels)
        tex, copy, levels = self._behind
        ctx.copy_framebuffer(copy, fbo)
        tex.build_mipmaps(0, levels)
        tex.use(15)
        self.pre_depth.use(16)

    def _paint_solids(self, mirrored: bool) -> None:
        """Solid things that draw themselves."""
        if not self.solids:
            return
        self.ctx.enable(self.ctx.CULL_FACE)
        self.ctx.cull_face = "front" if mirrored else "back"
        for thing in self.solids:
            (self.frame_ubo_refl if mirrored else self.frame_ubo).bind_to_uniform_block(0)
            thing.paint(self, mirrored)
        self.ctx.cull_face = "back"
        self._forget()
        self._bind_shared()
        if mirrored:
            self.frame_ubo_refl.bind_to_uniform_block(0)

    def _paint_extras(self, fbo, mirrored: bool) -> None:
        """Things that draw themselves, adding light."""
        ctx = self.ctx
        ctx.enable(ctx.BLEND | ctx.DEPTH_TEST)
        ctx.disable(ctx.CULL_FACE)
        ctx.blend_func = ctx.ONE, ctx.ONE
        _write(fbo, colour=True, depth=False)
        for thing in self.extras:
            (self.frame_ubo_refl if mirrored else self.frame_ubo).bind_to_uniform_block(0)
            thing.paint(self, mirrored)
        _write(fbo, colour=True, depth=True)
        ctx.disable(ctx.BLEND)
        self._forget()

    def _env_mix(self) -> tuple:
        """The environment cross-faded with this one (an EnvironmentBlend's second) and how far, or itself and 0."""
        second = getattr(self.env, "second", None)
        mix = float(getattr(self.env, "mix", 0.0)) if second is not None else 0.0
        return (second if mix > 0.0 else self.env), mix

    def _paint_sky(self, mirrored: bool) -> None:
        """What is behind everything: the environment, or the backdrop in its place."""
        if self.backdrop is not None:
            self.backdrop.paint(self, mirrored)
            return
        self._bind_sky()
        self._quad[self.sky_prog].render(vertices=3)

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
        _set(self.main, "wind", (*(float(v) for v in self.wind), *(float(v) for v in self.lean)))
        picture, (x, z, w, d) = self.tread or (self.black, (0.0, 0.0, 0.0, 0.0))
        picture.use(17)
        _set(self.main, "tread", (float(x), float(z), 1.0 / w if w else 0.0, 1.0 / d if d else 0.0))
        (self.black if self.ground is None else self.ground.texture).use(18)
        _set(self.main, "ground", (0.0, 0.0, 0.0, 0.0) if self.ground is None else self.ground.mapping)
        _set(self.main, "ground_wrap", float(getattr(self.ground, "wrap", 0.0)))
        _set(self.main, "ground_veil", float(getattr(self.ground, "veil", 0.0)))
        way, light = self.back_light or ((0.0, 1.0, 0.0), (0.0, 0.0, 0.0))
        _set(self.main, "back_dir", tuple(float(v) for v in m3.normalize(way)))
        _set(self.main, "back_light", tuple(float(v) for v in light))
        runs = self.pulses[-MAX_PULSES:]
        _set(self.main, "pulses", len(runs))
        if runs:
            rest = MAX_PULSES - len(runs)
            _set(self.main, "pulse_at", [(float(x), float(z), float(far), max(float(wide), 1e-4)) for (x, z), far, wide, _c in runs] + [(0.0, 0.0, 0.0, 1.0)] * rest)
            _set(self.main, "pulse_light", [tuple(float(v) for v in c) for _at, _far, _wide, c in runs] + [(0.0, 0.0, 0.0)] * rest)
        self._bind_stain(self.main)
        second, mix = self._env_mix()
        second.specular.use(11)
        _set(self.main, "env_spec2", 11)
        _set(self.main, "env_mix", mix)
        self.shadow_tex.use(7)
        self._bind_lamps(self.main)
        (self.ao_tex if self._ao else self.white).use(8)

    def _bind_stain(self, prog) -> None:
        """The coloured pane in the sun's way."""
        pane, none = self.stain, (0.0, 0.0, 0.0, 0.0)
        (self.white if pane is None else pane.texture).use(19)
        for name in ("plane", "across", "high"):
            _set(prog, f"stain_{name}", none if pane is None else getattr(pane, name))
        _set(prog, "stain_blur", 0.0 if pane is None else pane.blur)

    def _mirrored(self, view, proj, plane) -> tuple:
        """The camera on the other side of a mirror: (the plane's normal, its distance, view, view and lens, what it sees, where it is)."""
        n, d = _plane(plane)
        mirror = np.identity(4)
        mirror[:3, :3] -= 2.0 * np.outer(n, n)
        mirror[:3, 3] = -2.0 * d * n
        view_r = (view @ mirror).astype(np.float32)
        vp_r = proj @ view_r
        cam = np.asarray(self.camera.position, np.float64)
        return n, d, view_r, vp_r, m3.frustum_planes(vp_r), cam - 2.0 * (float(n @ cam) + d) * n

    def _reflection_pass(self, proj, cascades, slot: int, mirror) -> tuple:
        """Draw everything above a mirror, mirrored, into the picture that belongs to it: (that, its mip levels)."""
        ctx = self.ctx
        w, hh = self.size
        scale = self.reflection_scale * self.quality.reflections
        rs = (max(1, int(w * scale)), max(1, int(hh * scale)))
        if slot not in self._refl or self._refl[slot][0].size != rs:
            self._release_reflection(slot)
            tex = ctx.texture(rs, 4, dtype="f2")
            tex.repeat_x = tex.repeat_y = False
            depth = ctx.depth_renderbuffer(rs)
            fbo = ctx.framebuffer(color_attachments=[tex], depth_attachment=depth)
            levels = max(1, int(math.log2(max(rs))) - 2)
            tex.build_mipmaps(0, levels)
            tex.filter = (ctx.LINEAR_MIPMAP_LINEAR, ctx.LINEAR)
            self._refl[slot] = (tex, depth, fbo, levels)
        tex, _depth, fbo, levels = self._refl[slot]
        n, d, view_r, vp_r, planes, cam_r = mirror
        self.frame_ubo_refl.write(self._pack_frame(view_r, proj, vp_r, cascades, tuple(cam_r), False,
                                                   (rs[0], rs[1])))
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
            if m.transparent or m.shadow_only or (m.planar_reflection > 0 and m.mirror == slot) or not seen[i]:
                continue
            self._draw_item(self.main, it, textures=True, view=f"mirror{slot}")
        self._cull = "back"
        self._paint_solids(mirrored=True)
        ctx.depth_func = "<="
        ctx.disable(ctx.CULL_FACE)
        self._paint_sky(mirrored=True)
        ctx.depth_func = "<"
        if self.extras:
            self._paint_extras(fbo, mirrored=True)
        tex.build_mipmaps(0, levels)
        _set(self.main, "clip_on", 0)
        self.stats["reflected"] = True
        return tex, levels

    def _visible_items(self, planes, mask: bool = False):
        """The items whose bounding spheres touch the frustum ``planes`` (or a mask over ``self.items``)."""
        if not len(self.items):
            return np.zeros(0, bool) if mask else []
        d = self._centers @ planes[:, :3].T + planes[:, 3]
        seen = (d >= -self._radii[:, None]).all(axis=1)
        if mask:
            return seen
        return [it for it, ok in zip(self.items, seen, strict=True) if ok]

    def _cull_instances(self, views) -> None:
        """Of every big group, line up the copies each view can see, so the graphics card skips the rest."""
        groups = [it for it in self.items if it.spread is not None]
        if not groups:
            return
        rows, centers, reach = (np.concatenate([it.spread[k] for it in groups]) for k in range(3))
        # the shader moves a plant's tips: twice its sway where it is trodden, and with the wind on top
        push = 2.0 + 1.3 * math.hypot(*self.wind) + math.hypot(*self.lean)
        reach = reach + np.concatenate([it.spread[3] * (it.material.sway * push) for it in groups])
        ends = np.cumsum([0] + [it.count for it in groups])
        for it in groups:
            it.spans = {}
        for name, planes in views.items():
            seen = (centers @ planes[:, :3].T + planes[:, 3] >= -reach[:, None]).all(axis=1)
            at = np.concatenate(([0], np.cumsum(seen)))[ends].tolist()
            for it, first, end in zip(groups, at[:-1], at[1:], strict=True):
                it.spans[name] = (self.count + first, end - first)
            self.rows.append(rows[seen])
            self.count += at[-1]

    def _release_reflection(self, *slots) -> None:
        for slot in slots or tuple(self._refl):
            tex, depth, fbo, _levels = self._refl.pop(slot, (None,) * 4)
            if tex is not None:
                fbo.release()
                depth.release()
                tex.release()

    def _forget(self) -> None:
        """A new pass: other code has changed the textures and the state since the last material was set."""
        self._bound = None               # (program, material, mirror) whose uniforms are set
        self._units = {}                 # the texture in each of a material's units
        self._face = None                # which side is being left out

    def _texture(self, unit: int, tex, default) -> None:
        tex = _gl(tex, default)
        if self._units.get(unit) is not tex:
            self._units[unit] = tex
            tex.use(unit)

    def _look(self, mat: Material) -> tuple:
        """What a material sets that no pass changes: the first four are for every program that looks at its picture."""
        return (("base_factor", mat.base_linear),
                ("mflags", _flags(mat)),
                ("uv_scale", (float(mat.uv_scale[0]), float(mat.uv_scale[1]))),
                ("uv_shift", (float(mat.uv_shift[0]), float(mat.uv_shift[1]))),
                ("emissive_factor", mat.emissive_linear),
                ("mparams", (float(mat.metallic), float(mat.roughness), float(mat.normal_scale), float(mat.occlusion_strength))),
                ("coat", (float(mat.coat), max(float(mat.coat_roughness), 0.045))),
                ("sheen", (*mat.sheen_linear, float(mat.sheen_roughness) if mat.sheen_strength > 0.0 else 0.0)),
                ("shimmer", (float(mat.shimmer), float(mat.film))),
                ("brushed", max(-0.95, min(0.95, float(mat.brushed)))),
                ("pulse", float(mat.pulse)),
                ("fog_amount", float(mat.fog)),
                ("rim", (*mat.rim_linear, float(mat.rim_power))),
                ("translucency", float(mat.translucency)),
                ("sunlit", float(mat.sunlit)),
                ("ground_light", float(mat.ground_light) if self.ground is not None else 0.0),
                ("soft", float(mat.soft) if mat.transparent else 0.0),
                ("plant", (float(mat.sway), float(mat.trodden))))

    def _material_uniforms(self, prog, mat: Material) -> None:
        mode = MODES[mat.alpha_mode]
        # the shadow and depth passes look at a material's picture only to cut holes in it: solid ones are all alike
        plain = prog is not self.main and mode != 1.0
        key = (id(prog), mode, mat.double_sided) if plain else (id(prog), id(mat), len(self._mirrors))
        if key == self._bound:              # items are sorted by material: neighbours share it
            return
        self._bound = key
        last = self._values.setdefault(id(prog), {})

        def put(name, value):
            # materials share most of their numbers, and a program keeps what it was given
            if last.get(name) != value:
                last[name] = value
                _set(prog, name, value)

        if plain:
            put("base_factor", mat.base_linear)
            put("mflags", _flags(mat))
            return
        looks = self._looks.get(id(mat))        # the same in every pass of this frame
        if looks is None:
            looks = self._looks[id(mat)] = self._look(mat)
        for name, value in looks if prog is self.main else looks[:4]:
            if last.get(name) != value:
                last[name] = value
                _set(prog, name, value)
        self._texture(0, mat.base_color_tex, self.white)
        if prog is self.main:
            self._texture(1, mat.metal_rough_tex, self.white)
            self._texture(2, mat.normal_tex, self.flat)
            self._texture(3, mat.occlusion_tex, self.white)
            self._texture(4, mat.emissive_tex, self.white)
            mirror = self._mirrors.get(mat.mirror) if mat.planar_reflection > 0.0 else None
            put("refl_strength", 0.0 if mirror is None else float(mat.planar_reflection))
            if mirror is not None:
                self._texture(10, mirror[0], self.black)
                put("refl_lod", float(mirror[1]))
            put("fur", (float(mat.fur), float(self._layers(mat)), float(mat.hairs), float(mat.combed)) if mat.fur > 0.0 else (0.0, 1.0, 0.0, 0.0))
            put("glass", (float(mat.refraction), float(mat.thickness), float(self._behind[2]))
                if mat.clear and self._behind else (0.0, 1.0, 0.0))
            cut = mat.cut
            put("facets", 0 if cut is None else len(cut.planes))
            if cut is not None:
                if last.get("facet") is not cut:
                    last["facet"] = cut
                    prog["facet"].write(np.concatenate([cut.planes, np.zeros((MAX_FACETS - len(cut.planes), 4), np.float32)]).tobytes())
                put("stone", (max(float(mat.refraction), 1.01), float(mat.fire), max(float(mat.thickness), 1e-3), float(mat.glow)))
                put("stone_work", self._stone_work())
                put("brilliance", float(mat.brilliance))

    def _draw_item(self, prog, it: _Item, textures: bool, view=0) -> None:
        ctx = self.ctx
        base, copies = it.span(view)
        if not copies:
            return
        face = "neither" if it.material.double_sided else self._cull
        if face != self._face:
            self._face = face
            if face == "neither":
                ctx.disable(ctx.CULL_FACE)
            else:
                ctx.enable(ctx.CULL_FACE)
                ctx.cull_face = face
        self._material_uniforms(prog, it.material)
        prog["base"].value = base
        if prog is self.main and it.material.fur > 0.0:
            copies *= self._layers(it.material)
        it.mesh.vao(prog).render(instances=copies)
        if prog is self.main and view == 0:
            self.stats["drawn"] += 1

    def _layers(self, mat: Material) -> int:
        """In how many layers a coat of fur is drawn: fewer at lower graphics quality, and in a mirror only its skin and tips."""
        if self._cull == "front":
            return 2
        q = self.quality
        return max(2, round(mat.layers * (1.0 if q.shadows >= 1.0 else 0.6 if q.ssao else 0.35)))

    def _stone_work(self) -> tuple[int, int]:
        """How many rays are followed into a cut stone for each pixel, and how often each may bounce."""
        q = self.quality
        if self._cull == "front":                            # in a mirror
            return 1, 3
        return (4, 6) if q.shadows >= 1.0 else (2, 5) if q.ssao else (1, 4)

    def _shadow_pass(self, cascades) -> None:
        ctx = self.ctx
        self.shadow_fbo.use()
        self.shadow_fbo.clear(depth=1.0)
        ctx.disable(ctx.CULL_FACE | ctx.BLEND)
        ctx.polygon_offset = (2.0, 4.0)
        self.instance_ssbo.bind_to_storage_buffer(2)
        self._forget()
        s = self.shadow_size
        casts = self._casters()
        for i, (vp, _, planes, _) in enumerate(cascades):
            ctx.viewport = ((i % 2) * s, (i // 2) * s, s, s)
            self.depth["light_vp"].write(m3.gl(vp))
            seen = self._visible_items(planes, mask=True)
            for it, cast, ok in zip(self.items, casts, seen, strict=True):
                if not (cast and ok):
                    continue
                base, copies = it.span(i + 1)
                if not copies:
                    continue
                self._material_uniforms(self.depth, it.material)
                self.depth["base"].value = base
                it.mesh.vao(self.depth).render(instances=copies)
                self.stats["shadow_drawn"] += 1
        ctx.polygon_offset = (0.0, 0.0)

    def _casters(self) -> list:
        return [m.casts_shadow and (not m.transparent or (m.alpha_mode == "blend" and m.alpha >= 0.5))
                for m in (it.material for it in self.items)]

    def _bind_lamps(self, prog) -> None:
        tex, texels, room = (self._no_lamps, 1, 1) if self._lamp_atlas is None else self._lamp_atlas[::2] + self._lamp_atlas[3:]
        tex.use(13)
        tex.use(14)
        self._plain.use(14)
        _set(prog, "lamp_atlas", (1 / 3, 1 / (2 * room), float(texels), _LAMP_TAN))

    def _lamp_pass(self) -> None:
        """What each lamp that casts shadows sees, all round it."""
        ctx = self.ctx
        s, n = int(self.lamp_shadow_size * self.quality.shadows), len(self._lamps)
        if self._lamp_atlas is None or self._lamp_atlas[2] != s or self._lamp_atlas[3] < n:
            self._release_lamps()
            tex = ctx.depth_texture((s * 3, s * 2 * n))
            tex.compare_func = "<="
            tex.filter = (ctx.LINEAR, ctx.LINEAR)
            tex.repeat_x = tex.repeat_y = False
            self._lamp_atlas = (tex, ctx.framebuffer(depth_attachment=tex), s, n)
        fbo = self._lamp_atlas[1]
        fbo.use()
        fbo.clear(depth=1.0)
        ctx.disable(ctx.CULL_FACE | ctx.BLEND)
        ctx.polygon_offset = (2.0, 4.0)
        self.instance_ssbo.bind_to_storage_buffer(2)
        self._forget()
        casts = np.array(self._casters(), bool)
        drawn, ready, base, last = 0, {}, self.depth["base"], None
        for k, lamp in enumerate(self._lamps):
            at = np.asarray(lamp.position, np.float32)
            near = casts & (np.linalg.norm(self._centers - at, axis=1) < self._radii + lamp.range) if len(casts) else casts
            if not near.any():
                continue
            lens = m3.perspective(2 * math.atan(_LAMP_TAN), 1.0, LAMP_NEAR, float(lamp.range))
            for f, (forward, up) in enumerate(LAMP_VIEWS):
                vp = lens @ m3.look_at(at, at + np.asarray(forward, np.float32), up)
                seen = near & self._visible_items(m3.frustum_planes(vp), mask=True)
                if not seen.any():
                    continue
                ctx.viewport = ((f % 3) * s, (k * 2 + f // 3) * s, s, s)
                self.depth["light_vp"].write(m3.gl(vp))
                for i in np.nonzero(seen)[0].tolist():
                    it = ready.get(i)                       # (most things are seen from several of a lamp's six sides)
                    if it is None:
                        it = self.items[i]
                        it = ready[i] = it.base, it.count, it.mesh.vao(self.depth), it.material
                    if it[3] is not last:
                        last = it[3]
                        self._material_uniforms(self.depth, last)
                    base.value = it[0]
                    it[2].render(instances=it[1])
                    drawn += 1
        self.stats["lamp_drawn"] = drawn
        ctx.polygon_offset = (0.0, 0.0)

    def _release_lamps(self) -> None:
        if self._lamp_atlas is not None:
            tex, fbo = self._lamp_atlas[:2]
            fbo.release()
            tex.release()
            self._lamp_atlas = None

    def _dust_pass(self, fbo) -> None:
        """The lamps' light in the air, worked out at half size and added over the finished scene."""
        ctx = self.ctx
        half = (max(1, self.size[0] // 2), max(1, self.size[1] // 2))
        if self._dust_targets is None:
            pair = [ctx.texture(half, 4, dtype="f2") for _ in range(2)]
            for t in pair:
                t.repeat_x = t.repeat_y = False
            self._dust_targets = (*(ctx.framebuffer(color_attachments=[t]) for t in pair), *pair)
        raw_fbo, soft_fbo, raw, soft = self._dust_targets
        prog = self.dust_prog
        self.frame_ubo.bind_to_uniform_block(0)
        self.light_ubo.bind_to_uniform_block(1)
        raw_fbo.use()
        ctx.viewport = (0, 0, *half)
        self.pre_depth.use(0)
        self._bind_lamps(prog)
        _set(prog, "depth_tex", 0)
        _set(prog, "dust", float(self.dust))
        _set(prog, "beams", float(self.beams))
        self._bind_stain(prog)
        self.shadow_tex.use(7)
        self._quad[prog].render(vertices=3)
        self._plain.clear(14)
        bp = self.dust_blur
        _set(bp, "src", 0)
        _set(bp, "depth_tex", 1)
        _set(bp, "texel", (1.0 / half[0], 1.0 / half[1]))
        _set(bp, "near_far", (float(self.camera.near), float(self.camera.far)))
        self.pre_depth.use(1)
        soft_fbo.use()
        raw.use(0)
        _set(bp, "spread", 1.0)
        self._quad[bp].render(vertices=3)
        fbo.use()
        ctx.viewport = (0, 0, *self.size)
        soft.use(0)
        _set(bp, "spread", 0.5)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE
        self._quad[bp].render(vertices=3)
        ctx.disable(ctx.BLEND)
        ctx.blend_func = ctx.SRC_ALPHA, ctx.ONE_MINUS_SRC_ALPHA

    def _prepass(self, opaque) -> None:
        """The depth and the facing of every solid surface in the picture."""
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

    def _ssao_pass(self) -> None:
        ctx = self.ctx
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
        self.frame_ubo.write(self._pack_frame(view, proj, view_proj, cascades, self.camera.position, self._ao,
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
            slots = {id(lt): k + 1 for k, lt in enumerate(self._lamps)}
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
                    ld[o + 8:o + 11] = (lt.haze, lt.seen, lt.above)
                    ld[o + 12:o + 16] = (0.0, lt.soft * lt.soft, slots.get(id(lt), 0), lt.size)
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
        self._release_lamps()
        for v in self._quad.values():
            v.release()
        for obj in (self.main, self.prepass, self.depth, self.ssao_prog, self.blur_prog, self.sky_prog,
                    self.frame_ubo, self.frame_ubo_refl, self.light_ubo, self.instance_ssbo, self.white, self.flat, self.black,
                    self.shadow_fbo, self.shadow_tex, self.dust_prog, self.dust_blur, self._no_lamps, self._plain):
            obj.release()


_LAMP_TAN = 1.0 / (1.0 - 2.0 * LAMP_GUARD)         # half of each view's angle, as a tangent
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


def _flags(mat: Material) -> tuple:
    return (float(mat.alpha_cutoff), MODES[mat.alpha_mode], 1.0 if mat.double_sided else 0.0,
            1.0 if mat.single_layer and mat.alpha_mode == "blend" else 0.0)


def _set(prog, name, value) -> None:
    """Set a uniform if the compiler kept it."""
    try:
        u = prog[name]
    except KeyError:
        return
    u.value = value
