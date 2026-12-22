"""Dune Runner's art for the engine remake: the fox against its hit boxes, obstacles at their classic sizes,
sinkholes cut cleanly into the run, seamless sand and four times of day."""


import numpy as np
import pytest

from arcadium.games.dune_runner import art3d as a
from arcadium.games.dune_runner import game

STAND = (game.STAND_W / a.M, game.STAND_H / a.M)
DUCK = (game.DUCK_W / a.M, game.DUCK_H / a.M)


def _outward(data):
    centre = data.positions.mean(axis=0)
    return (((data.positions - centre) * data.normals).sum(axis=1) > 0).mean()


def _fox_bounds(fox, kind, t, skip=("tail", "tail_tip", "scarf_end")):
    """The fox's body in a pose (without the tail and the scarf's loose ends), in metres about its hit box."""
    names = {id(getattr(fox, n)): n for n in ("tail", "tail_tip", "scarf_end")}
    lo, hi = np.full(3, 9.0), np.full(3, -9.0)
    for part, _mat, m in fox.pose(kind, t, 2.0 if kind == "jump" else 0.0, 0.8):
        if names.get(id(part)) in skip:
            continue
        p = part.positions @ m[:3, :3].T + m[:3, 3]
        lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))
    return lo, hi


def test_hit_boxes_in_metres_are_the_classic_ones():
    assert np.allclose(STAND, a.FOX_STAND) and np.allclose(DUCK, a.FOX_DUCK)


def test_fox_parts_face_outwards():
    fox = a.FoxModel()                                   # no GL context: plain mesh data
    for part in (fox.torso, fox.head, fox.jaw, fox.tail, fox.thigh, fox.shin, fox.ear):
        assert _outward(part) > 0.95


@pytest.mark.parametrize("kind", ["run", "jump", "duck"])
def test_fox_fills_its_hit_box_and_stands_no_prouder_than_the_classic_sprite(kind):
    fox = a.FoxModel()
    w, h = DUCK if kind == "duck" else STAND
    for t in np.linspace(0.0, 1.0, 12, endpoint=False):
        lo, hi = _fox_bounds(fox, kind, t)
        # a hit you see: the body reaches the front and the top of the box all through the stride
        assert hi[0] >= w - STAND[0] / 2 and hi[1] >= h * 0.98          # (both boxes start at the same back)
        # and it is about the size of the classic sprite (0.90 m to the ears, 0.43 ducking, 0.68 m nose ahead)
        assert hi[1] <= (0.45 if kind == "duck" else 0.93) and hi[0] <= 0.7 and lo[0] >= -0.7
        assert lo[1] >= -0.035                           # paws on the sand, sinking in at most a little
        assert abs(lo[2]) < 0.15 and hi[2] < 0.15        # slim enough to read in profile


def test_scarf_streams_further_the_faster_the_fox_runs():
    fox = a.FoxModel()

    def tail_end(speed):
        ends = [m[:3, 3] for part, _mat, m in fox.pose("run", 0.3, 0.0, speed) if part is fox.scarf_end]
        return min(p[0] for p in ends), max(p[1] for p in ends)

    slow, fast = tail_end(0.0), tail_end(1.0)
    assert fast[1] > slow[1]                             # lifted by the wind
    fox.pose("run", 0.0, glow=1.0)
    assert fox.scarf_mat.emissive_strength > 0.5         # it glows at night


def test_obstacles_match_their_classic_sizes():
    builds = {kind: a.obstacle_data(kind) for kind in game.art.OBSTACLES}
    assert len(builds) == 6
    for kind, data in builds.items():
        w, h = a.OBSTACLE_SIZES[kind]
        assert (round(w * a.M), round(h * a.M)) == (game.art.OBSTACLES[kind]["w"], game.art.OBSTACLES[kind]["h"])
        p = data.positions
        assert p[:, 1].max() == pytest.approx(h, rel=0.01)                     # as tall as the sprite
        assert p[:, 1].min() == pytest.approx(0.0, abs=1e-6)                   # standing on the sand
        assert p[:, 0].max() - p[:, 0].min() <= w * 1.05                      # no wider than the sprite
        assert np.abs(p[:, 0]).max() <= w / 2 * 1.05
    assert _outward(builds["cactus_s"]) > 0.95


