"""What the playtest of Blockfall found, and what was changed because of it: a piece that was only dropped is no spin, a drop that was
meant for one piece doesn't hit the next, a key may be held as long as somebody usually holds one, and a flick is a flick at any frame
rate. And the tool that measured it: its players play the game itself, and see the same window as the rules do."""

import pickle
import random
import sys
from functools import partial
from pathlib import Path

import numpy as np
import pygame
import pytest

from arcadium.engine import ahead
from arcadium.games.base import by_id
from arcadium.games.blockfall import art3d, story, window3d
from arcadium.games.blockfall import game as bf
from arcadium.games.blockfall import hands as H
from arcadium.games.blockfall import logic as L

from . import test_blockfall_3d as kit3d
from .test_blockfall_3d import FOUR, LONG, MARATHON, ULTRA, _deal, _key, _open
from .test_blockfall_interface import _lead, _line, _sum

hall = kit3d.engine                                     # the same window
INFO = by_id("blockfall")
STEP = 1 / 60


@pytest.fixture(scope="module")
def pt():
    sys.path.insert(0, str(Path(__file__).parents[1] / "tools"))
    import blockfall_playtest

    yield blockfall_playtest
    sys.path.pop(0)


@pytest.fixture(params=["classic", "engine"])
def table(request, app):
    """A run in each window, with nothing known about whoever plays."""
    a = app if request.param == "classic" else request.getfixturevalue("hall")
    a.storage.game("blockfall")["seen_help"] = True
    data = a.storage.game_data("blockfall")
    data.clear()

    def begin(mode=MARATHON, piece=("T", 0, 3, 4), grid=(), **what):
        if a is not app:
            g = _open(a, mode)
        else:
            a.input.release_all()
            a.launch(INFO, mode)
            g = a.current_game
            _deal(g)
            a.step(5)
            g.started = True
        g.grid = L.new_grid()
        for i, row in enumerate(grid):
            g.grid[L.ROWS - 1 - i] = [0 if c == "." else L.KINDS.index(c) + 1 for c in row]
        if piece:
            g.piece = L.Piece(*piece)
            g._refresh_ghost()
        for k, v in what.items():
            setattr(g, k, v)
        return g

    begin.app = a
    yield begin
    a.input.release_all()
    data.clear()


# ---------------------------------------------------------------- a spin is a turn into a gap
def _awards(g, monkeypatch):
    got, award = [], g._award
    monkeypatch.setattr(g, "_award", lambda pts, label, *a, **k: (got.append((label, pts)), award(pts, label, *a, **k)))
    return got


@pytest.mark.parametrize(("rot", "x", "row"), [(1, -1, ".OOOOOOOOO"), (3, 8, "OOOOOOOOO.")])
def test_a_piece_that_is_turned_and_then_dropped_beside_a_wall_is_no_spin(table, monkeypatch, rot, x, row):
    """An amethyst upright at the wall has three corners taken, however it got there. That used to be a mini T-spin."""
    g = table(piece=("T", rot, x, 4), grid=[row])
    got, rows = _awards(g, monkeypatch), g.ghost_y - 4
    g.last_rot = True                                   # (the turn was the last thing that was done to it)
    assert rows > 10 and L.tspin_kind(g.grid, L.Piece("T", rot, x, g.ghost_y), True) == "mini", "that is how it was"
    g._hard_drop()
    assert got == [("Single", 100)] and g.score == 100 + 2 * rows and not g.twists and not g.b2b


def test_a_piece_that_is_turned_where_it_lies_still_is_one(table, monkeypatch):
    # a slot that is open to the left, with a roof over its right side
    grid = ["OOO.OOOOOO", "OO...OOOOO", "OO..OOOOOO"]
    g = table(piece=("T", 1, 2, L.ROWS - 4), grid=grid)
    got = _awards(g, monkeypatch)
    while not g._grounded():
        L.try_move(g.grid, g.piece, 0, 1)
        g._sunk(1, True)
    g._rotate(1)
    assert g.last_rot and L.tspin_kind(g.grid, g.piece, True) == "full"
    g._refresh_ghost()
    assert g.ghost_y == g.piece.y
    g._hard_drop()                                      # from where it lies: that takes nothing away
    assert got and got[0][0].startswith("T-spin") and g.twists == 1


