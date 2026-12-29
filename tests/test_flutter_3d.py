"""Flutter on the engine: the same gates in both windows, one day going by, the wind, and a run from its first press to its end."""

import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.flutter import art3d
from arcadium.games.flutter import game as rules

from .conftest import close_engine


def _engine(size=(960, 540), mode="Normal", daily=None, seed=4):
    from arcadium.app import App
    from arcadium.core.storage import Storage

    st = Storage(memory=True)
    st.game("flutter")["seen_help"] = True
    a = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    a.input.last_device = "keyboard"
    random.seed(seed)
    a.launch(by_id("flutter"), mode, daily=daily)
    a.step(2)
    return a, a.current_game


@pytest.fixture
def played():
    a, g = _engine()
    yield a, g
    close_engine(a)


def _key(key) -> None:
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))


# ---------------------------------------------------------------- the rules (no GPU needed)
def _gates(app, mode: str, ahead: float, dt: float = 1 / 60, noise: bool = False, count: int = 70) -> tuple:
    """The gates of one run as they are laid, and how many were behind the moth just then. Nothing can hurt it."""
    random.seed(11)
    g = rules.Flutter(app, by_id("flutter"), mode)
    g.ahead, g.started = ahead, True
    if ahead > 720:
        g.edge = rules.BEHIND

    def passed():
        for k in g.gates:
            if not k.passed and k.x < rules.MOTH_X:
                k.passed, g.gate_count = True, g.gate_count + 1

    g._collide = passed
    laid, known, behind = [], set(), []
    while len(laid) < count:
        before = g.gate_count
        g.my, g.vy = 300.0, 0.0
        if noise and random.random() < 0.2:
            g._flap()
        g.update(dt)
        for k in g.gates:
            if id(k) not in known:
                known.add(id(k))
                laid.append(k)
                behind.append(before)
    return [(k.base, k.gh, k.amp, k.omega, k.phase) for k in laid[:count]], behind[:count]


@pytest.mark.parametrize("mode", ["Normal", "Hard"])
def test_seeing_further_changes_no_gate(app, mode):
    """The engine window lays gates four times as far ahead. They are the same gates, and as tight as they always were."""
    near, behind = _gates(app, mode, 720.0)
    far, _ = _gates(app, mode, rules.BEYOND)
    assert np.allclose(near, far)
    g = rules.Flutter(app, by_id("flutter"), mode)
    tight = [g._gap_after(n) + (14.0 if amp else 0.0) for n, (_b, _h, amp, _o, _p) in zip(behind, near, strict=True)]
    assert np.abs(np.array(tight) - [k[1] for k in near]).max() <= g.tune["gap_fast"] + 1e-6      # to within one gate


def test_a_daily_run_does_not_depend_on_wing_beats_or_timing(app):
    assert np.allclose(_gates(app, "Normal", 720.0)[0], _gates(app, "Normal", 720.0, dt=1 / 97, noise=True)[0])


# ---------------------------------------------------------------- the day (no GPU needed)
def test_a_day_goes_by_without_a_jump():
    last = None
    for p in np.linspace(0, 1, 2001):
        h = art3d.day(p)[0]
        light = np.array(art3d.shine(h)[1])
        now = np.array([h.level, h.lamps, h.exposure, *art3d.lin(h.horizon), *art3d.lin(h.stone), *light / 5])
        assert art3d.shine(h)[0][1] > 0                             # it never shines from under the water
        if last is not None:
            assert np.abs(now - last).max() < 0.04
        last = now


def test_the_picture_and_the_rules_agree_on_when_it_is_night(app):
    g = rules.Flutter(app, by_id("flutter"), "Normal")
    for p in np.linspace(0, 1, 400, endpoint=False):
        g.phase = float(p)
        if g.night > 0.5:                                           # sparks count double
            assert art3d.day(p)[0].key == "night"
    for p, name in rules.PHASE_NAMES:
        assert art3d.day(p)[0].name == name


