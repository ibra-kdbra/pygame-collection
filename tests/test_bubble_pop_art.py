"""Bubble Pop's place in 3D (games/bubble_pop/art3d.py) and the soap film (engine/bubbles.py): what fits into what, and whether the
bubbles can be told apart in every light, with and without their colours."""

import math

import numpy as np
import pytest

from arcadium.games.bubble_pop import art3d as a
from arcadium.games.bubble_pop import game as rules
from arcadium.games.bubble_pop import logic as L

from .conftest import needs_graphics

SIZE = (960, 540)
LUMA = np.array((0.2126, 0.7152, 0.0722))


def _outline(shapes, px=64):
    """What a bubble's inside looks like as a shadow, filled in."""
    import pygame

    s = pygame.Surface((px, px))
    for d in shapes.values():
        p = (d.positions[:, :2] / a.BALL * (0.5, -0.5) + 0.5) * px
        for t in np.asarray(d.indices).reshape(-1, 3):
            pygame.draw.polygon(s, (255, 255, 255), p[t].tolist())
    return pygame.surfarray.array3d(s)[..., 0] > 0


def test_what_a_bubble_carries_fits_into_it():
    for kind, shapes in a.flowers().items():
        for name, d in shapes.items():
            far = np.linalg.norm(d.positions, axis=1).max() * 1.12               # (they are drawn that much larger)
            assert far < 0.95 * a.BALL, (kind, name, far)
            assert np.isfinite(d.normals).all()


def test_every_colour_has_an_outline_of_its_own():
    shadows = {k: _outline(v) for k, v in a.flowers().items()}
    assert set(shadows) == set(range(1, L.COLOR_MAX + 1))
    for i, s in shadows.items():
        assert 0.05 < s.mean() < 0.5, i                                          # large enough to be seen, and not the whole bubble
        for j, t in shadows.items():
            if j > i:
                assert (s & t).sum() / (s | t).sum() < 0.75, (i, j)


def test_places_of_the_rules_and_of_the_room_agree():
    g = L.Grid()
    x, y = a.at(*g.center(0, 0))
    assert x == pytest.approx(-a.HALF + a.BALL) and y == pytest.approx(a.TOP - a.S * L.BAND - a.BALL)
    assert a.at(*rules.LAUNCH) == pytest.approx(a.LAUNCH) and a.at(*rules.NEXT_POS) == pytest.approx(a.NEXT)
    assert a.at(0, rules.DANGER_Y)[1] == pytest.approx(a.LINE, abs=1e-6) and a.LINE > a.LAUNCH[1] > a.LEDGE


@pytest.mark.parametrize("aspect", [32 / 9, 16 / 9, 4 / 3, 1.0, 9 / 16])
def test_no_round_window_is_seen_between_the_bubbles(aspect):
    """One of the dome's eyes there would look like a bubble."""
    eye = np.array(a.camera(aspect).position)
    for p, _way, _k in a.eyes():
        f = eye[2] / (eye[2] - p[2])
        x, y = eye[0] + (p[0] - eye[0]) * f, eye[1] + (p[1] - eye[1]) * f
        assert not (abs(x) < a.HALF - 0.02 and a.LINE < y < a.TOP - 0.03), (p, x, y)


@pytest.mark.parametrize("aspect", [32 / 9, 16 / 9, 4 / 3, 1.0, 9 / 16])
def test_the_whole_field_is_in_every_window(aspect):
    cam = a.camera(aspect)
    see = cam.projection(aspect) @ cam.view()
    for p in ((-a.HALF - 0.1, a.LEDGE, 0), (a.HALF + 0.1, a.LEDGE, 0), (-a.HALF - 0.05, a.TOP, 0), (a.HALF + 0.05, a.TOP, 0)):
        q = see @ np.append(p, 1.0)
        assert np.abs(q[:2] / q[3]).max() < 1.0, p


def test_the_sun_only_comes_in_through_the_glass():
    for hour in a.HOURS.values():
        light = a.sunlight(hour, 512)
        assert 0.004 < (light.max(axis=2) > 0.1).mean() < 0.08


