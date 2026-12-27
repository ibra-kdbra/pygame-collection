"""Tumble Block's interface: what it says is true and in the words of what the player holds, a star goes and comes back with the
move that costs it, hints come when they help and then stop, a level counts from the moment the block is home, and nothing lies
on top of anything else in any window."""

import itertools
import math

import numpy as np
import pygame
import pytest

from arcadium.core.input import PAD_A, PAD_B, PAD_LB, PAD_RB, PAD_X, PAD_Y
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.block_roll import game as tb
from arcadium.games.block_roll import hud3d, menu3d, rules
from arcadium.games.block_roll.levels import LEVELS, PARS

from . import test_tumble_block_3d as kit3d
from .test_tumble_block_3d import _go, _open, _pressed, _ruin, _until
from .test_tumble_block_feel import _Ears, _level

engine = kit3d.engine                                   # the same bare lakes
WINDOWS = ((960, 1080), (1080, 1080), (1238, 1080), (1240, 1080), (1440, 1080), (1728, 1080), (1920, 1080), (2580, 1080), (3840, 1080))
OPPOSITE = {rules.UP: rules.DOWN, rules.DOWN: rules.UP, rules.LEFT: rules.RIGHT, rules.RIGHT: rules.LEFT}


def _there(level) -> int:
    """A way one can roll from the start and straight back again, with nothing else changed."""
    st = level.initial()
    for d in range(4):
        r = rules.step(level, st, d, 0)
        if r is not None and not r.fell and r.state[-1] == st[-1] and rules.step(level, r.state, OPPOSITE[d], 0).state == st:
            return d
    raise AssertionError("no such way")


def _roll(app, g, d, cube=None):
    """A move in either window."""
    if cube is not None and cube != g.active:
        g._set_active(cube)
    g.first_move = True
    g._start_roll(d)
    _until(app, lambda: g.phase in ("idle", "win"))


def _home(app, g, wasted=0):
    """The shortest way home, after so many moves there and back that lead nowhere."""
    d = _there(g.level)
    for n in range(wasted):
        _roll(app, g, OPPOSITE[d] if n % 2 else d)
    for cube, way in rules.solve(g.level, g.state):
        _roll(app, g, way, cube)
    assert g.phase == "win"


def _tap(app, key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
    app.step(1, 1 / 60)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))
    app.step(1, 1 / 60)


def _finger(app, at):
    """A finger at ``at`` (interface pixels)."""
    k = app.engine.window_size[1] / 1080
    pos = (round(at[0] * k), round(at[1] * k))
    for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
        pygame.event.post(pygame.event.Event(kind, pos=pos, button=1, touch=True))
        app.step(1)


def _button(g, *buttons):
    """Buttons of a gamepad, one after another."""
    for b in buttons:
        g.input.pressed_pad.add(b)
        g.input.last_device = "gamepad"
        g._read_input(1 / 60)
        g.input.pressed_pad.discard(b)


# ---------------------------------------------------------------- numbers
def test_goals_are_what_the_stars_are_for():
    assert tb.goals(0) == ("Get home", "4 moves", "2 moves, no hint") and tb.count(1, "move") == "1 move" and tb.count(0, "star") == "0 stars"
    for i, par in enumerate(PARS):
        two = tb.two_stars(par)
        assert [tb.stars_for(n, par) for n in (par, par + 1, two, two + 1)] == [3, 2, 2, 1], LEVELS[i].name
        assert tb.goals(i)[1:] == (f"{two} moves", f"{par} moves, no hint")
    assert [tb.lasting(s) for s in (7.9, 60, 125)] == ["7 s", "1:00", "2:05"]


@pytest.mark.parametrize("i", range(len(LEVELS)))
def test_there_is_always_a_way_home(i):
    """From every state a level can get into; and the way is as long as the solver's."""
    level = LEVELS[i]
    left = rules.ways_home(level)
    assert left[level.initial()] == PARS[i]
    todo, seen = [level.initial()], {level.initial()}
    while todo:
        st = todo.pop()
        assert st in left, "a dead end"
        steps = [r for cube, d in itertools.product((0, 1) if st[0] else (0,), range(4)) if (r := rules.step(level, st, d, cube)) is not None and not r.fell]
        assert left[st] == 1 + min(0 if r.won else left[r.state] for r in steps)
        fresh = {r.state for r in steps if not r.won} - seen
        seen |= fresh
        todo += fresh
    assert len(seen) == len(left)