# ---------------------------------------------------------------- played in the engine window
def test_a_run_from_the_first_press_to_the_water_and_again(played):
    a, g = played
    phase, x = g.phase, g.gates[0].x
    a.step(40)
    assert not g.started and g.phase == phase and g.gates[0].x == x and len(g.gates) >= 6     # everything waits, and you see your way
    _key(pygame.K_SPACE)
    a.step(2)
    assert g.started and g.vy < 0
    for _ in range(400):
        a.step(1)
        if g.landed:
            break
    assert g.dead and g.landed and g.view.rings and len(g.view.drops.alive)
    a.step(50)
    assert g.view.glow < 0.1                                        # its light goes out
    a.step(60)
    assert a.stack[-1] is g                                         # time to look at the way it went
    _key(pygame.K_SPACE)
    a.step(60)
    assert a.current_game is not g and not a.current_game.dead and not a.current_game.started


@pytest.mark.parametrize("press", ["mouse", "gamepad", "finger", "up"])
def test_every_kind_of_input_beats_the_wings(played, press):
    a, g = played
    if press == "mouse":
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(600, 300), button=1, touch=False))
    elif press == "gamepad":
        pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=pygame.CONTROLLER_BUTTON_A))
    elif press == "finger":
        pygame.event.post(pygame.event.Event(pygame.FINGERDOWN, finger_id=1, touch_id=1, x=0.7, y=0.5, dx=0.0, dy=0.0, pressure=1.0))
    else:
        _key(pygame.K_UP)
    a.step(2)
    assert g.started and g.vy < 0


def test_whoever_hits_a_column_falls_past_the_front_of_it(played):
    a, g = played
    g.started = True
    k = g.gates[0]
    while not g.dead:
        g.my, g.vy = k.gy + k.gh / 2 + 40, 0.0
        a.step(1)
    for _ in range(200):
        a.step(1)
        if g.my > k.gy + k.gh / 2 + 120:
            assert g.view._aside() > art3d.LIP                      # out of the column's way before it is beside it
        if g.landed:
            break
    assert g.landed


@pytest.mark.parametrize("way", [-1, 1])
def test_a_gust_can_be_seen(played, way):
    a, g = played
    g.started, g._collide = True, lambda: None
    g.gate_count, g.wind_state, g.wind_dir, g.wind_clock = 30, "gust", way, 9.0
    for _ in range(45):
        g.my, g.vy = 300.0, 0.0
        a.step(1)
    air = g.view.air
    idx = air.alive
    assert len(idx) > 30 and (np.sign(air.vel[idx, 1]) == -way).all()
    assert g.view.kit.r.wind[0] > 1.5 and g.view.hud.wind[0] == ("Updraft" if way < 0 else "Downdraft")


def test_a_gate_is_drawn_where_it_is_hit(played):
    a, g = played
    g.started = True
    a.step(1)
    k = g.gates[0]
    v, (w, h) = g.view, g.view.ui_size
    x, top = v.project(art3d.at(k.x, k.gy - k.gh / 2))
    x2, low = v.project(art3d.at(k.x, k.gy + k.gh / 2))
    assert 0 < x < w and abs(x - x2) < 0.5 and 0 < top < low < h


@pytest.mark.parametrize("size", [(540, 960), (1280, 360), (640, 480)])
def test_it_draws_at_every_hour_on_every_shape_of_screen(size):
    a, g = _engine(size)
    try:
        g.started, g._collide = True, lambda: None
        for p in (0.0, 0.17, 0.25, 0.5, 0.62, 0.75, 0.9):
            g.phase, g.my, g.vy = p, 300.0, 0.0
            a.step(1)
            im = np.asarray(a.engine.read())
            assert im.std() > 12 and im.mean() > 8                  # a picture, not a black or an empty one
    finally:
        close_engine(a)


# ---------------------------------------------------------------------------- Feel
def _fly(app):
    g = rules.Flutter(app, by_id("flutter"), "Normal")
    g.started = True
    return g


