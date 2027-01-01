"""Four Up's place in 3D (games/four_up/art3d.py): what fits into what, and whether the board can be read in every hour's light."""

import math

import numpy as np
import pytest

from arcadium.engine import mesh
from arcadium.games.four_up import art3d as a
from arcadium.games.four_up import logic as L

SIZE = (960, 540)
LUMA = np.array((0.2126, 0.7152, 0.0722))


def test_a_disc_fits_the_gap_and_fills_its_hole():
    assert a.HOLE < a.DISC < a.CELL / 2
    assert a.THICK < 2 * a.GAP
    assert a.CELL - a.RAIL < 2 * a.DISC, "the rails behind it keep it in"
    shapes = a.disc()
    for part in shapes.values():
        p = part.positions
        assert np.abs(p[:, 2]).max() <= a.THICK / 2 + 1e-6 and np.hypot(p[:, 0], p[:, 1]).max() <= a.DISC + 1e-6
    face = shapes["glaze"]
    way = mesh.flat_normals(face.positions, face.indices)
    k = (way * face.normals).sum(1)
    assert k.min() > -1e-6 and (k > 0.9).mean() > 0.95, "the glaze looks outwards on both faces"


def test_the_board_has_a_hole_for_every_cell_and_no_other():
    """Rays through the board, straight on: through every hole, and nowhere else, not even where four cells meet."""
    data = a.holes()
    t = data.positions[np.asarray(data.indices).reshape(-1, 3)][:, :, :2].astype(float)

    def solid(x, y):
        d = [(t[:, (k + 1) % 3, 0] - t[:, k, 0]) * (y - t[:, k, 1]) - (t[:, (k + 1) % 3, 1] - t[:, k, 1]) * (x - t[:, k, 0]) for k in range(3)]
        return bool((((d[0] >= -1e-12) & (d[1] >= -1e-12) & (d[2] >= -1e-12)) | ((d[0] <= 1e-12) & (d[1] <= 1e-12) & (d[2] <= 1e-12))).any())
    for c in range(L.W):
        for r in range(L.H):
            x, y = a.spot(c, r)
            assert not solid(x, y) and not solid(x + a.HOLE * 0.97, y)
            assert solid(x + 0.0487, y + 0.0013)
            if c < L.W - 1 and r < L.H - 1:
                assert solid(x + a.CELL / 2 - 0.0007, y + a.CELL / 2 - 0.0009)


@pytest.mark.parametrize("aspect", [32 / 9, 16 / 9, 4 / 3, 9 / 16])
def test_nothing_behind_the_holes_looks_like_a_disc(aspect):
    """Pots and buckets are never seen through the frame: one of them would look like a disc there."""
    eye = np.array(a.camera(aspect).position)
    room = a.workshop()
    low, high = a.FLOOR - a.CELL / 2, a.FLOOR + (L.H - 0.5) * a.CELL
    for name in ("celadon", "slate", "bisque", "grey clay", "brick"):
        p = room[name].positions
        k = eye[2] / (eye[2] - p[:, 2])
        at = eye + (p - eye) * k[:, None]
        assert not ((np.abs(at[:, 0]) < a.HALF_W) & (at[:, 1] > low) & (at[:, 1] < high)).any(), name


@pytest.fixture(scope="module")
def stage():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    try:
        win = Window(SIZE, headless=True)
    except Exception as e:
        pytest.skip(f"no OpenGL 4.3: {e}")
    frame, r, place, skies = Frame(win.ctx, SIZE), Renderer3D(win.ctx, SIZE, shadow_size=4096, cascades=1), a.Workshop(win.ctx), {}
    r.shadow_distance, r.ssao_radius = 4.6, 0.05

    def shot(key, pieces=(), blur=True):
        hour = a.HOURS[key]
        if key not in skies:
            skies[key] = a.environment(win.ctx, hour)
        cam = a.camera(SIZE[0] / SIZE[1])
        r.begin(cam, skies[key], place.lights(hour, 0.0), a.fog(hour), 0.0)
        place.scene(r, hour, 0.0)
        place.discs(r, pieces)
        frame.post.update(a.POST, exposure=hour.exposure, focus=a.focus(cam) if blur else None)
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(float)

    yield shot
    for thing in (frame, r, place, *skies.values()):
        thing.release()


def _at(p):
    cam = a.camera(SIZE[0] / SIZE[1])
    q = cam.projection(SIZE[0] / SIZE[1]) @ cam.view() @ np.append(p, 1.0)
    return (q[0] / q[3] * 0.5 + 0.5) * SIZE[0], (0.5 - q[1] / q[3] * 0.5) * SIZE[1]


def _patch(img, p, n=3):
    x, y = (round(v) for v in _at(p))
    return img[y - n:y + n + 1, x - n:x + n + 1].mean((0, 1))


@pytest.mark.parametrize("key", list(a.HOURS))
def test_discs_and_holes_are_told_apart_in_every_light(stage, key):
    """By their colour, and by how bright they are, for whoever can't tell the colours apart."""
    img = stage(key, [(c % 2, *a.spot(c, r), 0.0, 0.0) for c in range(4) for r in range(L.H)])
    for r in range(L.H):
        red, green = (np.median([_patch(img, (*np.add(a.spot(c, r), (0.027, 0.0)), a.THICK / 2), 1) for c in cs], 0) for cs in ((0, 2), (1, 3)))
        empty = _patch(img, (*a.spot(5, r), 0.0))
        assert red[0] > 1.8 * red[1] and green[1] > green[0], (r, red, green)
        assert green @ LUMA > 1.6 * (red @ LUMA), (r, red, green)
        assert np.abs(empty - green).max() > 22 and np.abs(empty - red).max() > 60, (r, empty, green, red)


@pytest.mark.parametrize("key", list(a.HOURS))
def test_a_disc_puts_its_own_circle_of_light_out(stage, key):
    """The light on the table is the board again: a disc takes its circle away, and no other."""
    from arcadium.engine.environment import sun_direction

    up, way, *_ = a.HOURS[key].sun
    sun = sun_direction(math.radians(up), math.radians(way))
    assert sun[2] < -0.3, "it comes from behind the frame"

    def light(c, r):
        x, y = a.spot(c, r)
        return np.array((x, y, a.GAP + a.BOARD / 2)) - sun * (y / sun[1])
    empty = stage(key)
    for c, r in ((3, 1), (2, 2), (4, 3)):
        filled = stage(key, [(0, *a.spot(c, r), 0.0, 0.0)])
        for dc, dr in ((0, 0), (0, 1), (0, -1), (1, 0), (-1, 0)):
            p = light(c + dc, r + dr)
            if p[2] < 0.13:                              # (that one falls on the frame's own foot)
                continue
            lit, now = _patch(empty, p, 1) @ LUMA, _patch(filled, p, 1) @ LUMA
            if dc == dr == 0:
                assert lit > now + 18, (c, r, lit, now)
            else:
                assert abs(lit - now) < 4, (c, r, dc, dr, lit, now)


def test_the_workshop_is_out_of_focus_and_the_board_is_not(stage):
    soft, sharp = stage("morning"), stage("morning", blur=False)
    x, y = (round(v) for v in _at((-a.HALF_W, 0.7, 0.05)))
    assert np.abs(soft[y:y + 180, x:x + 300] - sharp[y:y + 180, x:x + 300]).mean() < np.abs(soft[:120, -250:] - sharp[:120, -250:]).mean()
    edge = lambda img: np.abs(np.diff(img[:150, -250:] @ LUMA, axis=1)).max()  # noqa: E731
    assert edge(soft) < 0.5 * edge(sharp)
