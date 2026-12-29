"""Astro Drift's interface: what it says is true and said in time, new kinds of saucers are introduced and hints come when they help
and then stop, the end of a run tells how it went, a press goes on but not by accident, and in no window anything lies on top of
anything else, or over the field."""

import datetime
import itertools
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.engine.canvas import Canvas
from arcadium.games.astro_drift import art3d, hud3d, portraits3d, sky3d
from arcadium.games.astro_drift import game as ad
from arcadium.games.base import by_id

from . import test_astro_drift_3d as kit3d
from .test_astro_drift_3d import IDLE, _clear, _finger, _open, _until
from .test_astro_drift_feel import _Ears

space = kit3d.engine                                    # the same small worlds
INFO = by_id("astro_drift")
WINDOWS = ((810, 1080), (960, 1080), (1080, 1080), (1199, 1080), (1280, 1080), (1440, 1080), (1728, 1080), (1920, 1080), (2580, 1080), (3840, 1080))
TODAY = DailyChallenge(datetime.date(2026, 3, 4), "astro_drift", "Classic", 77)
NEWCOMER = ("tips", "shown", "met")
FAR = [(0, 1150.0, 640.0)]                              # a rock out of everybody's way


@pytest.fixture
def engine(space):
    """Every test meets a player who has never played this."""
    yield space
    space.settings["reduced_motion"] = False
    space.toasts.items.clear()
    saved = space.storage.game("astro_drift")
    for key in [k for k in saved if k.startswith("best")]:
        del saved[key]
    for told in NEWCOMER:
        space.storage.game_data("astro_drift").pop(told, None)


def _play(app, mode="Classic", before=None, daily=None):
    """A run in the classic window with one rock, far away, that stands still."""
    app.storage.game("astro_drift")["seen_help"] = True
    if before is not None:
        app.storage.submit("astro_drift", before, mode)
    app.launch(INFO, mode, daily=daily)
    g = app.current_game
    g.started, g.invuln, g.saucer_t, g.sx, g.sy = True, 0.0, 1e9, 640.0, 360.0
    g.rocks = [ad.Rock(1150.0, 640.0, 0.0, 0.0, 0, random.Random(1))]
    g._controls = lambda: dict(IDLE)
    return g


def _ships(g, score):
    """The extra ships that score has brought, and what the next one takes."""
    g.gifts = next(n for n in itertools.count() if ad.gift_at(n + 1) > score)
    g.next_life = ad.gift_at(g.gifts + 1)


def _alone(engine, *a, **k):
    """A run in the engine window whose player has met everybody, with nothing near."""
    g = _open(engine, *a, **{"rocks": FAR, **k})
    g.view.hud.strange, g.view.hud.meet = set(), None
    g.view.hud.tip_wait = 1e9
    g._controls = lambda: dict(IDLE)
    return g


def _saucer(big=True, x=640.0, y=200.0):
    """One that hangs there and holds its fire."""
    s = ad.Saucer(big, True, y, random.Random(1))
    s.x, s.vx, s.vy, s.turn_t, s.shot_t = x, 0.0, 0.0, 1e9, 1e9
    return s


# ---------------------------------------------------------------- numbers and words
def test_counts_times_and_shots_are_written_out(app):
    assert [ad.count(n, "ship") for n in (0, 1, 2)] == ["0 ships", "1 ship", "2 ships"] and ad.count(1200, "shot") == "1,200 shots"
    g = _play(app)
    for t, clock in ((0.4, "0:00"), (59.9, "0:59"), (61.0, "1:01"), (725.0, "12:05")):
        g.flown = t
        assert g.clock == clock
    assert g.accuracy == 0
    g.shots, g.hits = 60, 21
    assert g.accuracy == 35


def test_every_place_and_whatever_takes_a_ship_has_a_name(app):
    assert set(ad.PLACE_NAMES) == set(art3d.LOOKS) and list(ad.KINDS) == [*ad.ROCKS, "big", "little", "jump"]
    assert portraits3d.ROCKS == ad.ROCKS and set(portraits3d.NAMES) - {"tug"} == set(_play(app).downed)
    for kind in ("big", "little"):
        g = _play(app)
        g.saucers = [_saucer(kind == "big")]
        g._kill_saucer(g.saucers[0])
        assert hud3d.FOES[kind][1].startswith(f"{g.score:,} points. ") and g.wrecks == [(1, kind)], "it says what it is worth"


# ---------------------------------------------------------------- what a run remembers
def test_what_takes_a_ship_is_remembered(app, monkeypatch):
    """And whether it came round the edge, where nobody looks."""
    g = _play(app)
    g.lives, g.flown = 9, 10.0

    def meet(ship, rocks=(), saucers=(), shots=()):
        g.alive, g.invuln, g.jump_t, (g.sx, g.sy), g.svx, g.svy = True, 0.0, 0.0, ship, 0.0, 0.0
        g.rocks = [ad.Rock(x, y, 0.0, 0.0, size, random.Random(1)) for size, x, y in rocks]
        g.saucers, g.ebullets = list(saucers), [list(b) for b in shots]
        g._collisions()
        assert not g.alive
        return g.losses[-1]

    assert meet((300, 300), rocks=[(0, 310, 300)]) == ad.Loss(10.0, 1, "large", False, 1.0, 1.0)
    assert meet((4, 300), rocks=[(1, 1276, 300)])[2:4] == ("middle", True)
    assert meet((300, 300), rocks=[(2, 306, 300)])[2:4] == ("small", False)
    assert meet((300, 300), saucers=[_saucer(True, 306, 300)])[2:4] == ("big", False)
    assert meet((300, 300), saucers=[_saucer(False, 306, 300)])[2:4] == ("little", False)
    assert meet((300, 300), shots=[(302, 300, 0.0, 0.0, 1.0, True)])[2:4] == ("big", False)
    assert meet((300, 3), shots=[(300, 718, 0.0, 0.0, 1.0, False)])[2:4] == ("little", True)
    assert g.downed == {"large": 1, "middle": 1, "small": 1, "big": 1, "little": 1} and g.wrecks == [(1, "big"), (1, "little")]
    g.alive = True
    g._jump()
    monkeypatch.setattr(ad.AstroDrift, "jump_risk", 1.0)         # it goes wrong
    g._controls = lambda: dict(IDLE)
    for _ in range(60):
        app.step(1)
        if not g.alive:
            break
    assert g.losses[-1].by == "jump" and g.jumps == 1


def test_a_wave_without_a_lost_ship_is_remembered(app):
    g = _play(app)
    _clear(g)
    app.step(3)
    assert g.flawless == [1]
    _until(app, lambda: g.wave == 2)
    g.invuln, g.lives = 0.0, 5
    g._kill_ship("large")
    g.alive = True
    _clear(g)
    app.step(15)                                                 # (losing a ship stops everything for a moment)
    assert g.wave_state == "gap" and g.flawless == [1]


