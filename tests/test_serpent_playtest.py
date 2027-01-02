"""What the playtest found, and what came of it: a moment before something deadly, hands that are understood, a snail that slows everything,
pots that take turns, and a serpent that waits after a pause."""

import importlib.util
import itertools
import sys
from functools import partial
from pathlib import Path

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.serpent import game as R
from arcadium.games.serpent import view3d
from arcadium.games.serpent.layouts import COLS, LAYOUTS, ROWS

from .test_serpent_3d import _button, _finger, _key, _move, _open
from .test_serpent_3d import engine as engine  # noqa: PLC0414 - the engine window is the same one

INFO = by_id("serpent")
L, RIGHT, U, D = (-1, 0), (1, 0), (0, -1), (0, 1)
KEYS = {L: pygame.K_LEFT, RIGHT: pygame.K_RIGHT, U: pygame.K_UP, D: pygame.K_DOWN}


@pytest.fixture(scope="module")
def players():
    spec = importlib.util.spec_from_file_location("serpent_playtest", Path(__file__).resolve().parents[1] / "tools" / "serpent_playtest.py")
    tool = sys.modules["serpent_playtest"] = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    yield tool
    tool.rules(None)                                              # (whoever played last may have left other numbers behind)
    sys.modules.pop("serpent_playtest", None)


def _run(app, mode="Classic", body=None, way=RIGHT, pots=(), eaten=0):
    app.launch(INFO, mode, replace=app.current_game is not None)
    g = app.current_game
    g.items.clear()
    g._spawn_apple = g._maybe_spawn_bonus = lambda: None
    g._begin(way)
    g.obstacles, g.eaten, g.steps = frozenset(pots), eaten, 20
    if body:
        g.body, g.dir = list(body), way
        g.h_old, g.t_old = g.body[1], g.body[-1]
        g.left.clear()
    return g


def _until(g, what, most=4.0, dt=1 / 240):
    t = 0.0
    while not what() and t < most:
        g.update(dt)
        t += dt
    return t


# ---------------------------------------------------------------- a moment before something deadly
DEADLY = {"wall": dict(body=[(COLS - 1 - i, 9) for i in range(5)]), "pot": dict(body=[(10 - i, 9) for i in range(5)], pots=[(11, 9)]),
          "body": dict(body=[(11, 9), (10, 9), (9, 9), (9, 10), (9, 11), (10, 11), (11, 11), (12, 11), (12, 10), (12, 9), (12, 8), (12, 7), (11, 7)])}


@pytest.mark.parametrize("what", DEADLY)
@pytest.mark.parametrize("eaten", [0, 30])
def test_a_turn_that_comes_a_moment_too_late_still_saves_it(app, what, eaten):
    for late, lives in ((0.03, True), (R.GRACE - 0.012, True), (R.GRACE + 0.012, False)):
        g = _run(app, eaten=eaten, **DEADLY[what])
        assert g.ahead()[1] == what
        _until(g, lambda: False, g.interval() + late)
        assert g.dying is (not lives), (late, eaten)
        if lives:
            head = g.body[0]
            g._queue_dir(U)
            g.update(1 / 240)
            assert g.body[0] == (head[0], head[1] - 1) and not g.dying, "it turns at once"
            assert g.acc < 0.005, "and has a whole step for the next corner"
            assert abs(_until(g, lambda g=g, n=g.steps: g.steps > n or g.dying) - g.interval()) < 0.01
    app.back_to_hub()


def test_nobody_waits_where_nothing_is_in_the_way(app):
    for mode, body in (("Classic", [(8 - i, 9) for i in range(5)]), ("Wrap", [(COLS - 1 - i, 9) for i in range(5)])):
        g = _run(app, mode, body)
        t = _until(g, lambda g=g: g.steps == 26)
        assert abs(t - 6 * g.interval()) < 0.01
        g = _run(app, mode, body)
        g._queue_dir(U)
        assert abs(_until(g, lambda g=g: g.steps == 21) - g.interval()) < 0.01
    app.back_to_hub()


def test_a_turn_into_something_waits_as_well(app):
    """Up is a wall: one may still think better of it."""
    g = _run(app, body=[(9 - i, 0) for i in range(5)])
    g._queue_dir(U)
    _until(g, lambda: False, g.interval() + R.GRACE * 0.5)
    assert not g.dying and g.body[0] == (9, 0)
    g._queue_dir(D)
    g.update(1 / 240)
    assert g.body[0] == (9, 1) and g.dir == D
    app.back_to_hub()


