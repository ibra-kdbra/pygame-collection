"""GPU presenter (experimental): runs only where zengl and a headless OpenGL driver exist."""

import pytest

pygame = pytest.importorskip("pygame")
zengl = pytest.importorskip("zengl")
glcontext = pytest.importorskip("glcontext")

from arcadium.gfx.gpu import GLPresenter  # noqa: E402

SIZE = (1280, 720)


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
    gpu.set(**{"bloom": 0.0, "crt": 0.0, "vignette": 0.0, **fx})
    gpu.surface.fill(fill)
    for color, rect in rects:
        gpu.surface.fill(color, rect)
    gpu.present()
    return gpu.read()


def test_frame_passes_through_unchanged_with_effects_off(gpu):
    out = _shot(gpu, (20, 30, 40), [((255, 0, 0), (0, 0, 64, 64)), ((0, 0, 255), (1216, 656, 64, 64))])
    # colours keep their channels and the image keeps its orientation
    assert out.get_at((10, 10))[:3] == (255, 0, 0)
    assert out.get_at((1270, 710))[:3] == (0, 0, 255)
    assert out.get_at((640, 360))[:3] == (20, 30, 40)


def test_bloom_spills_light_around_bright_shapes_only(gpu):
    rect = ((255, 255, 255), (600, 330, 80, 60))
    plain = _shot(gpu, (10, 10, 14), [rect])
    glow = _shot(gpu, (10, 10, 14), [rect], bloom=1.0)
    near = (640, 322)                                   # just above the white block
    assert sum(glow.get_at(near)[:3]) > sum(plain.get_at(near)[:3]) + 30
    far = (100, 100)
    assert abs(sum(glow.get_at(far)[:3]) - sum(plain.get_at(far)[:3])) <= 3


def test_crt_curves_the_corners_to_black(gpu):
    out = _shot(gpu, (200, 200, 200), crt=1.0)
    assert out.get_at((1, 1))[:3] == (0, 0, 0)
    assert sum(out.get_at((640, 360))[:3]) > 300


def test_present_cost_is_recorded(gpu):
    for k in gpu.timings:
        gpu.timings[k] = 0.0
    gpu.present()
    assert gpu.timings["upload"] > 0 and gpu.timings["gpu"] > 0