def test_the_way_of_the_multiplier_is_remembered(app):
    g = _play(app, "Zen")
    for t, n in ((1.0, 1), (2.0, 1), (5.0, 40)):
        g.flown = t
        for _ in range(n):
            g._add_score(100, 640, 390)
    assert g.climb[:3] == [(0.0, 1.0), (1.0, 1.05), (2.0, 1.1)] and g.climb[-1] == (5.0, 3.1)
    g.flown = 9.0
    g._kill_ship("large")
    assert g.climb[-1] == (9.0, 1.55) and g.losses[-1][4:] == (3.1, 1.55) and g.best_mult == 3.1
    g.alive, g.mult = True, 1.0
    g.climb = [(0.0, 1.0)]
    g._kill_ship("large")
    assert g.climb == [(0.0, 1.0)], "it can't go lower"


ENDINGS = [                                             # score, best so far, ships lost (by, round the edge), shots, hits, jumps, waves (which, without a loss), what it says
    (0, None, ["large"], 0, 0, 0, 1, [], "Adrift at the Rings", "You can turn and fire without moving: start with that."),
    (900, None, ["large", "large", "jump"], 20, 10, 1, 1, [], "Adrift at the Rings", "Large rocks took 2 of your 3 ships. They are slow: go round them."),
    (900, None, ["small", "small", "small"], 20, 10, 1, 1, [], "Adrift at the Rings", "Small rocks took 3 of your 3 ships. They are the fastest: break one large rock at a time."),
    (900, None, ["little", "large", "little"], 20, 10, 1, 1, [], "Adrift at the Rings", "Small saucers took 2 of your 3 ships. They aim at you: never fly straight for long."),
    (900, 40_000, ["jump", "jump", "big"], 20, 10, 2, 7, [], "Adrift at the Forge", "Failed jumps took 2 of your 3 ships. Keep them for when nothing else helps."),
    (9_400, None, ["large", "middle", "small"], 100, 20, 1, 5, [], "Adrift at the Thaw", "600 points short of another ship."),
    (4_000, None, ["large", "middle", "small"], 100, 20, 1, 5, [], "Adrift at the Thaw", "20 of 100 shots hit. Only 7 fly at a time: make them count."),
    (4_000, None, ["large", "middle", "small"], 100, 50, 0, 10, [], "Adrift at the Reef", "You never jumped. Most of the time that takes you out of a tight place."),
    (4_000, None, ["large", "middle", "small*"], 100, 50, 1, 13, [2], "Adrift at the Rings", "The last one came round the edge. The sky has none."),
    (4_000, None, ["large", "middle", "small"], 100, 50, 1, 4, [], "Adrift at the Thaw", "A wave without a lost ship is worth up to 2,000 points more."),
    (4_000, None, ["large", "middle", "small"], 100, 50, 1, 4, [2], "Adrift at the Thaw", "Break one large rock at a time: what comes out of it is faster."),
    (41_000, 40_000, ["large"], 20, 10, 0, 4, [], "Farther than ever", "1,000 above your best so far."),
    (39_500, 40_000, ["large"], 20, 10, 0, 4, [], "So close", "500 more to reach your best."),
    (40_000, 40_000, ["large"], 20, 10, 0, 4, [], "Level with your best", "One more rock would have beaten it."),
]


@pytest.mark.parametrize("case", ENDINGS, ids=[c[-1][:28] for c in ENDINGS])
def test_the_end_says_what_would_help(app, case):
    score, best, lost, shots, hits, jumps, wave, clean, title, tip = case
    g = _play(app, before=best)
    assert g.before == best
    g.score, g.kills, g.shots, g.hits, g.jumps, g.wave, g.flawless = score, int(score > 0), shots, hits, jumps, wave, clean
    _ships(g, score)
    g.lives = len(lost)
    for by in lost:
        g.alive = True
        g._kill_ship(by.strip("*"), by.endswith("*"))
    assert g.over and g.ending() == (title, tip) and (g._results["title"], g._results["subtitle"]) == (title, tip)
    assert dict(g._results["stats"]) == {"Wave": wave, "Rocks destroyed": int(score > 0), "Saucers": 0, "Accuracy": f"{g.accuracy}%"}


QUIET = [                                               # score, best so far, multiplier when each ship was lost, shots, hits, what it says
    (900, None, [], 20, 10, "The sun is up", "Three quiet minutes, and not a ship lost."),
    (0, None, [1.0], 0, 0, "The sun is up", "You can turn and fire without moving: start with that."),
    (900, None, [1.0], 100, 20, "The sun is up", "20 of 100 shots hit. Only 7 fly at a time: make them count."),
    (900, None, [2.0, 3.6], 100, 50, "The sun is up", "A lost ship took your multiplier from x3.6 to x1.8."),
    (900, None, [1.0], 100, 50, "The sun is up", "Every rock counts for a little more than the one before."),
    (22_000, 21_400, [], 100, 50, "The finest sunrise yet", "600 above your best so far."),
]


@pytest.mark.parametrize("case", QUIET, ids=[c[-1][:28] for c in QUIET])
def test_three_quiet_minutes_end_with_what_would_help(app, case):
    score, best, mults, shots, hits, title, tip = case
    g = _play(app, "Zen", before=best)
    g.score, g.kills, g.shots, g.hits = score, int(score > 0), shots, hits
    for by, m in zip(("large", "middle"), mults, strict=False):
        g.alive, g.mult = True, m
        g._kill_ship(by)
    g._finish_zen()
    assert g.ending() == (title, tip) == (g._results["title"], g._results["subtitle"])


def test_a_new_best_is_marked_once_as_it_happens(app, monkeypatch):
    g = _play(app, before=500)
    ears = _Ears(g, monkeypatch)
    for n in (400, 100, 1, 900):
        g._add_score(n, 640, 390)
    assert g.beaten
    app.step(30)
    assert len(ears.named("ad_best")) == 1 and "New best" in {f[2] for f in g.floaters.items}
    assert ears.rumbles.count(ad.RUMBLE["best"][:3]) == 1
    g = _play(app, "Zen")
    ears = _Ears(g, monkeypatch)
    g._add_score(900, 640, 390)
    app.step(30)
    assert not g.beaten and not ears.named("ad_best"), "a first run has nothing to beat"


def test_the_daily_challenge_is_measured_by_today(app):
    g = _play(app, before=90_000, daily=TODAY)
    assert g.before is None
    app.progress.record_daily(TODAY, 1200, INFO)
    g = _play(app, daily=TODAY)
    assert g.before == 1200
    g._add_score(1500, 640, 390)
    assert g.beaten and g.ending() == ("Today's finest flight", "300 above today's best so far.")
    assert "Today's best" in {f[2] for f in g.floaters.items}


