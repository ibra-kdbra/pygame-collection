"""GPU drawing for ``three.Renderer`` (used by the GPU presenter).

When GPU effects are on, a ``three.Renderer`` records what a game queues
(meshes, lines, shadows, sprites) instead of drawing polygons itself. At
``flush`` the presenter takes that record for the frame:

* everything already drawn on the frame (the sky) becomes the **under** layer;
* the frame is cleared to (almost) transparent, and everything drawn afterwards
  (the HUD, and the renderer's 2D sprite callbacks) becomes the **over** layer;
* the meshes are drawn on the GPU between the two, with a depth buffer and
  4x multisampling.

It matches the software renderer's look: flat shading with the same
hemisphere-ambient and directional light, linear fog, back-face culling, and
the same projection. The painter's rules the games rely on are kept: each
layer is drawn over the previous one (the depth buffer is cleared between
layers), and ``depth_bias`` becomes a small depth offset so coplanar decals
draw over the face they sit on.
"""

from __future__ import annotations

import math
import struct
from array import array

from . import three

MSAA = 4
EVICT_FRAMES = 240          # free GPU buffers for meshes unused this long

COMMON_BLOCK = """
layout (std140) uniform Common {
    vec4 view0;        // rows of the camera's view matrix
    vec4 view1;
    vec4 view2;
    vec4 cam;          // camera position
    vec4 proj;         // 2f/W, 2f/H, 2cx/W - 1, 1 - 2cy/H
    vec4 clip;         // near, far, depth scale, depth offset
    vec4 light;        // xyz towards the light, w ambient
    vec4 shade;        // x diffuse, y fog on, z fog start, w fog end
    vec4 fog_color;
};
"""

MESH_VS = COMMON_BLOCK + """
layout (location = 0) in vec3 in_pos;
layout (location = 1) in vec3 in_normal;
layout (location = 2) in vec3 in_color;
layout (location = 3) in float in_emissive;
layout (location = 4) in vec3 i_r0;
layout (location = 5) in vec3 i_r1;
layout (location = 6) in vec3 i_r2;
layout (location = 7) in vec3 i_scale;
layout (location = 8) in vec3 i_iscale;
layout (location = 9) in vec3 i_pos;
layout (location = 10) in vec3 i_tint;
layout (location = 11) in vec4 i_color;      // rgb, w = replaces the face colours
layout (location = 12) in vec4 i_misc;       // x emissive, y cull, z depth bias (world units)
layout (location = 13) in vec4 i_outline;    // rgb, w = draw outline

out vec3 v_color;
out float v_depth;
out float v_back;
out float v_cull;

void main() {
    vec3 p = in_pos * i_scale;
    vec3 w = vec3(dot(i_r0, p), dot(i_r1, p), dot(i_r2, p)) + i_pos;
    vec3 rel = w - cam.xyz;
    vec3 v = vec3(dot(view0.xyz, rel), dot(view1.xyz, rel), dot(view2.xyz, rel));
    vec3 ns = in_normal * i_iscale;
    vec3 nw = normalize(vec3(dot(i_r0, ns), dot(i_r1, ns), dot(i_r2, ns)) + vec3(0.0, 1e-6, 0.0));
    vec3 nv = vec3(dot(view0.xyz, nw), dot(view1.xyz, nw), dot(view2.xyz, nw));
    v_back = dot(nv, v);
    v_cull = i_misc.y;
    vec3 base = (i_color.w > 0.5 ? i_color.rgb : in_color) * i_tint;
    if (max(in_emissive, i_misc.x) < 0.5) {
        float k = light.w * (0.82 + 0.18 * nw.y) + shade.x * max(dot(nw, light.xyz), 0.0);
        base *= k;
    }
    v_color = base;
    v_depth = v.z;
    float z = v.z + i_misc.z;
    gl_Position = vec4(proj.x * v.x + proj.z * v.z, proj.y * v.y + proj.w * v.z, clip.z * z + clip.w, v.z);
}
"""

