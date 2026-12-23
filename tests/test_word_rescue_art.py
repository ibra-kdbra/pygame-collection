"""Word Rescue's art for the engine remake: cut paper, six pages for the six kinds of word, the explorer on its ropes,
balloons and net, and a typewriter whose keys and tiles are where the camera shows them."""

import math
import random

import numpy as np
import pytest

from arcadium.engine import math3d as m3
from arcadium.engine import mesh
from arcadium.engine.text import font_data
from arcadium.games.word_rescue import art as classic
from arcadium.games.word_rescue import art3d as a
from arcadium.games.word_rescue import cast3d as c3
from arcadium.games.word_rescue import desk3d as d3
from arcadium.games.word_rescue import paper3d as p3
from arcadium.games.word_rescue import places3d as pl
from arcadium.games.word_rescue import words
from arcadium.games.word_rescue.game import SLOT


def _area(points) -> float:
    p = np.asarray([q[:2] for q in points], float)
    x, y = p[:, 0], p[:, 1]
    return 0.5 * float((x * np.roll(y, -1) - y * np.roll(x, -1)).sum())


def _volume(data) -> float:
    t = data.positions[data.indices.reshape(-1, 3)].astype(float)
    return float((t[:, 0] * np.cross(t[:, 1], t[:, 2])).sum() / 6)


def _bounds(pose, only=None):
    lo, hi = np.full(3, 99.0), np.full(3, -99.0)
    for part, _mat, m, _tint in pose:
        if only is not None and not any(part is q for q in only):
            continue
        p = part.positions @ m[:3, :3].T + m[:3, 3]
        lo, hi = np.minimum(lo, p.min(axis=0)), np.maximum(hi, p.max(axis=0))
    return lo, hi


@pytest.fixture(scope="module")
def pages():
    return {name: pl.build(name) for name in pl.PLACES}


# ---------------------------------------------------------------------------- shapes the engine gained
@pytest.mark.parametrize("outline", [p3.star(0, 0, 1.0), p3.rrect(0, 0, 2, 1, 0.2), p3.cloud(0, 0, 2, 0.7, 3), p3.blob(0, 0, 1, 0.8, 9, 0.15, 2),
                                     p3.grass(0, 1, 0, 0.5, 12, 4), p3.stroke([(0, 0), (0.5, 1), (1.5, 1.2)], 0.3, 0.1),
                                     p3.ground([(-1, 0.4), (0, 0.8), (1, 0.3)])],
                         ids=["star", "box", "cloud", "blob", "grass", "stroke", "ground"])
def test_an_outline_is_cut_whole(outline):
    pts = np.asarray([p[:2] for p in outline], float)
    if _area(pts) < 0:                                                 # ears are clipped counter-clockwise; extrude takes either way
        pts = pts[::-1]
    tri = np.asarray(mesh.triangulate(pts)).reshape(-1, 3)
    cut = sum(abs(_area(pts[t])) for t in tri)
    assert cut == pytest.approx(abs(_area(pts)), rel=1e-3)            # no overlap, no hole
    faces, edge = mesh.extrude(pts, 0.1, 0.01)
    body = mesh.merge([faces, edge])
    assert _volume(body) == pytest.approx(0.1 * abs(_area(pts)), rel=0.12)          # closed, the right way out, bevel aside
    assert faces.uvs.min() >= -1e-6 and faces.uvs.max() <= 1 + 1e-6


def test_a_sweep_is_a_round_rod_along_any_path():
    straight = mesh.sweep([(0, 0, 0), (0, 1, 0), (0, 3, 0)], 0.1, 24)
    assert _volume(straight) == pytest.approx(math.pi * 0.01 * 3, rel=0.03)
    a_ = np.linspace(0, math.tau, 48, endpoint=False)
    ring = mesh.sweep(np.stack([np.cos(a_), 0.2 * np.sin(3 * a_), np.sin(a_)], axis=1), 0.1, 16, closed=True)
    assert _volume(ring) > 0 and np.isfinite(ring.normals).all()
    # every vertex lies on the rod, the join included
    d = np.linalg.norm(ring.positions[:, None] - np.stack([np.cos(a_), 0.2 * np.sin(3 * a_), np.sin(a_)], axis=1)[None], axis=2).min(axis=1)
    assert d.max() < 0.12


def test_letters_can_be_painted_without_a_window():
    img = font_data("bold").paint("Ag", 120)
    assert img.ndim == 2 and img.min() >= 0 and img.max() == pytest.approx(1.0, abs=0.02)
    assert 0.1 < img.mean() < 0.6
    assert font_data("bold").paint("AgAg", 120).shape[1] > img.shape[1] * 1.8


