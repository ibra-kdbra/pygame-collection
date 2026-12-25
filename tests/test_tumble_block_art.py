"""Tumble Block's art for the engine remake: floors, plates and bridges exactly where the rules have them, a block that fills the
cells it lies on, the classic camera, and a lake that never hides any of it. The rules decide what is true; the picture has to agree."""

import math
import random

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.games.block_roll import art3d as a
from arcadium.games.block_roll import lake3d as lk
from arcadium.games.block_roll import levels, rules, view
from arcadium.games.block_roll import surfaces3d as sf
from arcadium.games.block_roll import temple3d as tp

ALL = range(len(levels.LEVELS))
ASPECTS = (16 / 9, 16 / 10, 4 / 3, 21 / 9)


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.reflection_plane = None
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        self.calls.append((mat.name, data, [m3.identity() if m is None else m], tint))

    def draw_instanced(self, data, mat, mats, tints=None):
        assert tints is None or len(tints) == len(mats)
        self.calls.append((mat.name, data, list(mats), tints))

    def names(self):
        return {c[0] for c in self.calls}

    def points(self, *names):
        """Every corner drawn in these materials, in the world."""
        return np.concatenate([m3.transform_points(m, d.positions) for name, d, mats, _t in self.calls if name in names for m in mats])


@pytest.fixture(scope="module")
def shared():
    return a.Shared(None)


@pytest.fixture(scope="module")
def kits(shared):
    return {key: a.Kit(shared, key) for key in a.PLACES}


@pytest.fixture(scope="module")
def lakes(kits):
    """Every level in the place it belongs to."""
    return [a.Lake(kits[a.PLACES[lv.world]], lv, i) for i, lv in enumerate(levels.LEVELS)]


@pytest.fixture(scope="module")
def classic():
    """The game in its classic window."""
    from arcadium.app import App
    from arcadium.core.storage import Storage
    from arcadium.games.base import by_id

    app = App(headless=True, storage=Storage(memory=True))
    app.storage.game("block_roll")["seen_help"] = True
    app.launch(by_id("block_roll"))
    return app.current_game


def _sound(data):
    p, n, idx = data.positions, data.normals, data.indices
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all()
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3


def _facing(data):
    """How far each triangle's winding agrees with its normals: negative where one would be drawn inside out."""
    tri = data.indices.reshape(-1, 3)
    p = data.positions[tri].astype(float)
    return (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) * data.normals[tri[:, 0]]).sum(axis=1)


def _screen(cam, aspect, pts):
    return m3.transform_points(cam.projection(aspect) @ cam.view(), pts)


def _states(level, most=60):
    """States of a level that can be reached, spread over the way there, with the moves between them: (before, move, cube, step)."""
    todo, seen, out = [level.initial()], {level.initial()}, []
    while todo and len(out) < most:
        st = todo.pop(0)
        for d in range(4):
            for cube in (0, 1) if st[0] else (0,):
                got = rules.step(level, st, d, cube)
                if got is None:
                    continue
                out.append((st, d, cube, got))
                if not got.fell and not got.won and got.state not in seen:
                    seen.add(got.state)
                    todo.append(got.state)
    return out


# ---------------------------------------------------------------------------- floors
@pytest.mark.parametrize("i", ALL)
def test_every_floor_stands_where_the_rules_have_it(shared, kits, i):
    """One floor to a cell, no more and no fewer, as wide as the classic window's and level with it."""
    lv = levels.LEVELS[i]
    old = view.LevelView(lv, i)
    r = Recorder()
    a.Board(lv, i).draw(r, kits[a.PLACES[lv.world]], (1.0, 1.0, 1.0))
    found = []
    for name, data, mats, _t in r.calls:
        if name.startswith("floor") or name == "clay" or (name == "gold" and data is shared.goal["gold"]):
            found += [m[:3, 3] for m in mats]
            for m in mats:
                p = m3.transform_points(m, data.positions)
                assert np.abs(p[:, [0, 2]] - m[[0, 2], 3]).max() <= 0.5 + 1e-6 and p[:, 1].max() < 0.02
    want = [(x, 0.0, -z) for x, _y, z in (old.center(c) for c in lv.tiles)]         # the engine's z points at the player
    assert sorted(map(tuple, np.round(found, 3).tolist())) == sorted(map(tuple, np.round(want, 3).tolist()))


