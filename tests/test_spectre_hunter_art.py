"""Spectre Hunter's art for the engine remake: every figure against its hit box, the blaster on its aim line, the
terrain cut from the real stage maps, seamless surfaces, six looks, and maps without broken ladders."""

import math

import numpy as np
import pytest

from arcadium.games.spectre_hunter import actors, levels
from arcadium.games.spectre_hunter import art as classic
from arcadium.games.spectre_hunter import art3d as a
from arcadium.games.spectre_hunter import backdrops3d as b3
from arcadium.games.spectre_hunter import cast3d as c3
from arcadium.games.spectre_hunter import props3d as p3
from arcadium.games.spectre_hunter import surfaces3d as s3

THEMES = [s["theme"] for s in levels.STAGES]


def _outward(data):
    centre = data.positions.mean(axis=0)
    return (((data.positions - centre) * data.normals).sum(axis=1) > 0).mean()


def _bounds(pose, only=None):
    """The corners of a pose in metres (of the pieces in ``only``, or all of them)."""
    lo, hi = np.full(3, 99.0), np.full(3, -99.0)
    for part, _mat, m, _tint in pose:
        if only is not None and not any(part is q for q in only):
            continue
        p = part.positions @ m[:3, :3].T + m[:3, 3]
        lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))
    return lo, hi


# ---------------------------------------------------------------------------- figures and hit boxes
def test_hit_boxes_in_metres_are_the_classic_ones():
    assert np.allclose(c3.HUNTER_BOX, (actors.Player.W / a.M, actors.Player.H / a.M))
    for name, cls in (("wisp", actors.Wisp), ("shade", actors.Shade), ("poltergeist", actors.Poltergeist),
                      ("bat", actors.Bat), ("boss", actors.Boss)):
        assert np.allclose(c3.BOXES[name], (2 * cls.hw / a.M, 2 * cls.hh / a.M)), name


def test_hunter_stands_on_the_ground_and_covers_the_hit_box():
    h = c3.Hunter()                                      # no GL context: plain mesh data
    w, tall = c3.HUNTER_BOX
    for t in np.linspace(0.0, 1.0, 12, endpoint=False):
        for kind, kw in (("idle", {}), ("run", {"speed": 1.0})):
            lo, hi = _bounds(h.pose(kind, t, aim=0.0, **kw))
            assert -0.06 <= lo[1] <= 0.04                # feet on the ground
            assert tall < hi[1] <= c3.HUNTER_H           # what can be hit is always covered; the hat stands above it
            body = _bounds(h.pose(kind, t, aim=0.0, **kw), (h.torso, h.skirt, h.cape))
            assert body[0][0] <= -w / 2 * 0.55 and body[1][0] >= w / 2 * 0.55
            assert max(-lo[2], hi[2]) < 0.6              # slim enough to stand on one tile
    for part in (h.torso, h.head, h.crown, h.thigh, h.shin, h.upper, h.fore):
        assert _outward(part) > 0.9


@pytest.mark.parametrize("facing", [1, -1])
def test_the_blaster_points_exactly_where_the_shot_goes(facing):
    h = c3.Hunter()
    ends = []
    for up in np.linspace(-1.1, 1.3, 13):
        ang = up if facing > 0 else math.pi - up
        h.pose("idle", 0.0, aim=ang, facing=facing)
        m = h.muzzle()
        ends.append(m[:2] - c3.MUZZLE * np.array((math.cos(ang), math.sin(ang))))
    # every muzzle lies MUZZLE metres from one shoulder point, along the aim
    assert np.ptp(np.array(ends), axis=0).max() < 0.05
    assert ends[0][1] == pytest.approx(c3.SHOULDER[1], abs=0.12)


def test_hands_hold_the_blaster_whatever_the_aim():
    h = c3.Hunter()
    for up in (-0.9, 0.0, 0.6, 1.2):
        pose = h.pose("idle", 0.0, aim=up)
        barrel = [m[:3, 3] for part, _mat, m, _t in pose if part is h.stock][0]
        hands = [m[:3, 3] for part, _mat, m, _t in pose if part is h.hand]
        assert len(hands) == 2 and all(np.linalg.norm(p - barrel) < 0.55 for p in hands)


@pytest.mark.parametrize("name", ["wisp", "shade", "poltergeist", "bat"])
def test_spectres_fill_their_hit_boxes(name):
    fig = {"wisp": c3.Wisp, "shade": c3.Shade, "poltergeist": c3.Poltergeist, "bat": c3.Bat}[name]()
    w, h = c3.BOXES[name]
    lo, hi = _bounds(fig.pose())
    lo_box = (-w / 2, 0.0 if name == "shade" else -h / 2)
    hi_box = (w / 2, h if name == "shade" else h / 2)
    # a hit you see: the figure reaches every side of its box, and spills out of it by little
    assert lo[0] <= lo_box[0] + 0.1 and hi[0] >= hi_box[0] - 0.1
    assert lo[1] <= lo_box[1] + 0.12 and hi[1] >= hi_box[1] - 0.02
    assert lo[0] >= lo_box[0] - 0.4 and hi[0] <= hi_box[0] + 0.4 and hi[1] <= hi_box[1] + 0.45


