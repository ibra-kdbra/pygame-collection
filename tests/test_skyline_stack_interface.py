"""Skyline Stack's interface: what it says is true and said in time, hints come when they help and then stop, the finished
tower is marked where things happened, a press goes on but not by accident, and nothing lies on top of anything else in any
window."""

import datetime
import math

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.skyline_stack import art3d, hud3d, rules
from arcadium.games.skyline_stack import game as sg

from . import test_skyline_stack_3d as kit3d
from .test_skyline_stack_3d import _drop, _open, _until
from .test_skyline_stack_feel import _Ears, _let_go, _play

city = kit3d.engine                                     # the same small city
WINDOWS = ((810, 1080), (960, 1080), (1080, 1080), (1239, 1080), (1280, 1080), (1440, 1080), (1728, 1080), (1920, 1080), (2580, 1080), (3840, 1080))
TODAY = DailyChallenge(datetime.date(2026, 3, 4), "skyline_stack", "Classic", 77)


@pytest.fixture
def engine(city):
    """Every test meets a player who has never played this."""
    yield city
    city.settings["reduced_motion"] = False
    saved = city.storage.game("skyline_stack")
    for key in [k for k in saved if k.startswith("best")]:
        del saved[key]
    for told in ("tips", "shown", "zen_perfect"):
        city.storage.game_data("skyline_stack").pop(told, None)


def _tower(g, n, cuts=(), chain=0):
    """So many floors, with what the cuts at some of them left of a full one (in percent)."""
    del g.floors[1:]
    size = [rules.START_SIZE, rules.START_SIZE]
    left = dict(cuts)
    for f in range(1, n + 1):
        of, info = list(size), {"kind": "perfect", "piece": 0.0, "chain": 0}
        if f in left:
            size = [size[0], left[f] / 100 * rules.START_SIZE ** 2 / size[0]]
            info = {"kind": "cut", "of": of, "piece": 1 - size[1] / of[1], "chain": 0}
        g.floors.append(sg.Floor([0.0, 0.0], list(size), f, 0.0, info))
    g.score, g.best_combo = n, chain
    return g


# ---------------------------------------------------------------- numbers and words
def test_counts_and_times_are_written_out():
    assert [sg.count(n, "floor") for n in (0, 1, 2)] == ["0 floors", "1 floor", "2 floors"] and sg.count(2, "miss", "misses") == "2 misses"
    assert [sg.clock(t) for t in (0.4, 48.9, 60.0, 65.2)] == ["0 s", "48 s", "1:00", "1:05"]


def test_every_floor_has_its_place():
    assert [rules.place(n) for n in (0, 7, 8, 17, 18, 29, 30, 45, 46, 200)] == ["street", "street", "rooftops", "rooftops", "clouds", "clouds", "high", "high", "space", "space"]
    assert set(rules.NAMES) == set(rules.HEIGHTS) and all(look.name == rules.NAMES[key] for key, look in art3d.LOOKS.items())


@pytest.mark.parametrize("off", [-0.3, -0.05, 0.05, 0.3])
def test_how_far_off_a_slab_was_let_go_is_told_in_seconds(off):
    """Whichever way it swings: so long before the middle, or after it."""
    for lap in range(4):
        for speed in (1.1, 2.4):
            away, late = rules.aside(math.pi * lap + off * speed, speed)
            assert away == pytest.approx(abs(off)) and late == (off > 0)


