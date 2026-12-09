"""GPU presenter: show the software-drawn frame through OpenGL shaders.

Games keep drawing into an ordinary 1280x720 pygame surface. Instead of
``pygame.display.flip()``, the presenter uploads that surface to a texture and
runs a short post-processing chain on the GPU:

    frame -> bright pass (1/4 size) -> blur H -> blur V -> composite -> screen

The composite adds the bloom back, a soft vignette and, optionally, a CRT look
(scanlines, slight curvature). The same shaders run on desktop OpenGL 3.3 and
on WebGL2 in the browser (pygbag), through zengl.

This is opt-in and experimental: when OpenGL is missing or fails, the app keeps
its software path.
"""

from __future__ import annotations

import struct
import time

import pygame

from ..config import IS_WEB

QUARTER = 4          # bloom works at a quarter of the frame size

# GLSL 3.30 and GLSL ES 3.00 differ only in the header for what we use.
HEADER = "#version 300 es\nprecision highp float;\n" if IS_WEB else "#version 330 core\n"

FULLSCREEN_VS = HEADER + """
out vec2 v_uv;
void main() {
    // one triangle that covers the screen, no vertex buffer needed
    vec2 p = vec2(float((gl_VertexID << 1) & 2), float(gl_VertexID & 2));
    v_uv = p;
    gl_Position = vec4(p * 2.0 - 1.0, 0.0, 1.0);
}
"""

# The frame texture holds pygame's rows top first, so the first passes flip v.
BRIGHT_FS = HEADER + """
uniform sampler2D Frame;
uniform vec2 texel;          // 1 / frame size
uniform float threshold;
in vec2 v_uv;
out vec4 out_color;

vec3 fetch(vec2 uv) {
    return texture(Frame, vec2(uv.x, 1.0 - uv.y)).SWIZZLE;
}

void main() {
    // average a 4x4 block with four bilinear taps, then keep what is bright
    vec3 c = fetch(v_uv + texel * vec2(-1.0, -1.0)) + fetch(v_uv + texel * vec2(1.0, -1.0))
           + fetch(v_uv + texel * vec2(-1.0, 1.0)) + fetch(v_uv + texel * vec2(1.0, 1.0));
    c *= 0.25;
    float lum = max(c.r, max(c.g, c.b));
    float k = smoothstep(threshold, threshold + 0.25, lum);
    out_color = vec4(c * k, 1.0);
}
"""

BLUR_FS = HEADER + """
uniform sampler2D Source;
uniform vec2 step_uv;        // one texel along the blur direction
in vec2 v_uv;
out vec4 out_color;

void main() {
    // 9-tap gaussian folded into 5 bilinear fetches
    vec3 c = texture(Source, v_uv).rgb * 0.2270270270;
    c += texture(Source, v_uv + step_uv * 1.3846153846).rgb * 0.3162162162;
    c += texture(Source, v_uv - step_uv * 1.3846153846).rgb * 0.3162162162;
    c += texture(Source, v_uv + step_uv * 3.2307692308).rgb * 0.0702702703;
    c += texture(Source, v_uv - step_uv * 3.2307692308).rgb * 0.0702702703;
    out_color = vec4(c, 1.0);
}
"""

COMPOSITE_FS = HEADER + """
uniform sampler2D Frame;
uniform sampler2D Bloom;
uniform float bloom;         // bloom strength
uniform float crt;           // 0 = off, 1 = full CRT look
uniform float vignette;
uniform vec2 size;           // frame size in pixels
in vec2 v_uv;
out vec4 out_color;

void main() {
    vec2 uv = v_uv;
    if (crt > 0.0) {
        // gentle barrel curve
        vec2 c = uv * 2.0 - 1.0;
        c *= 1.0 + crt * 0.045 * dot(c.yx, c.yx);
        uv = c * 0.5 + 0.5;
        if (uv.x < 0.0 || uv.x > 1.0 || uv.y < 0.0 || uv.y > 1.0) {
            out_color = vec4(0.0, 0.0, 0.0, 1.0);
            return;
        }
    }
    vec3 col = texture(Frame, vec2(uv.x, 1.0 - uv.y)).SWIZZLE;
    col += texture(Bloom, uv).rgb * bloom;
    if (crt > 0.0) {
        float line = 0.5 + 0.5 * cos(uv.y * size.y * 3.14159265);
        col *= 1.0 - crt * 0.22 * line;
        col *= 1.0 + crt * 0.08;
    }
    vec2 d = uv - 0.5;
    col *= 1.0 - vignette * dot(d, d) * 1.6;
    out_color = vec4(col, 1.0);
}
"""