def test_a_shades_eyes_say_what_it_is_about_to_do():
    shade = c3.Shade()
    eyes = {kind: shade.EYES[kind] for kind in ("walk", "wind", "charge", "stun")}
    assert len(set(eyes.values())) == 4
    assert eyes["wind"][1] > 200 > eyes["walk"][1] > eyes["charge"][1]           # yellow warns, red strikes
    leans = {k: _bounds(shade.pose(k), (shade.robe,)) for k in eyes}
    assert leans["charge"][1][1] < leans["walk"][1][1]                           # it dives into the charge


def test_bosses_tower_over_their_hit_box_and_differ():
    for kind in ("duchess", "regent"):
        boss = c3.Boss(None, kind)
        lo, hi = _bounds(boss.pose("idle", 0.0))
        w, h = c3.BOXES["boss"]
        assert lo[0] <= -w / 2 and hi[0] >= w / 2 and lo[1] <= -h / 2 and hi[1] >= h / 2
        assert hi[1] - lo[1] < 7.0
    assert c3.Boss.SPEC["duchess"]["rim"] != c3.Boss.SPEC["regent"]["rim"]


def test_the_duchess_wears_a_hat_with_plumes_and_glowing_pins():
    who = c3.Boss(None, "duchess")
    pose = who.pose("idle", 0.4)
    parts = [part for part, _m, _at, _t in pose]
    assert sum(p is who.plume for p in parts) == 5 and sum(p is who.pin for p in parts) == 4
    brim, face = _bounds(pose, [who.crown]), _bounds(pose, [who.mask])
    assert brim[0][0] < face[0][0] and brim[1][0] > face[1][0]                        # wider than her face on both sides
    assert brim[1][1] > face[1][1]                                                    # and on top of it
    glow = [at[:3, 3] for part, mat, at, _t in pose if mat is who.jewel and part is who.ball_]
    assert len(glow) == 5 and sum(p[1] > brim[1][1] for p in glow) >= 2                # their heads stand over the crown


def test_ghosts_cast_no_shadow_and_show_no_inside():
    ghosts = [c3.Shade().shroud, c3.Poltergeist().veil, c3.Wisp().flame, c3.Boss(None, "duchess").silk]
    assert all(not m.casts_shadow for m in ghosts)
    assert c3.Shade().shroud.single_layer and c3.Boss(None, "duchess").silk.single_layer


# ---------------------------------------------------------------------------- stages
def _map_faults(rows):
    """Ladders with a gap or no footing and spikes standing on air, in a stage's ASCII art."""
    def at(r, c):
        return rows[r][c] if r < len(rows) and c < len(rows[r]) else "#"

    return [(ch, c, len(rows) - 1 - r) for r, row in enumerate(rows) for c, ch in enumerate(row)
            if ch == "H" and at(r + 1, c) not in "H#=c^" or ch == "^" and at(r + 1, c) not in "#=c"]


def test_ladders_reach_the_ground_and_spikes_stand_on_it():
    for i in range(len(levels.STAGES)):
        assert _map_faults(levels.stage_art(i)) == [], levels.STAGES[i]["name"]
    for k, chunk in enumerate(levels.CHUNKS):
        assert _map_faults(chunk[0]) == [], f"endless chunk {k}"


@pytest.mark.parametrize("stage", range(len(levels.STAGES)))
def test_terrain_is_the_map(stage):
    m = levels.build_stage(stage)
    look = a.BY_THEME[THEMES[stage]]
    c0, c1 = 0, 48
    d = a.terrain_data(m, c0, c1, look.interior)
    solid = np.array([[m.grid[r][c] == levels.T_STONE for c in range(m.cols)] for r in range(m.rows)])
    # one front face a tile, exactly over the solid tiles
    quads = d["side"].positions.reshape(-1, 4, 3)
    fronts = quads[np.all(np.isclose(quads[:, :, 2], a.FRONT), axis=1)]
    cells = {(int(round(q[:, 0].min())), int(round(m.rows - 1 - q[:, 1].min()))) for q in fronts}
    assert cells == {(c, r) for r in range(m.rows) for c in range(c0, c1) if solid[r, c]}
    # what you walk on is flat, faces up and sits at the top of its tiles
    for name in ("top", "street"):
        if name in d:
            assert np.all(d[name].normals[:, 1] > 0.99)
            assert np.allclose(d[name].positions[:, 1], np.round(d[name].positions[:, 1]))
    assert np.allclose(d["street"].positions[:, 1], levels.GROUND_ROWS)
    # the stage reaches past the play line on both sides, so feet at z = 0 are always on it
    assert d["street"].positions[:, 2].min() <= a.BACK and d["street"].positions[:, 2].max() >= a.FRONT


