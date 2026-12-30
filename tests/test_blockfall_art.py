"""Blockfall's art for the engine remake: a window whose cells are the rules' own, seven stones that nobody can take for each other,
six halls of which none hides anything that matters, and coloured light that falls where the sun would throw it."""

import importlib.util
import inspect
import itertools
import math
import random
import re
import sys
from pathlib import Path

import numpy as np
import pytest

from arcadium.engine import gems
from arcadium.engine import math3d as m3
from arcadium.games.base import by_id
from arcadium.games.blockfall import art3d as a
from arcadium.games.blockfall import game as g
from arcadium.games.blockfall import halls3d as hl
from arcadium.games.blockfall import logic as L
from arcadium.games.blockfall import stones3d as st
from arcadium.games.blockfall import surfaces3d as sf
from arcadium.games.blockfall import vista3d as vs
from arcadium.games.blockfall import window3d as wd

ASPECTS = (16 / 9, 16 / 10, 4 / 3, 5 / 4, 21 / 9, 32 / 9, 1.0, 9 / 16)
SWAYS = ((0.0, 0.0), (0.12, 0.0), (-0.12, 0.05), (0.0, -0.05))
LUMA = np.array([0.2126, 0.7152, 0.0722])
ALL = tuple(a.LOOKS)


class Recorder:
    """Stands in for the renderer: remembers what was drawn, and where."""

    def __init__(self):
        self.calls = []

    def draw(self, data, mat, m=None, tint=(1, 1, 1, 1)):
        self.draw_instanced(data, mat, np.array([m3.identity() if m is None else m]), np.array([tint]))

    def draw_instanced(self, data, mat, mats, tints=None, **_kw):
        assert np.isfinite(mats).all() and (tints is None or (np.isfinite(tints).all() and len(tints) == len(mats)))
        self.calls.append((mat, data, np.asarray(mats), tints))


@pytest.fixture(scope="module")
def built():
    """What every hall is made of, before it goes to the graphics card: (its lamps, its parts, its crystals)."""
    out = {}
    for key in ALL:
        kit, lamps = hl.Kit(None, key), []
        build, dado = hl.ROOMS[key]
        out[key] = lamps, hl.shell(kit, dado), build(kit, lamps), hl.sconces(kit, lamps), kit.crystals
    return out


def _sound(data, name=""):
    p, n, idx = np.asarray(data.positions), np.asarray(data.normals), np.asarray(data.indices)
    assert len(idx) and len(idx) % 3 == 0 and idx.max() < len(p), name
    assert np.isfinite(p).all() and np.isfinite(data.uvs).all(), name
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3, name
    q, tri = p[idx.reshape(-1, 3)], idx.reshape(-1, 3)
    turned = (np.cross(q[:, 1] - q[:, 0], q[:, 2] - q[:, 0]) * n[tri].mean(axis=1)).sum(axis=1)
    assert -turned[turned < 0].sum() < 0.01 * np.abs(turned).sum(), name                       # none is inside out


# ---------------------------------------------------------------------------- the window is the rules' field
def test_every_cell_of_the_rules_has_its_place_in_the_window():
    assert (L.COLS, L.VISIBLE) == (10, 20) and pytest.approx(L.VISIBLE * a.CELL) == a.TOP - a.SILL
    assert np.allclose(a.at_cell(0, L.HIDDEN), (-a.SIDE + a.CELL / 2, a.TOP - a.CELL / 2))
    assert np.allclose(a.at_cell(L.COLS - 1, L.ROWS - 1), (a.SIDE - a.CELL / 2, a.SILL + a.CELL / 2))
    for col, row in ((3, 7), (0, 21), (9, 2)):
        here, right, below = (np.array(a.at_cell(*c)) for c in ((col, row), (col + 1, row), (col, row + 1)))
        assert np.allclose(right - here, (a.CELL, 0)) and np.allclose(below - here, (0, -a.CELL))
    assert a.at_cell(4, L.HIDDEN - 1)[1] > a.TOP, "where pieces come from is above the window"


