"""Paddle Duel's sixth phase: what everything is made of and how it catches the light, and what a hit, a near miss and the last ball
of a match feel like. None of it changes how a match goes."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.engine.renderer3d import MAX_PULSES
from arcadium.games.paddle_duel import art3d, cast3d, effects3d, motion3d, rooms3d, surfaces3d, table3d, view3d
from arcadium.games.paddle_duel import furniture3d as fu
from arcadium.games.paddle_duel import game as pd

from .test_paddle_duel_3d import EASY, FIELD, HARD, TWO, USUAL, _hands, _open, _picture, _same_dice, _state, engine  # noqa: F401 - the engine window, once for these tests too
from .test_paddle_duel_feel import _Ears, _match, _pass

STEP = 1 / 60


def _tris(data):
    return np.asarray(data.positions, float)[np.asarray(data.indices).reshape(-1, 3)]


# ---------------------------------------------------------------------------- the lacquer
@pytest.fixture(scope="module")
def tops():
    return {k: [np.asarray(p, float) for p in paint()] for k, paint in surfaces3d.TOPS.items()}


@pytest.mark.parametrize("key", art3d.PLACES)
def test_a_top_is_three_pictures_of_the_same_thing(tops, key):
    """Its colour, what it is made of, and how it stands up: enough metal for light to run through, and more that is not."""
    colour, made, up = tops[key]
    assert colour.shape[:2] == made.shape[:2] == up.shape[:2]
    metal, rough = made[..., 2] / 255, made[..., 1] / 255
    assert 0.02 < (metal > 0.5).mean() < 0.70, key
    assert 0.2 < rough.mean() < 0.7 and rough.min() > 0.05
    n = up[..., :3] / 127.5 - 1
    assert np.abs(np.linalg.norm(n, axis=2) - 1).max() < 0.05 and n[..., 2].min() > 0.2, "nothing stands on end"
    assert (n[..., 2] < 0.999).mean() > 0.01, "but it isn't flat either"


@pytest.mark.parametrize("key", art3d.PLACES)
def test_either_half_of_the_court_has_as_much_metal_as_the_other(tops, key):
    """The light of a hit runs as brightly for one player as for the other."""
    metal = tops[key][1][..., 2] / 255
    half = metal.shape[1] // 2
    left, right = metal[:, :half].mean(), metal[:, -half:].mean()
    assert abs(left - right) < 0.12 * max(left, right), (key, left, right)


def test_what_is_painted_once_is_painted_the_same_way_again():
    for paint in (lambda: surfaces3d.cloth(128), lambda: surfaces3d.weave(64), lambda: surfaces3d.hide((40, 88, 62), 3), lambda: surfaces3d.carpet((9, 9, 9), (99, 9, 9), (200, 180, 90), 1, 128)[0]):
        a, b = np.asarray(paint(), float), np.asarray(paint(), float)
        assert np.array_equal(a, b) and np.isfinite(a).all()


def test_cloth_repeats_without_a_seam():
    c = surfaces3d.cloth(256)
    inner = np.abs(np.diff(c, axis=1)).mean()
    assert np.abs(c[:, 0] - c[:, -1]).mean() < 2.5 * inner and np.abs(c[0] - c[-1]).mean() < 2.5 * inner


def test_a_carpet_repeats_and_its_pile_fits_its_pattern():
    colour, pile = surfaces3d.carpet((20, 20, 20), (200, 40, 40), (240, 220, 120), 2, px=256, across=4)
    assert colour.shape == (256, 256, 3) and pile.shape == (256, 256) and 0 <= pile.min() < 0.3 < 0.9 < pile.max() <= 1
    fan = colour.mean(axis=2)
    fans = np.stack([fan[y:y + 64, x:x + 64] for y in range(0, 256, 64) for x in range(0, 256, 64)])
    assert min(np.corrcoef(fans[0].ravel(), f.ravel())[0, 1] for f in fans[1:]) > 0.8, "every fan is like the next"
    assert not np.allclose(fans[0], fans[1]), "but for the wool"


def test_little_is_laid_as_if_everything_were(monkeypatch):
    """Thin lines and flakes are only worked out where they are. The picture must not know."""
    def paint():
        sheet = surfaces3d._Sheet((20, 40, 90), 0.4)
        s = sheet.part(-0.3, 0.3, -0.2, 0.2)
        s.line(s.z - 0.05 * np.sin(s.x * 9), 0.004, (240, 220, 120), 1.0, 0.3, where=0.8)
        s.line(np.hypot(s.x, s.z) - 0.1, 0.003, (200, 200, 220), 0.7, 0.2, where=s.fill(s.x))
        s.lay(s.fill(np.hypot(s.x - 0.2, s.z) - 0.03), np.ones((*s.metal.shape, 3), np.float32) * np.abs(s.x)[..., None], 0.5)
        s.flakes(0.05, ((250, 240, 200), (150, 160, 200)), 3)
        return s.rgb.copy(), s.metal.copy(), s.rough.copy(), s.up.copy()

    quick = paint()
    monkeypatch.setattr(surfaces3d, "_only", lambda _mask: None)
    for a, b in zip(quick, paint(), strict=True):
        assert np.abs(a - b).max() < 1e-6 and np.ptp(a) > 0


def test_every_tile_is_cut_from_its_own_place_in_the_stone():
    colour, rough = surfaces3d.chequers(((230, 230, 220), (150, 150, 140)), ((20, 60, 50), (120, 150, 130)), 3, px=128, tiles=4)
    assert colour.shape == (128, 128, 3) and rough.shape == (128, 128) and np.isfinite(colour).all()
    tile = lambda i, j: colour[j * 32 + 4:j * 32 + 28, i * 32 + 4:i * 32 + 28]  # noqa: E731
    assert min(tile(i, j).mean() for i in range(4) for j in range(4) if (i + j) % 2 == 0) > 2 * max(tile(i, j).mean() for i in range(4) for j in range(4) if (i + j) % 2)
    assert np.abs(tile(0, 0) - tile(2, 0)).max() > 0.02, "no two of them alike"


# ---------------------------------------------------------------------------- wood and upholstery
@pytest.mark.parametrize("along", ["x", "z"])
def test_the_veneer_of_a_rail_is_as_long_as_the_rail(along):
    """A metre of the picture is a metre of the wood, on every side of it, and it faces outwards."""
    profile = [(0.0, 0.0), (0.05, 0.0), (0.05, 0.03), (0.03, 0.05), (0.0, 0.05)]
    bar = table3d.moulding(profile, -0.4, 1.1, along)
    p, uv, n, idx = (np.asarray(v, float) for v in (bar.positions, bar.uvs, bar.normals, bar.indices))
    i = 0 if along == "x" else 2
    assert (p[:, i].min(), p[:, i].max()) == (pytest.approx(-0.4), pytest.approx(1.1))
    t = idx.reshape(-1, 3).astype(int)
    side = np.abs(n[t[:, 0], i]) < 0.5
    a, b, c = (t[side][:, k] for k in range(3))
    for q, r in ((a, b), (b, c), (c, a)):
        assert np.allclose(np.linalg.norm(p[q] - p[r], axis=1), np.linalg.norm(uv[q] - uv[r], axis=1), atol=1e-5)
    middle = p.mean(axis=0)
    tri = p[t[side]]
    face = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
    away = tri.mean(axis=1) - middle
    away[:, i] = 0
    assert ((face * away).sum(axis=1) > 0).all() and ((n[a] * away).sum(axis=1) > 0).all()


def test_a_button_holds_a_cushion_down():
    pad = fu.cushion(0.5, 0.2, 0.5, [(0.0, 0.0)], face="y", deep=0.04, puff=0.02)
    bare = fu.cushion(0.5, 0.2, 0.5, face="y", puff=0.02)
    p, q = np.asarray(pad.positions, float), np.asarray(bare.positions, float)
    near = np.hypot(q[:, 0], q[:, 2]) < 0.02
    top = near & (q[:, 1] > 0)
    assert top.any() and (q[top, 1] - p[top, 1]).min() > 0.025, "it sits in a hollow"
    far = (np.hypot(q[:, 0], q[:, 2]) > 0.15)
    assert np.abs(q[far] - p[far]).max() < 0.006, "which doesn't reach far"
    assert np.allclose(p[q[:, 1] < 0], q[q[:, 1] < 0], atol=0.006), "nor through to the other side"


def test_a_cushion_faces_outwards_everywhere():
    for kw in ({}, {"puff": 0.02}, {"buttons": fu.buttons_on(0.5, 0.3, 5, 3), "deep": 0.02}, {"creases": 0.007, "face": "y"}):
        c = fu.cushion(0.6, 0.3, 0.2 if kw.get("face") != "y" else 0.6, **kw)
        tri = _tris(c)
        face = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        n = np.asarray(c.normals, float)
        lit = n[np.asarray(c.indices).reshape(-1, 3)].mean(axis=1)
        assert (face * tri.mean(axis=1)).sum() / 6 > 0.7 * 0.6 * 0.3 * 0.2, "as much in it as there should be"
        assert np.allclose(np.linalg.norm(n, axis=1), 1, atol=1e-4) and ((face * lit).sum(axis=1) > -1e-9).all(), ("and lit from where it is seen", kw)


def test_a_club_chair_stands_on_its_feet_and_no_two_have_been_sat_in_alike():
    one, two = fu.club_chair(0), fu.club_chair(7)
    assert set(one) == {"cloth", "cord", "brass"}
    p = np.concatenate([np.asarray(d.positions, float) for d in one.values()])
    assert p[:, 1].min() == pytest.approx(0.0, abs=2e-3) and 0.6 < p[:, 1].max() < 0.8
    assert 0.8 < np.ptp(p[:, 0]) < 0.95 and abs(p[:, 0].min() + p[:, 0].max()) < 0.01 and np.ptp(p[:, 2]) < 1.0
    a, b = (np.asarray(c["cloth"].positions, float) for c in (one, two))
    assert a.shape == b.shape and 0.0005 < np.abs(a - b).max() < 0.03


def test_a_seat_pad_lies_on_the_seat():
    pad, cord = fu.seat_pad()
    p = np.asarray(pad.positions, float)
    assert abs(p[:, 1].min()) < 0.004 and 0.08 < p[:, 1].max() < 0.14
    c = np.asarray(cord.positions, float)
    assert np.ptp(c[:, 0]) == pytest.approx(np.ptp(p[:, 0]), abs=0.03)


@pytest.mark.parametrize("key", art3d.PLACES)
def test_everything_in_a_room_that_is_new_is_whole(key):
    """No material asks for a mirror there isn't, and what has fur has a colour for it."""
    from arcadium.engine.material import Material

    room, cast = rooms3d.Room(None, art3d.LOOKS[key], key), cast3d.Cast(None, art3d.LOOKS[key])
    looks = [m for _d, m, _p in room.still] + [m for _d, m, *_r in room.many] + [m for m in vars(cast.cat).values() if isinstance(m, Material)]
    assert looks and all(isinstance(m, Material) for m in looks)
    for m in looks:
        assert m.mirror in (0, 1) and 0 <= m.coat <= 1 and m.fur < 0.1 and 1 <= m.layers <= 24, m.name
    assert any(m.fur > 0 for m in looks), "the cat at least"