GROWS = "Three perfect in a row make your floor grow back."
ENDINGS = [                                             # floors, best so far, cuts, longest chain, times grown, the slab that missed (seconds, late, how wide the tower was)
    ((0, None, (), 0, 0, None), "Straight past", "The shade on the roof shows what will stay."),
    ((3, None, (), 0, 0, None), "Off the ground", GROWS),
    ((4, 5, (), 0, 0, None), "Off the ground", GROWS),
    ((7, None, (), 0, 0, None), "Off the ground", "1 floor short of the rooftops."),
    ((16, None, (), 0, 0, None), "Among the rooftops", "2 floors short of the clouds."),
    ((44, 90, (), 0, 0, None), "Above the clouds", "2 floors short of the edge of space."),
    ((12, 90, ((5, 60),), 0, 0, None), "Among the rooftops", "The cut at floor 5 took 40% of a full floor."),
    ((12, 90, ((5, 90), (9, 80)), 0, 0, (0.31, True, 2.9)), "Among the rooftops", "You let go 0.3 s too late."),
    ((12, 90, (), 0, 0, (0.21, False, 4.0)), "Among the rooftops", "You let go 0.2 s too early."),
    ((22, 90, ((4, 80), (8, 60), (12, 40), (16, 20), (20, 4)), 2, 0, (0.2, True, 0.2)), "Up in the clouds", "One more perfect in a row, and your floor would have grown."),
    ((22, 90, ((4, 80), (8, 60), (12, 40), (16, 20), (20, 4)), 5, 3, (0.2, True, 0.2)), "Up in the clouds", "Perfect landings grew your floor 3 times."),
    ((60, 90, (), 0, 0, None), "At the edge of space", GROWS),
    ((24, 24, (), 0, 0, None), "Level with your best", "One more floor would have beaten it."),
    ((23, 24, (), 0, 0, None), "So close", "1 more floor to reach your best."),
    ((21, 24, (), 0, 0, None), "So close", "3 more floors to reach your best."),
    ((25, 24, (), 0, 0, None), "Taller than ever", "1 floor above your best so far."),
    ((40, 24, ((5, 60),), 0, 0, None), "Taller than ever", "16 floors above your best so far."),
]


@pytest.mark.parametrize(("how", "title", "tip"), ENDINGS)
def test_a_run_says_how_it_went_and_what_would_help(app, how, title, tip):
    n, best, cuts, chain, grown, missed = how
    g = _tower(_play(app), n, cuts, chain)
    g.before, g.grown, g.missed = best, grown, missed
    assert g.ending() == (title, tip)


def test_zen_says_what_the_top_took(app):
    g = _tower(_play(app, "Zen"), rules.ZEN_FLOORS)
    g.finished, g.perfects = True, 31
    assert g.ending() == ("Skyline complete", "31 perfect landings and not one miss.")
    g.misses = 1
    assert g.ending() == ("Skyline complete", "31 perfect landings and 1 miss.")


# ---------------------------------------------------------------- the rules round it
def test_a_cut_costs_the_same_wherever_it_is_told(engine):
    """On the plan while you play, on the finished tower, and in the words at the end."""
    g = _open(engine)
    left = 100
    for off in (0.9, 0.7, 0.8):
        _drop(engine, off, 0.7)
        f = g.top
        now = round(rules.share(f.s) * 100)
        assert g.view.hud.lost[4] == f.lost == left - now
        left = now
    assert g._worst() is max(g.floors[1:], key=lambda f: f.lost)


def test_the_game_counts_what_the_end_tells(app):
    g = _play(app)
    for _ in range(4):
        _let_go(g, 0.0)
    assert [f.info["chain"] for f in g.floors[1:]] == [1, 2, 3, 4] and g.grown == 0, "a full floor has nothing to grow"
    _let_go(g, 0.8)
    for _ in range(3):
        _let_go(g, 0.0)
    assert [f.info["chain"] for f in g.floors[5:]] == [0, 1, 2, 3] and g.grown == 1
    g.slab["phase"] = math.pi / 2 + 0.2                 # coming back from the far side: late
    g.lock = 0.0
    g._place_slab()
    assert abs(g.slab["pos"] - g.top.c[g.slab["axis"]]) < rules.AMP
    g.slab["pos"] = g.top.c[g.slab["axis"]] + 9.0
    g._drop()
    assert g.over and g.missed == (*rules.aside(g.slab["phase"], g._omega()), g.top.s[g.slab["axis"]]) and not g.missed[1]
    assert g._results["title"] == "Taller than ever" or (g._results["title"], g._results["subtitle"]) == g.ending()


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_classic_window_keeps_its_pace_and_says_the_same(app, mode):
    zen = mode == "Zen"
    g = _play(app, mode, floors=rules.ZEN_FLOORS - 1 if zen else 5)
    g.score = len(g.floors) - 1
    said = {}
    g.game_over = lambda *_a, **kw: said.update(kw)
    _let_go(g, 0.0 if zen else 9.0, 0.1)
    assert said["delay"] == (2.6 if zen else 2.5) and (said["title"], said["subtitle"]) == g.ending()
    assert [k for k, _v in said["stats"]] == ["Misses" if zen else "Reached", "Perfect", "Best chain", "Time"]
    assert said["stats"][0][1] == (0 if zen else "Street")


