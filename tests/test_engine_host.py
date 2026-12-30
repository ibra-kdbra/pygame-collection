"""The engine host: classic pygame scenes and engine scenes sharing one window."""

import os
from pathlib import Path

import numpy as np
import pytest

pytest.importorskip("moderngl")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from arcadium.core.scene import Scene  # noqa: E402
from arcadium.engine.frame import QUALITIES  # noqa: E402
from arcadium.engine.host import EngineScene, auto_quality, fit, legacy_post  # noqa: E402
from arcadium.engine.window import _prefer_nvidia  # noqa: E402

from .conftest import close_engine  # noqa: E402


@pytest.fixture()
def app():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    try:
        a = App(headless=True, audio=False, engine=True, storage=Storage(path=None))
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    a.engine.post = {"bloom": 0.0, "vignette": 0.0}
    a._fx_key = "hub"                          # keep the neutral preset while no game runs
    yield a
    close_engine(a)


class Paint(Scene):
    def __init__(self, app, color, rect=None):
        super().__init__(app)
        self.color, self.rect = color, rect

    def draw(self, surf):
        if self.rect is None:
            surf.fill(self.color)
        else:
            pygame.draw.rect(surf, self.color, self.rect)


class Dim(Paint):
    overlay = True


class Native(EngineScene):
    def __init__(self, app, color):
        super().__init__(app)
        self.color = color
        self.drawn = 0

    def draw_gpu(self, gfx):
        c = gfx.begin_ui()
        w, h = gfx.ui_size
        c.rect(0, 0, w, h, self.color)
        c.end()
        self.drawn += 1


def test_fit_letterboxes_and_maps_back():
    assert fit((1920, 1080), (1280, 720)) == (0, 0, 1920, 1080)
    x, y, w, h = fit((2560, 1080), (1280, 720))               # ultrawide: bars left and right
    assert (w, h) == (1920, 1080) and x == 320 and y == 0
    x, y, w, h = fit((1280, 1024), (1280, 720))               # 5:4: bars top and bottom
    assert (w, h) == (1280, 720) and y == 152


def test_presets_translate_to_engine_settings():
    p = legacy_post({"bloom": 0.6, "threshold": 0.6, "vignette": 0.3, "spread": 1.2})
    assert 0 < p["bloom"] < 0.2 and p["threshold"] == pytest.approx(0.6 ** 2.2) and p["vignette"] == 0.3


def test_classic_scene_shows_with_exact_colours(app):
    app.push(Paint(app, (200, 60, 30)), fade=False)
    app.step(2)
    img = app.engine.read()
    assert np.abs(img[360, 640].astype(int) - (200, 60, 30)).max() <= 2
    assert np.abs(img[5, 5].astype(int) - (200, 60, 30)).max() <= 2


def test_classic_overlay_blends_over_an_engine_scene(app):
    native = Native(app, (0, 0, 255))
    app.push(native, fade=False)
    app.push(Dim(app, (255, 0, 0), pygame.Rect(0, 0, 640, 720)), fade=False)
    app.step(2)
    img = app.engine.read().astype(int)
    assert native.drawn >= 1
    assert img[360, 320][0] > 240 and img[360, 320][2] < 10          # the overlay's half
    assert img[360, 960][2] > 240 and img[360, 960][0] < 10          # the engine scene shows through


def test_engine_scene_over_classic_scene_and_mouse_units(app):
    app.push(Paint(app, (0, 255, 0)), fade=False)
    app.step(1)
    assert app.input.map_pos((640, 360)) == pytest.approx((640, 360))      # classic frame units
    app.push(Native(app, (255, 255, 255)), fade=False)
    app.step(1)
    assert app.input.map_pos((640, 360)) == pytest.approx((960, 540))      # UI units (1080 tall)
    assert app.engine.read()[100, 100].min() > 240


def test_fade_blends_the_old_picture_into_the_new(app):
    app.push(Paint(app, (255, 255, 255)), fade=False)
    app.step(1)
    app.push(Paint(app, (0, 0, 0)), fade=True)
    app.step(1)
    mid = int(app.engine.read()[360, 640, 0])
    app.step(40)
    end = int(app.engine.read()[360, 640, 0])
    assert mid > 100 and end < 5


def test_snapshot_and_classic_overlays_work(app):
    app.push(Paint(app, (10, 120, 220)), fade=False)
    app.step(1)
    snap = app.snapshot()
    assert snap.get_size() == (1280, 720)
    assert abs(snap.get_at((640, 360))[2] - 220) <= 3