def test_the_ceiling_is_there_for_the_varnish_and_never_in_your_way(monkeypatch):
    """You look down through it: whatever is up there turns its back to you, and backs aren't drawn, or it hangs outside the picture."""
    up = []
    monkeypatch.setattr(rooms3d.Room, "ceiling", lambda _self, _picture, lamps, *_a, **_k: up.extend(shape for shape, _tone, _power in lamps))
    for key in art3d.PLACES:
        rooms3d.Room(None, art3d.LOOKS[key], key)
    high = art3d.FLOOR + rooms3d.CEILING
    cams = [(art3d.camera(aspect), aspect) for aspect in (16 / 9, 4 / 3, 21 / 9)]
    assert up and min(cam.position[1] for cam, _a in cams) > high + 0.3
    for shape in up:
        tri = _tris(shape) + (0.0, high, 0.0)
        face = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        for cam, aspect in cams:
            away = (face * (np.array(cam.position, float) - tri.mean(axis=1))).sum(axis=1) <= 1e-9
            q = np.concatenate([tri.reshape(-1, 3), np.ones((tri.size // 3, 1))], axis=1) @ (cam.projection(aspect) @ cam.view()).T
            seen = (q[:, 3] > cam.near) & (np.abs(q[:, 0]) < 1.05 * q[:, 3]) & (np.abs(q[:, 1]) < 1.05 * q[:, 3])
            assert (away | ~seen.reshape(-1, 3).any(axis=1)).all()


# ---------------------------------------------------------------------------- light that runs through the inlays
def test_light_runs_out_from_where_it_began_and_dies_away():
    run = effects3d.Run(0.3, -0.2, (255, 0, 0), 4.0, 0.06, 0.8)
    far, glow = [], []
    for k in range(48):
        run.age = k / 48 * run.life
        at, how_far, wide, light = run.now
        assert at == (0.3, -0.2) and wide > 0 and light[1] == light[2] == 0
        far.append(how_far)
        glow.append(light[0])
    assert far[0] == 0 and (np.diff(far) > 0).all() and (np.diff(np.diff(far)) < 1e-9).all(), "slower and slower"
    assert (np.diff(glow) < 0).all() and glow[0] == pytest.approx(4.0) and glow[-1] < 0.05
    assert max(far) < effects3d.GOING * run.life


def _hit(fx, hard, tense=0.0):
    fx.hit(132.0, 390.0, 0, hard, tense=tense)
    return fx.runs[-1]


def test_the_harder_a_hit_and_the_longer_the_rally_the_further_it_runs():
    fx = effects3d.Effects()
    soft, firm, late = _hit(fx, 0.3), _hit(fx, 1.0), _hit(fx, 1.0, 1.0)
    assert soft.power < firm.power < late.power and soft.life < firm.life < late.life
    fx.wall(500.0, float(FIELD.y))
    assert fx.runs[-1].power < soft.power, "a rail is only rubber"
    fx.goal(1225.0, 300.0, 800.0, 100.0, 0)
    assert max(r.power for r in fx.runs) > late.power
    assert max(r.life for r in fx.runs) * effects3d.GOING / 1.6 > 1.5, "a point is seen on half the table and more"


def test_only_the_strongest_runs_are_drawn_and_all_of_them_end():
    fx = effects3d.Effects()
    for _ in range(4):
        for k in range(12):
            _hit(fx, k / 11)
        assert len(fx.pulses()) == MAX_PULSES and len(fx.runs) <= 8
    fx.won(0)
    assert any(r.age < 0 for r in fx.runs), "some wait their turn"
    assert all(far >= 0 for _at, far, _w, _l in fx.pulses())
    for _ in range(300):
        fx.update(STEP)
    assert not fx.runs and not fx.pulses()


def test_the_table_counts_to_the_serve():
    fx = effects3d.Effects()
    power = []
    for n in (3, 2, 1):
        fx.count(n)
        power.append(fx.runs[-1].power)
    assert power == sorted(set(power))


def test_nobody_has_begun_and_the_table_breathes(engine):  # noqa: F811
    for calm in (False, True):
        g = _open(engine, USUAL, calm=calm)
        runs = 0
        for _ in range(round(effects3d.BREATH * 2.2 / STEP)):
            before = len(g.view.sight.fx.runs)
            g.view.sight.step(g, STEP, calm)
            runs += len(g.view.sight.fx.runs) > before
        assert runs == (0 if calm else 2)
        engine.back_to_hub()


def test_a_run_of_light_is_seen_in_the_picture_and_only_near_its_ring(engine):  # noqa: F811
    g = _open(engine, HARD, scores=(3, 3), rally=4, ball=(640, 600, 10, 0), draw=True)
    v = g.view
    v.shoot(engine.engine.gfx)
    before = _picture(engine)
    v.sight.fx.runs = [effects3d.Run(-0.9, 0.0, art3d.GLOW[0], 9.0, 0.09, 1.0)]
    v.sight.fx.runs[0].age = 0.10
    v.shoot(engine.engine.gfx)
    more = (_picture(engine) - before).mean(axis=2)
    left, right = more[:, : more.shape[1] // 2], more[:, more.shape[1] * 2 // 3:]
    assert (left > 25).sum() > 60 and (np.abs(right) > 25).sum() < 10
    v.sight.still = True
    v.shoot(engine.engine.gfx)
    assert not v.kit.r.pulses, "and with reduced motion nothing runs"
    assert engine.engine.ctx.error == "GL_NO_ERROR"
    engine.back_to_hub()


# ---------------------------------------------------------------------------- the last ball
def _until(g, done, step=None):
    """On, frame by frame, until ``done()``. It never takes ten seconds."""
    for _ in range(600):
        if done():
            return
        yield step() if step else g.update(STEP)
    raise AssertionError("it never came to that")


def _last_ball(app, mode, winner, monkeypatch=None, scores=(6, 6), speed=900.0):
    s = 1 if winner == 0 else -1
    return _match(app, mode, scores=scores, ball=(640 + 440 * s, 600, speed * s, 60), pads=(200, 200))


@pytest.mark.parametrize(("mode", "winner"), [(EASY, 0), (USUAL, 1), (HARD, 0), (TWO, 1)])
def test_time_goes_by_slowly_for_the_ball_that_decides_the_match(app, mode, winner):
    g = _last_ball(app, mode, winner)
    slow = 0
    for _ in range(600):
        behind = g.passed
        g.update(STEP)
        assert (g.pace < 1.0) <= (behind or g.passed), "never before it is lost"
        slow += g.pace == pd.SLOW and g.state == "play"
        if g.over:
            break
    assert g.over and g.winner == winner and 12 <= slow <= 40, slow
    _pass(g, pd.CATCH_UP + 0.3)
    assert g.pace == 1.0, "and then it goes by as usual again"


@pytest.mark.parametrize("scores", [(0, 0), (5, 6), (3, 5)])
def test_any_other_ball_rolls_on_as_fast_as_ever(app, scores):
    """Whoever gets the point here is not at match point (the one on the left makes it)."""
    g = _last_ball(app, TWO, 0, scores=scores)
    for _ in _until(g, lambda: g.state != "play"):
        assert g.pace == 1.0
    assert g.passed and g.state == "goal"


def test_with_reduced_motion_time_goes_by_as_usual(app):
    g = _last_ball(app, USUAL, 0)
    app.settings["reduced_motion"] = True
    for _ in _until(g, lambda: g.over):
        assert g.pace == 1.0


def test_switching_to_reduced_motion_ends_slow_motion_at_once(app):
    g = _last_ball(app, USUAL, 0)
    for _ in _until(g, lambda: g.passed):
        pass
    assert g.pace == pd.SLOW and g.state == "play"
    app.settings["reduced_motion"] = True
    for _ in _until(g, lambda: g.over):
        assert g.pace == 1.0


@pytest.mark.parametrize("speed", [420.0, 900.0, 1490.0])
def test_the_match_ends_the_same_way_however_long_it_takes(app, monkeypatch, speed):
    ends = []
    for slow in (pd.SLOW, 1.0):
        monkeypatch.setattr(pd, "SLOW", slow)
        g = _last_ball(app, TWO, 0, speed=speed)
        for _ in _until(g, lambda g=g: g.over):
            pass
        ends.append((*g.scores, g.winner, g.points[-1].side, g.points[-1].hits, g.points[-1].speed, g.ball.y, g.points[-1].off))
    assert ends[0] == pytest.approx(ends[1], abs=2.0)


def test_nobody_reaches_a_ball_that_is_behind_a_paddle(app):
    """Whole matches: from the moment it is said to be lost, it is never hit again before the next serve."""
    for mode in (EASY, HARD, TWO):
        g = _match(app, mode)
        _same_dice(g, 5)
        if g.cpu:
            del g.cpu.update                         # (he plays as he can)
        g._keyboard_axes = _hands(g)
        lost = 0
        for _ in range(60 * 60):
            passed, rally = g.passed and g.state == "play", g.rally
            g.update(STEP)
            if passed and g.state == "play":
                assert g.rally == rally
            lost += passed and g.state != "play"
            if g.over:
                break
        assert lost >= 2, mode


# ---------------------------------------------------------------------------- by a hair, and with all one's might
@pytest.mark.parametrize(("off", "near"), [(6.0, 1), (24.0, 1), (45.0, 0), (150.0, 0)])
def test_a_near_miss_takes_your_breath(app, monkeypatch, off, near):
    g = _match(app, TWO, ball=(300, 390, -900, 0))
    g.paddle_y[0] = 390.0 - g.ph / 2 - pd.BALL_R * 0.8 - off
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.4)
    heard = ears.named("pd_near")
    assert g.state != "play" and len(heard) == near
    assert not near or heard[0][3] < -0.4, "on the side where it was"
    assert not ears.named("pd_slow")


def test_a_ball_that_is_hit_was_never_near(app, monkeypatch):
    g = _match(app, TWO, ball=(640, 390, 900, 0))
    ears = _Ears(g, monkeypatch)
    _pass(g, 4.0)
    assert g.rally >= 3 and not ears.named("pd_near") and not g.passed


@pytest.mark.parametrize(("speed", "heard"), [(470.0, 0), (1100.0, 1)])
def test_a_hard_hit_is_felt_in_the_table(app, monkeypatch, speed, heard):
    g = _match(app, TWO, ball=(260, 390, -speed, 0))
    ears = _Ears(g, monkeypatch)
    _pass(g, 0.5)
    assert g.rally == 1 and len(ears.named("pd_thud")) == heard


def test_a_paddle_leans_into_its_way_by_a_hair(engine):  # noqa: F811
    pad = motion3d.Recoil()
    for _ in range(60):
        pad.update(STEP, 1.0)
    assert pad.pose[0] == 0.0 and pad.pose[1] == pytest.approx(motion3d.LEANT, rel=0.02)
    assert motion3d.LEANT * art3d.PX * pd.PADDLE_H / art3d.PX / 2 < 2.0, "less than two of the rules' pixels at its ends"
    for _ in range(60):
        pad.update(STEP)
    assert abs(pad.pose[1]) < 1e-4
    g = _open(engine, TWO, ball=(640, 390, 300, 0))
    g.paddle_vy = [600.0, 600.0]
    for _ in range(12):
        g.view.sight.step(g, STEP)
    a, b = (p.pose[1] for p in g.view.sight.motion.pads)
    assert a > 0.01 and a == pytest.approx(-b), "either as the other's mirror image"
    engine.back_to_hub()


# ---------------------------------------------------------------------------- the room holds its breath
def _long(rally, state="play", **kw):
    return SimpleNamespace(rally=rally, state=state, pace=1.0, **kw)


def test_a_long_rally_takes_the_light_from_the_room_and_gives_it_back():
    s = view3d.Sight()
    for _ in range(300):
        s._light(_long(view3d.TENSE_FROM), STEP)
    assert s.lamps == 1.0, "not in one of the usual length"
    seen = []
    for rally in range(view3d.TENSE_FROM, view3d.TENSE_FROM + view3d.TENSE_FOR + 8):
        for _ in range(40):
            s._light(_long(rally), STEP)
        seen.append(s.lamps)
    assert (np.diff(seen) <= 1e-9).all() and seen[-1] == pytest.approx(1 - view3d.DIM), "darker with every hit, down to so much"
    for _ in range(60):
        s._light(_long(30, "goal"), STEP)
    assert s.lamps == 1.0, "and at once bright again"


def test_the_lamps_come_up_for_whoever_has_won():
    s = view3d.Sight()
    s.event("won", winner=0)
    seen = []
    for _ in range(300):
        s._light(_long(3, "done"), STEP)
        seen.append(s.lamps)
    assert 1.3 < max(seen) < 1.6 and seen[-1] == pytest.approx(1.0, abs=1e-6)


def test_dimming_leaves_the_lamps_themselves_alone(engine):  # noqa: F811
    g = _open(engine, USUAL)
    room = g.view.kit.room("salon")
    was = [lamp.intensity for lamp in room.lights]
    dim = view3d._dimmed(room.lights, 0.5)
    assert [lamp.intensity for lamp in dim] == pytest.approx([v / 2 for v in was]) and [lamp.intensity for lamp in room.lights] == was
    engine.back_to_hub()


def test_a_lost_ball_bends_the_picture_for_a_moment_and_not_with_reduced_motion(engine):  # noqa: F811
    for calm in (False, True):
        g = _open(engine, USUAL, scores=(2, 2), ball=(1180, 600, 900, 0), pads=(200, 200), calm=calm)
        v = g.view
        v.ground = True
        frame = SimpleNamespace(post={}, begin=lambda: None, end=lambda _t: None)
        seen = []
        v.kit.r, real = SimpleNamespace(render=lambda _f: None), v.kit.r
        compose, view3d.compose = view3d.compose, lambda *_a: None
        try:
            for _ in range(60):
                engine.step(1)
                v._render(frame, v.camera(), None)
                seen.append([(w.radius, w.force) for w in frame.post.get("waves", ())])
        finally:
            view3d.compose, v.kit.r = compose, real
        rings = [w[0] for w in seen if w]
        assert g.state in ("goal", "serve") and bool(rings) != calm
        if rings:
            radius, force = np.array(rings).T
            assert (np.diff(radius) >= 0).all() and (np.diff(force) <= 0).all() and force.max() < 0.02 and not seen[-1]
        engine.back_to_hub()


def test_the_last_ball_in_the_engine_window(engine):  # noqa: F811
    """Everything that flies goes as slowly as the ball does, the room goes dark for it, and the match counts as ever."""
    g = _open(engine, HARD, scores=(6, 2), ball=(1100, 600, 900, 0), pads=(200, 200))
    g.cpu.update = lambda *_a, **_k: 0.0
    sight = g.view.sight
    for _ in _until(g, lambda: g.passed, lambda: engine.step(1)):
        pass
    assert sight.decided and g.pace == pd.SLOW
    engine.step(8)
    assert sight.tense > 0.8 and g.state == "play"
    for _ in _until(g, lambda: g.over, lambda: engine.step(1)):
        pass
    assert g.scores == [7, 2] and not sight.decided and sight.cheer > 0.9
    x = sight.flight.at[0]
    engine.step(1)
    assert 0 <= sight.flight.at[0] - x < 0.35 * 900 / art3d.PX * STEP, "into the trough as slowly"
    engine.step(20)
    del g.view.shoot
    g.view.shoot(engine.engine.gfx)
    assert engine.engine.ctx.error == "GL_NO_ERROR"
    engine.back_to_hub()


def test_what_the_view_adds_never_touches_the_match(engine):  # noqa: F811
    g = _open(engine, TWO, scores=(6, 5), ball=(500, 300, 700, 100))
    before, dice = _state(g), g.dice.getstate()
    for kind, kw in (("count", {"n": 3}), ("near", {"x": 124.0, "y": 300.0, "side": 0}), ("decided", {"side": 0}), ("best", {})):
        g.view.event(kind, **kw)
        g.view.sight.step(g, STEP)
    assert _state(g) == before and g.dice.getstate() == dice and g.pace == 1.0
    engine.back_to_hub()


# ---------------------------------------------------------------------------- the ball
def test_a_hit_flares_up_in_the_ball_and_is_gone_before_the_next(engine):  # noqa: F811
    g = _open(engine, TWO, ball=(640, 390, 900, 0))
    s = g.view.sight
    usual = s.ball(g)[3]
    s.event("hit", x=132.0, y=300.0, side=0, hard=1.0)
    bright = s.ball(g)[3]
    assert 1.2 * usual < bright < 1.8 * usual
    for _ in range(25):
        s._light(g, STEP)
    assert s.ball(g)[3] < 1.02 * usual
    engine.back_to_hub()


def test_a_streak_of_light_lies_level_and_fades_to_its_ends():
    points, wide, light = view3d._streak((0.2, 0.02, -0.3), 0.4, 0.01, np.array((1.0, 0.8, 0.5)))
    assert np.ptp(points[:, 0]) == pytest.approx(0.8) and np.ptp(points[:, 1]) == np.ptp(points[:, 2]) == 0
    assert light[0].max() == light[-1].max() == 0 and light[8].tolist() == [1.0, 0.8, 0.5] and wide.argmax() == 8


# ---------------------------------------------------------------------------- the cat
def test_the_cat_has_fur_and_a_near_miss_twitches_its_tail():
    cat = cast3d.Cast(None, art3d.LOOKS["salon"]).cat
    assert cat.fur.fur > cat.down.fur > 0 and cat.brush.fur > 0 and cat.pale.fur > 0
    nap = motion3d.Nap()
    nap.quiet = 5.0
    nap.near()
    nap.tip.update(STEP)
    assert nap.quiet == 0.0 and abs(nap.tip.value) > 0.02


def test_a_room_that_is_given_up_takes_all_its_pictures_with_it(engine, monkeypatch):  # noqa: F811
    """The figures' cloth and the cat's stripes too."""
    g = _open(engine, EASY)
    kit = g.view.kit
    cast = kit.cast("garden")
    pictures = [*cast.gentleman.textures, *cast.cat.textures]
    assert pictures and all(t in cast.kept for t in pictures) and all(t.uploaded for t in pictures)
    engine.back_to_hub()
    gone, kind = [], type(pictures[0])
    let_go = kind.release
    monkeypatch.setattr(kind, "release", lambda t: (gone.append(t), let_go(t)))
    kit._give_up("garden", wait=True)
    monkeypatch.undo()
    kit.rooms = [k for k in kit.rooms if k != "garden"]
    assert not cast.gentleman.textures and not cast.cat.textures and all(any(t is o for o in gone) for t in pictures)
    assert _open(engine, EASY).view.loaded, "and it can be made again"
    engine.back_to_hub()


def test_nothing_is_built_inside_out():
    """Whatever has been turned about to stand where it stands still faces outwards."""
    for data in (mesh.rounded_box(1, 1, 1, 0.1), fu.piping(0.5, 0.4), fu.nails([(0, 0, 0)])):
        turned = data.transformed(m3.rotate_y(math.pi / 3) @ m3.translate(1, 2, 3))
        tri, n = _tris(turned), np.asarray(turned.normals, float)[np.asarray(turned.indices).reshape(-1, 3)[:, 0]]
        face = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
        assert ((face * n).sum(axis=1) > -1e-12).all()
