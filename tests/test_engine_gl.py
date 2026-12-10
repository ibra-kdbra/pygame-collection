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


# --------------------------------------------------------------------------- 2D canvas

@pytest.fixture(scope="module")
def canvas(win):
    from arcadium.engine.canvas import Canvas

    cv = Canvas(win.ctx)
    yield cv
    cv.release()


def _ui(win, canvas, draw):
    """Draw on the final image (sRGB) over a black background and read it back."""
    win.screen.use()
    win.screen.clear(0.0, 0.0, 0.0, 1.0)
    canvas.begin(win.screen, SIZE, linear=False)
    draw(canvas)
    canvas.end()
    data = win.read()
    return lambda x, y: tuple(data[(y * SIZE[0] + x) * 3:(y * SIZE[0] + x) * 3 + 3])


def test_rect_colours_are_exact_and_edges_antialiased(win, canvas):
    px = _ui(win, canvas, lambda c: c.rect(100.5, 100, 200, 100, (255, 122, 84)))
    assert px(200, 150) == (255, 122, 84)
    assert px(50, 50) == (0, 0, 0)
    edge = px(100, 150)                           # the half-covered column
    assert 90 < edge[0] < 170


def test_rounded_corners_and_borders(win, canvas):
    px = _ui(win, canvas, lambda c: c.rect(100, 100, 200, 100, (0, 0, 0, 0), radius=40, border=4,
                                           border_color=(255, 255, 255)))
    assert px(101, 101) == (0, 0, 0)              # cut-off corner
    assert px(200, 101)[0] > 240                  # top border
    assert px(200, 150) == (0, 0, 0)              # transparent fill


def test_text_lands_where_measured(win, canvas):
    from arcadium.engine.text import font_data

    size = 40
    width = font_data("bold").measure("Arcadium", size)
    px = _ui(win, canvas, lambda c: c.text("Arcadium", 50, 200, size, (255, 255, 255), weight="bold"))
    lit = [x for x in range(0, 640) if any(px(x, y)[0] > 128 for y in range(170, 202))]
    assert lit and abs(lit[0] - 50) <= 4 and abs(lit[-1] - (50 + width)) <= 6
    assert all(px(x, 215)[0] == 0 for x in range(0, 640, 3))      # nothing below the baseline here


def test_transform_scales_layouts(win, canvas):
    def draw(c):
        with c.transform(offset=(10, 10), scale=2.0):
            c.rect(10, 10, 50, 20, (0, 255, 0))      # lands at 30..130 x 30..70
    px = _ui(win, canvas, draw)
    assert px(80, 50) == (0, 255, 0) and px(25, 50) == (0, 0, 0) and px(135, 50) == (0, 0, 0)


def test_clip_limits_drawing(win, canvas):
    def draw(c):
        with c.clip(0, 0, 200, 360):
            c.rect(0, 0, 640, 360, (0, 0, 255))
    px = _ui(win, canvas, draw)
    assert px(100, 100) == (0, 0, 255) and px(300, 100) == (0, 0, 0)


def test_linear_canvas_glows_through_the_frame(win, canvas):
    frame = Frame(win.ctx, SIZE)
    frame.post["vignette"] = 0.0
    frame.begin()
    canvas.begin(frame.scene_fbo, SIZE, linear=True)
    canvas.circle(320, 180, 20, (60, 200, 255), intensity=12.0)
    canvas.end()
    frame.end(win.screen)
    data = win.read()
    at = lambda x, y: tuple(data[(y * SIZE[0] + x) * 3:(y * SIZE[0] + x) * 3 + 3])  # noqa: E731
    assert sum(at(320, 180)) > 600 and sum(at(320 + 34, 180)) > 40
    frame.release()