def test_a_floors_top_fits_its_pillar_and_the_way_there_is_flat():
    for k in range(tp.WIDE):
        top, stone = tp.carved_top(k), tp.pillar(k)
        assert np.ptp(top.positions[:, 1]) == 0 and top.positions[:, 1].max() == 0
        upper = stone.positions[np.abs(stone.positions[:, 1]) < 1e-6]
        assert len(upper) >= 4
        for corner in top.positions:                                  # the carved face meets the edges that were broken off round it
            assert np.linalg.norm(upper - corner, axis=1).min() < 0.02
        assert stone.positions[:, 1].max() <= 1e-6 and stone.positions[:, 1].min() < tp.WATER - 0.5
        assert top.uvs.min() >= 0 and top.uvs.max() <= 1
        assert np.ptp(top.uvs, axis=0) == pytest.approx((1 / sf.FACES,) * 2, abs=0.05)


def test_every_shape_is_sound_and_none_is_inside_out(shared):
    temple = {"pillar": tp.pillar(1), "top": tp.carved_top(2), "stump": tp.stump(1), "fallen": tp.fallen(0), "landing": tp.landing(), "heart": tp.heart(), "thread": tp.thread(), "drift": lk.drift(90), "boulder": lk.boulder(41), "snowcap": lk.snowcap(41), "shards": lk.shards(51), "trunk": lk.trunk(0)}
    for name, group in (("brittle", tp.brittle(1)), ("soft", tp.soft_plate(2)), ("hard", tp.hard_plate(3)), ("bridge", tp.bridge(1)), ("gate", tp.gate()), ("goal", tp.goal()), ("half", tp.half_block()), ("fir", lk.fir(1)), ("lantern", lk.paper_lantern())):
        temple.update({f"{name} {part}": d for part, d in group.items()})
    for name, data in temple.items():
        _sound(data)
        assert _facing(data).min() > -1e-7, name
    for name in a._THINGS:
        got = shared.thing(name, 0)
        for data in got.values() if isinstance(got, dict) else (got,):
            _sound(data)


def test_plates_and_bridges_say_which_belong_together():
    """One, two or three dots, and no colour of one group near another's or near the stone of any place."""
    for make in (tp.soft_plate, tp.hard_plate, tp.bridge):
        dots = [make(n)["ivory"] for n in (1, 2, 3)]
        assert [len(d.positions) / len(dots[0].positions) for d in dots] == [1, 2, 3]
    apart = lambda p, q: float(np.linalg.norm(np.subtract(p, q)))                     # noqa: E731
    assert min(apart(p, q) for i, p in enumerate(a.GROUPS) for q in a.GROUPS[:i]) > 150
    assert min(apart(p, q) for p in a.GROUPS for look in a.LOOKS.values() for q in look.floor) > 90
    old = [view.GROUP[g] for g in range(3)]
    for new, was in zip(a.GROUPS, old, strict=True):                                  # and close to the colours the game has now
        assert np.argmin([apart(new, q) for q in old]) == old.index(was)


def test_a_round_plate_is_round_and_a_square_one_square():
    """Round for any touch, square for the block standing up: the shape says it, not only a dot."""
    for data, square in ((tp.soft_plate(1)["bronze"], False), (tp.hard_plate(1)["bronze"], True)):
        p = data.positions[:, [0, 2]]
        far = np.hypot(p[:, 0], p[:, 1]).max() / np.abs(p).max()
        assert (far > 1.3) == square and np.abs(p).max() < tp.EDGE
        assert 0 < data.positions[:, 1].max() < 0.06                                  # low enough to roll over