def test_a_new_best_is_marked_once_as_it_happens(app, monkeypatch):
    app.storage.submit("skyline_stack", 3, "Classic")
    g = _play(app)
    ears = _Ears(g, monkeypatch)
    for n in range(1, 7):
        _let_go(g, 0.0)
        assert g.beaten == (n > 3) and len(ears.named("sk_best")) == int(n > 3), n
    assert ears.rumbles.count(sg.RUMBLE["best"]) == 1
    g = _play(app, "Zen", floors=5)
    ears = _Ears(g, monkeypatch)
    _let_go(g, 0.0)
    assert not ears.named("sk_best"), "a first tower has nothing to beat"


def test_the_daily_challenge_is_measured_by_today(app):
    app.storage.submit("skyline_stack", 40, "Classic")
    app.launch(by_id("skyline_stack"), "Classic", daily=TODAY)
    g = app.current_game
    assert g.before is None
    app.progress.record_daily(TODAY, 12, by_id("skyline_stack"))
    app.launch(by_id("skyline_stack"), "Classic", daily=TODAY)
    g = app.current_game
    assert g.before == 12
    assert _tower(g, 15).ending() == ("Today's tallest", "3 floors above today's best so far.")
    assert _tower(g, 12).ending()[0] == "Level with today's best" and _tower(g, 10).ending()[1] == "2 more floors to reach today's best."


# ---------------------------------------------------------------- what is written, and where (GPU)
class _Said:
    """Every word the interface writes in a frame, with the box it takes and how solid it is."""

    def __init__(self, monkeypatch):
        self.boxes = []
        real = Canvas.text

        def text(c, words, x, y, size=24.0, color=(238, 238, 242), *a, **k):
            box = real(c, words, x, y, size, color, *a, **k)
            if len(color) < 4 or color[3] > 8:
                self.boxes.append((str(words), box))
            return box

        monkeypatch.setattr(Canvas, "text", text)

    def now(self, app, dt=1 / 60, steps=1):
        for _ in range(steps):
            self.boxes.clear()
            app.step(1, dt)
        return {w for w, _box in self.boxes}

    def at(self, words):
        return next(box for w, box in self.boxes if w == words)


def _window(engine, monkeypatch, ui):
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", ui, raising=False)


def _clear(boxes, ui, but=()):
    """Nothing is outside the window, or on top of anything else."""
    boxes = [(w, b) for w, b in boxes if w not in but]
    assert boxes
    for w, (x, y, bw, bh) in boxes:
        assert x >= 4 and y >= 4 and x + bw <= ui[0] - 4 and y + bh <= ui[1] - 4, (w, ui)
    for i, (w, (x, y, bw, bh)) in enumerate(boxes):
        for w2, (x2, y2, bw2, bh2) in boxes[i + 1:]:
            assert x + bw <= x2 or x2 + bw2 <= x or y + bh <= y2 or y2 + bh2 <= y, (w, w2, ui)


def _over(engine, floors, best=None, mode="Classic", lit=True, device="keyboard", calm=False):
    """A run that has just ended, and the light all the way up."""
    if best is not None:
        engine.storage.game("skyline_stack")[f"best:{mode}"] = best
    g = _open(engine, mode, floors=floors, calm=calm)
    g.before, g.input.last_device = best, device
    g.beaten = best is not None and floors > best
    g.perfects = sum(f.info["kind"] == "perfect" for f in g.floors[1:])
    chain = 0
    for f in g.floors[1:]:
        chain = f.info["chain"] = chain + 1 if f.info["kind"] == "perfect" else 0
        g.best_combo = max(g.best_combo, chain)
    _drop(engine, 9.0)
    assert g.over
    if lit:
        _until(engine, lambda: g.pull_t > rules.LIT_FROM + rules.LIT_FOR + 0.4, step=1 / 30)
    return g


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_signs_leave_each_other_room_in_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    engine.storage.game("skyline_stack")["best:Classic"] = 41
    g = _open(engine, floors=16)
    g.input.last_device = "touch"
    said = _Said(monkeypatch)
    for off in (0.0, 0.0, 0.7):
        _drop(engine, off, 0.9)
        roof = {w for w in said.now(engine) if w.startswith("Perfect x") or w in ("Perfect", "Floor grown")}
        _clear(said.boxes, ui, but=roof)
    x, y, r = g.view.hud.pause_at()
    assert g.view.hud.touch_a > 0.9 and r + 4 <= x <= ui[0] - r - 4
    for w, (bx, by, bw, bh) in said.boxes:
        near = max(bx - x, x - bx - bw, 0), max(by - y, y - by - bh, 0)
        assert math.hypot(*near) >= r or w.startswith("Perfect"), (w, "is under the pause button")


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_start_fits_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode, best in (("Classic", None), ("Zen", 50)):
        g = _open(engine, mode)
        g.before = best
        assert "FLOORS" in said.now(engine, 1 / 30, 40)
        _clear(said.boxes, ui)
        g.view.hud.cards, g.before = False, 41
        if mode == "Zen":
            g.record = 41
        words = said.now(engine, 1 / 30, 3)
        _clear(said.boxes, ui)
        assert mode == "Classic" or "0 perfect, best 41" in words


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_end_fits_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for floors, best in ((1, 2), (24, 33), (52, 47), (90, None)):
        g = _over(engine, floors, best)
        words = said.now(engine)
        _clear(said.boxes, ui)
        assert {str(floors), *g.ending()} <= words or ui[0] < 1000, "said whole, or over two lines"
        x, y, w, h = g.view.hud._panel()
        top, foot = g.view.screen(0, (floors + 1) * rules.SLAB_H, 0), g.view.screen(0, 0, 0)
        assert 40 < top[1] < foot[1] < ui[1], "all of the tower"
        assert foot[1] < y + 8 if g.view.hud.narrow else top[0] + 90 < x, "and beside the panel, or over it"
        assert x >= 20 and x + w <= ui[0] - 20 and y >= 20 and y + h + 90 <= ui[1]


