"""Paddle Duel's interface: a result that can still be bettered after the first win, words about a match that are true, hints that come
when they help and then stop, a photograph at the end, a press that goes on but not by accident, and in no window anything on top of
anything else, or over the court while the ball is on it."""

import math

import numpy as np
import pygame
import pytest

from arcadium.engine.canvas import Canvas
from arcadium.games.base import by_id
from arcadium.games.paddle_duel import WIN, art3d, as_score, cast3d, hud3d, result
from arcadium.games.paddle_duel import cpu as cpus
from arcadium.games.paddle_duel import game as pd

from . import test_paddle_duel_3d as kit3d
from .test_paddle_duel_3d import EASY, FIELD, HARD, TWO, USUAL, _finger, _key, _open

table = kit3d.engine                                    # the same window
INFO = by_id("paddle_duel")
WINDOWS = ((810, 1080), (960, 1080), (1080, 1080), (1263, 1080), (1264, 1080), (1279, 1080), (1280, 1080), (1440, 1080), (1728, 1080), (1920, 1080), (2580, 1080), (3840, 1080))
KEPT = ("won", "lost", "row", "rallies", "shown", "tips", "told")


def _forget(app):
    app.settings["reduced_motion"] = False
    app.toasts.items.clear()
    saved = app.storage.game("paddle_duel")
    for key in [k for k in saved if k.startswith("best")]:
        del saved[key]
    for what in KEPT:
        app.storage.game_data("paddle_duel").pop(what, None)
    pd.TONIGHT[:] = [0, 0]


@pytest.fixture
def engine(table):
    """Every test meets somebody who has never played this."""
    _forget(table)
    yield table
    _forget(table)


@pytest.fixture
def classic(app):
    app.storage.game("paddle_duel")["seen_help"] = True
    pd.TONIGHT[:] = [0, 0]
    yield app
    pd.TONIGHT[:] = [0, 0]


def _know(app, mode, **what):
    """The save file of somebody who has played here before: won, lost, row, rallies, and the best result."""
    if "best" in what:
        app.storage.game("paddle_duel")[f"best:{mode}"] = what.pop("best")
    for k, v in what.items():
        app.storage.game_data("paddle_duel").setdefault(k, {})[mode] = v


def _play(app, mode=USUAL):
    """A match in the classic window, with the ball on its way."""
    app.launch(INFO, mode)
    g = app.current_game
    g.state = "play"
    return g


def _score(g, side, hits=3, how="", off=30.0):
    """Somebody makes a point: after so many hits, in this way, and as far out of the other one's reach."""
    b = g.ball
    g.state, g.rally, g.best_rally = "play", hits, max(g.best_rally, hits)
    g.struck = None if how == "serve" else (side, 0.9 if how == "end" else 0.1, 0.9 if how == "curve" else 0.0)
    b.x, b.vx, b.vy = (FIELD.right if side == 0 else FIELD.x), (900.0 if side == 0 else -900.0), 0.0
    b.y = float(FIELD.centery)
    g.paddle_y[1 - side] = b.y - g.ph / 2 - pd.BALL_R * 0.8 - off
    g._goal(side)


def _story(g, words, off=30.0):
    """A whole match, point by point: who made it (a capital: you, or Player 1), how (s, c, e, or p for a plain one), after how many
    hits."""
    for word in words.split():
        _score(g, 0 if word[0].isupper() else 1, int(word[1:]), {"s": "serve", "c": "curve", "e": "end"}.get(word[0].lower(), ""), off)


CLOSE = "P3 p5 P4 p2 P6 p4 P3 p5 P4 p2 P6 p4"           # six all


# ---------------------------------------------------------------- what a match counts
def test_every_result_has_its_place():
    """The more points you make when you lose, and the fewer you leave when you win, the better."""
    ladder = [(n, 7) for n in range(7)] + [(7, n) for n in range(6, -1, -1)]
    counts = [as_score(*r) for r in ladder]
    assert counts == sorted(set(counts)) and WIN not in counts
    assert [result(n) for n in counts] == [f"{a}–{b}" for a, b in ladder]
    assert result(7) == "Won" and as_score(6, 7) < 7 < as_score(7, 6), "what older saves hold still counts as a win"


def test_a_better_win_is_a_new_best_and_a_worse_one_is_not(classic):
    seen = []
    for words, title, best in (("p3 p3 P3 P3 P3 P3 P3 P3 P3", "The match is yours", "7–2"), ("p3 p3 p3 P3 P3 P3 P3 P3 P3 P3", "Back from 0–3", "7–2"), ("p3 P3 P3 P3 P3 P3 P3 P3", "Your finest win yet", "7–1")):
        g = _play(classic)
        _story(g, words)
        got = g._results
        seen.append((got["title"], got["new_best"]))
        assert seen[-1][0] == title and INFO.fmt(got["best"], USUAL) == best and g.beaten == (title == "Your finest win yet")
        assert g.info.fmt(got["score"], USUAL) == f"7–{g.scores[1]}"
    assert [new for _t, new in seen] == [True, False, True]


def test_two_people_have_no_best_but_an_evening(classic):
    for words, tonight, tip in (("P3 " * 7, [1, 0], "The first match tonight. Who wants to play again?"), ("p3 " * 7, [1, 1], "Tonight it stands 1 all."),
                                ("P1 p2 " + "p3 " * 6, [1, 2], "Tonight it stands 2–1 for Player 2.")):
        g = _play(classic, TWO)
        _story(g, words)
        assert tonight == pd.TONIGHT and g.ending()[1] == tip and g.ending()[0] == f"Player {g.winner + 1} wins"
        assert g._results["best"] is None and not g._results["new_best"] and INFO.fmt(g._results["score"], TWO).startswith("7–")
        assert ("Tonight", f"{tonight[0]}–{tonight[1]}") in g._results["stats"]