def test_in_the_end_it_does_run_into_it(app):
    for what, how in DEADLY.items():
        g = _run(app, **how)
        t = _until(g, lambda g=g: g.dying)
        assert g.hit[1] == what and abs(t - g.interval() - R.GRACE) < 0.01
    app.back_to_hub()


# ---------------------------------------------------------------- hands that are understood
@pytest.mark.parametrize("asked, comes", [((U, D), [D]), ((U, L), [U, L]), ((U, L, RIGHT), [U, RIGHT]), ((L,), []), ((RIGHT,), []), ((U, U), [U]), ((U, D, U), [U]), ((U, L, D), [U, L])])
def test_a_wrong_key_can_be_taken_back(app, asked, comes):
    g = _run(app)
    for d in asked:
        g._queue_dir(d)
    assert g.queue == comes, "going right"
    app.back_to_hub()


@pytest.mark.parametrize("way", list(KEYS))
def test_two_keys_in_one_frame_are_heard_in_their_order(engine, way):
    """A narrow turn: two fingers roll over two keys, and a slow computer sees both at once."""
    back = (-way[0], -way[1])
    for side in [d for d in KEYS if d not in (way, back)]:
        g = _open(engine, "Classic", [(14 - way[0] * i, 9 - way[1] * i) for i in range(5)], direction=way)
        for key in (KEYS[side], KEYS[back]):
            _key(key)
            _key(key, False)
        engine.step(1, 1 / 30)
        assert g.queue == [side, back] or g.dir == side and g.queue == [back]


def test_a_click_counts_at_once(engine):
    g = _open(engine, "Classic", [(14 - i, 9) for i in range(5)], device="mouse")
    x, y = (round(v * 0.5) for v in g.view.screen(14, 5))
    _button((x, y))
    engine.step(1, 1 / 240)
    assert g.queue == [U], "before the button comes up"
    _button((x, y), False)
    engine.step(1, 1 / 240)
    assert g.queue == [U]


def test_a_click_that_becomes_a_swipe(engine):
    """The mouse is dragged down, beginning above its head: that was no click."""
    g = _open(engine, "Classic", [(14 - i, 9) for i in range(5)], device="mouse")
    x, y = (round(v * 0.5) for v in g.view.screen(14, 5))
    _button((x, y))
    engine.step(1, 1 / 240)
    _move((x, y + round(g.view.swipe * 0.5) + 3))
    engine.step(1, 1 / 240)
    assert g.queue == [D]


def test_a_finger_that_rests_is_a_tap(engine):
    def at(col, row):
        x, y = g.view.screen(col, row)
        return x / g.view.ui_size[0], y / g.view.ui_size[1]

    g = _open(engine, "Classic", [(14 - i, 9) for i in range(5)], device="touch")
    _finger(pygame.FINGERDOWN, *at(14, 5))
    engine.step(int(R.TAP * 240) - 2, 1 / 240)
    assert not g.queue, "it could still be a swipe"
    _finger(pygame.FINGERMOTION, at(14, 5)[0] + 0.001, at(14, 5)[1] + 0.002)          # (nobody is quite still)
    engine.step(4, 1 / 240)
    assert g.queue == [U]
    _finger(pygame.FINGERUP, *at(14, 5))
    engine.step(1, 1 / 240)
    assert g.queue == [U], "and only once"


def test_a_slow_swipe_isn_t_taken_for_a_tap(engine):
    g = _open(engine, "Classic", [(14 - i, 9) for i in range(5)], device="touch")
    x, y = g.view.screen(14, 4)
    x, y = x / g.view.ui_size[0], y / g.view.ui_size[1]
    _finger(pygame.FINGERDOWN, x, y)
    went = 0.0
    while went < g.view.swipe + 2 and not g.queue:
        engine.step(1, 1 / 240)
        went += 1.6                                               # (UI pixels in a 240th of a second: less than a palm's width in one second)
        _finger(pygame.FINGERMOTION, x, y + went / 1080)
        if went < g.view.swipe - 2:
            assert not g.queue, went
    engine.step(1, 1 / 240)
    assert g.queue == [D], "down, although it began above its head"