ENDINGS = [                                             # moves wasted, undos, hints, falls, best so far (against the fewest) -> title, tip, stars
    ((0, 0, 0, 0, None), "Flawless", "There is no shorter way.", 3),
    ((0, 0, 0, 0, 0), "Flawless", "There is no shorter way.", 3),
    ((0, 0, 0, 0, 3), "Flawless", "3 moves fewer than ever before. There is no shorter way.", 3),
    ((0, 1, 0, 0, None), "Every star", "There is no shorter way.", 3),
    ((0, 0, 0, 1, 1), "Every star", "1 move fewer than ever before. There is no shorter way.", 3),
    ((0, 0, 2, 0, None), "Well rolled", "The shortest way, with 2 hints. The third star is for finding it without.", 2),
    ((2, 0, 1, 0, None), "Well rolled", "2 moves fewer and no hint for the third star. You left the shortest way at move 2.", 2),
    ((4, 0, 1, 0, None), "Home at last", "1 move fewer for the second star. You left the shortest way at move 2.", 1),
    ((2, 0, 0, 0, None), "Well rolled", "2 moves fewer for the third star. You left the shortest way at move 2.", 2),
    ((4, 0, 0, 0, 0), "Home at last", "1 move fewer for the second star. You left the shortest way at move 2.", 1),
]


@pytest.mark.parametrize(("how", "title", "tip", "stars"), ENDINGS, ids=[f"{n + 1}" for n in range(len(ENDINGS))])
def test_a_level_says_how_it_went_and_what_would_be_better(app, how, title, tip, stars):
    wasted, undos, hints, falls, best = how
    g = _level(app, 3)                                  # six moves; two stars for nine
    if best is not None:
        g._prog()["3"] = {"moves": g.par + best, "stars": 1}
    g.undos, g.hints, g.falls = undos, hints, falls
    _home(app, g, wasted)
    assert g.ending() == (title, tip) and g.done["stars"] == stars and g.moves == g.par + wasted
    assert g.done["closer"].count(True) - g.done["closer"].count(False) == g.par
    assert g._stars(3) == stars and g._best_moves(3) == min(g.moves, g.par + (best if best is not None else 99)), "saved at once"


def test_the_shared_results_say_the_same_in_the_classic_window(app):
    g = _level(app, 0)
    _home(app, g)
    _until(app, lambda: app.top is not g, step=1 / 60)
    sheet = app.top
    assert sheet.title == "Flawless" and sheet.subtitle == "There is no shorter way." and g.result_label == "Stars in all"
    app.step(20)


# ---------------------------------------------------------------- nothing on top of anything else
@pytest.mark.parametrize("size", WINDOWS)
def test_the_level_select_fits_every_window(size):
    W, H = size
    cards = [menu3d.as_rect(menu3d.card_rect(i, size)) for i in range(24)]
    panel, play = menu3d.as_rect(menu3d.panel_rect(size)), menu3d.as_rect(menu3d.play_rect(size))
    for i, a in enumerate(cards):
        assert a.left >= 0 and a.right <= W and a.bottom < H - 66 and a.w > 100, "and above the foot"
        assert not any(a.colliderect(b) for b in cards[i + 1:]) and not a.colliderect(panel)
        assert i < 6 or a.top - cards[i - 6].bottom >= 26, "room for the place's name"
    assert panel.contains(play) and panel.right <= W and panel.left >= 0 and panel.bottom < H - 66
    x, y = menu3d.back_at(size)
    assert y + menu3d.BACK < cards[0].top - 24 and x - menu3d.BACK >= 0