def test_matches_against_everybody_are_counted_for_themselves(classic):
    for mode, words, book in ((USUAL, "P3 " * 7, (1, 0, 1)), (USUAL, "P3 " * 7, (2, 0, 2)), (HARD, "p3 " * 7, (0, 1, 0)), (USUAL, "p3 " * 7, (2, 1, 0)), (USUAL, "P3 " * 7, (3, 1, 1))):
        g = _play(classic, mode)
        _story(g, words)
        assert tuple(g.stand.values()) == book
        assert ("Matches won", f"{book[0]} of {book[0] + book[1]}") in g._results["stats"]


def test_a_save_file_that_makes_no_sense_does_no_harm(classic):
    data = classic.storage.game_data("paddle_duel")
    data.update(won="many", lost={USUAL: -4}, row={USUAL: True}, rallies={USUAL: "17"}, tips=[1, 2], shown=None)
    classic.storage.game("paddle_duel")[f"best:{USUAL}"] = "high"
    g = _play(classic)
    assert g.before is None and g.longest == 0 and g.stand == {"won": 0, "lost": 0, "row": 0}
    _story(g, "P9 " * 7)
    assert g.stand == {"won": 1, "lost": 0, "row": 1} and data["rallies"] == {USUAL: 9}


@pytest.mark.parametrize("how", ["serve", "curve", "end", ""])
def test_how_a_point_was_made_is_remembered(classic, how):
    g = _play(classic)
    _score(g, 1, 0 if how == "serve" else 4, how, off=70.0)
    p, = g.points
    assert (p.side, p.hits, p.how) == (1, 0 if how == "serve" else 4, how) and p.off == pytest.approx(70.0, abs=0.01) and p.speed == 900.0


def test_a_paddle_knows_what_it_did_to_the_ball(classic):
    g = _play(classic)
    for off, vy, counts in ((0.0, 0.0, (1, 0, 0)), (52.0, 0.0, (2, 0, 1)), (0.0, 700.0, (3, 1, 1)), (-50.0, -700.0, (4, 2, 2))):
        g.ball.y, g.paddle_vy[0] = g.paddle_y[0] + off, vy
        g._paddle_hit(0)
        assert (g.returns, g.curved, g.ended) == counts
    g._paddle_hit(1)
    assert g.returns == 4, "what the other one does is not your doing"


def test_the_longest_rally_is_announced_once_and_kept_at_once(classic, monkeypatch):
    heard = []
    monkeypatch.setattr(classic.audio, "play", lambda name, *a, **k: heard.append(name))

    def rally(g, hits):
        g.state, g.rally = "play", 0
        for i in range(hits):
            g._paddle_hit(i % 2)
        _score(g, 1, hits)
        for _ in range(12):
            g._sounds(1 / 60)

    g = _play(classic)
    rally(g, 9)
    assert "pd_best" not in heard, "the first one has nothing to beat"
    assert classic.storage.game_data("paddle_duel")["rallies"] == {USUAL: 9}, "even if this match is never played to its end"
    g = _play(classic)
    assert g.longest == 9
    rally(g, 9)
    assert "pd_best" not in heard
    rally(g, 11)
    assert heard.count("pd_best") == 1
    rally(g, 13)
    assert heard.count("pd_best") == 1 and classic.storage.game_data("paddle_duel")["rallies"] == {USUAL: 13}
    _know(classic, HARD, rallies=2)
    g = _play(classic, HARD)
    rally(g, 4)
    assert heard.count("pd_best") == 1, "three hits are nothing to talk about"


# ---------------------------------------------------------------- what is said about it
ENDINGS = [                      # mode, what is known, the match, how far off each ball was, title, tip
    (EASY, {}, "P3 " * 7, 30, "Seven to nothing", "There is somebody better in the Salon: try Vs CPU."),
    (USUAL, {}, "P3 " * 7, 30, "Seven to nothing", "There is somebody better upstairs: try Vs CPU Hard."),
    (HARD, {}, "P3 " * 7, 30, "Seven to nothing", "Nobody in this house plays better than that."),
    (USUAL, dict(won=5, row=2), "p3 " + "P3 " * 7, 30, "The match is yours", "That makes 3 wins in a row."),
    (USUAL, dict(best=11), "p3 p3 " + "P3 " * 7, 30, "Your finest win yet", "It was 7–3 until now."),
    (USUAL, dict(best=7), "p3 p3 p3 " + "P3 " * 7, 30, "Back from 0–3", "7–3: the fewer points you leave, the better it counts."),
    (USUAL, dict(best=13), "p3 p3 " + "P3 " * 7, 30, "The match is yours", "There is somebody better upstairs: try Vs CPU Hard."),
    (HARD, dict(best=13), "p3 p3 " + "P3 " * 7, 30, "The match is yours", "7–2: the fewer points you leave, the better it counts."),
    (USUAL, dict(best=13), "p3 p3 C3 C5 C4 P3 P3 P3 P3", 30, "The match is yours", "3 of your points curved past the paddle."),
    (USUAL, dict(best=13), "p3 p3 E3 E5 C4 E3 P3 P3 P3", 30, "The match is yours", "3 of your points came off the end of the paddle."),
    (USUAL, dict(best=13), CLOSE + " P4", 30, "By a single point", "7–6: the fewer points you leave, the better it counts."),
    (USUAL, dict(best=13), "p3 p3 p3 p3 " + "P3 " * 7, 30, "Back from 0–4", "7–4: the fewer points you leave, the better it counts."),
    (USUAL, dict(best=3), "P3 P3 P3 P3 P3 p3 p3 p3 p3 p3 p3 p3", 10, "Closer than ever", "3–7 was your best until now. 7 balls missed your paddle by a hair. That is practice."),
    (USUAL, dict(best=6), CLOSE + " p4", 200, "One point short", "Go back to the middle after every hit: most balls were far out of reach."),
    (HARD, dict(best=6), "P3 P3 P3 P3 " + "p9 " * 7, 60, "It slipped away", "You led 4–0. From the seventh hit on both paddles shrink: go for the point before that."),
    (HARD, dict(best=6), "s0 s0 s0 p3 p4 p5 p3", 60, "{Who} wins", "3 balls went past before you touched them: wait in the middle."),
    (EASY, dict(best=6), "p3 " * 7, 60, "{Who} wins", "{Who} is slow to see where a shot is going: curve it, or send it off a rail."),
    (USUAL, dict(best=6), "p3 " * 7, 60, "{Who} wins", "{Who} is sure of a straight ball: let it curve, or send it off a rail."),
    (HARD, dict(best=6), "p3 " * 7, 60, "{Who} wins", "A straight ball hardly ever gets past {who}: let it curve, or send it off a rail."),
    (TWO, {}, "P3 P3 P3 P3 " + "p3 " * 7, 60, "Back from 0–4", "The first match tonight. Who wants to play again?"),
]


