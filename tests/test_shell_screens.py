"""The engine's shared screens: pause, results, help, confirm, settings, daily, profile, intro, notifications."""

import os

import pytest

pytest.importorskip("moderngl")
os.environ.setdefault("SDL_AUDIODRIVER", "dummy")

import pygame  # noqa: E402

from arcadium.hub.routes import role  # noqa: E402

from .conftest import close_engine  # noqa: E402


def key(k, text=""):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode=text, scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode=text, scancode=0))


@pytest.fixture()
def app():
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.shell.home import ShellHome

    try:
        a = App(headless=True, audio=False, engine=True, storage=Storage(memory=True))
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    a.push(ShellHome(a), fade=False)
    a.input.last_device = "keyboard"
    a.step(2)
    yield a
    close_engine(a)


def play(app, game_id="noughts", help_seen=True):
    from arcadium.games.base import by_id

    info = by_id(game_id)
    app.storage.game(info.id)["seen_help"] = help_seen
    app.launch(info, info.modes[info.default_mode] if info.modes else None)
    app.step(3)
    return app.current_game


def settle(app, frames=25):
    app.step(frames)


# ---------------------------------------------------------------------------- routing
def test_engine_window_opens_engine_screens_and_classic_window_classic_ones(app):
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.hub import routes
    from arcadium.hub.settings import SettingsOverlay
    from arcadium.shell.menus import SettingsSheet

    assert isinstance(routes.settings_screen(app), SettingsSheet)
    classic = App(headless=True, audio=False, storage=Storage(memory=True))
    assert isinstance(routes.settings_screen(classic), SettingsOverlay)
    assert role(routes.settings_screen(classic)) == role(routes.settings_screen(app)) == "settings"


# ---------------------------------------------------------------------------- pause
def test_escape_pauses_and_resumes(app):
    game = play(app)
    key(pygame.K_ESCAPE)
    app.step(2)
    assert role(app.top) == "pause" and app.top.game is game
    settle(app)
    key(pygame.K_ESCAPE)
    settle(app, 15)
    assert app.top is game


def test_an_open_menu_stops_drawing_the_game_beneath(app):
    game = play(app)
    calls = []
    original = game.draw
    game.draw = lambda surf: (calls.append(1), original(surf))
    app.auto_pause()
    settle(app, 30)
    assert app.top.covers_below
    before = len(calls)
    app.step(5)
    assert len(calls) == before                       # the blurred picture is kept instead


def test_pause_menu_buttons(app):
    play(app)
    app.auto_pause()
    settle(app)
    sheet = app.top
    labels = [w.label for w in sheet.form.widgets]
    assert labels[0] == "Resume" and labels[-1] == "Quit to menu" and "Settings" in labels
    key(pygame.K_UP)                                   # wraps nowhere: Resume stays focused
    app.step(1)
    for _ in range(len(labels) - 1):
        key(pygame.K_DOWN)
        app.step(1)
    assert sheet.form.focused.label == "Quit to menu"
    key(pygame.K_RETURN)
    settle(app, 20)
    assert app.current_game is None and role(app.top) == ""


def test_settings_from_the_pause_menu_returns_to_it(app):
    play(app)
    app.auto_pause()
    settle(app)
    app.top.show_settings()
    settle(app)
    assert role(app.top) == "settings"
    key(pygame.K_ESCAPE)
    settle(app, 15)
    assert role(app.top) == "pause"


# ---------------------------------------------------------------------------- results
def test_results_count_up_and_retry_restarts(app):
    game = play(app)
    game.game_over(1234, stats=[("Length", 12)], delay=0.0)
    app.step(3)
    sheet = app.top
    assert role(sheet) == "results"
    assert 0 <= sheet.shown_score < 1234
    settle(app, 100)
    assert sheet.shown_score == pytest.approx(1234)
    key(pygame.K_r)
    settle(app, 20)
    assert app.current_game is not None and app.current_game is not game


LONG = "Three words are quickly said, but what is worth knowing after a game now and then takes a little longer than one line is wide."


def test_results_have_room_for_two_lines_about_a_game(app):
    """What does not fit in one line is not cut off: the sheet grows."""
    starts = []
    for words, lines in (("", 0), ("A short one.", 1), (LONG, 2)):
        play(app).game_over(10, subtitle=words, delay=0.0)
        settle(app)
        sheet = app.top
        assert role(sheet) == "results" and len(sheet.lines) == lines and " ".join(sheet.lines) == words
        starts.append(sheet.box_y)                                # where the score begins
        assert sheet.height <= 1080
        app.back_to_hub()
        app.step(2)
    assert starts[0] < starts[1] < starts[2]


def test_a_result_that_is_no_amount_does_not_count_up(app):
    """7–2 is a place in an order of results: on its way there is nothing to be shown."""
    import dataclasses

    game = play(app)
    said = []
    game.info = dataclasses.replace(game.info, format_score=lambda v: (said.append(int(v)), "x")[1], format_mode_score=None, counts_up=False)
    game.game_over(12, delay=0.0)
    settle(app, 100)
    assert 12 in said and not set(said) & set(range(1, 12))


@pytest.mark.parametrize("game_id", ["astro_drift", "neon_arena", "depths", "skyline_stack", "paddle_duel"])
def test_the_panel_about_a_game_leaves_as_the_results_come(app, game_id):
    """A game that is covered has no time of its own any more, but its panel must not stay on under the sheet."""
    game = play(app, game_id)
    game.view.shoot = lambda *_a: None
    for _ in range(300):
        if game.view.loaded:
            break
        app.step(1)
    game.game_over(10, delay=0.0)
    settle(app, 30)
    assert role(app.top) == "results" and game.view.hud.gone > 0.2