def test_points_for_a_clean_wave_bring_another_ship_at_once(app):
    """They once did so with the next rock."""
    g = _play(app)
    g.score = ad.EXTRA_LIFE_EVERY - 200
    _clear(g)
    assert g.score == ad.EXTRA_LIFE_EVERY - 100 and g.lives == 3
    app.step(3)
    assert g.wave_state == "gap" and g.score >= ad.EXTRA_LIFE_EVERY and g.lives == 3 + 1 and g.next_life == 2 * ad.EXTRA_LIFE_EVERY


@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_classic_window_keeps_its_pace_and_says_the_same(app, mode):
    g = _play(app, mode)
    said = {}
    g.game_over = lambda *_a, **kw: said.update(kw)
    if mode == "Zen":
        g._finish_zen()
    else:
        g.lives = 1
        g._kill_ship("large")
    assert said["delay"] == (1.0 if mode == "Zen" else 1.6) and (said["title"], said["subtitle"]) == g.ending()
    assert [k for k, _v in said["stats"]] == ["Wave", "Rocks destroyed", "Best multiplier" if mode == "Zen" else "Saucers", "Accuracy"]


# ---------------------------------------------------------------- what is written, and where (GPU)
class _Said:
    """Every word the interface writes in a frame, with the box it takes, and every thing it pictures."""

    def __init__(self, monkeypatch):
        self.boxes, self.things, self.plates = [], [], []
        real, picture, plate = Canvas.text, hud3d.Hud.picture, hud3d.Hud.plate

        def text(c, words, x, y, size=24.0, color=(238, 238, 242), *a, **k):
            box = real(c, words, x, y, size, color, *a, **k)
            if words and (len(color) < 4 or color[3] > 8):
                self.boxes.append((str(words), box))
            return box

        def show(hud, c, name, x, y, size, a=1.0, *rest, **k):
            if a > 0.03:
                self.things.append((name, (x - size * 0.42, y - size * 0.42, size * 0.84, size * 0.84)))
            return picture(hud, c, name, x, y, size, a, *rest, **k)

        def glass(hud, c, *box, **k):
            self.plates.append(box[:4])
            return plate(hud, c, *box, **k)

        monkeypatch.setattr(Canvas, "text", text)
        monkeypatch.setattr(hud3d.Hud, "plate", glass)
        monkeypatch.setattr(hud3d.Hud, "picture", show)

    def now(self, app, dt=1 / 60, steps=1):
        for _ in range(steps):
            self.boxes.clear()
            self.things.clear()
            self.plates.clear()
            app.step(1, dt)
        return {w for w, _box in self.boxes}

    def at(self, words):
        return next(box for w, box in self.boxes if w == words)


def _window(engine, monkeypatch, ui):
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", ui, raising=False)


def _apart(a, b, by=0.0):
    (x, y, w, h), (x2, y2, w2, h2) = a, b
    return x + w <= x2 + by or x2 + w2 <= x + by or y + h <= y2 + by or y2 + h2 <= y + by


def _tidy(boxes, ui, things=()):
    """Nothing is outside the window, or on top of anything else."""
    assert boxes
    for w, (x, y, bw, bh) in boxes:
        assert x >= 4 and y >= 0 and x + bw <= ui[0] - 4 and y + bh <= ui[1], (w, ui)
    for i, (w, box) in enumerate(boxes):
        for w2, other in boxes[i + 1:]:
            assert _apart(box, other), (w, w2, ui)
        for name, there in things:
            assert _apart(box, there), (w, name, ui)


def _beneath(boxes, x, y, r):
    """What is written under a round button."""
    return [w for w, (bx, by, bw, bh) in boxes if math.hypot(max(bx - x, x - bx - bw, 0), max(by - y, y - by - bh, 0)) < r]


@pytest.mark.parametrize("ui", WINDOWS)
def test_nothing_that_is_told_over_the_field_reaches_into_it(engine, monkeypatch, ui):
    """With the longest numbers there are, on a touch screen, which has one button more there."""
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode, wave, best, score, lives in (("Classic", 128, 23_400_000, 21_987_654, 5), ("Classic", 16, None, 0, 1), ("Classic", 9, 41_000, 52_300, 9), ("Zen", 14, 23_400_000, 21_987_654, 3)):
        if best:
            engine.storage.game("astro_drift")[f"best:{mode}"] = best
        g = _alone(engine, mode, wave, device="touch")
        hud = g.view.hud
        g.lives, g.jump_cd, g.jumps, g.mult = lives, 1.2, 1, 4.9
        g.score, hud.shown, hud.wide = score, float(score), 0.0
        g.beaten = best is not None and score > best
        _ships(g, score)
        for told, kw in ((None, {}), ("lost", dict(x=640.0, y=360.0)), ("best", {}), ("ship", {})):
            hud.wire, hud.waiting = None, []
            if told == "lost":
                g.lives += 1
            if told:
                hud.event(told, **kw)
            if told == "lost":
                g.lives -= 1
            hud.since = dict.fromkeys(hud.since, 9.0)                # (a lost ship halves the score's neighbour, and all that pops)
            hud.notes, hud.news = [], None
            engine.step(50)
            g.zen_left = 180.0
            words = said.now(engine)
            assert {f"{score:,}", "JUMP", f"Wave {wave}" if mode == "Classic" else "3:00"} <= words, ui
            f = hud.frame
            over = [(w, b) for w, b in said.boxes if w not in ("Fire", "Jump")]
            _tidy(over, ui, [t for t in said.things if t[1][1] < f.top])
            long = hud.wire is not None and hud.wire[0] in words and said.at(hud.wire[0])[1] > hud.low - 1
            for w, (_x, y, _w, h) in over:
                assert y + h <= f.top + 1 or long and w in hud.wire[:2], (w, "is on the field", ui)
            if told is not None and not (mode == "Zen" and told == "lost"):
                assert hud.wire is not None and hud.wire[0] in words and (not hud.wire[1] or hud.wire[1] in words), "all of it is said by now"
            x, y, r = hud.pause_at()
            assert hud.touch_a > 0.9 and r + 4 <= x <= ui[0] - r - 4 and y - r >= 0 and y + r <= f.top + 6 and not _beneath(over, x, y, r)


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_radio_only_needs_the_field_where_there_is_no_room_over_it(engine, monkeypatch, ui):
    """In every ordinary game it has: over it, or in a row of its own."""
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    g = _alone(engine, wave=8)
    hud = g.view.hud
    g.score, hud.shown = 41_270, 41_270.0
    g._tell("ship")
    engine.step(50)
    assert {"Another ship", f"the next at {g.next_life:,}"} <= said.now(engine)
    _x, y, _w, h = said.at("Another ship")
    assert y + h <= hud.frame.top + 1 or y >= hud.low - 1
    if ui[0] >= 1728:
        assert y + h <= hud.low