# ---------------------------------------------------------------- the snail
def test_while_everything_is_slow_everything_is(app):
    g = _run(app, "Wrap")
    gold = R.Item(R.GOLD, (3, 3), R.GOLD_TTL)
    for slow in (0.0, 5.0):
        g.items[:], g.slow_t, g.streak, g.streak_t, gold.age = [gold], slow, 3, 3.0, 1.0
        step = g.interval()
        for _ in range(60):
            g.update(1 / 60)
        k = R.SLOW_FACTOR if slow else 1.0
        assert abs(step - R.BASE_STEP * k) < 1e-9 and abs(3.0 - g.streak_t - 1 / k) < 1e-6 and abs(gold.age - 1.0 - 1 / k) < 1e-6
        assert slow == 0.0 or abs(g.slow_t - slow + 1.0) < 1e-6, "how long it lasts is real time"
    app.back_to_hub()


# ---------------------------------------------------------------- pots
def test_the_old_pots_go_before_the_new_ones_come(app):
    g = _run(app, "Maze", [(3 - i, 9) for i in range(3)], pots=LAYOUTS[0])
    g._begin_layout_change()
    assert not g.obstacles and g.incoming == LAYOUTS[1] - set(g.body)
    told = []
    g._tell = lambda kind, **kw: told.append((kind, kw))
    _until(g, lambda: g.incoming is None)
    assert g.obstacles and g.obstacles <= LAYOUTS[1] and told[-1][0] == "shift" and not g.dying
    g._begin_layout_change()
    assert told[-1][0] == "sink" and told[-1][1]["cells"] and not told[-1][1]["cells"] & g.obstacles
    app.back_to_hub()


@pytest.mark.parametrize("n", range(len(LAYOUTS)))
def test_every_set_of_pots_can_be_left_again(n):
    free = {(x, y) for x in range(COLS) for y in range(ROWS)} - LAYOUTS[n]

    def near(c):
        return [(c[0] + d[0], c[1] + d[1]) for d in KEYS if (c[0] + d[0], c[1] + d[1]) in free]

    seen, todo = {(0, 0)}, [(0, 0)]
    while todo:
        for c in near(todo.pop()):
            if c not in seen:
                seen.add(c)
                todo.append(c)
    assert seen == free, "no cell is shut in"
    assert min(len(near(c)) for c in free) >= 2, "and none is a dead end"
    for (x, y), (dx, dy) in itertools.product(free, (RIGHT, D)):
        assert (x + dx, y + dy) in free or (x - dx, y - dy) in free, "a way is two cells wide at least"
    assert all((COLS - 1 - x, ROWS - 1 - y) in LAYOUTS[n] for x, y in LAYOUTS[n]), "and it is fair from both sides"


# ---------------------------------------------------------------- after a pause
def _paused(engine, **how):
    g = _open(engine, "Classic", [(14 - i, 9) for i in range(5)], [(R.GOLD, (22, 4))], **how)
    g.streak, g.streak_t = 3, 2.0
    engine.auto_pause()
    engine.step(20, 1 / 30)
    assert engine.top is not g
    engine.pop()
    engine.step(1, 1 / 60)
    assert engine.top is g and g.resting
    return g


def test_after_a_pause_it_waits_for_you(engine):
    g = _paused(engine)
    was = list(g.body), g.acc, g.streak_t, g.items[0].age, g.run_time
    engine.step(120, 1 / 60)
    assert (list(g.body), g.acc, g.streak_t, g.items[0].age, g.run_time) == was, "nothing runs out meanwhile"
    _key(pygame.K_UP)
    engine.step(1, 1 / 60)
    _key(pygame.K_UP, False)
    assert not g.resting and (g.queue == [U] or g.dir == U)
    engine.step(20, 1 / 60)
    assert g.body[0][1] < 9 and g.dir == U


@pytest.mark.parametrize("how", ["same way", "other key", "click", "tap ahead"])
def test_anything_wakes_it(engine, how):
    g = _paused(engine, device={"click": "mouse", "tap ahead": "touch"}.get(how, "keyboard"))
    x, y = g.view.screen(20, 9)
    if how == "click":
        _button((round(x * 0.5), round(y * 0.5)))
    elif how == "tap ahead":
        _finger(pygame.FINGERDOWN, x / g.view.ui_size[0], y / g.view.ui_size[1])
        engine.step(1, 1 / 60)
        _finger(pygame.FINGERUP, x / g.view.ui_size[0], y / g.view.ui_size[1])
    else:
        _key(pygame.K_RIGHT if how == "same way" else pygame.K_SPACE)
    engine.step(2, 1 / 60)
    assert not g.resting and g.dir == RIGHT and not g.queue and engine.top is g
    steps = g.steps
    engine.step(20, 1 / 60)
    assert g.steps > steps
    _key(pygame.K_SPACE, False)
    _button((9, 9), False)
    engine.step(1, 1 / 60)