def test_results_escape_goes_to_the_launcher(app):
    game = play(app)
    game.game_over(10, delay=0.0)
    settle(app)
    key(pygame.K_ESCAPE)
    settle(app, 20)
    assert app.current_game is None


# ---------------------------------------------------------------------------- help and confirm
def test_how_to_play_at_the_start_closes_with_the_action_key(app):
    from arcadium.hub.routes import help_screen

    game = play(app, "orbit_dash")
    app.push(help_screen(app, game.info, blur=False, start_prompt=True))   # what a first launch opens
    app.step(2)
    assert role(app.top) == "help" and app.top.start_prompt
    settle(app)
    key(pygame.K_SPACE)
    settle(app, 15)
    assert app.top is app.current_game


def test_confirm_cancel_and_confirm(app):
    from arcadium.hub.routes import confirm_screen

    done = []
    app.push(confirm_screen(app, "Delete it?", "It cannot be undone.", lambda: done.append(1), "Delete"))
    settle(app)
    key(pygame.K_RETURN)                               # Cancel has focus
    settle(app, 15)
    assert not done and role(app.top) == ""
    app.push(confirm_screen(app, "Delete it?", "It cannot be undone.", lambda: done.append(1), "Delete"))
    settle(app)
    key(pygame.K_RIGHT)
    app.step(1)
    key(pygame.K_RETURN)
    settle(app, 15)
    assert done == [1]


# ---------------------------------------------------------------------------- settings
def test_settings_sliders_and_switches_change_settings(app):
    from arcadium.hub.routes import settings_screen

    app.push(settings_screen(app))
    settle(app)
    before = app.settings["master"]
    key(pygame.K_LEFT)                                 # Master has focus
    app.step(1)
    assert app.settings["master"] == pytest.approx(before - 0.05)
    shake = app.settings["screen_shake"]
    key(pygame.K_RIGHT)                                # left/right adjust a slider, so move by geometry
    app.step(1)
    sheet = app.top
    switch = next(w for w in sheet.form.widgets if getattr(w, "label", "") == "Screen shake")
    sheet.form.set_focus(switch)
    key(pygame.K_RETURN)
    app.step(1)
    assert app.settings["screen_shake"] is (not shake)


def test_reset_progress_asks_first(app):
    from arcadium.hub.routes import settings_screen

    app.storage.submit("noughts", 50)
    app.push(settings_screen(app))
    settle(app)
    sheet = app.top
    reset = next(w for w in sheet.form.widgets if getattr(w, "label", "") == "Start all progress again")
    reset.activate(sheet.form)
    settle(app)
    assert role(app.top) == "confirm"
    app.top.form.focus = 1
    key(pygame.K_RETURN)
    settle(app, 15)
    assert app.storage.best("noughts") is None


# ---------------------------------------------------------------------------- daily, profile, intro
def test_daily_challenge_plays_todays_game(app):
    from arcadium.hub.routes import daily_screen

    sheet = daily_screen(app)
    app.push(sheet)
    settle(app)
    assert role(app.top) == "daily" and sheet.info is not None
    key(pygame.K_RETURN)
    settle(app, 20)
    assert app.current_game is not None and app.current_game.info.id == sheet.info.id
    assert app.current_game.daily is not None


def test_profile_tabs_and_trophy_scrolling(app):
    from arcadium.hub.routes import profile_screen

    sheet = profile_screen(app)
    app.push(sheet)
    settle(app)
    for _ in range(4):
        key(pygame.K_DOWN)
        app.step(2)
    settle(app, 20)
    assert sheet.tab == 0 and sheet.scroll > 100       # the trophies come first
    key(pygame.K_e)
    app.step(2)
    assert sheet.tab == 1 and sheet.scroll_target == 0


def test_intro_hands_over_to_the_launcher(app):
    from arcadium.hub.routes import intro_screen

    app.push(intro_screen(app), fade=False)
    app.step(40)
    assert role(app.top) == "intro"
    key(pygame.K_SPACE)
    app.step(2)
    assert role(app.top) == ""


def test_notifications_are_drawn_on_top(app):
    import numpy as np

    app.step(2)
    quiet = app.engine.read().astype(int)
    app.toasts.show("Saved", (120, 220, 120), "check", 3.0)
    app.step(12)
    shown = app.engine.read().astype(int)
    w = shown.shape[1]
    top = (slice(10, 70), slice(w // 2 - 60, w // 2 + 60))
    assert np.abs(shown[top] - quiet[top]).mean() > 8


def test_mouse_clicks_menu_buttons(app):
    game = play(app)
    app.auto_pause()
    settle(app)
    sheet = app.top
    resume = sheet.form.widgets[0]
    x, y, w, h = resume.abs
    k = app.engine.window_size[1] / 1080
    pos = ((x + w / 2) * k, (y + h / 2) * k)
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(2, 2), buttons=(0, 0, 0)))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
    settle(app, 15)
    assert app.top is game


def test_settings_switches_follow_the_function_keys(app):
    from arcadium.hub.routes import settings_screen

    app.push(settings_screen(app))
    settle(app)
    fps = next(w for w in app.top.form.widgets if getattr(w, "label", "") == "Frame rate")
    before = fps.value
    key(pygame.K_F3)
    app.step(2)
    assert fps.value is (not before) and app.settings["show_fps"] is fps.value