@pytest.mark.parametrize("ui", WINDOWS)
@pytest.mark.parametrize("device", ["keyboard", "mouse", "gamepad", "touch"])
def test_the_start_fits_every_window(engine, monkeypatch, ui, device):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode, best in (("Classic", None), ("Zen", 12_345_678)):
        g = _open(engine, mode, started=False, device=device, rocks=FAR)
        hud = g.view.hud
        g.before = best
        for cards in (True, False):
            hud.cards = cards
            engine.step(40)
            g.input.last_device = device
            words = said.now(engine)
            x0, x1 = hud._edges()
            low = min(b[1] for w, b in said.boxes if b[1] > hud.frame.top + 200)
            start = [(w, b) for w, b in said.boxes if b[1] >= low]
            _tidy(said.boxes, ui)
            for w, (x, _y, bw, _bh) in start:
                assert x >= x0 + 8 and x + bw <= x1 - 8 or w in ("Fire", "Jump"), (w, ui)
            assert (hud._goal() in words or "The ship flies to your finger and fires" in words) == (not cards)
            assert {"touch": "Touch to start", "gamepad": "Press any button to start", "mouse": "Click to start", "keyboard": "Press any key to start"}[device] in words
            for key, what in hud._keys():
                assert {key, what} <= words
            if cards:
                assert all(w.split()[0] in " ".join(words) for _draw, w in hud._know())
            if device == "touch":
                for x, y, r in (hud.pause_at(), *hud3d.buttons(ui).values()):
                    assert set(_beneath(said.boxes, x, y, r)) <= {"Fire", "Jump"}, ui
            _sx, sy = g.view.screen(g.sx, g.sy)
            (x, y, w, h), = said.plates
            assert y - (0 if hud._start_box()[3] else 27) > sy + 22 and y + h <= ui[1] - 20, "your ship is over it"
            for bx, by, r in hud3d.buttons(ui).values() if device == "touch" else ():
                assert not _beneath([("", (x, y, w, h))], bx, by, r + 6), ui


@pytest.mark.parametrize("ui", WINDOWS)
@pytest.mark.parametrize("mode", ["Classic", "Zen"])
def test_the_drawings_leave_the_words_room(engine, monkeypatch, ui, mode):
    """All the way through their three seconds."""
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    g = _open(engine, mode, started=False, rocks=FAR)
    engine.step(40)
    pictured = set()
    for _ in range(32):
        said.now(engine, 0.1)
        top = min(b[1] for w, b in said.boxes if b[1] > g.view.hud.frame.top + 200)
        words = [(w, b) for w, b in said.boxes if b[1] >= top and not w.startswith(("+", "×"))]
        for name, there in said.things:
            if there[1] < g.view.hud.frame.top:
                continue
            pictured.add(name)
            for w, box in words:
                assert _apart(box, there), (w, name, ui)
    assert pictured == {"tug", "middle", "small"} | ({"large"} if mode == "Classic" else set())


# ---------------------------------------------------------------- how a run ends
def _over(engine, mode="Classic", score=48_000, best=None, wave=8, lost=("large", "jump", "little"), device="keyboard", calm=False, up=True):
    """A run that has just ended; with ``up`` its panel is there, and everything has been counted."""
    if best is not None:
        engine.storage.game("astro_drift")[f"best:{mode}"] = best
    g = _alone(engine, mode, wave, device=device, calm=calm)
    g.score, g.beaten = score, best is not None and score > best
    _ships(g, score)
    g.shots, g.hits, g.kills, g.jumps, g.best_mult = 260, 151, 143, 4, 3.4
    g.downed.update(large=41, middle=52, small=50, big=3, little=2)
    g.wrecks = [(n, k) for n, k in ((3, "big"), (5, "little"), (5, "big"), (7, "big"), (7, "little")) if n <= wave and mode == "Classic"]
    g.flawless = [n for n in (1, 2, 4) if n < wave]
    g.climb = [(0.0, 1.0), (20.0, 2.0), (50.0, 3.4), (60.0, 1.7), (120.0, 2.8)]
    g.lives = len(lost)
    for i, by in enumerate(lost):
        g.alive, g.flown, g.wave, g.mult = True, 180.0 * (i + 1) / (len(lost) + 1), max(1, wave - len(lost) + 1 + i), 3.4
        g._kill_ship(by)
    if mode == "Zen":
        g.alive, g.flown, g.zen_left, g.wave = True, 180.0, 1e-4, wave
        _until(engine, lambda: g.over, 20)                       # (a lost ship stops everything for a moment)
    g.input.last_device = device
    assert g.over
    if up:
        _until(engine, lambda: g.over_t > hud3d.FROM + 2.4)
        assert g._results is not None
    engine.toasts.items.clear()
    return g


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_end_fits_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for kw in (dict(score=1_234_567, best=1_300_000, wave=40), dict(score=0, wave=1, lost=("small",)), dict(score=61_000, best=52_000, lost=("little",) * 5, device="gamepad"),
               dict(mode="Zen", score=1_234_567, best=1_300_000), dict(mode="Zen", score=61_000, best=52_000, wave=3, lost=(), device="gamepad")):
        g = _over(engine, **kw)
        words = said.now(engine)
        x, y, w, h = g.view.hud._panel()
        assert x >= 20 and y >= 20 and x + w <= ui[0] - 20 and y + h + 40 <= ui[1]
        _tidy(said.boxes, ui)
        press = next(p for p in words if p.startswith("Press"))
        for word, (bx, by, bw, bh) in said.boxes:
            assert bx >= x + 20 and bx + bw <= x + w - 20 and by >= y + 10 and (by + bh <= y + h - 8 or word == press), (word, ui)
        for name, (bx, by, bw, bh) in said.things:
            assert bx >= x + 14 and bx + bw <= x + w - 14 and by >= y + 14 and by + bh <= y + h - 8, (name, ui)
        assert {f"{g.score:,}", g.ending()[0], "58%", "of your shots hit"} <= words
        counts = [f"{n:,}" for k, n in g.downed.items() if mode_has(kw, k)]
        assert set(counts) <= words


def mode_has(kw, kind):
    return kw.get("mode") != "Zen" or kind in ad.ROCKS


def test_the_end_tells_how_it_went(engine, monkeypatch):
    g = _over(engine, score=48_000, best=60_000)
    said = _Said(monkeypatch)
    words = said.now(engine)
    assert {"CLASSIC   ·   THE FORGE, WAVE 8", "Adrift at the Forge", "48,000", "Best 60,000", "58%", "151 of 260", "4", "jumps", "1 went wrong", "3", "waves without a lost ship", "in 2:15",
            "41", "52", "50", "2", "THE WAY YOU FLEW", "THE RINGS", "THE THAW", "THE FORGE", "Took a ship", "Shot down", "No ship lost"} <= words
    assert g.view.hud.news is None and g.view.hud.wire is None
    assert [n for n, _b in said.things].count("big") == 1 + 3 and [n for n, _b in said.things].count("little") == 1 + 2 + 1 + 2, "beside its number, along the way, and in the legend"