# ---------------------------------------------------------------------------- the camera
@pytest.mark.parametrize("aspect", [16 / 9, 21 / 9, 4 / 3])
def test_the_explorers_plane_is_the_classic_window(aspect):
    cam = a.camera(aspect)
    vp = cam.projection(aspect) @ cam.view()
    scale = min(1.0, aspect / (16 / 9))                                # what 1280 x 720 becomes on this screen
    for p in ((0, 0, 0), (-6.4, 3.6, 0), (6.4, -3.6, 0), (2.0, -1.2, 1.6), (1.9, 1.1, -0.8), (-3.7, 2.0, -2.2)):
        q = vp @ [*p, 1.0]
        px, py = a.project(*p)
        x = 640 + q[0] / q[3] * 360 * aspect / scale
        y = 360 - q[1] / q[3] * 360 / scale
        assert (x, y) == pytest.approx((px, py), abs=0.05)
        assert a.unproject(px, py, p[2]) == pytest.approx(p[:2], abs=1e-6)


def test_uprights_stay_upright():
    for x in (-5, 0, 5):
        assert a.project(x, -2, -1.5)[0] == pytest.approx(a.project(x, 3, -1.5)[0])


# ---------------------------------------------------------------------------- the pages
def test_every_kind_of_word_has_its_page(pages):
    assert list(pages) == list(words.CATEGORIES)
    for name, page in pages.items():
        assert page.picture.shape[2] == 4 and page.back.shape[:2] == pl.BACK_PX[::-1] and page.floor.shape[:2] == pl.FLOOR_PX[::-1]
        assert page.back[..., :3].std() > 8, name                      # printed, not blank
        count = 0
        for layer in page.layers:
            for data in (layer.data, layer.glow):
                if data is not None:
                    count += data.vertex_count
                    assert np.isfinite(data.positions).all() and data.uvs.min() >= 0 and data.uvs.max() <= 1, (name, layer.name)
        assert 5000 < count < 40000, name


def test_pages_leave_room_for_the_explorer_and_the_net(pages):
    reach = 0.42                                                       # the net and the explorer's rucksack, front and back
    for name, page in pages.items():
        for layer in page.layers:
            p = np.concatenate([d.positions for d in (layer.data, layer.glow) if d is not None])
            z0, z1 = p[:, 2].min() + layer.z, p[:, 2].max() + layer.z
            assert z1 <= -reach or z0 >= reach, (name, layer.name)     # nothing stands where they are
            assert z0 > pl.BACK and z1 < pl.FRONT, (name, layer.name)  # and everything folds into the book
            assert np.abs(p[:, 0]).max() < pl.HALF + 0.35 and p[:, 1].max() < pl.TALL, (name, layer.name)
            if z0 > 0:
                assert p[:, 1].max() < 0.8, (name, layer.name)         # what stands in front hides no more than the boots


def test_only_layers_a_page_has_are_moved(pages):
    from arcadium.games.word_rescue.life3d import MOVES

    for name, page in pages.items():
        assert set(MOVES[name]) <= {layer.name for layer in page.layers}, name


def test_the_book_leaves_the_games_chance_alone():
    random.seed(9)
    before = random.getstate()
    one, two = pl.build("Travel"), pl.build("Travel")
    assert random.getstate() == before
    assert np.array_equal(one.picture, two.picture) and np.array_equal(one.back, two.back)


def test_patterns_print_on_paper():
    plain = p3.paint_cell(p3.Ink((200, 60, 60)))
    for pattern in ("dots", "stripes", "bands", "check", "waves", "scales", "planks", "bricks", "speckle"):
        img = p3.paint_cell(p3.Ink((200, 60, 60), pattern=pattern, print=(255, 255, 255)))
        assert img.shape == plain.shape and img.min() >= 0 and img.max() <= 255
        assert np.abs(img - plain).max() > 60, pattern