@pytest.mark.parametrize("aspect", ASPECTS)
def test_the_window_never_moves_and_its_cells_are_square(aspect):
    """However the camera sways: where a cell is on the screen stays the same, to a twentieth of a pixel at 4K."""
    corners = [(-a.SIDE, a.SILL), (a.SIDE, a.SILL), (a.SIDE, a.TOP), (-a.SIDE, a.TOP)]
    seen = [np.array([a.on_screen(a.camera(aspect, s), aspect, *c) for c in corners]) * (2160 * aspect, 2160) for s in SWAYS]
    for other in seen[1:]:
        assert np.abs(other - seen[0]).max() < 0.05
    low_left, low_right, high_right, high_left = seen[0]
    assert abs(low_left[1] - low_right[1]) < 0.05 and abs(low_left[0] - high_left[0]) < 0.05 and abs(high_left[1] - high_right[1]) < 0.05
    assert (low_right[0] - low_left[0]) / L.COLS == pytest.approx((low_left[1] - high_left[1]) / L.VISIBLE, rel=1e-4)
    # and what does not lie in the window's plane does move: that is what the sway is for
    lamp = [a.on_screen(a.camera(aspect, s), aspect, 3.0, 1.5, 2.0)[0] for s in SWAYS[:2]]
    assert abs(lamp[0] - lamp[1]) * 2160 * aspect > 4


@pytest.mark.parametrize("aspect", ASPECTS)
def test_all_that_matters_is_in_the_picture(aspect):
    """The field, and what is held and comes next beside it, on any shape of screen. And the field is as large as it can be."""
    cam = a.camera(aspect)
    for x, y in itertools.product((-a.LANCET - a.LANCET_HALF, a.LANCET + a.LANCET_HALF), (a.SILL, 5.1)):
        u, v = a.on_screen(cam, aspect, x, y)
        assert 0.0 < u < 1.0 and 0.0 < v < 1.0
    high = a.on_screen(cam, aspect, 0, a.SILL)[1] - a.on_screen(cam, aspect, 0, a.TOP)[1]
    wide = a.on_screen(cam, aspect, a.LANCET + a.LANCET_HALF, 0)[0] - a.on_screen(cam, aspect, -a.LANCET - a.LANCET_HALF, 0)[0]
    assert high > 0.70 or wide > 0.90, (high, wide)


def test_the_frame_hides_nothing_of_a_cell():
    """The metal stands out from the pane, so a camera that sways sees a little past it: at most a fiftieth of a cell."""
    p = np.asarray(wd.frame().positions, float)
    assert np.abs(p[:, 0]).min() == pytest.approx(a.SIDE, abs=1e-6)
    inner = p[(p[:, 2] > 0) & (np.abs(np.abs(p[:, 0]) - a.SIDE) < 1e-6) & (p[:, 1] > a.SILL) & (p[:, 1] < a.TOP + 0.01)]
    for sway in SWAYS:
        eye = np.asarray(a.camera(16 / 9, sway).position, float)
        k = eye[2] / (eye[2] - inner[:, 2])                                                    # where a line from the eye past the frame meets the stones
        x = eye[0] + (inner[:, 0] - eye[0]) * k
        assert (np.abs(x) > a.SIDE - a.CELL / 50).all()


def test_the_engine_view_borrows_the_rules_and_changes_none():
    assert tuple(a.STONES) == tuple(L.KINDS) == st.KINDS
    for mod in (g, L):
        assert not re.search(r"^(from|import) .*engine", inspect.getsource(mod), re.M), mod.__name__
    for mod in (a, st, wd, hl, sf, vs):
        for name in re.findall(r"from \.\.([a-z_0-9]+)", inspect.getsource(mod)):
            assert name in ("base",) or not name, f"{mod.__name__} uses {name}"


