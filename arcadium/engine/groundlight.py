"""Light on the ground from any number of glowing things, for games seen from above.

The renderer shades up to 64 lamps one by one. In a top-down game a hundred things can glow at once (shots, gems,
enemies, signs), and all their light lands on one flat floor. So it is worked out once, as a picture of that floor: every
lamp adds a soft spot to a small HDR texture, all of them in a single draw, and surfaces with ``Material.ground_light``
take their light from it. The renderer reads off that picture which way the light mostly comes from as well, so stones and
grain still catch it from the right side. Where the floor mirrors what stands on it (``Material.planar_reflection``) it
shows the glowing things themselves, and no highlight as well.

    glow = GroundLight(ctx, (-20, -12, 40, 24))          # the corner of the floor and its size, in metres
    glow.begin()
    glow.add(positions, colours)                         # N x 3 metres, N x 3 linear light at one metre
    glow.render()
    renderer.ground = glow                               # Material(ground_light=1.0) shows it
"""

from __future__ import annotations

import numpy as np

VERSION = "#version 430\n"

SPOT_VS = VERSION + """
in vec4 in_lamp;             // where on the floor (x, z), how high above it, how far it reaches
in vec3 in_light;            // linear light at one metre
uniform vec4 area;           // the floor's corner and one over its size
out vec2 v_off;              // metres from the lamp's foot
out vec3 v_light;
flat out vec2 v_lamp;
void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float(gl_VertexID >> 1)) * 2.0 - 1.0;
    v_off = corner * in_lamp.w;
    v_light = in_light;
    v_lamp = in_lamp.zw;
    gl_Position = vec4(((in_lamp.xy + v_off) - area.xy) * area.zw * 2.0 - 1.0, 0.0, 1.0);
}
"""

SPOT_FS = VERSION + """
in vec2 v_off;
in vec3 v_light;
flat in vec2 v_lamp;
out vec4 out_color;
void main() {
    float d2 = dot(v_off, v_off);
    float x = d2 / (v_lamp.y * v_lamp.y);
    if (x >= 1.0) discard;
    float w = 1.0 - x * x;
    float s2 = d2 + v_lamp.x * v_lamp.x;
    // a lamp's light on flat ground: weaker with the square of the way there, and with the slant it lands at
    out_color = vec4(v_light * w * w * v_lamp.x / (s2 * sqrt(s2)), 1.0);
}
"""


class GroundLight:
    """A picture of the light on a flat floor, made anew every frame."""

    def __init__(self, ctx, area, size=(512, 256), floor: float = 0.0):
        self.ctx = ctx
        self.area = tuple(float(v) for v in area)            # x, z, width, depth
        self.floor = float(floor)                            # how high the floor is
        self.wrap = 0.0                                      # how much of the light reaches what stands upright on it, or faces away (0 to 1)
        self.veil = 0.0                                      # a picture of one's own may hide things too: how much of all light its alpha takes away
        self.prog = ctx.program(vertex_shader=SPOT_VS, fragment_shader=SPOT_FS)
        self.texture = ctx.texture(size, 4, dtype="f2")
        self.texture.filter = (ctx.LINEAR, ctx.LINEAR)
        self.texture.repeat_x = self.texture.repeat_y = False
        self.fbo = ctx.framebuffer(color_attachments=[self.texture])
        self._room = 256
        self._buffer = ctx.buffer(reserve=self._room * 28)
        self._vao = self._array()
        self.fbo.clear()
        self.begin()

    def _array(self):
        return self.ctx.vertex_array(self.prog, [(self._buffer, "4f 3f/i", "in_lamp", "in_light")])

    @property
    def mapping(self) -> tuple:
        """The floor's corner and one over its size: from metres to a place in the picture."""
        x, z, w, d = self.area
        return (x, z, 1.0 / w, 1.0 / d)

    def begin(self) -> None:
        self._rows: list[np.ndarray] = []
        self.count = 0

    def add(self, positions, light, reach: float = 6.0) -> None:
        """Lamps at N x 3 ``positions``. ``light`` is linear colour times strength, one for each or one for all, and
        ``reach`` where it fades to nothing."""
        p = np.asarray(positions, np.float32).reshape(-1, 3)
        if not len(p):
            return
        rows = np.empty((len(p), 7), np.float32)
        rows[:, 0], rows[:, 1] = p[:, 0], p[:, 2]
        rows[:, 2] = np.maximum(p[:, 1] - self.floor, 0.05)
        rows[:, 3] = reach
        rows[:, 4:] = np.asarray(light, np.float32)[..., :3]
        self._rows.append(rows)
        self.count += len(p)

    def render(self) -> None:
        """Draw what was added since ``begin``."""
        ctx = self.ctx
        self.fbo.use()
        ctx.viewport = (0, 0, *self.texture.size)
        self.fbo.clear()
        if not self.count:
            return
        if self.count > self._room:
            while self._room < self.count:
                self._room *= 2
            self._vao.release()
            self._buffer.release()
            self._buffer = ctx.buffer(reserve=self._room * 28)
            self._vao = self._array()
        self._buffer.write(np.concatenate(self._rows).tobytes())
        self.prog["area"].value = self.mapping
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE
        self._vao.render(ctx.TRIANGLE_STRIP, vertices=4, instances=self.count)
        ctx.disable(ctx.BLEND)

    def release(self) -> None:
        for obj in (self._vao, self._buffer, self.fbo, self.texture, self.prog):
            obj.release()