def test_it_says_that_it_waits(engine, monkeypatch):
    from .test_serpent_interface import Written

    g = _paused(engine)
    engine.step(20, 1 / 60)
    written = Written(monkeypatch)
    for size in ((600.0, 1080.0), (1080.0, 1080.0), (1920.0, 1080.0)):
        said, _edge, _boxes = written.frame(g, size)
        told = [s[0] for s in said]
        assert "Press an arrow key to go on" in told and "It waits for you" in told and "x3" in told
        assert max(s[3] for s in said) < size[0] - 10 and min(s[1] for s in said) > 10
    g._steer(U)
    engine.step(40, 1 / 60)
    said, _edge, _boxes = written.frame(g, (1920.0, 1080.0))
    assert "It waits for you" not in [s[0] for s in said]


def test_a_pause_before_the_first_step_changes_nothing(engine):
    g = _open(engine, "Classic", started=False)
    engine.auto_pause()
    engine.step(20, 1 / 30)
    engine.pop()
    engine.step(1, 1 / 60)
    assert not g.resting and not g.started
    assert view3d.COME > 0


# ---------------------------------------------------------------- the made-up players
def _eaten(players, who, mode, n, **other):
    return sorted(players.play(players.person(who, s), mode, s, change=partial(players.rules, **other))["eaten"] for s in range(n))


def test_everybody_gets_further_than_before(players):
    for who, more in (("average", 1.2), ("novice", 1.3)):
        now, before = (_eaten(players, who, "Classic", 120, **other) for other in ({}, players.BEFORE))
        assert sum(now) > more * sum(before), (who, sum(now) / 120, sum(before) / 120)


def test_the_maze_has_no_wall_at_twenty(players):
    """Where the fifth set of pots comes. It may be harder than before, but not all of a sudden."""
    now, before = ([r for s in range(260) for r in [players.play(players.person("average", s), "Maze", s, change=partial(players.rules, **other))]] for other in ({}, dict(fifth=True, patches=(players.stays,))))
    fell = [float(players._hazard(r, 5, 6)[4]) for r in (now, before)]
    assert fell[0] < 0.85 * fell[1], fell


def test_they_play_the_real_game(players):
    """The same run with the real keyboard's events, through the whole program."""
    for who, mode in (("expert", "Maze"), ("novice", "Classic"), ("average", "Wrap")):
        bare, same = (players.play(players.person(who, 5), mode, 5, change=players.rules, real=real) for real in (False, True))
        assert bare == same and bare["eaten"] > 2


def test_other_rules_end_with_the_run(players):
    players.play(players.person("novice", 1), "Maze", 1, change=partial(players.rules, **players.BEFORE))
    assert R.GRACE == 0.0 and LAYOUTS[4] == players._KEPT["old fifth"]
    players.play(players.person("novice", 1), "Maze", 1, change=players.rules)
    assert R.GRACE == 0.08 and R.EASED == R.SLOW_FACTOR and LAYOUTS[4] == players._KEPT["fifth"] != players._KEPT["old fifth"]


def test_the_report_can_be_made(players, capsys, tmp_path):
    out = tmp_path / "report.md"
    assert players.main(["--runs", "3", "--jobs", "2", "--only", "runs,grace,snail,pause", "--out", str(out)]) == 0
    text = out.read_text()
    assert all(f"## {t}" in text for t in ("How far they get", "What ends a run", "A moment before something deadly", "The snail", "After a pause")) and "nan" not in text
    capsys.readouterr()


# ---------------------------------------------------------------- a long serpent costs less, and looks the same
class _Kept:
    """A mesh that is only kept, not drawn."""

    def __init__(self, _ctx, data, room=0):
        self.data = data

    def rewrite(self, data):
        self.data = data