@pytest.mark.parametrize("size", WINDOWS)
def test_the_hud_leaves_itself_room(engine, size):
    """The tablets, the buttons, the dial, the arrows and the cubes to choose from, on the longest level, for every device."""
    g = _open(engine, 23, cleared=24)
    v, hud = g.view, g.view.hud
    was = v.ui_size
    window = pygame.Rect(0, 0, *size)
    try:
        v.ui_size = size
        for touch, pad, twins in itertools.product((0.0, 1.0), repeat=3):
            if touch and not pad:
                continue                                # a finger always gets the arrows
            hud.touch_a, hud.pad_a, hud.twin_a = touch, pad, twins
            parts = {k: hud.button_rect(k) for k in (*hud3d.TOP, "rot_l", "rot_r")}
            left = hud._edges()[0]
            parts["dial"] = pygame.Rect(round(parts["rot_l"].right + 1), parts["rot_l"].centery - 50, round(parts["rot_r"].left - parts["rot_l"].right - 2), 100)
            parts["level"] = pygame.Rect(round(left), 28, round(hud._tag_w()), 126)
            x0, x1, step = hud._path()
            parts["moves"] = pygame.Rect(round(x0), 28, round(x1 - x0), 108)
            if touch:
                parts["pause"] = hud.button_rect("pause")
            if pad:
                parts |= {k: hud.button_rect(k) for k in hud3d.ARROWS}
            if twins:
                parts["swap"] = hud.button_rect("swap")
            assert step >= 6.0, "every move has a floor one can see"
            assert all(window.contains(r) for r in parts.values()), size
            for (a, ra), (b, rb) in itertools.combinations(parts.items(), 2):
                assert not ra.colliderect(rb), (size, a, b)
            for w in (420, 560, 640):                   # and what is said at the bottom keeps out of all of it
                mid, up = hud._seat(w)
                said = pygame.Rect(round(mid - w / 2), round(1080 - 26 - 112 - up), w, 112)
                assert window.contains(said) and said.collidelist(list(parts.values())) < 0, (size, w, touch, pad, twins)
        x, y, w, h = hud.panel_rect()
        panel = pygame.Rect(round(x), round(y), round(w), round(h))
        ways = [hud.choice_rect(k) for k in g.choices()]
        assert window.contains(panel) and all(window.contains(r) and r.top > panel.bottom for r in ways)
        assert not any(a.colliderect(b) for a, b in itertools.combinations(ways, 2))
        assert panel.bottom < 1080 - 40 - 86 or panel.left > 520, "trophies are told in the corner below it"
    finally:
        v.ui_size = was
        hud.touch_a = hud.pad_a = hud.twin_a = 0.0


# ---------------------------------------------------------------- a level, as it is told (GPU)
class _Said:
    """Every word the interface writes, with where it wrote it."""

    def __init__(self, monkeypatch):
        self.words = {}
        real = Canvas.text

        def text(c, words, x, y, *a, **k):
            colour = a[1] if len(a) > 1 else k.get("color", (0, 0, 0))
            if len(colour) < 4 or colour[3] > 8:
                self.words[words] = (x, y)
            return real(c, words, x, y, *a, **k)

        monkeypatch.setattr(Canvas, "text", text)

    def now(self, app, dt=1 / 60):
        self.words.clear()
        app.step(1, dt)
        return self.words


def _ready(app, level, device="keyboard", **kw):
    """A level that waits for its first move."""
    g = _open(app, level, **kw)
    g.input.last_device = device
    _until(app, lambda: g.phase == "idle" and g.view.risen > 2.2 and g.view.hud.since > 2.0)
    app.step(20, 1 / 30)
    return g


def test_a_levels_name_goes_to_its_tablet(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, 2)
    g.load_level(4)
    _until(engine, lambda: 0.5 < g.view.hud.since < 0.9)
    middle = said.now(engine)["Lazy River"]
    assert middle[0] > 200 and middle[1] > 400 and "Not cleared yet" not in said.words, "the tablet waits for it"
    _until(engine, lambda: g.view.hud.since > 1.6)
    corner = said.now(engine)["Lazy River"]
    assert corner[0] < 120 and corner[1] < 120 and "Not cleared yet" in said.words
    g._restart()
    engine.step(3)
    assert said.now(engine)["Lazy River"] == corner, "once is enough"


