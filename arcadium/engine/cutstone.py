"""Cut stones that are seen through properly: light goes in at one facet, bounces about inside and leaves by another.

A cut is a convex body, given by the flat faces that bound it (``cut``). The same faces make its mesh and are handed to the
shader, which follows a ray through each pixel from face to face: thrown back where it meets one too flatly (that is what makes
a stone glitter), let out where it does not, split into colours on the way. What it sees outside is the scene's own surroundings,
its sun and up to eight lamps, and the ground the stone lies on.

    stones = Gems(ctx, [cut(...), cut(...)])
    stones.put(0, matrices, colours)                     # every frame, after the renderer's begin()
    renderer.draw_solid(stones)

``colours`` are linear, for light that has gone once across a stone one unit wide; the fourth number is light of the stone's own.
"""

from __future__ import annotations

import math

import numpy as np

from .mesh import Mesh, MeshData, flat_normals
from .renderer3d import COMMON, FRAME_BLOCK, VERSION

F32 = np.float32
MOST = 72                                                # faces a cut can have
LAMPS = 8


def facets(outline, angles, reach: float, z: float, tilt: float) -> np.ndarray:
    """A ring of faces round a stone: one for each of ``angles`` (radians), leaning ``tilt`` degrees from lying flat (above 90 it
    faces down), and passing through the point ``reach`` of the way out to the outline at height ``z``. Rows of (normal, distance)."""
    o = np.asarray(outline, np.float64).reshape(-1, 2)
    t = math.radians(tilt)
    out = []
    for a in angles:
        way = np.array((math.cos(a), math.sin(a)))
        far = float((o @ way).max()) * reach
        out.append((way[0] * math.sin(t), way[1] * math.sin(t), math.cos(t), far * math.sin(t) + z * math.cos(t)))
    return np.array(out)


def cut(planes) -> tuple[np.ndarray, MeshData]:
    """The body that lies behind every one of ``planes`` (N x 4: outward normal, distance): the faces it really has, and its mesh."""
    p = np.asarray(planes, np.float64).reshape(-1, 4)
    faces, used = [], []
    for i, (nx, ny, nz, d) in enumerate(p):
        n = np.array((nx, ny, nz))
        side = np.cross(n, (0.0, 0.0, 1.0) if abs(nz) < 0.9 else (1.0, 0.0, 0.0))
        side /= np.linalg.norm(side)
        up = np.cross(n, side)
        poly = [n * d + 9 * (a * side + b * up) for a, b in ((-1, -1), (1, -1), (1, 1), (-1, 1))]      # a big square, cut down by all the others
        for j, q in enumerate(p):
            if j == i or not poly:
                continue
            gap = [float(v @ q[:3]) - q[3] for v in poly]
            kept = []
            for k, v in enumerate(poly):
                w, a, b = poly[(k + 1) % len(poly)], gap[k], gap[(k + 1) % len(poly)]
                if a <= 1e-9:
                    kept.append(v)
                if (a < -1e-9 and b > 1e-9) or (a > 1e-9 and b < -1e-9):
                    kept.append(v + (w - v) * (a / (a - b)))
            poly = kept
        if len(poly) >= 3:
            c = np.mean(poly, axis=0)
            area = sum(float(np.linalg.norm(np.cross(a - c, b - c))) for a, b in zip(poly, poly[1:] + poly[:1], strict=True))
            if area > 1e-5:
                used.append(i)
                faces.append(poly)
    if len(used) > MOST:
        raise ValueError(f"a cut can have {MOST} faces, not {len(used)}")
    pos, idx = [], []
    for poly in faces:
        base = len(pos)
        pos += poly
        idx += [(base, base + k, base + k + 1) for k in range(1, len(poly) - 1)]
    pos, idx = np.array(pos), np.array(idx).reshape(-1)
    normals = np.concatenate([np.tile(p[i, :3], (len(poly), 1)) for i, poly in zip(used, faces, strict=True)])
    if (flat_normals(pos, idx)[0] * normals[0]).sum() < 0:
        idx = idx.reshape(-1, 3)[:, ::-1].reshape(-1)
    return p[used], MeshData(pos, normals, pos[:, :2], idx)