def _laid(monkeypatch, cells, **how):
    from arcadium.engine import mesh
    from arcadium.games.serpent import serpent3d

    monkeypatch.setattr(mesh, "Moving", _Kept)
    s = serpent3d.Serpent.__new__(serpent3d.Serpent)
    s.trunks, s.sleeves, s.ctx, s.coat = [], [], None, None
    s.pose(cells, 0.6, len(cells) - 1.6, **{"steps": 7, "turn": 0.0, "lumps": (), "gleams": (), "gone": 0.0, **how})
    return s


def _winding(seed, long):
    import random

    dice, d = random.Random(seed), (1, 0)
    cells = [(dice.randrange(COLS), dice.randrange(ROWS))]
    for _ in range(long):
        if dice.random() < 0.25:
            d = dice.choice([(d[1], d[0]), (-d[1], -d[0])])
        cells.append((cells[-1][0] + d[0], cells[-1][1] + d[1]))
    return cells


def test_every_part_that_is_over_the_floor_is_drawn(monkeypatch):
    """Without an edge it is in several places at once. Each place gets only the part that is there, and no part may be missing."""
    from arcadium.games.serpent import art3d, serpent3d

    size = np.array((COLS, ROWS))
    for seed in range(12):
        cells = _winding(seed, 20 + 9 * seed)
        s = _laid(monkeypatch, cells, dive=art3d.dive, twice=True)
        _skin, rings = serpent3d.body(cells, 0.6 + serpent3d.BEHIND, len(cells) - 1.6, 0.6, 7, None, (), rings=True)
        home = rings - size * np.floor((rings + 0.5) / size)                # where on the floor each ring is
        drawn = np.concatenate([np.asarray(t.data.positions).reshape(-1, serpent3d.SIDES + 1, 3).mean(axis=1) for t in s.trunks[:s.shown]])
        want = np.array([art3d.at_cell(*c) for c in home])
        gaps = [np.hypot(*(drawn[:, [0, 2]] - w).T).min() for w in want]
        assert max(gaps) < 0.35 * art3d.CELL, (seed, max(gaps))
        assert len(s.heads) >= 1
        assert len(drawn) < 2.2 * len(rings) + 60, "and not the whole of it in every place"


def test_where_it_has_an_edge_nothing_is_cut(monkeypatch):
    from arcadium.games.serpent import serpent3d

    cells = _winding(4, 40)
    s = _laid(monkeypatch, cells, dive=None, twice=False)
    skin = serpent3d.body(cells, 0.6 + serpent3d.BEHIND, len(cells) - 1.6, 0.6, 7)
    assert s.shown == 1 and len(s.heads) == 1
    assert np.array_equal(s.trunks[0].data.positions, skin.positions) and np.array_equal(s.trunks[0].data.indices, skin.indices)


def test_the_pieces_are_right():
    from arcadium.games.serpent import serpent3d

    there = np.array([True, True, False, True, False, False, True, True, True])
    assert serpent3d.runs(there) == [slice(0, 2), slice(6, 9)], "a single ring is no skin"
    assert serpent3d.runs(np.zeros(4, bool)) == [] and serpent3d.runs(np.ones(4, bool)) == [slice(0, 4)]
    assert list(serpent3d.seen(np.array([(0, 0), (COLS - 1, ROWS - 1), (-1.5, 4), (-4, 4), (5, ROWS + 3)]))) == [True, True, True, False, False]


def test_a_moving_mesh_sends_its_triangles_when_they_are_others(engine):
    """They are only left out if they are the very same ones as in the last frame."""
    from arcadium.engine import mesh

    def read(m, n):
        return np.frombuffer(m.ibo.read(), np.uint32)[:n]

    pos = np.random.default_rng(3).random((8, 3)).astype(np.float32)
    a, b = np.arange(6, dtype=np.uint32), np.array([5, 4, 3, 2, 1, 0], np.uint32)
    m = mesh.Moving(engine.engine.ctx, mesh.MeshData(pos, indices=a), room=20)
    m.upload()
    assert np.array_equal(read(m, 6), a)
    m.rewrite(mesh.MeshData(pos + 1, indices=a))
    assert np.array_equal(read(m, 6), a) and abs(np.frombuffer(m.vbo.read(), np.float32)[0] - pos[0, 0] - 1) < 1e-5
    m.rewrite(mesh.MeshData(pos, indices=b))
    assert np.array_equal(read(m, 6), b)
    m.rewrite(mesh.MeshData(pos, indices=b[:3]))
    assert np.array_equal(read(m, 3), b[:3]) and not read(m, 120)[3:].any(), "what is no longer needed has no size"
    m.release()
