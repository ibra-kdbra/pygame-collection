"""Neon Arena's interface: what it says is true and said in time, new kinds of enemies are introduced and hints come when they
help and then stop, the end of a run tells how it went, a press goes on but not by accident, and nothing lies on top of anything
else in any window."""

import datetime
import math

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.neon_arena import art3d, hud3d
from arcadium.games.neon_arena import game as ng
from arcadium.games.neon_arena.waves import PLACES, WAVES

from . import test_neon_arena_3d as kit3d
from .test_neon_arena_3d import _enemy, _finger, _open, _until
from .test_neon_arena_feel import _Ears

yard = kit3d.engine                                     # the same small yard
INFO = by_id("neon_arena")
WINDOWS = ((810, 1080), (960, 1080), (1080, 1080), (1239, 1080), (1280, 1080), (1440, 1080), (1728, 1080), (1920, 1080), (2580, 1080), (3840, 1080))
TODAY = DailyChallenge(datetime.date(2026, 3, 4), "neon_arena", "Survival", 77)
NEWCOMER = ("tips", "shown", "met")


@pytest.fixture
def engine(yard):
    """Every test meets a player who has never played this."""
    yield yard
    yard.settings["reduced_motion"] = False
    saved = yard.storage.game("neon_arena")
    for key in [k for k in saved if k.startswith("best")]:
        del saved[key]
    for told in NEWCOMER:
        yard.storage.game_data("neon_arena").pop(told, None)


def _play(app, mode="Survival", before=None, daily=None):
    """A run in the classic window with nobody in it yet."""
    app.storage.game("neon_arena")["seen_help"] = True
    if before is not None:
        app.storage.submit("neon_arena", before, mode)
    app.launch(INFO, mode, daily=daily)
    g = app.current_game
    g.started, g.invuln, g.queue, g.dir_t = True, 0.0, [], 1e9
    if g.waves_mode:
        g.wave, g.wave_state = 1, "active"
    return g


def _alone(engine, *a, **k):
    """A run in the engine window whose player knows every kind there is, with nobody near."""
    g = _open(engine, *a, foes=[("c", 100, 600)], **k)
    g.view.hud.strange, g.view.hud.meet, g.invuln = set(), None, 99.0
    return g


def _lose(g, by="c", bombs=0, mult=1):
    """A ship runs into one of that kind."""
    g.alive, g.invuln, g.bombs, g.geom_count = True, 0.0, bombs, (mult - 1) * 10
    g._kill_player(by)


# ---------------------------------------------------------------- numbers and words
def test_counts_and_times_are_written_out(app):
    assert [ng.count(n, "ship") for n in (0, 1, 2)] == ["0 ships", "1 ship", "2 ships"] and ng.count(1200, "gem") == "1,200 gems"
    g = _play(app)
    for t, clock in ((0.4, "0:00"), (59.9, "0:59"), (61.0, "1:01"), (725.0, "12:05")):
        g.play_t = t
        assert g.clock == clock


def test_every_quarter_and_every_kind_has_a_name():
    assert set(PLACES) == set(art3d.QUARTERS) and list(ng.KINDS) == list(hud3d.FOES) and set(ng.KINDS) == set(ng.SCORE_BASE) - {"m"}


def test_a_letter_is_lit_for_every_level_or_wave_that_is_done(app):
    g = _play(app)
    for t, lit in ((0.0, 0), (44.9, 0), (45.1, 1), (45.0 * 19 + 1, 19), (45.0 * 25 + 1, 25)):
        g.play_t = t
        assert g.lit == lit
    g = _play(app, "Waves")
    assert g.lit == 0
    g.wave_state = "break"
    assert g.lit == 1
    g.wave, g.wave_state = 2, "active"
    assert g.lit == 1


