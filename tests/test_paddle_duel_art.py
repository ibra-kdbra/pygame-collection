"""Paddle Duel's art for the engine remake: a table exactly as big as the rules say, paddles that are as long as they hit, somebody
across from you who never lets go of the rod, and four rooms in which the ball is the brightest thing on the table."""

import math
import re

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.games.base import by_id
from arcadium.games.paddle_duel import art3d as a
from arcadium.games.paddle_duel import cast3d as cs
from arcadium.games.paddle_duel import game as g
from arcadium.games.paddle_duel import rooms3d as rm
from arcadium.games.paddle_duel import surfaces3d as sf
from arcadium.games.paddle_duel import table3d as tb

ASPECTS = (16 / 9, 16 / 10, 4 / 3, 5 / 4, 21 / 9, 32 / 9, 1.0, 9 / 16)
MODES = ("Vs CPU Easy", "Vs CPU", "Vs CPU Hard", "2 Players")
LUMA = np.array([0.2126, 0.7152, 0.0722])


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        assert np.isfinite(tint).all() and len(tint) == 4
        self.calls.append((mat.name, data, np.array([m3.identity() if m is None else m]), tint))

    def draw_instanced(self, data, mat, mats, tints=None, **_kw):
        assert np.isfinite(mats).all()
        self.calls.append((mat.name, data, np.asarray(mats), tints))

    def points(self, *names):
        """Every corner of what was drawn in these materials, where it is in the room."""
        out = [np.asarray(d.positions) @ m[:3, :3].T + m[:3, 3] for n, d, mats, _t in self.calls if not names or n in names for m in mats]
        return np.concatenate(out)


@pytest.fixture(scope="module")
def tables():
    return {k: tb.Table(None, look) for k, look in a.LOOKS.items()}


@pytest.fixture(scope="module")
def rooms():
    return {k: rm.Room(None, look, k) for k, look in a.LOOKS.items()}


@pytest.fixture(scope="module")
def crew():
    return {k: cs.Cast(None, look) for k, look in a.LOOKS.items()}


def _metres(px):
    return px / a.PX


# ---------------------------------------------------------------------------- as big as the rules say
def test_the_court_is_the_rules_court_and_a_real_tables_size():
    f = g.FIELD
    for px, py, x, z in ((f.left, f.top, -1, -1), (f.right, f.bottom, 1, 1)):
        assert np.allclose(a.on_table(px, py), (x * a.HALF[0], z * a.HALF[1]))
    assert np.allclose(a.back(*a.on_table(300.0, 517.0)), (300.0, 517.0))
    assert 2.7 <= 2 * a.HALF[0] <= 2.9                                                          # (as long as a table for table tennis)
    assert _metres(g.BALL_R) == pytest.approx(a.BALL)
    assert np.allclose((_metres(g.PADDLE_W), _metres(g.PADDLE_H), g.PADDLE_MIN), (tb.PADDLE[0], tb.PADDLE[1], tb.LEAST))
    assert g.WIN_SCORE == tb.SCORE == len(tb.LAMPS)


def test_the_slots_are_where_the_paddles_run():
    f = g.FIELD
    for side, px in ((-1, f.x + g.PADDLE_INSET), (1, f.right - g.PADDLE_INSET)):
        assert a.on_table(px, 0)[0] == pytest.approx(side * sf.SLOT)


@pytest.mark.parametrize("side", [0, 1])
def test_a_paddle_is_as_long_as_it_hits(tables, side):
    """However far it has shrunk: from tip to tip, to half a millimetre. What it hits with is where the rules put its face."""
    for k in np.linspace(0, 1, 9):
        long = _metres(g.PADDLE_H * (1 - (1 - g.PADDLE_MIN) * k))
        r = Recorder()
        tables["salon"].draw_paddle(r, side, 0.13, long)
        z = r.points("enamel 0", "enamel 1", "cream leather", "brass", "turned brass")[:, 2]
        assert np.allclose((z.min(), z.max()), (0.13 - long / 2, 0.13 + long / 2), atol=5e-4), k
        x = r.points("cream leather")[:, 0] * (1 if side == 0 else -1)
        assert x.max() == pytest.approx(-sf.SLOT + tb.PADDLE[0] / 2, abs=1e-3)


