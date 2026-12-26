"""Batched 2D drawing on the GPU: shapes, images and text.

Every shape is a signed-distance function evaluated per pixel, so edges are
anti-aliased exactly at any size, rotation or screen resolution, and soft
shadows, borders and gradients cost almost nothing. Everything submitted is
collected into one instance buffer and drawn with a single instanced call per
texture.

Coordinates are pixels with the origin at the top-left. ``transform()`` scales
and offsets a group of calls (UI layouts at any resolution). A canvas draws:

* on the final image (``linear=False``): colours are exact sRGB, for interfaces;
* into the HDR scene (``linear=True``): colours become linear light, and
  ``intensity`` above 1 makes a shape glow through the bloom.

Colours are (r, g, b) or (r, g, b, a) in 0-255.
"""

from __future__ import annotations

import math
from array import array
from contextlib import contextmanager

import numpy as np

from .text import font_data

VERSION = "#version 430\n"
FLOATS = 24                     # floats per instance (six vec4)

VS = VERSION + """
layout (location = 0) in vec4 a0;     // centre xy, half size xy
layout (location = 1) in vec4 a1;     // rotation, kind, corner radius, border
layout (location = 2) in vec4 a2;     // softness, extra, intensity, flags
layout (location = 3) in vec4 a3;     // colour
layout (location = 4) in vec4 a4;     // second colour (border, outline, gradient end)
layout (location = 5) in vec4 a5;     // uv rect
uniform vec2 viewport;
out vec2 v_local;
out vec2 v_uv;
flat out vec2 v_half;
flat out vec4 v_a1;
flat out vec4 v_a2;
flat out vec4 v_c1;
flat out vec4 v_c2;

void main() {
    vec2 corner = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    float kind = a1.y;
    float pad = (kind > 3.5 && kind < 5.5) ? 0.0 : a2.x + 2.0;      // glyphs and images: no margin
    vec2 local = corner * (a0.zw + pad);
    float c = cos(a1.x), s = sin(a1.x);
    vec2 pos = a0.xy + vec2(local.x * c - local.y * s, local.x * s + local.y * c);
    gl_Position = vec4(pos / viewport * 2.0 - 1.0, 0.0, 1.0);
    gl_Position.y = -gl_Position.y;
    v_local = local;
    v_uv = mix(a5.xy, a5.zw, local / max(a0.zw, vec2(1e-4)) * 0.5 + 0.5);
    v_half = a0.zw;
    v_a1 = a1;
    v_a2 = a2;
    v_c1 = a3;
    v_c2 = a4;
}
"""

