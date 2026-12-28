"""Neon Arena's art for the engine remake: neon tubes exactly as big as the classic shapes, a pointer that hits what it points at,
a field that is never cut off or covered, and a net that gives and comes to rest. The rules decide what is true; the picture has to
agree."""

import math
import random
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.games.neon_arena import art, waves
from arcadium.games.neon_arena import art3d as a
from arcadium.games.neon_arena import cast3d as cs
from arcadium.games.neon_arena import game as g
from arcadium.games.neon_arena import grid as classic_grid
from arcadium.games.neon_arena import net3d as nt
from arcadium.games.neon_arena import surfaces3d as sf
from arcadium.games.neon_arena import yard3d as yd

ASPECTS = (16 / 9, 16 / 10, 4 / 3, 5 / 4, 21 / 9, 32 / 9, 1.0, 9 / 16)
METRE = nt.METRE


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        self.calls.append((mat.name, data, [m3.identity() if m is None else m], np.array([tint])))

    def draw_instanced(self, data, mat, mats, tints=None):
        assert tints is None or len(tints) == len(mats)
        assert np.isfinite(mats).all()
        self.calls.append((mat.name, data, list(mats), tints))

    def of(self, data):
        return [(m, t) for _n, d, m, t in self.calls if d is data]


class Floor:
    def __init__(self):
        self.lamps = []

    def add(self, places, light, reach=6.0):
        places = np.asarray(places, float).reshape(-1, 3)
        assert np.isfinite(places).all() and np.isfinite(light).all() and np.min(light) >= 0 and reach > 0
        self.lamps += [(tuple(p), reach) for p in places]


@pytest.fixture(scope="module")
def cast():
    return cs.Cast(None)


def _sound(data):
    p, n, idx = data.positions, data.normals, data.indices
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all()
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3


def _facing(data):
    """How far each triangle's winding agrees with its normals: negative where one would be drawn inside out."""
    tri = data.indices.reshape(-1, 3)
    p = data.positions[tri].astype(float)
    return (np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0]) * data.normals[tri].mean(axis=1)).sum(axis=1)


def _enemy(kind, x=640.0, y=390.0, **kw):
    e = g.Enemy(kind, x, y)
    e.born, e.ang, e.a = 1.0, 0.0, 0.0
    for k, v in kw.items():
        setattr(e, k, v)
    return e


def _state(**kw):
    """What of a game the picture reads."""
    base = dict(enemies=[], spawns=[], bullets=[], geoms=[], alive=True, px=640.0, py=390.0, aim=0.0, pvx=0.0, pvy=0.0, shield=0.0, moving=False)
    return SimpleNamespace(**{**base, **kw})


# ---------------------------------------------------------------------------- shapes
def test_every_shape_is_sound_and_none_is_inside_out():
    every = {f"{key} {part}": d for key, parts in cs.shapes().items() for part, d in zip(("gas", "glass", "steel"), parts, strict=True) if d is not None}
    steel, rail = yd.frame()
    every.update({"gem": cs.gem(), "shard": cs.shard(), "frame": steel, "rail gas": rail[0], "rail glass": rail[1]})
    for ch in "".join(look.word + look.scrap for look in a.LOOKS.values()):
        every.update({f"{ch} {i}": d for i, d in enumerate(yd.letter(ch))})
    for name, data in every.items():
        _sound(data)
        turned = _facing(data)                                                                # hairline folds inside the tightest bends are all there may be
        assert -turned[turned < 0].sum() < 0.002 * np.abs(turned).sum(), name


def _span(data):
    """Its farthest corner from the middle, seen from above, in the game's pixels."""
    return float(np.hypot(data.positions[:, 0], data.positions[:, 2]).max() * METRE)