MESH_FS = COMMON_BLOCK + """
in vec3 v_color;
in float v_depth;
in float v_back;
in float v_cull;
layout (location = 0) out vec4 out_color;

void main() {
    if (v_cull > 0.5 && v_back >= 0.0) discard;
    vec3 c = min(v_color, vec3(1.0));
    if (shade.y > 0.5) {
        float t = clamp((v_depth - shade.z) / max(shade.w - shade.z, 0.001), 0.0, 1.0);
        c = mix(c, fog_color.rgb, t);
    }
    out_color = vec4(c, 1.0);
}
"""

OUTLINE_VS = COMMON_BLOCK + """
layout (location = 0) in vec3 in_pos;
layout (location = 4) in vec3 i_r0;
layout (location = 5) in vec3 i_r1;
layout (location = 6) in vec3 i_r2;
layout (location = 7) in vec3 i_scale;
layout (location = 9) in vec3 i_pos;
layout (location = 12) in vec4 i_misc;
layout (location = 13) in vec4 i_outline;
out vec3 v_color;

void main() {
    if (i_outline.w < 0.5) {
        gl_Position = vec4(2.0, 2.0, 2.0, 1.0);     // no outline: outside the screen
        v_color = vec3(0.0);
        return;
    }
    vec3 p = in_pos * i_scale;
    vec3 w = vec3(dot(i_r0, p), dot(i_r1, p), dot(i_r2, p)) + i_pos;
    vec3 rel = w - cam.xyz;
    vec3 v = vec3(dot(view0.xyz, rel), dot(view1.xyz, rel), dot(view2.xyz, rel));
    float z = v.z + i_misc.z - 0.02;                // just in front of the faces it outlines
    v_color = i_outline.rgb;
    gl_Position = vec4(proj.x * v.x + proj.z * v.z, proj.y * v.y + proj.w * v.z, clip.z * z + clip.w, v.z);
}
"""

FLAT_FS = """
in vec3 v_color;
layout (location = 0) out vec4 out_color;
void main() {
    out_color = vec4(v_color, 1.0);
}
"""

# Screen-space triangles with their own colour and depth: thick lines and blob shadows.
POLY_VS = """
layout (location = 0) in vec4 in_clip;
layout (location = 1) in vec4 in_color;
out vec4 v_color;
void main() {
    v_color = in_color;
    gl_Position = in_clip;
}
"""

POLY_FS = """
in vec4 v_color;
layout (location = 0) out vec4 out_color;
void main() {
    out_color = v_color;
}
"""