def test_what_is_new_is_pointed_at_until_the_level_is_cleared(engine, monkeypatch):
    said = _Said(monkeypatch)
    assert set(hud3d.CALLS) == {0, *(i for kind, i in tb.FIRST.items())}
    for level, calls in hud3d.CALLS.items():
        g = _ready(engine, level)
        words = said.now(engine)
        for what, line in calls:
            assert line in words, (LEVELS[level].name, line)
            at, (lx, ly) = g.view.screen(*g.view.hud._spot(what)), words[line]
            assert 40 < math.dist(at, (lx, ly)) < 420, "beside what it is about"
            assert 0 < lx < g.view.ui_size[0] and 150 < ly < 1080 - 140, line
        for turn in range(4):                               # from any side, no label lies on what another one is about, on the block or on the goal
            g.cam_k, g.cam_yaw = turn, turn * math.pi / 2 + tb.YAW_OFF
            engine.step(1)
            seats = g.view.hud._seats(calls, *g.view.ui_size, 104)
            about = [at for _words, at, _mid, _tail in seats] + [g.view.screen(*g.view.spot(g.level.start, 1.0)), g.view.screen(*g.view.spot(g.level.goal, 0.0))]
            assert len(seats) == len(calls)
            for words_, _at, (lx, ly), _tail in seats:
                half = hud3d.wide(words_, 25) / 2 + 26
                assert not any(abs(x - lx) < half + 8 and abs(y - ly) < 35 for x, y in about), (line, turn)
        g.cam_k, g.cam_yaw = 0, tb.YAW_OFF
        engine.step(1)
        d = _there(g.level)
        g.first_move = True
        _go(engine, g, None, d)
        engine.step(30, 1 / 30)
        assert not any(line in said.now(engine) for _w, line in calls), "gone once you play"
    g = _ready(engine, 0, cleared=3)
    assert not any(line in said.now(engine) for _w, line in hud3d.CALLS[0]) and "Get home" in said.words
    g = _ready(engine, 19)
    assert g.tip() in said.now(engine), "what can't be pointed at is said on the panel"


def test_a_star_goes_with_the_move_that_costs_it_and_comes_back(engine, monkeypatch):
    g = _ready(engine, 3)
    ears, hud = _Ears(g, monkeypatch), g.view.hud
    d = _there(g.level)
    for n in range(g.par + 1):
        assert hud.stars_left == 3
        g.first_move = True
        _go(engine, g, None, OPPOSITE[d] if n % 2 else d)
    assert g.moves == g.par + 1 and hud.stars_left == 2 and hud.star_t[0] < 1.0 < hud.star_t[1]
    engine.step(20, 1 / 60)

    def rings():                                        # (the amber rings too when it comes down, more softly)
        return [p for p in ears.named("tb_ring") if p[1] == 0.5]

    assert len(rings()) == 1
    engine.step(60, 1 / 60)
    assert hud.at == g.moves, "the small block is where the moves are"
    g._undo()
    assert hud.stars_left == 3 and g.moves == g.par
    engine.step(20, 1 / 60)
    assert len(rings()) == 2 and rings()[1][2] > rings()[0][2], "it comes back higher"