# ---------------------------------------------------------------------------- floors that do something
def test_a_bridge_waits_below_and_light_shows_where_it_will_come_up(shared, kits):
    i = next(i for i in ALL if any(k == rules.BRIDGE for k, _g in levels.LEVELS[i].tiles.values()))
    lv, kit = levels.LEVELS[i], kits["dusk"]
    board = a.Board(lv, i)
    bridges = {c: g for c, (k, g) in lv.tiles.items() if k == rules.BRIDGE}
    for up in (0.0, 0.4, 1.0):
        r = Recorder()
        board.draw(r, kit, (up,) * 3)
        shafts = [(m, d) for name, d, mats, _t in r.calls if name == "beam" and d is shared.lift for m in mats]
        assert len(shafts) == (len(bridges) if up < 1 else 0)
        for cell in bridges:
            assert board.lows((up,) * 3)[board.where[cell]] == pytest.approx(tp.SUNK * (1 - up))
        for m, d in shafts:
            y = m3.transform_points(m, d.positions)[:, 1]
            assert y.min() == pytest.approx(-tp.SUNK * (1 - up), abs=0.03) and y.max() == pytest.approx(0, abs=0.03)
    assert tp.WATER < -tp.SUNK - 1                                                    # it waits well above the water


def test_a_floor_that_broke_is_gone_and_a_plate_gives_under_the_block(shared, kits):
    i = next(i for i in ALL if any(k == rules.FRAGILE for k, _g in levels.LEVELS[i].tiles.values()))
    lv = levels.LEVELS[i]
    frail = [c for c, (k, _g) in lv.tiles.items() if k == rules.FRAGILE]
    whole, less = Recorder(), Recorder()
    a.Board(lv, i).draw(whole, kits["dusk"])
    a.Board(lv, i).draw(less, kits["dusk"], gone={frail[0]})
    count = lambda r: sum(len(mats) for name, _d, mats, _t in r.calls if name == "clay")               # noqa: E731
    assert count(whole) == len(frail) and count(less) == len(frail) - 1
    i = next(i for i in ALL if any(k == rules.SOFT for k, _g in levels.LEVELS[i].tiles.values()))
    lv = levels.LEVELS[i]
    plate = next(c for c, (k, _g) in lv.tiles.items() if k == rules.SOFT)
    tops = []
    for pressed in ((), {plate}):
        r = Recorder()
        a.Board(lv, i).draw(r, kits["dusk"], pressed=pressed)
        tops.append(min(m[1, 3] for name, d, mats, _t in r.calls if name == "bronze" and any(d is s["bronze"] for s in shared.soft) for m in mats))
    assert tops[0] == 0 and -0.05 < tops[1] < 0


def test_the_way_out_is_open_and_just_wider_than_the_block():
    parts = tp.goal()
    assert tp.HALF < tp.SHAFT < tp.HALF + 0.02
    for name, data in parts.items():
        tri = data.positions[data.indices.reshape(-1, 3)]
        middle = tri.mean(axis=1)
        inside = (np.abs(middle[:, [0, 2]]) < 0.3).all(axis=1)
        assert (middle[inside, 1] <= -1.4).all(), name                                # nothing in the way until its lit bottom
    assert np.abs(parts["lining"].positions[:, [0, 2]]).max() == pytest.approx(tp.SHAFT)
    p = np.abs(parts["stone"].positions)                              # its lit lining never shows through the stone's bevelled corners
    outer = p[(p[:, 0] > tp.EDGE - 1e-4) & (p[:, 1] < 1.45)]
    assert len(outer) >= 8 and (outer[:, 0] + outer[:, 2]).min() > 2 * tp.SHAFT


# ---------------------------------------------------------------------------- the block
def _box(m):
    """The corners of the block's solid (0.94 by 0.94 by 2) where a matrix puts it."""
    return m3.transform_points(m, [(x, y, z) for x in (-tp.HALF, tp.HALF) for y in (-1, 1) for z in (-tp.HALF, tp.HALF)])