FS = VERSION + """
uniform sampler2D tex;
uniform int linear_out;
uniform int tex_linear;        // 1 when sampling the texture returns linear light (sRGB textures)
uniform float spread;          // SDF font spread in atlas pixels
in vec2 v_local;
in vec2 v_uv;
flat in vec2 v_half;
flat in vec4 v_a1;
flat in vec4 v_a2;
flat in vec4 v_c1;
flat in vec4 v_c2;
out vec4 out_color;

float round_box(vec2 p, vec2 b, float r) {
    r = min(r, min(b.x, b.y));
    vec2 q = abs(p) - b + r;
    return length(max(q, 0.0)) + min(max(q.x, q.y), 0.0) - r;
}

vec3 to_linear(vec3 c) {
    return mix(c / 12.92, pow((c + 0.055) / 1.055, vec3(2.4)), step(0.04045, c));
}

vec3 to_srgb(vec3 c) {
    c = max(c, 0.0);
    return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}

void main() {
    int kind = int(v_a1.y + 0.5);
    float radius = v_a1.z;
    float border = v_a1.w;
    float soft = v_a2.x;
    float extra = v_a2.y;
    vec4 col = v_c1;
    float d;
    if (kind == 0) {                                   // rounded rectangle
        d = round_box(v_local, v_half, radius);
    } else if (kind == 1) {                            // circle
        d = length(v_local) - v_half.x;
    } else if (kind == 2) {                            // ring of thickness `extra`
        d = abs(length(v_local) - v_half.x + extra * 0.5) - extra * 0.5;
    } else if (kind == 3) {                            // capsule along x, radius half.y
        vec2 p = v_local;
        p.x -= clamp(p.x, -(v_half.x - v_half.y), v_half.x - v_half.y);
        d = length(p) - v_half.y;
    } else if (kind == 4) {                            // SDF glyph, `extra` = screen px per atlas px
        float s = texture(tex, v_uv).r;
        d = -(s - 0.5) * 2.0 * spread * extra;
    } else if (kind == 5) {                            // image
        vec4 t = texture(tex, v_uv);
        int flags = int(v_a2.w + 0.5);
        if ((flags & 1) == 1) {                        // normal map: turn its normals with the sprite
            vec2 n = t.xy * 2.0 - 1.0;
            if ((flags & 2) == 2) n.x = -n.x;          // mirrored sprite
            if ((flags & 4) == 4) n.y = -n.y;
            n.y = -n.y;                                // green-up texture to y-down screen
            float c = cos(v_a1.x), s = sin(v_a1.x);
            n = vec2(n.x * c - n.y * s, n.x * s + n.y * c);
            n.y = -n.y;
            t.xy = n * 0.5 + 0.5;
        } else if (tex_linear == 1) {
            t.rgb = to_srgb(t.rgb);                    // work in sRGB like every other colour here
        }
        col = t * v_c1;
        d = round_box(v_local, v_half, radius);
    } else if (kind == 7) {                            // part of a ring of thickness `extra`, `flags` = half its angle
        vec2 p = vec2(v_local.x, abs(v_local.y));
        float mid = v_half.x - extra * 0.5;
        float over = atan(p.y, p.x) - v_a2.w;
        d = (over > 0.0 ? length(p - mid * vec2(cos(v_a2.w), sin(v_a2.w))) : abs(length(p) - mid)) - extra * 0.5;
    } else {                                           // linear gradient, `extra` = angle
        vec2 dir = vec2(cos(extra), sin(extra));
        float span = abs(dir.x) * v_half.x + abs(dir.y) * v_half.y;
        float t = clamp(dot(v_local, dir) / max(span, 1e-4) * 0.5 + 0.5, 0.0, 1.0);
        col = mix(v_c1, v_c2, t);
        d = round_box(v_local, v_half, radius);
    }
    float cover = soft > 0.0 ? 1.0 - smoothstep(-soft, soft, d) : clamp(0.5 - d, 0.0, 1.0);
    if (border > 0.0) {
        if (kind == 4) {                               // outline grows outward around the glyph
            float inner = clamp(0.5 - d, 0.0, 1.0);
            col = mix(v_c2, col, inner);
            cover = clamp(0.5 - (d - border), 0.0, 1.0);
        } else if (kind != 6) {                        // border band inside the edge
            float inner = clamp(0.5 - (d + border), 0.0, 1.0);
            col = mix(v_c2, col, inner);
        }
    }
    float a = col.a * cover;
    vec3 rgb = col.rgb;
    if (linear_out == 1) {
        rgb = to_linear(rgb) * v_a2.z;
    }
    out_color = vec4(rgb * a, a);
}
"""

RECT, CIRCLE, RING, CAPSULE, GLYPH, IMAGE, GRADIENT, ARC = range(8)


def _rgba(c) -> tuple:
    if c is None:
        return (0.0, 0.0, 0.0, 0.0)
    if len(c) == 3:
        return (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0, 1.0)
    return (c[0] / 255.0, c[1] / 255.0, c[2] / 255.0, c[3] / 255.0)


class Strokes:
    """Shapes kept to be drawn again (``Canvas.record`` and ``Canvas.replay``): a map, a chart, anything with hundreds
    of lines that hardly change from one frame to the next."""

    __slots__ = ("data", "count", "at")

    def __init__(self):
        self.data = array("f")
        self.count = 0
        self.at = None                  # the canvas's offset they were drawn at