# ---------------------------------------------------------------------------- the stones
def _look_of(planes, n=41):
    """How a stone looks without any colour: which way the facet faces that you see at each place, or nothing beside it."""
    x, y = np.meshgrid(np.linspace(-0.5, 0.5, n), np.linspace(-0.5, 0.5, n))
    up = planes[planes[:, 2] > 1e-3]
    z = (up[:, 3] - x[..., None] * up[:, 0] - y[..., None] * up[:, 1]) / up[:, 2]
    side = planes[np.abs(planes[:, 2]) <= 1e-3]
    inside = (x[..., None] * side[:, 0] + y[..., None] * side[:, 1] <= side[:, 3]).all(axis=-1)
    return np.where(inside[..., None], up[np.argmin(z, axis=-1), :3], 0.0)


def test_every_kind_has_a_cut_of_its_own():
    """Colour is never the only sign: any two of them differ in how their facets lie, before and behind."""
    assert len({s.cut for s in a.STONES.values()}) == len(L.KINDS) == len({s.name for s in a.STONES.values()})
    faces = {k: _look_of(gems.CUTS[s.cut]().planes) for k, s in a.STONES.items()}
    backs = {k: _look_of(gems.CUTS[s.cut]().planes * (1, 1, -1, 1)) for k, s in a.STONES.items()}   # (what you see through the front)
    for one, two in itertools.combinations(L.KINDS, 2):
        front, back = (np.linalg.norm(side[one] - side[two], axis=-1).mean() for side in (faces, backs))
        assert front > 0.11 and back > 0.13, (one, two, front, back)


@pytest.mark.parametrize("kind", L.KINDS)
def test_stones_sit_in_their_settings_and_settings_close_up_to_each_other(kind):
    cut = a.STONES[kind].cut
    collar, hollow, stone = st.collar(cut), st.hollow(cut), gems.CUTS[cut]().mesh()
    for name, data in (("collar", collar), ("hollow", hollow), ("pin", st.pin())):
        _sound(data, name)
    p = np.asarray(collar.positions)
    assert 0.495 < np.abs(p[:, :2]).max() <= 0.5, "a setting fills its cell and stays in it"
    assert np.abs(np.asarray(hollow.positions)[:, :2]).max() <= 0.5
    # looking straight at it, no gap between a stone and the metal round it
    turn = np.linspace(0, math.tau, 48, endpoint=False)
    q = np.asarray(stone.positions)
    inner = p[p[:, 2] < -0.05]
    inner = inner[np.abs(inner[:, :2]).max(axis=1) < 0.47]
    for t in turn:
        way = np.array((math.cos(t), math.sin(t)))
        near = np.abs(np.arctan2(inner[:, 1], inner[:, 0]) - math.atan2(way[1], way[0])) < 0.10
        if near.any():
            assert (q[:, :2] @ way).max() > (inner[near][:, :2] @ way).min() - 0.012, (kind, t)


def test_pins_join_the_cells_of_a_piece_and_no_others():
    r, stones = Recorder(), st.Stones.__new__(st.Stones)
    stones.gold, stones.pin, stones.metal = (1.0, 0.8, 0.4, 1.0), st.pin(), st.Material("setting")
    for kind, rot in itertools.product(L.KINDS, range(4)):
        r.calls.clear()
        cells = [(*a.at_cell(x, y), 0.02) for x, y in L.Piece(kind, rot, 3, 6).cells()]
        stones.draw_pins(r, cells)
        neighbours = sum(1 for p, q in itertools.combinations(cells, 2) if abs(math.dist(p, q) - a.CELL) < 1e-6)
        mats = r.calls[0][2]
        assert len(mats) == neighbours == (4 if kind == "O" else 3)
        for m in mats:                                                                         # each lies half-way between two of them
            x, y, _z = (np.append(np.asarray(st.pin().positions).mean(axis=0), 1.0) @ m.T)[:3]
            near = sorted(math.dist((x, y), c[:2]) for c in cells)[:2]
            assert np.allclose(near, a.CELL / 2, atol=2e-3)
    r.calls.clear()
    stones.draw_pins(r, [(*a.at_cell(1, 6), 0.0), (*a.at_cell(3, 6), 0.0)])
    assert not r.calls