FULLSCREEN_VS = """
out vec2 v_uv;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

UNDER_FS = """
uniform sampler2D Under;
in vec2 v_uv;
layout (location = 0) out vec4 out_color;
void main() {
    out_color = vec4(texture(Under, vec2(v_uv.x, 1.0 - v_uv.y)).SWIZZLE, 1.0);
}
"""

# The over layer is cleared to alpha 1/255 before the HUD is drawn on it. pygame then blends
# everything into premultiplied colour (the cleared colour is black), and additive light (glows)
# adds colour while alpha stays 1/255. So a premultiplied "over" covers both.
OVER_FS = """
uniform sampler2D Over;
in vec2 v_uv;
layout (location = 0) out vec4 out_color;
void main() {
    vec4 t = texture(Over, vec2(v_uv.x, 1.0 - v_uv.y));
    out_color = vec4(t.SWIZZLE, t.a);           // blended with one, one_minus_src_alpha
}
"""

INSTANCE_LAYOUT = "3f 3f 3f 3f 3f 3f 3f 4f 4f 4f /i"
INSTANCE_FLOATS = 33
VERTEX_LAYOUT = "3f 3f 3f 1f"
POLY_LAYOUT = "4f 4f"


def _mesh_arrays(mesh):
    """Flat-shaded triangles (one normal and colour per face) and the outline edges."""
    tri = array("f")
    edges = array("f")
    seen = set()
    verts = mesh.verts
    for face, n, c, e in zip(mesh.faces, mesh.normals, mesh.colors, mesh.emissive, strict=True):
        col = (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0)
        em = 1.0 if e else 0.0
        a = verts[face[0]]
        for i in range(1, len(face) - 1):
            for v in (a, verts[face[i]], verts[face[i + 1]]):
                tri.extend((v[0], v[1], v[2], n[0], n[1], n[2], col[0], col[1], col[2], em))
        for i in range(len(face)):
            j, k = face[i], face[(i + 1) % len(face)]
            key = (j, k) if j < k else (k, j)
            if key not in seen:
                seen.add(key)
                edges.extend(verts[j])
                edges.extend(verts[k])
    return tri, edges


class _MeshGPU:
    __slots__ = ("mesh", "vbo", "ebo", "ibo", "capacity", "fill", "outline", "count", "edge_count", "used")


class Scene3D:
    """GPU resources and per-frame drawing for one presenter."""

    def __init__(self, ctx, size, header: str, swizzle: str):
        import zengl

        self.zengl = zengl
        self.ctx = ctx
        self.size = size
        self.header = header
        self.color = ctx.image(size, "rgba8unorm", samples=MSAA)
        self.depth = ctx.image(size, "depth24plus", samples=MSAA)
        self.resolved = ctx.image(size, "rgba8unorm")
        self.under = ctx.image(size, "rgba8unorm")
        self.color.clear_value = (0.0, 0.0, 0.0, 1.0)
        self.depth.clear_value = 1.0
        self.ubo = ctx.buffer(size=9 * 16, uniform=True)
        self.frame_no = 0
        self.meshes: dict[int, _MeshGPU] = {}
        self.pending = None
        self.poly_capacity = 4096
        self.poly_vbo = ctx.buffer(size=self.poly_capacity * 32)
        self._init_polys()

        def sampler(image):
            return [{"type": "sampler", "binding": 0, "image": image, "min_filter": "nearest", "mag_filter": "nearest",
                     "wrap_x": "clamp_to_edge", "wrap_y": "clamp_to_edge"}]

        self.under_pass = ctx.pipeline(
            vertex_shader=header + FULLSCREEN_VS, fragment_shader=header + UNDER_FS.replace("SWIZZLE", swizzle),
            layout=[{"name": "Under", "binding": 0}], resources=sampler(self.under),
            framebuffer=[self.color], topology="triangles", vertex_count=3,
        )
        self._over_image = None
        self.over_pass = None
        self.swizzle = swizzle

    def bind_over(self, image) -> None:
        """The texture holding the over layer (the presenter's uploaded frame)."""
        if self._over_image is image:
            return
        self._over_image = image
        self.over_pass = self.ctx.pipeline(
            vertex_shader=self.header + FULLSCREEN_VS,
            fragment_shader=self.header + OVER_FS.replace("SWIZZLE", self.swizzle),
            layout=[{"name": "Over", "binding": 0}],
            resources=[{"type": "sampler", "binding": 0, "image": image, "min_filter": "nearest",
                        "mag_filter": "nearest", "wrap_x": "clamp_to_edge", "wrap_y": "clamp_to_edge"}],
            framebuffer=[self.color], topology="triangles", vertex_count=3,
            blend={"enable": True, "src_color": "one", "dst_color": "one_minus_src_alpha",
                   "src_alpha": "one", "dst_alpha": "one_minus_src_alpha"},
        )

    # ------------------------------------------------------------------ meshes
    def _gpu_mesh(self, mesh) -> _MeshGPU:
        g = self.meshes.get(id(mesh))
        if g is not None and g.mesh is mesh:
            g.used = self.frame_no
            return g
        if g is not None:
            self._release(g)
        ctx = self.ctx
        tri, edges = _mesh_arrays(mesh)
        g = _MeshGPU()
        g.mesh = mesh
        g.used = self.frame_no
        g.count = len(tri) // 10
        g.edge_count = len(edges) // 3
        g.vbo = ctx.buffer(tri.tobytes() or bytes(40))
        g.ebo = ctx.buffer(edges.tobytes() or bytes(24))
        g.capacity = 16
        g.ibo = ctx.buffer(size=g.capacity * INSTANCE_FLOATS * 4)
        self._build_pipelines(g)
        self.meshes[id(mesh)] = g
        return g

    def _build_pipelines(self, g: _MeshGPU) -> None:
        zengl = self.zengl
        ctx = self.ctx
        common = {"layout": [{"name": "Common", "binding": 0}],
                  "resources": [{"type": "uniform_buffer", "binding": 0, "buffer": self.ubo}],
                  "framebuffer": [self.color, self.depth], "depth": {"func": "lequal", "write": True}}
        # -1 skips attributes a shader does not read (zengl rejects bindings the program lacks)
        fill_inst = zengl.bind(g.ibo, INSTANCE_LAYOUT, 4, 5, 6, 7, 8, 9, 10, 11, 12, -1)
        line_inst = zengl.bind(g.ibo, INSTANCE_LAYOUT, 4, 5, 6, 7, -1, 9, -1, -1, 12, 13)
        g.fill = ctx.pipeline(
            vertex_shader=self.header + MESH_VS, fragment_shader=self.header + MESH_FS,
            vertex_buffers=[*zengl.bind(g.vbo, VERTEX_LAYOUT, 0, 1, 2, 3), *fill_inst],
            topology="triangles", vertex_count=g.count, **common,
        )
        g.outline = ctx.pipeline(
            vertex_shader=self.header + OUTLINE_VS, fragment_shader=self.header + FLAT_FS,
            vertex_buffers=[*zengl.bind(g.ebo, "3f", 0), *line_inst],
            topology="lines", vertex_count=g.edge_count, **common,
        )

    def _grow(self, g: _MeshGPU, need: int) -> None:
        if need <= g.capacity:
            return
        self.ctx.release(g.fill)
        self.ctx.release(g.outline)
        self.ctx.release(g.ibo)
        while g.capacity < need:
            g.capacity *= 2
        g.ibo = self.ctx.buffer(size=g.capacity * INSTANCE_FLOATS * 4)
        self._build_pipelines(g)

    def _release(self, g: _MeshGPU) -> None:
        for obj in (g.fill, g.outline, g.vbo, g.ebo, g.ibo):
            self.ctx.release(obj)

    # ------------------------------------------------------------------ frame
    def prepare(self, r, records, offset) -> list:
        """Turn a renderer's records into GPU work for this frame. Returns the sprites to draw in 2D."""
        ox, oy = offset
        w, h = self.size
        cx, cy = r.center[0] + ox, r.center[1] + oy
        f = r._focal
        near, far = r.near, r.far
        fog = r.fog
        lx, ly, lz = r.light
        view = r._view
        cam = r.camera.pos
        a = (far + near) / (far - near)
        b = -2.0 * far * near / (far - near)
        self.common = struct.pack(
            "36f",
            view[0], view[1], view[2], 0.0, view[3], view[4], view[5], 0.0, view[6], view[7], view[8], 0.0,
            cam[0], cam[1], cam[2], 0.0,
            2.0 * f / w, 2.0 * f / h, 2.0 * cx / w - 1.0, 1.0 - 2.0 * cy / h,
            near, far, a, b,
            lx, ly, lz, r.ambient,
            r.diffuse, 1.0 if fog else 0.0, fog[1] if fog else 0.0, fog[2] if fog else 1.0,
            *( (fog[0][0] / 255.0, fog[0][1] / 255.0, fog[0][2] / 255.0) if fog else (0.0, 0.0, 0.0)), 1.0,
        )
        self._proj = (cx, cy, f, near, far, a, b)
        layers: dict = {}
        shadows = []
        sprites = []
        faces = 0
        for rec in records:
            kind = rec[0]
            if kind == "add":
                _, mesh, pos, rot, size, color, emissive, outline, layer, cull, depth_bias, tint, _solid = rec
                groups = layers.setdefault(layer, [{}, []])[0]
                g = self._gpu_mesh(mesh)
                data = groups.get(id(mesh))
                if data is None:
                    data = groups[id(mesh)] = [g, array("f"), 0]
                m = three._model_matrix(rot)
                sx, sy, sz = three._scale3(size)
                tr = tint or (255, 255, 255)
                data[1].extend((
                    m[0], m[1], m[2], m[3], m[4], m[5], m[6], m[7], m[8],
                    sx, sy, sz,
                    1.0 / sx if sx else 0.0, 1.0 / sy if sy else 0.0, 1.0 / sz if sz else 0.0,
                    pos[0], pos[1], pos[2],
                    tr[0] / 255.0, tr[1] / 255.0, tr[2] / 255.0,
                    *((color[0] / 255.0, color[1] / 255.0, color[2] / 255.0, 1.0) if color else (0.0, 0.0, 0.0, 0.0)),
                    1.0 if emissive else 0.0, 1.0 if cull else 0.0, max(-2.0, min(2.0, depth_bias)) * 0.05, 0.0,
                    *((outline[0] / 255.0, outline[1] / 255.0, outline[2] / 255.0, 1.0) if outline
                      else (0.0, 0.0, 0.0, 0.0)),
                ))
                data[2] += 1
                faces += len(mesh.faces)
            elif kind == "line":
                _, pa, pb, color, width, layer, use_fog = rec
                quad = self._line_quad(r, pa, pb, color, width, use_fog, ox, oy)
                if quad:
                    layers.setdefault(layer, [{}, []])[1].extend(quad)
            elif kind == "shadow":
                _, pos, radius, alpha, segments, color = rec
                pts = []
                for i in range(segments):
                    ang = i * math.tau / segments
                    p = r.project((pos[0] + math.cos(ang) * radius, pos[1], pos[2] + math.sin(ang) * radius))
                    if p is None:
                        pts = None
                        break
                    pts.append((p[0] + ox, p[1] + oy))
                if pts:
                    shadows.extend(self._fan(pts, (*color, alpha)))
            elif kind == "sprite":
                _, pos, fn, layer, depth_bias = rec
                p = r.project(pos)
                if p is None or p[2] > far:
                    continue
                x, y, z = p
                sprites.append((layer, -(z + depth_bias), x + ox, y + oy, f / z, z + depth_bias, fn))
        sprites.sort(key=lambda s: (s[0], s[1]))
        self.pending = (layers, shadows)
        r.faces_drawn = faces
        return sprites

    def _ndc(self, x, y, depth):
        w, h = self.size
        _cx, _cy, _f, _near, _far, a, b = self._proj
        return (2.0 * x / w - 1.0, 1.0 - 2.0 * y / h, (a * depth + b) / depth, 1.0)

    def _line_quad(self, r, pa, pb, color, width, use_fog, ox, oy):
        va, vb = r.to_view(pa), r.to_view(pb)
        near = r.near
        if va[2] < near and vb[2] < near:
            return None
        if va[2] < near or vb[2] < near:
            t = (near - va[2]) / (vb[2] - va[2])
            cut = three.lerp3(va, vb, t)
            if va[2] < near:
                va = cut
            else:
                vb = cut
        depth = (va[2] + vb[2]) / 2
        if depth > r.far:
            return None
        f = r._focal
        cx, cy = r.center[0] + ox, r.center[1] + oy
        ax, ay = cx + va[0] * f / va[2], cy - va[1] * f / va[2]
        bx, by = cx + vb[0] * f / vb[2], cy - vb[1] * f / vb[2]
        dx, dy = bx - ax, by - ay
        ln = math.hypot(dx, dy)
        if ln < 1e-6:
            return None
        hw = max(1.0, float(width)) / 2.0
        nx, ny = -dy / ln * hw, dx / ln * hw
        col = r.fog_color(color, depth) if use_fog else color
        rgba = (col[0] / 255.0, col[1] / 255.0, col[2] / 255.0, 1.0)
        corners = [self._ndc(ax + nx, ay + ny, va[2]), self._ndc(ax - nx, ay - ny, va[2]),
                   self._ndc(bx - nx, by - ny, vb[2]), self._ndc(bx + nx, by + ny, vb[2])]
        out = []
        for i in (0, 1, 2, 0, 2, 3):
            out.extend(corners[i])
            out.extend(rgba)
        return out

    def _fan(self, pts, rgba):
        col = (rgba[0] / 255.0, rgba[1] / 255.0, rgba[2] / 255.0, rgba[3] / 255.0)
        w, h = self.size
        ndc = [(2.0 * x / w - 1.0, 1.0 - 2.0 * y / h, 0.0, 1.0) for x, y in pts]
        out = []
        for i in range(1, len(ndc) - 1):
            for p in (ndc[0], ndc[i], ndc[i + 1]):
                out.extend(p)
                out.extend(col)
        return out

    def _draw_polys(self, floats, kind: str) -> None:
        """Draw screen-space triangles: ``kind`` "depth" (lines, depth-tested) or "flat" (shadows)."""
        if not floats:
            return
        n = len(floats) // 8
        if n > self.poly_capacity:
            self.ctx.release(self.polys)
            self.ctx.release(self.polys_flat)
            self.ctx.release(self.poly_vbo)
            while self.poly_capacity < n:
                self.poly_capacity *= 2
            self.poly_vbo = self.ctx.buffer(size=self.poly_capacity * 32)
            self._init_polys()
        pipeline = self.polys if kind == "depth" else self.polys_flat
        self.poly_vbo.write(array("f", floats).tobytes())
        pipeline.vertex_count = n
        pipeline.render()

    def _init_polys(self) -> None:
        zengl = self.zengl
        blend = {"enable": True, "src_color": "src_alpha", "dst_color": "one_minus_src_alpha",
                 "src_alpha": "one", "dst_alpha": "one_minus_src_alpha"}
        self.polys = self.ctx.pipeline(
            vertex_shader=self.header + POLY_VS, fragment_shader=self.header + POLY_FS,
            framebuffer=[self.color, self.depth], topology="triangles",
            vertex_buffers=zengl.bind(self.poly_vbo, POLY_LAYOUT, 0, 1),
            depth={"func": "lequal", "write": True}, blend=blend,
        )
        self.polys_flat = self.ctx.pipeline(
            vertex_shader=self.header + POLY_VS, fragment_shader=self.header + POLY_FS,
            framebuffer=[self.color], topology="triangles",
            vertex_buffers=zengl.bind(self.poly_vbo, POLY_LAYOUT, 0, 1), blend=blend,
        )

    def render(self) -> None:
        """Draw the pending frame: under layer, 3D layers, over layer, then resolve. Call inside a GL frame."""
        layers, shadows = self.pending
        self.pending = None
        self.ubo.write(self.common)
        self.color.clear()
        self.under_pass.render()
        order = sorted(layers)
        shadows_after = 0 if 0 in layers else None
        for layer in order:
            self.depth.clear()
            groups, lines = layers[layer]
            for g, data, n in groups.values():
                self._grow(g, n)
                g.ibo.write(data.tobytes())
                g.fill.instance_count = n
                g.fill.render()
                g.outline.instance_count = n
                g.outline.render()
            self._draw_polys(lines, "depth")
            if layer == shadows_after and shadows:
                self._draw_polys(shadows, "flat")
                shadows = None
        if shadows:
            self._draw_polys(shadows, "flat")
        self.over_pass.render()
        self.color.blit(self.resolved)
        self.frame_no += 1
        if self.frame_no % 60 == 0:
            for key, g in list(self.meshes.items()):
                if self.frame_no - g.used > EVICT_FRAMES:
                    self._release(g)
                    del self.meshes[key]