def test_a_sunrise_tells_how_the_multiplier_went(engine, monkeypatch):
    g = _over(engine, "Zen", score=20_000, best=18_000, lost=("large", "small"), wave=4)
    words = _Said(monkeypatch).now(engine)
    assert {"ZEN   ·   WAVE 4", "The finest sunrise yet", "20,000", "New best. It was 18,000", "MULTIPLIER, ×3.4 AT BEST", "2 ships lost", "0:00", "3:00", "×5"} <= words
    assert g._results["won"]


def test_the_way_begins_later_when_it_is_long(engine, monkeypatch):
    said = _Said(monkeypatch)
    _over(engine, wave=40)
    words = said.now(engine)
    assert "THE WAY YOU FLEW, FROM WAVE 19" in words and [w for w, _b in said.boxes].count("THE RINGS") == 2


def test_the_score_is_counted_up_and_the_way_is_flown_once_more(engine, monkeypatch):
    g = _over(engine, up=False)
    said = _Said(monkeypatch)
    counted, tug = [], []
    for _ in range(round(60 * (hud3d.FROM + 2.0))):
        said.now(engine)
        if g.over_t > hud3d.FROM + 0.02:
            counted += [int(w.replace(",", "")) for w, b in said.boxes if w.replace(",", "").isdigit() and b[3] > 60]
            tug += [b[0] for name, b in said.things if name == "tug"]
    assert counted == sorted(counted) and counted[0] < 9_000 and counted[-1] == 48_000 and len(set(counted)) > 15
    assert tug == sorted(tug) and tug[-1] - tug[0] > 200 and len(set(tug)) > 30


def test_nothing_new_is_said_once_it_is_over(engine):
    """The last rock goes, or the next wave comes, just as the last ship is lost."""
    g = _over(engine, up=False)
    hud = g.view.hud
    assert hud.news is None and hud.wire is None and not hud.waiting
    g._tell("wave")
    _until(engine, lambda: g.over_t > hud3d.FROM)
    assert hud.news is None, "it makes room for the panel"


@pytest.mark.parametrize(("device", "words"), [("keyboard", "Press a key to go on, R to play again"), ("gamepad", "Press A to go on, View to play again"), ("mouse", "Click to go on"),
                                               ("touch", "Tap to go on")])
def test_it_says_how_to_go_on_with_what_you_hold(engine, monkeypatch, device, words):
    g = _over(engine, device=device)
    said = _Said(monkeypatch)
    g.input.last_device = device
    assert words in said.now(engine)


def _tap(engine, key=pygame.K_SPACE):
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))
        engine.step(1, 1 / 60)


@pytest.mark.parametrize("calm", [False, True])
def test_a_press_goes_on_but_not_by_accident(engine, calm):
    g = _over(engine, up=False, calm=calm)
    _tap(engine)
    engine.step(20)
    assert engine.top is g and g._results is not None, "a hand still on the key skips nothing"
    _until(engine, lambda: g.over_t > ad.SKIP_AFTER + 0.05)
    _tap(engine)
    assert g._results is None and engine.top is not g
    g = _over(engine, up=False, calm=calm)
    _until(engine, lambda: engine.top is not g)
    assert g.over_t == pytest.approx(ad.LOOK_FOR, abs=0.1), "and by itself it goes on too"


def test_r_is_straight_back_at_it(engine):
    g = _over(engine, up=False)
    _until(engine, lambda: g.over_t > 0.6)
    _tap(engine, pygame.K_r)
    now = engine.top
    assert now is not g and now is engine.current_game and not now.over and now.score == 0 and now.before == 48_000, "and the run counted"


def test_escape_goes_on_like_any_other_key(engine):
    g = _over(engine, up=False)
    _until(engine, lambda: g.over_t > ad.SKIP_AFTER + 0.05)
    _tap(engine, pygame.K_ESCAPE)
    assert g._results is None and engine.top is not g and engine.current_game is g


# ---------------------------------------------------------------- while you play
def test_the_way_to_a_new_best_is_told(engine, monkeypatch):
    engine.storage.game("astro_drift")["best:Classic"] = 10_000
    g = _alone(engine)
    said = _Said(monkeypatch)
    assert g.before == 10_000 and "BEST 10,000" in said.now(engine)
    g.score = 9_000
    assert "1,001 TO A NEW BEST" in said.now(engine)
    g._add_score(1000, 640, 390)
    assert "1 TO A NEW BEST" in said.now(engine), "level with it is not beaten"
    g._add_score(20, 640, 390)
    engine.step(150)
    assert "NEW BEST" in said.now(engine)
    engine.step(240)
    words = said.now(engine)
    assert "NEW BEST" in words and "New best" not in words


def test_the_radio_says_one_thing_after_another(engine):
    g = _alone(engine)
    hud = g.view.hud
    hud.say("One", "", hud3d.GOLD, 2.4)
    hud.say("Two", "", hud3d.GOLD, 2.0)
    hud.say("Three", "", hud3d.GOLD, 2.0)
    seen = []
    for _ in range(420):
        engine.step(1)
        if hud.wire is not None and (not seen or seen[-1][0] != hud.wire[0]):
            seen.append([hud.wire[0], 0])
        elif hud.wire is not None:
            seen[-1][1] += 1
    assert [w for w, _n in seen] == ["One", "Three"] or [w for w, _n in seen] == ["One", "Two", "Three"]
    assert all(n >= 60 for _w, n in seen) and seen[-1][0] == "Three"
    hud.say("Four", "", hud3d.GOLD, 2.0)
    hud.say("Five", "", hud3d.RED, 2.0, now=True)
    assert hud.wire[0] == "Five" and not hud.waiting, "a lost ship does not wait"


def test_it_is_spelled_letter_by_letter(engine, monkeypatch):
    g = _alone(engine)
    said = _Said(monkeypatch)
    g._tell("ship")
    engine.step(1)
    seen = [max((len(w) for w in said.now(engine) if w and "Another ship".startswith(w)), default=0) for _ in range(14)]
    assert seen == sorted(seen) and len(set(seen)) > 8 and seen[-1] == len("Another ship")


def test_ships_still_to_come_are_pictured(engine, monkeypatch):
    """Not the one you fly: that is on the field."""
    g = _alone(engine)
    said = _Said(monkeypatch)
    top = g.view.hud.frame.top
    for lives, alive, shown in ((3, True, 2), (2, True, 1), (3, False, 3), (6, True, 5)):
        g.lives, g.alive, g.respawn_t = lives, alive, 9.0
        said.now(engine)
        assert sum(name == "tug" and b[1] < top for name, b in said.things) == shown, (lives, alive)
    g.lives, g.alive = 9, True
    words = said.now(engine)
    assert "×8" in words and sum(name == "tug" and b[1] < top for name, b in said.things) == 1
    g.lives = 1
    assert "Last ship" in said.now(engine) and "10,000" in said.now(engine)