class Canvas:
    """Immediate-mode, batched 2D renderer. Call ``begin``, draw, then ``end``."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.prog = ctx.program(vertex_shader=VS, fragment_shader=FS)
        self.capacity = 4096
        self.buffer = ctx.buffer(reserve=self.capacity * FLOATS * 4, dynamic=True)
        self._vao()
        self.data = array("f")
        self.count = 0
        self.texture = None
        self._white = ctx.texture((1, 1), 4, b"\xff\xff\xff\xff")
        self._fonts: dict[str, object] = {}
        self.scale = 1.0
        self.offset = (0.0, 0.0)
        self.linear = False
        self.family = ""                             # put before a weight's name; the interface sets it to "ui-"
        self.size = (1, 1)
        self.draw_calls = 0

    def _vao(self) -> None:
        self.vao = self.ctx.vertex_array(
            self.prog, [(self.buffer, "4f 4f 4f 4f 4f 4f/i", "a0", "a1", "a2", "a3", "a4", "a5")])

    # ------------------------------------------------------------------ frame
    def begin(self, fbo, size, linear: bool = False, scale: float = 1.0) -> None:
        """Start drawing into ``fbo`` of ``size`` pixels; ``scale`` multiplies every coordinate."""
        self.fbo = fbo
        self.size = (int(size[0]), int(size[1]))
        self.linear, self.family = linear, ""
        self.scale, self.offset = float(scale), (0.0, 0.0)
        self.draw_calls = 0
        fbo.use()
        self.ctx.viewport = (0, 0, *self.size)
        self.prog["viewport"].value = (float(self.size[0]), float(self.size[1]))
        self.prog["linear_out"].value = 1 if linear else 0
        self.prog["spread"].value = float(font_data("regular").spread)
        self.prog["tex"].value = 0
        self.texture = None

    def end(self) -> None:
        self.flush()
        self.ctx.scissor = None

    def flush(self) -> None:
        if not self.count:
            return
        if self.count > self.capacity:
            while self.capacity < self.count:
                self.capacity *= 2
            self.vao.release()
            self.buffer.release()
            self.buffer = self.ctx.buffer(reserve=self.capacity * FLOATS * 4, dynamic=True)
            self._vao()
        self.buffer.write(self.data.tobytes())
        ctx = self.ctx
        ctx.disable(ctx.DEPTH_TEST | ctx.CULL_FACE)
        ctx.enable(ctx.BLEND)
        ctx.blend_func = ctx.ONE, ctx.ONE_MINUS_SRC_ALPHA
        tex = self.texture or self._white
        self.prog["tex_linear"].value = 1 if getattr(tex, "linear", False) else 0
        tex.use(0)
        self.vao.render(mode=ctx.TRIANGLE_STRIP, vertices=4, instances=self.count)
        self.draw_calls += 1
        self.data = array("f")
        self.count = 0

    def _use_texture(self, texture) -> None:
        if texture is not self.texture:
            if self.count and self.texture is not None:
                self.flush()
            self.texture = texture

    @contextmanager
    def transform(self, offset=(0.0, 0.0), scale: float = 1.0):
        """Offset and scale every call inside (e.g. a UI laid out at 1920x1080 drawn at any size)."""
        old = self.scale, self.offset
        ox, oy = self.offset
        self.offset = (ox + offset[0] * self.scale, oy + offset[1] * self.scale)
        self.scale *= scale
        try:
            yield self
        finally:
            self.scale, self.offset = old

    @contextmanager
    def clip(self, x, y, w, h):
        """Only draw inside this rectangle."""
        self.flush()
        s, (ox, oy) = self.scale, self.offset
        rx, ry, rw, rh = round(ox + x * s), round(oy + y * s), round(w * s), round(h * s)
        self.ctx.scissor = (rx, self.size[1] - ry - rh, max(0, rw), max(0, rh))
        try:
            yield self
        finally:
            self.flush()
            self.ctx.scissor = None

    @contextmanager
    def record(self, strokes: Strokes):
        """What is drawn inside is added to ``strokes`` instead of the picture. Plain shapes only: no images, no text.

        They keep the scale they were drawn at, so record them again when that changes. They follow the offset.
        """
        if strokes.at is None:
            strokes.at = self.offset
        held, self.data, self.count, self.offset = (self.data, self.count, self.offset), strokes.data, strokes.count, strokes.at
        try:
            yield self
        finally:
            strokes.count = self.count
            self.data, self.count, self.offset = held

    def replay(self, strokes: Strokes, count: int | None = None) -> None:
        """Draw everything recorded, in the order it was; or only the first ``count`` shapes, for a line that is still
        being drawn."""
        count = strokes.count if count is None else max(0, min(strokes.count, count))
        if not count:
            return
        data = strokes.data if count == strokes.count else strokes.data[:count * FLOATS]
        dx, dy = self.offset[0] - strokes.at[0], self.offset[1] - strokes.at[1]
        if dx or dy:                                            # drawn somewhere else then: a shape's middle comes first
            moved = np.array(data, np.float32).reshape(-1, FLOATS)
            moved[:, 0] += dx
            moved[:, 1] += dy
            self.data.frombytes(moved.tobytes())
        else:
            self.data.extend(data)
        self.count += count

    # ------------------------------------------------------------------ primitives
    def _push(self, cx, cy, hw, hh, rot, kind, radius, border, soft, extra, intensity, c1, c2, uv,
              flags=0.0) -> None:
        s, (ox, oy) = self.scale, self.offset
        self.data.extend((ox + cx * s, oy + cy * s, hw * s, hh * s,
                          rot, kind, radius * s, border * s,
                          soft * s, extra, intensity, flags,
                          *c1, *c2, *uv))
        self.count += 1

    def rect(self, x, y, w, h, color, radius=0.0, border=0.0, border_color=None, intensity=1.0, rotation=0.0):
        """Filled rectangle, optionally rounded and with a border inside its edge."""
        self._push(x + w / 2, y + h / 2, w / 2, h / 2, rotation, RECT, radius, border, 0.0, 0.0, intensity,
                   _rgba(color), _rgba(border_color or color), (0.0, 0.0, 1.0, 1.0))

    def gradient(self, x, y, w, h, start, end, angle=math.pi / 2, radius=0.0, intensity=1.0):
        """Rectangle filled with a linear gradient (angle in radians, pi/2 = top to bottom)."""
        self._push(x + w / 2, y + h / 2, w / 2, h / 2, 0.0, GRADIENT, radius, 0.0, 0.0, angle, intensity,
                   _rgba(start), _rgba(end), (0.0, 0.0, 1.0, 1.0))

    def shadow(self, x, y, w, h, radius=0.0, blur=16.0, color=(0, 0, 0, 120), offset=(0.0, 8.0)):
        """Soft drop shadow for a (rounded) rectangle."""
        self._push(x + w / 2 + offset[0], y + h / 2 + offset[1], w / 2, h / 2, 0.0, RECT, radius, 0.0,
                   max(0.5, blur), 0.0, 1.0, _rgba(color), _rgba(color), (0.0, 0.0, 1.0, 1.0))

    def glow(self, cx, cy, radius, color, softness=None, intensity=1.0):
        """Soft round light: a circle that fades out over ``softness`` pixels."""
        soft = radius * 0.8 if softness is None else softness
        self._push(cx, cy, radius, radius, 0.0, CIRCLE, 0.0, 0.0, soft, 0.0, intensity,
                   _rgba(color), _rgba(color), (0.0, 0.0, 1.0, 1.0))

    def circle(self, cx, cy, r, color, border=0.0, border_color=None, intensity=1.0):
        self._push(cx, cy, r, r, 0.0, CIRCLE, 0.0, border, 0.0, 0.0, intensity,
                   _rgba(color), _rgba(border_color or color), (0.0, 0.0, 1.0, 1.0))

    def ring(self, cx, cy, r, thickness, color, intensity=1.0):
        self._push(cx, cy, r, r, 0.0, RING, 0.0, 0.0, 0.0, thickness * self.scale, intensity,
                   _rgba(color), _rgba(color), (0.0, 0.0, 1.0, 1.0))

    def arc(self, cx, cy, r, thickness, start, end, color, intensity=1.0):
        """Part of a ring with round ends, clockwise from ``start`` to ``end`` (radians, 0 is to the right)."""
        half = min(math.pi, (end - start) / 2)
        if half <= 0:
            return
        self._push(cx, cy, r, r, (start + end) / 2, ARC, 0.0, 0.0, 0.0, thickness * self.scale, intensity,
                   _rgba(color), _rgba(color), (0.0, 0.0, 1.0, 1.0), half)

    def line(self, x0, y0, x1, y1, width, color, intensity=1.0, soft=0.0):
        """Line with round caps."""
        dx, dy = x1 - x0, y1 - y0
        length = math.hypot(dx, dy)
        r = width / 2
        self._push((x0 + x1) / 2, (y0 + y1) / 2, length / 2 + r, r, math.atan2(dy, dx), CAPSULE, 0.0, 0.0,
                   soft, 0.0, intensity, _rgba(color), _rgba(color), (0.0, 0.0, 1.0, 1.0))

    def image(self, texture, x, y, w=None, h=None, color=(255, 255, 255), src=(0.0, 0.0, 1.0, 1.0), radius=0.0,
              rotation=0.0, intensity=1.0, normal_map=False):
        """Draw a texture (or the ``src`` uv rectangle of it), tinted by ``color``.

        ``w`` and ``h`` default to the texture's size. ``normal_map=True`` draws a
        normal map into a lighting normal buffer, turning its normals with ``rotation``.
        """
        if w is None or h is None:
            tw, th = texture.size
            w = tw * (src[2] - src[0]) if w is None else w
            h = th * (src[3] - src[1]) if h is None else h
        self._use_texture(texture)
        self._push(x + w / 2, y + h / 2, w / 2, h / 2, rotation, IMAGE, radius, 0.0, 0.0, 0.0, intensity,
                   _rgba(color), _rgba(color), src, 1.0 if normal_map else 0.0)

    def sprite(self, atlas, name, x, y, scale=1.0, rotation=0.0, color=(255, 255, 255), anchor=(0.5, 0.5),
               flip_x=False, flip_y=False, intensity=1.0, normal_map=False):
        """Draw a sprite from an atlas with its ``anchor`` (0..1 of its size) at (x, y), turning about it."""
        r = atlas.regions[name]
        w, h = r.w * scale, r.h * scale
        u0, v0, u1, v1 = r.uv
        if flip_x:
            u0, u1 = u1, u0
        if flip_y:
            v0, v1 = v1, v0
        # centre of the sprite relative to the anchor, turned with the sprite
        ax, ay = (0.5 - anchor[0]) * w, (0.5 - anchor[1]) * h
        c, s = math.cos(rotation), math.sin(rotation)
        cx, cy = x + ax * c - ay * s, y + ax * s + ay * c
        flags = (1 + (2 if flip_x else 0) + (4 if flip_y else 0)) if normal_map else 0
        self._use_texture(atlas.texture)
        self._push(cx, cy, w / 2, h / 2, rotation, IMAGE, 0.0, 0.0, 0.0, 0.0, intensity,
                   _rgba(color), _rgba(color), (u0, v0, u1, v1), float(flags))

    # ------------------------------------------------------------------ text
    def font_texture(self, weight: str):
        tex = self._fonts.get(weight)
        if tex is None:
            import pygame

            data = font_data(weight)
            img = pygame.image.load(str(data.image_path))
            w, h = img.get_size()
            raw = pygame.image.tobytes(img, "RGB")[0::3]          # one channel is enough
            tex = self.ctx.texture((w, h), 1, raw)
            tex.filter = (self.ctx.LINEAR, self.ctx.LINEAR)
            tex.repeat_x = tex.repeat_y = False
            self._fonts[weight] = tex
        return tex

    def measure(self, text: str, size: float, weight: str = "regular", tracking: float = 0.0) -> float:
        return font_data(self.family + weight).measure(str(text), size, tracking)

    def text(self, text, x, y, size=24.0, color=(238, 238, 242), weight="regular", align="left",
             anchor="baseline", tracking=0.0, outline=0.0, outline_color=(0, 0, 0), shadow=None,
             intensity=1.0, soft=0.0):
        """Draw a line of text. Returns (x, cap_top, width, cap_height) in the caller's units.

        ``align`` is left, center or right; ``anchor`` is baseline, cap (top of capitals),
        middle (centre of capitals) or bottom (descender line). ``shadow`` is
        (dx, dy, blur, colour).
        """
        text = str(text)
        weight = self.family + weight
        fd = font_data(weight)
        self._use_texture(self.font_texture(weight))
        width = fd.measure(text, size, tracking)
        if align == "center":
            x -= width / 2
        elif align == "right":
            x -= width
        cap = fd.cap * size / fd.upm
        if anchor == "cap":
            y += cap
        elif anchor == "middle":
            y += cap / 2
        elif anchor == "bottom":
            y += fd.line_descent * size / fd.upm
        k = size / fd.base                                      # layout px per atlas px
        screen_k = k * self.scale
        c1, c2 = _rgba(color), _rgba(outline_color)
        if shadow is not None:
            dx, dy, blur, scol = shadow
            blur = min(blur, fd.spread * k * 0.7)     # a glyph's distance field only reaches its spread
            sc = _rgba(scol)
            for g, pen in fd.layout(text, size, tracking):
                cx = x + pen + (g.left + g.w / 2) * k + dx
                cy = y - (g.top - g.h / 2) * k + dy
                self._push(cx, cy, g.w / 2 * k, g.h / 2 * k, 0.0, GLYPH, 0.0, 0.0, blur / max(self.scale, 1e-4),
                           screen_k, 1.0, sc, sc, (g.u0, g.v0, g.u1, g.v1))
        for g, pen in fd.layout(text, size, tracking):
            cx = x + pen + (g.left + g.w / 2) * k
            cy = y - (g.top - g.h / 2) * k
            self._push(cx, cy, g.w / 2 * k, g.h / 2 * k, 0.0, GLYPH, 0.0, outline, soft, screen_k, intensity,
                       c1, c2, (g.u0, g.v0, g.u1, g.v1))
        return (x, y - cap, width, cap)

    def release(self) -> None:
        self.vao.release()
        self.buffer.release()
        self.prog.release()
        self._white.release()
        for tex in self._fonts.values():
            tex.release()