@pytest.mark.parametrize("case", ENDINGS, ids=[f"{c[0]}: {c[4]}, {c[5][:16]}" for c in ENDINGS])
def test_the_end_says_what_is_true(classic, case):
    mode, known, words, off, title, tip = case
    _know(classic, mode, **known)
    g = _play(classic, mode)
    _story(g, words, float(off))
    assert g.over and (g._results["title"], g._results["subtitle"]) == (title.format(Who="The CPU"), tip.format(Who="The CPU", who="the CPU")) == g.ending()


def test_it_says_what_you_never_tried(classic):
    for returns, curved, ended, tip in ((14, 0, 9, "Move your paddle as you hit: the ball curves, and the CPU doesn't expect that."), (16, 5, 1, "The ends of your paddle send the ball off at an angle: use them."),
                                        (16, 5, 5, "The CPU is sure of a straight ball: let it curve, or send it off a rail."), (6, 0, 0, "The CPU is sure of a straight ball: let it curve, or send it off a rail.")):
        classic.storage.game_data("paddle_duel").pop("told", None)
        g = _play(classic)
        g.returns, g.curved, g.ended = returns, curved, ended
        _story(g, "P1 " + "p3 " * 7, 60.0)
        assert g.ending()[1] == tip
    _know(classic, USUAL, best=13)
    g = _play(classic)
    g.returns = 14
    _story(g, "p1 p1 " + "P3 " * 7)
    assert g.ending()[1] == "Move your paddle as you hit, and the ball curves."


def test_both_windows_say_the_same(classic, engine):
    """But for the names of those who can only be seen in one of them."""
    for mode, known, words, off, title, tip in ENDINGS:
        _forget(engine)
        _know(engine, mode, **known)
        g = _open(engine, mode)
        _story(g, words, float(off))
        who = "The CPU" if g.two_players else cast3d.WHO[g.view.look.who].name
        assert g.ending() == (title.format(Who=who), tip.format(Who=who, who=who[0].lower() + who[1:])) and g._results["title"] == g.ending()[0]
    assert set(pd.RIVALS) == {EASY, USUAL, HARD} and all(cast3d.WHO[art3d.LOOKS[art3d.room_of(m)].who].name.lower() == name.lower() for m, name in pd.RIVALS.items())


def test_the_classic_results_say_all_of_it_too(classic, monkeypatch):
    from arcadium.hub import overlays

    said = []
    for name in ("draw_text", "draw_vtext"):
        real = getattr(overlays, name)
        monkeypatch.setattr(overlays, name, lambda surf, words, *a, real=real, **k: (said.append(str(words)), real(surf, words, *a, **k))[1])
    _know(classic, HARD, best=3)
    g = _play(classic, HARD)
    _story(g, "P3 P3 P3 P3 " + "p9 " * 7)
    while classic.top is g:
        classic.step(1)
    said.clear()
    classic.step(100)
    assert g.ending()[1].startswith("3–7 was your best") and g.ending()[1] in {f"{a} {b}" for a, b in zip(said, said[1:], strict=False)}
    assert "4–7" in said and not {result(n) for n in range(15) if n not in (3, 4)} & set(said)


# ---------------------------------------------------------------- what is written, and where
class _Said:
    """Every word the interface writes in a frame, with the box it takes, and every plate."""

    def __init__(self, monkeypatch):
        self.boxes, self.plates = [], []
        real, H = Canvas.text, hud3d.Hud
        lacquer, board = H._lacquer, H._board

        def text(c, words, x, y, size=24.0, color=(238, 238, 242), *a, **k):
            box = real(c, words, x, y, size, color, *a, **k)
            if words and (len(color) < 4 or color[3] > 8):
                self.boxes.append((str(words), box))
            return box

        monkeypatch.setattr(Canvas, "text", text)
        monkeypatch.setattr(H, "_lacquer", lambda hud, c, x, y, w, h, *a, **k: (self.plates.append((x, y, w, h)), lacquer(hud, c, x, y, w, h, *a, **k))[1])
        monkeypatch.setattr(H, "_board", lambda hud, c, x, y, w, h, *a, **k: (self.plates.append((x, y, w, h)), board(hud, c, x, y, w, h, *a, **k))[1])

    def now(self, app, dt=1 / 60, steps=1):
        for _ in range(steps):
            self.boxes.clear()
            self.plates.clear()
            app.step(1, dt)
        return {w for w, _box in self.boxes}

    def at(self, words):
        return next(box for w, box in self.boxes if w == words)


def test_the_results_say_all_of_it_and_do_not_count_up_to_a_result(engine, monkeypatch):
    """7–3 is not a number: there is nothing between nought and that. And the tip is there to its end."""
    from arcadium.shell.screens import ResultsSheet

    said = _Said(monkeypatch)
    for words, tip in (("P3 P3 P3 P3 " + "p9 " * 7, 2), ("p3 p3 p3 " + "P3 " * 7, 1)):
        g = _over(engine, words, HARD, best=14)
        _tap(engine)
        engine.step(1)
        assert isinstance(engine.top, ResultsSheet) and len(engine.top.lines) == tip and " ".join(engine.top.lines) == g.ending()[1]
        for _ in range(100):
            told = said.now(engine)
            assert result(g.final) in told or engine.top.appear < 0.1
            assert not {result(n) for n in range(15) if n not in (g.final, 14)} & told
        assert {*engine.top.lines, "Final score"} <= told