def _listen(g, monkeypatch):
    """What the game asks to have played, and what the hands feel."""
    heard, felt = [], []
    monkeypatch.setattr(g, "unlock", lambda *_: None)                # a trophy has a sound of its own
    monkeypatch.setattr(g.app.audio, "play", lambda name, *a, **kw: heard.append((name, kw)))
    monkeypatch.setattr(g.input, "rumble", lambda *a: felt.append(a))
    return heard, felt


def test_the_place_is_heard_and_no_instruments(app):
    g = _fly(app)
    assert g.info.music is None
    g.enter()
    assert app.audio.instead["win"] == "mo_best" and app.audio.instead["lose"] is None
    g.exit()
    assert not app.audio.instead


def test_a_gate_is_one_sound_however_it_is_passed(app, monkeypatch):
    g = _fly(app)
    heard, felt = _listen(g, monkeypatch)
    for amp, margin, want in ((0.0, 99, "mo_gate"), (20.0, 99, "mo_gate_blue"), (20.0, 5, "mo_close")):
        heard.clear(), felt.clear()
        gate = rules.Gate(rules.MOTH_X - 1, 300, 200, amp)
        gate.margin = margin
        g._passed_gate(gate)
        assert [n for n, _ in heard] == [want] and bool(felt) == (want == "mo_close")


def test_sparks_climb_in_a_row_and_sound_twice_at_night(app, monkeypatch):
    g = _fly(app)
    heard, _ = _listen(g, monkeypatch)
    g.phase = 0.25
    for _ in range(3):
        g._collect_spark([rules.MOTH_X, 300, 0.0, False])
    g.phase = 0.75
    g._collect_spark([rules.MOTH_X, 300, 0.0, False])
    assert [n for n, _ in heard] == ["mo_spark"] * 3 + ["mo_spark_night"]
    pitches = [kw["pitch"] for _, kw in heard]
    assert pitches == sorted(set(pitches))


def test_every_hour_has_its_own_air_and_none_falls_silent(app, monkeypatch):
    g = _fly(app)
    now = {}
    monkeypatch.setattr(app.audio, "loop", lambda key, make, volume, pan=0.0: now.__setitem__(key, volume))
    airs = {name for name, _ in rules.sound.AIR.values()}
    alone = set()
    for k in range(200):
        now.clear()
        g.phase = k / 200
        rules.sound.place(g, 0.0)
        there = {n: v for n, v in now.items() if n in airs}
        assert sum(there.values()) > 0.07 and now["mo_water"] > 0
        if len(there) == 1:
            alone |= set(there)
    assert alone == airs


def test_the_wind_is_heard_coming_and_says_which_way(app, monkeypatch):
    for way, want in ((-1, "mo_lift"), (1, "mo_press")):
        g = _fly(app)
        heard, felt = _listen(g, monkeypatch)
        g.gate_count, g.wind_clock = 50, 0.0
        monkeypatch.setattr(g.gusts, "choice", lambda _w, way=way: way)
        g._update_wind(1 / 60)
        assert [n for n, _ in heard] == ["mo_reeds"] and not felt
        for _ in range(61):
            g._update_wind(1 / 60)
        assert [n for n, _ in heard] == ["mo_reeds", want] and felt


def test_a_wing_beat_is_never_swallowed_by_other_sounds():
    from arcadium.core import mix

    busy = [mix.Voice(n, mix.role_of(n), 0.0, 9.0, None, None) for n in ("mo_gate", "mo_lift", "mo_hit")]
    assert mix.admit(busy, "mo_flap", mix.role_of("mo_flap"), 0.5) == (True, [])
    assert mix.admit(busy, "mo_flap", mix.role_of("mo_flap"), 0.0)[0]


# ---------------------------------------------------------------------------- Interface
def _down(a, g) -> None:
    """Into the water, and on until the panel stands."""
    g.started, g.my, g.vy = True, rules.GROUND_Y - 30, 400.0
    for _ in range(200):
        a.step(1)
        if g.view.hud.end_age > 0.7:
            return
    raise AssertionError("the end never came")