@pytest.mark.parametrize("i", ALL)
def test_the_block_lies_on_the_cells_the_rules_say(i):
    lv = levels.LEVELS[i]
    for before, _d, _c, _got in _states(lv):
        cells = rules.cells(before)
        for which in range(2) if before[0] else (0,):
            m = a.pose(lv, before, which)
            p = _box(m) if before[0] == 0 else m3.transform_points(m, [(x, y, z) for x in (-tp.HALF, tp.HALF) for y in (-tp.HALF, tp.HALF) for z in (-tp.HALF, tp.HALF)])
            assert p[:, 1].min() == pytest.approx(0, abs=1e-6)
            on = [cells[which]] if before[0] else list(cells)
            c = np.array([tp.place(lv, cell) for cell in on])
            lo, hi = c.min(axis=0) - 0.5, c.max(axis=0) + 0.5
            assert (p[:, [0, 2]] >= lo[[0, 2]]).all() and (p[:, [0, 2]] <= hi[[0, 2]]).all()             # on them, and on no other
            assert np.ptp(p[:, 0]) > np.ptp(c[:, 0]) + 0.9 and np.ptp(p[:, 2]) > np.ptp(c[:, 2]) + 0.9     # and it covers them


def test_the_blocks_picture_is_as_big_as_the_block(shared):
    for draw, high in ((lambda r: a.Block(shared).draw(r, m3.identity()), 1.0), (lambda r: a.Block(shared).draw_cube(r, 0, m3.identity()), tp.HALF)):
        r = Recorder()
        draw(r)
        p = r.points("gold")
        assert np.abs(p[:, [0, 2]]).max() <= tp.HALF + 0.012 and np.abs(p[:, 1]).max() == pytest.approx(high, abs=0.012)
        assert np.abs(p[:, [0, 2]]).max() > tp.HALF - 0.005


def test_the_block_is_the_two_cubes_it_splits_into(shared):
    """The blue half and the pink half, each with its own light, whole or split."""
    def hearts(draw):
        r = Recorder()
        draw(r)
        return [tuple(np.round(np.divide(t[:3], max(t[:3])), 2)) for name, d, _m, t in r.calls if name == "jewel" and d is shared.heart]

    whole = hearts(lambda r: a.Block(shared).draw(r, m3.identity()))
    split = [hearts(lambda r, i=i: a.Block(shared).draw_cube(r, i, m3.identity()))[0] for i in (0, 1)]
    assert whole == split and split[0][2] == 1 and split[1][0] == 1


def test_it_tips_over_its_edge_as_it_does_in_the_classic_window(classic):
    """All the way through every kind of roll the block is where the classic window has it, but for the 3 cm between its own edge,
    which it tips over here, and the line between two cells."""
    kinds = set()
    for i in (3, 8, 13, 19, 22):
        classic.load_level(i)
        lv = levels.LEVELS[i]
        for before, d, cube, got in _states(lv, 120):
            if got.fell or got.won:
                continue
            after = got.state
            raw = (0, *rules._roll_block(*before[1:4], d), before[4]) if before[0] == 0 else after
            if before[0] and after[0] != 1:
                continue                                              # two cubes that join: the state after is the block's
            kinds.add((before[0], before[3] if before[0] == 0 else 0, d))
            classic.state, classic.active, classic.phase, classic.anim, classic.fall = before, cube, "play", None, None
            classic._sync_bodies()
            classic._start_roll(d)
            anim = classic.anim
            for t in (0.0, 0.3, 0.55, 0.9):
                anim["t"] = t
                classic._update_roll(0.0)
                m = a.rolling(lv, before, raw, d, t * t * (1.6 - 0.6 * t), cube)
                x, y, z = anim["body"].c
                assert np.allclose(m[:3, 3], (x, y, -z), atol=0.032 if t else 1e-5), (i, before, d, t)
            classic.anim = None
    assert len(kinds) == 16