# ---------------------------------------------------------------------------- the halls
def test_which_hall_the_game_is_in():
    """Thirty lines each, the last until the end; and Ultra has one of its own."""
    assert a.EACH * len(a.HALLS) == g.MARATHON_GOAL
    seen = [a.hall_of("Marathon", n) for n in range(g.MARATHON_GOAL + 5)]
    assert list(dict.fromkeys(seen)) == list(a.HALLS) and [seen.count(h) for h in a.HALLS[:-1]] == [30] * 4
    assert seen[29] == "dawn" and seen[30] == "noon" and seen[-1] == "stars"
    assert {a.hall_of("Ultra", n) for n in (0, 40, 400)} == {"eclipse"}
    assert set(by_id("blockfall").modes) == {"Marathon", "Ultra"} and set(ALL) == {*a.HALLS, "eclipse"} == set(hl.ROOMS)


def test_no_two_halls_are_alike():
    for field in ("name", "hour", "vista", "head"):
        assert len({getattr(k, field) for k in a.LOOKS.values()}) == len(ALL), field
    walls = {key: np.asarray(sf.skin(f"{key}.wall").colour, float)[..., :3].reshape(-1, 3).mean(axis=0) for key in ALL}
    lines = {key: wd.loop(wd.openings(look)["left"]) for key, look in a.LOOKS.items()}
    for one, two in itertools.combinations(ALL, 2):
        far = np.linalg.norm(walls[one] - walls[two])
        n = min(len(lines[one]), len(lines[two]))
        shape = np.abs(lines[one][np.linspace(0, len(lines[one]) - 1, n).astype(int)] - lines[two][np.linspace(0, len(lines[two]) - 1, n).astype(int)]).max()
        assert far > 12 or shape > 0.10, (one, two)
        assert shape > 0.02, (one, two)
    assert len(vs.VIEWS) == len(ALL) and sorted(k.vista for k in a.LOOKS.values()) == list(range(len(ALL)))


@pytest.mark.parametrize("key", ALL)
def test_every_shape_in_a_hall_is_sound(built, key):
    lamps, shell, own, sconces, crystals = built[key]
    for data, mat in (*shell, *own, *sconces):
        _sound(data, f"{key}: {mat.name}")
    for cut, places in crystals:
        _sound(cut.mesh(), key)
        assert len(places) and np.isfinite(places).all()
    assert len(lamps) > 6 and all(np.isfinite(p.at).all() and p.power > 0 for p in lamps)


@pytest.mark.parametrize("key", ALL)
def test_nothing_in_a_hall_stands_before_the_field_or_the_side_lights(built, key):
    """Not from the chair of a camera that sways, on any screen."""
    lamps, shell, own, sconces, crystals = built[key]
    p = [np.asarray(d.positions, float) for d, m in (*shell, *own, *sconces) if not m.shadow_only]
    p += [np.asarray(cut.mesh().positions, float) @ m[:3, :3].T + m[:3, 3] for cut, places in crystals for m in places]
    p = np.concatenate(p)
    p = p[(p[:, 2] > a.FACE + 0.06) & (p[:, 2] < a.AWAY - 1.0)]
    o = wd.openings(a.LOOKS[key])
    for sway in SWAYS:
        cam = a.camera(16 / 9, sway)
        q = p @ np.asarray(cam.view(), float)[:3, :3].T + np.asarray(cam.view(), float)[:3, 3]
        flat = np.asarray(cam.position, float)[:2] + q[:, :2] * (a.AWAY / -q[:, 2:3])                  # where it covers the window's plane
        for name in ("field", "held", "next"):
            low, high = (a.SILL, a.TOP) if name == "field" else (a.SILL + 0.45, 5.1)
            half = a.SIDE if name == "field" else a.LANCET_HALF
            hides = (np.abs(flat[:, 0] - o[name].x) < half) & (flat[:, 1] > low) & (flat[:, 1] < high)
            assert not hides.any(), (name, sway, p[hides][:3])