def _click(a, spot, touch=False) -> None:
    """A press in the middle of (x, y, width, height), in the picture's own measure."""
    pos = tuple(int((spot[i] + spot[i + 2] / 2) * a.engine.gfx.size[i] / a.current_game.view.ui_size[i]) for i in (0, 1))
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(kind, pos=pos, button=1, touch=touch))
    a.step(1)


@pytest.mark.parametrize("press", ["enter", "escape", "start", "button"])
def test_the_results_open_when_asked_for(played, press):
    a, g = played
    if press == "button":
        a.input.last_device = "mouse"
    _down(a, g)
    if press == "button":
        _click(a, g.view.hud.buttons()["results"])
    elif press == "start":
        pygame.event.post(pygame.event.Event(pygame.CONTROLLERBUTTONDOWN, instance_id=0, button=pygame.CONTROLLER_BUTTON_START))
    else:
        _key(pygame.K_RETURN if press == "enter" else pygame.K_ESCAPE)
    a.step(4)
    assert a.current_game is g and a.stack[-1] is not g


def test_a_late_wing_beat_does_not_skip_the_end(played):
    a, g = played
    g.started, g.my, g.vy = True, rules.GROUND_Y - 30, 400.0
    while not g.dead:
        a.step(1)
    _key(pygame.K_SPACE)
    a.step(3)
    assert a.current_game is g


def test_the_touch_pause_button_pauses_and_beats_no_wing(played):
    a, g = played
    g.started, a.input.last_device = True, "touch"
    a.step(2)
    speed, (x, y, r) = g.vy, g.view.hud.pause_at()
    _click(a, (x - r, y - r, 2 * r, 2 * r), touch=True)
    assert a.stack[-1] is not g and g.vy >= speed


def test_time_comes_back_gently_after_a_pause(played):
    a, g = played
    g.started = True
    a.step(2)
    g.resume()
    x, y = g.gates[0].x, g.my
    a.step(15)
    assert g.gates[0].x == x and g.my == y                          # a moment to look
    g._flap()
    a.step(60)
    assert g.gates[0].x < x and g.back >= rules.BACK[1]


def test_the_furthest_gate_is_kept_for_each_mode_and_not_from_the_daily(app):
    import datetime

    from arcadium.core.progress import DailyChallenge

    def flown(gates, mode="Normal", daily=None):
        app.starting_daily = daily
        g = rules.Flutter(app, by_id("flutter"), mode)
        app.starting_daily = None
        before, g.gate_count = g.far, gates
        g._die()
        return before

    assert flown(12) == 0
    assert flown(5) == 12 and flown(5) == 12                        # a shorter flight leaves it where it is
    assert flown(3, "Hard") == 0
    assert flown(90, daily=DailyChallenge(datetime.date(2026, 12, 29), "flutter", "Normal", 7)) == 0
    assert flown(1) == 12


def test_the_end_says_what_brought_it_down():
    from types import SimpleNamespace

    from arcadium.games.flutter.hud3d import ending

    def tell(best=None, **kw):
        return ending(SimpleNamespace(**{"score": 50, "wind_level": 0.0, "wind_dir": 1, "cause": "bottom", "hit": SimpleNamespace(amp=0), **kw}), best)

    assert tell()[0] == "Into the stone" and "Too low" in tell()[1]
    assert "Too high" in tell(cause="top")[1]
    assert tell(cause="water", hit=None)[0] == "Into the water"
    assert "arrows" in tell(hit=SimpleNamespace(amp=30))[1]
    assert "downdraft" in tell(wind_level=1.0)[1] and "updraft" in tell(cause="top", wind_level=1.0, wind_dir=-1)[1]
    assert tell(best=40)[0] == "New best" and tell(best=110, score=95)[0] == "So close"


