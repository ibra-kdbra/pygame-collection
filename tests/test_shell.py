"""The launcher (engine shell): choosing, finding, Play, the menu, and the lights that come on."""

import os

import pytest

pytest.importorskip("moderngl")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from arcadium.core import input as pads  # noqa: E402

from .conftest import close_engine  # noqa: E402


def key(k, text=""):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=text, scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode=text, scancode=0))


def write(text):
    for ch in text:
        key(ord(ch), ch)
        pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text=ch))


def pad(button):
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, button=button, instance_id=0))
    pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONUP, button=button, instance_id=0))


@pytest.fixture()
def shell():
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.shell.home import ShellHome

    try:
        app = App(headless=True, audio=False, engine=True, storage=Storage(memory=True))
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    home = ShellHome(app)
    app.push(home, fade=False)
    app.step(2)
    yield app, home
    close_engine(app)


def test_the_launcher_and_its_panels_are_silent(shell, monkeypatch):
    app, home = shell
    heard = []
    monkeypatch.setattr(app.audio, "play", lambda name, *a, **k: heard.append(name))
    for k in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_UP, pygame.K_LEFT):
        key(k)
        app.step(3)
    for x in range(100, 1200, 90):
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(x, 500), rel=(9, 0), buttons=(0, 0, 0), touch=False))
        app.step(1)
    home.cycle_mode()
    home.toggle_fav()
    for open_panel in (home.open_menu, home.open_settings, home.open_daily, home.open_profile, home.open_help):
        open_panel()
        app.step(30)
        for k in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_LEFT, pygame.K_ESCAPE):
            key(k)
            app.step(30)
    assert app.top is home and heard == []


def test_every_game_is_in_the_row_once_kind_by_kind(shell):
    from arcadium.games.base import discover

    _app, home = shell
    assert sorted(home.spots) == sorted(g.id for g in discover())
    assert len([1 for a, b in zip(home.kinds, home.kinds[1:], strict=False) if a != b]) == len(set(home.kinds)) - 1


def test_it_opens_at_the_game_played_last(shell):
    from arcadium.shell.home import ShellHome

    app, _home = shell
    app.storage.game("patience")["last"] = 50
    assert ShellHome(app).current.id == "patience"


def test_arrows_walk_the_row_the_stage_and_the_menu(shell):
    from arcadium.hub.routes import role

    app, home = shell
    home.select(home.games[0].id)

    def press(k):
        key(k)
        app.step(1)

    press(pygame.K_RIGHT)
    assert home.at == 1
    press(pygame.K_LEFT)
    press(pygame.K_LEFT)
    assert home.at == len(home.games) - 1                # round the end
    press(pygame.K_PAGEDOWN)
    assert home.at == 0
    press(pygame.K_PAGEDOWN)
    assert home.kinds[home.at] != home.kinds[0] == home.kinds[home.at - 1]
    press(pygame.K_UP)
    assert home.zone == "stage"
    press(pygame.K_UP)
    assert home.zone == "menu"
    press(pygame.K_RETURN)
    assert role(app.top) == "menu"


def test_the_menu_opens_what_is_not_a_game(shell):
    from arcadium.hub.routes import role

    app, home = shell
    for line, what in enumerate(("daily", "profile", "profile", "settings", "confirm")):
        key(pygame.K_ESCAPE)
        app.step(25)
        assert role(app.top) == "menu"
        for _ in range(line):
            key(pygame.K_DOWN)
            app.step(1)
        key(pygame.K_RETURN)
        app.step(20)
        assert role(app.top) == what
        key(pygame.K_ESCAPE)                         # back is one step: to the menu it was opened from
        app.step(25)
        assert role(app.top) == "menu"
        key(pygame.K_ESCAPE)
        app.step(25)
        assert app.top is home
    pad(pads.PAD_START)
    app.step(25)
    pad(pads.PAD_START)
    app.step(20)
    assert app.top is home


def test_everything_can_be_reached_with_a_gamepad(shell):
    from arcadium.hub.routes import role

    app, home = shell
    home.select("four_up")
    before = home.mode(home.current)
    pad(pads.PAD_Y)
    pad(pads.PAD_X)
    app.step(1)
    app.step(1)
    assert app.storage.is_favorite("four_up") or home.mode(home.current) != before
    for button, what in ((pads.PAD_START, "menu"), (pads.PAD_BACK, "daily"), (pads.PAD_LS, "profile"), (pads.PAD_RS, "help")):
        pad(button)
        app.step(30)
        assert role(app.top) == what
        app.pop()
        app.step(2)


def test_enter_plays_once_the_picture_has_come_closer_and_twice_at_once(shell):
    app, home = shell
    home.select("four_up")
    key(pygame.K_RETURN)
    app.step(10)
    assert home.playing and app.current_game is None
    app.step(50)
    assert app.current_game.info.id == "four_up"
    app.back_to_hub()
    app.step(3)
    assert app.top is home and home.lift == 0
    key(pygame.K_RETURN)
    app.step(3)
    key(pygame.K_RETURN)
    app.step(2)
    assert app.current_game is not None


def test_escape_calls_play_off_and_calm_motion_does_not_wait(shell):
    app, home = shell
    key(pygame.K_RETURN)
    app.step(5)
    key(pygame.K_ESCAPE)
    app.step(60)
    assert app.top is home and not home.playing and home.lift == 0
    app.settings["reduced_motion"] = True
    key(pygame.K_RETURN)
    app.step(1)
    assert app.current_game is not None