def test_each_shape_is_as_big_as_the_classic_one():
    """What looks the same must hit the same. The outline of the glass runs where the classic line does, to the tube's own width."""
    tube = cs.TUBE * METRE
    far = lambda pts, k: max(math.hypot(x, y) for x, y in pts) * k                             # noqa: E731
    radius = {k: _enemy(k).r for k in "cwsnh"}
    classic = {"c": far(art._DIAMOND, radius["c"] * 0.95), "w": far(art._PINWHEEL, radius["w"]), "s": far(art._SQUARE, radius["s"] * 0.8),
               "m": far(art._SQUARE, 10 * 0.8), "n": radius["n"], "link": 7.0, "h": radius["h"],
               "ship": max(far(art.PLAYER_SHAPE, 1.5), *(far(c, 1.5) for c in art._CLAW))}
    for key, want in classic.items():
        got = _span(cs.shapes()[key][1])
        assert want - 2.2 * tube < got < want + 1.5 * tube, key                                # its corners are bent round, so a little is missing there
    for kind, r in radius.items():
        assert cs.SIZE[kind] * METRE == pytest.approx(r)
    assert cs.SIZE["m"] * METRE == 10 and _enemy("h").hp == cs.WELL_HP and cs.BODY * METRE == 7


def test_the_gas_runs_inside_the_glass():
    for gas, skin, _steel in cs.shapes().values():
        for axis in range(3):
            assert skin.positions[:, axis].min() < gas.positions[:, axis].min() < gas.positions[:, axis].max() < skin.positions[:, axis].max()


def test_colours_are_the_classic_ones_and_can_be_told_apart():
    hue = lambda c: np.array(c[:3], float) / np.linalg.norm(c[:3])                             # noqa: E731
    kinds = "cwsnh"
    for k in kinds:
        assert np.argmax([hue(cs.GAS[k]) @ hue(art.COLORS[q]) for q in kinds]) == kinds.index(k)
    pairs = [(p, q) for p in kinds for q in kinds if p < q]
    assert min(np.linalg.norm(np.subtract(cs.GAS[p], cs.GAS[q])) for p, q in pairs) > 100
    assert cs.GAS["m"] == cs.GAS["s"]                                                         # a splitter's minis are splitters


@pytest.mark.parametrize("angle", [0.0, 0.7, math.pi / 2, 2.5, -2.0, -math.pi / 2])
def test_things_point_where_the_rules_turn_them(angle):
    pts = [(14, 0), (-9, 9), (-4, 0), (10, -7)]
    want = art.xform(pts, 500.0, 300.0, angle, 1.0)
    x, z = nt.place(500.0, 300.0)
    m = cs.placed(x, cs.RIDE, z, angle)[0]
    got = m3.transform_points(m, [(px / METRE, 0.0, py / METRE) for px, py in pts])
    assert [nt.back(p[0], p[2]) for p in got] == [pytest.approx(w, abs=1e-2) for w in want]
    leaning = cs.placed(x, 0.0, z, angle, 1.0, 0.2, 0.3)[0]
    assert np.linalg.det(leaning[:3, :3]) == pytest.approx(1.0, abs=1e-5)                     # turned, never mirrored
    assert m3.transform_points(leaning, [(1.0, 0.0, 0.0)])[0][1] < 0                          # its nose goes down as it speeds up