# ---------------------------------------------------------------- while you play
def test_the_plan_shows_what_is_left(engine, monkeypatch):
    g = _open(engine)
    hud = g.view.hud
    said = _Said(monkeypatch)
    assert "100%" in said.now(engine) and "of a full floor" in said.now(engine)
    _drop(engine, 1.0, 0.7)
    words = said.now(engine)
    assert {"75%", "-25%"} <= words and [round(s.value, 2) for s in hud.plan] == [3.0, 4.0]
    engine.step(round(1.7 * 60))
    assert "-25%" not in said.now(engine) and hud.lost is None
    for _ in range(3):
        _drop(engine, 0.0, 0.7)
    words = said.now(engine)
    assert g.grown == 1 and "Growing" in words and "Floor grown" in words
    engine.step(120)
    assert [s.value for s in hud.plan] == pytest.approx(g.top.s, abs=0.01)


def test_the_number_rolls_over_and_the_chain_lights_up(engine, monkeypatch):
    g = _open(engine, floors=9)
    said = _Said(monkeypatch)
    _drop(engine, 0.0)
    _until(engine, lambda: g.view.hud.shown == 10)
    assert {"9", "10"} <= said.now(engine), "one goes as the other comes"
    engine.step(30)
    words = said.now(engine)
    assert "10" in words and "9" not in words and any("Perfect" in w or "perfect" in w for w in words)
    _drop(engine, 0.0, 0.7)
    assert any(w.startswith("2 ") and "row" in w for w in said.now(engine))
    _drop(engine, 0.6, 0.4)
    assert g.view.hud.slack is not None and g.view.hud.chain == 0
    engine.step(60)
    assert not any("row" in w for w in said.now(engine))


def test_the_next_height_is_counted_down_and_the_best_is_on_the_way(engine, monkeypatch):
    engine.storage.game("skyline_stack")["best:Classic"] = 14
    _open(engine, floors=9)
    said = _Said(monkeypatch)
    words = said.now(engine)
    assert "Best 14" in words and "in 9" not in words
    _drop(engine, 0.0, 0.7)
    assert "in 8" in said.now(engine) and said.at("in 8")[1] == pytest.approx(said.at("Clouds")[1], abs=4)
    for _ in range(5):
        _drop(engine, 0.0, 0.7)
    assert "New best" in said.now(engine) and "in 3" in said.now(engine)


def test_a_sign_for_who_has_nothing_to_beat(engine, monkeypatch):
    said = _Said(monkeypatch)
    _open(engine)
    assert "Nothing to beat yet" in said.now(engine)
    _open(engine, "Zen", floors=21)
    assert "21 of 50" in said.now(engine)


