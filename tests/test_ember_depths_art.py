"""Ember Depths' art for the engine remake: the stones of its four realms, the floors they stand up as, everyone and everything on
them, and the light. The rules decide what is there, what can be seen of it and how far the lantern reaches; the picture has to
agree, and it may never tell more than they do."""

import math
import random

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.games.depths import art3d as a
from arcadium.games.depths import cast3d as cs
from arcadium.games.depths import data, dungeon
from arcadium.games.depths import halls3d as h
from arcadium.games.depths import props3d as p3
from arcadium.games.depths.stone3d import HIGH, LOW, TILE
from arcadium.games.depths.world import World

ASPECTS = (16 / 9, 16 / 10, 4 / 3, 21 / 9, 32 / 9, 1.0, 9 / 16)
DEPTHS = {"undercroft": 2, "hollow": 4, "sunken": 7, "ember": 10}


@pytest.fixture(scope="module")
def kit():
    return h.Kit()                                                 # without a window: the pieces are plain data


@pytest.fixture(scope="module")
def cast(kit):
    return cs.Cast(kit)


def _world(depth: int, steps: int = 60, seed: int = 11) -> World:
    """A run on this floor that has walked about for a while and stands in the biggest room it has found."""
    random.seed(seed)
    w = World(seed)
    while w.depth < depth:
        w.descend_to(w.depth + 1)
    for _ in range(steps):
        far = dungeon.distance_map(w.floor, w.px, w.py)
        edge = [(d, *p) for p, d in far.items() if d and p != w.floor.exit and not all(
            w.explored[y * dungeon.W + x] for x in range(p[0] - 1, p[0] + 2) for y in range(p[1] - 1, p[1] + 2))]
        path = dungeon.find_path(w.floor, (w.px, w.py), min(edge)[1:], {w.floor.exit}) if edge else None
        if not path:
            break
        w.px, w.py = path[0]
        w.refresh_vision()
    if steps:
        mids = [(min(rw, 11) * min(rh, 9), x + rw // 2, y + rh // 2) for x, y, rw, rh in w.floor.rooms]
        mids = [m for m in mids if w.explored[m[2] * dungeon.W + m[1]] and w.floor.at(m[1], m[2]) == dungeon.FLOOR]
        _size, w.px, w.py = max(mids)
        w.refresh_vision()
    return w


@pytest.fixture(scope="module")
def worlds():
    return {key: _world(depth) for key, depth in DEPTHS.items()}


@pytest.fixture(scope="module")
def halls(kit, worlds):
    return {key: h.Halls(kit, w.floor, a.REALMS[key], w.items) for key, w in worlds.items()}


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw_instanced(self, data, mat, mats, tints=None, still=None):
        assert tints is None or len(tints) == len(mats)
        assert np.isfinite(mats).all()
        self.calls.append((mat, data, np.asarray(mats)))

    def places(self) -> list:
        """For everything that shows: the tiles it stands on. That is one, or those either side of a border."""
        near = lambda v: {int((v - 0.01) // TILE), int((v + 0.01) // TILE)}  # noqa: E731
        spots = {(round(float(m[0, 3]), 2), round(float(m[2, 3]), 2)) for mat, _d, mats in self.calls if not mat.shadow_only for m in mats}
        return [{(x, y) for x in near(px) for y in near(pz)} for px, pz in spots]


def _sound(data, least: float = 0.98) -> None:
    p, n, idx = data.positions, data.normals, data.indices.reshape(-1, 3)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all() and idx.max() < len(p)
    assert np.linalg.norm(n, axis=1) == pytest.approx(1.0, abs=2e-3)
    t = p[idx].astype(float)
    face = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    size = np.linalg.norm(face, axis=1)
    ok = (face * n[idx].sum(axis=1)).sum(axis=1) >= 0
    assert size[ok].sum() > least * size.sum()                     # its outside faces out


def _span(parts) -> tuple:
    pts = np.concatenate([m3.transform_points(m, d.positions) for _s, d, m, _t in parts])
    return pts.min(axis=0), pts.max(axis=0)


# ---------------------------------------------------------------------------- pieces
@pytest.mark.parametrize("name", list(h.PIECES))
def test_every_piece_is_sound_and_keeps_to_its_tile(kit, name):
    for pick in range(h.PIECES[name][0]):
        part = kit.piece(name, pick)
        _sound(part)
        lo, hi = part.positions.min(axis=0), part.positions.max(axis=0)
        if name in ("shaft", "block", "drum"):                     # light in the air, and what is never seen
            continue
        assert max(-lo[0], hi[0], -lo[2], hi[2]) < TILE / 2 * 1.3 and hi[1] <= HIGH + 0.12
        if h.PIECES[name][1] in (h.st.flags, h.st.basket) or name in ("sunk", "crust", "drifts", "landing"):
            assert hi[1] < 0.09                                    # nothing to trip over


@pytest.mark.parametrize("name", list(p3.ALL))
def test_what_stands_by_a_wall_stays_there(kit, name):
    for pick in range(p3.ALL[name][0]):
        for _surface, part in kit.prop(name, pick):
            _sound(part)
            lo, hi = part.positions.min(axis=0), part.positions.max(axis=0)
            assert hi[2] < 0.66 and hi[1] < HIGH and max(-lo[0], hi[0]) < 0.9      # the middle of the tile is free to stand on


def test_pieces_are_the_same_every_time():
    one, two = h.Kit(), h.Kit()
    for name in ("flags", "ashlar", "pillar", "spires"):
        assert (one.piece(name, 1).positions == two.piece(name, 1).positions).all()
        assert one.piece(name, 0).positions.shape != one.piece(name, 1).positions.shape or (one.piece(name, 0).positions != one.piece(name, 1).positions).any()


# ---------------------------------------------------------------------------- realms and floors
def test_ten_floors_lie_in_four_realms_one_under_the_other(kit):
    order = [a.realm_for(d).key for d in range(1, data.MAX_DEPTH + 1)]
    assert order == ["undercroft"] * 3 + ["hollow"] * 2 + ["sunken"] * 3 + ["ember"] * 2
    for r in a.REALMS.values():
        assert r.name and r.about and all(a.realm_for(d) is r for d in range(r.floors[0], r.floors[1] + 1))
        for name, surface in (r.floor, r.face, r.cope, r.cut, r.pillar, *(o[:2] for o in (*r.over, *r.climbs))):
            assert name == "none" or name in h.PIECES
            assert kit.surface(surface, r).ground_light > 0        # it can be remembered
        assert all(name in p3.ALL for name, _share in (*r.hangs, *r.lies))
        assert sum(s for _n, s in r.hangs) < 1 and sum(s for _n, s in r.lies) < 1


@pytest.mark.parametrize("depth", range(1, data.MAX_DEPTH + 1))
def test_every_tile_of_a_floor_is_built(kit, depth):
    w = _world(depth, 0, seed=30 + depth)
    before = random.getstate()
    built = h.Halls(kit, w.floor, a.realm_for(depth), w.items)
    assert random.getstate() == before                             # the game's luck is not touched
    r = Recorder()
    everything = bytes([1]) * (dungeon.W * dungeon.H)
    built.draw(r, everything)
    opens = {(x, y) for y in range(dungeon.H) for x in range(dungeon.W) if w.floor.tiles[y * dungeon.W + x] != dungeon.WALL}
    assert opens <= {p for spot in r.places() for p in spot}
    kinds = {(kind, x, y) for kind, x, y in built.stairs}
    assert ("out" if depth == 10 else "down", *w.floor.exit) in kinds and len(kinds) == 2
    assert ("back" if depth in (5, 10) else "landing") in {k for k, _x, _y in kinds}
    again = h.Halls(kit, w.floor, a.realm_for(depth), w.items)
    for one, two in zip(built.batches, again.batches, strict=True):
        assert one[0] is two[0] and (one[3] == two[3]).all()


@pytest.mark.parametrize("key", list(DEPTHS))
def test_nothing_is_drawn_that_is_not_known(halls, worlds, key):
    w, built = worlds[key], halls[key]
    built.follow(w.explored)
    r = Recorder()
    built.draw(r, bytes(dungeon.W * dungeon.H))
    assert not r.places()                                          # before the first look: nothing at all
    r = Recorder()
    built.draw(r, w.explored)
    known = {(x, y) for y in range(dungeon.H) for x in range(dungeon.W) if w.explored[y * dungeon.W + x]}
    assert r.places() and all(spot & known for spot in r.places())
    assert 0 < len(known) < dungeon.W * dungeon.H


@pytest.mark.parametrize("key", list(DEPTHS))
def test_no_wall_hides_a_floor_you_know(halls, worlds, key):
    """A wall with a known floor behind it is down, and what is left of it covers less than a fifth of that tile. One with a floor
    behind that you have not found stays up: it would give the floor away."""
    w, built = worlds[key], halls[key]
    built.follow(w.explored)
    down = built.sunk()[:-1].reshape(dungeon.H, dungeon.W)
    seen = np.frombuffer(bytes(w.explored), np.uint8).reshape(dungeon.H, dungeon.W) > 0
    some = 0
    for y in range(1, dungeon.H):
        for x in range(dungeon.W):
            behind = built.wall[y, x] and not built.wall[y - 1, x]
            assert down[y, x] == pytest.approx(h.SINK if behind and seen[y - 1, x] else 0.0, abs=1e-6)
            some += behind and bool(seen[y - 1, x])
    assert some > 5 and LOW / math.tan(a.TILT) < TILE / 5
    fresh = h.Halls(h.Kit(), w.floor, a.REALMS[key], w.items)
    fresh.follow(w.explored, 1 / 60)
    assert 0 < fresh.sunk().max() < 0.05                           # and it goes gently
    for _ in range(40):
        fresh.follow(w.explored, 1 / 60)
    assert np.abs(fresh.sunk() - built.sunk()).max() < 1e-5


def test_finds_and_stairs_are_never_buried(halls, worlds):
    for key, w in worlds.items():
        built = halls[key]
        kept = built.taken
        assert set(w.items) <= kept and w.floor.start in kept and w.floor.exit in kept


# ---------------------------------------------------------------------------- the light
@pytest.mark.parametrize("key", list(DEPTHS))
def test_the_dark_keeps_its_secrets(worlds, key):
    """Black where nothing is known, cold where you have been, warm where you are; and no glow leaks out of the unknown."""
    w, sight = worlds[key], h.Sight()
    sight.follow(w, w.light_radius())
    sight.glows = [(x, y, (3.0, 2.0, 1.0), 1.5) for y in range(2, dungeon.H - 2, 3) for x in range(2, dungeon.W - 2, 3)]
    sight.paint(a.REALMS[key])
    tiles = sight.image[1::2, 1::2]                                # one dot in the middle of every tile
    seen = np.frombuffer(bytes(w.explored), np.uint8).reshape(dungeon.H, dungeon.W) > 0
    assert not tiles[~seen].any() and (tiles[seen][:, 3] == 1).all() and (tiles[seen][:, :3] > 0).all()
    sight.glows = []
    sight.paint(a.REALMS[key])
    lit = np.zeros_like(seen)
    for x, y in w.visible:
        lit[y, x] = True
    here = sight.image[1::2, 1::2]
    past, now = here[seen & ~lit][:, :3], here[w.py, w.px, :3]
    assert (past[:, 2] > past[:, 0]).all() and now[0] > now[2] and now.sum() > 1.0


def test_the_picture_of_the_light_lies_on_the_tiles():
    sight = h.Sight()
    x, z, sx, sz = sight.mapping
    rows, cols = sight.image.shape[:2]
    for tx, ty in ((0, 0), (7, 3), (dungeon.W - 1, dungeon.H - 1)):
        wx, _up, wz = a.at(tx, ty)
        assert (wx - x) * sx * cols == pytest.approx(2 * tx + 1.5) and (wz - z) * sz * rows == pytest.approx(2 * ty + 1.5)


def test_the_light_eases_after_you():
    w = _world(1, 6)
    sight, there = h.Sight(), h.Sight()
    there.follow(w, w.light_radius())
    sight.follow(w, w.light_radius(), 1 / 60)
    assert 0 < sight.seen.max() < 0.2
    for _ in range(90):
        sight.follow(w, w.light_radius(), 1 / 60)
    assert np.abs(sight.seen - there.seen).max() < 1e-3 and np.abs(sight.lit - there.lit).max() < 1e-3


def test_the_lamp_reaches_as_far_as_the_rules_say():
    w = _world(1, 0)
    last = 0.0
    for oil in (0, 15, 40, 70, 100, 120):
        w.oil = float(oil)
        lamp, round_it = a.lantern((0, a.HEIGHT, 0), w.light_radius())
        assert lamp.range >= w.light_radius() * TILE and lamp.range < (w.light_radius() + 1) * TILE
        assert lamp.shadows and not round_it.shadows and lamp.intensity > last
        last = lamp.intensity
    assert a.HEIGHT > HIGH                                         # it hangs over the walls that are down, and over everyone's head


# ---------------------------------------------------------------------------- the eye
@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_pointer_finds_the_tile_it_points_at(aspect):
    cam = a.camera(20.0, 14.0, aspect, a.width(7.5))
    for x in range(14, 27, 2):
        for y in range(9, 20, 2):
            u, v = a.on_screen(cam, aspect, x, y)
            assert a.aim(cam, aspect, u, v) == pytest.approx((x, y), abs=1e-6)
    u, v = a.on_screen(cam, aspect, 20, 14)
    assert abs(u - 0.5) < 0.01 and 0.4 < v < 0.6                   # and you are in the middle


@pytest.mark.parametrize("aspect", ASPECTS)
def test_whatever_the_lantern_shows_is_in_the_picture(aspect):
    """Up, down and to the sides, as far as the light goes: whole on a wide screen, and at least six tiles each way on any."""
    w = _world(1, 0)
    for oil in (0, 20, 60, 120):
        w.oil = float(oil)
        far = w.light_radius()
        cam = a.camera(20.0, 14.0, aspect, a.width(far))
        side = far if aspect >= 1.3 else min(far, 6.0)
        for dx, dy in ((side, 0), (-side, 0), (0, far), (0, -far)):
            u, v = a.on_screen(cam, aspect, 20 + dx, 14 + dy)
            assert 0 <= u <= 1 and 0 <= v <= 1, (oil, dx, dy, u, v)
    assert a.width(1.6) < a.width(6.5) < a.width(8.6)              # it draws in as the oil runs out


@pytest.mark.parametrize("aspect", ASPECTS)
def test_no_room_you_remember_is_cut_off_inside_the_picture(halls, worlds, aspect):
    w, built = worlds["undercroft"], halls["undercroft"]
    built.follow(w.explored)
    everything = bytes([1]) * (dungeon.W * dungeon.H)
    whole, part = Recorder(), Recorder()
    cam = a.camera(28.0, 18.0, aspect, a.width(8.6))
    built.draw(whole, everything)
    built.draw(part, everything, (28.0, 18.0), a.in_view(cam, aspect, 28.0, 18.0))
    shown = lambda spot: any(0 <= u <= 1 and 0 <= v <= 1 for u, v in (a.on_screen(cam, aspect, x, y) for x, y in spot))  # noqa: E731
    must = {frozenset(s) for s in whole.places() if all(shown([p]) for p in s)}
    assert len(must) > 100 and must <= {frozenset(s) for s in part.places()}


# ---------------------------------------------------------------------------- everyone
def test_everyone_in_the_rules_has_a_figure():
    assert set(data.MONSTERS) | {"player"} == set(cs.KINDS)


@pytest.mark.parametrize("kind", list(cs.KINDS))
def test_a_figure_is_sound_and_stands_on_its_tile(cast, kind):
    one = cast[kind]
    big = cs.SCALE.get(kind, 1.18)
    for pose in ({"sleep": 0.0}, {"gait": 0.4, "sleep": 0.0}, {"strike": 0.5, "sleep": 0.0}, {"wind": 1.0, "sleep": 0.0}, {"sleep": 1.0}, {"fuse": 1.0, "sleep": 0.0}):
        parts = one.pose(2.3, **pose)
        for _surface, d, m, _tint in parts:
            _sound(d, 0.90)
            assert np.isfinite(m).all()
        lo, hi = _span(parts)
        assert lo[1] * big > -0.10                                 # a sleeper sags a little into its cloth, no more
        assert max(-lo[0], hi[0]) * big < (1.9 if kind.startswith("boss") else 1.0)       # room for a neighbour
        assert sum(len(d.indices) // 3 for _s, d, _m, _t in parts) < 9000


def test_sizes_tell_who_is_dangerous(cast):
    def bulk(kind):
        lo, hi = _span(cast[kind].pose(1.0, sleep=0.0))
        return float(np.prod(hi - lo)) * cs.SCALE.get(kind, 1.18) ** 3

    assert bulk("imp") < bulk("brute") < bulk("boss1") < bulk("boss2") and bulk("scuttler") < bulk("brute")


@pytest.mark.parametrize("kind,sign,least", [("brute", "wind", 0.2), ("boss1", "wind", 0.2), ("boss1", "fuse", 0.4), ("boss2", "wind", 0.1), ("bloat", "fuse", 0.05), ("summoner", "wind", 0.15)])
def test_a_blow_that_can_be_seen_coming_changes_the_figure(cast, kind, sign, least):
    calm, ready = (_span(cast[kind].pose(1.0, sleep=0.0, **{sign: k})) for k in (0.0, 1.0))
    assert max(np.abs(calm[0] - ready[0]).max(), np.abs(calm[1] - ready[1]).max()) > least


def test_a_mimic_is_not_to_be_told_from_a_chest(cast):
    name, make, tints = p3.loot("chest", {})
    assert not tints
    real = sorted((s, tuple(np.round(d.positions.sum(axis=0), 3))) for s, d in make())
    fake = [(s, m3.transform_points(m, d.positions)) for s, d, m, t in cast["mimic"].pose(3.0, sleep=1.0) if t is None]
    whole, copy = np.concatenate([d.positions for _s, d in make()]), np.concatenate([p for _s, p in fake])
    assert whole.shape == copy.shape and np.abs(np.sort(whole, axis=0) - np.sort(copy, axis=0)).max() < 1e-5
    assert {s for s, _p in fake} == {s for s, _p in real}
    awake = cast["mimic"].pose(3.0, sleep=0.0)
    assert len(awake) > len(fake)                                  # and then it is


def test_the_hero_carries_what_the_run_has(cast):
    hero = cast["player"]
    looks = set()
    for tier in range(len(data.WEAPONS)):
        looks.add(tuple(sorted(id(d) for _s, d, _m, _t in hero.pose(0.0, weapon=tier, armour=0))))
    for tier in range(1, len(data.ARMOURS)):
        looks.add((tier, *sorted(id(d) for _s, d, _m, _t in hero.pose(0.0, weapon=0, armour=tier))))
    assert len(looks) == len(data.WEAPONS) + len(data.ARMOURS) - 1
    hero.pose(0.0)
    assert hero.flame[1] * cs.SCALE["player"] > HIGH               # the flame is over the walls, wherever you stand
    assert math.hypot(hero.flame[0], hero.flame[2]) < 0.75


def test_things_that_differ_look_different():
    look = {pid: (i, data.SHAPES[i]) for i, pid in enumerate(data.POTION_ORDER)}
    bottles = [p3.loot("potion", {"id": pid}, look[pid]) for pid in data.POTION_ORDER]
    assert len({b[0] for b in bottles}) == len(bottles) and len({b[2]["potion"] for b in bottles}) == len(bottles)
    one, two = (p3.loot("potion", {"id": pid}, look["heal"]) for pid in ("heal", "poison"))
    assert one[0] == two[0] and one[2] == two[2]                   # but a bottle never says what is in it
    assert len({p3.loot("scroll", {"id": s})[2]["seal"] for s in data.SCROLLS}) == len(data.SCROLLS)
    things = [("oil", {}), ("gold", {"n": 5}), ("chest", {})] + [("weapon", {"tier": k}) for k in range(6)] + [("armour", {"tier": k}) for k in range(6)]
    made = [p3.loot(k, d) for k, d in things]
    assert len({m[0] for m in made}) == len(made)
    for _name, make, _tints in made + bottles:
        for _surface, d in make():
            _sound(d, 0.9)
            lo, hi = d.positions.min(axis=0), d.positions.max(axis=0)
            assert max(-lo[0], hi[0], -lo[2], hi[2]) * 1.25 < 0.75 and lo[1] > -0.02 and hi[1] < 1.0


# ---------------------------------------------------------------------------- drawn
SIZE = (640, 360)
ASPECT = SIZE[0] / SIZE[1]


@pytest.fixture(scope="module")
def stage():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    try:
        win = Window(SIZE, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    ctx = win.ctx
    r, frame = Renderer3D(ctx, SIZE, shadow_size=16, cascades=0), Frame(ctx, SIZE)
    r.lamp_shadow_size = 512
    env, kit = a.dark(ctx), h.Kit(ctx)
    folk, sight, built = cs.Cast(kit), h.Sight(ctx), {}

    def shot(w, people=(), lamp=True):
        realm = a.realm_for(w.depth)
        if id(w) not in built:
            built[id(w)] = h.Halls(kit, w.floor, realm, w.items)
            built[id(w)].follow(w.explored)
        cam = a.camera(w.px, w.py, ASPECT, a.width(w.light_radius()))
        a.set_realm(env, r, frame, realm)
        frame.post["bloom"] = 0.0
        sight.follow(w, w.light_radius())
        sight.paint(realm)
        r.ground = sight
        for kind, x, y in people:
            px, _up, pz = a.at(x, y)
            folk.add(cs.turned(folk[kind].pose(1.0, sleep=0.0), px, pz, 0.4, cs.SCALE.get(kind, 1.18)))
        r.begin(cam, env, lights=a.lantern(a.at(w.px, w.py, a.HEIGHT), w.light_radius()) if lamp else [], time=1.0)
        built[id(w)].draw(r, w.explored, (w.px, w.py))
        folk.draw(r)
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        assert ctx.error == "GL_NO_ERROR"
        return np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(int), cam

    return shot


def _tile(img, cam, x, y, half=9, up=0.0):
    u, v = a.on_screen(cam, ASPECT, x, y, up)
    i, j = round(u * SIZE[0]), round(v * SIZE[1])
    if not (half <= i < SIZE[0] - half and half <= j < SIZE[1] - half):
        return None
    return img[j - half:j + half, i - half:i + half].reshape(-1, 3)


@pytest.mark.parametrize("key", list(DEPTHS))
def test_the_lantern_lights_what_you_see_and_nothing_else_shows(stage, worlds, key):
    w = worlds[key]
    img, cam = stage(w)
    lit = {d: [] for d in ("near", "far", "past", "unknown")}
    for y in range(1, dungeon.H - 1):
        for x in range(1, dungeon.W - 1):
            spot = _tile(img, cam, x, y, 4)
            if spot is None:
                continue
            around = [w.explored[(y + b) * dungeon.W + x + c] for b in (-1, 0, 1, 2) for c in (-1, 0, 1) if y + b < dungeon.H]
            if not any(around):
                lit["unknown"].append(spot.max())
            elif w.floor.at(x, y) == dungeon.FLOOR and w.explored[y * dungeon.W + x]:
                far = w.visible.get((x, y))
                lit["past" if far is None else "near" if far < 2.5 else "far"].append(spot.mean())
    assert max(lit["unknown"]) <= 6                                # black
    assert np.mean(lit["near"]) > 45 and np.mean(lit["near"]) > 1.5 * np.mean(lit["far"])
    assert not lit["past"] or 2 < np.mean(lit["past"]) < 0.7 * np.mean(lit["near"])


@pytest.mark.parametrize("key", list(DEPTHS))
def test_everyone_stands_out_wherever_the_light_reaches(stage, worlds, key):
    """Against every realm's floor, near the lantern and at the edge of its light."""
    w = worlds[key]
    spots = [p for p, far in sorted(w.visible.items(), key=lambda e: (e[1], e[0])) if 1.5 < far < w.light_radius() - 0.6
             and w.floor.at(*p) == dungeon.FLOOR and all(w.floor.at(p[0] + b, p[1] + c) != dungeon.WALL for b, c in h.SIDES)]
    picked = []
    for p in spots:
        if all(max(abs(p[0] - q[0]), abs(p[1] - q[1])) >= 2 for q in picked):
            picked.append(p)
    assert len(picked) >= 3
    bare, cam = stage(w)
    kinds = [k for k in cs.KINDS if k != "player"]
    for turn in range(0, len(kinds), len(picked)):
        some = list(zip(kinds[turn:turn + len(picked)], picked, strict=False))
        full, _cam = stage(w, [(k, *p) for k, p in some])
        for kind, p in some:
            before, after = (_tile(i, cam, *p, 12, 0.6) for i in (bare, full))
            if before is None:
                continue
            change = np.abs(after - before).max(axis=1)
            assert np.mean(change > 22) > 0.16, (key, kind, p, float(np.mean(change > 22)))