def test_a_real_game_runs_in_the_engine_window(app):
    from arcadium.games.base import by_id
    from arcadium.hub.routes import role

    app.launch(by_id("noughts"), None)
    while role(app.top) == "help":
        app.pop()
    app.step(20)
    img = app.engine.read()
    assert img.std() > 5                                      # a real picture, not a blank window
    assert app.current_game is app.top


def test_graphics_quality_shrinks_the_3d_picture_but_not_the_window(app):
    host = app.engine
    host.window._size = (1920, 1080)
    host.window._offscreen = host.ctx.framebuffer(color_attachments=[host.ctx.texture((1920, 1080), 4)])
    app.set_quality("low")
    frame = host.gfx.frame(4)
    assert frame.size == (1067, 600) and frame.msaa == 2 and app.settings["graphics"] == "low"
    assert host.gfx.frame(0).size == (1920, 1080)                   # flat pictures stay sharp
    frame.post.update(tonemap="none", bloom=0.0, vignette=0.0)
    frame.begin((1.0, 0.0, 0.0))
    frame.end(host.window.screen)
    img = host.read()
    assert (img[[0, 0, -1, -1], [0, -1, 0, -1], 0] > 250).all()     # scaled up over the whole window
    app.set_quality("high")
    assert host.gfx.frame(4).size == (1920, 1080)
    app.set_quality("nonsense")                                     # an edited save file: chosen by the card instead
    assert host.quality in (QUALITIES["low"], QUALITIES["high"])


def test_quality_is_chosen_by_the_kind_of_graphics_card():
    for name in ("Mesa Intel(R) UHD Graphics (CML GT2)", "llvmpipe (LLVM 21)", "AMD Radeon Graphics (radeonsi, renoir)"):
        assert auto_quality(name) == "low"
    for name in ("NVIDIA GeForce RTX 2060/PCIe/SSE2", "AMD Radeon RX 6700 XT", "Mesa Intel(R) Arc(tm) A770 Graphics"):
        assert auto_quality(name) == "high"


def test_a_laptop_with_two_cards_uses_the_nvidia_one(tmp_path, monkeypatch):
    keys = ("__NV_PRIME_RENDER_OFFLOAD", "__GLX_VENDOR_LIBRARY_NAME")
    monkeypatch.setattr("sys.platform", "linux")
    driver = tmp_path / "version"
    driver.write_text("NVRM")

    def chosen(cards, **env):
        drm = tmp_path / "-".join(cards)
        for i, vendor in enumerate(cards):
            (drm / f"card{i}" / "device").mkdir(parents=True, exist_ok=True)
            (drm / f"card{i}" / "device" / "vendor").write_text(vendor + "\n")
        with monkeypatch.context() as m:
            for k in keys:
                m.setenv(k, "")             # so that the context puts back whatever was there
                m.delenv(k)
            for k, v in env.items():
                m.setenv(k, v)
            _prefer_nvidia(drm, driver)
            return os.environ.get(keys[0])

    assert chosen(["0x10de", "0x8086"]) == "1"
    assert chosen(["0x10de"]) is None
    assert chosen(["0x10de", "0x8086"], __NV_PRIME_RENDER_OFFLOAD="0") == "0"


def test_tools_that_take_pictures_draw_them_at_high_quality():
    """Where the processor draws them, the setting would choose Low by itself."""
    tools = Path(__file__).resolve().parents[1] / "tools"
    takers = [p for p in tools.glob("*_shots.py") if "engine=True" in p.read_text(encoding="utf-8")]
    assert len(takers) >= 9
    assert [p.name for p in takers if 'app.engine.set_quality("high")' not in p.read_text(encoding="utf-8")] == []


def test_games_played_long_ago_leave_the_graphics_card(app):
    gone = []

    class Thing:
        def __init__(self, name):
            self.name = name

        def release(self):
            gone.append(self.name)

    host = app.engine
    for game in ("a", "b", "c", "d"):
        for part in ("art", "renderer"):
            host.shared(f"{game}.{part}", lambda _ctx, n=f"{game}.{part}": Thing(n))
        host.keep_games(game, {"a", game})                    # the first one still stands underneath
    assert gone == ["b.renderer", "b.art"]
    host.keep_games("c", {"c"})                               # back to the one before: it is still there
    assert gone == ["b.renderer", "b.art", "a.renderer", "a.art"] and "c.art" in host._shared and "d.art" in host._shared
    host.shared("icons")
    host.keep_games("e", {"e"})
    assert "icons" in host._shared and "d.art" not in host._shared