# ---------------------------------------------------------------------------- the explorer, balloons and net
def test_the_explorer_is_as_tall_as_it_says_and_hangs_by_both_hands():
    ex = c3.Explorer()
    assert set(ex.faces) == set(c3.MOODS)
    for mood in c3.MOODS:
        pose = ex.pose(mood, 0.3, still=True)
        ropes = [m for part, _mat, m, _t in pose if part is ex.line]
        hands = [m[:3, 3] for part, _mat, m, _t in pose if part is ex.hand]
        assert len(ropes) == len(hands) == 2
        for rope, hand in zip(ropes, hands, strict=True):
            assert np.allclose(rope[:3, 3], hand)                      # from the hand
            assert np.allclose((rope @ [0, 1, 0, 1])[:3], (0, c3.TALL + c3.KNOT_UP, 0), atol=1e-5)          # to the knot
        body = [part for part, _mat, _m, _t in pose if part is not ex.line]
        lo, hi = _bounds(pose, body)
        assert abs(lo[1]) < 0.04 and abs(hi[1] - c3.TALL) < 0.09, mood
        assert max(-lo[2], hi[2]) * 1.15 < 0.62


def test_kicking_legs_move_and_the_hat_does_not():
    ex = c3.Explorer()
    boots, hats = [], []
    for t in np.linspace(0, 0.5, 9):
        pose = ex.pose("scared", t, kick=1.0, still=True)
        boots.append(_bounds(pose, (ex.shoe,)))
        hats.append(_bounds(pose, (ex.crown,)))
    assert np.ptp([b[1][2] for b in boots]) > 0.1
    assert np.ptp([h[1][1] for h in hats]) < 1e-5


def test_the_hat_lifts_off_a_head_of_hair():
    ex = c3.Explorer()
    on, off = ex.pose("dizzy", still=True), ex.pose("dizzy", still=True, hat=(0.5, 0.3))
    assert _bounds(off, (ex.crown,))[0][1] > _bounds(on, (ex.crown,))[0][1] + 0.4
    assert len(on) == len(off)
    for (part, _m, was, _t), (_p, _m2, now, _t2) in zip(on, off, strict=True):
        assert (part in (ex.brim, ex.crown, ex.hatband, ex.badge)) != np.allclose(was, now)
    # no bald patch: above the fringe the hair is outside the head all the way over the top, seen from in front
    hair = ex.locks.positions
    for up in np.linspace(0.55, 1.5, 12):
        n = c3._on_head(0.0, up) / c3.HEAD_R
        near = hair[(hair @ n) / np.linalg.norm(hair, axis=1) > 0.985]
        assert np.linalg.norm(near, axis=1).max() > c3.HEAD_R, up


def test_the_explorer_looks_blinks_waves_and_tucks_up():
    ex = c3.Explorer()
    rest = ex.pose("neutral", still=True)
    head = lambda pose: next(m for part, _mat, m, _t in pose if part is ex.head)  # noqa: E731
    assert head(ex.pose("neutral", still=True, look=(0.3, 0.0)))[0, 2] > head(rest)[0, 2]          # its face turns to the word
    assert head(ex.pose("neutral", still=True, look=(0.0, 0.3)))[1, 2] > head(rest)[1, 2]          # and up to the balloons
    for mood in c3.MOODS:                                              # eyes that are already shut have no lids
        assert len(ex.pose(mood, still=True, shut=True)) - len(ex.pose(mood, still=True)) == (2 if mood in ex.lids else 0)
    assert set(ex.lids) == {"neutral", "worried", "scared"}
    hands = [m[:3, 3] for part, _mat, m, _t in ex.pose("happy", still=True, wave=1.0) if part is ex.hand]
    held = [m[:3, 3] for part, _mat, m, _t in rest if part is ex.hand]
    assert np.allclose(hands[0], held[0]) and np.linalg.norm(hands[1] - held[1]) > 0.1             # one stays on its rope
    assert _bounds(ex.pose("scared", still=True, tuck=1.0), (ex.shoe,))[0][1] > _bounds(rest, (ex.shoe,))[0][1]


def test_every_mood_has_its_own_face():
    ex = c3.Explorer()
    seen = set()
    for mood in c3.MOODS:
        assert ex.faces[mood]
        seen.add(tuple(part.vertex_count for part, _mat in ex.faces[mood]) + (round(float(ex.faces[mood][0][0].positions.sum()), 3),))
    assert len(seen) == len(c3.MOODS)


def test_six_balloons_hang_together_without_touching():
    assert len(c3.SPOTS) == len(SLOT) == len(classic.BALLOON_COLORS) == 6
    b = c3.Balloons()
    lo, hi = b.skin.positions.min(axis=0), b.skin.positions.max(axis=0)
    rx, ry = c3.BALLOON
    assert max(hi[0], hi[2]) <= rx + 1e-3 and hi[1] <= ry + 1e-3 and lo[1] >= -ry - 0.04
    for i, p in enumerate(c3.SPOTS):
        for q in c3.SPOTS[:i]:
            d = (np.array(p) - q) / (rx, ry, rx)
            assert np.linalg.norm(d) > 1.88, (p, q)
        # on the same side of the bunch as in the classic window
        assert np.sign(round(p[0], 2)) == np.sign(SLOT[i][0])
    assert len(b.pose([])) == 1 and len(b.pose([(2, 0.0)])) == 1       # a burst balloon leaves nothing behind


