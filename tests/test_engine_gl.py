"""Arcadium Engine rendering, checked offscreen (skips without moderngl or a headless OpenGL 4.3 context)."""

import pytest

moderngl = pytest.importorskip("moderngl")

from arcadium.engine import Frame, Window  # noqa: E402
from arcadium.engine.frame import FULLSCREEN_VS, VERSION  # noqa: E402

SIZE = (640, 360)


@pytest.fixture(scope="module")
def win():
    try:
        return Window(SIZE, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")


def _draw(win, frame, body: str, **post):
    """Fill the HDR scene with ``body`` (GLSL computing vec3 c from vec2 p) and run the post chain."""
    prog = win.ctx.program(vertex_shader=FULLSCREEN_VS, fragment_shader=VERSION + """
        in vec2 v_uv; out vec4 out_color; uniform vec2 size;
        void main() { vec2 p = v_uv * size; vec3 c = vec3(0.0); """ + body + """ out_color = vec4(c, 1.0); }""")
    prog["size"].value = SIZE
    vao = win.ctx.vertex_array(prog, [])
    frame.post.update({"vignette": 0.0, **post})
    frame.begin()
    vao.render(vertices=3)
    frame.end(win.screen)
    data = win.read()
    vao.release()
    prog.release()
    return lambda x, y: tuple(data[(y * SIZE[0] + x) * 3:(y * SIZE[0] + x) * 3 + 3])


def test_window_reports_a_core_43_context(win):
    assert win.ctx.version_code >= 430
    assert win.size == SIZE


def test_bright_light_blooms_and_white_does_not(win):
    frame = Frame(win.ctx, SIZE)
    disc = "if (length(p - vec2(160.0, 180.0)) < 20.0) c = vec3(0.3, 0.8, 1.0) * K;"
    glow = _draw(win, frame, disc.replace("K", "20.0"))
    plain = _draw(win, frame, disc.replace("K", "1.0"))
    outside = (160 + 34, 180)                       # 14 px outside the disc
    assert sum(glow(*outside)) > sum(plain(*outside)) + 30
    assert sum(plain(*outside)) < 15                # white-level light stays put
    assert sum(glow(600, 20)) < 15                  # far corners stay dark
    frame.release()


def test_tone_mapping_keeps_highlights_in_range_and_dark_stays_dark(win):
    frame = Frame(win.ctx, SIZE)
    px = _draw(win, frame, "c = vec3(p.x / 640.0 * 50.0);", bloom=0.0)
    left, mid, right = px(0, 180), px(320, 180), px(635, 180)      # linear 0.04, 25, 50
    assert left[0] < 70 and 230 < mid[0] <= 255 and right[0] >= 245
    assert left[0] < mid[0] <= right[0]
    frame.release()


def test_resizing_rebuilds_the_targets(win):
    frame = Frame(win.ctx, SIZE)
    frame.resize((320, 200))
    assert frame.size == (320, 200) and frame.color.size == (320, 200)
    assert frame.downs[0].size == (160, 100)
    frame.resize(SIZE)
    assert frame.color.size == SIZE
    frame.release()