def test_the_ends_of_a_paddle_slide_into_its_collar(tables):
    """The collar never changes, and in the longest rally hardly anything looks out of it."""
    seen = []
    for long in (tb.PADDLE[1], tb.PADDLE[1] * tb.LEAST):
        r = Recorder()
        tables["salon"].draw_paddle(r, 0, 0.0, long)
        ends = np.abs(r.points("enamel 0")[:, 2]).max()
        seen.append(ends - tb.COLLAR)
    assert seen[0] > 0.07 and 0.006 < seen[1] < 0.014                                          # (a little of its colour is always left)
    assert tb.PADDLE[1] * tb.LEAST > tb.COLLAR * 2


def test_a_paddle_reaches_to_both_rails_and_its_knob_stays_over_the_edge(tables):
    """The rules stop it 4 pixels before the edge. Its rod goes out over the end of the table at any height."""
    for ph in (g.PADDLE_H, g.PADDLE_H * g.PADDLE_MIN):
        y = g.FIELD.y + ph / 2 + 4
        r = Recorder()
        tables["salon"].draw_paddle(r, 0, a.on_table(0, y)[1], _metres(ph))
        z = r.points("enamel 0", "brass", "turned brass")[:, 2].min()
        assert -a.HALF[1] < z < -a.HALF[1] + 0.012
    for side, s in ((0, -1), (1, 1)):
        knob = tables["salon"].knob_at(side, 0.2)
        assert knob[0] * s > a.HALF[0] + a.END + 0.066 and knob[1] > tb.LIP and knob[2] == 0.2


def test_the_ball_fits_the_court_and_shows_how_it_rolls(tables):
    r = Recorder()
    roll = tb.Roll()
    before = roll.turn.copy()
    tables["salon"].draw_ball(r, (0.3, a.BALL, 0.1), roll.turn, a.ball_light(0.5))
    p = r.points("glass") - (0.3, a.BALL, 0.1)
    assert np.linalg.norm(p, axis=1).max() == pytest.approx(a.BALL, rel=1e-3)
    assert r.points("glass")[:, 1].min() == pytest.approx(0.0, abs=1e-4)                        # (it lies on the table)
    # once round its own girth, and it looks the same as before; half of that, and it is upside down
    way = np.array((math.cos(0.7), math.sin(0.7)))
    for _ in range(50):
        roll.step(*(way * math.tau * a.BALL / 100))
    axis = np.array((way[1], 0.0, -way[0]))
    assert np.allclose(roll.turn, m3.rotate_axis(axis, math.pi)[:3, :3] @ before, atol=1e-6)
    for _ in range(50):
        roll.step(*(way * math.tau * a.BALL / 100))
    assert np.allclose(roll.turn, before, atol=1e-6)
    top = m3.rotate_axis(axis, 0.1)[:3, :3] @ (0, 1, 0)
    assert np.dot(top[[0, 2]], way) > 0                                                        # its top goes the way it rolls
    assert np.allclose(roll.step(0.0, 0.0), before, atol=1e-6)


def test_it_gets_hotter_the_faster_it_goes():
    """Amber as it is served, gold, white, and blue only in the longest rallies: each brighter than the one before."""
    speeds = np.linspace(g.BALL_START, g.BALL_HARD_MAX, 40)
    hot = [a.heat(v, g.BALL_START, g.BALL_MAX, g.BALL_HARD_MAX) for v in speeds]
    assert hot[0] == 0 and hot[-1] == 1.5 and np.all(np.diff(hot) > 0)
    assert a.heat(100.0, g.BALL_START, g.BALL_MAX, g.BALL_HARD_MAX) == 0
    light = np.array([a.ball_light(h) for h in hot])
    red_to_blue = light[:, 0] / light[:, 2]
    assert red_to_blue[0] > 10 and np.all(np.diff(red_to_blue) < 0) and red_to_blue[-1] < 0.8
    assert (a.ball_light(1.0)[0] / a.ball_light(1.0)[2]) > 1.0                                  # not blue yet at the usual top speed