# ---------------------------------------------------------------- what a run remembers
def test_what_happened_is_counted_as_it_happens(app):
    g = _play(app)
    g.play_t = 10.0
    for kind in "ccwsn":
        e = _enemy(g, kind, 300, 300)
        g.enemies.append(e)
        g._kill_enemy(e)
    small = _enemy(g, "s", 300, 300)
    small.mini = True
    g._kill_enemy(small)
    assert g.downed == {"c": 2, "w": 1, "s": 1, "m": 1, "n": 1, "h": 0} and g.kills == 6
    g.geoms = [[g.px, g.py, 0.0, 0.0, 5.0, 0.0] for _ in range(10)] + [[60.0, 110.0, 0.0, 0.0, 0.01, 0.0] for _ in range(3)]
    g.enemies = []
    app.step(3)
    assert (g.gems_got, g.gems_gone) == (10, 3) and g.climb[-1][1] == 2 and g.climb[-1][0] == pytest.approx(10.0, abs=0.1)
    g.play_t = 20.0
    g._bomb()
    assert g.bombed == [20.0]
    g.play_t = 30.0
    _lose(g, "w", bombs=2, mult=21)
    assert g.losses == [ng.Loss(30.0, "w", 21, 11, 2)] and g.climb[-1] == (30.0, 11)
    times = [t for t, _m in g.climb]
    assert times == sorted(times)


ENDINGS = [                                             # score, best so far, ships lost (by, bombs left, multiplier), bombs used, gems (got, gone), seconds, what it says
    (0, None, [("c", 2, 1)], 0, (0, 0), 20, "Lights out at The Motel", "Moving and firing are apart: do both at once."),
    (900, None, [("c", 2, 1), ("w", 2, 1), ("s", 2, 1)], 0, (0, 0), 20, "Lights out at The Motel", "You still had 2 smart bombs. Every new ship has at least 2."),
    (900, 40_000, [("n", 1, 2), ("n", 0, 1), ("c", 0, 1)], 2, (0, 0), 250, "Lights out at The Diner", "Snakes took 2 of your 3 ships. Only the head can be hurt."),
    (900, None, [("n", 1, 2), ("w", 0, 1), ("c", 3, 1)], 2, (0, 0), 20, "Lights out at The Motel", "You still had 3 smart bombs when the last ship was lost."),
    (900, None, [("n", 1, 2), ("w", 0, 1), ("c", 1, 1)], 2, (10, 90), 20, "Lights out at The Motel", "90 of 100 gems went out before you got there."),
    (900, None, [("n", 1, 2), ("w", 0, 1), ("c", 1, 1)], 2, (90, 10), 82.5, "Lights out at The Motel", "8 s short of level 3."),
    (900, None, [("n", 1, 22), ("w", 0, 12), ("c", 1, 6)], 2, (90, 10), 20, "Lights out at The Motel", "A lost ship took your multiplier from x22 to x11."),
    (900, None, [("n", 1, 2), ("w", 0, 1), ("c", 1, 1)], 2, (90, 10), 20, "Lights out at The Motel", "Ten gems raise the multiplier, and it counts for every hit."),
    (41_000, 40_000, [("c", 2, 1)], 0, (0, 0), 20, "Brighter than ever", "1,000 above your best so far."),
    (39_500, 40_000, [("c", 2, 1)], 0, (0, 0), 20, "So close", "500 more to reach your best."),
    (40_000, 40_000, [("c", 2, 1)], 0, (0, 0), 20, "Level with your best", "One more diamond would have beaten it."),
]