def _window(engine, monkeypatch, ui):
    monkeypatch.setattr(type(engine.engine.gfx), "ui_size", ui, raising=False)


def _apart(a, b, by=0.0):
    (x, y, w, h), (x2, y2, w2, h2) = a, b
    return x + w <= x2 + by or x2 + w2 <= x + by or y + h <= y2 + by or y2 + h2 <= y + by


def _tidy(boxes, ui):
    """Everything is said to its end, inside the window, and not on top of anything else."""
    assert boxes
    for i, (w, (x, y, bw, bh)) in enumerate(boxes):
        assert not w.endswith("…"), w
        assert x >= 4 and y >= 0 and x + bw <= ui[0] - 4 and y + bh <= ui[1], (w, ui)
        for w2, other in boxes[i + 1:]:
            assert _apart((x, y, bw, bh), other, 1.0), (w, w2, ui)


def _court(g):
    """The box of the window that the court fills."""
    at = [g.view.screen(x, y) for x, y in ((FIELD.x, FIELD.y), (FIELD.right, FIELD.y), (FIELD.right, FIELD.bottom), (FIELD.x, FIELD.bottom))]
    x0, y0 = min(p[0] for p in at), min(p[1] for p in at)
    return x0, y0, max(p[0] for p in at) - x0, max(p[1] for p in at) - y0


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_cards_and_the_rally_fit_every_window_and_keep_off_the_court(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    _know(engine, USUAL, rallies=128)
    for mode in INFO.modes:
        g = _open(engine, mode, scores=(6, 6), rally=112 if mode == USUAL else 31, ball=(640, 390, 1, 0), device="touch")
        monkeypatch.setattr(g, "_step_ball", lambda _dt: None)
        words = said.now(engine, 1 / 30, 40)
        assert {*hud3d.names(g), "Match point", "6", f"Rally {g.rally}"} <= words and ("Longest 128" in words) == (mode == USUAL)
        _tidy(said.boxes, ui)
        assert len(said.plates) == 5 and all(_apart(p, _court(g)) for p in said.plates)
        assert all(_apart(p, q) for i, p in enumerate(said.plates) for q in said.plates[i + 1:])
        x, y, r = g.view.hud.pause_at()
        assert g.view.hud.touch_a > 0.9 and all(_apart((x - r, y - r, 2 * r, 2 * r), p) for p in [*said.plates, _court(g)])


@pytest.mark.parametrize("ui", WINDOWS)
@pytest.mark.parametrize("device", ["keyboard", "mouse", "gamepad", "touch"])
def test_the_start_fits_every_window(engine, monkeypatch, ui, device):
    """In somebody's first match, and with the longest there is to say in a later one. The ball, both paddles, the hat of whoever sits
    across and the score are to be seen all the while."""
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for mode in INFO.modes:
        for new in (True, False):
            _forget(engine)
            if not new:
                pd.TONIGHT[:] = [21, 19]
                _know(engine, mode, won=123, lost=108, row=17, rallies=128, best=14)
                engine.storage.game_data("paddle_duel")["shown"] = {"matches": 40}
            g = _open(engine, mode, device=device)
            v, hud = g.view, g.view.hud
            words = said.now(engine, 1 / 30, 30)
            assert hud.cards == new and (set(hud3d.KNOW[0].split()) <= set(" ".join(words).split())) == new
            caps = hud.keys()
            assert {key for key, _what in caps} <= words
            _tidy(said.boxes, ui)
            assert not any(_apart(b, p) for p in said.plates[-1:] for w, b in said.boxes if w.endswith("to start")), "it is on the edge of the panel"
            panel, plates = said.plates[-1], said.plates
            low = panel[1] - 30
            assert v.screen(640, 390)[1] < low - 60 and all(v.screen(g.paddle_x(s), 390 + pd.PADDLE_H / 2)[1] < low for s in (0, 1))
            assert panel[0] >= 8 and panel[0] + panel[2] <= ui[0] - 8 and panel[1] + panel[3] <= ui[1] - 8
            assert all(_apart(p, q) for i, p in enumerate(plates) for q in plates[i + 1:])
            assert all(_apart(p, _court(g)) for p in plates[:-1])
            if mode != TWO:
                box = plates[2]
                assert np.allclose(box, hud.across_at()) and hud.stood() in words
                assert hud.stood() == ("Your first match" if new else "You have won 123 of 231, 17 in a row")
                u, up = art3d.on_screen(v.camera(), v.aspect, cast3d.SEAT, 0.60, 0.0)
                assert box[1] + box[3] < up * ui[1] and (u * ui[0] > box[0]), "over his hat, and not over him"


def test_the_drawings_are_for_the_first_three_matches(engine, monkeypatch):
    said = _Said(monkeypatch)
    seen = []
    for _ in range(5):
        g = _open(engine)
        seen.append("First to seven" in " ".join(said.now(engine)))
        _key(engine, pygame.K_SPACE)
        engine.step(2)
        _key(engine, pygame.K_SPACE, False)
        engine.step(1)
        assert g.state == "serve"
    assert seen == [False, False, False, True, True]


def test_later_matches_say_what_there_is_to_beat(engine):
    engine.storage.game_data("paddle_duel")["shown"] = {"matches": 9}
    assert _open(engine).view.hud.goal() == ["First to seven"]
    _know(engine, USUAL, best=12, rallies=18)
    assert _open(engine).view.hud.goal() == ["First to seven", "Best 7–2", "Longest rally 18"]
    _know(engine, HARD, best=4)
    assert _open(engine, HARD).view.hud.goal() == ["First to seven", "Best 4–7"]
    _know(engine, EASY, best=7)
    assert _open(engine, EASY).view.hud.goal() == ["First to seven", "Won before"]
    pd.TONIGHT[:] = [2, 1]
    assert _open(engine, TWO).view.hud.goal() == ["First to seven", "Tonight 2–1"]


def test_whoever_sits_across_plays_as_he_is_said_to():
    """Slow, sharp and quick, easy on his guests or not, troubled by curves, and one who curves the ball himself: the opponents' own numbers."""
    assert set(hud3d.MANNERS) == set(cast3d.WHO)
    (slow, sharp, quick), (easy, _usual, hard) = cpus.REACT, cpus.AIM
    assert slow > 0.3 > sharp > 0.1 > quick and easy < 0.4 < hard
    assert all(curved > 1.5 * straight for straight, curved in list(zip(cpus.ERROR, cpus.CURVED, strict=True))[1:]) and cpus.SLICE[:2] == (0.0, 0.0) < cpus.SLICE[1:]


# ---------------------------------------------------------------- while it is played
def test_a_number_turns_over_and_no_other(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, scores=(3, 2), rally=4, ball=(640, 390, 1, 0))
    monkeypatch.setattr(g, "_step_ball", lambda _dt: None)
    said.now(engine, 1 / 30, 30)
    assert [w for w, _b in said.boxes if w.isdigit()] == ["3", "2"]
    y = said.at("3")[1]
    _score(g, 0, 4, "curve")
    ways = []
    for _ in range(40):
        said.now(engine)
        now = {w: b[1] for w, b in said.boxes if w.isdigit()}
        assert now["2"] == pytest.approx(y, abs=0.01)
        ways.append((now.get("3"), now["4"]))
        assert {"Your point", "It curved past the paddle"} <= {w for w, _b in said.boxes}
    old = [a for a, _b in ways if a is not None]
    assert old[0] == pytest.approx(y, abs=25) and min(old) < y - 60 and 15 < len(old) < 35, "the old one leaves upwards"
    assert ways[0][1] > y + 60 and ways[-1] == (None, pytest.approx(y, abs=0.01)), "and the new one comes from below"


def test_what_is_said_about_a_point(engine, monkeypatch):
    said = _Said(monkeypatch)
    for mode, side, hits, how, words in ((USUAL, 0, 0, "serve", {"Your point", "Straight from the serve"}), (USUAL, 1, 4, "end", {"Point to the Croupier", "Off the end of the paddle"}),
                                         (TWO, 1, 12, "curve", {"Point to Player 2", "After 12 hits"}), (TWO, 0, 3, "", {"Point to Player 1"})):
        g = _open(engine, mode, ball=(640, 390, 1, 0))
        monkeypatch.setattr(g, "_step_ball", lambda _dt: None)
        engine.step(40)                                           # (what was there before the match has gone)
        _score(g, side, hits, how)
        assert words <= said.now(engine, 1 / 60, 12)
        over = {w for w, b in said.boxes if not _apart(b, _court(g))}
        assert over == words, "nothing else stands over the court"


def test_match_point_comes_out_from_under_the_card(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, scores=(5, 2), rally=4, ball=(640, 390, 1, 0))
    assert "Match point" not in said.now(engine)
    _score(g, 0, 4)
    tops = []
    for _ in range(50):
        if "Match point" in said.now(engine):
            tops.append(said.at("Match point")[1])
    assert tops == sorted(tops) and tops[-1] - tops[0] > 25 and "Match point" in said.now(engine)
    assert said.at("Match point")[0] < 960, "yours"


def test_the_longest_rally_is_told_while_it_is_played(engine, monkeypatch):
    said = _Said(monkeypatch)
    _know(engine, USUAL, rallies=7)
    g = _open(engine, rally=6, ball=(640, 390, 1, 0))
    monkeypatch.setattr(g, "_step_ball", lambda _dt: None)
    assert {"Rally 6", "Longest 7"} <= said.now(engine, 1 / 60, 20)
    g._paddle_hit(0)
    assert {"Rally 7", "Longest 7"} <= said.now(engine)
    g._paddle_hit(1)
    assert {"Rally 8", "Longest yet"} <= said.now(engine) and g.view.hud.best_age < 0.1


# ---------------------------------------------------------------- hints
HINTS = {                        # which: what makes it one that helps, and what makes it useless
    "short": (dict(hits=11), dict(hits=5)),
    "middle": (dict(hits=3, off=220.0), dict(hits=3, off=100.0)),
    "swipe": (dict(hits=3, returns=9), dict(hits=3, returns=9, curved=2, ended=5)),
    "ends": (dict(hits=3, returns=20, curved=3, ended=1), dict(hits=3, returns=20, curved=3, ended=5)),
}


def _hint(engine, said, hits, off=40.0, returns=0, curved=0, ended=0, side=1):
    """A match in which somebody has just lost such a point: the hint that comes, if one does."""
    g = _open(engine, ball=(640, 390, 1, 0))
    g.returns, g.curved, g.ended = returns, curved, ended
    _score(g, side, hits, off=off)
    said.now(engine, 1 / 60, 50)
    tip = g.view.hud.tip
    assert tip is None or tip[0] in {w for w, _b in said.boxes}
    return g, tip and tip[0]


@pytest.mark.parametrize("tip", hud3d.TIPS)
def test_each_hint_has_its_moment_and_comes_twice_at_most(engine, monkeypatch, tip):
    said = _Said(monkeypatch)
    helps, useless = HINTS[tip]
    words = hud3d.Hud._words(tip)
    assert _hint(engine, said, **useless)[1] is None
    for _ in range(2):
        g, got = _hint(engine, said, **helps)
        assert got == words
        g.view.hud.tip = None
        _score(g, 1, helps["hits"], off=helps.get("off", 40.0))
        said.now(engine, 1 / 60, 50)
        assert g.view.hud.tip is None or g.view.hud.tip[0] != words, "once in a match"
    assert _hint(engine, said, **helps)[1] is None, "and that is enough"
    assert engine.storage.game_data("paddle_duel")["tips"][tip] == 2


@pytest.mark.parametrize("ui", WINDOWS)
def test_hints_fit_below_the_court(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    for tip in hud3d.TIPS:
        _forget(engine)
        g, got = _hint(engine, said, **HINTS[tip][0])
        said.now(engine, 1 / 60, 10)
        box = said.at(got)
        assert box[1] > sum(_court(g)[1::2]), "below the court"
        _tidy(said.boxes, ui)


def test_a_hint_goes_when_the_next_rally_has_begun(engine, monkeypatch):
    said = _Said(monkeypatch)
    g, got = _hint(engine, said, **HINTS["short"][0])
    monkeypatch.setattr(g, "_step_ball", lambda _dt: None)
    g.state, g.rally = "play", 2
    assert got in said.now(engine, 1 / 60, 10)
    g.rally = 3
    assert got not in said.now(engine, 1 / 60, 40) and "Rally 3" in {w for w, _b in said.boxes}, "the plate is wanted for that"


# ---------------------------------------------------------------- when a match is over
def _over(engine, words="C5 p9 E3 C12 p4 P7 C6 e8 E19 C4", mode=USUAL, device="keyboard", calm=False, up=True, tonight=(0, 0), **known):
    """A match that has just been played to its end, and the panel about it (``up``: with all its points)."""
    _forget(engine)
    pd.TONIGHT[:] = tonight
    _know(engine, mode, **known)
    g = _open(engine, mode, device=device, calm=calm)
    g.view.photograph = lambda gfx: None                          # (a rendered one takes its time, and has a test of its own)
    g.top_speed, g.returns, g.curved, g.ended = 1236.0, 40, 9, 9
    _story(g, words)
    g.play_time = 143.0
    if up:
        engine.step(math.ceil((hud3d.FROM + 1.9 - g.over_t) * 30), 1 / 30)
    g.input.last_device = device
    return g


LONG_ONE = "S0 p9 e13 C22 p4 P7 c6 E8 p19 C4 e5 P31 c44"           # thirteen points, all the signs


@pytest.mark.parametrize("ui", WINDOWS)
def test_the_end_fits_every_window(engine, monkeypatch, ui):
    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    known = dict(won=123, lost=108, row=17, rallies=128, best=3)
    for mode, words, device in ((USUAL, "C5 p9 E3 C12 p4 P7 C6 e8 E19 C4", "keyboard"), (HARD, LONG_ONE, "gamepad"), (EASY, "P3 " * 7, "touch"), (HARD, "P3 P3 P3 P3 " + "p9 " * 7, "mouse"), (TWO, LONG_ONE, "keyboard"), (TWO, "p3 " * 7, "touch")):
        for know in ({}, known):
            g = _over(engine, words, mode, device, tonight=(20, 18), **know)
            told = said.now(engine)
            _tidy(said.boxes, ui)
            assert g.ending()[0] in told and {str(g.scores[0]), str(g.scores[1])} <= told, "how it ended"
            x, y, w, h = said.plates[-1]
            assert len(said.plates) == 1 and x >= 8 and y >= 8 and x + w <= ui[0] - 8 and y + h <= ui[1] - 8, "the cards have made room"
            inside = [(t, b) for t, b in said.boxes if "to go on" not in t]
            assert all(b[0] > x + 14 and b[1] > y + 14 and b[0] + b[2] < x + w - 14 and b[1] + b[3] < y + h - 10 for _t, b in inside)
            pw, ph = (262.0, 300.0) if h < 800 else (214.0, 245.0)
            photo = (x + w - 46 - pw, y + 40, pw, ph) if h < 800 else (x + w - 34 - pw, y + 34, pw, ph)
            assert all(_apart(b, photo) for _t, b in inside), "nothing is written on the photograph"


def test_the_end_tells_how_it_went(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _over(engine, won=3, lost=4, row=1, rallies=17, best=10)
    words = said.now(engine)
    assert {"VS CPU   ·   THE SALON", "Your finest win yet", "7", "3", "New best", "It was 7–4 until now.", "POINT BY POINT"} <= words
    assert {"19", "longest rally", "Longest yet, it was 17", "123", "top speed", "The ball burned white", "4 of 8", "matches won", "2 in a row"} <= words
    assert {"1–0", "1–1", "2–1", "3–1", "3–2", "4–2", "5–2", "5–3", "6–3", "7–3"} <= words, "how it stood after each of them"
    assert "19 hits" in words and sum(w.endswith(" hits") for w in words) == 1 and {"It curved", "Off the end"} <= words and "From the serve" not in words
    assert g.view.hud.facts()[0][1:3] == ("19", "longest rally")
    g = _over(engine, LONG_ONE, TWO, tonight=(1, 1), rallies=50)
    words = said.now(engine)
    assert {"2 PLAYERS   ·   THE TERRACE", "Player 2 wins", "13 points in 2:23", "Tonight it stands 2–1 for Player 2.", "The longest here: 50", "4", "points curved", "As many each", "From the serve"} <= words
    assert "Up Player 1, down Player 2, as long as the rally was" in words


@pytest.mark.parametrize(("known", "words", "under"), [
    ({}, "p3 " + "P3 " * 7, "The first one to beat"), (dict(best=14), "p3 " + "P3 " * 7, "Your best here: 7–0"), (dict(best=7), "p3 " + "P3 " * 7, "New best"),
    (dict(best=11), "p3 " + "P3 " * 7, "New best"), (dict(best=9), "P3 " * 7, "New best. It was 7–5"), (dict(best=2), "P3 P3 P3 " + "p3 " * 7, "New best"), (dict(best=5), "P3 " + "p3 " * 7, "Your best here: 5–7")])
def test_what_it_means_for_your_best(engine, monkeypatch, known, words, under):
    said = _Said(monkeypatch)
    g = _over(engine, words, **known)
    told = said.now(engine)
    assert under in told and g.beaten == under.startswith("New best")
    if "best" in known and known["best"] != WIN and g.beaten:
        assert sum(result(known["best"]) in w for w in told if "–" in w and len(w) > 4) == 1, "what it was is said once"


def test_a_column_for_every_point(engine, monkeypatch):
    """Up is yours, down is theirs, and the longer its rally was, the longer it is. They come one after another."""
    bars = []
    rect = Canvas.rect
    monkeypatch.setattr(Canvas, "rect", lambda c, x, y, w, h, color, *a, **k: (bars.append((x, y, w, h, tuple(color[:3]))), rect(c, x, y, w, h, color, *a, **k))[1])

    def columns(g):
        bars.clear()
        engine.step(1)
        x, y, w, h = g.view.hud._panel()
        return [b for b in bars if b[4] in art3d.GLOW and b[2] > 20 and b[1] > y + 380]

    g = _over(engine, LONG_ONE, HARD, up=False)
    many = []
    while g.over_t < hud3d.FROM + 1.9:
        many.append(len(columns(g)))
    assert many == sorted(many) and many[0] == 0 and many[-1] == 13 and set(range(14)) <= set(many)
    cols = columns(g)
    assert [b[0] for b in cols] == sorted(b[0] for b in cols) and np.ptp(np.diff([b[0] for b in cols])) < 0.01
    assert [b[4] for b in cols] == [art3d.GLOW[p.side] for p in g.points]
    line = [b[1] + b[3] if p.side == 0 else b[1] for b, p in zip(cols, g.points, strict=True)]
    assert {round(v, 3) for v in line} == {round(line[0], 3), round(line[0] + 6, 3)}, "yours stand on the line, theirs hang from it"
    long = [b[3] for b in cols]
    order = np.argsort([p.hits for p in g.points])
    assert np.allclose(np.diff(np.array(long)[order]), np.diff(np.sort([p.hits for p in g.points])) * np.ptp(long) / 44) and 60 < max(long) < 90, "as long as the rally was"


@pytest.mark.parametrize(("device", "words"), [("keyboard", "Press a key to go on, R to play again"), ("gamepad", "Press A to go on, View to play again"), ("mouse", "Click to go on, R to play again"), ("touch", "Tap to go on")])
def test_it_says_how_to_go_on_with_what_you_hold(engine, monkeypatch, device, words):
    said = _Said(monkeypatch)
    g = _over(engine, device=device, up=False)
    while g.over_t < pd.SKIP_AFTER - 0.1:
        assert not any("to go on" in w for w in said.now(engine))
    assert words in said.now(engine, 1 / 60, 30)


def _tap(engine, key=pygame.K_SPACE):
    _key(engine, key)
    engine.step(1)
    _key(engine, key, False)
    engine.step(1)


@pytest.mark.parametrize("calm", [False, True])
def test_a_press_goes_on_but_not_by_accident(engine, calm):
    """Whoever was still pressing when the last point fell does not miss what the match was like."""
    g = _over(engine, calm=calm, up=False)
    while g.over_t < pd.SKIP_AFTER - 0.2:
        _tap(engine)
        assert engine.top is g
    engine.step(20)
    _tap(engine)
    engine.step(2)
    assert engine.top is not g and g._results is None


def test_escape_goes_on_like_any_other_key(engine):
    g = _over(engine)
    _tap(engine, pygame.K_ESCAPE)
    engine.step(2)
    assert engine.top is not g and type(engine.top).__name__ != "Pause" and g._results is None


def test_r_is_straight_back_at_it_and_nothing_is_lost(engine):
    g = _over(engine, up=False)
    while g.over_t < 1.0:
        engine.step(1)
    _tap(engine, pygame.K_r)
    engine.step(2)
    new = engine.current_game
    assert new is not g and engine.top is new and new.state == "idle" and new.mode == USUAL
    assert new.before == as_score(7, 3) and new.longest == 19 and new.stand == {"won": 1, "lost": 0, "row": 1}


def test_nobody_has_to_press_anything(engine):
    g = _over(engine)
    for _ in range(int(pd.LOOK_FOR * 30) + 30):
        if engine.top is not g:
            break
        engine.step(1, 1 / 30)
    assert engine.top is not g and g.over_t == pytest.approx(pd.LOOK_FOR, abs=0.2)


def test_the_panel_leaves_as_the_results_come(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _over(engine)
    assert "POINT BY POINT" in said.now(engine)
    _tap(engine)
    engine.step(20)
    assert engine.top is not g and "POINT BY POINT" not in said.now(engine) and g.view.hud.gone > 0.1


# ---------------------------------------------------------------- the photograph
@pytest.mark.parametrize("mode", [USUAL, TWO])
def test_the_hotel_takes_one_photograph_of_a_match(engine, monkeypatch, mode):
    g = _over(engine, mode=mode, up=False)
    v = g.view
    del v.photograph
    taken = []
    real = v.photograph
    v.photograph = lambda gfx: (taken.append(g.over_t), real(gfx))[1]
    while g.over_t < hud3d.FROM + 0.3:
        engine.step(1, 1 / 30)
    assert len(taken) == 1 and hud3d.PHOTO_AT <= taken[0] < hud3d.PHOTO_AT + 0.05 and taken[0] < hud3d.FROM - 0.3, "it is dry when the panel comes up"
    photo = v.photo
    img = np.frombuffer(photo.read(), np.uint8).reshape(photo.height, photo.width, 4)[..., :3].astype(float)
    assert abs(photo.width / photo.height - 244 / 282) < 0.02 and img.std() > 25 and 20 < img.mean() < 200, "there is something on it"
    middle = img[photo.height // 4: photo.height * 3 // 4, photo.width // 4: photo.width * 3 // 4]
    assert middle.std(axis=(0, 1)).max() > 20
    ctx = engine.engine.ctx
    del v.shoot
    engine.step(1)
    assert ctx.error == "GL_NO_ERROR" and engine.engine.gfx.frame(4).size == kit3d.SIZE, "the picture of the table is as large as before"
    engine.back_to_hub()
    engine.step(1)
    assert v.photo is None and ctx.error == "GL_NO_ERROR"


def test_no_paper_hangs_before_the_lens(engine, monkeypatch):
    """He is what the picture is about."""
    from arcadium.games.paddle_duel import effects3d

    fx = effects3d.Effects()
    fx.won(0)
    n = len(fx.paper.alive)
    drawn = []
    bits = type("Bits", (), {k: k for k in ("box", "hot", "ring", "light", "sheet")})()
    r = type("R", (), {"draw_instanced": lambda _s, _m, what, ms, _t: drawn.append((what, ms))})()
    for eye in ((0.0, 3.4, 3.2), art3d.portrait(0.0).position):
        drawn.clear()
        fx.draw(r, bits, eye)
        ms = next(m for what, m in drawn if what == "sheet")
        away = np.linalg.norm(ms[:, :3, 3] - np.float32(eye), axis=1)
        assert (away > effects3d.CLEAR).all() and (len(ms) == n) == (eye[1] > 3)


# ---------------------------------------------------------------- notices, fingers, and less motion
@pytest.mark.parametrize("ui", [(810, 1080), (1080, 1080), (1280, 1080), (1440, 1080), (1920, 1080), (2580, 1080)])
def test_trophy_notices_keep_clear_of_what_is_said(engine, monkeypatch, ui):
    from arcadium.shell import intro

    _window(engine, monkeypatch, ui)
    said = _Said(monkeypatch)
    real = intro.draw_toasts

    def look(gfx, toasts, corner=False, low=40.0):
        said.boxes.append(("|", (0, 0, 0, 0)))
        real(gfx, toasts, corner, low)

    monkeypatch.setattr(intro, "draw_toasts", look)

    def check(g, many=1):
        engine.toasts.items.clear()
        for i in range(many):
            engine.toasts.show(f"Seven and out {i}", icon="trophy", duration=5.0, label="Trophy unlocked")
        said.now(engine, 1 / 30, 25)
        cut = next(i for i, (w, _b) in enumerate(said.boxes) if w == "|")
        rest, notice = said.boxes[:cut], said.boxes[cut + 1:]
        assert len(notice) >= 2 * many, "they are up"
        x0, y0 = min(b[0] for _w, b in notice) - 74, min(b[1] for _w, b in notice) - 22
        x1, y1 = max(b[0] + b[2] for _w, b in notice) + 22, max(b[1] + b[3] for _w, b in notice) + 20
        assert x0 >= 0 and y0 >= 0 and x1 <= ui[0] and y1 <= ui[1] + 1
        for w, (x, y, bw, bh) in rest:
            assert x >= x1 or x + bw <= x0 or y >= y1 or y + bh <= y0, (w, "is under the notice", ui)

    g = _open(engine, rally=14, ball=(640, 390, 1, 0))
    monkeypatch.setattr(g, "_step_ball", lambda _dt: None)
    check(g)
    assert "Rally 14" in {w for w, _b in said.boxes}
    g = _open(engine, ball=(640, 390, 1, 0))
    _score(g, 1, 11)
    check(g)
    assert g.view.hud.tip is None or g.view.hud.tip_a < 0.05, "a hint makes room"
    for new in (True, False):
        engine.storage.game_data("paddle_duel")["shown"] = {"matches": 0 if new else 9}
        check(_open(engine))
    check(_over(engine))
    if ui[0] >= hud3d.PANEL[0] + 40:
        check(_over(engine), 3)                                   # (a narrow window has only just room for one below the panel)


def test_a_finger_on_the_pause_button_pauses_and_moves_nothing(engine):
    for state in ("idle", "play"):
        g = _open(engine, device="touch", ball=(640, 390, 1, 0) if state == "play" else None)
        engine.step(20)
        W, H = g.view.ui_size
        x, y, _r = g.view.hud.pause_at()
        _finger(pygame.FINGERDOWN, 4, x / W, y / H)
        engine.step(3)
        assert engine.top is not g and engine.current_game is g and g.state == state and g.target_y[0] is None and g.paddle_y[0] == 390
        _finger(pygame.FINGERUP, 4, x / W, y / H)
        engine.step(2)


def test_there_is_no_pause_button_without_fingers(engine):
    g = _open(engine, device="mouse")
    engine.step(20)
    assert g.view.hud.touch_a < 0.01
    g = _over(engine, device="touch")
    assert g.view.hud.touch_a < 0.01 and not g.view.hud.pause_under(g.view.hud.pause_at()[:2]), "nor when there is nothing left to pause"


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    said = _Said(monkeypatch)
    g = _open(engine, calm=True, device="touch")
    said.now(engine)
    before, plates = list(said.boxes), list(said.plates)
    said.now(engine, 1 / 30, 25)
    assert before == said.boxes and plates == said.plates, "nothing comes, goes or swells before the first move"
    g = _open(engine, scores=(5, 2), rally=4, ball=(640, 390, 1, 0), calm=True)
    said.now(engine)
    _score(g, 0, 4)
    said.now(engine)
    first = dict(said.boxes)
    assert "6" in first and "5" not in first and "Match point" in first and "Your point" in first
    said.now(engine, 1 / 60, 10)
    now = dict(said.boxes)
    assert all(np.allclose(now[w], first[w], atol=0.01) for w in ("6", "Match point", "Your point")), "no number rolls"
    g = _over(engine, calm=True, up=False)
    while g.over_t < hud3d.FROM + 0.04:
        engine.step(1)
    assert {g.ending()[0], "7–3", "1–0", "19 hits"} <= said.now(engine), "all at once"


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.paddle_duel as pkg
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