def test_drones_fly_in_their_hit_boxes():
    for low, kind in ((False, "drone_mid"), (True, "drone_low")):
        d = a.drone_data(low)
        body = d["hull"].positions
        assert _outward(d["hull"]) > 0.95
        assert body[:, 0].max() - body[:, 0].min() == pytest.approx(0.62, abs=0.01)     # the hit box: 62 px
        assert body[:, 1].max() - body[:, 1].min() == pytest.approx(0.22, abs=0.01)     # by 22 px
        # the middle of the classic hit box (22 px tall, 26 px into a sprite drawn 96 or 56 px above the sand)
        hit_top = game.GROUND_Y - (96 if kind == "drone_mid" else 56) + 26
        assert a.DRONE_HEIGHTS[kind] == pytest.approx((game.GROUND_Y - hit_top - 11) / a.M)
        if low:                                          # the skimmer's teeth clear the sand
            assert a.DRONE_HEIGHTS[kind] + d["teeth"].positions[:, 1].min() > 0.0
    art = a.Art.__new__(a.Art)                           # the pose list needs no GPU meshes for its matrices
    art.drones = {low: a.drone_data(low) for low in (False, True)}
    from arcadium.engine.material import Material
    stub = Material("stub")
    art.drone_mats = {False: (stub, stub, (255, 82, 98)), True: (stub, stub, (255, 190, 70))}
    art.socket = art.pupil = art.glow = art.rotor_mat = stub
    assert any(p[0] is art.drones[True]["teeth"] for p in art.drone("drone_low", 0.5))
    assert "teeth" not in art.drones[False]
    eyes = [p[3] for p in art.drone("drone_mid", 0.0) if p[3] is not None]
    assert eyes and eyes[0][0] > eyes[0][2]              # the blue drone's eye glows red: duck


def test_sinkhole_is_cut_cleanly_into_the_strip():
    for width in (1.8, 1.92, 3.2, 6.56):
        cut = (-width / 2 - a.PIT_MARGIN, width / 2 + a.PIT_MARGIN)
        strip = a.strip_data(-20.0, 20.0, [cut])
        top = strip.positions[np.abs(strip.positions[:, 1]) < 1e-6]
        inner = top[np.abs(top[:, 2]) < a.STRIP_HALF - 1e-3]
        # no strip in the cut, except the skirts tucked under the edges
        assert not np.any((inner[:, 0] > cut[0] + 1e-6) & (inner[:, 0] < cut[1] - 1e-6))
        d = a.pit_data(width)
        collar = d["collar"].positions
        n = len(collar) // 2
        rim, outer = collar[:n], collar[n:]
        assert np.abs(rim[:, 0]).max() <= width / 2 + 1e-6                    # the opening fits the hit box
        assert np.abs(rim[:, 2]).max() < a.STRIP_HALF
        hw = width / 2 + a.PIT_MARGIN + 0.03
        for corner in ((hw, a.STRIP_HALF), (-hw, a.STRIP_HALF), (-hw, -a.STRIP_HALF), (hw, -a.STRIP_HALF)):
            assert np.any(np.all(np.isclose(outer[:, [0, 2]], corner, atol=1e-5), axis=1))
        assert np.all(d["collar"].normals[:, 1] > 0.99)                        # flat and facing up
        walls = d["walls"]
        inward = (-walls.positions[:, [0, 2]] * walls.normals[:, [0, 2]]).sum(axis=1)
        assert (inward > 0).mean() > 0.95                                     # you see into it
        assert walls.positions[:, 1].min() < -a.PIT_DEPTH


def test_dunes_meet_the_flat_strip_and_repeat():
    z = np.linspace(-a.STRIP_HALF, a.STRIP_HALF, 31)
    x = np.linspace(-50, 50, 41)
    gx, gz = np.meshgrid(x, z)
    assert np.allclose(a.dune_heights(gx, gz), 0.0)
    assert a.dune_heights(np.array([3.0]), np.array([-40.0]))[0] > 2.0          # real dunes behind
    xs = np.linspace(0, 30, 13)
    assert np.allclose(a.dune_heights(xs, np.full(13, -25.0)), a.dune_heights(xs + a.DUNE_PERIOD, np.full(13, -25.0)))
    assert (a.DUNE_PERIOD / a.SAND_TILE).is_integer()                          # seams line up