def test_a_lost_ship_is_counted_out(engine, monkeypatch):
    g = _alone(engine)
    said = _Said(monkeypatch)
    g._kill_ship("large")
    engine.step(30)
    assert "2 ships left" in said.now(engine)
    _until(engine, lambda: g.alive and g.view.hud.wire is None)
    g.invuln = 0.0
    g._kill_ship("large")
    engine.step(30)
    assert g.view.hud.wire[0] == "Last ship"


def test_the_stops_of_a_place_fill_as_it_is_cleared(engine):
    g = _open(engine, wave=5, rocks=[(0, 200.0, 200.0), (0, 900.0, 200.0)])
    hud = g.view.hud
    hud.whole = hud._weight()
    g.invuln, seen = 99.0, []
    while g.rocks:
        g.rocks[0].vx = g.rocks[0].vy = 0.0
        g._break_rock(g.rocks[0], 1.0, 0.0, True)
        seen.append(hud.cleared)
    assert len(seen) == 14 and seen == pytest.approx([(i + 1) / 14 for i in range(14)]) and hud.wave == 5
    engine.step(2)
    assert g.wave_state == "gap" and hud.wave == 5 and hud.cleared == 1.0, "the same place: it stays done until the next one begins"
    _until(engine, lambda: g.wave == 6)
    assert hud.cleared == 0.0


def test_the_corner_names_the_place_you_are_on_your_way_to(engine, monkeypatch):
    g = _alone(engine, wave=6)
    said = _Said(monkeypatch)
    _clear(g)
    engine.step(2)
    assert {"THE THAW", "Wave 6"} <= said.now(engine)
    _until(engine, lambda: g.view.here == "forge")
    engine.step(1)
    assert g.wave == 6 and {"THE FORGE", "Wave 7"} <= said.now(engine) and g.view.hud.news[:2] == ["The Forge", "WAVE 7"] and g.view.hud.cleared == 0.0


def test_the_corners_say_how_you_are_doing_and_where_you_are(engine, monkeypatch):
    engine.storage.game("astro_drift")["best:Classic"] = 38_460
    g = _alone(engine, wave=8)
    said = _Said(monkeypatch)
    g.score = 21_270
    engine.step(60)
    assert {"BEST 38,460", "21,270", "THE FORGE", "Wave 8", "JUMP", "22% risk"} <= said.now(engine)
    assert round(g.jump_risk * 100) == 22
    g = _alone(engine, "Zen", wave=2)
    g.zen_left, g.mult = 125.2, 2.4
    words = said.now(engine)
    assert {"HOME   WAVE 2", "2:06", "×2.4", "8% risk", "SCORE"} <= words and not any("Wave" in w or "ship" in w for w in words)


def test_the_needle_stops_where_it_went_wrong_or_not(engine):
    """In the red part of the dial, at the bottom, which is as large as jumps are risky."""
    for calm in (False, True):
        for wave in (1, 7, 16):
            g = _alone(engine, wave=wave, calm=calm)
            hud = g.view.hud
            for kind in ("arrive", "failed") * 6:
                hud.event("jump", x=1.0, y=1.0)
                assert (hud.spin is None) == calm, "it spins"
                hud.spin = hud.spin and [hud.spin[0], None, hud.dice.uniform(0.1, 0.5)]
                was = hud._needle()
                hud.event(kind, x=300.0, y=300.0)
                if not calm:
                    assert hud._needle() == pytest.approx(was) and hud.spin[1] - was >= 2.4, "it goes on turning until it stops"
                    hud.spin[2] = hud3d.STOPS
                off = abs((hud._needle() - math.pi / 2 + math.pi) % math.tau - math.pi)
                red = math.pi * g.jump_risk
                assert (off < red) == (kind == "failed") and abs(off - red) > 0.02
                hud.rest, hud.spin = hud._needle(), None


def test_the_needle_goes_back_up_before_the_next_jump(engine, monkeypatch):
    g = _alone(engine)
    hud = g.view.hud
    monkeypatch.setattr(ad.AstroDrift, "jump_risk", 0.0)        # it goes well
    g._jump()
    engine.step(4)
    assert hud.spin is not None
    _until(engine, lambda: g.jump_t <= 0)
    g.rocks[0].x, g.rocks[0].y = (g.sx + 640) % 1280, (g.sy + 360) % 720
    _until(engine, lambda: hud.spin is None, 40)
    assert math.sin(hud.rest) < 0.98
    _until(engine, lambda: g.jump_cd <= 0)
    assert math.sin(hud.rest) < -0.99
    g._jump()
    engine.step(3)
    g._kill_ship("large")                                       # (on the way: nobody will ever know)
    engine.step(2)
    assert hud.spin is None


def test_what_is_said_on_the_field_steps_aside(engine):
    g = _alone(engine)
    hud = g.view.hud
    hud.news = ["Wave 9", "", (255, 255, 255), 0.0, 60.0]
    g.sx, g.sy = 640.0, 600.0
    engine.step(30)
    assert hud.free["news"] > 0.95
    g.sy = 122.0
    engine.step(20)
    assert hud.free["news"] < 0.3, "your ship is under it"
    g.sy = 600.0
    engine.step(40)
    assert hud.free["news"] > 0.95
    for put in (lambda: g.rocks.append(ad.Rock(640.0, 122.0, 0.0, 0.0, 1, random.Random(1))), lambda: g.saucers.append(_saucer(True, 640.0, 122.0)),
                lambda: g.ebullets.append([640.0, 122.0, 0.0, 0.0, 9.0, True])):
        g.rocks, g.saucers, g.ebullets = g.rocks[:1], [], []
        engine.step(40)
        assert hud.free["news"] > 0.95
        put()
        engine.step(20)
        assert hud.free["news"] < 0.3, "somebody else is"


# ---------------------------------------------------------------- before the first move
def test_the_drawings_are_for_the_first_three_games_of_each_mode(engine, monkeypatch):
    said = _Said(monkeypatch)
    for n in range(5):
        g = _open(engine, started=False, rocks=FAR)
        engine.step(30)
        words = " ".join(said.now(engine))
        assert g.view.hud.cards == (n < hud3d.CARDS_FOR) == ("small ones" in words), n
        assert g.data.get("shown", {}).get("Classic", 0) == min(n, 5), "a game that was not played does not count"
        _tap(engine)
        assert g.started
    assert _open(engine, "Zen", started=False, rocks=FAR).view.hud.cards, "another mode has other rules"