@pytest.mark.parametrize("size", [(960, 540), (540, 960), (1680, 480)])
def test_the_end_fits_its_panel_and_the_window(size):
    from arcadium.engine.text import font_data
    from arcadium.games.flutter.hud3d import GAP

    a, g = _engine(size)
    try:
        g.gate_count, g.spark_count, g.best_chain, g.graze_count = 118, 240, 104, 88
        hud = g.view.hud
        W, H = g.view.ui_size
        x, y, w, h = hud.panel()
        assert x >= 0 and y >= 0 and x + w <= W
        assert all(bx >= 0 and bx + bw <= W and by + bh <= H for bx, by, bw, bh in hud.buttons().values())
        f = {k: font_data(k) for k in ("regular", "bold")}
        ruler = type("Ruler", (), {"measure": lambda _, t, s, weight="regular": f[weight].measure(t, s)})()
        row = hud.facts(ruler)
        assert sum(k[3] for k in row) + GAP * (len(row) - 1) <= w - 80
    finally:
        close_engine(a)


# ---------------------------------------------------------------------------- Playtest
@pytest.mark.parametrize("mode", ["Normal", "Hard"])
def test_no_gate_is_deeper_than_the_moth_can_fall(app, mode):
    """Whoever beats the wings on the way out of one gate is still in time for the next, however deep that is."""
    for seed in range(12):
        random.seed(seed)
        g = rules.Flutter(app, by_id("flutter"), mode)
        g.ahead = 262.0 * 120
        g._spawn_gates()
        for n, (a, b) in enumerate(zip(g.gates, g.gates[1:], strict=False), 1):
            time = (b.x - a.x - rules.CAP_W - 2 * rules.MOTH_R) / g._speed_after(n)
            fall = rules.FLAP_V * time + rules.GRAVITY / 2 * time**2
            roof = b.base + b.amp - b.gh / 2 + rules.MOTH_R                 # the gap's top edge at its lowest
            assert a.base + fall > roof - a.gh / 2 or b.base - a.base <= 40, (seed, n)
            assert b.gy - b.gh / 2 - b.amp > rules.CAP_H and b.gy + b.gh / 2 + b.amp < rules.GROUND_Y - rules.CAP_H


def test_the_first_gates_are_the_widest(app):
    for mode, more in (("Normal", 50), ("Hard", 20)):
        g = rules.Flutter(app, by_id("flutter"), mode)
        gaps = [g._gap_after(n) for n in range(200)]
        assert gaps == sorted(gaps, reverse=True) and gaps[0] > g.tune["gap0"] + more and gaps[-1] == g.tune["gap_min"]


def test_the_day_goes_on_from_one_flight_to_the_next_but_not_in_the_daily(app):
    import datetime

    from arcadium.core.progress import DailyChallenge

    def flight():
        return rules.Flutter(app, by_id("flutter"), "Normal")

    g = flight()
    assert g.phase == 0.06
    g.phase = 1.72
    g._die()
    assert flight().phase == pytest.approx(0.72) and flight().night > 0.5
    app.starting_daily = DailyChallenge(datetime.date(2026, 12, 29), "flutter", "Normal", 7)
    try:
        d = flight()
        assert d.phase == 0.06
        d.phase = 0.4
        d._die()
    finally:
        app.starting_daily = None
    assert flight().phase == pytest.approx(0.72)
    app.storage.game_data("flutter")["day"] = "broken"
    assert flight().phase == 0.06


def test_moving_gates_go_by_the_time_flown_and_not_by_the_time_waited(app):
    def swing(waited):
        random.seed(3)
        g = _fly(app)
        g.gates, g.time = [rules.Gate(900.0, 300.0, 200.0, amp=30.0, omega=2.0)], waited
        g.my, g.vy = 200.0, 0.0
        for _ in range(12):
            g.update(1 / 60)
        return g.gates[0].gy

    assert swing(0.0) == swing(7.3) != 300.0


def test_the_playtest_players_get_better_with_skill(app):
    import sys
    from pathlib import Path
    from statistics import median

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    try:
        import flutter_playtest as pt
    finally:
        sys.path.pop(0)
    gates = {who: median(pt.fly(app, "Normal", pt.PLAYERS[who], s, 40.0).gates for s in range(1, 10)) for who in ("beginner", "expert")}
    assert 3 < gates["beginner"] < gates["expert"]
    assert pt.fairness(app, "Hard", 5, 20.0)[0] > 40