@pytest.mark.parametrize("i", (2, 9, 16, 21))
def test_a_roll_starts_and_ends_where_the_block_lies_and_never_cuts_into_the_floor(i):
    lv = levels.LEVELS[i]
    for before, d, cube, got in _states(lv):
        if before[0] or got.fell:
            continue
        raw = (0, *rules._roll_block(*before[1:4], d), before[4])
        first, last = a.rolling(lv, before, raw, d, 0.0, cube), a.rolling(lv, before, raw, d, 1.0, cube)
        assert np.allclose(first, a.pose(lv, before), atol=1e-6)
        ends = _box(last), _box(a.pose(lv, raw))
        assert np.allclose(np.sort(ends[0], axis=0), np.sort(ends[1], axis=0), atol=1e-5)
        for k in np.linspace(0, 1, 9):
            assert _box(a.rolling(lv, before, raw, d, float(k), cube))[:, 1].min() > -1e-6


# ---------------------------------------------------------------------------- the camera
@pytest.mark.parametrize("turn", range(4))
def test_the_camera_is_the_classic_games_own(classic, turn):
    """The same lens at the same angle, going along with the block as much; and from the same place, unless that cuts floors off."""
    from arcadium.games.block_roll.game import _FWD, _RGT, CENTER_Y

    for i in (0, 2, 6, 9, 20):
        classic.load_level(i)
        classic.phase, classic.plat_rise = "play", 1.0
        classic.cam_k = turn
        for _ in range(500):
            classic._update_camera(1 / 60)
        x, y, z = classic.block.c
        old, new = classic.cam, a.camera(levels.LEVELS[i], turn, (x, y, -z))
        ahead = np.array((math.sin(old.yaw) * math.cos(old.pitch), math.sin(old.pitch), -math.cos(old.yaw) * math.cos(old.pitch)))
        back = np.array((old.pos[0], old.pos[1], -old.pos[2])) - new.position
        assert np.allclose(back, ahead * (back @ ahead), atol=0.02) and -0.02 < back @ ahead < 0.14 * classic.cam_dist
        assert back @ ahead < 0.02 or i == 9                          # level 10 needs a step back, the others do not
        way = np.subtract(new.target, new.position)
        assert np.allclose(way / np.linalg.norm(way), ahead, atol=1e-3)
        assert new.fov == pytest.approx(math.degrees(old.fov) if old.fov < 4 else old.fov)
        row = (0.5 - _screen(new, 16 / 9, [new.target])[0][1] / 2) * 720
        assert abs(row - CENTER_Y) < (1 if i == 0 else 50)                # the picture slides a little to make room
        # up on the keys is away from the player, right is to the right, however the view stands
        up, right = _FWD[turn], _RGT[turn]
        p = _screen(new, 16 / 9, [new.target, np.add(new.target, (up[0], 0, -up[1])), np.add(new.target, (right[0], 0, -right[1]))])
        assert p[1][1] > p[0][1] + 0.05 and p[2][0] > p[0][0] + 0.03