@pytest.mark.parametrize(("mode", "best", "words"), [
    ("Classic", None, "Three ships, and the first extra one at 10,000 points"), ("Classic", 48_200, "48,200 to beat"),
    ("Zen", None, "Three minutes, no saucers, and as many ships as you need"), ("Zen", 9_100, "9,100 to beat in three minutes")])
def test_later_games_say_what_there_is_to_beat(engine, mode, best, words):
    if best is not None:
        engine.storage.game("astro_drift")[f"best:{mode}"] = best
    assert _open(engine, mode, started=False).view.hud._goal() == words


def test_the_first_words_say_where_you_are(engine):
    for mode, words in (("Classic", ["Wave 1", "THE RINGS"]), ("Zen", ["Home", "THREE MINUTES, AND NO SAUCERS"])):
        g = _open(engine, mode, started=False, rocks=FAR)
        _tap(engine)
        assert g.started and g.view.hud.news[:2] == words


# ---------------------------------------------------------------- who is new, and hints
def test_a_new_saucer_is_introduced_in_two_games_and_then_no_more(engine, monkeypatch):
    said = _Said(monkeypatch)
    for game in range(3):
        g = _open(engine, wave=5, rocks=FAR)
        hud = g.view.hud
        a, b = _saucer(True, -40.0, 200.0), _saucer(False, 300.0, 500.0)
        g._controls, g.invuln, g.saucers = (lambda: dict(IDLE)), 99.0, [a]
        engine.step(20)
        assert hud.meet is None, "it is not on the field yet"
        a.x = 900.0
        g.saucers.append(b)
        engine.step(20)
        words = said.now(engine)
        assert (hud.meet is not None and hud.meet[0] is a) == (game < 2) == ("200 points. Fires anywhere" in words)
        if game < 2:
            assert "Large saucer" in words and "Small saucer" not in words, "one at a time"
            _until(engine, lambda hud=hud, b=b: hud.meet is not None and hud.meet[0] is b, 300)
            assert not hud.strange
            g.saucers.remove(b)
            engine.step(25)
            assert hud.meet is None, "it goes when they do"
    assert g.data["met"] == {"big": 2, "little": 2}


def test_an_introduction_stands_where_nothing_is_and_moves_when_something_comes(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, wave=5, rocks=FAR)
    hud, f = g.view.hud, g.view.hud.frame
    s = _saucer(True, 640.0, 330.0)
    g._controls, g.invuln, g.saucers, (g.sx, g.sy) = (lambda: dict(IDLE)), 99.0, [s], (100.0, 650.0)
    engine.step(20)
    sides = set()
    for y in (330.0, 80.0, 640.0):
        s.y = y
        for x in (640.0, 90.0, 1190.0):
            s.x = x
            hud.meet = [s, 0.5, 0.0]
            engine.step(30)
            said.now(engine)
            bx, by, bw, bh = said.at("Large saucer")
            assert bx > 4 and bx + bw < g.view.ui_size[0] - 4 and by > f.top and by + bh < f.bottom
            assert not hud._under((bx, by, bw, bh)), "nor on the saucer itself"
            sides.add(hud.beside)
    assert {"over", "under"} <= sides
    s.x, s.y, hud.meet, hud.beside = 640.0, 330.0, [s, 0.5, 0.0], "over"
    engine.step(20)
    assert hud.beside == "over"
    g.rocks.append(ad.Rock(640.0, 200.0, 0.0, 0.0, 0, random.Random(1)))
    engine.step(1)
    assert hud.beside != "over"


def _tip(g):
    return None if g.view.hud.tip is None else g.view.hud.tip[0]


@pytest.mark.parametrize("tip", hud3d.TIPS)
def test_each_hint_has_its_moment_and_comes_twice_at_most(engine, monkeypatch, tip):
    said = _Said(monkeypatch)
    for game in range(3):
        g = _alone(engine)
        hud = g.view.hud
        hud.tip_wait = 0.0
        engine.step(3)
        assert _tip(g) is None
        if tip == "risk":
            g.losses.append(ad.Loss(g.flown, 1, "jump", False, 1.0, 1.0))
        elif tip == "jump":
            g.rocks = [ad.Rock(640 + 130 * math.cos(i * 2.1), 360 + 130 * math.sin(i * 2.1), 0.0, 0.0, 0, random.Random(i)) for i in range(3)]
        elif tip == "brake":
            hud.fast, g.svx, g.sy = 2.99, 420.0, 100.0
        else:
            hud.full, g.shots, g.hits, g.bullets = 1.19, 40, 10, [[640.0, 100.0 + i, 0.0, 0.0, 9.0] for i in range(7)]
        engine.step(3)
        assert (_tip(g) == tip) == (game < 2) and (hud._words(tip) in said.now(engine)) == (game < 2)
        if hud.tip is not None:
            hud.tip[2] = hud3d.TIP_TIME
            engine.step(1)
            assert hud.tip is None and hud.tip_wait == hud3d.TIP_GAP
        hud.tip_wait = 0.0
        engine.step(3)
        assert _tip(g) is None, "once in a game"
    assert g.data["tips"][tip] == hud3d.TIP_TIMES


