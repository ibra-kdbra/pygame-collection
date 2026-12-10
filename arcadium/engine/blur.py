"""Wide, smooth blurs on the GPU (dual-filter Kawase).

Each step halves the picture with a five-tap filter, then the steps are undone
with an eight-tap filter, so a blur many pixels wide costs only a few passes.
Used for backdrops and frosted-glass panels.
"""

from __future__ import annotations

VERSION = "#version 430\n"

VS = VERSION + """
out vec2 v_uv;
void main() {
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

DOWN = VERSION + """
uniform sampler2D src;
uniform vec2 half_texel;
uniform float offset;
uniform int flip;
in vec2 v_uv;
out vec4 out_color;
void main() {
    vec2 uv = flip == 1 ? vec2(v_uv.x, 1.0 - v_uv.y) : v_uv;
    vec2 o = half_texel * offset;
    vec4 c = texture(src, uv) * 4.0;
    c += texture(src, uv - o);
    c += texture(src, uv + o);
    c += texture(src, uv + vec2(o.x, -o.y));
    c += texture(src, uv - vec2(o.x, -o.y));
    out_color = c / 8.0;
}
"""

UP = VERSION + """
uniform sampler2D src;
uniform vec2 half_texel;
uniform float offset;
in vec2 v_uv;
out vec4 out_color;
void main() {
    vec2 o = half_texel * offset;
    vec4 c = texture(src, v_uv + vec2(-o.x * 2.0, 0.0));
    c += texture(src, v_uv + vec2(-o.x, o.y)) * 2.0;
    c += texture(src, v_uv + vec2(0.0, o.y * 2.0));
    c += texture(src, v_uv + vec2(o.x, o.y)) * 2.0;
    c += texture(src, v_uv + vec2(o.x * 2.0, 0.0));
    c += texture(src, v_uv + vec2(o.x, -o.y)) * 2.0;
    c += texture(src, v_uv + vec2(0.0, -o.y * 2.0));
    c += texture(src, v_uv + vec2(-o.x, -o.y)) * 2.0;
    out_color = c / 12.0;
}
"""


class Blur:
    """Blurs textures into textures it owns (one set per source size and depth)."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.down = ctx.program(vertex_shader=VS, fragment_shader=DOWN)
        self.up = ctx.program(vertex_shader=VS, fragment_shader=UP)
        self._vaos = {p: ctx.vertex_array(p, []) for p in (self.down, self.up)}
        self._chains: dict[tuple, list] = {}

    def _chain(self, size, levels: int, dtype: str):
        key = (tuple(size), levels, dtype)
        chain = self._chains.get(key)
        if chain is None:
            chain = []
            w, h = size
            for i in range(levels + 1):
                s = (max(1, w >> i), max(1, h >> i))
                t = self.ctx.texture(s, 4, dtype=dtype)
                t.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
                t.repeat_x = t.repeat_y = False
                chain.append((t, self.ctx.framebuffer(color_attachments=[t])))
            self._chains[key] = chain
        return chain

    def __call__(self, texture, levels: int = 4, offset: float = 1.5, size=None, flip: bool = False,
                 dtype: str = "f1"):
        """Blur ``texture`` (a moderngl texture or an engine Texture); returns a texture of ``size``.

        ``levels`` sets the width (each level doubles it). ``flip`` turns a texture read back
        from the screen (bottom row first) the right way up. The result is owned by this object
        and is overwritten by the next call with the same size and levels.
        """
        ctx = self.ctx
        src = getattr(texture, "gl", texture)
        size = tuple(size or src.size)
        chain = self._chain(size, levels, dtype)
        ctx.disable(ctx.BLEND | ctx.DEPTH_TEST | ctx.CULL_FACE)
        prev = src
        for i in range(1, levels + 1):
            tex, fbo = chain[i]
            fbo.use()
            ctx.viewport = (0, 0, *tex.size)
            prev.use(0)
            self.down["src"].value = 0
            self.down["half_texel"].value = (0.5 / prev.size[0], 0.5 / prev.size[1])
            self.down["offset"].value = float(offset)
            self.down["flip"].value = 1 if (flip and i == 1) else 0
            self._vaos[self.down].render(vertices=3)
            prev = tex
        for i in range(levels - 1, -1, -1):
            tex, fbo = chain[i]
            fbo.use()
            ctx.viewport = (0, 0, *tex.size)
            prev.use(0)
            self.up["src"].value = 0
            self.up["half_texel"].value = (0.5 / prev.size[0], 0.5 / prev.size[1])
            self.up["offset"].value = float(offset)
            self._vaos[self.up].render(vertices=3)
            prev = tex
        return chain[0][0]

    def release(self) -> None:
        for chain in self._chains.values():
            for t, f in chain:
                f.release()
                t.release()
        for v in self._vaos.values():
            v.release()
        self.down.release()
        self.up.release()