def test_no_screen_sees_the_end_of_a_hall():
    """The widest one looks along the side walls to where they are still there, and a tall one never over the end wall."""
    for aspect in ASPECTS:
        half = max((a.TOP + a.OVER - a.SILL + a.UNDER) / 2, a.NARROW / aspect)
        edge = half * aspect
        if edge > a.WALL:
            meets = a.AWAY * (1 - a.WALL / edge)
            assert meets < a.LONG - hl.BAY, aspect
        assert (a.SILL - a.UNDER + a.TOP + a.OVER) / 2 + half < hl.HIGH, aspect


@pytest.mark.parametrize("key", ALL)
def test_the_hall_has_lamps_and_only_wide_screens_pay_for_the_far_ones(built, key):
    hall = hl.Hall.__new__(hl.Hall)
    hall.look, hall.lamps = a.LOOKS[key], built[key][0]
    usual, wide = hall.lights(), hall.lights(32 / 9)
    assert 2 <= len(usual) < len(wide) <= 24
    assert sum(p.power for p in hall.lamps if not p.far) * 3.45 * hall.look.lamp[1] * 0.5 < sum(i.intensity for i in usual) < 60


@pytest.mark.parametrize("name", sorted(sf.SKINS))
def test_every_surface_can_be_laid_side_by_side(name):
    """What is painted goes on where it ends, and it is neither one flat colour nor one flat sheen."""
    s = sf.skin(name)
    c = np.asarray(s.colour, float)[..., :3]
    assert np.asarray(s.colour).dtype == np.uint8 and np.isfinite(c).all()
    for axis in (0, 1):
        step = np.abs(np.diff(c, axis=axis)).mean(axis=(1 - axis, 2))
        seam = np.abs(np.take(c, 0, axis) - np.take(c, -1, axis)).mean()
        assert seam < np.percentile(step, 99.5) * 1.6 + 2.0, (name, axis, seam)
    assert (c @ LUMA).std() > 1.5
    n = np.asarray(s.normal, float)[..., :3] / 127.5 - 1
    assert np.abs(np.linalg.norm(n, axis=-1) - 1).max() < 0.05 and n[..., 2].min() > 0.0


def test_the_smoked_glass_and_the_dial_are_painted_the_same_every_time():
    for look in a.LOOKS.values():
        one, two = wd.field_picture(look), wd.field_picture(look)
        assert all(np.array_equal(one[k], two[k]) for k in one)
        dial = wd.dial_picture(look)
        assert np.isfinite(dial).all() and dial.min() >= 0 and dial.max() > 0.3                # (a number below nothing once flooded a whole hall with white)


@pytest.mark.parametrize("key", ALL)
def test_the_dial_shows_the_hour_of_its_hall(key):
    """Its hands are the only dark there is half-way from the middle to a mark: they are where the clock says."""
    look = a.LOOKS[key]
    hours, minutes = look.clock
    assert 1 <= hours <= 12 and 0 <= minutes < 60
    px = 512
    dial = wd.dial_picture(look, px).sum(axis=2)
    turn = np.arange(720) / 720
    for far, hands in ((0.26, {(hours % 12 + minutes / 60) / 12, minutes / 60}), (0.55, {minutes / 60})):
        x, y = np.sin(turn * math.tau) * far, np.cos(turn * math.tau) * far
        ring = dial[((0.5 - y / wd.WIDE) * px).astype(int), ((0.5 + x / wd.WIDE) * px).astype(int)]
        for hand in hands:
            assert ring[int(round(hand * 720)) % 720] < 0.05 * np.median(ring), (key, far, hand)
    # and every hour has the colour of a stone, all seven of them
    assert len(wd.HOURS) == 12 and set(wd.HOURS) == set(L.KINDS)