# ---------------------------------------------------------------------------- shapes
def _sound(data):
    p, n, idx = np.asarray(data.positions), np.asarray(data.normals), np.asarray(data.indices)
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p)
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all()
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3
    q, tri = p[idx.reshape(-1, 3)], idx.reshape(-1, 3)
    turned = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * n[tri].mean(axis=1)).sum(axis=1)
    assert -turned[turned < 0].sum() < 0.01 * np.abs(turned).sum()                             # none is inside out


@pytest.mark.parametrize("key", a.PLACES)
def test_every_shape_is_sound(tables, rooms, crew, key):
    r = Recorder()
    _everything(r, tables, rooms, crew, key)
    seen = {id(d): d for _n, d, _m, _t in r.calls}
    assert len(seen) > 60
    for data in seen.values():
        _sound(data)


def _everything(r, tables, rooms, crew, key, pads=(0.1, -0.1), ball=(0.1, a.BALL, 0.0), scores=(3, 4)):
    table = tables[key]
    table.draw(r)
    rooms[key].draw(r)
    for side in (0, 1):
        table.draw_paddle(r, side, pads[side])
    table.draw_ball(r, ball, np.identity(3), a.ball_light(0.5))
    table.draw_score(r, scores)
    crew[key].draw(r, table, pads, ball, rooms[key].seat_of_the_cat, 1.0)


@pytest.mark.parametrize("key", a.PLACES)
def test_nothing_stands_in_the_table_or_hangs_over_the_court(tables, rooms, crew, key):
    """Furniture keeps clear of the table, and nothing but the paddles and the ball is over the court."""
    r = Recorder()
    rooms[key].draw(r)
    p = np.concatenate([r.points(n) for n in {c[0] for c in r.calls} if n != "roof bars"])
    inside = (np.abs(p[:, 0]) < a.HALF[0] + a.END + 0.05) & (np.abs(p[:, 2]) < a.HALF[1] + a.RIM)
    assert not (inside & (p[:, 1] > -0.18)).any()
    r = Recorder()
    crew[key].draw(r, tables[key], (0.0, 0.3), (0.0, a.BALL, 0.0), rooms[key].seat_of_the_cat, 0.4)
    p = r.points()
    assert not ((np.abs(p[:, 0]) < a.HALF[0]) & (np.abs(p[:, 2]) < a.HALF[1])).any()


def test_everything_is_the_same_every_time(tables, rooms):
    for key in a.PLACES:
        again = rm.Room(None, a.LOOKS[key], key)
        r, s = Recorder(), Recorder()
        rooms[key].draw(r)
        again.draw(s)
        assert len(r.calls) == len(s.calls)
        for one, two in zip(r.calls, s.calls, strict=True):
            assert one[0] == two[0] and np.array_equal(one[1].positions, two[1].positions) and np.array_equal(one[2], two[2])
    assert np.array_equal(sf.marble((20, 20, 30), (90, 90, 120), 64, 64, 3), sf.marble((20, 20, 30), (90, 90, 120), 64, 64, 3))


# ---------------------------------------------------------------------------- the rooms
def test_every_mode_has_a_room_of_its_own():
    assert tuple(by_id("paddle_duel").modes) == MODES
    assert sorted(a.room_of(m) for m in MODES) == sorted(a.PLACES) == sorted(a.LOOKS)
    assert a.room_of(None) == a.room_of("Vs CPU")
    who = [a.LOOKS[a.room_of(m)].who for m in MODES]
    assert who == ["bellboy", "croupier", "maestro", None] and set(cs.WHO) == set(who[:3])       # nobody sits there when two play


def test_four_tables_that_cannot_be_taken_for_each_other():
    tops = {k: sf.TOPS[k]()[0] for k in a.PLACES}
    mean = {k: np.asarray(t, float).reshape(-1, np.asarray(t).shape[-1])[:, :3].mean(axis=0) for k, t in tops.items()}
    for i, one in enumerate(a.PLACES):
        for two in a.PLACES[i + 1:]:
            assert np.linalg.norm(mean[one] - mean[two]) > 22, (one, two)