@pytest.mark.parametrize("aspect", ASPECTS)
def test_every_floor_and_the_block_on_it_are_in_the_picture(aspect):
    """In all 24 levels, whichever way the view is turned and wherever the block is, and below the panels at the top. The classic
    window cuts a corner off the nearest floor in ten of them."""
    for lv in levels.LEVELS:
        cells = np.array([tp.place(lv, c) for c in lv.tiles])
        ground = np.concatenate([cells + (dx, 0, dz) for dx in (-0.47, 0.47) for dz in (-0.47, 0.47)])
        for turn in range(4):
            for at in cells[:: max(1, len(cells) // 9)]:
                cam = a.camera(lv, turn, tuple(at))
                p = _screen(cam, aspect, np.concatenate([ground, at + [(x, 2.0, z) for x in (-0.47, 0.47) for z in (-0.47, 0.47)]]))
                assert np.abs(p[:, 0]).max() < 0.97 and a.ROOM[0] <= p[:, 1].min() and p[:, 1].max() <= a.ROOM[1], (lv.name, turn)


def test_the_camera_steps_back_no_farther_than_it_has_to():
    steps = []
    for i, lv in enumerate(levels.LEVELS):
        _mid, distance, _up = a.framing(lv)
        steps.append(distance / max(15.0, view.LevelView(lv, i).radius * 3.4))
    assert min(steps) == pytest.approx(1) and max(steps) < 1.16 and sum(k < 1.005 for k in steps) >= 5


# ---------------------------------------------------------------------------- the lake
def _reach(data):
    """The corners of the box round a shape (or round the parts of one)."""
    p = np.concatenate([d.positions for d in data.values()]) if isinstance(data, dict) else data.positions
    lo, hi = p.min(axis=0), p.max(axis=0)
    return np.array([(x, y, z) for x in (lo[0], hi[0]) for y in (lo[1], hi[1]) for z in (lo[2], hi[2])])


@pytest.mark.parametrize("i", ALL)
def test_nothing_round_the_floors_ever_hides_one(shared, lakes, i):
    """Trees, rocks, ruins, crystals and land stay below the line of sight to the nearest floor, and to a bridge that still waits,
    from all four sides. The flattest line there is comes down half a metre for every metre."""
    lv, lake = levels.LEVELS[i], lakes[i]
    cam = a.camera(lv, 0)
    half = math.radians(cam.fov) / 2
    top = -a.PITCH - math.atan(math.tan(half) * (1 + cam.shift[1]))                    # how steeply the top row of the picture looks down
    assert math.tan(top) > 0.5
    boxes = [m3.transform_points(m, _reach(shared.thing(*what))) for what, (mats, _t) in lake.things.items() if what[0] not in ("moth", "mist") for m in mats]
    p = np.concatenate([*boxes, *(d.positions for d in lake.ground.values())])
    away = lake.plan.distance(p[:, 0], p[:, 2])
    assert (p[:, 1] < -tp.SUNK + 0.5 * away - 0.05).all()


@pytest.mark.parametrize("i", ALL)
def test_the_water_next_to_the_pillars_is_open(shared, lakes, i):
    """No land, tree or ruin where a pillar stands, so the way the floors go can be read from the water too."""
    plan = lakes[i].plan
    assert plan.h[plan.away < 1.0].max() < tp.WATER - 0.2
    for (thing, _k), (mats, _t) in lakes[i].things.items():
        if thing in ("moth", "mist"):
            continue
        away = plan.distance(mats[:, 0, 3], mats[:, 2, 3])
        assert away.min() > {"pad": 0.4, "lotus": 0.4, "stump": 1.8}.get(thing, 0.3), thing
    stumps = [m[:3, 3] for (thing, _k), (mats, _t) in lakes[i].things.items() if thing == "stump" for m in mats]
    for p in stumps:                                                  # what is left of the temple stood on the same grid
        grid = np.array(p)[[0, 2]] - np.array(tp.place(levels.LEVELS[i], (0, 0)))[[0, 2]]
        assert np.allclose(grid, np.round(grid), atol=1e-4) and p[1] < -tp.SUNK - 0.4


def test_things_float_stand_and_grow_where_they_belong(lakes):
    seen = set()
    for i, lake in enumerate(lakes):
        plan = lake.plan
        for (thing, _k), (mats, _t) in lake.things.items():
            seen.add((a.PLACES[levels.LEVELS[i].world], thing))
            p = mats[:, :3, 3]
            ground = plan.height(p[:, 0], p[:, 2])
            if thing in ("pad", "lotus", "lantern"):                  # on the water, where there is some
                assert np.abs(p[:, 1] - tp.WATER).max() < 0.06 and (ground < tp.WATER).all(), thing
            elif thing in ("trunk", "fir", "flower"):                 # on dry land
                assert (ground > tp.WATER + 0.05).all(), thing
    own = {"meadow": {"trunk", "crown", "pad", "lotus", "flower", "reed", "tuft"}, "dusk": {"lantern", "moth", "reed", "mist"}, "frost": {"fir", "shard"}, "neon": {"shard", "lotus", "tuft"}}
    for place, things in own.items():
        assert things <= {t for p, t in seen if p == place}
    assert not {t for p, t in seen if p == "frost"} & {"pad", "lotus", "tuft"}         # nothing grows on ice


def test_the_land_is_sound_and_grass_never_grows_under_water(lakes):
    for lake in lakes[::5]:
        for kind, data in lake.ground.items():
            _sound(data)
            assert (_facing(data) > -1e-6).mean() > 0.999
            if kind == "turf":
                seen = data.positions[:, 1] - lake.plan.height(data.positions[:, 0], data.positions[:, 2])
                wet = data.positions[:, 1] < tp.WATER - 0.05
                assert seen[wet].max(initial=-1) < 0.05                                # what lies under water is under the rock too


# ---------------------------------------------------------------------------- the places
def test_every_world_has_its_place_and_each_its_own_light():
    assert tuple(a.LOOKS[k].name for k in a.PLACES) == tuple(p["name"] for p in view.PALETTES)
    assert len({look.sun for look in a.LOOKS.values()}) == 4 and len({look.motif for look in a.LOOKS.values()}) == 4
    for look in a.LOOKS.values():
        assert look.motif in sf.MOTIFS
        gap = np.abs(np.subtract(look.floor[0], look.floor[1])).sum()
        assert gap > 40, look.key                                     # neighbouring floors can be told apart, to count them


def test_each_place_draws_what_belongs_to_it(kits, lakes):
    first = {a.PLACES[lv.world]: i for i, lv in reversed(list(enumerate(levels.LEVELS)))}
    for key, i in first.items():
        r = Recorder()
        lakes[i].draw(r, 1.0)
        a.Board(levels.LEVELS[i], i).draw(r, kits[key])
        names = r.names()
        assert ("aurora" in names) == ("ice" in names) == (key == "frost")
        assert ("net" in names) == (key == "meadow") and ("thread" in names) == (key == "neon")
        assert (r.reflection_plane == tp.WATER) == (kits[key].nature["water"].planar_reflection > 0) == (key != "meadow")
        for _name, _data, mats, _t in r.calls:
            assert np.isfinite(np.array(mats)).all()


def test_the_lamps_light_the_water_near_the_block(lakes):
    lake = next(lake for i, lake in enumerate(lakes) if levels.LEVELS[i].world == 1)
    got = lake.lights((0.0, 0.0, 0.0))
    assert 4 <= len(got) <= 10 and all(p.position[1] < 0 for p in got)
    far = [math.dist(p.position, (0, 0, 0)) for p in got]
    others = np.linalg.norm(lake.things["lantern", 0][0][:, :3, 3], axis=1)
    assert max(far) < np.sort(others)[len(far) - 1] + 0.6
    assert not lakes[0].lights((0.0, 0.0, 0.0))


# ---------------------------------------------------------------------------- pictures
def test_the_pictures_are_painted_and_fit_together():
    for kind in sf.MOTIFS:
        colour, bumps, lines = sf.carved(kind, 256)
        assert colour.shape == bumps.shape == (256, 256, 4) and lines.shape[:2] == (256, 256)
        assert lines[..., :3].max() > 100                             # every floor has at least its border to light up
    plain, carved = (sf.carved(k, 256)[2][..., 0].astype(int) for k in ("plain", "thread"))
    middle = np.s_[40:88, 40:88]
    assert plain[middle].max() < 40 < carved[middle].max()
    for make in (sf.stone, sf.clay, sf.bed, sf.turf, sf.snow):
        colour, bumps = make(64)
        assert colour.shape == bumps.shape == (64, 64, 4) and bumps[..., 2].mean() > 180
    colour, bumps, rough = sf.ice(64)
    assert colour.shape == bumps.shape == rough.shape == (64, 64, 4)
    lit = sf.glow(64)[..., :3].max(axis=2).astype(int)
    assert lit[32, 32] > 200 and lit[0].max() < 4                     # no edge to be seen round a glow
    for name in "AB":
        ink = sf.letter(name)[..., 3]
        assert 0.05 < (ink > 128).mean() < 0.6 and ink[0].max() == 0


def test_a_carving_repeats_without_a_seam():
    """Stone runs on from one side of its picture to the other."""
    for make in (sf.stone, sf.bed, sf.turf, sf.snow, sf.clay):
        img = make(128)[0][..., :3].astype(float)
        step = np.abs(np.diff(img, axis=0)).mean()
        assert np.abs(img[0] - img[-1]).mean() < step * 2.2 + 2, make.__name__


def test_it_always_looks_the_same_and_leaves_the_games_chance_alone(kits):
    random.seed(5)
    np.random.seed(5)
    first = random.random(), np.random.rand()
    random.seed(5)
    np.random.seed(5)
    lv = levels.LEVELS[9]
    one, two = (a.Lake(kits["dusk"], lv, 9) for _ in range(2))
    boards = [a.Board(lv, 9) for _ in range(2)]
    sf.carved("moth", 64)
    assert (random.random(), np.random.rand()) == first
    assert np.array_equal(one.plan.h, two.plan.h) and one.things.keys() == two.things.keys()
    for k in one.things:
        assert np.array_equal(one.things[k][0], two.things[k][0])
    for of in ("pillars", "dressing"):
        ours, same = (getattr(board, of) for board in boards)
        rows = [(ours[k], same[k]) if of == "pillars" else (ours[k][n], same[k][n]) for k in ours for n in ((0,) if of == "pillars" else ours[k])]
        assert ours.keys() == same.keys() and rows and all(np.array_equal(x, y) for p, q in rows for x, y in zip(p, q, strict=True))
    assert not np.array_equal(one.plan.h, a.Lake(kits["dusk"], levels.LEVELS[10], 10).plan.h)          # but every level has a lake of its own


# ---------------------------------------------------------------------------- on the screen
def test_a_level_draws_with_the_block_the_goal_and_the_lake():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    size = (480, 270)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    shared = a.Shared(win.ctx)
    kit, look, lv = a.Kit(shared, "meadow"), a.LOOKS["meadow"], levels.LEVELS[5]
    env = a.environment(win.ctx, look, size=(128, 64), samples=16)
    r = Renderer3D(win.ctx, size, shadow_size=1024, cascades=2)
    r.ssao = False
    frame = Frame(win.ctx, size)
    frame.post.update(vignette=0.0, bloom=0.0)
    board, lake, block = a.Board(lv, 5), a.Lake(kit, lv, 5), a.Block(shared)
    st = lv.initial()
    at = a.pose(lv, st)
    cam = a.camera(lv, 0, at[:3, 3])
    far = math.dist(cam.position, cam.target)
    r.shadow_near, r.shadow_distance = far - 9.0, far + 16.0

    def shot(with_block=True):
        r.begin(cam, env, lights=board.lights(look), fog=a.fog(look), time=0.0)
        lake.draw(r)
        board.draw(r, kit)
        if with_block:
            block.draw(r, at)
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3).astype(int)

    def colour(img, p, around=3):
        q = _screen(cam, 16 / 9, [p])[0]
        y, x = round((0.5 - q[1] / 2) * size[1]), round((q[0] / 2 + 0.5) * size[0])
        return img[y - around:y + around + 1, x - around:x + around + 1].mean(axis=(0, 1))

    full, bare = shot(), shot(False)
    top = colour(full, (at[0, 3] + 0.28, 2.0, at[2, 3] + 0.28), 1)
    assert top[0] > top[2] + 60                                       # the block is gold ...
    assert np.abs(colour(bare, (at[0, 3] + 0.28, 2.0, at[2, 3] + 0.28), 1) - top).max() > 40
    goal = colour(full, tp.place(lv, lv.goal, -0.5), 2)
    assert goal[0] > goal[2] + 50                                     # ... and so is the way out
    floors = [colour(bare, tp.place(lv, c), 2) for c in lv.tiles if lv.tiles[c][0] == rules.NORMAL and c != (st[1], st[2])]
    assert np.median([c.min() for c in floors]) > 120 and np.median([np.ptp(c) for c in floors]) < 60       # pale stone
    corner = full[-40:, :40].reshape(-1, 3).mean(axis=0)
    assert corner[2] > corner[0] + 30                                 # and blue water round it
    assert r.reflection_plane is None
    lake.release()
    shared.release()
    env.release()
    r.release()


def test_shapes_are_plain_data_without_opengl(shared):
    assert isinstance(shared.pillars[0], mesh.MeshData) and shared.stone == (None, None)
    shared.release()                                                  # nothing to give back