# ---------------------------------------------------------------------------- what of the rules can be seen
def test_everything_on_the_field_is_drawn_where_it_is(cast):
    snake = _enemy("n", 300.0, 200.0, segs=[[300.0 - 14 * i, 200.0] for i in range(1, 9)])
    foes = [_enemy("c", 100.0, 100.0), _enemy("w", 1200.0, 650.0), _enemy("s", 700.0, 300.0), _enemy("s", 720.0, 320.0, mini=True, r=10.0), snake, _enemy("h", 900.0, 500.0, b=14.0),
            _enemy("c", 400.0, 400.0, dead=True)]
    state = _state(enemies=foes, bullets=[[200.0, 300.0, 1000.0, 0.0, 1.0], [220.0, 300.0, 0.0, 1000.0, 1.0]], geoms=[[500.0, 500.0, 0, 0, 5.0, 0.3]])
    before = repr([(e.x, e.y, e.hp, e.ang) for e in foes])
    random.seed(4)
    chance = random.getstate()
    r, floor = Recorder(), Floor()
    cast.pose(state, 1.0)
    cast.draw(r, floor)
    assert random.getstate() == chance and repr([(e.x, e.y, e.hp, e.ang) for e in foes]) == before          # it only looks

    def at(key):
        return [nt.back(m[0, 3], m[2, 3]) for mats, _t in r.of(cast.parts[key][1]) for m in mats]

    for key, e in (("c", foes[0]), ("w", foes[1]), ("s", foes[2]), ("core", foes[2]), ("m", foes[3]), ("n", snake), ("h", foes[5])):
        assert at(key) == [pytest.approx((e.x, e.y), abs=1e-2)], key
    assert at("link") == [pytest.approx(tuple(s), abs=1e-2) for s in snake.segs]
    assert at("ship") == [pytest.approx((640.0, 390.0), abs=1e-2)] and len(at("arc")) == 2
    shots = [m for mats, _t in r.of(cast.bolt) for m in mats]
    assert [nt.back(m[0, 3], m[2, 3]) for m in shots] == [pytest.approx((200.0, 300.0), abs=1e-2), pytest.approx((220.0, 300.0), abs=1e-2)]
    along = [m[:3, 0] / np.linalg.norm(m[:3, 0]) for m in shots]
    assert np.allclose(along, [(1, 0, 0), (0, 0, 1)], atol=1e-6)
    assert len([m for mats, _t in r.of(cast.gem) for m in mats]) == 1
    # and each of them lights the floor below it
    feet = np.array([p for p, _reach in floor.lamps])
    for e in foes[:6]:
        x, z = nt.place(e.x, e.y)
        assert np.hypot(feet[:, 0] - x, feet[:, 2] - z).min() < 0.02


@pytest.mark.parametrize(("kind", "full"), [("s", 3), ("n", 3), ("h", 14)])
def test_bulbs_count_the_hits_that_are_left(cast, kind, full):
    """A dark bulb for every hit it has had: how hurt it is can be read without telling colours apart."""
    for hp in range(1, full + 1):
        r = Recorder()
        cast.pose(_state(enemies=[_enemy(kind, hp=hp, b=14.0)], alive=False), 0.0)
        cast.draw(r)
        rows = np.concatenate([t[:, :3].max(axis=1) for _m, t in r.of(cast.bulb)])
        eye = 1 if kind == "n" else 0
        assert len(rows) == full + eye and (rows > 1).sum() == hp + eye


def test_a_spawn_closes_in_and_catches_before_it_can_hurt(cast):
    ring, lit = [], []
    for left in (0.92, 0.6, 0.3, 0.05):
        shown = []
        for t in np.arange(0, 1, 1 / 60):
            r = Recorder()
            cast.pose(_state(spawns=[[400.0, 300.0, "w", left, 1.0, 0.0]], alive=False), t)
            cast.draw(r)
            shown.append(r.of(cast.parts["w"][0])[0][1][0, :3].max())
            size = np.linalg.norm(r.of(cast.parts["arc"][1])[0][0][0][:3, 0])
        ring.append(size)
        lit.append(np.mean(np.array(shown) > 0.5))
    assert ring == sorted(ring, reverse=True) and ring[-1] < ring[0] / 2
    assert lit == sorted(lit) and lit[0] == 0 and lit[-1] > 0.5                               # dead glass, a flicker, and then it burns
    tries = []
    for age in (0.02, 0.07, 0.12, 0.17, 0.22, 0.30):
        r = Recorder()
        cast.pose(_state(spawns=[[400.0, 300.0, "w", 1.0 - age, 1.0, 0.0]], alive=False), 0.0)
        cast.draw(r)
        tries.append(bool(r.of(cast.parts["w"][0])[0][1][0, :3].max() > 0.5))
    assert tries == [True, False, True, False, True, False]                                   # the starter tries three times, as it is heard