def test_an_hourglass_and_a_shelf_of_books_are_sound():
    """The sand stays in its glass however much of it has run, and no book sticks out of its shelf."""
    kit = hl.Kit(None, "eclipse")
    parts = hl.hourglass(kit, 0.0, 0.0, [])
    glass = next(np.asarray(d.positions, float) for d, m in parts if m.name == "an hourglass")
    order = np.argsort(glass[:, 1])
    wide = np.hypot(glass[order, 0], glass[order, 2])
    for d, m in parts:
        _sound(d, m.name)
    above = []
    for left in (0.0, 0.02, 0.3, 0.55, 0.98, 1.0):
        d = hl.sand(left)
        _sound(d, f"sand at {left}")
        p = np.asarray(d.positions, float)
        above.append(p[:, 1].max())
        assert (np.hypot(p[:, 0], p[:, 2]) < np.interp(p[:, 1], glass[order, 1], wide) + 1e-3).all(), left
        assert glass[:, 1].min() < p[:, 1].min() and p[:, 1].max() < glass[:, 1].max()
    assert above[1:] == sorted(above[1:]) and above[-1] > above[1] + 0.2, "the less time there is, the lower it stands"
    hl.ROOMS["eclipse"][0](kit, [])
    assert len(kit.glasses) == 2 and all(abs(x) > a.LANCET + a.LANCET_HALF for x, _z in kit.glasses)
    row = hl.books(np.random.default_rng(3), -0.8, 0.8, 1.0, 0.3, 0.1)
    p = np.asarray(row.positions, float)
    assert np.abs(p[:, 0]).max() < 0.8 + 1e-6 and p[:, 1].min() == pytest.approx(1.0) and p[:, 1].max() < 1.3 and p[:, 2].max() <= 0.1 + 1e-6
    assert len(p) > 16 * 15
    _sound(row, "books")


# ---------------------------------------------------------------------------- the scenes of the target picture
@pytest.fixture(scope="module")
def target():
    demos = Path(__file__).resolve().parents[1] / "tools" / "demos"
    sys.path.insert(0, str(demos))
    try:
        spec = importlib.util.spec_from_file_location("blockfall_target", demos / "blockfall_target.py")
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
        yield mod
    finally:
        sys.path.remove(str(demos))


def _scene(target, key):
    before = random.getstate()
    try:
        t = target.Target.__new__(target.Target)
        t._hall, t.hands, t.hall = lambda _h: None, target.Hands(), target.SCENES[key]["hall"]
        t._open(key)
    finally:
        random.setstate(before)
    return t


def test_the_target_scenes_are_played_by_the_games_own_rules(target):
    for key, scene in target.SCENES.items():
        t = _scene(target, key)
        lying = {(x, y - L.HIDDEN): v for y, row in enumerate(t.game.grid) for x, v in enumerate(row) if v}
        hand, ghost = ([(x, y - L.HIDDEN) for x, y in t.game.piece.cells(y=at)] for at in (t.game.piece.y, t.game.ghost_y)) if t.game.piece else ([], [])
        assert t.game.lines == scene["lines"] and t.game.level == 1 + scene["lines"] // 10
        assert (len(lying) + (4 if t.game.state == "play" else 0)) % 2 == 0 and all(0 <= x < L.COLS and 0 <= y < L.VISIBLE for x, y in lying)
        if key not in ("clear", "empty"):
            assert len(lying) >= 40 and len(set(lying.values())) >= 6 and len(hand) == len(ghost) == 4, key
            assert not {*hand, *ghost} & set(lying), key
        if key != "eclipse":
            assert a.hall_of("Marathon", scene["lines"]) == scene["hall"], key
    dawn = _scene(target, "dawn").game
    grid = [row[:] for row in dawn.grid]
    for x, y in dawn.piece.cells():
        grid[y + dawn.ghost_y - dawn.piece.y][x] = 1
    assert dawn.piece.kind == "I" and sum(all(row) for row in grid) == 4, "the target picture: a long one on its way to four rows at once"
    assert len(_scene(target, "clear").game.clear_rows) == 4 and target.SCENES["high"]["tall"] == 15


