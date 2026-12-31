"""The art of the Serpent remake: the floor and its camera, the way the serpent lies, its skin and head, what it eats, and the three houses.
What only shows in a picture is looked at in one."""

import ast
import math
from pathlib import Path

import numpy as np
import pytest

from arcadium.engine import mesh
from arcadium.games.serpent import art3d, fruit3d, houses3d, plants3d, serpent3d
from arcadium.games.serpent import surfaces3d as sf
from arcadium.games.serpent.layouts import COLS, LAYOUTS, ROWS

SHAPES = {"32:9": 32 / 9, "16:9": 16 / 9, "4:3": 4 / 3, "1:1": 1.0, "9:16": 9 / 16}
CORNER = [(9 - i, 5) for i in range(5)] + [(5, 5 + i) for i in range(1, 6)] + [(5 + i, 10) for i in range(1, 5)]


@pytest.fixture(scope="module")
def ctx():
    moderngl = pytest.importorskip("moderngl")
    try:
        c = moderngl.create_standalone_context(require=430, backend="egl")
    except Exception as e:  # noqa: BLE001 - whatever is wrong with it, there is no OpenGL here
        pytest.skip(f"no OpenGL here: {e}")
    yield c
    c.release()


def _sound(data, name=""):
    """A mesh that can be drawn: finite, with unit normals that point the way its triangles face, and nothing out of range."""
    p, n, i = np.asarray(data.positions), np.asarray(data.normals), np.asarray(data.indices)
    assert len(i) and len(i) % 3 == 0 and i.max() < len(p), name
    assert np.isfinite(p).all() and np.isfinite(n).all() and np.isfinite(data.uvs).all() and np.isfinite(data.tangents).all(), name
    assert np.abs(np.linalg.norm(n, axis=1) - 1).max() < 1e-3, name
    faces = mesh.flat_normals(p, i)
    assert ((faces * n).sum(axis=1) > -0.05).mean() > 0.97, f"{name}: its normals look the other way"


# ---------------------------------------------------------------------------- the floor
def test_a_cell_is_where_the_rules_have_it():
    xs = [art3d.at_cell(c, 0)[0] for c in range(COLS)]
    zs = [art3d.at_cell(0, r)[1] for r in range(ROWS)]
    assert np.allclose(np.diff(xs), art3d.CELL) and np.allclose(np.diff(zs), art3d.CELL)
    assert abs(xs[0] + xs[-1]) < 1e-9 and abs(zs[0] + zs[-1]) < 1e-9 and xs[0] - art3d.CELL / 2 == -art3d.WIDE and zs[0] - art3d.CELL / 2 == -art3d.DEEP


@pytest.mark.parametrize("name", SHAPES)
def test_every_window_shows_the_whole_floor_and_its_edge(name):
    a, cam = SHAPES[name], art3d.camera(SHAPES[name])
    for sx in (-1, 1):
        for sz in (-1, 1):
            x, y = art3d.on_screen(cam, a, sx * (art3d.WIDE + art3d.KERB), art3d.RISE, sz * (art3d.DEEP + art3d.KERB))
            assert 0.0 < x < 1.0 and 0.0 < y < 1.0, (sx, sz)
    # there is room for the numbers above it, and none is wasted
    if a > 1.7:
        assert art3d.on_screen(cam, a, 0.0, 0.0, -art3d.DEEP)[1] > 0.14
        assert art3d.on_screen(cam, a, 0.0, 0.0, art3d.DEEP)[1] > 0.88


@pytest.mark.parametrize("name", SHAPES)
def test_the_floor_stays_where_it_is_when_the_camera_moves(name):
    a = SHAPES[name]
    for x, z in ((0, 0), (3, 2), (-3.4, -2.2)):
        still = art3d.on_screen(art3d.camera(a), a, x, 0.0, z)
        moved = art3d.on_screen(art3d.camera(a, (0.12, 0.06)), a, x, 0.0, z)
        assert math.dist(still, moved) < 0.004, (x, z)
    top = [art3d.on_screen(art3d.camera(a, s), a, 0, 1.0, 0) for s in ((0, 0), (0.12, 0))]
    assert abs(top[0][0] - top[1][0]) > 2e-4, "but what stands up moves against it"