def test_everything_is_said_in_the_words_of_what_you_hold(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _ready(engine, 3)
    keys = {"keyboard": ("U", "H", "R", "L", "Q", "E"), "gamepad": ("B", "X", "View", "Y", "LB", "RB")}
    for device, mine in keys.items():
        g.input.last_device = device
        engine.step(30, 1 / 30)
        words = said.now(engine)
        assert all(k in words for k in mine) and not any(k in words for other, theirs in keys.items() if other != device for k in theirs), device
        assert ("Arrows" in words) == (device == "keyboard") and ("D-pad" in words) == (device == "gamepad")
    for device in ("mouse", "touch"):
        g.input.last_device = device
        engine.step(30, 1 / 30)
        assert not any(k in said.now(engine) for ks in keys.values() for k in ks), "no keys, no badges"
        assert ("Swipe" in said.words) == (device == "touch")
    hud = g.view.hud
    for device, words in (("keyboard", "U takes a move back"), ("gamepad", "B takes a move back"), ("mouse", "Click undo to take a move back"), ("touch", "Tap undo to take a move back")):
        g.input.last_device = device
        assert hud._tips()["undo"].startswith(words)
        assert g.how_to_swap().split()[0] == {"keyboard": "Tab", "gamepad": "A", "mouse": "Click", "touch": "Tap"}[device]


def test_a_hint_comes_when_it_helps_and_twice_at_most(engine, monkeypatch):
    g = _ready(engine, 3)
    hud, shown = g.view.hud, []
    g.data.pop("tips", None)
    d = _there(g.level)
    for _ in range(4):
        g.load_level(3)
        _until(engine, lambda: g.phase == "idle")
        hud.tips_done.clear()
        for n in range(g.par + 1):
            g.first_move = True
            _go(engine, g, None, OPPOSITE[d] if n % 2 else d)
        hud.tip_wait = 0.0
        engine.step(2, 1 / 60)
        shown.append(hud.tip[0] if hud.tip else None)
    assert shown == ["undo", "undo", None, None] and g.data["tips"]["undo"] == 2
    g.data["tips"] = {}
    hud.tips_done.clear()
    hud.tip_wait, hud.lost_star, g.tumbles = 0.0, False, 3
    engine.step(1, 1 / 60)
    assert hud.tip[0] == "hint" and "H shows the next move" in hud.tip[1]
    g._show_hint()
    engine.step(30, 1 / 60)
    assert hud.tip is None and hud._seen("hint") == 2, "found: it is not told again"


def test_two_cubes_and_how_to_steer_them(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _ready(engine, 18)
    for cube, d in rules.solve(g.level):
        g.first_move = True
        _go(engine, g, cube, d)
        if g.state[0] == 1:
            break
    assert "Tab steers the other cube" in g.toast and "join" in g.toast
    engine.step(30, 1 / 30)
    assert {"A", "B", "Tab"} <= set(said.now(engine))
    hud = g.view.hud
    g.toast_t, hud.tip_wait, hud.parted, hud.steered = 0.0, 0.0, 6, {0}
    engine.step(1, 1 / 60)
    assert hud.tip[0] == "swap"
    active = g.active
    _pressed(engine, hud.button_rect("swap"))
    assert g.active != active, "the pair answers where it is drawn"
    active = g.active
    _tap(engine, pygame.K_SPACE)
    assert g.active != active


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, 4)
    engine.settings["reduced_motion"] = True
    try:
        assert g.view.calm
        g.load_level(4)
        engine.step(2)
        words = said.now(engine)
        assert words["Lazy River"][0] < 120 and "Not cleared yet" in words and "Get home" in words
        _until(engine, lambda: g.phase == "idle")
        g.first_move = True
        _go(engine, g, None, _there(g.level))
        engine.step(1)
        assert g.view.hud.at == g.moves == 1
        g._to_select()
        assert g.view.menu._in(9.0) == 1.0, "new stars are there from the start"
    finally:
        engine.settings["reduced_motion"] = False


# ---------------------------------------------------------------- the end of a level
def test_the_stars_are_awarded_one_by_one(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _ready(engine, 0)
    g.first_move = True
    ears = _Ears(g, monkeypatch)
    _home(engine, g)
    ears.clear()
    assert "Not cleared yet" in said.now(engine), "the tablet doesn't tell"
    bells, totals = [], []
    while g.win_t < 2.8:
        words = said.now(engine)
        totals += [w for w in words if w.endswith(" of 72") and w not in totals]
        bells.append((g.win_t, len(ears.named("tb_ring"))))
    assert bells[-1][1] == 3 and [next(t for t, n in bells if n == k) for k in (1, 2, 3)] == pytest.approx(tb.STARS_AT, abs=0.04)
    pitches = [p[2] for p in ears.named("tb_ring")]
    assert pitches == sorted(pitches) and len(set(pitches)) == 3, "each higher than the last"
    assert totals == ["0 of 72", "1 of 72", "2 of 72", "3 of 72"]
    words = said.now(engine)
    assert {"Flawless", "There is no shorter way.", "Get home", "4 moves or fewer", "2 moves, no hint", "First time", "3 of 72", "Next level", "Again", "Levels"} <= set(words)
    assert "Not cleared yet" not in words and "moves" not in words, "the rest has made way"
    assert engine.top is g and g.over and g.toast_corner


def test_moves_that_led_nowhere_are_shown(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _ready(engine, 3)
    g.first_move = True
    _home(engine, g, wasted=2)
    assert g.done["closer"].count(False) == 1 and len(g.done["closer"]) == g.par + 2
    _until(engine, lambda: g.win_t > 2.6)
    words = said.now(engine)
    assert "Well rolled" in words and "Gold moves brought the block closer to home, grey ones did not" in words and f"{g.par + 2} moves" in words


def test_where_to_go_from_a_finished_level(engine):
    """Enter goes on, R again, L and Esc to the levels, an arrow chooses; a hand still rolling does nothing."""
    def end(level=1, cleared=0):
        g = _ready(engine, level, cleared=cleared)
        g.first_move = True
        _home(engine, g)
        return g

    g = end()
    assert not g.over and g._stars(1) == 3, "it counts from the moment the block is home"
    _tap(engine, pygame.K_RETURN)
    assert g.screen == "play" and g.idx == 1 and g.phase == "win", "too soon"
    _until(engine, lambda: g.over, step=1 / 60)
    assert g.win_t < tb.DONE + 0.05
    for key in (pygame.K_RIGHT, pygame.K_UP, pygame.K_LEFT):
        _tap(engine, key)
    assert g.pick == 0 and g.phase == "win"
    _tap(engine, pygame.K_RETURN)
    assert g.idx == 2 and g.phase in ("intro", "drop", "idle") and not g.over and g.done is None and g.moves == 0

    for key, there in ((pygame.K_r, ("play", 1)), (pygame.K_l, ("select", 1)), (pygame.K_ESCAPE, ("select", 1))):
        g = end()
        _until(engine, lambda g=g: g.over, step=1 / 60)
        _tap(engine, key)
        assert (g.screen, g.idx) == there and engine.current_game is g and (g.sel == 1 or g.screen == "play"), pygame.key.name(key)

    g = end()
    _until(engine, lambda: g.win_t > tb.STARS_AT[0] + 0.05, step=1 / 60)
    _tap(engine, pygame.K_RIGHT)
    assert g.pick == 1
    _tap(engine, pygame.K_RETURN)
    assert g.idx == 1 and g.phase != "win"

    g = end()
    at = g.view.hud.choice_rect("levels").center
    _until(engine, lambda: g.over, step=1 / 60)
    _finger(engine, at)
    assert g.screen == "play", "nothing is there yet"
    _until(engine, lambda: g.win_t > tb.CLICKS, step=1 / 60)
    _finger(engine, at)
    assert g.screen == "select"

    g = end(23, cleared=23)
    assert g.choices() == ("levels", "again")
    _until(engine, lambda: g.over, step=1 / 60)
    assert "all levels clear" in g._results["title"]
    _tap(engine, pygame.K_RETURN)
    assert g.screen == "select" and g.sel == 23


def test_a_run_is_counted_once_and_trophies_come_with_it(engine, monkeypatch):
    g = _ready(engine, 1)
    ends = []
    monkeypatch.setattr(g, "game_over", lambda *a, _real=g.game_over, **k: (ends.append((a, k)), _real(*a, **k)))
    g.first_move = True
    _home(engine, g)
    engine.step(150, 1 / 60)
    assert len(ends) == 1 and ends[0][1]["won"] and g.score == 3 == ends[0][0][0]
    assert g.unlocked("first_clear") and g.unlocked("par_clear")


# ---------------------------------------------------------------- the level select
def test_new_stars_and_levels_arrive_once(engine, monkeypatch):
    g = _open(engine, cleared=3)
    menu = g.view.menu
    g.data.pop("seen", None)
    g._enter_select()
    assert not menu.fresh and not menu.opening, "what was won before there was anything to see is not news"
    g.load_level(3)
    _until(engine, lambda: g.phase == "idle")
    ears = _Ears(g, monkeypatch)
    g.first_move = True
    _home(engine, g, wasted=2)
    ears.clear()
    g._to_select()
    assert g.sel == 3 and list(menu.fresh) == [(3, 0), (3, 1)] and list(menu.opening) == [4]
    arrive = [*menu.fresh.values(), menu.opening[4]]
    assert arrive == sorted(arrive) and menu._in(arrive[0]) == 0.0 and menu._here(3) == 0
    engine.step(120, 1 / 60)
    assert len(ears.named("tb_ring")) == 2 and len(ears.named("tb_lock")) == 1 and all(menu._in(t) == 1.0 for t in arrive) and menu._here(3) == 2
    g._enter_select()
    assert not menu.fresh and not menu.opening, "seen is seen"


def test_a_locked_level_says_what_opens_it(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, cleared=2)
    g.input.last_device = "mouse"
    engine.step(20, 1 / 30)
    g.sel = 5
    engine.step(3)
    assert "Clear Lazy River first" in said.now(engine) and "Play" not in said.words
    _tap(engine, pygame.K_RETURN)
    assert g.screen == "select" and g.toast == "Clear Lazy River first"
    g.sel = 2
    engine.step(3)
    assert {"Play", "Get home", "5 moves", "7 moves"} <= set(said.now(engine))


@pytest.mark.parametrize("how", ["escape", "backspace", "button"])
def test_ways_out_of_the_level_select(engine, how):
    g = _open(engine)
    engine.step(3)
    if how == "button":
        _pressed(engine, g.view.menu.back_rect())
    else:
        _tap(engine, pygame.K_ESCAPE if how == "escape" else pygame.K_BACKSPACE)
    _until(engine, lambda: engine.current_game is None, most=60)


def test_a_finger_looks_first_and_plays_second(engine):
    g = _open(engine, cleared=5)
    engine.step(3)
    at = g.view.menu.press_rect(2).center
    _finger(engine, at)
    assert g.input.last_device == "touch" and g.screen == "select" and g.sel == 2
    _finger(engine, at)
    assert g.screen == "play" and g.idx == 2
    _until(engine, lambda: g.phase == "idle")
    engine.step(20, 1 / 30)
    top = engine.top
    _finger(engine, g.view.hud.button_rect("pause").center)
    assert engine.top is not top and g.drag is None and g.moves == 0, "the pause button, not a swipe"


# ---------------------------------------------------------------- the gamepad, in both windows
@pytest.mark.parametrize("window", ["classic", "engine"])
def test_a_gamepad_can_do_everything(app, window, request):
    if window == "engine":
        app = request.getfixturevalue("engine")
        g = _open(app, 18, cleared=18)
    else:
        g = _level(app, 18)
    _until(app, lambda: g.phase == "idle")
    k = g.cam_k
    _button(g, PAD_RB, PAD_RB, PAD_LB)
    assert g.cam_k == k + 1
    _button(g, PAD_X)
    assert g.hint is not None and g.hints == 1
    for cube, d in rules.solve(g.level):
        _roll(app, g, d, cube)
        if g.state[0] == 1:
            break
    assert "A steers the other cube" in g.toast
    active, moves = g.active, g.moves
    _button(g, PAD_A)
    assert g.active != active
    _button(g, PAD_B)
    assert g.moves == moves - 1 and g.undos == 1
    _button(g, PAD_Y)
    assert g.screen == "select" and g.sel == 18
    said = dict(by_id("block_roll").controls)
    assert set(said) >= {"Q E / LB RB", "Tab / A", "U / B", "R / View", "H / X", "L / Y"}


def test_a_fall_says_why(app):
    g = _level(app, 6)
    for how, words in (("fragile", "lying down"), ("void", "Over the edge")):
        g.load_level(6)
        _until(app, lambda: g.phase == "idle")
        _ruin(app, g, how)
        _until(app, lambda: g.toast_t > 0 and g.phase != "fall")
        assert words in g.toast and g.falls == 1 and g.moves == len(g.undo)


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.block_roll as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("block_roll")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()
