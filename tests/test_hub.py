import pygame

from arcadium.hub.home import HomeScene
from arcadium.hub.overlays import PauseOverlay
from arcadium.hub.settings import SettingsOverlay


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def test_home_navigation_and_launch(app):
    home = app.push(HomeScene(app))
    app.step(5)
    for k in (pygame.K_RIGHT, pygame.K_DOWN, pygame.K_LEFT, pygame.K_e, pygame.K_e, pygame.K_q):
        key(k)
        app.step(3)
    key(pygame.K_f)  # favourite
    app.step(3)
    assert home.current is not None
    key(pygame.K_RETURN)
    app.step(3)
    assert app.current_game is not None
    key(pygame.K_ESCAPE)
    app.step(3)
    assert isinstance(app.top, PauseOverlay)
    key(pygame.K_ESCAPE)
    app.step(30)
    assert app.top is app.current_game
    app.back_to_hub()
    app.step(3)
    assert app.top is home


def test_search_filters(app):
    home = app.push(HomeScene(app))
    app.step(2)
    key(pygame.K_SLASH)
    app.step(1)
    pygame.event.post(pygame.event.Event(pygame.TEXTINPUT, text="zzzz-no-such-game"))
    app.step(2)
    assert home.filtered == []
    key(pygame.K_ESCAPE)
    app.step(2)
    assert home.filtered


def test_settings_overlay_changes_values(app):
    app.push(HomeScene(app))
    app.push(SettingsOverlay(app))
    app.step(20)
    before = app.settings["master"]
    key(pygame.K_LEFT)
    app.step(3)
    assert app.settings["master"] < before
    key(pygame.K_ESCAPE)
    app.step(20)
    assert isinstance(app.top, HomeScene)


def test_every_card_title_fits(app):
    from arcadium.games.base import discover
    from arcadium.gfx.text import fit_vtext
    from arcadium.hub.home import CARD_W

    for g in discover():
        text, _ = fit_vtext(g.card_title.upper(), 13, CARD_W - 28, 11, 1.0)
        assert not text.endswith("…"), f"{g.id}: title too long for a card; set short_title"


def test_pause_menu_shows_game_actions(app):
    from arcadium.games.base import discover

    info = next(g for g in discover() if g.id == "orbit_dash")
    app.launch(info, info.modes[0])
    app.step(3)
    game = app.current_game
    picked = []
    game.pause_actions = lambda: [("Level select", "grid", lambda: picked.append(True))]
    key(pygame.K_ESCAPE)
    app.step(3)
    pause = app.top
    assert isinstance(pause, PauseOverlay)
    labels = [w.label for w in pause.ui.widgets]
    assert labels[:3] == ["Resume", "Restart", "Level select"] and labels[-1] == "Quit to menu"
    app.step(30)
    for _ in range(2):
        key(pygame.K_DOWN)
        app.step(2)
    key(pygame.K_RETURN)
    app.step(30)
    assert picked and app.top is game


def test_help_shows_every_description_in_full(app):
    from arcadium.games.base import discover
    from arcadium.gfx.text import wrap
    from arcadium.hub.overlays import HelpOverlay

    for g in discover():
        h = HelpOverlay(app, g)
        assert len(wrap(g.description, 16, h.panel_w - 96)) <= h.desc_lines, f"{g.id}: description cut off"