def test_rows_are_level_and_cells_never_get_too_small():
    cam = art3d.camera()
    for row in (0, ROWS // 2, ROWS - 1):
        z = art3d.at_cell(0, row)[1]
        (x0, y0), (x1, y1) = (art3d.on_screen(cam, 16 / 9, s * art3d.WIDE, 0.0, z) for s in (-1, 1))
        assert abs(y0 - y1) < 1e-6 and (x1 - x0) * 1920 / COLS > 47, "a cell is at least 47 pixels wide at 1080p"


# ---------------------------------------------------------------------------- the way it lies
def test_the_head_is_exactly_where_the_rules_have_it():
    for k in np.linspace(0, 0.999, 9):
        at, _way = serpent3d.spine(CORNER, [1 - k], 1 - k)
        a, b = np.array(CORNER[1], float), np.array(CORNER[0], float)
        assert np.allclose(at[0], a + (b - a) * k)


def test_the_body_never_leaves_the_cells_it_goes_through():
    u = np.linspace(0, len(CORNER) - 1, 400)
    at, way = serpent3d.spine(CORNER, u)
    assert {(round(x), round(y)) for x, y in at} <= set(CORNER)
    assert np.abs(np.linalg.norm(way, axis=1) - 1).max() < 1e-9
    # its corners are round: nowhere does it turn by more than a little from one place to the next
    turn = np.degrees(np.arccos(np.clip((way[60:-1] * way[61:]).sum(axis=1), -1, 1)))
    assert turn.max() < 14


def _run(steps, wrap=False):
    """The rules' own bookkeeping for a serpent of six cells: what ``lying`` gets, step by step."""
    body, left = [(9 - i, 5) for i in range(6)], [(3, 5), (3, 6), (3, 7)]
    for dx, dy in steps:
        yield body, left
        left = [body[-1], *left]
        new = body[0][0] + dx, body[0][1] + dy
        body = [(new[0] % COLS, new[1] % ROWS) if wrap else new, *body[:-1]]
    yield body, left


@pytest.mark.parametrize("wrap", [False, True])
def test_nothing_jumps_from_one_step_to_the_next(wrap):
    """The end of a step and the beginning of the next one are the same picture, also when it turns, and where the floor has no edge."""
    steps = [(1, 0), (1, 0), (0, 1), (0, 1), (1, 0), (0, -1), (0, -1), (-1, 0), (0, -1), (0, -1), (1, 0), (1, 0), (1, 0), (1, 0), (1, 0)] if not wrap else [(0, -1)] * 9 + [(-1, 0)] * 12 + [(0, 1)] * 9
    states, seen = list(_run(steps, wrap)), 0
    size = np.array((COLS, ROWS))
    for one, two in zip(states[:-1], states[1:], strict=True):
        ends = []
        for state, k in ((one, 1.0), (two, 0.0)):
            cells, begin, end = serpent3d.lying(*state, k)
            u = np.linspace(begin, end, 40)
            at, _w = serpent3d.spine(cells, u, begin)
            ends.append((at - size * np.floor((at[0] + 0.5) / size), end - begin))
        assert np.abs(ends[0][0] - ends[1][0]).max() < 1e-6 and abs(ends[0][1] - ends[1][1]) < 1e-9
        seen += 1
    assert seen == len(steps)


def test_beyond_an_open_edge_it_goes_on_and_is_drawn_on_both_sides():
    cells, begin, end = serpent3d.lying([(1, 4), (0, 4), (27, 4), (26, 4), (25, 4)], [(24, 4)], 0.5)
    assert np.allclose(np.diff(cells[:, 0]), -1) and cells[-1, 0] == -4, "one way, without a gap"
    boards = serpent3d.boards(serpent3d.spine(cells, np.linspace(begin, end, 30), begin)[0])
    assert sorted(boards) == [(0, 0), (COLS, 0)]
    assert serpent3d.boards(np.array([(3.0, 4.0), (9.0, 17.2)])) == [(0, 0)]


def test_it_swims_on_the_floor_and_is_gone_beyond_the_rope():
    inside = [(c, r) for c in range(1, COLS - 1) for r in range(1, ROWS - 1)]
    assert art3d.dive(inside).min() > -0.10, "the bottom of the basin is no deeper"
    out = art3d.dive([(-2.6, 5), (COLS + 1.6, 5), (4, -2.6), (4, ROWS + 1.6)])
    assert out.max() < -houses3d.MURKY + 2 * serpent3d.THICK - 0.02 and houses3d.MURKY > houses3d.SHALLOW


def test_its_bends_stay_where_they_are_on_the_floor():
    """As it goes on, every part of its body comes past where the part before it was."""
    line = [(9 - i, 5) for i in range(9)]
    now = serpent3d.body(line, 0.0, 7.5, 0.0, steps=10)
    then = serpent3d.body([(10, 5), *line], 1.0, 8.5, 1.0, steps=11)
    assert np.abs(np.asarray(now.positions) - np.asarray(then.positions)).max() < 1e-5


@pytest.mark.parametrize("long", [1.0, 2.2, 6.0, 40.0])
def test_its_body_is_a_sound_mesh_at_any_length(long):
    cells = [(20 - i, 5) for i in range(18)] + [(3, 5 + i) for i in range(1, 11)] + [(3 + i, 15) for i in range(1, 16)]
    data = serpent3d.body(cells, 0.3, 0.3 + long, 0.0, 7, None, [(2.0, 0.3)])
    _sound(data, long)
    p = np.asarray(data.positions)
    assert -0.02 < p[:, 1].min() < 0.03 and p[:, 1].max() < 0.26, "it lies on the floor"
    assert ((np.asarray(data.tangents)[:, :3] * np.asarray(data.normals)).sum(axis=1) < 0.35).all()


def test_it_is_thickest_in_the_middle_and_ends_in_a_point():
    d = np.linspace(0, 12, 60)
    g = serpent3d.girth(d, 12.0)
    assert g[0] < 0.7 and g[20:36].min() > 0.99 and g[-1] < 0.06 and (np.diff(g[40:]) <= 0).all()


def test_it_is_closed_in_front_when_its_head_is_gone():
    whole = np.asarray(serpent3d.body(CORNER, serpent3d.BEHIND, 6.0).positions).reshape(-1, serpent3d.SIDES + 1, 3)
    rest = np.asarray(serpent3d.body(CORNER, 2.0, 6.0).positions).reshape(-1, serpent3d.SIDES + 1, 3)
    assert np.ptp(whole[0], axis=0).max() > 0.05 and np.ptp(rest[0], axis=0).max() < 1e-6
    _sound(serpent3d.body(CORNER, 2.0, 6.0))


def test_what_it_has_swallowed_shows():
    line = [(20 - i, 5) for i in range(14)]
    plain, full = (np.asarray(serpent3d.body(line, 0, 12, 0, 3, None, lumps).positions) for lumps in ((), [(5.0, 0.34)]))
    more = np.abs(full - plain).max(axis=1).reshape(-1, serpent3d.SIDES + 1).max(axis=1)
    assert 38 <= int(more.argmax()) <= 42 and more.max() > 0.02 and more[-8:].max() < 1e-6


def test_its_head_is_sound_and_its_eyes_sit_in_it():
    _sound(serpent3d.skull(), "skull")
    _sound(serpent3d.tongue(), "tongue")
    p = np.asarray(serpent3d.skull().positions) / art3d.CELL
    assert abs(p[:, 0].max() + p[:, 0].min()) < 0.02 and p[:, 2].max() > 0.6 and p[:, 1].min() > -0.01
    x, y, z, r = serpent3d.EYE
    near = np.linalg.norm(p - (x, y, z), axis=1).min()
    assert near < r, "an eye is set into the head, and not floating beside it"


def test_an_eye_looks_where_it_is_told_to():
    for way in ((1, 0.4, 0.2), (-0.6, 0.5, 1.0), (0, 0.2, -1)):
        m = serpent3d.look_along(way)
        assert np.allclose(m[:3, :3] @ (-1, 0, 0), np.array(way) / np.linalg.norm(way), atol=1e-6) and np.linalg.det(m[:3, :3]) > 0.99


# ---------------------------------------------------------------------------- its skin
@pytest.mark.parametrize("house", art3d.HOUSES)
def test_every_scale_has_one_colour_and_the_skin_repeats(house):
    s = sf.scales(art3d.LOOKS[house].coat, 256)
    assert s.colour.shape == (256, 256, 4) and (s.glow is not None) == (art3d.LOOKS[house].coat.power > 0)
    c = s.colour[..., :3].astype(int)
    rows = np.abs(np.diff(c, axis=0)).mean(axis=(1, 2))
    assert np.abs(c[0] - c[-1]).mean() <= rows.max() + 1, "where the pattern begins again nothing shows"


def _light(rgb):
    v = np.asarray(rgb, float) / 255
    v = np.where(v <= 0.04045, v / 12.92, ((v + 0.055) / 1.055) ** 2.4)
    return float(v @ (0.2126, 0.7152, 0.0722))


def test_a_serpent_stands_out_from_its_floor():
    """By how bright it is, not by its colour alone: its pattern is far lighter or darker than its sides."""
    for house in art3d.HOUSES:
        coat = art3d.LOOKS[house].coat
        a, b = _light(coat.edge), _light(coat.back)
        assert (max(a, b) + 0.05) / (min(a, b) + 0.05) > 4.5, house


# ---------------------------------------------------------------------------- what it eats
@pytest.mark.parametrize("kind", fruit3d.MAKE)
def test_every_fruit_is_sound_and_fits_its_cell(kind):
    parts = fruit3d.MAKE[kind]()
    everything = mesh.merge(parts.values())
    for name, data in parts.items():
        _sound(data, f"{kind}: {name}")
    lo, hi = everything.bounds()
    # 1.1 times as big as it is made, and leaves may hang over a little
    assert max(hi[0] - lo[0], hi[2] - lo[2]) * 1.1 < 1.35 * art3d.CELL and 0.12 < hi[1] < 0.30 and lo[1] > -0.03
    assert kind in fruit3d.LIGHT


def test_no_two_fruits_have_the_same_outline():
    """Seen from the camera, as black shapes: whoever can't tell their colours apart still knows them."""
    pic = {}
    up = np.array((0.0, math.cos(art3d.PITCH), -math.sin(art3d.PITCH)))
    for kind, make in fruit3d.MAKE.items():
        d = mesh.merge(make().values())
        p, tri = np.asarray(d.positions, float), np.asarray(d.indices).reshape(-1, 3)
        rng = np.random.default_rng(1)
        a, b = rng.random((2, len(tri), 40))
        a, b = np.where(a + b > 1, 1 - a, a), np.where(a + b > 1, 1 - b, b)
        q = p[tri[:, 0], None] * (1 - a - b)[..., None] + p[tri[:, 1], None] * a[..., None] + p[tri[:, 2], None] * b[..., None]
        q = q.reshape(-1, 3)
        x, y = q[:, 0], q @ up
        grid = np.zeros((26, 26), bool)
        i, j = ((x / 0.32 + 0.5) * 26).astype(int), ((y / 0.32 + 0.35) * 26).astype(int)
        ok = (i >= 0) & (i < 26) & (j >= 0) & (j < 26)
        grid[j[ok], i[ok]] = True
        pic[kind] = grid
    kinds = list(pic)
    for n, one in enumerate(kinds):
        for two in kinds[n + 1:]:
            both, either = (pic[one] & pic[two]).sum(), (pic[one] | pic[two]).sum()
            assert both / either < 0.86, (one, two)


# ---------------------------------------------------------------------------- what grows
PLANTS = {"monstera": lambda: plants3d.monstera(1), "banana": lambda: plants3d.banana(2), "fern": lambda: plants3d.fern(3), "striped": lambda: plants3d.striped(4),
          "frond": plants3d.frond, "flower": lambda: plants3d.flower(5), "reeds": lambda: houses3d.reeds(1), "spike": lambda: houses3d.spike(1), "toadstools": lambda: houses3d.toadstools(1), "pot": houses3d.pot}


@pytest.mark.parametrize("name", PLANTS)
def test_every_plant_is_sound(name):
    for part, data in PLANTS[name]().items():
        _sound(data, f"{name}: {part}")
        assert len(data.indices) // 3 < 9000, "there are many of them"


@pytest.mark.parametrize("paint", [sf.monstera, sf.banana, sf.striped, sf.fern, sf.blade, sf.petal, sf.flap, sf.pad, sf.night_leaf, sf.night_petal])
def test_a_leaf_is_cut_out_of_its_picture(paint):
    s = paint(128)
    a = s.colour[..., 3]
    assert set(np.unique(a)) == {0, 255} and 0.08 < (a == 255).mean() < 0.95
    assert s.normal.shape[:2] == s.surface.shape[:2] == (128, 128)


def test_a_pot_is_as_wide_as_a_cell_and_hides_little_of_the_next():
    lo, hi = mesh.merge(houses3d.pot().values()).bounds()
    assert 0.90 * art3d.CELL < hi[0] - lo[0] < art3d.CELL and abs(hi[1] - houses3d.POT) < 0.01
    assert houses3d.POT / math.tan(art3d.PITCH) < 0.5 * art3d.CELL, "what lies behind a pot is still seen"


def test_every_pot_keeps_its_plant_and_all_kinds_are_used():
    for layout in LAYOUTS:
        kinds = [houses3d.Pots.kind(c) for c in sorted(layout)]
        assert kinds == [houses3d.Pots.kind(c) for c in sorted(layout)] and len(set(kinds)) == len(houses3d.Pots.KINDS)


# ---------------------------------------------------------------------------- the houses
def test_every_mode_has_a_house():
    from arcadium.games.base import by_id

    assert [art3d.house_of(m) for m in by_id("serpent").modes] == ["palm", "lily", "night"] and art3d.house_of(None) == "palm"
    for look in art3d.LOOKS.values():
        assert set(look.fruit) == set(fruit3d.KINDS)


def test_nothing_grows_on_the_floor():
    rng = np.random.default_rng(3)
    for near, far in ((0.2, 2.0), (0.6, 5.0)):
        spots = houses3d.scattered(rng, 60, near, far, 0.2)
        assert len(spots) > 40
        for x, z, off in spots:
            assert near <= off <= far and (abs(x) > art3d.WIDE + near * 0.7 or abs(z) > art3d.DEEP + near * 0.7)


def test_the_edge_is_where_the_rules_end():
    _sound(houses3d.kerb(np.random.default_rng(1)), "kerb")
    p = np.asarray(houses3d.kerb(np.random.default_rng(1)).positions)
    inside = (np.abs(p[:, 0]) < art3d.WIDE - 1e-4) & (np.abs(p[:, 2]) < art3d.DEEP - 1e-4)
    assert not inside.any()
    line, red, white = houses3d.rope()
    assert len(red) + len(white) == 2 * (COLS + ROWS), "a float for every cell along it"
    q = np.asarray(line.positions)
    assert not ((np.abs(q[:, 0]) < art3d.WIDE) & (np.abs(q[:, 2]) < art3d.DEEP)).any()


@pytest.mark.parametrize("house", art3d.HOUSES)
def test_what_polished_things_see(house):
    pic = art3d.surroundings(house)
    assert pic.shape == (256, 512, 3) and np.isfinite(pic).all() and pic.min() >= 0 and pic[:90].mean() > pic[170:].mean(), "it is brighter above"


@pytest.fixture(scope="module")
def pictures(ctx):
    """Each house with a serpent in it, once, small."""
    from arcadium.engine import Frame
    from arcadium.engine.renderer3d import Renderer3D

    size = (640, 360)
    frame, r = Frame(ctx, size), Renderer3D(ctx, size, shadow_size=1024, cascades=1)
    r.shadow_near, r.shadow_distance = 5.0, 30.0
    screen = ctx.framebuffer(color_attachments=[ctx.texture(size, 4)])
    out, keep = {}, []
    for key, look in art3d.LOOKS.items():
        house, snake, env = houses3d.House(ctx, key), serpent3d.Serpent(ctx, look.coat), art3d.environment(ctx, key, 16)
        fruit = fruit3d.Fruit(ctx, house.green)
        keep += [house, snake, env, fruit]
        frame.post.update(**{**art3d.POST, **look.post})
        for name in ("empty", "full"):
            r.reflection_plane = houses3d.LEVEL if key == "lily" else 0.0
            r.begin(art3d.camera(16 / 9), env, time=1.0)
            house.draw(r, 1.0)
            if name == "full":
                snake.pose([(18 - i, 8) for i in range(12)], 0.5, 10.5, 9, dive=art3d.dive if key == "lily" else None)
                snake.draw(r)
                fruit.draw(r, "mandarin", *art3d.at_cell(23, 8))
            frame.begin()
            r.render(frame)
            frame.end(screen)
            out[key, name] = np.frombuffer(screen.read(components=3), np.uint8).reshape(size[1], size[0], 3)[::-1].astype(int)
    assert ctx.error == "GL_NO_ERROR"
    yield out
    for thing in (*keep, r, frame, screen):
        thing.release()


def _spot(col, row, high=0.05):
    x, z = art3d.at_cell(col, row)
    u, v = art3d.on_screen(art3d.camera(16 / 9), 16 / 9, x, high, z)
    return int(u * 640), int(v * 360)


@pytest.mark.parametrize("house", art3d.HOUSES)
def test_the_serpent_is_seen_on_its_cells_and_nowhere_else(pictures, house):
    changed = np.abs(pictures[house, "full"] - pictures[house, "empty"]).sum(axis=2) > 40
    for col in range(11, 18):
        x, y = _spot(col, 8, 0.12)
        assert changed[y - 2:y + 3, x - 2:x + 3].mean() > 0.6, col
    x, y = _spot(23, 8, 0.10)
    assert changed[y - 2:y + 3, x - 2:x + 3].mean() > 0.6, "and so is the fruit"
    for col, row in ((13, 2), (4, 14), (25, 15)):
        x, y = _spot(col, row)
        assert not changed[y - 4:y + 5, x - 4:x + 5].any(), (col, row)


def test_the_houses_have_a_light_of_their_own(pictures):
    middle = {k: pictures[k, "empty"][120:300, 130:510].reshape(-1, 3).mean(axis=0) for k in art3d.HOUSES}
    assert middle["palm"][0] > middle["palm"][2] + 20, "warm"
    assert middle["lily"][1] > middle["lily"][0] + 40, "turquoise"
    assert middle["night"][2] > middle["night"][0] + 30, "moonlight"
    assert middle["palm"].mean() > 1.3 * middle["night"].mean()
    for k in art3d.HOUSES:
        assert (pictures[k, "empty"].min(axis=2) > 250).mean() < 0.01, "nothing is burnt out"


# ---------------------------------------------------------------------------- how it is made
def test_the_rules_need_no_engine():
    here = Path(art3d.__file__).parent
    for name in ("game.py", "layouts.py", "__init__.py"):
        for node in ast.walk(ast.parse((here / name).read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert "engine" not in (node.module or ""), name


def test_the_look_borrows_from_no_other_game():
    here = Path(art3d.__file__).parent
    for file in here.glob("*3d.py"):
        for node in ast.walk(ast.parse(file.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ImportFrom):
                assert not (node.level == 2 and node.module), f"{file.name} takes something from {node.module}"