# ---------------------------------------------------------------- before the first drop
def test_the_drawings_are_for_the_first_three_games_of_each_mode(engine, monkeypatch):
    said = _Said(monkeypatch)
    for n in range(5):
        g = _open(engine)
        cards = "Miss the tower," in " ".join(said.now(engine, 1 / 30, 40))
        assert g.view.hud.cards == cards == (n < hud3d.CARDS_FOR), n
        assert g.view.hud.cards or "The rooftops begin at floor 8" in said.now(engine)
        engine.step(30)
        assert g.data.get("shown", {}).get("Classic", 0) == min(n, 3), "a game that was not played does not count"
        _drop(engine, 0.0, 0.7)
    assert _open(engine, "Zen").view.hud.cards, "another mode has other rules"


@pytest.mark.parametrize(("mode", "best", "words"), [
    ("Classic", None, "The rooftops begin at floor 8"), ("Classic", 1, "1 floor to beat. Rooftops from floor 8."), ("Classic", 27, "27 floors to beat. High air from floor 30."),
    ("Classic", 52, "52 floors to beat"), ("Zen", 50, "50 floors to the top. A miss costs nothing.")])
def test_later_games_say_what_there_is_to_beat(engine, mode, best, words):
    if best is not None:
        engine.storage.game("skyline_stack")[f"best:{mode}"] = best
    assert _open(engine, mode).view.hud._goal() == words


@pytest.mark.parametrize(("record", "words"), [(1, "50 floors to the top, and 1 perfect landing to beat"), (43, "50 floors to the top, and 43 perfect landings to beat")])
def test_zen_has_something_to_beat_too(engine, record, words):
    engine.storage.game_data("skyline_stack")["zen_perfect"] = record
    assert _open(engine, "Zen").view.hud._goal() == words


# ---------------------------------------------------------------- hints
def _tip(g):
    return None if g.view.hud.tip is None else g.view.hud.tip[0]


def test_hints_come_when_they_help_and_twice_at_most(engine, monkeypatch):
    said = _Said(monkeypatch)
    for game in range(3):
        g = _open(engine)
        _drop(engine, 0.5, 0.7)
        g.view.hud.tip_wait = 9.0                       # nothing else comes in between
        _drop(engine, 0.0, 0.7)
        assert _tip(g) is None
        _drop(engine, 0.0, 0.7)
        assert (_tip(g) == "one") == (game < 2) and (hud3d.TIPS["one"] in said.now(engine)) == (game < 2)
        _drop(engine, 0.0, 0.7)
        assert _tip(g) is None, "it has happened"
    assert g.data["tips"]["one"] == hud3d.TIP_TIMES


@pytest.mark.parametrize("tip", ["hasty", "shade", "grow", "thin"])
def test_each_hint_has_its_moment(engine, tip):
    g = _open(engine, "Zen" if tip == "thin" else "Classic")
    hud = g.view.hud
    hud.tips_done = set(hud3d.TIPS) - {tip}
    n = 0
    while _tip(g) is None and n < 40:
        n += 1
        hud.tip_wait = 0.0
        if tip == "hasty":
            hud.hung = 0.2
        elif tip == "shade":
            hud.hung = 5.0
        off = {"hasty": 1.4, "shade": 0.3, "grow": 0.6, "thin": 0.9}[tip]
        _drop(engine, min(off, 0.45 * g.top.s[g.slab["axis"]]), 0.7)
    assert _tip(g) == tip and n == {"hasty": 1, "shade": 3}.get(tip, n)
    if tip == "grow":
        assert rules.share(g.top.s) < 0.5
    if tip == "thin":
        assert min(g.top.s) <= rules.ZEN_MIN + 0.01


def test_the_hint_about_right_now_takes_the_place_of_another(engine):
    g = _open(engine)
    hud = g.view.hud
    _drop(engine, 0.5, 0.7)
    hud.tip, hud.tips_done = ["grow", hud3d.TIPS["grow"], 0.4], {"grow"}
    _drop(engine, 0.0, 0.7)
    assert _tip(g) == "grow"
    _drop(engine, 0.0, 0.7)
    assert _tip(g) == "one"