def test_nobody_gets_a_mini_spin_by_accident_any_more(pt):
    """Thirty runs of people who don't look for spins: there used to be one in every six."""
    labels = []

    def listen(g):
        award = g._award
        g._award = lambda pts, label, *a, **k: (labels.append(label), award(pts, label, *a, **k))

    for seed in range(30):
        pt.play(pt.person("average", seed), ULTRA, seed, change=listen)
    assert len(labels) > 300 and not [w for w in labels if "Mini" in w]


# ---------------------------------------------------------------- a drop belongs to the piece that was in sight
def _tap(a, key, frames=1):
    _key(key)
    a.step(frames)
    _key(key, False)
    a.step(1)


def _until(a, what, most=200):
    for _ in range(most):
        if what():
            return
        a.step(1)
    raise AssertionError("it never happens")


def test_a_drop_that_comes_too_late_doesnt_hit_the_next_piece(table):
    g, a = table(piece=("O", 0, 3, L.ROWS - 2), level=12), table.app
    assert g._grounded()
    _until(a, lambda: g.pieces)
    new = g.piece
    assert new is not None and g.since < 0.05
    _tap(a, pygame.K_SPACE, 3)                          # it was meant for the one that has just locked
    assert g.piece is new and g.pieces == 1 and g.drops == 0
    a.step(12)
    _tap(a, pygame.K_SPACE)                             # and this one isn't
    assert g.piece is not new and g.pieces == 2 and g.drops == 1


def test_whoever_drops_quickly_is_never_held_up(table):
    g, a = table(piece=("O", 0, 3, 4)), table.app
    for n in range(1, 5):
        _tap(a, pygame.K_SPACE)
        assert g.pieces == n and g.drops == n, "one drop after the other, as fast as one can press"


def test_after_rows_have_burned_the_piece_in_sight_can_be_dropped_at_once(table):
    g, a = table(grid=FOUR, piece=(*LONG[:3], L.ROWS - 4), level=3), table.app
    assert g._grounded()
    _until(a, lambda: g.state == "clear")
    _until(a, lambda: g.piece)
    assert g.since > bf.LATE, "the time that rows burn counts"
    new = g.piece
    _tap(a, pygame.K_SPACE)
    assert g.piece is not new


@pytest.mark.parametrize(("since", "began", "taken"), [(0.10, 0.12, False), (0.25, 0.14, False), (0.40, 0.14, True), (9.0, 0.14, True)])
def test_a_flick_counts_from_when_it_began(table, since, began, taken):
    g = table(piece=("O", 0, 3, 4))
    g.since, g.moves = since, H.Moves(drop=True, began=began)
    assert g._by_hand() == taken and (g.drops == 1) == taken


# ---------------------------------------------------------------- how long a key is held
def _press_for(g, seconds, name="left", rest=0.1, dt=STEP):
    """A direction that is down for so long: how many columns that was."""
    held, pressed = set(), set()
    g._act, g._held = lambda n: n in pressed, lambda n: n in held
    x = g.piece.x
    for i in range(round((seconds + rest) / dt)):
        pressed.clear()
        if i == 0:
            pressed.add(name)
        held = {name} if i < round(seconds / dt) else set()
        g._held = lambda n, held=held: n in held
        g._control(dt)
        g.piece.y = 4
    return abs(g.piece.x - x)


def test_the_delay_learns_from_the_taps(table):
    for tap, delay in ((0.05, bf.DAS), (0.083, bf.DAS), (0.10, 0.19), (0.117, bf.DAS_SLOW), (0.18, bf.DAS_SLOW)):
        g = table()
        assert g.das == bf.DAS_NEW, "nobody knows anything yet"
        for i in range(bf.TAPS[0] + 2):
            _press_for(g, tap, "left" if i % 2 else "right")
        assert g.das == pytest.approx(delay, abs=0.012), tap