@pytest.mark.parametrize("key", a.PLACES)
def test_the_top_shows_where_the_rules_draw_the_line(key):
    """The middle line and the ring round the middle are inlaid where they belong, and either half is the other's mirror."""
    top = np.asarray(sf.TOPS[key]()[0], float)[..., :3] @ LUMA
    h, w = top.shape
    assert w / h == pytest.approx(a.HALF[0] / a.HALF[1], rel=0.01)
    line = top[int(h * 0.12):int(h * 0.30)]
    mid = line[:, w // 2 - 8:w // 2 + 8].max(axis=1).mean()
    assert mid > line[:, w // 2 + 22:w // 2 + 60].mean() + 25
    ring = [top[int(h / 2 - sf.RING * math.sin(t) * h / 2 / a.HALF[1]) - 5:, int(w / 2 + sf.RING * math.cos(t) * w / 2 / a.HALF[0])][:11].max() for t in np.linspace(0.3, 2.8, 9)]
    assert min(ring) > np.median(top) + 25


def test_a_nameplate_for_every_table():
    """The whole name fits on it, whatever it is, with room to either side."""
    for look in a.LOOKS.values():
        colour, surface = (np.asarray(p, float) for p in tb.nameplate(look.name, look.metal))
        assert colour.shape[1] / colour.shape[0] == pytest.approx(tb.NAME[0] / tb.NAME[1], rel=0.01)
        dark = colour[24:-24, :, :3] @ LUMA < 90
        letters = dark[22:26].any(axis=0)
        gap = np.nonzero(~dark[8:-8, 130:-130].any(axis=0))[0]
        assert letters.any() and len(gap) > 20
        assert surface[..., 2].max() > 250 and surface[..., 2].min() < 60                        # (metal, and what is cut into it)


# ---------------------------------------------------------------------------- the score
def test_the_tower_and_the_lamps_say_the_score(tables):
    for scores in ((0, 0), (3, 5), (7, 6)):
        r = Recorder()
        tables["salon"].draw_score(r, scores)
        assert {n for n, *_ in r.calls if n.startswith("score")} == {f"score 0 {scores[0]}", f"score 1 {scores[1]}"}
        for side in (0, 1):
            lit = [m[:, 0, 3] for n, _d, m, _t in r.calls if n == f"lit {side}"]
            off = [m[:, 0, 3] for n, _d, m, _t in r.calls if n == f"unlit {side}"]
            lit, off = (np.concatenate(v) if v else np.zeros(0) for v in (lit, off))
            assert len(lit) == scores[side] and len(off) == 7 - scores[side]
            assert np.all((np.concatenate([lit, off]) < 0) == (side == 0))                      # yours to the left, theirs to the right
            if len(lit) and len(off):
                assert np.abs(lit).max() < np.abs(off).min()                                    # they light up from the middle outwards


def test_the_arrows_point_to_who_has_to_meet_the_ball(tables):
    for side, s in ((0, -1), (1, 1)):
        r = Recorder()
        tables["salon"].draw_serve(r, side, 0.3)
        x = [m[0, 0, 3] * s for _n, _d, m, _t in r.calls]
        assert len(x) == 3 and min(x) > a.BALL and all(n == f"lit {side}" for n, *_ in r.calls)
        p = r.points()
        tip = p[np.argmax(p[:, 0] * s)]
        assert abs(tip[2]) < 1e-6 and np.abs(p[:, 1]).max() < 0.003


# ---------------------------------------------------------------------------- those who sit there
REACHES = [(z, ball) for z in np.linspace(-0.535, 0.535, 9) for ball in ((-1.2, a.BALL, -0.5), (0.0, a.BALL, 0.3), (1.2, a.BALL, z))]


@pytest.mark.parametrize("key", ["garden", "salon", "midnight"])
def test_his_hand_never_lets_go_of_the_rod(tables, crew, key):
    """Wherever the paddle goes, one hand is on its knob and the other on the edge of the table; and neither arm is torn off or stretched."""
    man, table = crew[key].gentleman, tables[key]
    for z, ball in REACHES:
        out = man.pose(table.knob_at(1, z), ball, 0.7)
        hands = [m[:3, 3] for part, _mat, m, _t in out if part is man.hand]
        knob = table.knob_at(1, z)
        far = [np.linalg.norm(h - knob) for h in hands]
        assert len(hands) == 2 and min(far) < 0.03, z
        other = hands[int(np.argmax(far))]
        assert abs(other[0] - (a.HALF[0] + a.END + 0.045)) < 0.03 and 0.0 < other[1] < 0.06
        for piece, length in ((man.upper, cs.UPPER), (man.lower, cs.LOWER)):
            for part, _mat, m, _t in out:
                if part is piece:
                    assert np.linalg.norm(m[:3, 1]) == pytest.approx(1.0, abs=0.06)
                    assert length > 0.2
        elbows = [m[:3, 3] for part, _mat, m, _t in out if part is man.elbow]
        assert min(e[1] for e in elbows) > -0.12


@pytest.mark.parametrize("key", ["garden", "salon", "midnight"])
def test_he_sits_clear_of_the_table_and_watches_the_ball(tables, crew, key):
    man, table = crew[key].gentleman, tables[key]
    for z, ball in REACHES:
        out = man.pose(table.knob_at(1, z), ball, 0.7)
        by = {id(part): m for part, _mat, m, _t in out}
        p = np.asarray(man.torso.positions) @ by[id(man.torso)][:3, :3].T + by[id(man.torso)][:3, 3]
        assert p[p[:, 1] > -0.17][:, 0].min() > a.HALF[0] + a.END + 0.066                       # (his chest keeps off the end of the table)
        head = by[id(man.skull)]
        looks, to = head[:3, :3] @ (-1, 0, 0), np.asarray(ball) - head[:3, 3]
        assert np.dot(looks, to / np.linalg.norm(to)) > 0.80, (z, ball)


def test_the_cat_lies_on_its_chair_and_follows_the_ball(rooms, crew):
    for key in a.PLACES:
        seat, cat = rooms[key].seat_of_the_cat, crew[key].cat
        ways = []
        for ball in ((-1.2, a.BALL, 0.3), (0.0, a.BALL, 0.0), (1.2, a.BALL, 0.3)):
            out = cat.pose(seat, ball, 0.0)
            head = next(m for part, _mat, m, _t in out if part is cat.head)
            way = head[:3, :3] @ (0, 0, 1)
            to = np.asarray(ball) - head[:3, 3]
            assert np.dot(way / np.linalg.norm(way), to / np.linalg.norm(to)) > 0.86, (key, ball)
            ways.append(math.atan2(way[0], way[2]))
            low = min((np.asarray(part.positions) @ m[:3, :3].T + m[:3, 3])[:, 1].min() for part, _mat, m, _t in out)
            assert low == pytest.approx(a.FLOOR + seat[1], abs=0.012)
        assert ways[0] < ways[1] < ways[2]


# ---------------------------------------------------------------------------- the camera
@pytest.mark.parametrize("aspect", ASPECTS)
@pytest.mark.parametrize("aside", [0.0, a.ASIDE])
def test_the_whole_table_is_in_the_picture(aspect, aside):
    """On any screen, both troughs too: and the court is as big as it can be."""
    cam = a.camera(aspect, aside=aside)
    x, z = a.HALF[0] + a.END, a.HALF[1] + 0.09
    corners = np.array([a.on_screen(cam, aspect, sx * x, tb.LIP, sz * z) for sx in (-1, 1) for sz in (-1, 1)])
    assert corners.min() > 0.0 and corners.max() < 1.0
    court = np.array([a.on_screen(cam, aspect, sx * a.HALF[0], 0, a.HALF[1]) for sx in (-1, 1)])
    across = court[1, 0] - court[0, 0]
    assert across * aspect > 1.15 or across > 0.74
    assert corners[:, 1].min() > 0.25                                                           # room above it for the score and the room


def test_who_sits_across_is_in_the_picture_on_a_wide_screen(tables, crew):
    for aspect in (16 / 9, 16 / 10, 21 / 9, 32 / 9):
        cam = a.camera(aspect)
        for key in ("garden", "salon", "midnight"):
            for z in (-0.5, 0.0, 0.5):
                man = crew[key].gentleman
                for part, _mat, m, _t in man.pose(tables[key].knob_at(1, z), (0, a.BALL, 0), 0.0):
                    if part in (man.skull, man.hand):
                        assert a.on_screen(cam, aspect, *m[:3, 3])[0] < 0.985, (aspect, key, z)


@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_pointer_finds_the_place_it_points_at(aspect):
    for shake in ((0.0, 0.0), (0.02, -0.013)):
        cam = a.camera(aspect, shake)
        for px, py in ((80, 120), (640, 390), (1200, 660), (124, 300), (1000, 520)):
            x, z = a.on_table(px, py)
            u, v = a.on_screen(cam, aspect, x, a.BALL, z)
            assert np.allclose(a.aim(cam, aspect, u, v), (px, py), atol=0.05)


def test_nothing_of_the_ball_is_hidden_by_the_near_rail():
    """The rail is lower than the ball and the camera looks down over it."""
    cam = a.camera()
    ball = np.array((0.0, a.BALL * 0.5, a.HALF[1] - a.BALL * 0.98))                              # low on it, right at the rail
    eye = np.asarray(cam.position, float)
    k = (a.HALF[1] - ball[2]) / (eye[2] - ball[2])
    assert ball[1] + (eye[1] - ball[1]) * k > tb.LIP


def test_the_rooms_go_on_past_the_edges_of_the_widest_screen(rooms):
    """Every corner of a 32:9 picture falls on something."""
    aspect = 32 / 9
    cam = a.camera(aspect)
    for key in a.PLACES:
        r = Recorder()
        rooms[key].draw(r)
        p = r.points()
        for u in (0.0, 1.0):
            px, py = a.aim(cam, aspect, u, 0.6, a.FLOOR)
            x, z = a.on_table(px, py)
            assert p[:, 0].min() < x < p[:, 0].max() and p[:, 2].min() < z, (key, u)


# ---------------------------------------------------------------------------- drawn
SIZE = (960, 540)
SPOTS = [(-1.15, -0.55), (-0.62, 0.10), (-0.95, 0.60), (0.02, -0.60), (0.0, 0.0), (0.18, 0.55), (0.75, -0.20), (1.15, 0.58)]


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
    r = Renderer3D(ctx, SIZE, shadow_size=1024, cascades=1)
    r.ssao_radius, r.ssao_strength = 0.14, 1.1
    frame, kept, shots = Frame(ctx, SIZE), {}, {}

    def shot(key, balls=(), pads=(0.1, -0.1), long=tb.PADDLE[1], hot=0.0, room=True):
        name = (key, tuple(balls), pads, long, hot, room)
        if name in shots:
            return shots[name]
        look = a.LOOKS[key]
        if key not in kept:
            kept[key] = a.environment(ctx, key), tb.Table(ctx, look), rm.Room(ctx, look, key), cs.Cast(ctx, look)
        env, table, place, cast = kept[key]
        cam = a.camera(SIZE[0] / SIZE[1])
        far = math.dist(cam.position, cam.target)
        r.shadow_near, r.shadow_distance = far - 3.2, far + 3.4
        r.reflection_plane, r.floor_plane, r.dust, r.beams = 0.0, a.FLOOR, look.haze, look.beams
        frame.post.update(**{**a.POST, **look.post})
        r.begin(cam, env, time=1.0)
        table.draw(r)
        place.draw(r)
        r.lights = [*place.lights, *cast.lights]
        if pads is not None:
            for side in (0, 1):
                table.draw_paddle(r, side, pads[side], long)
            cast.draw(r, table, pads, (0.0, a.BALL, 0.0), place.seat_of_the_cat, 1.0)
        for x, z in balls:
            light = a.ball_light(hot)
            table.draw_ball(r, (x, a.BALL, z), np.identity(3), light)
            r.lights += table.ball_lamps((x, a.BALL, z), light)
        table.draw_score(r, (3, 4))
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        assert ctx.error == "GL_NO_ERROR"
        shots[name] = np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(float)
        return shots[name]

    return shot


def _at(x, y, z):
    u, v = a.on_screen(a.camera(SIZE[0] / SIZE[1]), SIZE[0] / SIZE[1], x, y, z)
    return round(u * SIZE[0]), round(v * SIZE[1])


def _patch(img, x, y, z, half):
    i, j = _at(x, y, z)
    return img[max(j - half, 0):j + half + 1, max(i - half, 0):i + half + 1]


@pytest.mark.parametrize("key", a.PLACES)
def test_the_ball_is_the_brightest_thing_on_the_table(stage, key):
    """At its slowest, when it burns lowest: over the wood, over inlays and flowers and in the sun, it is what you see first."""
    bare, full = stage(key) @ LUMA, stage(key, SPOTS) @ LUMA
    for x, z in SPOTS:
        ball = np.sort(_patch(full, x, a.BALL, z, 3).ravel())[-20:].mean()
        court = np.percentile(_patch(bare, x, 0.0, z, 26), 97)
        assert ball > 175 and ball > court + 60, (key, x, z, ball, court)


@pytest.mark.parametrize("key", a.PLACES)
def test_the_ball_lights_the_table_round_it(stage, key):
    """That is what makes it a lamp: the lacquer near it is lighter than it was, and further away it is not."""
    dark, lit = stage(key, pads=None) @ LUMA, stage(key, [(-0.62, 0.10)], pads=None) @ LUMA
    near = [(_patch(lit, x, 0, z, 4) - _patch(dark, x, 0, z, 4)).mean() for x, z in ((-0.50, 0.10), (-0.74, 0.12), (-0.62, 0.0))]
    away = (_patch(lit, 1.0, 0, -0.3, 10) - _patch(dark, 1.0, 0, -0.3, 10)).mean()
    assert min(near) > 6 and min(near) > 4 * abs(away), (key, near, away)


@pytest.mark.parametrize("key", a.PLACES)
@pytest.mark.parametrize("long", [tb.PADDLE[1], tb.PADDLE[1] * tb.LEAST])
def test_either_paddle_stands_out_and_neither_can_be_taken_for_the_other(stage, key, long):
    """Teal and coral in every light, long and short."""
    bare = stage(key, pads=None)
    img = stage(key, pads=(0.1, -0.1), long=long)
    least = 40 if long == tb.PADDLE[1] else 8                                                  # (pixels of its own colour, at 960 x 540)
    for side, z in ((0, 0.1), (1, -0.1)):
        x = (-1 if side == 0 else 1) * sf.SLOT
        before, after = _patch(bare, x, 0.03, z, 24), _patch(img, x, 0.03, z, 24)
        differs = np.linalg.norm(after - before, axis=2)
        assert np.sort(differs.ravel())[-60:].mean() > 90, (key, side)
        red, green, blue = np.moveaxis(np.where((differs > 30)[..., None], after, 0.0), -1, 0)
        teal, coral = ((green > red + 30) & (blue > red + 30)).sum(), ((red > green + 80) & (blue > green)).sum()
        assert (teal, coral)[side] >= least and (coral, teal)[side] < (teal, coral)[side] / 6, (key, side, teal, coral)


@pytest.mark.parametrize("key", a.PLACES)
def test_no_room_is_too_dark_or_burnt_out(stage, key):
    img = stage(key)
    assert 18 < (img @ LUMA).mean() < 150 and np.percentile(img @ LUMA, 99) > 120
    assert (img.min(axis=2) > 252).mean() < 0.012 and (img.max(axis=2) < 10).mean() < 0.12      # (black that even a good monitor shows as nothing)


def test_the_files_say_nothing_of_other_games():
    """No game borrows another game's code."""
    import inspect

    for module in (a, cs, rm, sf, tb):
        assert not re.search(r"^from \.\.(?!\.)", inspect.getsource(module), re.M)
        assert isinstance(mesh.box(), mesh.MeshData)