def test_a_hit_flashes_white_and_a_well_about_to_close_blinks(cast):
    def tint(e, t=0.0):
        r = Recorder()
        cast.pose(_state(enemies=[e], alive=False), t)
        cast.draw(r)
        return r.of(cast.parts[e.kind][1])[0][1][0, :3]

    calm, hit = tint(_enemy("s")), tint(_enemy("s", flash=0.2))
    assert calm.min() < 0.1 * calm.max() and hit.min() > 0.9 * hit.max()
    steady = {round(float(tint(_enemy("h", b=14.0, life=8.0), t).max()), 4) for t in np.arange(0, 1, 0.05)}
    ending = {round(float(tint(_enemy("h", b=14.0, life=1.0), t).max()), 4) for t in np.arange(0, 1, 0.05)}
    assert len(steady) == 1 and len(ending) == 2


def test_a_ship_that_cannot_be_hurt_blinks_and_an_empty_field_draws(cast):
    seen = set()
    for t in np.arange(0, 1, 0.05):
        r = Recorder()
        cast.pose(_state(shield=0.4), t)
        cast.draw(r)
        seen.add(tuple(np.round(r.of(cast.parts["ship"][1])[0][1][0, :3], 3)))
    assert len(seen) == 2
    r = Recorder()
    cast.pose(_state(alive=False), 0.0)
    cast.draw(r, Floor())
    assert not r.calls


# ---------------------------------------------------------------------------- the camera
def _corners():
    x, z = nt.W / 2 + 2 * yd.BEAM, nt.D / 2 + 2 * yd.BEAM
    return np.array([(sx * x, 0.0, sz * z) for sz in (-1, 1) for sx in (-1, 1)])


@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_whole_field_and_its_sign_are_always_in_view(aspect):
    cam = a.camera(aspect)
    seen = m3.transform_points(cam.projection(aspect) @ cam.view(), _corners())
    assert np.abs(seen[:, 0]).max() <= a.SIDES + 1e-3 and seen[:, 1].min() >= a.BOTTOM - 1e-3 and seen[:, 1].max() <= a.TOP + 1e-3
    assert np.abs(seen[:, 0]).max() == pytest.approx(a.SIDES, abs=2e-3) or np.ptp(seen[:, 1]) == pytest.approx(a.TOP - a.BOTTOM, abs=2e-3)     # and no smaller than it must be
    look = a.LOOKS["motel"]
    word = np.concatenate([m3.transform_points(yd.lean((i - 2) * yd.STEP_X, yd.RISE, yd.SIGN_Z), yd.letter(ch)[0].positions) for i, ch in enumerate(look.word)])
    sign = m3.transform_points(cam.projection(aspect) @ cam.view(), word)
    assert sign[:, 1].max() < 0.98 and np.abs(sign[:, 0]).max() < 0.9
    assert sign[:, 1].min() > seen[:, 1].max() - 0.01                                         # it stands clear of the field, above its far edge
    left = (1 - np.abs(sign[:, 0]).max()) * aspect * 540                                      # room for the readouts beside it, in the interface's pixels
    if aspect >= 4 / 3:
        assert left > 380 or sign[:, 1].max() < 1 - 2 * 170 / 1080                            # or it stands below them, where the window is tall


@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_pointer_finds_the_place_it_points_at(aspect):
    for sway in ((0.0, 0.0), (0.3, -0.2)):
        cam = a.camera(aspect, sway)
        for x in (40.0, 333.0, 640.0, 1240.0):
            for y in (90.0, 390.0, 690.0):
                u, v = a.on_screen(cam, aspect, x, y)
                assert 0 < u < 1 and 0 < v < 1 or any(sway)
                assert a.aim(cam, aspect, u, v) == pytest.approx((x, y), abs=0.05)
    assert nt.place(640.0, 390.0) == (0.0, 0.0) and nt.back(*nt.place(77.0, 555.0)) == pytest.approx((77.0, 555.0))
    assert tuple(g.ARENA) == nt.ARENA