# ---------------------------------------------------------------------------- drawn
SIZE = (960, 540)
ROWS, GHOSTS = (1, 9, 17), (4, 12, 19)                                                         # visible rows with all seven stones, and with their empty settings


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
    r.ssao_radius, r.ssao_strength, r.shadow_near, r.shadow_distance = 0.22, 1.2, 3.0, 13.6
    frame, shots = Frame(ctx, SIZE), {}

    def shot(key, full=True):
        """A hall with every kind at three heights and its empty setting at three more; or with nothing in its window."""
        if (key, full) in shots:
            return shots[key, full]
        look = a.LOOKS[key]
        parts = env, hall, glass, stones, light, outside = (a.environment(ctx, key), hl.Hall(ctx, key), wd.Glass(ctx, look), st.Stones(ctx, look), wd.Light(ctx, look), vs.Vista(ctx, key))
        frame.post.update(**{**a.POST, **look.post})
        for filled in (True, False):
            cells = {(c, y): k for y in ROWS for c, k in enumerate(L.KINDS)} if filled else {}
            light.show(cells)
            r.reflection_plane, r.dust, r.beams, r.backdrop = 0.0, look.haze, look.beams, None
            r.begin(a.camera(SIZE[0] / SIZE[1]), env, lights=hall.lights(1.0), time=1.0)
            r.backdrop, r.stain = outside, light.stain
            hall.draw(r)
            glass.draw(r)
            if filled:
                stones.draw(r, {k: [(*a.at_cell(c, y + L.HIDDEN), 0.0) for y in ROWS] for c, k in enumerate(L.KINDS)})
                for c, k in enumerate(L.KINDS):
                    stones.draw_ghost(r, k, [(*a.at_cell(c, y + L.HIDDEN), -0.02) for y in GHOSTS])
            frame.begin()
            r.render(frame)
            frame.end(win.screen)
            assert ctx.error == "GL_NO_ERROR"
            d = np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3) / 255.0
            shots[key, filled] = np.where(d <= 0.04045, d / 12.92, ((d + 0.055) / 1.055) ** 2.4)               # (light, not numbers)
        r.stain = r.backdrop = None
        for p in parts:
            p.release()
        assert ctx.error == "GL_NO_ERROR"
        return shots[key, full]

    return shot


def _cell(img, col, row, share=0.5):
    """The pixels of one visible cell, or of the middle ``share`` of it."""
    x, y = a.at_cell(col, row + L.HIDDEN)
    cam, aspect, h = a.camera(SIZE[0] / SIZE[1]), SIZE[0] / SIZE[1], a.CELL * share
    (left, low), (right, top) = (a.on_screen(cam, aspect, x + s * h, y + s * h) for s in (-1, 1))
    return img[round(top * SIZE[1]):round(low * SIZE[1]) + 1, round(left * SIZE[0]):round(right * SIZE[0]) + 1]


def _contrast(one, two):
    return (one + 0.05) / (two + 0.05)


