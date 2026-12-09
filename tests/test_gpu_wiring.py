"""GPU effects wiring that needs no OpenGL: presets, game hooks, input mapping and settings."""

import pygame

from arcadium.core.input import Input
from arcadium.games.base import by_id, discover
from arcadium.gfx import fx
from arcadium.gfx.gpu import CATEGORY_FX, DEFAULT_FX, HUB_FX, preset_for


class FakeGPU:
    """Records what the app and games ask of the presenter."""

    def __init__(self):
        self.waves = []
        self.kick = 0.0
        self.applied = []
        self.jolts = []

    def shockwave(self, x, y, strength=1.0, duration=0.7):
        self.waves.append((x, y, strength))

    def jolt(self, amount):
        self.jolts.append(amount)

    def apply(self, preset, instant=False):
        self.applied.append(dict(preset))

    def update(self, dt):
        pass


def test_every_preset_uses_known_settings():
    for name, preset in [("hub", HUB_FX), *CATEGORY_FX.items()]:
        assert set(preset) <= set(DEFAULT_FX), name
    for info in discover():
        assert set(info.post_fx) <= set(DEFAULT_FX), info.id
        merged = preset_for(info)
        assert 0.0 <= merged.get("bloom", DEFAULT_FX["bloom"]) <= 1.5, info.id


def test_game_preset_overrides_its_category():
    info = by_id("patience")
    assert preset_for(info)["bloom"] == info.post_fx["bloom"]
    assert preset_for(None) == HUB_FX
    plain = next(i for i in discover() if not i.post_fx)
    assert preset_for(plain) == CATEGORY_FX.get(plain.category, {})


def _game(app, gid="orbit_dash"):
    info = by_id(gid)
    app.launch(info, info.modes[info.default_mode] if info.modes else None)
    app.step(3)
    return app.current_game


def test_shockwave_is_a_no_op_without_the_gpu(app):
    game = _game(app)
    assert app.gpu is None
    game.shockwave(100, 100)                     # must not fail


def test_shockwave_reaches_the_gpu_unless_motion_is_reduced(app):
    game = _game(app)
    app.gpu = FakeGPU()
    try:
        game.shockwave(320, 200, 1.5)
        assert app.gpu.waves == [(320, 200, 1.5)]
        app.settings["reduced_motion"] = True
        game.shockwave(10, 10)
        assert len(app.gpu.waves) == 1
    finally:
        app.settings["reduced_motion"] = False
        app.gpu = None


def test_shake_becomes_a_chromatic_jolt_and_presets_follow_the_scene(app):
    game = _game(app, "neon_highway")
    gpu = app.gpu = FakeGPU()
    app._fx_key = None
    try:
        game.shake.add(0.8)
        app._update_gpu(1 / 60)
        assert gpu.jolts and gpu.jolts[-1] > 1.0
        assert gpu.applied[-1]["bloom"] == by_id("neon_highway").post_fx["bloom"]
        app.settings["crt"] = True
        app._update_gpu(1 / 60)
        assert gpu.applied[-1]["crt"] >= 0.8
    finally:
        app.settings["crt"] = False
        app.gpu = None


def test_mouse_positions_are_mapped_for_the_gl_window():
    inp = Input()
    inp.map_pos = lambda p: ((p[0] - 160) * 0.5, p[1] * 0.5)      # a letterboxed, doubled window
    inp.begin_frame()
    inp.process(pygame.event.Event(pygame.MOUSEMOTION, pos=(1440, 720), rel=(20, 10), buttons=(0, 0, 0)))
    assert inp.mouse_pos == (640, 360)
    assert inp.mouse_rel == (10, 5)
    inp.process(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(160, 0), button=1))
    assert inp.mouse_pos == (0, 0)


def test_gpu_setting_defaults_off_and_headless_never_asks_for_it(app):
    assert app.settings["gpu"] is False
    app.settings["gpu"] = True
    try:
        assert app._gpu_wanted() is False        # headless app: no window, no GPU
    finally:
        app.settings["gpu"] = False


def test_backgrounds_leave_the_vignette_to_the_gpu():
    ambient = fx.Ambient()
    surf = pygame.Surface((1280, 720))
    try:
        fx.GPU["vignette"] = False
        ambient.draw(surf)
        with_vignette = surf.get_at((2, 2))
        fx.GPU["vignette"] = True
        ambient.draw(surf)
        without = surf.get_at((2, 2))
    finally:
        fx.GPU["vignette"] = False
    assert sum(without[:3]) > sum(with_vignette[:3])


def test_recorded_3d_replays_in_software_off_the_gpu_frame():
    """With a GPU around, a renderer flushing onto another surface (a thumbnail) still draws it."""
    from arcadium.gfx import three

    class Taker:
        can_draw_3d = True
        surface = pygame.Surface((8, 8))

        def draw_3d(self, *a):
            raise AssertionError("must not be asked for a surface that is not its frame")

    def draw(gpu):
        three.GPU = gpu
        try:
            r = three.Renderer(fog=(theme_bg := (10, 10, 14), 5, 30))
            r.begin(three.Camera((0, 2, -6)).look_at((0, 0, 0)))
            r.add(three.box(2, 1, 2, (200, 120, 40)), pos=(0, 0, 0), rot=(0.4, 0, 0), outline=(255, 255, 255))
            r.add_line((-3, 0, 0), (3, 0, 0), (90, 200, 255), 3)
            r.add_shadow((0, 0, 0), 1.2)
            out = pygame.Surface((1280, 720))
            out.fill(theme_bg)
            r.flush(out)
            return out
        finally:
            three.GPU = None

    plain, replayed = draw(None), draw(Taker())
    assert pygame.image.tobytes(plain, "RGB") == pygame.image.tobytes(replayed, "RGB")