def test_a_metre_looks_nearly_as_long_everywhere():
    """A long lens: speed and distance must look the same at the far edge as at the near one."""
    cam = a.camera(16 / 9)
    wide = [a.on_screen(cam, 16 / 9, 680.0, y)[0] - a.on_screen(cam, 16 / 9, 600.0, y)[0] for y in (90.0, 390.0, 690.0)]
    assert wide == sorted(wide) and wide[0] / wide[2] > 0.88
    tall = [a.on_screen(cam, 16 / 9, 640.0, y + 40)[1] - a.on_screen(cam, 16 / 9, 640.0, y - 40)[1] for y in (130.0, 650.0)]
    assert tall[0] / tall[1] > 0.8
    across = a.on_screen(cam, 16 / 9, 680.0, 390.0)[0] - a.on_screen(cam, 16 / 9, 600.0, 390.0)[0]
    down = a.on_screen(cam, 16 / 9, 640.0, 430.0)[1] - a.on_screen(cam, 16 / 9, 640.0, 350.0)[1]
    assert down / (across * 16 / 9) > 0.9                                                     # and a circle is nearly round


# ---------------------------------------------------------------------------- the quarters
def test_a_letter_lights_up_for_every_wave_and_the_words_run_out_with_them():
    assert len(waves.WAVES) == sum(len(look.word) for look in a.LOOKS.values()) == 20
    seen = [a.quarter(n) for n in range(1, 21)]
    assert [k for k, _n in seen[::5]] == list(a.QUARTERS) and [n for _k, n in seen] == [0, 1, 2, 3, 4] * 4
    assert a.quarter(21) == a.quarter(1) and a.quarter(1.9) == a.quarter(1) and a.quarter(0) == a.quarter(1)


def test_the_quarters_look_different_and_nothing_in_them_passes_for_an_enemy():
    looks = list(a.LOOKS.values())
    for i, one in enumerate(looks):
        for two in looks[:i]:
            assert np.linalg.norm(np.subtract(one.rail, two.rail)) > 60 and one.word != two.word
            assert np.linalg.norm(np.subtract(one.tubes[0], two.tubes[0])) > 60
    for look in looks:                                                                        # the net at rest is far dimmer than any tube
        cold, _hot = a.net_colours(look)
        weakest = min(cs.tinted(cs.GAS[k], cs.POWER[k]).max() for k in "cwsnh")
        assert max(c.max() for c in cold) < 0.45 * weakest


def test_the_yard_stands_still_and_keeps_off_the_field():
    for look in a.LOOKS.values():
        yard, again = yd.Yard(None, look), yd.Yard(None, look)
        assert [m.tolist() for m, _p in yard.scrap] == [m.tolist() for m, _p in again.scrap]  # the same every time
        assert len(yard.letters) == 5
        for (m, _parts), ch in zip(yard.scrap, look.scrap, strict=False):
            p = m3.transform_points(m, yd.letter(ch)[0].positions)
            inside = (np.abs(p[:, 0]) < nt.W / 2 + 0.2) & (np.abs(p[:, 2]) < nt.D / 2 + 0.2)
            assert not inside.any() and p[:, 1].min() > yd.FLOOR - 0.2 and p[:, 1].max() < 0.6
        for lit in ((0,) * 5, (1, 1, 0, 0, 0), (1,) * 5):
            r, floor = Recorder(), Floor()
            yard.shine(floor, lit)
            yard.draw(r, lit)
            lamps = yard.lamps(lit)
            assert len(lamps) == len(yd.LAMPS) + sum(lit) and floor.lamps
            glow = [r.of(parts[1])[0][1][0, :3].max() for _at, parts in yard.letters]
            assert [k > 1 for k in glow] == [bool(k) for k in lit]
            names = [c[0] for c in r.calls]
            assert names.index("asphalt") < names.index("paint") < names.index("puddles")


def test_the_letters_face_the_player():
    cam = a.camera(16 / 9)
    to_eye = np.subtract(cam.position, cam.target) / math.dist(cam.position, cam.target)
    front = yd.lean(0, 0, 0)[:3, :3] @ (0.0, 0.0, 1.0)
    assert front @ to_eye > 0.99
    up = m3.transform_points(cam.projection(16 / 9) @ cam.view(), m3.transform_points(yd.lean(0, yd.RISE, yd.SIGN_Z), [(0, 0, 0), (0, yd.TALL, 0), (0.5, 0, 0)]))
    assert up[1][1] > up[0][1] + 0.1 and up[2][0] > up[0][0]                                  # upright, and not in mirror writing


