"""Flutter's new look: what you see is as big as what you hit, and the whole field is in the picture."""

import numpy as np
import pytest

from arcadium.games.flutter import art3d
from arcadium.games.flutter import game as rules


def seen(cam, aspect, points):
    p = np.concatenate([np.asarray(points, float), np.ones((len(points), 1))], axis=1) @ (np.asarray(cam.projection(aspect), float) @ np.asarray(cam.view(), float)).T
    return p[:, :2] / p[:, 3:]


def test_columns_are_as_big_as_the_rules_say():
    lo, hi = art3d.shaft().bounds()
    assert hi[0] - lo[0] == pytest.approx(rules.PW * art3d.PX, abs=0.04)
    parts = [d.bounds() for d in art3d.end().values()]
    lo, hi = np.min([a for a, _ in parts], axis=0), np.max([b for _, b in parts], axis=0)
    assert hi[0] - lo[0] == pytest.approx(rules.CAP_W * art3d.PX, abs=0.02)
    assert hi[1] - lo[1] == pytest.approx(rules.CAP_H * art3d.PX, abs=0.01) and hi[1] == pytest.approx(0.0, abs=0.005)


def test_a_column_reaches_from_the_highest_gate_into_the_water():
    low = art3d.shaft().bounds()[0][1]
    assert low < -rules.GROUND_Y * art3d.PX


def test_the_water_and_the_beam_are_where_the_rules_have_them():
    assert art3d.at(rules.MOTH_X, rules.GROUND_Y) == (0.0, 0.0, 0.0)
    assert art3d.BEAM[0] >= art3d.at(0, rules.MOTH_R)[1]          # the moth never flies into the beam


@pytest.mark.parametrize("aspect", [32 / 9, 21 / 9, 16 / 9, 4 / 3, 1.0, 9 / 16])
def test_the_field_is_in_the_picture_on_every_screen(aspect):
    cam = art3d.camera(aspect)
    left, right = -1.0, (rules.FW - rules.MOTH_X) * art3d.PX
    p = seen(cam, aspect, [(x, y, 0.0) for x in (left, right) for y in (-0.1, 6.5)])
    assert np.abs(p).max() <= 1.0
    foot, head = seen(cam, aspect, [(0.0, 0.0, 0.0), (0.0, 6.0, 0.0)])
    assert foot[0] == pytest.approx(head[0], abs=1e-4)            # upright stays upright


def test_the_moth_is_not_smaller_than_what_the_rules_hit():
    fur = art3d.moth()["fur"]
    lo, hi = fur.bounds()
    assert (hi[1] - lo[1]) * 1.5 >= 2 * rules.MOTH_R * art3d.PX


@pytest.mark.parametrize("side", [-1, 1])
@pytest.mark.parametrize("front", [True, False])
def test_wings_start_at_the_body_and_reach_outwards(front, side):
    w = art3d.wing(front, side)
    root = np.abs(w.positions[w.uvs[:, 0] == 0, 2])
    assert root.max() < 1e-6 and (w.positions[:, 2] * side).max() > 0.3
    assert np.isfinite(w.normals).all()


def test_the_arcade_never_hangs_an_arch_on_nothing():
    for kind in range(5):
        lo, _hi = art3d.bay(kind).bounds()
        assert lo[1] < 0
    whole, fallen = art3d.bay(0).bounds()[1], art3d.bay(2).bounds()[1]
    assert whole[0] > art3d.BAY - 0.1 and fallen[0] < art3d.BAY / 2  # a fallen arch keeps to its own pier


@pytest.mark.parametrize("hour", art3d.HOURS.values(), ids=lambda h: h.key)
def test_every_hour_has_a_sky_without_holes(hour):
    rgb = art3d.sky(hour, 256)
    assert np.isfinite(rgb).all() and rgb.min() >= 0 and rgb.max() < 60
    assert 0 <= hour.phase < 1