def test_a_burst_balloon_drops_its_string():
    b = c3.Balloons()
    for slot, spot in enumerate(c3.SPOTS):
        tips = [(b.loose(slot, age)[0][2] @ [0, 1, 0, 1])[:3] for age in np.linspace(0.0, 0.54, 12)]
        assert tips[0][1] > 0.15 and tips[-1][1] < -0.1 and np.sign(round(tips[4][0], 2)) == np.sign(spot[0] or 1.0)
        assert max(np.linalg.norm(np.diff(tips, axis=0), axis=1)) < 0.4                             # it falls, it doesn't jump
        assert b.loose(slot, 0.6) == []


def test_the_net_hangs_from_its_posts_and_never_through_the_floor():
    net = c3.Net()
    for sag in (0.05, 0.16, 0.48):
        lo, hi = _bounds(net.pose(sag), (net.mesh,))
        assert lo[1] > 0 and hi[1] <= c3.NET_RIM + 0.03
        assert lo[1] == pytest.approx(c3.NET_RIM - sag, abs=0.02)
    assert c3.NET_HALF < pl.HALF and c3.NET_DEEP < pl.FRONT


# ---------------------------------------------------------------------------- the typewriter
def test_every_letter_has_a_key_and_a_click_finds_it():
    spots, rects = d3.key_spots(), d3.key_rects()
    assert sorted(spots) == list(d3.LETTERS) == sorted(rects)
    for ch, (x, y, z) in spots.items():
        px, py = a.project(x, y, z)
        inside = [k for k, (rx, ry, w, h) in rects.items() if rx <= px < rx + w and ry <= py < ry + h]
        assert inside == [ch]                                          # its own middle, and nobody else's
        rx, ry, w, h = rects[ch]
        k = a.CAM_DIST / (a.CAM_DIST - z) * 100
        assert w >= 2 * d3.KEY_R * k and h >= 2 * d3.KEY_R * k * math.sin(d3.TILT) and h >= 44             # the whole key, a thumb wide
        assert rx > 500 and rx + w < 1280 and ry + h < 720               # on the screen, clear of the book
    boxes = list(rects.values())
    for i, (x0, y0, w0, h0) in enumerate(boxes):
        for x1, y1, w1, h1 in boxes[:i]:
            assert min(x0 + w0, x1 + w1) - max(x0, x1) < 0.01 or min(y0 + h0, y1 + h1) - max(y0, y1) < 0.01


def test_type_bars_swing_from_the_basket_to_the_same_spot_on_the_paper():
    hits = []
    for ch in d3.LETTERS:
        foot, rest = d3.type_bar(ch, 0.0)
        ends = [d3.type_bar(ch, up)[1] for up in np.linspace(0.0, 1.0, 9)]
        assert np.allclose(ends[0], rest) and all(np.allclose(d3.type_bar(ch, up)[0], foot) for up in (0.3, 1.0))
        assert np.diff([e[1] for e in ends]).min() > -0.06 and ends[-1][1] > rest[1] + 0.6
        hits.append(ends[-1])
    assert np.ptp(np.array(hits), axis=0).max() < 0.2


def test_the_longest_word_fits_the_carriage():
    lengths = {len(w) for names in words.CATEGORIES.values() for w in names}
    for n in range(min(lengths), max(lengths) + 1):
        w, h, xs = d3.tile_layout(n)
        assert len(xs) == n and xs[-1] - xs[0] + w <= 6.3              # on the ledge
        assert n == 1 or xs[1] - xs[0] > w + 0.05                      # tiles have room to turn past each other
        for ch in d3.LETTERS:
            k = d3.letter_size(ch, w, h)
            assert d3.glyph_width(ch) * k <= w * 0.86, (n, ch)
            assert k > 0.3                                             # still easy to read
    left = a.project(X := d3.tile_layout(max(lengths))[2][0], 0, d3.TILE_AT[1])[0]
    assert left > 480 and X < d3.X0                                    # clear of the book