# ---------------------------------------------------------------------------- the surfaces
def test_the_pictures_are_the_same_every_time_and_the_asphalt_has_no_seams():
    rgb, normal, rough = sf.asphalt(256)
    again = sf.asphalt(256)
    for p, q in zip((rgb, normal, rough), again, strict=True):
        assert np.array_equal(p, q)
    grey = rgb[..., :3].mean(axis=2)
    inside = np.abs(np.diff(grey, axis=1)).mean()
    assert np.abs(grey[:, 0] - grey[:, -1]).mean() < 1.6 * inside and np.abs(grey[0] - grey[-1]).mean() < 1.6 * inside
    faces = [sf.face(look.key, look.inks)[0] for look in a.LOOKS.values()]
    for i, one in enumerate(faces):
        cover = one[..., 3] > 30
        assert 0.1 < cover.mean() < 0.9
        assert all(np.mean(cover != (two[..., 3] > 30)) > 0.1 for two in faces[:i])


def test_there_are_puddles_and_enough_dry_ground():
    rgb, _normal, rough = sf.puddles((640, 440))
    deep = rgb[..., 3] > 120
    metal = rough[..., 2] > 128
    assert 0.08 < (deep & metal).mean() < 0.45


# ---------------------------------------------------------------------------- the net
def test_the_net_speaks_the_classic_grids_language():
    old = {n for n in dir(classic_grid.WarpGrid) if not n.startswith("_")}
    assert {"ring", "bump", "well", "update", "draw"} <= old and {"ring", "bump", "well", "update", "draw"} <= set(dir(nt.Net))


def test_a_net_left_alone_hangs_still_and_a_blow_runs_through_it_and_dies_away():
    net = nt.Net()
    net.update(1 / 60)
    assert np.array_equal(net.points, net.home) and not net.heat.any()
    net.ring(640, 390, 26.0)
    far = []
    for i in range(240):
        net.update(1 / 60)
        if i in (5, 15, 30):
            r = np.hypot(net.home[..., 0], net.home[..., 2])
            far.append(float((net.heat * r).sum() / net.heat.sum()))
        if i == 10:
            most = np.abs(net.off).max()
    assert far == sorted(far) and far[-1] > far[0] * 1.5                                      # the front runs outwards
    assert 0.05 < most < 1.0 and np.abs(net.off).max() < 0.01 and net.heat.max() < 0.02       # and in four seconds it is still again