def test_letters_find_a_game_by_name(shell):
    app, home = shell
    write("sky")                                       # with the letters that move in the games
    app.step(1)
    assert {home.games[i].title for i in home.found()} == {"Sky Ace", "Skyline Stack"}
    assert home.at in home.found() and home.row() == home.found()
    first = home.at
    key(pygame.K_RIGHT)
    app.step(1)
    assert home.at in home.found() and home.at != first
    key(pygame.K_ESCAPE)
    app.step(1)
    assert home.query == "" and app.top is home
    write("wads")
    app.step(1)
    assert home.query == "wads" and home.found() == []
    key(pygame.K_RETURN)                               # nothing found, nothing played
    app.step(2)
    assert not home.playing


def test_favourite_mode_and_record(shell):
    app, home = shell
    home.select("four_up")
    g = home.current
    assert home.record(g) == "Not played yet"
    key(pygame.K_F6)
    app.step(1)
    assert app.storage.is_favorite("four_up") and home.pins(g, None)
    before = home.mode(g)
    key(pygame.K_TAB)
    app.step(1)
    assert home.mode(g) != before
    app.storage.submit("four_up", 3, home.mode(g))
    assert home.record(g) == f"Best {g.fmt(3, home.mode(g))}"


def until(app, true):
    """The room is made on other threads: step until it is there."""
    import time

    end = time.monotonic() + 60
    while not true() and time.monotonic() < end:
        app.step(1)
        time.sleep(0.01)
    assert true()


def until_ready(app, home):
    until(app, lambda: home.tiles and home.pictures.lit)


def test_the_mouse_passes_over_chooses_and_plays(shell):
    app, home = shell
    until_ready(app, home)
    app.step(2)
    k = app.engine.window_size[1] / 1080

    def mouse(name, click):
        x, y, w, h = next(rect for rect, n in home.hits if n == name)
        pos = ((x + w / 2) * k, (y + h / 2) * k)
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(5, 5), buttons=(0, 0, 0)))
        if click:
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
        app.step(2)

    before = home.at
    name = f"game:{before + 1}"
    mouse(name, False)
    assert home.at == before and home.hover == name
    mouse(name, True)
    assert home.at == before + 1 and not home.playing
    app.step(40)                                       # the row has come to rest
    mouse(name, True)
    assert home.playing
    assert app.engine.read().std() > 10


def test_choosing_a_game_puts_one_light_out_and_the_next_one_on(shell):
    app, home = shell
    home.select("lantern_maze")
    until_ready(app, home)
    app.step(60)
    home.select("hex_pulse")
    until(app, lambda: any(v[0] == "hex_pulse" for v in home.pictures.layers))
    assert {v[0] for v in home.pictures.layers} == {"lantern_maze", "hex_pulse"}
    app.step(60)
    assert [v[0] for v in home.pictures.layers] == ["hex_pulse"]


def test_a_picture_that_is_late_never_brings_the_title_back(shell, monkeypatch):
    from concurrent.futures import Future

    from arcadium.shell import intro

    app, home = shell
    until_ready(app, home)
    monkeypatch.setattr(intro, "draw_title", lambda *a, **k: pytest.fail("the title again"))
    home.pictures.ready.pop("hex_pulse", None)
    home.pictures.coming["hex_pulse"] = Future()         # it never comes
    home.select("hex_pulse")
    app.step(30)


def test_only_a_few_pictures_stay_on_the_graphics_card(shell):
    from arcadium.shell.lights import KEPT

    app, home = shell
    until_ready(app, home)
    for i in range(0, len(home.games), 4):
        home._choose(i)
        until(app, lambda: not home.pictures.coming)
        app.step(20)
    assert len(home.pictures.ready) <= KEPT + 1


def test_every_light_has_its_pictures_and_none_flashes():
    """The kinds of light: dark before, on after, and no more than three flashes in any second."""
    import numpy as np

    from arcadium.shell.lights import FOLDER, LIGHTS, pack, strength, unpack

    for game in LIGHTS:
        assert all((FOLDER / f"{game}-{part}.jpg").is_file() for part in ("key", "fill", "glow", "tile"))
    for kind in ("flame", "sun", "neon", "plain"):
        for calm in (False, True):
            v = [strength(kind, t / 60, calm) for t in range(-10, 600)]
            assert v[0] == 0 and 0.75 < v[-1] < 1.3
            turns = [i for i in range(1, len(v) - 1) if (v[i] - v[i - 1]) * (v[i + 1] - v[i]) < 0]
            swing = [abs(v[b] - v[a]) for a, b in zip(turns, turns[1:], strict=False)]
            assert sum(d > 0.2 for d in swing) <= 6        # a flash is two swings
    light = np.linspace(0, 40, 200, dtype=np.float32)
    assert np.allclose(unpack(pack(light))[:100], light[:100], rtol=0.12, atol=0.01)


def test_boards_open_over_the_launcher(shell):
    app, home = shell
    from arcadium.hub.routes import role

    home.open_settings()
    app.step(3)
    assert role(app.top) == "settings"
    app.pop()
    app.step(2)
    assert app.top is home


def test_a_narrow_one_stands_close_to_what_is_not_a_figure():
    from arcadium.engine.text import font_data

    f = font_data("bold")
    apart = f.measure("1,", 100) - f.measure("1", 100) - f.measure(",", 100)
    assert apart < -5
    assert f.measure("111", 100) == pytest.approx(f.measure("888", 100))          # running scores do not shiver



def test_the_interface_has_letters_of_its_own_and_the_games_keep_theirs(shell):
    from arcadium.engine.text import UI, font_data

    app, _home = shell
    assert {font_data(w).weight for w in UI} == set(UI)
    gfx = app.engine.gfx
    ours = gfx.begin_ui("ui-").measure("Arcadium", 40)
    gfx.canvas.end()
    assert ours != gfx.begin_ui().measure("Arcadium", 40) == font_data("regular").measure("Arcadium", 40)
    gfx.canvas.end()