def test_glyphs_sit_whole_in_their_cells():
    sheet = d3.glyph_sheet()[..., 3]
    n = d3.GLYPH_PX
    tall = []
    for i, _ch in enumerate(d3.LETTERS):
        r, c = divmod(i, d3.GLYPHS)
        cell = sheet[r * n:(r + 1) * n, c * n:(c + 1) * n]
        assert cell.max() > 240
        assert max(cell[0].max(), cell[-1].max(), cell[:, 0].max(), cell[:, -1].max()) == 0         # nothing cut off
        rows = np.where(cell.max(axis=1) > 40)[0]
        tall.append((rows[0], np.ptp(rows)))
    assert np.ptp([t for t, _h in tall]) <= 6                          # the capitals line up


def test_the_paper_names_the_kind_of_word():
    one, two = d3.card_picture("Animals", 8), d3.card_picture("Space", 5)
    assert one.shape == two.shape and np.abs(one.astype(int) - two).max() > 100
    for name in words.CATEGORIES:
        img = d3.card_picture(name, 10)[..., :3].astype(int)
        assert img[80:170, :60].min() > 200 and img[80:170, -60:].min() > 200                      # inside its margins


# ---------------------------------------------------------------------------- GPU
def test_the_desk_renders_in_the_engine():
    pytest.importorskip("moderngl")
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    size = (640, 360)
    try:
        win = Window(size, headless=True)
    except Exception as exc:  # noqa: BLE001 - no headless OpenGL 4.3 here
        pytest.skip(f"no headless OpenGL 4.3: {exc}")
    env = a.room(win.ctx, (128, 64), 16)
    book, desk, ex = a.Book(win.ctx), d3.Desk(win.ctx), c3.Explorer(win.ctx)
    book.load(pl.build("Home"))
    a.light(env, pl.PLACES["Home"])
    r = Renderer3D(win.ctx, size, shadow_size=512, cascades=1)
    r.shadow_near, r.shadow_distance = 10.8, 18.5
    frame = Frame(win.ctx, size)
    frame.post.update(bloom=0.0, vignette=0.0)

    def shot(states, turned, people=False):
        r.begin(a.camera(), env, lights=book.lights("Home") + desk.lights(), fog=None)
        desk.draw_room(r)
        book.draw(r, "Home")
        desk.draw_machine(r, "Home", 4)
        desk.draw_keys(r, states)
        desk.draw_tiles(r, "LAMP", turned)
        if people:
            for part, mat, m, tint in ex.pose("happy", 0.0, still=True):
                r.draw(part, mat, m3.translate(a.BOOK[0], -1.6, 0) @ m, tint=tint or (1, 1, 1, 1))
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(size[1], size[0], 3).astype(int)

    base = shot({}, [0, 0, 0, 0])
    assert base.std() > 20
    after = shot({"L": "ok", "Q": "bad"}, [1, 0, 0, 0])
    diff = np.abs(after - base).max(axis=2) > 40
    ys, xs = np.nonzero(diff)
    rects = d3.key_rects()
    w, h, tiles = d3.tile_layout(4)
    tile = (a.project(tiles[0], 0, d3.TILE_AT[1])[0], a.project(0, d3.TILE_AT[0] + h / 2, d3.TILE_AT[1])[1])
    # only the two keys and the first tile have changed, and they are where a click would look for them
    ok = np.zeros(len(xs), bool)
    for ch in "LQ":
        x, y, kw, kh = rects[ch]
        near = (np.abs(xs * 2 - x - kw / 2) < kw * 0.75) & (np.abs(ys * 2 - y - kh / 2) < kh * 0.85)
        assert near.sum() > 60, ch
        ok |= near
    near = (np.abs(xs * 2 - tile[0]) < w * 60) & (np.abs(ys * 2 - tile[1]) < h * 62)
    assert near.sum() > 200
    assert (ok | near).mean() > 0.97
    x, y, kw, kh = rects["L"]
    key = after[int(y / 2) + 8:int((y + kh) / 2) - 8, int(x / 2) + 8:int((x + kw) / 2) - 8].reshape(-1, 3).mean(axis=0)
    assert key[1] > key[0] + 15                                        # a right letter turns green
    peopled = np.abs(shot({}, [0, 0, 0, 0], True) - base).max(axis=2) > 40
    ys, xs = np.nonzero(peopled)
    cx, _ = a.project(a.BOOK[0], 0, 0)
    assert len(xs) > 500 and abs(np.median(xs) * 2 - cx) < 30          # the explorer hangs over the middle of the page
    for thing in (ex, desk, book):
        thing.release()