def test_a_gravity_well_pulls_a_funnel_and_the_rim_holds():
    net = nt.Net()
    for _ in range(90):
        net.well(640, 390, -34.0, 210.0)
        net.update(1 / 60)
    p = net.points
    mid = p[net.rows // 2, net.cols // 2]
    assert -2.2 < mid[1] < -0.5 and abs(p[0]).max() < 20
    edge = np.concatenate([net.off[0], net.off[-1], net.off[:, 0], net.off[:, -1]])
    assert not edge.any()                                                                     # tied to the frame
    r = np.hypot(net.home[..., 0], net.home[..., 2])
    assert np.abs(net.off[r > 9]).max() < 0.1                                                 # and far away nothing moves
    dip = p[net.rows // 2, net.cols // 2:, 1]
    assert (np.diff(dip[:20]) >= -1e-3).all()                                                 # one smooth funnel
    ship = nt.Net()
    ship.well(640, 390, 14.0, 90.0)
    for _ in range(30):
        ship.well(640, 390, 14.0, 90.0)
        ship.update(1 / 60)
    assert -0.6 < ship.points[ship.rows // 2, ship.cols // 2, 1] < -0.01                      # the ship only makes a dent


@pytest.mark.parametrize("dt", [1 / 144, 1 / 60, 1 / 20, 0.4])
def test_no_amount_of_trouble_tears_the_net(dt):
    rng = random.Random(3)
    net = nt.Net()
    for i in range(120):
        if i < 90:
            for _ in range(6):
                net.ring(rng.uniform(0, 1280), rng.uniform(0, 720), 70, 1100, 110)
                net.well(rng.uniform(0, 1280), rng.uniform(0, 720), -34.0, 210.0)
        net.update(dt)
        assert np.isfinite(net.points).all() and np.abs(net.off).max() <= 2.2 and 0 <= net.heat.min() <= net.heat.max() <= 1
        assert len(net.rings) <= 24


def test_the_net_moves_alike_at_any_frame_rate():
    ends = []
    for fps in (30, 60, 120):
        net = nt.Net()
        net.ring(400, 300, 60.0)
        for _ in range(fps // 2):
            net.update(1 / fps)
        ends.append(net.points.copy())
    size = np.abs(ends[1] - nt.Net().home).max()
    assert size > 0.02
    assert np.abs(ends[0] - ends[1]).max() < 0.25 * size and np.abs(ends[1] - ends[2]).max() < 0.25 * size


# ---------------------------------------------------------------------------- drawn
SIZE = (960, 540)


@pytest.fixture(scope="module")
def stage():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.groundlight import GroundLight
    from arcadium.engine.renderer3d import Renderer3D
    from arcadium.engine.wires import WireNet

    try:
        win = Window(SIZE, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    ctx = win.ctx
    r = Renderer3D(ctx, SIZE, shadow_size=1024, cascades=2)
    r.reflection_plane = yd.FLOOR
    ground = r.ground = GroundLight(ctx, (-26, -18, 52, 32), (512, 320), floor=yd.FLOOR)
    net = nt.Net()
    wires = WireNet(ctx, net.rows, net.cols, every=nt.FINE, strong=5)
    frame, cast = Frame(ctx, SIZE), cs.Cast(ctx)
    yards = {}

    def shot(key, state, lit=(1, 1, 0, 0, 0), bloom=None, t=1.0):
        look = a.LOOKS[key]
        if key not in yards:
            yards[key] = (yd.Yard(ctx, look), a.environment(ctx, look, size=(128, 64), samples=16))
        yard, env = yards[key]
        frame.post.update(**{**a.POST, **look.post, **({} if bloom is None else {"bloom": bloom})})
        wires.cold, wires.hot = a.net_colours(look)
        wires.set(net.points, net.heat)
        cam = a.camera(SIZE[0] / SIZE[1])
        r.shadow_near, r.shadow_distance = math.dist(cam.position, cam.target) - 14, math.dist(cam.position, cam.target) + 16
        r.begin(cam, env, lights=yard.lamps(lit), fog=a.fog(look), time=t)
        ground.begin()
        yard.shine(ground, lit)
        yard.draw(r, lit)
        cast.pose(state, t)
        cast.draw(r, ground)
        r.draw_extra(wires)
        ground.render()
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        assert ctx.error == "GL_NO_ERROR"
        return np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(int)

    return SimpleNamespace(shot=shot, cam=a.camera(SIZE[0] / SIZE[1]), r=r, net=net)


def _near(img, cam, x, y, half=16):
    u, v = a.on_screen(cam, SIZE[0] / SIZE[1], x, y)
    i, j = round(u * SIZE[0]), round(v * SIZE[1])
    return img[max(j - half, 0):j + half, max(i - half, 0):i + half].reshape(-1, 3)


@pytest.mark.parametrize("key", list(a.LOOKS))
def test_every_enemy_stands_out_in_every_quarter(stage, key):
    """Each one is far brighter than the yard, the net and the painted sign round it, in the colour it always had."""
    spots = [(150.0 + 220 * i, y) for y in (200.0, 420.0, 610.0) for i in range(5)]
    foes = [_enemy("cwsnh"[(i + i // 5) % 5], x, y, b=14.0) for i, (x, y) in enumerate(spots)]
    bare = stage.shot(key, _state(alive=False), bloom=0.0)
    full = stage.shot(key, _state(alive=False, enemies=foes), bloom=0.0)
    for e in foes:
        before, after = _near(bare, stage.cam, e.x, e.y), _near(full, stage.cam, e.x, e.y)
        bright = np.sort(after.max(axis=1))[-20:].mean()
        assert bright > 175 and bright > np.percentile(before.max(axis=1), 97) + 60, (key, e.kind, e.x, e.y)
        lit = after[after.max(axis=1) > 150].mean(axis=0)
        want = {"c": 2, "w": 2, "s": 1, "n": 0, "h": 0}[e.kind]
        if e.kind in "csn":                                                                   # bulbs and eyes are white, the tubes are not
            assert np.argmax(lit) == want, (key, e.kind, lit)


@pytest.mark.parametrize("key", list(a.LOOKS))
@pytest.mark.parametrize("kind", list("cwsn"))
def test_a_reflection_never_passes_for_the_thing_itself(stage, kind, key):
    """In no puddle, in no yard, may a mirrored enemy be half as bright as a real one."""
    luma = np.array([0.2126, 0.7152, 0.0722])
    grid = [(x, y) for x in range(100, 1240, 190) for y in range(150, 640, 160)]
    foes = [_enemy(kind, x, y) for x, y in grid]
    extra = (stage.shot(key, _state(alive=False, enemies=foes), bloom=0.0) - stage.shot(key, _state(alive=False), bloom=0.0)) @ luma
    seen, real = np.zeros(SIZE[::-1], bool), []
    h = round(foes[0].r * 1.05) + 3
    for x, y in grid:
        u, v = a.on_screen(stage.cam, SIZE[0] / SIZE[1], x, y)
        i, j = round(u * SIZE[0]), round(v * SIZE[1])
        seen[j - h:j + h + 1, i - h:i + h + 1] = True
        real.append(np.sort(extra[j - h:j + h + 1, i - h:i + h + 1].ravel())[-25:].mean())
    assert min(real) > 120 and np.sort(extra[~seen])[-60:].mean() < 0.5 * min(real)


def test_the_sign_lights_up_letter_by_letter(stage):
    two, all_five = stage.shot("diner", _state(alive=False), (1, 1, 0, 0, 0)), stage.shot("diner", _state(alive=False), (1,) * 5)
    look = a.LOOKS["diner"]

    def letter(img, i):
        p = m3.transform_points(yd.lean((i - 2) * yd.STEP_X, yd.RISE, yd.SIGN_Z), yd.letter(look.word[i])[1].positions)
        q = m3.transform_points(stage.cam.projection(SIZE[0] / SIZE[1]) @ stage.cam.view(), p)
        x, y = ((q[:, 0] + 1) / 2 * SIZE[0]).astype(int), ((1 - q[:, 1]) / 2 * SIZE[1]).astype(int)
        return img[y, x].max(axis=1).mean()

    glow = [letter(two, i) for i in range(5)]
    assert min(glow[:2]) > 1.6 * max(glow[2:]) and min(letter(all_five, i) for i in range(5)) > 1.6 * max(glow[2:])


def test_the_net_shows_and_moves_and_the_floor_takes_the_ships_light(stage):
    calm = stage.shot("motel", _state(alive=False))
    for _ in range(12):
        stage.net.ring(640, 390, 60.0)
        stage.net.update(1 / 60)
    torn = stage.shot("motel", _state(alive=False))
    stage.net.__init__()
    assert np.abs(torn - calm).max(axis=2)[150:400, 250:700].mean() > 4
    lit = stage.shot("motel", _state(px=300.0, py=560.0))
    foot = _near(lit, stage.cam, 300.0, 610.0, 14).mean() - _near(calm, stage.cam, 300.0, 610.0, 14).mean()
    away = _near(lit, stage.cam, 1000.0, 300.0, 14).mean() - _near(calm, stage.cam, 1000.0, 300.0, 14).mean()
    assert foot > 6 and abs(away) < 1
