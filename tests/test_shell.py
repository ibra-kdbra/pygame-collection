"""The new launcher (engine shell): rows, navigation, search, actions and drawing."""

import os

import pytest

pytest.importorskip("moderngl")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from .conftest import close_engine  # noqa: E402


def key(k, text=""):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=text, scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode=text, scancode=0))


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


def test_rows_follow_categories_then_favourites_and_recent_games(shell):
    app, home = shell
    keys = [r.key for r in home.rows]
    assert keys == ["arcade", "action", "puzzle", "classic", "3d"]
    assert sum(len(r.games) for r in home.rows) == len(home.games)
    app.storage.toggle_favorite("tile_slide")
    app.storage.game("noughts")["last"] = 50
    home._build_rows()
    assert [r.key for r in home.rows][:2] == ["recent", "fav"]


def test_arrows_move_through_cards_and_rows(shell):
    app, home = shell
    first = home.current
    key(pygame.K_RIGHT)
    app.step(1)
    assert home.current is home.rows[0].games[1] and home.current is not first
    key(pygame.K_DOWN)
    app.step(1)
    assert home.row == 1
    key(pygame.K_UP)
    app.step(1)
    key(pygame.K_UP)
    app.step(1)
    assert home.zone == "hero"
    key(pygame.K_DOWN)
    app.step(1)
    assert home.zone == "rows"


def test_enter_plays_the_focused_game(shell):
    app, home = shell
    home.select("noughts")
    key(pygame.K_RETURN)
    app.step(2)
    assert app.current_game is not None and app.current_game.info.id == "noughts"
    app.back_to_hub()
    app.step(3)
    assert app.top is home


def test_search_narrows_to_matching_games(shell):
    app, home = shell
    key(pygame.K_SLASH)
    app.step(1)
    assert home.searching
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="dots"))
    app.step(1)
    titles = [g.title for g in home.rows[0].games]
    assert "Dots & Boxes" in titles and all("dots" in (g.title + g.category + g.tagline).lower()
                                         for g in home.rows[0].games)
    key(pygame.K_ESCAPE)
    app.step(1)
    assert not home.searching and len(home.rows) >= 5


def test_favourite_and_mode_keys(shell):
    app, home = shell
    home.select("tile_slide")
    g = home.current
    key(pygame.K_f)
    app.step(1)
    assert app.storage.is_favorite("tile_slide")
    assert home.current.id == "tile_slide"                   # selection survives the new Favorites row
    before = home._mode(g)
    key(pygame.K_m)
    app.step(1)
    assert home._mode(g) != before


def test_drawing_registers_clickable_cards_and_a_click_selects(shell):
    app, home = shell
    app.step(2)
    cards = [(rect, name) for rect, name in home.hits if name.startswith("card:")]
    assert len(cards) >= 4
    (x, y, w, h), name = next(c for c in cards if c[1] == "card:0:2")
    home.input.last_device = "mouse"
    k = app.engine.window_size[1] / 1080
    pos = ((x + w / 2) * k, (y + h / 2) * k)
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(0, 0), buttons=(0, 0, 0)))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
    app.step(2)
    assert home.rows[0].col == 2
    img = app.engine.read()
    assert img.std() > 10


def test_classic_overlays_open_over_the_new_launcher(shell):
    app, home = shell
    from arcadium.hub.routes import role

    home.open_settings()
    app.step(3)
    assert role(app.top) == "settings"
    app.pop()
    app.step(2)
    assert app.top is home
