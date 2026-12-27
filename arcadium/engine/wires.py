"""A net of glowing wires whose knots can move: warped grids, webs, fences, force fields.

The knots are an R x C grid of points in space that a game moves about as it likes (NumPy). Wires run through every knot of
the rows and columns it picks, and are drawn as ribbons that always face the eye: smooth, never thinner than a pixel (a wire
that would be gets dimmer instead, so nothing shimmers), and bright in the middle. They only ever add light, so nothing has
to be sorted.

    net = WireNet(ctx, rows=61, cols=121, every=4)
    net.set(points, heat)                                # R x C x 3 metres, R x C from 0 (at rest) to 1 (hot)
    renderer.draw_extra(net)                             # after begin(); it is in the mirrors too
"""

from __future__ import annotations

import numpy as np

from .renderer3d import FRAME_BLOCK, VERSION

WIRE_VS = VERSION + FRAME_BLOCK + """
in ivec4 in_wire;            // column and row of its first knot, 0 along the row or 1 down the column, 1 for a strong wire
uniform sampler2D knots;     // where each knot is, and how hot
uniform vec2 width;          // metres across, of thin wires and strong ones
uniform float screen_h;      // pixels from top to bottom
uniform vec4 cold[2];        // colour at rest, of thin wires and strong ones
uniform vec4 hot;
out float v_across;
out vec3 v_light;

vec4 knot(ivec2 at) { return texelFetch(knots, clamp(at, ivec2(0), textureSize(knots, 0) - 1), 0); }

void main() {
    ivec2 step_ = in_wire.z == 0 ? ivec2(1, 0) : ivec2(0, 1);
    ivec2 at = in_wire.xy + step_ * (gl_VertexID >> 1);
    vec4 k = knot(at);
    vec4 a = view_proj * vec4(knot(at - step_).xyz, 1.0), b = view_proj * vec4(knot(at + step_).xyz, 1.0);
    vec4 p = view_proj * vec4(k.xyz, 1.0);
    vec2 aspect = vec2(viewport.x / viewport.y, 1.0);
    vec2 way = (b.xy / b.w - a.xy / a.w) * aspect;
    way /= max(length(way), 1e-6);
    float metres = width[in_wire.w];
    float px = metres * proj[1][1] / p.w * screen_h * 0.5;       // how many pixels wide it is there
    float wide = max(px, 1.0);
    float side = float(gl_VertexID & 1) * 2.0 - 1.0;
    float reach = 2.4;                                           // its light fades out over so many times its width
    v_across = side * reach;
    p.xy += vec2(-way.y, way.x) / aspect * side * wide * reach / screen_h * p.w;
    v_light = mix(cold[in_wire.w].rgb, hot.rgb, clamp(k.w, 0.0, 1.0)) * px / wide;
    gl_Position = p;
}
"""

WIRE_FS = VERSION + """
in float v_across;
in vec3 v_light;
out vec4 out_color;
void main() {
    out_color = vec4(v_light * exp(-v_across * v_across * 1.6), 0.0);
}
"""


class WireNet:
    """See the module. ``every`` is how many knots lie between one wire and the next, ``strong`` how many wires between
    one strong wire and the next."""

    def __init__(self, ctx, rows: int, cols: int, every: int = 1, strong: int = 4, width=(0.02, 0.03)):
        self.ctx = ctx
        self.shape = (int(rows), int(cols))
        self.width = tuple(width)
        self.cold = ((0.05, 0.08, 0.2), (0.1, 0.16, 0.4))    # linear light
        self.hot = (1.0, 1.6, 4.0)
        wires = []
        for n, j in enumerate(range(0, rows, every)):
            wires += [(i, j, 0, int(n % strong == 0)) for i in range(cols - 1)]
        for n, i in enumerate(range(0, cols, every)):
            wires += [(i, j, 1, int(n % strong == 0)) for j in range(rows - 1)]
        self.segments = len(wires)
        self.prog = ctx.program(vertex_shader=WIRE_VS, fragment_shader=WIRE_FS)
        self._wires = ctx.buffer(np.array(wires, np.int32).tobytes())
        self._vao = ctx.vertex_array(self.prog, [(self._wires, "4i/i", "in_wire")])
        self._knots = ctx.texture((cols, rows), 4, dtype="f4")
        self._knots.filter = (ctx.NEAREST, ctx.NEAREST)
        self._data = np.zeros((rows, cols, 4), np.float32)

    def set(self, points, heat=0.0) -> None:
        """Where every knot is now (R x C x 3), and how hot (R x C, 0 to 1)."""
        self._data[..., :3] = points
        self._data[..., 3] = heat
        self._knots.write(self._data.tobytes())

    def paint(self, renderer, mirrored: bool = False) -> None:
        """Called by the renderer with its frame's view bound, adding light."""
        self._knots.use(0)
        p = self.prog
        p["knots"].value = 0
        p["width"].value = self.width
        p["screen_h"].value = float(self.ctx.viewport[3])
        p["cold"].value = [(*c[:3], 1.0) for c in self.cold]
        p["hot"].value = (*self.hot[:3], 1.0)
        self._vao.render(self.ctx.TRIANGLE_STRIP, vertices=4, instances=self.segments)

    def release(self) -> None:
        for obj in (self._vao, self._wires, self._knots, self.prog):
            obj.release()