def test_a_long_tap_is_one_column_for_slow_hands_and_a_slide_for_quick_ones(table):
    g = table(piece=("O", 0, 6, 4))
    g.das = bf.DAS_SLOW
    assert _press_for(g, 0.19) == 1
    g.piece.x, g.das = 6, bf.DAS
    assert _press_for(g, 0.19) == 2


def test_a_slide_is_no_tap(table):
    g = table(piece=("O", 0, 6, 4))
    for i in range(12):
        _press_for(g, 0.45, "left" if i % 2 else "right")
    assert not g.taps and g.das == bf.DAS_NEW


def test_the_delay_is_remembered(table):
    data = table.app.storage.game_data("blockfall")
    g = table()
    for i in range(10):
        _press_for(g, 0.06, "left" if i % 2 else "right")
    g._die()
    assert 50 <= data["taps"]["ms"] <= 85 and table().das == bf.DAS
    data["taps"] = {"ms": 110}
    assert table().das == pytest.approx(0.209, abs=0.001)
    for nonsense in ({"ms": "long"}, {"ms": -4}, {"ms": True}, 7, None, {"ms": 10**9}):
        data["taps"] = nonsense
        assert bf.DAS <= table().das <= bf.DAS_SLOW
    g = table()
    g._die()
    assert data["taps"] == {"ms": 10**9} or data["taps"] is None, "a run without taps says nothing about them"


# ---------------------------------------------------------------- a flick
@pytest.mark.parametrize("fps", [24, 30, 60, 144, 240])
@pytest.mark.parametrize(("step", "middle"), [(40.0, 960.0), (30.0, 640.0), (26.0, 304.0)])
def test_a_flick_is_one_at_any_frame_rate_and_in_any_window(pt, fps, step, middle):
    """The hand is still fast when it leaves the glass. It is never seen to stop, so it hasn't."""
    rnd, dt = random.Random(4), 1 / fps
    for device, hand in pt.HANDS.items():
        for what, want in (("drop", (0, 1, 0)), ("hold", (0, 0, 1))):
            ok = 0
            for _ in range(60):
                g, hands, t, out = pt.Gesture(what, hand, 1.0, rnd, (middle + 6 * step, 500.0), step), H.Hands(), 0.0, []
                while at := g.at(t):
                    out.append(hands.update(dt, {device: at}, {} if t else {device: at}, step, middle))
                    t += dt
                out.append(hands.update(dt, {}, {}, step, middle))
                ok += (sum(m.steps for m in out), sum(m.drop for m in out), sum(m.hold for m in out)) == want
            assert ok >= 58, (device, what, ok)


def test_a_pull_that_comes_to_rest_is_no_flick():
    for rows, seconds in ((3, 0.4), (6, 0.6), (10, 0.8), (14, 1.0)):
        down = _line(900, 300, 900, 300 + rows * 40.0, seconds)
        said = _lead([*down, *[down[-1]] * 6])
        assert _sum(said)[1] in (rows, rows + 1) and _sum(said)[3] == 0, rows


# ---------------------------------------------------------------- while the next hall is built
def test_turns_are_shorter_than_what_a_builder_does_in_one():
    """At half a millisecond, single frames waited for up to 64 (``tools/blockfall_playtest.py --only building``)."""
    assert 0.00005 <= ahead.TURN <= 0.0002


def _one_by_one(lines, x0, x1, y0, y1):
    """The wall with its holes, height by height: slow, and easy to believe."""
    chains = [window3d._sides(np.asarray(p, np.float64)) for p in lines]
    ys = np.unique(np.round(np.clip(np.concatenate([[y0, y1], *(c[0] for pair in chains for c in pair)]), y0, y1), 5))
    quads = []
    for a, b in zip(ys[:-1], ys[1:], strict=True):
        if b - a < 2e-5:
            continue
        spans, at, lo, hi = [], (x0, x0), a + 4e-6, b - 4e-6
        for (ly, lx), (ry, rx) in chains:
            if hi <= ly[0] or lo >= ly[-1] or (a + b) / 2 < ly[0] or (a + b) / 2 > ly[-1]:
                continue
            spans.append((at, (np.interp(lo, ly, lx), np.interp(hi, ly, lx))))
            at = np.interp(lo, ry, rx), np.interp(hi, ry, rx)
        spans.append((at, (x1, x1)))
        quads += [((p[0], a), (max(p[0], q[0]), a), (max(p[1], q[1]), b), (p[1], b)) for p, q in spans if max(p[0], q[0]) - p[0] + max(p[1], q[1]) - p[1] > 1e-6]
    return np.float32(quads).reshape(-1, 2)