@pytest.mark.parametrize("key", ALL)
def test_every_stone_and_every_empty_setting_stands_out(stage, key):
    """Against the brightest cell of the glass, not against the usual one: at dawn as well as among the stars."""
    img = stage(key) @ LUMA
    field = max(_cell(img, c, y).mean() for c in (7, 8, 9) for y in range(L.VISIBLE))
    assert field < 0.03, "smoked glass is dark, whatever is behind it"
    for c, kind in enumerate(L.KINDS):
        stone = min(_cell(img, c, y, 0.36).mean() for y in ROWS)
        line = [np.sort(_cell(img, c, y).ravel()) for y in GHOSTS]
        ghost = min(v[-len(v) // 5:].mean() for v in line)
        assert _contrast(stone, field) > 2.7 and _contrast(ghost, field) > 2.7, (key, kind, _contrast(stone, field), _contrast(ghost, field))


@pytest.mark.parametrize("key", ALL)
def test_a_full_place_and_an_empty_one_are_never_mistaken(stage, key):
    """A stone is bright in its middle, an empty setting only at its rim."""
    img = stage(key) @ LUMA
    for c, kind in enumerate(L.KINDS):
        stone = min(_cell(img, c, y, 0.22).mean() for y in ROWS)
        ghost = max(_cell(img, c, y, 0.22).mean() for y in GHOSTS)
        assert _contrast(stone, ghost) > 2.0, (key, kind)


@pytest.mark.parametrize("key", ALL)
def test_kinds_keep_their_colours_in_every_light(stage, key):
    img = stage(key)
    seen = {k: np.mean([_cell(img, c, y, 0.36).reshape(-1, 3).mean(axis=0) for y in ROWS], axis=0) for c, k in enumerate(L.KINDS)}
    most = {"Z": 0, "L": 0, "S": 1, "I": 2, "J": 2, "T": 2}
    for kind, channel in most.items():
        assert np.argmax(seen[kind]) == channel, (key, kind, seen[kind])
    assert min(seen["O"][:2]) > 2.5 * seen["O"][2], (key, seen["O"])
    share = lambda kind, one, other: seen[kind][one] / seen[kind][other]  # noqa: E731
    assert share("O", 1, 0) > 1.5 * share("L", 1, 0) > 2.0 * share("Z", 1, 0), "yellow, orange, red"
    assert share("T", 0, 2) > 1.5 * share("J", 0, 2) and share("I", 1, 2) > 1.5 * share("J", 1, 2), "violet, blue, sea-green"


@pytest.mark.parametrize("key", ALL)
def test_the_stones_throw_their_light_into_the_hall(stage, key):
    """On the floor and the steps before the window there is more colour with stones in it than without."""
    full, bare = stage(key), stage(key, full=False)
    cam, aspect = a.camera(SIZE[0] / SIZE[1]), SIZE[0] / SIZE[1]
    top = round(a.on_screen(cam, aspect, 0, 0.0, 0.8)[1] * SIZE[1])
    more = (full - bare)[top:]
    colourful = more.max(axis=2) - more.min(axis=2)
    assert (colourful > 0.012).mean() > 0.02, (key, (colourful > 0.012).mean())
    assert np.linalg.norm(more[colourful > 0.012].max(axis=0)) > 0.03


@pytest.mark.parametrize("key", ALL)
def test_no_hall_is_too_dark_or_burnt_out(stage, key):
    img = stage(key)
    look = np.where(img <= 0.0031308, img * 12.92, 1.055 * np.maximum(img, 1e-9) ** (1 / 2.4) - 0.055) * 255
    assert 16 < (look @ LUMA).mean() < 150 and np.percentile(look @ LUMA, 99) > 110
    assert (look.min(axis=2) > 252).mean() < 0.03


def test_the_light_picture_is_the_field_seen_from_the_sun(stage):
    """Each stone colours the light of its own cell, a full row lets more through, and what is empty holds nearly all of it back."""
    from arcadium.engine import Window

    win = Window((64, 36), headless=True)
    light = wd.Light(win.ctx, a.LOOKS["dawn"])
    try:
        w, h = light.size
        read = lambda: np.frombuffer(light.stain.texture.read(), np.float16).reshape(h, w, 3)[::-1].astype(float)  # noqa: E731
        spot = lambda pic, c, y: pic[int(h - (a.at_cell(c, y + L.HIDDEN)[1] - wd.LOW) * wd.PER), int((a.at_cell(c, y + L.HIDDEN)[0] + wd.ACROSS) * wd.PER)]  # noqa: E731
        light.show({(0, 0): "Z", (9, 19): "S", (4, 10): "J"})
        pic = read()
        assert np.argmax(spot(pic, 0, 0)) == 0 and np.argmax(spot(pic, 9, 19)) == 1 and np.argmax(spot(pic, 4, 10)) == 2
        empty = spot(pic, 5, 10)
        assert empty.max() < 0.05 and spot(pic, 4, 10).max() > 1.0
        assert pic[h // 2, int((a.CLEAR + wd.ACROSS) * wd.PER)].min() > 0.4, "the outermost openings are clear"
        light.show({(0, 0): "Z", (9, 19): "S", (4, 10): "J"}, {10: 3.0})
        bright = read()
        assert spot(bright, 4, 10).min() > 2.0 and np.allclose(spot(bright, 9, 19), spot(pic, 9, 19))
        light.show({})
        assert np.allclose(read()[light.row0:light.row0 + 160, light.col0:light.col0 + 80], empty, atol=1e-3)
    finally:
        light.release()
    assert win.ctx.error == "GL_NO_ERROR"