@pytest.fixture(scope="module")
def stage():
    needs_graphics()
    from arcadium.engine import Frame, Window
    from arcadium.engine.renderer3d import Renderer3D

    win = Window(SIZE, headless=True)
    frame, r, place, skies = Frame(win.ctx, SIZE), Renderer3D(win.ctx, SIZE, shadow_size=2048, cascades=1), a.Bathhouse(win.ctx), {}
    r.shadow_distance = 10.5

    def shot(key, pieces=(), blur=True):
        hour = a.HOURS[key]
        if key not in skies:
            skies[key] = a.environment(win.ctx, hour)
        cam = a.camera(SIZE[0] / SIZE[1])
        place.set_up(r, hour)
        r.begin(cam, skies[key], place.lights(hour, 0.0), a.fog(hour), 0.0)
        place.scene(r, hour, 0.0)
        place.bubbles(r, pieces, 0.0, hour)
        frame.post.update(a.POST, exposure=hour.exposure, focus=a.focus(cam) if blur else None)
        frame.begin()
        r.render(frame)
        frame.end(win.screen)
        return np.frombuffer(win.read(), np.uint8).reshape(SIZE[1], SIZE[0], 3).astype(float)

    yield shot
    for thing in (frame, r, place, *skies.values()):
        thing.release()
    win.close() if hasattr(win, "close") else None


def _seen(img, x, y):
    """The square that a bubble in this place is seen in."""
    cam = a.camera(SIZE[0] / SIZE[1])
    see = cam.projection(SIZE[0] / SIZE[1]) @ cam.view()
    (u, v), (w, _) = ((lambda q: ((q[0] / q[3] * 0.5 + 0.5) * SIZE[0], (0.5 - q[1] / q[3] * 0.5) * SIZE[1]))(see @ np.array((x + d, y, 0.0, 1.0))) for d in (0.0, a.BALL))
    r = round((w - u) * 0.72)
    return img[round(v) - r:round(v) + r + 1, round(u) - r:round(u) + r + 1]


def _field(kinds, gone=0.0):
    """Two rows of bubbles, each of these kinds once in either."""
    g = L.Grid()
    return [(k, *a.at(*g.center(row, 2 + i)), 0.0, 1.0, i * 1.3 + row, gone) for row in (1, 7) for i, k in enumerate(kinds)]


@pytest.mark.parametrize("key", list(a.HOURS))
def test_the_six_are_told_apart_in_every_light(stage, key):
    pieces = _field(range(1, 7))
    img = stage(key, pieces)
    mean = np.array([_seen(img, p[1], p[2]).mean((0, 1)) for p in pieces]).reshape(2, 6, 3)
    hue = mean / np.linalg.norm(mean, axis=2, keepdims=True)
    for row in range(2):
        for i in range(6):
            for j in range(6):
                same = np.linalg.norm(hue[0, i] - hue[1, i])
                if i != j:
                    assert np.linalg.norm(hue[row, i] - hue[row, j]) > max(0.12, same), (key, row, i + 1, j + 1)


def test_you_can_see_through_clear_soap_and_it_mirrors_the_windows(stage):
    p = _field([L.RAINBOW])
    empty, film = stage("morning"), stage("morning", p)
    was, now = _seen(empty, *p[1][1:3]), _seen(film, *p[1][1:3])
    change = np.abs(now - was).max(axis=2)
    assert np.median(change) < 26 and np.percentile(change, 98) > 45


def test_a_bubble_that_has_burst_is_gone_and_one_that_bursts_is_torn(stage):
    empty, whole, torn, gone = (stage("morning", q) for q in ((), _field([2]), _field([2], 0.45), _field([2], 0.98)))
    x, y = _field([2])[1][1:3]
    top, low = ([np.abs(part(_seen(img, x, y)) - part(_seen(empty, x, y))).mean() for img in (whole, torn, gone)] for part in (lambda q: q[5:9, 2:5], lambda q: q[-9:-5, 2:5]))
    assert top[0] > 15 and top[1] < 0.3 * top[0] and low[1] > 0.5 * low[0], (top, low)          # it tears from the top, where it is thinnest (beside the flower)
    assert top[2] < 2 and low[2] < 2


def test_the_bubbles_stay_sharp_while_the_hall_is_soft(stage):
    """The film leaves its depth behind, so the lens knows how near it is."""
    p = _field([1, 2, 3])
    for q in p:
        soft, sharp = _seen(stage("morning", p), *q[1:3]), _seen(stage("morning", p, blur=False), *q[1:3])
        assert np.abs(soft - sharp).mean() < 4, q


def test_hundreds_of_bubbles_need_more_room_than_the_film_begins_with(stage):
    g = L.Grid()
    many = [(1 + (r + c) % 6, *a.at(*g.center(r, c)), 0.0, 1.0, r + c * 0.3, 0.0) for r in range(13) for c in range(10)] * 3
    assert np.isfinite(stage("morning", many)).all()
    assert math.isfinite(stage("morning", many[:5]).sum())