@pytest.mark.parametrize("key", ["dawn", "aurora", "stars"])
def test_a_wall_has_the_same_holes_as_before(key):
    lines = [window3d.loop(o, 0.1) for o in sorted(window3d.openings(art3d.LOOKS[key]).values(), key=lambda o: o.x)]
    wall = window3d.pierced(lines, -6.0, 6.0, -1.0, 8.0)
    want = _one_by_one(lines, -6.0, 6.0, -1.0, 8.0)
    got = np.asarray(wall.positions)[:, :2]
    assert got.shape == want.shape and np.abs(got - want).max() < 1e-6


# ---------------------------------------------------------------- the made-up players
def _random_grid(rng, high=9):
    grid = L.new_grid()
    for y in range(L.ROWS - high, L.ROWS):
        grid[y] = [int(rng.random() < 0.62) for _ in range(L.COLS)]
        if all(grid[y]):
            grid[y][3] = 0
    return grid


def test_they_see_the_window_as_the_rules_do(pt):
    rng = random.Random(5)
    for _ in range(60):
        grid = _random_grid(rng, rng.randrange(1, 14))
        rows, kind, rot = pt.bits(grid), rng.choice(L.KINDS), rng.randrange(4)
        assert pt.tops(rows) == [next((y for y in range(L.ROWS) if grid[y][x]), L.ROWS) for x in range(L.COLS)]
        assert pt.gaps(rows) == story.gaps(grid)
        x0, wide, low, _cells = pt.shapes()[kind][rot]
        x = rng.randrange(L.COLS - wide + 1)
        p = L.Piece(kind, rot, x - x0, 0)
        p.y = min(pt.tops(rows)[x + i] - 1 - low[i] for i in range(wide))
        assert not L.collides(grid, kind, rot, p.x, p.y) and L.collides(grid, kind, rot, p.x, p.y + 1), "it lies"
        after, n = pt.put(rows, pt.shapes()[kind][rot], x, p.y)
        L.lock_piece(grid, p)
        full = L.full_rows(grid)
        L.remove_rows(grid, full)
        assert n == len(full) and after == pt.bits(grid)


def test_they_know_what_is_good(pt):
    mind = pt.Mind({**pt.PLAYERS["expert"], "noise": 0.0}, 1)
    grid = L.new_grid()
    for i, row in enumerate(FOUR):
        grid[L.ROWS - 1 - i] = [int(c != ".") for c in row]
    aside, rot, x, spin = mind.choose(pt.bits(grid), "I", None, False, ["O"])
    p = L.Piece("I", rot, x, 0)
    p.y = L.drop_y(grid, p)
    L.lock_piece(grid, p)
    assert not aside and not spin and len(L.full_rows(grid)) == 4, "four at once"


def test_they_can_turn_a_piece_into_a_gap(pt):
    """Nobody comes by such a place by chance, but whoever has one knows what to do with it."""
    def ready(g):
        for i, row in enumerate(("OOO.OOOOOO", "OO...OOOOO", "OO..OOOOOO", "....O.....")):
            g.grid[L.ROWS - 1 - i] = [int(c != ".") for c in row]
        g.piece, g.can_hold = L.Piece("T"), False
        g._refresh_ghost()

    run = pt.play(pt.person("expert", 1), MARATHON, 1, change=ready, most=5.0)
    assert run["spins"] == run["twists"] == 1 and run["rows"][0] == 2 and run["score"] > 1200