def test_pits_are_closed_all_the_way_down():
    m = levels.build_stage(4)
    d = a.terrain_data(m, 0, m.cols, True)
    assert d["pit"].positions[:, 1].min() < -4 and d["side"].positions[:, 1].min() < -4


def test_every_look_has_its_backdrop_kit_and_colours():
    assert [look.theme for look in a.LOOKS] == THEMES == list(b3.BACKDROPS)
    used = set()
    for theme in THEMES:
        data = b3.BACKDROPS[theme]().meshes()
        used |= set(data)
        p = np.concatenate([d.positions for d in data.values()])
        assert p[:, 2].max() <= a.BACK + 0.75                                  # nothing of it stands in the way
        assert sum(len(d.indices) // 3 for d in data.values()) < 40000
        for landmark in b3.LANDMARKS.get(theme, ()):
            far = landmark().meshes()
            used |= set(far)
            assert max(d.positions[:, 2].max() for d in far.values()) < -30       # over the roofs, never in the street
            assert max(np.abs(d.positions[:, 0]).max() for d in far.values()) < b3.PERIOD / 2
        for cut in p3.cutaways(theme):
            used |= set(cut.meshes())
    for name in p3.DECOR:
        used |= set(p3.decor(name).meshes())
    for build in (p3.lamp(), p3.lantern(), p3.gate(), p3.gate_bars(), p3.wall_lantern(), *(p3.thrown(k) for k in range(3))):
        used |= set(build.meshes())
    mats = a.materials(_NoSurfaces(), a.LOOKS[0])
    # the clock face is made by the stage, the bottle's glass by the poltergeist that throws it
    assert used - set(mats) == {"face", "bottle"}


class _NoSurfaces:
    def pair(self, _name):
        return None, None

    def card(self, _name):
        return None


def test_set_dressing_covers_the_classic_list_and_stands_on_the_ground():
    named = {name for rows in classic.DECOR_BY_THEME.values() for name, _w in rows}
    assert named <= set(p3.DECOR)
    for name in p3.DECOR:
        p = np.concatenate([d.positions for d in p3.decor(name).meshes().values()])
        assert -0.15 <= p[:, 1].min() <= 0.01, name
        assert p3.PROP_Z + p[:, 2].max() < -0.3, name                         # behind whoever runs past


@pytest.mark.parametrize("name", sorted(s3.MAKERS))
def test_surfaces_tile_seamlessly(name):
    for arr in s3.MAKERS[name]():
        for axis in (0, 1):
            step = np.abs(np.diff(arr, axis=axis)).mean(axis=1 - axis)
            wrap = np.abs(np.take(arr, 0, axis=axis) - np.take(arr, -1, axis=axis)).mean()
            assert wrap <= step.max() * 1.1 + 1e-6                            # no harder than its own hardest line


# ---------------------------------------------------------------------------- GPU
def test_the_stage_renders_in_the_engine():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D
    from arcadium.games.spectre_hunter.stage3d import Stage, camera

    size = (320, 180)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    surf = s3.Surfaces(win.ctx)
    stage = Stage(win.ctx, surf, "town", env_size=(128, 64), samples=16)
    stage.load(levels.build_stage(0), [("barrel", 188 * a.M, 14 * a.M)])
    cast = c3.Cast(win.ctx, surf)
    r = Renderer3D(win.ctx, size, shadow_size=512, cascades=1)
    frame = Frame(win.ctx, size)
    cam = camera(16 / 9, 191.0, 9.0)
    shots = []
    for people in (False, True):
        r.begin(cam, stage.env, stage.lights(191.0, 0.0), fog=stage.fog)
        stage.draw(r, 191.0, 9.0, 0.0)
        if people:
            from arcadium.engine import math3d as m3
            for part, mat, m, tint in cast.hunter.pose("run", 0.1, aim=0.0, speed=1.0):
                r.draw(part, mat, m3.translate(187.0, 4.0, 0.0) @ m, tint=tint or (1, 1, 1, 1))
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        shots.append(np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3).astype(int))
    empty, peopled = shots
    assert empty.std() > 8                                # a picture, not a blank
    diff = np.abs(peopled - empty).max(axis=2) > 24
    ys, xs = np.nonzero(diff)
    # the hunter is where the game puts them: 4 m left of the middle, standing on the ground line
    assert len(xs) > 60 and abs(np.median(xs) - (160 - 40)) < 10
    assert 118 < np.median(ys) < 142
    cast.release()
    stage.release()
    surf.release()