VS = VERSION + FRAME_BLOCK + """
struct Stone { mat4 model; vec4 color; };
layout (std430, binding = 3) readonly buffer Stones { Stone stones[]; };
uniform int first;
in vec3 in_position;
in vec3 in_normal;
out vec3 v_local;
out vec3 v_world;
flat out vec3 v_normal;
flat out int v_stone;
flat out mat3 v_back;             // from the world into the stone
void main() {
    v_stone = first + gl_InstanceID;
    vec4 w = stones[v_stone].model * vec4(in_position, 1.0);
    v_back = inverse(mat3(stones[v_stone].model));
    v_local = in_position;
    v_normal = in_normal;
    v_world = w.xyz;
    gl_Position = view_proj * w;
}
"""

FS = VERSION + FRAME_BLOCK + COMMON + """
struct Stone { mat4 model; vec4 color; };
layout (std430, binding = 3) readonly buffer Stones { Stone stones[]; };
uniform vec4 faces[""" + str(MOST) + """];
uniform int face_count;
uniform float bend;              // index of refraction
uniform float fire;              // how far apart red and blue leave
uniform int rays;                // for each pixel
uniform int bounces;
uniform sampler2D around;        // the surroundings, all the way round
uniform vec4 lamp_at[""" + str(LAMPS) + """];        // where a lamp is, and how sharp its image
uniform vec3 lamp_light[""" + str(LAMPS) + """];
uniform int lamp_count;
uniform vec3 ground_up;          // what the stones lie on: which way it faces, and what it looks like from inside one
uniform vec3 ground_light;
in vec3 v_local;
in vec3 v_world;
flat in vec3 v_normal;
flat in int v_stone;
flat in mat3 v_back;
out vec4 out_color;

vec3 outside(vec3 d) {
    float under = smoothstep(0.10, -0.12, dot(d, ground_up));
    if (under >= 1.0) return ground_light;
    vec3 c = textureLod(around, env_uv(d), 1.5).rgb * sun_color.w;
    c += sun_color.rgb * (6.0 * pow(max(dot(d, sun_dir.xyz), 0.0), 220.0) + 0.35 * pow(max(dot(d, sun_dir.xyz), 0.0), 9.0));
    for (int i = 0; i < lamp_count; i++) {
        float k = max(dot(d, normalize(lamp_at[i].xyz - v_world)), 0.0);
        c += lamp_light[i] * pow(k, lamp_at[i].w);
    }
    return mix(c, ground_light, under);
}

float thrown_back(float c, float n1, float n2) {                 // Fresnel, for light of every direction
    float s = n1 / n2 * sqrt(max(0.0, 1.0 - c * c));
    if (s >= 1.0) return 1.0;
    float t = sqrt(1.0 - s * s);
    float a = (n1 * c - n2 * t) / (n1 * c + n2 * t), b = (n1 * t - n2 * c) / (n1 * t + n2 * c);
    return 0.5 * (a * a + b * b);
}

void main() {
    mat3 turn = mat3(stones[v_stone].model);
    vec4 stone = stones[v_stone].color;
    vec3 eye = v_back * (camera.xyz - stones[v_stone].model[3].xyz);
    vec3 n = normalize(v_normal);
    vec3 px = dFdx(v_local), py = dFdy(v_local);
    vec3 sum = vec3(0.0);
    for (int s = 0; s < rays; s++) {
        vec2 o = rays == 1 ? vec2(0.0) : vec2((float(s) + 0.5) / float(rays), fract(float(s) * 0.618 + 0.31)) - 0.5;
        vec3 p = v_local + px * o.x + py * o.y;
        vec3 d = normalize(p - eye);
        float f = thrown_back(max(-dot(d, n), 0.0), 1.0, bend);
        vec3 light = f * outside(normalize(turn * reflect(d, n)));
        vec3 left = vec3(1.0 - f);
        d = refract(d, n, 1.0 / bend);
        for (int b = 0; b < bounces; b++) {
            float way = 1e9;
            vec3 m = n;
            for (int i = 0; i < face_count; i++) {
                float k = dot(faces[i].xyz, d);
                if (k > 1e-5) {
                    float t = (faces[i].w - dot(faces[i].xyz, p)) / k;
                    if (t < way) { way = t; m = faces[i].xyz; }
                }
            }
            way = max(way, 0.0);
            p += d * way;
            left *= pow(stone.rgb, vec3(way * 0.5));
            light += left * stone.rgb * stone.a * way * 0.5;          // a light of its own, if it has one
            float g = thrown_back(dot(d, m), bend, 1.0);
            vec3 leaves = left * (1.0 - g);
            if (max(leaves.r, max(leaves.g, leaves.b)) > 0.004) {
                vec3 o1 = refract(d, -m, bend);
                vec3 r = refract(d, -m, bend - fire), v = refract(d, -m, bend + fire);
                if (dot(v, v) < 0.5) v = o1;
                vec3 c = vec3(outside(normalize(turn * r)).r, outside(normalize(turn * o1)).g, outside(normalize(turn * v)).b);
                light += leaves * c;
            }
            left *= g;
            if (max(left.r, max(left.g, left.b)) < 0.012) break;     // nothing more to see
            d = reflect(d, m);
            p -= m * 1e-4;
        }
        light += left * stone.rgb * 0.10;                             // what is still inside comes out somewhere
        sum += min(light, vec3(24.0));
    }
    out_color = vec4(apply_fog(sum / float(rays), v_world, 1e9), 1.0);
}
"""