# ---------------------------------------------------------------- when a run is over
def test_the_finished_tower_is_marked_where_things_happened(engine, monkeypatch):
    marks = {}
    real = hud3d.Hud._tab
    monkeypatch.setattr(hud3d.Hud, "_tab", staticmethod(lambda c, x, y, w, a, h=32.0: (marks.setdefault("tabs", []).append((x, y, w)), real(c, x, y, w, a, h))))
    g = _over(engine, 52, 41)
    v, said = g.view, _Said(monkeypatch)
    words = said.now(engine)
    assert {"Rooftops", "Clouds", "High air", "Edge of space", "Old best", "41"} <= words
    for look in list(art3d.LOOKS.values())[1:]:
        f = g.floors[look.floor]
        left = min(v.screen(f.c[0] + kx * f.s[0] / 2, (f.idx + 0.62) * rules.SLAB_H, f.c[1] + kz * f.s[1] / 2) for kx in (-1, 1) for kz in (-1, 1))
        x, y, w, h = said.at(look.name)
        assert y + h / 2 == pytest.approx(left[1], abs=40) and x + w < left[0], look.name
    spots = v.screens([(f.c[0], f.idx * rules.SLAB_H, f.c[1]) for f in g.floors])
    alone = [v.screen(f.c[0], f.idx * rules.SLAB_H, f.c[1]) for f in g.floors]
    assert np.allclose(spots, alone), "many at once are where each one is"
    end = max(g.floors[1:], key=lambda f: f.info["chain"])
    assert f"{end.info['chain']} in a row" in words
    worst = g._worst()
    assert (f"-{worst.lost}%" in words) == (worst.lost >= 12)


def test_the_best_tower_stands_in_the_air_over_a_smaller_one(engine, monkeypatch):
    g = _over(engine, 25, 27)
    said = _Said(monkeypatch)
    said.now(engine)
    roof = g.view.screen(0, 26 * rules.SLAB_H, 0)
    marks = [b for w, b in said.boxes if w == "Best 27"]
    assert len(marks) == 2 and min(b[1] for b in marks) < roof[1], "over the tower, and on the panel"


def test_the_panel_counts_with_the_light_and_then_says_how_it_went(engine, monkeypatch):
    g = _over(engine, 40, 33, lit=False)
    said = _Said(monkeypatch)
    seen = []
    while g.pull_t < rules.LIT_FROM + rules.LIT_FOR + 0.4:
        words = said.now(engine, 1 / 30)
        if "FLOORS" in words:
            seen += [int(w) for w in words if w.isdigit() and said.at(w)[3] > 50 and said.at(w)[0] > g.view.hud._panel()[0]]
            assert g.ending()[0] not in words or g.pull_t > rules.LIT_FROM + rules.LIT_FOR, "not before it is counted"
    assert seen == sorted(seen) and seen[0] < 12 and seen[-1] == 40 and len(set(seen)) > 15
    assert {"Taller than ever", "7 floors above your best so far.", "NEW BEST", "Perfect", "Best chain", "Time"} <= said.now(engine)


@pytest.mark.parametrize(("device", "on", "key"), [("keyboard", "Press any key to go on", "R"), ("gamepad", "Press A to go on", "View"), ("touch", "Tap to go on", None), ("mouse", "Click to go on", None)])
def test_it_says_how_to_go_on_with_what_you_hold(engine, monkeypatch, device, on, key):
    g = _over(engine, 12, device=device)
    said = _Said(monkeypatch)
    g.input.last_device = device
    words = said.now(engine)
    assert on in words and ("Start again" in words) == (key is not None) and (key is None or key in words)


def _tap(engine, key=pygame.K_SPACE):
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))
        engine.step(1, 1 / 60)


@pytest.mark.parametrize("calm", [False, True])
def test_a_press_goes_on_but_not_by_accident(engine, calm):
    g = _over(engine, 12, lit=False, calm=calm)
    _tap(engine)
    engine.step(20)
    assert engine.top is g and g._results is not None, "a hand still on the key skips nothing"
    _until(engine, lambda: g.pull_t > sg.SKIP_AFTER + 0.05)
    _tap(engine)
    assert g._results is None and engine.top is not g
    g = _over(engine, 12, lit=False, calm=calm)
    _until(engine, lambda: engine.top is not g)
    assert g.pull_t == pytest.approx(sg.LOOK_CALM if calm else sg.LOOK_FOR, abs=0.1), "and by itself it goes on too"


def test_r_is_straight_back_at_it(engine):
    g = _over(engine, 12, lit=False)
    _until(engine, lambda: g.pull_t > 0.4)
    _tap(engine, pygame.K_r)
    now = engine.top
    assert now is not g and now is engine.current_game and not now.over and len(now.floors) == 1 and now.before == 12, "and the run counted"