@pytest.mark.parametrize("case", ENDINGS, ids=[c[-1][:28] for c in ENDINGS])
def test_the_end_says_what_would_help(app, case):
    score, best, lost, bombs, gems, seconds, title, tip = case
    g = _play(app, before=best)
    assert g.before == best
    g.play_t = seconds
    g.score, g.kills, g.bombed, (g.gems_got, g.gems_gone) = score, int(score > 0), [1.0] * bombs, gems
    for i, (by, left, mult) in enumerate(lost):
        g.lives = len(lost) - i
        _lose(g, by, left, mult)
    assert g.over and g.ending() == (title, tip) and (g._results["title"], g._results["subtitle"]) == (title, tip)
    assert dict(g._results["stats"]) == {"Level": 1 + int(seconds // 45), "Enemies": int(score > 0), "Best multiplier": f"x{g.best_mult}", "Time": g.clock}


def test_a_cleared_arena_says_so(app):
    g = _play(app, "Waves")
    g.wave, g.wave_state, g.lives = len(WAVES), "break", 2
    assert g.ending() == ("Arena cleared", "All 20 waves, with no ship lost.")
    g.losses.append(ng.Loss(3.0, "c", 1, 1, 0))
    assert g.ending()[1] == "All 20 waves, with 1 ship lost."


def test_a_new_best_is_marked_once_as_it_happens(app, monkeypatch):
    g = _play(app, before=500)
    ears = _Ears(g, monkeypatch)
    for n in (400, 100, 1, 900):
        g._add_score(n, 640, 390)
    assert g.beaten
    app.step(30)
    assert len(ears.named("ne_best")) == 1 and "New best" in {f[2] for f in g.floaters.items}
    assert ears.rumbles.count(ng.RUMBLE["best"][:3]) == 1
    g = _play(app, "Waves")
    ears = _Ears(g, monkeypatch)
    g._add_score(900, 640, 390)
    app.step(30)
    assert not g.beaten and not ears.named("ne_best"), "a first run has nothing to beat"


def test_the_daily_challenge_is_measured_by_today(app):
    g = _play(app, before=90_000, daily=TODAY)
    assert g.before is None
    app.progress.record_daily(TODAY, 1200, INFO)
    g = _play(app, daily=TODAY)
    assert g.before == 1200
    g._add_score(1500, 640, 390)
    assert g.beaten and g.ending() == ("Today's brightest", "300 above today's best so far.")


@pytest.mark.parametrize("mode", ["Survival", "Waves"])
def test_the_classic_window_keeps_its_pace_and_says_the_same(app, mode):
    g = _play(app, mode)
    said = {}
    g.game_over = lambda *_a, **kw: said.update(kw)
    g.lives = 1
    _lose(g)
    assert said["delay"] == 1.6 and (said["title"], said["subtitle"]) == g.ending()
    assert [k for k, _v in said["stats"]] == ["Wave" if mode == "Waves" else "Level", "Enemies", "Best multiplier", "Time"]


def test_a_shoulder_button_sets_off_a_bomb_too(app):
    from arcadium.core import input as inp

    for button in (inp.PAD_LB, inp.PAD_RB):
        g = _play(app)
        g.input.pressed_pad.add(button)
        assert g._read_input()[4], "with both thumbs on the sticks"
        g.input.pressed_pad.clear()
        assert not g._read_input()[4]


def test_a_smart_bomb_spares_nobody_who_comes_while_it_goes_off(app):
    """It once remembered whom it had hit by where they were in memory, and somebody new in the same place got away."""
    g = _play(app)
    g._bomb()
    for _ in range(20):
        g.enemies = [_enemy(g, "w", g.px + 20, g.py)]
        g._update_bomb(ng.BOMB_TIME / 40)
        assert g.enemies[0].dead


# ---------------------------------------------------------------- what is written, and where (GPU)
class _Said:
    """Every word the interface writes in a frame, with the box it takes."""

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


def _under(boxes, x, y, r):
    """What is written under a round button."""
    return [w for w, (bx, by, bw, bh) in boxes if math.hypot(max(bx - x, x - bx - bw, 0), max(by - y, y - by - bh, 0)) < r]


def _over(engine, mode="Survival", score=48_000, best=None, seconds=190.0, mults=(1, 6, 12), lost=("c", "w", "c"), device="keyboard", calm=False, up=True):
    """A run that has just ended; with ``up`` its panel is there, and everything has been counted."""
    if best is not None:
        engine.storage.game("neon_arena")[f"best:{mode}"] = best
    g = _open(engine, mode, level=1.0 if mode == "Survival" else 5, calm=calm, device=device)
    g.queue, g.dir_t, g.enemies = [], 1e9, []
    g.climb = [(seconds * i / len(mults), m) for i, m in enumerate(mults)]
    g.best_mult, g.kills, g.gems_got, g.gems_gone = max(mults), 140, 110, 42
    g.downed.update(c=70, w=40, s=12, m=9, n=6, h=3)
    g.score, g.beaten = score, best is not None and score > best
    for i, by in enumerate(lost):
        g.play_t, g.lives = seconds * (i + 1) / len(lost), len(lost) - i
        _lose(g, by, 1, mults[-1] // (i + 1) or 1)
        g.bombed.append(g.play_t * 0.8)
    g.input.last_device = device
    assert g.over
    if up:
        engine.step(round(60 * (hud3d.FROM + 1.8)))
        assert g._results is not None
    engine.toasts.items.clear()
    return g


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_signs_leave_each_other_room_in_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode, level, best, score, lives in (("Survival", 14.5, 23_400_000, 21_987_654, 6), ("Survival", 14.5, 23_400_000, 21_987_654, 3), ("Waves", 20, None, 0, 6)):
        if best:
            engine.storage.game("neon_arena")[f"best:{mode}"] = best
        g = _alone(engine, mode, level)
        g.input.last_device = "touch"
        g.lives, g.bombs, g.geom_count = lives, 5, 395
        g.score = g.view.hud.shown = score
        g.gifts = 24 if score else 0
        engine.step(60)
        for what in ("bomb", "ship"):
            g._tell("bonus", what=what)
        engine.step(20)
        g._tell("empty")
        engine.step(20)
        words = said.now(engine)
        assert {f"{score:,}", "×40", "MOST", "Bombs full", "Ships full" if lives == 6 else "Extra ship, next at 38,325,000"} <= words
        assert "No smart bomb left" in words or lives == 3, "there is not always room for the longest three"
        assert (f"{best - score + 1:,} TO A NEW BEST" if best else "SCORE") in words
        _clear(said.boxes, ui)
        x, y, r = g.view.hud.pause_at()
        assert g.view.hud.touch_a > 0.9 and r + 4 <= x <= ui[0] - r - 4 and not _under(said.boxes, x, y, r)
        f = g.view.hud.frame
        for w, (bx, by, bw, bh) in said.boxes:
            assert by + bh <= f.top or by >= f.top and w in ("Move", "Aim", "5"), (w, "is on the field", ui)
            assert by + bh <= f.sign[1] or bx + bw <= f.sign[0] or bx >= f.sign[2] or by >= f.sign[3], (w, "is over the old sign", ui)


@pytest.mark.parametrize("ui", WINDOWS)
@pytest.mark.parametrize("device", ["keyboard", "gamepad", "touch"])
def test_the_start_fits_every_window(engine, monkeypatch, ui, device):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode, best in (("Survival", None), ("Waves", 12_345_678)):
        g = _open(engine, mode, started=False, device=device)
        g.view.hud.strange, g.before = set(), best
        for cards in (True, False):
            g.view.hud.cards = cards
            engine.step(40)
            g.input.last_device = device
            words = said.now(engine)
            _clear(said.boxes, ui)
            assert (g.view.hud._goal() in words) == (not cards)
            assert {"touch": "Touch a stick to start", "gamepad": "Move a stick to start", "keyboard": "Press a key or click to start"}[device] in words
            assert device == "touch" or {"Move", "Smart bomb"} <= words
            if device == "touch":
                x, y, r = g.view.hud.pause_at()
                assert not _under(said.boxes, x, y, r)
                bx, by, br = hud3d.bomb_button(ui)
                assert set(_under(said.boxes, bx, by, br)) <= {str(g.bombs)}


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_end_fits_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for kw in (dict(score=1_234_567, best=1_300_000, seconds=1300.0, mults=(1, 9, 22, 38, 40)), dict(score=0, mults=(1,), seconds=4.0, lost=("c",)),
               dict(mode="Waves", score=61_000, best=52_000, lost=("n", "n"), device="gamepad")):
        g = _over(engine, **kw)
        words = said.now(engine)
        x, y, w, h = g.view.hud._panel()
        assert x >= 20 and y >= 20 and x + w <= ui[0] - 20 and y + h + 40 <= ui[1]
        flags = {f"×{k.mult} to ×{k.left}" for k in g.losses}
        letters = set("".join(look.word for look in art3d.LOOKS.values()))
        _clear(said.boxes, ui, but=flags | letters)
        for word, (bx, by, bw, _bh) in said.boxes:
            assert bx >= x + 20 and bx + bw <= x + w - 20 and by >= y + 10, (word, ui)
        assert {f"{g.score:,}", g.ending()[0], f"×{g.best_mult} at best", "MULTIPLIER", *(name for name, _h in ng.KINDS.values())} <= words
        for flag in flags & words:
            fx, fy, fw, fh = said.at(flag)
            for word, (bx, by, bw, bh) in said.boxes:
                assert word == flag or fx + fw <= bx or bx + bw <= fx or fy + fh <= by or by + bh <= fy, (word, flag, ui)
        assert sum(word in letters for word, _b in said.boxes) == 20


# ---------------------------------------------------------------- while you play
def test_the_multiplier_fills_and_falls(engine, monkeypatch):
    g = _alone(engine)
    hud, said = g.view.hud, _Said(monkeypatch)
    g.geom_count = 209
    engine.step(1)
    assert "×21" in said.now(engine)
    g.geoms = [[g.px, g.py, 0.0, 0.0, 5.0, 0.0]]
    engine.step(2)
    assert "×22" in said.now(engine) and hud.since["mult"] < 0.1
    g._kill_player("c")
    words = said.now(engine)
    assert {"×11", "×22", "2 ships left", "MULTIPLIER ×22 TO ×11"} <= words, "what it was falls off"
    engine.step(60)
    assert "×22" not in said.now(engine)
    _until(engine, lambda: g.alive)
    g.invuln, g.lives = 0.0, 2
    g._kill_player("c")
    assert {"Last ship"} <= said.now(engine)
    _until(engine, lambda: g.alive and hud.news is None)
    g.invuln = 99.0
    assert "Last ship" in said.now(engine), "and that stays, where the ships are counted"


def test_the_way_to_a_new_best_is_told(engine, monkeypatch):
    engine.storage.game("neon_arena")["best:Survival"] = 10_000
    g = _alone(engine)
    said = _Said(monkeypatch)
    assert g.before == 10_000 and "BEST 10,000" in said.now(engine)
    g.score = 9_400
    assert "601 TO A NEW BEST" in said.now(engine)
    g._add_score(700, 640, 390)
    engine.step(20)
    assert {"NEW BEST", "New best"} <= said.now(engine)
    engine.step(180)
    words = said.now(engine)
    assert "NEW BEST" in words and "New best" not in words


def test_what_comes_at_once_is_said_one_after_another(engine, monkeypatch):
    g = _alone(engine)
    hud = g.view.hud
    hud.say("One", "", hud3d.GOLD, 2.4)
    hud.say("Two", "", hud3d.GOLD, 2.0)
    hud.say("Three", "", hud3d.GOLD, 2.0)
    seen = []
    for _ in range(420):
        engine.step(1)
        if hud.news is not None and (not seen or seen[-1][0] != hud.news[0]):
            seen.append([hud.news[0], 0])
        elif hud.news is not None:
            seen[-1][1] += 1
    assert [w for w, _n in seen] == ["One", "Two", "Three"] and all(n >= 60 for _w, n in seen)
    hud.say("Four", "", hud3d.GOLD, 2.0)
    hud.say("Five", "", hud3d.PINK, 2.0, now=True)
    assert hud.news[0] == "Five" and not hud.coming, "a lost ship does not wait"


def test_a_new_bomb_flies_to_the_others(engine, monkeypatch):
    drawn = []
    real = hud3d.kit.Icons.draw
    monkeypatch.setattr(hud3d.kit.Icons, "draw", lambda self, c, name, x, y, *a, **k: (drawn.append((name, x, y)), real(self, c, name, x, y, *a, **k))[1])
    for calm in (False, True):
        g = _alone(engine, calm=calm)
        g.score, g.bombs = ng.BOMB_EVERY - 5, 1
        engine.step(30)
        g._add_score(5, 640, 390)
        assert g.bombs == 2
        way = []
        for _ in range(40):
            drawn.clear()
            engine.step(1)
            way.append([x for n, x, _y in drawn if n == "bomb"])
        # with the two that show what the bars bring, there are four of them, and one of those is on its way
        assert {len(w) for w in way} == {4}
        places = [sorted(np.round(w)) for w in way]
        assert (len({tuple(w) for w in places[:28]}) > 20) != calm and places[32:] == [places[-1]] * 8


def test_what_is_said_on_the_field_steps_aside(engine):
    g = _alone(engine)
    hud = g.view.hud
    g.px, g.py = 640.0, 600.0
    hud.say("Wave 9", "", (255, 255, 255), 60.0)
    engine.step(30)
    assert hud.free["news"] > 0.95
    g.py = 130.0
    engine.step(1)
    engine.step(20)
    assert hud.free["news"] < 0.3, "your ship is under it"
    g.py = 600.0
    engine.step(40)
    assert hud.free["news"] > 0.95
    e = _enemy(g, "w", 640, 130)
    g.enemies.append(e)
    for _ in range(20):
        e.x, e.y = 640.0, 130.0                             # (it would wander off)
        engine.step(1)
    assert hud.free["news"] < 0.3, "somebody else is"


# ---------------------------------------------------------------- before the first move
def _tap(engine, key=pygame.K_SPACE):
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        pygame.event.post(pygame.event.Event(kind, key=key, mod=0, unicode="", scancode=0))
        engine.step(1, 1 / 60)


def test_the_drawings_are_for_the_first_three_games_of_each_mode(engine, monkeypatch):
    said = _Said(monkeypatch)
    for n in range(5):
        g = _open(engine, started=False)
        engine.step(30)
        words = said.now(engine)
        assert g.view.hud.cards == (n < hud3d.CARDS_FOR) == ("Fly one way and fire another" in words or "Fly one way" in " ".join(words)), n
        assert g.data.get("shown", {}).get("Survival", 0) == min(n, 5), "a game that was not played does not count"
        _tap(engine)
        assert g.started
    assert _open(engine, "Waves", started=False).view.hud.cards, "another mode has other rules"


@pytest.mark.parametrize(("mode", "best", "words"), [
    ("Survival", None, "Every 45 seconds light another letter of the old sign"), ("Survival", 48_200, "48,200 to beat"),
    ("Waves", None, "20 waves, and a letter of the old signs for each"), ("Waves", 9_100, "9,100 to beat, and 20 waves in all")])
def test_later_games_say_what_there_is_to_beat(engine, mode, best, words):
    if best is not None:
        engine.storage.game("neon_arena")[f"best:{mode}"] = best
    assert _open(engine, mode, started=False).view.hud._goal() == words


# ---------------------------------------------------------------- who is new, and hints
def test_a_new_kind_is_introduced_in_two_games_and_then_no_more(engine, monkeypatch):
    said = _Said(monkeypatch)
    for game in range(3):
        g = _open(engine, foes=[("n", 900, 400), ("n", 300, 400), ("c", 200, 250)])
        hud = g.view.hud
        g.invuln = 99.0
        engine.step(20)
        words = said.now(engine)
        assert (hud.meet is not None and hud.meet[0].kind == "n") == (game < 2) == ("Only the head can be hurt" in words)
        if game < 2:
            assert "Snake" in words and "Diamond" not in words, "one at a time"
            _until(engine, lambda hud=hud: hud.meet is not None and hud.meet[0].kind == "c", 300)
            assert "n" not in hud.strange
            hud.meet[0].dead = True
            engine.step(25)
            assert hud.meet is None, "it goes when they do"
    assert g.data["met"] == {"n": 2, "c": 2}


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
        if tip == "bomb":
            g.enemies = [_enemy(g, "w", g.px + 120 * math.cos(i), g.py + 120 * math.sin(i)) for i in range(5)]
        elif tip == "head":
            hud.clinks = 8
        elif tip == "gems":
            g.gems_gone = 12
        else:
            hud.sat = 4.99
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


def test_the_hint_about_bombs_goes_as_soon_as_one_does(engine):
    g = _alone(engine)
    hud = g.view.hud
    hud.tip = ["bomb", hud._words("bomb"), 1.0]
    g._bomb()
    engine.step(30)
    assert hud.tip is None
    g.enemies = [_enemy(g, "w", g.px + 100, g.py) for _ in range(6)]
    assert not hud._wants("bomb"), "you know"


def test_everybody_is_told_their_own_button(engine):
    g = _open(engine)
    for device, words in (("keyboard", "Space"), ("mouse", "A right click"), ("gamepad", "A or a shoulder button"), ("touch", "The round button")):
        g.input.last_device = device
        assert g.view.hud._words("bomb") == f"{words} sets off a smart bomb"


# ---------------------------------------------------------------- when a run is over
def test_the_end_tells_how_it_went(engine, monkeypatch):
    g = _over(engine, score=48_000, best=60_000, seconds=190.0)
    words = _Said(monkeypatch).now(engine)
    assert {"SURVIVAL   ·   THE MOTEL", "Lights out at The Motel", "48,000", "Best 60,000", "4 letters lit", "×12 at best", "3 ships lost", "3 smart bombs", "3:10",
            "110 of 152 gems picked up", "70", "40", "21", "6", "3"} <= words
    assert "×12 to ×6" in words and g.view.hud.news is None


def test_nothing_new_is_said_once_it_is_over(engine):
    """The last wave is done with, or the last ship lost, just as the next letter comes on."""
    g = _over(engine, up=False)
    hud = g.view.hud
    for kind in ("wave", "yard"):
        g._tell(kind)
        assert hud.news is None and not hud.coming
    g = _alone(engine, "Waves", 20)
    g.enemies, g.queue = [], []
    _until(engine, lambda: g.over, 120)
    engine.step(20)
    assert g.lives > 0 and g.view.hud.news[0] == "Wave 20 clear"
    _until(engine, lambda: g.over_t > hud3d.FROM)
    assert g.view.hud.news is None, "it makes room for the panel"


def test_the_score_is_counted_up_and_the_letters_come_on(engine, monkeypatch):
    g = _over(engine, up=False)
    said = _Said(monkeypatch)
    counted = []
    for _ in range(round(60 * (hud3d.FROM + 1.4))):
        said.now(engine)
        counted += [int(w.replace(",", "")) for w, b in said.boxes if w.replace(",", "").isdigit() and b[3] > 60 and g.over_t > hud3d.FROM]
    assert counted == sorted(counted) and counted[0] < 9_000 and counted[-1] == 48_000 and len(set(counted)) > 15


@pytest.mark.parametrize(("device", "words"), [("keyboard", "Press a key to go on, R to play again"), ("gamepad", "Press A to go on, View to play again"), ("mouse", "Click to go on"),
                                               ("touch", "Tap to go on")])
def test_it_says_how_to_go_on_with_what_you_hold(engine, monkeypatch, device, words):
    g = _over(engine, device=device)
    said = _Said(monkeypatch)
    g.input.last_device = device
    assert words in said.now(engine)


@pytest.mark.parametrize("calm", [False, True])
def test_a_press_goes_on_but_not_by_accident(engine, calm):
    g = _over(engine, up=False, calm=calm)
    _tap(engine)
    engine.step(20)
    assert engine.top is g and g._results is not None, "a hand still on the key skips nothing"
    _until(engine, lambda: g.over_t > ng.SKIP_AFTER + 0.05)
    _tap(engine)
    assert g._results is None and engine.top is not g
    g = _over(engine, up=False, calm=calm)
    _until(engine, lambda: engine.top is not g)
    assert g.over_t == pytest.approx(ng.LOOK_FOR, abs=0.1), "and by itself it goes on too"


def test_r_is_straight_back_at_it(engine):
    g = _over(engine, up=False)
    _until(engine, lambda: g.over_t > 0.6)
    _tap(engine, pygame.K_r)
    now = engine.top
    assert now is not g and now is engine.current_game and not now.over and now.score == 0 and now.before == 48_000, "and the run counted"


def test_escape_goes_on_like_any_other_key(engine):
    g = _over(engine, up=False)
    _until(engine, lambda: g.over_t > ng.SKIP_AFTER + 0.05)
    _tap(engine, pygame.K_ESCAPE)
    assert g._results is None and engine.top is not g and engine.current_game is g


@pytest.mark.parametrize("ui", [(810, 1080), (960, 1080), (1240, 1080), (1440, 1080), (1920, 1080)])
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
        assert x0 >= 0 and y0 >= 0 and x1 <= ui[0] and y1 <= ui[1]
        for w, (x, y, bw, bh) in rest:
            assert x >= x1 or x + bw <= x0 or y >= y1 or y + bh <= y0, (w, "is under the notice", ui)
        return y1

    g = _alone(engine, level=6.5)
    assert check(g) < g.view.hud.frame.top, "nor over the field"
    check(_over(engine, best=50_000, score=49_000))


# ---------------------------------------------------------------- touch, and less motion
def test_a_finger_on_the_pause_button_pauses_and_steers_nothing(engine):
    g = _alone(engine, device="touch")
    ui = g.view.ui_size
    engine.step(20)
    _finger(pygame.FINGERDOWN, 4, g.view.hud.pause_at()[:2], ui)
    engine.step(2)
    assert engine.top is not g and engine.current_game is g and g.sticks == {"L": None, "R": None}
    _finger(pygame.FINGERUP, 4, g.view.hud.pause_at()[:2], ui)
    engine.step(2)


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    said = _Said(monkeypatch)
    _open(engine, device="touch", calm=True)
    g = _open(engine, started=False, calm=True)
    a = said.now(engine) and list(said.boxes)
    said.now(engine, 1 / 30, 20)
    assert a == said.boxes, "nothing comes, goes or swells before the first move"
    g = _alone(engine, calm=True)
    g.score = 5_000
    assert "5,000" in said.now(engine), "no counting up"
    g.geom_count = 210
    g._kill_player("c")
    assert "×22" not in said.now(engine), "nothing falls"
    where = said.at("2 ships left")
    said.now(engine, 1 / 60, 20)
    assert said.at("2 ships left") == pytest.approx(where, abs=0.01)
    g = _over(engine, calm=True, up=False)
    _until(engine, lambda: g.over_t > hud3d.FROM + 0.05)
    assert {"48,000", g.ending()[0], "×12 to ×6"} <= said.now(engine), "all at once"


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.neon_arena as pkg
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