def _swizzle(surf: pygame.Surface) -> str:
    """Channel order of the surface's raw bytes, as a GLSL swizzle onto RGB."""
    rmask, _gmask, bmask, _amask = surf.get_masks()
    if rmask == 0x000000FF and bmask == 0x00FF0000:
        return "rgb"
    if rmask == 0x00FF0000 and bmask == 0x000000FF:
        return "bgr"
    raise ValueError(f"unsupported pixel layout {surf.get_masks()}")


class GLPresenter:
    """Owns the OpenGL window and turns each software frame into the final image."""

    def __init__(self, size: tuple[int, int], *, window: bool = True, loader=None):
        import zengl

        self.size = w, h = size
        if window:
            pygame.display.set_mode(size, pygame.OPENGL | pygame.DOUBLEBUF)
        if loader is not None:
            zengl.init(loader)
        self.ctx = ctx = zengl.context()
        self.info = dict(ctx.info)
        # What the app draws into: a plain 32-bit surface, uploaded as raw bytes.
        self.surface = pygame.Surface(size, depth=32)
        if self.surface.get_pitch() != w * 4:
            raise ValueError("frame rows must be tightly packed")
        swz = _swizzle(self.surface)

        self.frame = ctx.image(size, "rgba8unorm")
        qs = (w // QUARTER, h // QUARTER)
        self.blur_a = ctx.image(qs, "rgba8unorm")
        self.blur_b = ctx.image(qs, "rgba8unorm")
        self.output = ctx.image(size, "rgba8unorm")

        def sampler(binding, image):
            return {"type": "sampler", "binding": binding, "image": image, "min_filter": "linear",
                    "mag_filter": "linear", "wrap_x": "clamp_to_edge", "wrap_y": "clamp_to_edge"}

        def pipeline(fs, inputs, target, uniforms):
            return ctx.pipeline(
                vertex_shader=FULLSCREEN_VS,
                fragment_shader=fs.replace("SWIZZLE", swz),
                layout=[{"name": name, "binding": i} for i, (name, _img) in enumerate(inputs)],
                resources=[sampler(i, img) for i, (_name, img) in enumerate(inputs)],
                uniforms=uniforms,
                framebuffer=[target],
                topology="triangles",
                vertex_count=3,
            )

        self.bright = pipeline(BRIGHT_FS, [("Frame", self.frame)], self.blur_a,
                               {"texel": (1.0 / w, 1.0 / h), "threshold": 0.62})
        self.blur_h = pipeline(BLUR_FS, [("Source", self.blur_a)], self.blur_b,
                               {"step_uv": (1.0 / qs[0], 0.0)})
        self.blur_v = pipeline(BLUR_FS, [("Source", self.blur_b)], self.blur_a,
                               {"step_uv": (0.0, 1.0 / qs[1])})
        self.composite = pipeline(COMPOSITE_FS, [("Frame", self.frame), ("Bloom", self.blur_a)], self.output,
                                  {"bloom": 0.9, "crt": 0.0, "vignette": 0.35, "size": (float(w), float(h))})
        self.window = window
        self.bloom_passes = True      # False: skip the bloom passes (composite only)
        self.timings = {"upload": 0.0, "gpu": 0.0, "flip": 0.0}

    def set(self, *, bloom: float | None = None, crt: float | None = None, vignette: float | None = None,
            threshold: float | None = None) -> None:
        """Change effect strengths at runtime."""
        for pipe, name, value in ((self.composite, "bloom", bloom), (self.composite, "crt", crt),
                                  (self.composite, "vignette", vignette), (self.bright, "threshold", threshold)):
            if value is not None:
                pipe.uniforms[name][:] = struct.pack("f", float(value))

    def present(self, surf: pygame.Surface | None = None) -> None:
        surf = surf or self.surface
        t0 = time.perf_counter()
        self.frame.write(surf.get_view("1"))
        t1 = time.perf_counter()
        self.ctx.new_frame()
        if self.bloom_passes:
            self.bright.render()
            self.blur_h.render()
            self.blur_v.render()
        self.composite.render()
        if self.window:
            self.output.blit()
        self.ctx.end_frame()
        t2 = time.perf_counter()
        if self.window:
            pygame.display.flip()
        t3 = time.perf_counter()
        tm = self.timings
        tm["upload"] += t1 - t0
        tm["gpu"] += t2 - t1
        tm["flip"] += t3 - t2

    def read(self) -> pygame.Surface:
        """The processed frame as a surface (tests and screenshots)."""
        raw = self.output.read()
        img = pygame.image.frombytes(bytes(raw), self.size, "RGBA")
        return pygame.transform.flip(img, False, True)
