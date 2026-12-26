"""The launcher (engine shell): choosing, finding, Play, the signs, and what it shows."""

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
    for open_panel in (home.open_settings, home.open_daily, home.open_profile, home.open_help):
        open_panel()
        app.step(30)
        for k in (pygame.K_DOWN, pygame.K_RIGHT, pygame.K_LEFT, pygame.K_ESCAPE):
            key(k)
            app.step(30)
    assert app.top is home and heard == []


def test_every_game_has_one_place_on_the_shelves(shell):
    from arcadium.games.base import discover
    from arcadium.shell import stage3d

    _app, home = shell
    assert sorted(home.spots) == sorted(g.id for g in discover())
    assert len(home.rows) <= 5 and max(map(len, home.rows)) <= stage3d.COLS


def test_it_opens_at_the_game_played_last(shell):
    from arcadium.shell.home import ShellHome

    app, _home = shell
    app.storage.game("patience")["last"] = 50
    assert ShellHome(app).current.id == "patience"


def test_arrows_walk_the_shelves_the_signs_and_the_stage(shell):
    app, home = shell
    home.select(home.rows[0][0].id)

    def press(k):
        key(k)
        app.step(1)

    press(pygame.K_RIGHT)
    assert home.at == (0, 1)
    press(pygame.K_DOWN)
    assert home.at == (1, 1)
    press(pygame.K_UP)
    press(pygame.K_UP)
    assert home.zone == "signs"
    press(pygame.K_DOWN)
    assert home.zone == "shelves" and home.at == (0, 1)
    for _ in home.rows:
        press(pygame.K_DOWN)
    assert home.zone == "stage" and home.at[0] == len(home.rows) - 1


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
    for button, what in ((pads.PAD_START, "settings"), (pads.PAD_BACK, "daily"), (pads.PAD_LS, "profile"), (pads.PAD_RS, "help")):
        pad(button)
        app.step(30)
        assert role(app.top) == what
        app.pop()
        app.step(2)


def test_enter_plays_the_chosen_game_after_the_curtain_and_twice_at_once(shell):
    app, home = shell
    home.select("four_up")
    key(pygame.K_RETURN)
    app.step(10)
    assert home.playing and app.current_game is None
    app.step(90)
    assert app.current_game.info.id == "four_up"
    app.back_to_hub()
    app.step(3)
    assert app.top is home and home.lift == 0
    key(pygame.K_RETURN)
    app.step(3)
    key(pygame.K_RETURN)
    app.step(2)
    assert app.current_game is not None


def test_escape_calls_play_off_and_calm_motion_has_no_curtain(shell):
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
    assert {home.rows[i][j].title for i, j in home.found()} == {"Sky Ace", "Skyline Stack"}
    assert home.at in home.found()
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
    until(app, lambda: home.room and home.room.stage)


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
    mouse("toy:0:2", False)
    assert home.at == before and home.hover == "toy:0:2"
    mouse("toy:0:2", True)
    assert home.at == (0, 2) and not home.playing
    mouse("toy:0:2", True)
    assert home.playing
    assert app.engine.read().std() > 10


def test_the_room_is_painted_again_for_another_picture_size(shell):
    app, home = shell
    until_ready(app, home)
    app.set_quality("low")
    until(app, lambda: home.room.stage_size == app.engine.gfx.frame(4).size)
    assert home.room.stage_size[1] == 600


def test_a_chosen_toy_is_made_before_the_others(shell):
    app, home = shell
    until_ready(app, home)
    from concurrent.futures import Future

    room, asked = home.room, []
    room.worlds["skyline_stack"] = Future()              # still waiting for its turn
    room.make = {"skyline_stack": asked.append}
    home.select("skyline_stack")
    assert room.toy("skyline_stack") is None
    room.rush.submit(int).result()
    assert asked == [app.engine.ctx]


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


def test_the_bulbs_of_the_sign_are_evenly_apart():
    import math

    from arcadium.shell.home import round_the_edge

    dots = round_the_edge(100, 50, 700, 220, 27, 38)
    gaps = [math.dist(a, b) for a, b in zip(dots, dots[1:] + dots[:1], strict=True)]
    assert max(gaps) < 40 and min(gaps) > 32
    assert all(100 - 1e-6 <= x <= 800 + 1e-6 and 50 - 1e-6 <= y <= 270 + 1e-6 for x, y in dots)
