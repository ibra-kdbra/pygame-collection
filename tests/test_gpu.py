"""GPU presenter: runs only where zengl and a headless OpenGL driver exist."""

import pytest

pygame = pytest.importorskip("pygame")
zengl = pytest.importorskip("zengl")
glcontext = pytest.importorskip("glcontext")

from arcadium.gfx import gpu as gpumod  # noqa: E402
from arcadium.gfx.gpu import GLPresenter, fit  # noqa: E402

SIZE = (1280, 720)
OFF = {"bloom": 0.0, "crt": 0.0, "vignette": 0.0, "aberration": 0.0}


@pytest.fixture(scope="module")
def gpu():
    try:
        egl = glcontext.get_backend_by_name("egl")(glversion=330, mode="standalone")
        loader = zengl.loader()
        loader.extra = egl
    except Exception as exc:  # noqa: BLE001 - no headless GL here
        pytest.skip(f"no headless OpenGL: {exc}")
    return GLPresenter(SIZE, window=False, loader=loader)


def _shot(gpu, fill, rects=(), **fx):
    gpu.waves.clear()
    gpu.kick = 0.0
    gpu.set(**{**OFF, **fx})
    gpu.surface.fill(fill)
    for color, rect in rects:
        gpu.surface.fill(color, rect)
    gpu.present()
    return gpu.read()


def lum(c):
    return sum(c[:3])


def test_frame_passes_through_unchanged_with_effects_off(gpu):
    out = _shot(gpu, (20, 30, 40), [((255, 0, 0), (0, 0, 64, 64)), ((0, 0, 255), (1216, 656, 64, 64))])
    # colours keep their channels and the image keeps its orientation
    assert out.get_at((10, 10))[:3] == (255, 0, 0)
    assert out.get_at((1270, 710))[:3] == (0, 0, 255)
    assert out.get_at((640, 360))[:3] == (20, 30, 40)


def test_bloom_spreads_light_around_bright_shapes_only(gpu):
    rect = ((40, 230, 255), (600, 330, 80, 60))
    plain = _shot(gpu, (10, 10, 14), [rect])
    glow = _shot(gpu, (10, 10, 14), [rect], bloom=1.0, spread=1.3)
    for near in ((640, 306), (572, 360), (640, 414)):          # about 25 px outside the block
        assert lum(glow.get_at(near)) > lum(plain.get_at(near)) + 25, near
    assert abs(lum(glow.get_at((100, 100))) - lum(plain.get_at((100, 100)))) <= 3


def test_neon_glows_more_than_white_text(gpu):
    near = (640, 318)
    neon = _shot(gpu, (10, 10, 14), [((40, 230, 255), (600, 330, 80, 60))], bloom=1.0, white=0.2)
    white = _shot(gpu, (10, 10, 14), [((255, 255, 255), (600, 330, 80, 60))], bloom=1.0, white=0.2)
    assert lum(neon.get_at(near)) > lum(white.get_at(near)) + 15


def test_crt_curves_the_corners_to_black(gpu):
    out = _shot(gpu, (200, 200, 200), crt=1.0)
    assert out.get_at((1, 1))[:3] == (0, 0, 0)
    assert lum(out.get_at((640, 360))) > 300


def test_shockwave_bends_the_picture_then_fades(gpu):
    stripes = [((255, 255, 255), (x, 0, 4, 720)) for x in range(0, 1280, 16)]
    still = _shot(gpu, (0, 0, 0), stripes)
    gpu.shockwave(640, 360, 2.0)
    gpu.update(0.12)
    gpu.present()
    moved = gpu.read()
    diff = sum(1 for x in range(500, 780, 2) if still.get_at((x, 300))[:3] != moved.get_at((x, 300))[:3])
    assert diff > 10
    for _ in range(60):
        gpu.update(1 / 60)
    assert not gpu.waves


def test_jolt_splits_colour_channels_and_fades(gpu):
    white_box = [((255, 255, 255), (1100, 300, 40, 120))]
    _shot(gpu, (0, 0, 0), white_box)
    gpu.jolt(6.0)
    gpu.present()
    split = gpu.read()
    edge = [split.get_at((x, 360))[:3] for x in range(1092, 1150)]
    assert any(c[0] != c[2] for c in edge)                  # red and blue no longer line up
    for _ in range(40):
        gpu.update(1 / 60)
    assert gpu.kick == 0.0


def test_presets_ease_in(gpu):
    gpu.apply({"bloom": 0.0}, instant=True)
    gpu.apply({"bloom": 1.0, "tint": (1.0, 0.5, 0.5)})
    gpu.update(1 / 60)
    assert 0.0 < gpu.current["bloom"] < 0.5
    for _ in range(120):
        gpu.update(1 / 60)
    assert gpu.current["bloom"] == pytest.approx(1.0, abs=0.01)
    assert gpu.current["tint"][1] == pytest.approx(0.5, abs=0.01)


def test_letterbox_and_mouse_mapping():
    assert fit((1280, 720), SIZE) == (0, 0, 1280, 720)
    assert fit((1920, 1080), SIZE) == (0, 0, 1920, 1080)
    assert fit((1600, 720), SIZE) == (160, 0, 1280, 720)       # bars left and right
    assert fit((1280, 900), SIZE) == (0, 90, 1280, 720)        # bars top and bottom


def test_defaults_cover_every_uniform():
    for name in ("bloom", "threshold", "white", "spread", "vignette", "crt", "exposure", "contrast",
                 "saturation", "tint", "aberration"):
        assert name in gpumod.DEFAULT_FX


def test_present_cost_is_recorded(gpu):
    for k in gpu.timings:
        gpu.timings[k] = 0.0
    gpu.present()
    assert gpu.timings["upload"] > 0 and gpu.timings["gpu"] > 0