def test_sand_tiles_seamlessly():
    shade, nrm = a.sand_arrays(128)
    for arr in (shade, nrm):
        for axis in (0, 1):
            step = np.abs(np.diff(arr, axis=axis)).mean()
            wrap = np.abs(np.take(arr, 0, axis=axis) - np.take(arr, -1, axis=axis)).mean()
            assert wrap < step * 1.5


def test_four_times_of_day_follow_the_classic_day():
    assert [look.key for look in a.LOOKS] == ["dawn", "day", "dusk", "night"]
    assert [look.night for look in a.LOOKS] == [False, False, False, True]
    first, second, f = a.look_at(0.0)
    assert (first.key, second.key, f) == ("dawn", "day", 0.0)
    first, second, f = a.look_at(0.5)
    assert first.key == "dusk" and f == 0.0
    first, second, f = a.look_at(0.99)
    assert (first.key, second.key) == ("night", "dawn") and 0.9 < f <= 1.0
    assert [look.phase for look in a.LOOKS] == [0.0, 0.25, 0.5, 0.75]


def test_sun_and_moon_cross_the_day_lighting_whatever_faces_you():
    for phase in np.linspace(0.0, 1.0, 97):
        direction, colour, moon, _el = a.light_at(phase)
        assert direction[2] > 0.0 and direction[1] > 0.0      # from the camera's side and above: fronts are lit
        assert max(colour) > 0.0
    assert not a.light_at(0.25)[2] and a.light_at(0.75)[2]   # the sun at midday, the moon at night
    assert a.light_at(0.25)[3] > 50 and a.light_at(0.0)[3] < 12 and a.light_at(0.5)[3] < 12
    noon, dusk = a.light_at(0.25)[1], a.light_at(0.5)[1]
    assert noon[2] / noon[0] > dusk[2] / dusk[0]                # the low sun is warmer
    # on screen the sun crosses from the left at dawn to the right at dusk, and the moon by night
    bodies = {k: (x, el) for k, x, el in a.sky_bodies(0.25)}
    assert "sun" in bodies and "moon" not in bodies and bodies["sun"][0] == pytest.approx(0.5, abs=0.02)
    assert dict((k, x) for k, x, _ in a.sky_bodies(0.05))["sun"] < 0.3
    assert dict((k, x) for k, x, _ in a.sky_bodies(0.45))["sun"] > 0.7
    assert [k for k, _x, _e in a.sky_bodies(0.75)] == ["moon"]
    assert a.LOOKS[3].stars > 0 and a.LOOKS[1].stars == 0


# ---------------------------------------------------------------------------- GPU
def test_the_desert_renders_in_the_engine():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine import math3d as m3
    from arcadium.engine.renderer3d import Camera, Fog, Renderer3D

    size = (320, 180)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    art = a.Art(win.ctx)
    r = Renderer3D(win.ctx, size, shadow_size=512, cascades=1)
    frame = Frame(win.ctx, size)
    look = a.LOOKS[2]
    art.tint(look, a.LOOKS[3], 0.5)
    env = a.environment(win.ctx, look, size=(128, 64), samples=16)
    r.begin(Camera(position=(3.8, 1.95, 11.6), target=(3.8, 1.95, 0.0), fov=35.0, near=0.3, far=3000.0), env,
            fog=Fog(density=look.density, color=look.fog))
    r.draw(art.terrain, art.sand)
    r.draw(art.strip, art.strip_mat)
    r.draw(art.obstacles["cactus_a"], art.cactus, m3.translate(2.0, 0, 0))
    for part, mat, m in art.fox.pose("run", 0.2):
        r.draw(part, mat, m)
    for part, mat, m, tint in art.drone("drone_mid", 0.0):
        r.draw(part, mat, m3.translate(6.0, a.DRONE_HEIGHTS["drone_mid"], 0) @ m, tint=tint)
    frame.begin()
    r.render(frame)
    frame.end(win.screen)
    img = np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3)
    assert img.std() > 8                                 # a picture, not a blank
    art.release()