@pytest.mark.parametrize("who", ["novice", "first time"])
@pytest.mark.parametrize("mode", INFO.modes)
def test_what_they_play_is_the_game_itself(pt, who, mode):
    """The same hands through the whole program, with the events of a real keyboard, come to the same end."""
    bare, real = (pt.play(pt.person(who, 3), mode, 3, real=real) for real in (False, True))
    skip = ("title", "told", "hinted")
    assert {k: v for k, v in bare.items() if k not in skip} == {k: v for k, v in real.items() if k not in skip} and bare["pieces"] > 10


def test_the_same_dice_play_the_same_run_and_others_another(pt):
    a, b, c = (pt.play(pt.person("average", s), ULTRA, s) for s in (1, 1, 2))
    assert a == b and a != c
    assert pt.person("average", 1) != pt.person("average", 2) and pt.person("average", 1, noise=3)["noise"] == 3


@pytest.mark.parametrize("by", ["keys", "buttons", "touch", "mouse"])
def test_they_can_play_with_anything(pt, by):
    runs = [pt.play(pt.person("average", s), ULTRA, s, hands=pt.WITH[by]) for s in range(4)]
    pace = np.mean([r["pace"] for r in runs])
    assert 40 < pace < 80 and np.mean([r["lines"] for r in runs]) > 28, "a flick that isn't understood would cost half of that"


def test_the_order_of_players_is_the_order_of_lines(pt):
    lines = [np.median([pt.play(pt.person(w, s), MARATHON, s)["lines"] for s in range(7)]) for w in ("first time", "novice", "average", "expert")]
    assert lines == sorted(lines) and lines[0] < 40 and lines[-1] >= 150


def test_a_longer_delay_helps_those_who_press_for_long(pt):
    """What the delay was changed for: not a column too far all the time."""
    learnt, stiff = (np.mean([pt.play(pt.person("first time", s), MARATHON, s, change=c)["lines"] for s in range(40)]) for c in (None, partial(pt.stiff, bf.DAS)))
    assert learnt > 1.1 * stiff


def test_every_job_can_be_handed_to_another_core(pt):
    jobs = pt.jobs(pt.PARTS, 6)
    assert pickle.dumps(jobs) and len(jobs) > 300 and {j[0] for j in jobs} == set(pt.PARTS) - {"gestures", "stones", "building"}


def test_the_report_is_written(pt, monkeypatch):
    """With every part that needs no window of its own, as small as it can be."""
    from types import SimpleNamespace

    play = pt.play
    monkeypatch.setattr(pt, "play", lambda *a, **k: play(*a, **k, most=25.0))
    monkeypatch.setattr(pt, "SKILL", (6, 16))
    monkeypatch.setattr(pt, "PACES", (0.6, 1.5))
    monkeypatch.setattr(pt, "PLAYERS", {k: pt.PLAYERS[k] for k in ("average", "first time")})
    todo = {(part, *(str(v) for k, v in sorted(tag.items()) if k != "seed")): (part, tag, how)           # one run of each kind is enough
            for part, tag, how in pt.jobs(("runs", "speed", "burning", "delay", "late", "hands", "frames", "told", "check"), 1) if tag["who"] in pt.PLAYERS}
    res: dict = {}
    for part, rows in map(pt.one, todo.values()):
        res.setdefault(part, []).extend(rows)
    res["gestures"] = pt.gestures(20)
    res["building"] = dict(load=1.0, built=[8.0, 20.0], quiet=[5.0])
    res["stones"] = [dict(hall="dawn", place=p, vision=v, bears=1.0, apart=(0.1, "JT"), worst="JT") for p in ("waits", "falls") for v in pt.VISIONS]
    text = pt.report(res, SimpleNamespace(runs=1))
    for head in ("## Marathon", "### Which hour they reach", "## Ultra", "## Trophies", "## How well", "## Keys while rows burn", "## How long a key", "## A drop", "## Keys, buttons", "### Does the game understand", "## A slower", "## What they are told",
                 "## Can the pieces", "## Frames while", "## Against the whole program"):
        assert head in text, head
    assert "nan" not in text