@pytest.mark.parametrize("ui", WINDOWS)
def test_hints_are_under_the_field_or_clear_of_the_buttons(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for device in ("keyboard", "touch"):
        g = _alone(engine, device=device)
        hud = g.view.hud
        for tip in hud3d.TIPS:
            hud.tip = [tip, hud._words(tip), 1.0]
            engine.step(3)
            said.now(engine)
            _tidy(said.boxes, ui)
            lines = [(w, b) for w, b in said.boxes if b[1] > hud.frame.bottom - 34 and w not in ("Fire", "Jump")]
            assert " ".join(w for w, _b in lines) == hud._words(tip) and all(b[3] > 12 for _w, b in lines), "all of it, and large enough to read"
            x, y = min(b[0] for _w, b in lines) - 60, min(b[1] for _w, b in lines) - 16
            x1, y1 = max(b[0] + b[2] for _w, b in lines) + 32, max(b[1] + b[3] for _w, b in lines) + 16
            if device == "touch":
                for bx, by, r in hud3d.buttons(ui).values():
                    assert not _beneath([(tip, (x, y, x1 - x, y1 - y))], bx, by, r), (tip, ui)


def test_the_hint_about_jumps_goes_as_soon_as_you_do(engine):
    g = _alone(engine)
    hud = g.view.hud
    hud.tip = ["jump", hud._words("jump"), 1.0]
    g._jump()
    engine.step(30)
    assert hud.tip is None
    g.jump_t, g.jump_cd, g.invuln = 0.0, 0.0, 0.0
    g.rocks = [ad.Rock(g.sx + 60, g.sy, 0.0, 0.0, 0, random.Random(i)) for i in range(4)]
    assert not hud._wants("jump", True), "you know"


def test_everybody_is_told_their_own_keys(engine):
    g = _open(engine)
    for device, key, brake in (("keyboard", "K", "The down key brakes"), ("mouse", "K", "To slow down, turn round and thrust"), ("gamepad", "X", "Pull the stick down to brake"),
                               ("touch", "The jump button", "To slow down, turn round and thrust")):
        g.input.last_device = device
        assert g.view.hud._words("jump").startswith(f"Rocks all round? {key} jumps") and g.view.hud._words("brake") == brake
    g.wave = 16
    assert g.view.hud._words("risk").startswith("31 of 100")


# ---------------------------------------------------------------- notices, fingers, and less motion
@pytest.mark.parametrize("ui", [(810, 1080), (960, 1080), (1240, 1080), (1440, 1080), (1920, 1080), (2580, 1080)])
def test_trophy_notices_keep_clear_of_what_is_said(engine, monkeypatch, ui):
    from arcadium.shell import intro

    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    real = intro.draw_toasts

    def look(gfx, toasts, corner=False, low=40.0):
        said.boxes.append(("|", (0, 0, 0, 0)))
        real(gfx, toasts, corner, low)

    monkeypatch.setattr(intro, "draw_toasts", look)

    def check(g):
        engine.toasts.items.clear()
        engine.toasts.show("Twenty times everything", icon="trophy", duration=4.0, label="Trophy unlocked")
        said.now(engine, 1 / 30, 25)
        cut = next(i for i, (w, _b) in enumerate(said.boxes) if w == "|")
        rest, notice = said.boxes[:cut], said.boxes[cut + 1:]
        assert notice, "the notice is up"
        x0, y0 = min(b[0] for _w, b in notice) - 74, min(b[1] for _w, b in notice) - 22
        x1, y1 = max(b[0] + b[2] for _w, b in notice) + 22, max(b[1] + b[3] for _w, b in notice) + 20
        assert x0 >= 0 and y0 >= 0 and x1 <= ui[0] and y1 <= ui[1] + 1
        for w, (x, y, bw, bh) in rest:
            assert x >= x1 or x + bw <= x0 or y >= y1 or y + bh <= y0, (w, "is under the notice", ui)
        return y0

    g = _alone(engine, wave=7)
    top = check(g)
    if ui[0] < 1300:
        assert top > g.view.hud.frame.bottom, "nor over the field, where there is room under it"
    g.view.hud.tip = ["shots", g.view.hud._words("shots"), 0.5]
    check(g)
    assert g.view.hud.tip is not None and g.view.hud.tip[2] < 1.0, "a hint waits until it is gone"
    check(_open(engine, started=False, rocks=FAR))
    check(_over(engine, best=50_000, score=49_000))
    for g in (_alone(engine, device="touch"), _open(engine, started=False, rocks=FAR, device="touch")):
        engine.step(30)
        assert g.view.hud.touch_a > 0.9
        check(g)


def test_a_finger_on_the_pause_button_pauses_and_steers_nothing(engine):
    for started in (True, False):
        g = _open(engine, device="touch", rocks=FAR, started=started)
        ui, way = g.view.ui_size, g.sang
        engine.step(20)
        _finger(pygame.FINGERDOWN, 4, g.view.hud.pause_at()[:2], ui)
        engine.step(2)
        assert engine.top is not g and engine.current_game is g and g.sang == way and not g.bullets and g.started == started
        _finger(pygame.FINGERUP, 4, g.view.hud.pause_at()[:2], ui)
        engine.step(2)


def test_there_is_no_pause_button_without_fingers(engine):
    g = _open(engine, device="mouse", rocks=FAR)
    engine.step(20)
    x, y, _r = g.view.hud.pause_at()
    assert g.view.hud.touch_a < 0.01 and g.view.hud.button_at((x, y)) is None
    g.input.last_device = "touch"
    assert g.view.hud.button_at((x, y)) == "pause"


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    said = _Said(monkeypatch)
    for mode in ("Classic", "Zen"):
        g = _open(engine, mode, started=False, calm=True, device="touch", rocks=[(0, 1150.0, 640.0)])
        g.input.last_device = "touch"
        a, b = said.now(engine) and list(said.boxes), list(said.things)
        said.now(engine, 1 / 30, 20)
        assert a == said.boxes and b == said.things, "nothing comes, goes or swells before the first move"
    g = _alone(engine, calm=True)
    g.score = 5_000
    assert "5,000" in said.now(engine), "no counting up"
    g._kill_ship("large")
    assert "2 ships left" in said.now(engine), "nor spelling"
    where = said.at("2 ships left")
    said.now(engine, 1 / 60, 20)
    assert said.at("2 ships left") == pytest.approx(where, abs=0.01)
    g = _over(engine, calm=True, up=False)
    _until(engine, lambda: g.over_t > hud3d.FROM + 0.05)
    assert {"48,000", g.ending()[0], "58%", "THE WAY YOU FLEW"} <= said.now(engine), "all at once"


# ---------------------------------------------------------------- small pictures
def test_pictures_are_taken_of_the_things_themselves_one_in_a_frame(engine, monkeypatch):
    g = _open(engine, wave=4, rocks=FAR)
    v = g.view
    faces = v.kit.faces
    faces._made.clear()
    said = _Said(monkeypatch)
    del v.shoot
    taken = []
    for _ in range(len(portraits3d.NAMES)):
        assert "SCORE" in said.now(engine, 1 / 480), "with an outline as long as there is none"
        taken.append(len(faces._made))
    assert taken == [1, 2, 3, 4, 5, 6] and all(v.portrait(name) is not None for name in portraits3d.NAMES)
    seen = {}
    for name in portraits3d.NAMES:
        tex = v.portrait(name)
        px = np.frombuffer(tex.read(), np.uint8).reshape(tex.height, tex.width, 4)
        assert tex.width == tex.height > 90 and px[0, 0, 3] == 0, "there is nothing in the corners"
        solid = px[..., 3] > 250
        assert 0.2 < solid.mean() < 0.95 and px[solid][:, :3].std() > 12
        seen[name] = px[solid][:, :3].mean(axis=0)
    assert seen["small"][2] > seen["small"][0], "ice at the Thaw"
    assert faces.get("tug", "forge") is faces.get("tug", "thaw") and faces.get("large", "forge") is None, "ships look the same everywhere, rocks do not"


def test_every_lamp_of_the_edge_is_lit(engine, monkeypatch):
    """No letters stand in their way any more."""
    lit = []
    monkeypatch.setattr(sky3d.Space, "draw", lambda self, r, look, things, lamps, *a: lit.append((len(self.edge), np.asarray(lamps))))
    _open(engine, draw=True)
    assert lit and all(len(k) == n and (k >= 1.0).all() for n, k in lit)


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.astro_drift as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    art = render_thumbnail(INFO, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(INFO, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()
