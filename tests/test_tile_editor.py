"""The embeddable level editor: painting, undo/redo, resizing, testing, fuzzing."""

import random

import pygame

from arcadium.core.scene import Scene
from arcadium.core.tilemap import PLATFORM, TileMap
from arcadium.gfx import theme
from arcadium.ui.tile_editor import VIEW, PaletteItem, TileEditor

from .conftest import post_random_input


def _drawer(surf, v, rect, c, r, tm):
    colour = {1: (90, 160, 90), 2: (160, 130, 80), 3: (200, 60, 60)}.get(v, (120, 120, 120))
    pygame.draw.rect(surf, colour, rect.inflate(-2, -2), border_radius=4)


def _entity(surf, kind, rect):
    pygame.draw.circle(surf, theme.AMBER if kind == "coin" else theme.CYAN, rect.center, rect.w // 3)


class EditorScene(Scene):
    def __init__(self, app):
        super().__init__(app)
        self.map = TileMap(40, 14, 32, {2: PLATFORM})
        for c in range(40):
            self.map.set(c, 13, 1)
        self.map.set_drawer(_drawer)
        self.tests = []
        self.changes = 0
        palette = [PaletteItem("Ground", 1), PaletteItem("Ledge", 2), PaletteItem("Spikes", 3),
                   PaletteItem("Start", entity="start", unique=True), PaletteItem("Coin", entity="coin")]
        self.editor = TileEditor(app, self.map, palette, title="Test", on_test=self.tests.append,
                                 on_change=self._changed, draw_entity=_entity,
                                 validate=lambda m: None if m.find("start") else "Place a start point")

    def _changed(self, m):
        self.changes += 1

    def update(self, dt):
        super().update(dt)
        self.editor.update(dt)

    def draw(self, surf):
        surf.fill(theme.BG)
        self.editor.draw(surf)


def _key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def _click(pos, button=1):
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(1, 1), buttons=(0, 0, 0), touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button, touch=False))


def _release(pos, button=1):
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=button, touch=False))


def test_keyboard_editing_undo_redo_and_test(app):
    scene = EditorScene(app)
    app.push(scene, fade=False)
    app.step(2)
    ed = scene.editor
    c, r = ed.cursor
    assert scene.map.get(c, r) == 0
    _key(pygame.K_SPACE)
    app.step(2)
    assert scene.map.get(c, r) == 1
    _key(pygame.K_u)
    app.step(2)
    assert scene.map.get(c, r) == 0
    _key(pygame.K_y)
    app.step(2)
    assert scene.map.get(c, r) == 1
    _key(pygame.K_t)  # no start point yet: refused with a hint
    app.step(2)
    assert not scene.tests
    _key(pygame.K_4)
    _key(pygame.K_RIGHT)
    app.step(2)
    _key(pygame.K_SPACE)
    app.step(2)
    assert scene.map.find("start")
    _key(pygame.K_t)
    app.step(2)
    assert scene.tests and scene.changes >= 1


def test_mouse_painting_resize_and_zoom(app):
    scene = EditorScene(app)
    app.push(scene, fade=False)
    app.step(2)
    ed = scene.editor
    rect = ed.cell_screen_rect(5, 8)
    _click(rect.center)
    app.step(2)
    for dx in range(1, 6):
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(rect.centerx + dx * 32, rect.centery),
                                             rel=(32, 0), buttons=(1, 0, 0), touch=False))
        app.step(1)
    _release(rect.center)
    app.step(2)
    assert all(scene.map.get(c, 8) == 1 for c in range(5, 11))
    assert len(ed.undo_stack) == 1  # one drag = one undo step
    cols = scene.map.cols
    ed.resize(4, 2)
    assert scene.map.cols == cols + 4 and scene.map.get(5, 10) == 1  # content moves down with new rows
    ed.set_zoom(2)
    app.step(3)
    ed.set_zoom(0)
    app.step(3)


def test_editor_survives_fuzzed_input(app):
    scene = EditorScene(app)
    app.push(scene, fade=False)
    rng = random.Random(7)
    for i in range(500):
        post_random_input(rng)
        if i % 50 == 0:
            pos = (rng.randint(VIEW.x, VIEW.right), rng.randint(VIEW.y, VIEW.bottom))
            pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=rng.choice((-1, 1)), flipped=False,
                                                 precise_x=0.0, precise_y=1.0, touch=False))
            _click(pos, 2)
        app.step(1)
    assert scene.map.cols >= 12


def test_slot_picker_pick_and_delete(app):
    from arcadium.core.tilemap import LevelError
    from arcadium.ui.tile_editor import SlotPicker

    good = TileMap(20, 10)
    good.set(1, 9, 1)

    def load(data):
        try:
            return TileMap.from_dict(data, allowed_tiles={1, 2, 3})
        except LevelError:
            return None

    store = {"slot1": good.to_dict(), "slot2": {"cols": "bad"}}
    picks = []

    class PickScene(Scene):
        def __init__(self, a):
            super().__init__(a)
            self.picker = SlotPicker(a, store, load, lambda name, m: picks.append((name, m)), title="My levels",
                                     action="Play", allow_empty=False, colors={1: (200, 200, 200)})

        def update(self, dt):
            super().update(dt)
            self.picker.update(dt)

        def draw(self, surf):
            surf.fill(theme.BG)
            self.picker.draw(surf)

    scene = PickScene(app)
    app.push(scene, fade=False)
    app.step(2)
    assert scene.picker._maps["slot2"] is None  # invalid data is ignored, not trusted
    _key(pygame.K_RETURN)
    app.step(2)
    assert picks and picks[0][0] == "slot1" and picks[0][1].get(1, 9) == 1
    _key(pygame.K_RIGHT)
    _key(pygame.K_RETURN)
    app.step(2)
    assert len(picks) == 1  # empty slot refused when empties are not allowed
    _click(scene.picker.card_rect(0).center)
    app.step(2)
    assert len(picks) == 2