def test_escape_goes_on_like_any_other_key(engine):
    g = _over(engine, 12, lit=False)
    _until(engine, lambda: g.pull_t > sg.SKIP_AFTER + 0.05)
    _tap(engine, pygame.K_ESCAPE)
    assert g._results is None and engine.top is not g and engine.current_game is g


@pytest.mark.parametrize("ui", [(810, 1080), (960, 1080), (1240, 1080), (1440, 1080), (1920, 1080)])
def test_trophy_notices_keep_clear_of_what_is_said(engine, monkeypatch, ui):
    from arcadium.shell import intro

    _window(engine, monkeypatch, ui)
    pills = []
    real = intro.draw_toasts

    def look(gfx, toasts, corner=False, low=40.0):
        said.boxes.append(("|", (0, 0, 0, 0)))
        real(gfx, toasts, corner, low)

    said = _Said(monkeypatch)
    monkeypatch.setattr(intro, "draw_toasts", look)

    def check(g, but=()):
        engine.toasts.items.clear()
        engine.toasts.show("Perfectly balanced tower", icon="trophy", duration=4.0, label="Trophy unlocked")
        said.now(engine, 1 / 30, 25)
        cut = next(i for i, (w, _b) in enumerate(said.boxes) if w == "|")
        rest, notice = said.boxes[:cut], said.boxes[cut + 1:]
        assert notice, "the notice is up"
        x0, y0 = min(b[0] for _w, b in notice) - 74, min(b[1] for _w, b in notice) - 22
        x1, y1 = max(b[0] + b[2] for _w, b in notice) + 22, max(b[1] + b[3] for _w, b in notice) + 20
        pills.append((x0, y0, x1, y1))
        assert x0 >= 0 and y0 >= 0 and x1 <= ui[0] and y1 <= ui[1]
        for w, (x, y, bw, bh) in rest:
            if w not in but:
                assert x >= x1 or x + bw <= x0 or y >= y1 or y + bh <= y0, (w, "is under the notice", ui)

    g = _open(engine)
    check(g)
    g.view.hud.cards = False
    check(g)
    g = _open(engine, floors=5)
    g.view.hud.tip = ["one", hud3d.TIPS["one"], 0.0]
    check(g)
    g = _over(engine, 24, 33)
    g._results_delay = 9.0
    check(g)
    assert len(pills) == 4


# ---------------------------------------------------------------- touch, and less motion
def test_a_finger_on_the_pause_button_drops_nothing(engine):
    g = _open(engine, floors=5)
    k = engine.engine.window_size[1] / 1080

    def touch(at, touch=True):
        pos = (round(at[0] * k), round(at[1] * k))
        pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=pos, rel=(1, 1), buttons=(0, 0, 0), touch=touch))
        for kind in (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP):
            pygame.event.post(pygame.event.Event(kind, pos=pos, button=1, touch=touch))
            engine.step(1)

    touch((900, 700))
    engine.step(40)
    assert g.score == 6 or len(g.floors) == 7 or g.over, "anywhere else is a drop"
    g = _open(engine, floors=5)
    g.input.last_device = "touch"
    engine.step(20)
    touch(g.view.hud.pause_at()[:2])
    assert engine.top is not g and engine.current_game is g and len(g.floors) == 6 and not g.over
    g = _open(engine, floors=5)
    touch(g.view.hud.pause_at()[:2], touch=False)
    assert engine.top is g, "a mouse has no such button there"


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    g = _open(engine, floors=9, calm=True)
    said = _Said(monkeypatch)
    _drop(engine, 0.0)
    _until(engine, lambda: g.view.hud.shown == 10)
    words = said.now(engine)
    assert "10" in words and "9" not in words, "no roll"
    where = said.at("Perfect")
    engine.step(10)
    said.now(engine)
    assert said.at("Perfect") == pytest.approx(where, abs=0.01), "no rise"
    _drop(engine, 0.6, 0.7)
    assert [s.value for s in g.view.hud.plan] == pytest.approx(g.top.s)
    g = _open(engine, calm=True)
    a = said.now(engine, 1 / 30, 20) and list(said.boxes)
    said.now(engine, 1 / 30, 20)
    assert a == said.boxes, "nor in the drawings"
    g = _over(engine, 24, 33, lit=False, calm=True)
    _until(engine, lambda: g.pull_t > 1.0)
    assert {"24", *g.ending(), "Rooftops", "Clouds"} <= said.now(engine), "all at once"


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.skyline_stack as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("skyline_stack")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()