class Gems:
    """See the module. ``bend`` is how strongly the stones bend light (1.5 glass, 1.77 ruby, 2.4 diamond) and ``fire`` how far they
    split it into colours."""

    def __init__(self, ctx, cuts, bend=1.9, fire=0.045):
        self.ctx = ctx
        self.bend, self.fire = ([float(v)] * len(cuts) if np.ndim(v) == 0 else list(map(float, v)) for v in (bend, fire))
        self.cuts = [(np.asarray(planes, F32), Mesh(ctx, data)) for planes, data in cuts]
        self.rays, self.bounces = 2, 4
        self.lamps: list = []                            # (place, linear light, how sharp)
        self.ground = ((0.0, 1.0, 0.0), (0.02, 0.02, 0.02))
        self.prog = self._rows = None                    # (made by ``upload``: stones can be cut on another thread)
        self._queue: list = []

    @property
    def uploaded(self) -> bool:
        return self.prog is not None

    def upload(self) -> None:
        if self.prog is None:
            self.prog = self.ctx.program(vertex_shader=VS, fragment_shader=FS)
            self._rows = self.ctx.buffer(reserve=80 * 256, dynamic=True)
            for _planes, body in self.cuts:
                body.upload()

    def begin(self) -> None:
        self._queue = []

    def put(self, which: int, matrices, colours) -> None:
        m = np.asarray(matrices, F32).reshape(-1, 4, 4)
        if len(m):
            rows = np.empty((len(m), 20), F32)
            rows[:, :16] = m.transpose(0, 2, 1).reshape(-1, 16)
            rows[:, 16:] = colours
            self._queue.append((which, rows))

    def paint(self, renderer, mirrored: bool = False) -> None:
        """Called by the renderer with its frame's view bound."""
        if not self._queue:
            return
        self.upload()
        rows = np.concatenate([r for _w, r in self._queue])
        if rows.nbytes > self._rows.size:
            self._rows.orphan(rows.nbytes * 2)
        self._rows.write(rows.tobytes())
        self._rows.bind_to_storage_buffer(3)
        p = self.prog
        renderer.env.background.use(0)
        lamps = self.lamps[:LAMPS]
        rest = LAMPS - len(lamps)
        values = {"around": 0, "rays": 1 if mirrored else max(1, int(self.rays)), "bounces": 3 if mirrored else self.bounces, "lamp_count": len(lamps),
                  "lamp_at": [(*map(float, at), float(k)) for at, _c, k in lamps] + [(0.0, 0.0, 0.0, 1.0)] * rest,
                  "lamp_light": [tuple(map(float, c)) for _a, c, _k in lamps] + [(0.0, 0.0, 0.0)] * rest,
                  "ground_up": tuple(map(float, self.ground[0])), "ground_light": tuple(map(float, self.ground[1]))}
        for name, value in values.items():
            p[name].value = value
        first = 0
        for which, r in self._queue:
            planes, body = self.cuts[which]
            p["faces"].write(np.concatenate([planes, np.zeros((MOST - len(planes), 4), F32)]).astype(F32).tobytes())
            p["face_count"].value = len(planes)
            p["first"].value = first
            p["bend"].value, p["fire"].value = self.bend[which], self.fire[which]
            body.vao(p).render(instances=len(r))
            first += len(r)

    def release(self) -> None:
        for _planes, body in self.cuts:
            body.release()
        if self.prog is not None:
            self._rows.release()
            self.prog.release()
