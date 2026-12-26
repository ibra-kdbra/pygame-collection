"""Hex Pulse on the engine: the walls drawn where the rules have them, seen in time, and the run played to its end."""

import math
import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.hex_pulse import art3d
from arcadium.games.hex_pulse import game as hp
from arcadium.games.hex_pulse.render import C30, HEX_A, ORBIT, SECTOR

from .conftest import close_engine


def _classic(app, mode="Normal", seed=3):
    random.seed(seed)                                       # as the app does for a daily challenge
    g = hp.HexPulse(app, by_id("hex_pulse"), mode)
    g._fill_rows()
    return g


def _engine(size=(1280, 720), mode="Normal"):
    from arcadium.app import App
    from arcadium.core.storage import Storage

    st = Storage(memory=True)
    st.game("hex_pulse")["seen_help"] = True
    a = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    a.input.last_device = "keyboard"
    a.launch(by_id("hex_pulse"), mode)
    a.step(3)
    return a, a.current_game


@pytest.fixture
def played():
    a, g = _engine()
    yield a, g
    close_engine(a)


# ---------------------------------------------------------------- the rules (no GPU needed)
def test_a_daily_run_does_not_depend_on_timing(app):
    """The same day gives the same walls however the frames fall and whatever else draws on chance."""
    def walls(dt, noise):
        g = _classic(app)
        g._hits = lambda row: False
        seen = [r.mask for r in g.rows]
        known = {id(r) for r in g.rows}
        keep = list(g.rows)                                 # so that no id is used twice
        while len(seen) < 40:
            g.t = 5.0                                       # held at one difficulty: how hard it is may follow the clock
            if noise:
                random.random()
            g._advance(dt)
            for r in g.rows:
                if id(r) not in known:
                    known.add(id(r))
                    keep.append(r)
                    seen.append(r.mask)
        return seen[:40]

    assert walls(1 / 60, False) == walls(1 / 97, True)


def test_every_wall_can_be_passed(app):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import hex_pulse_playtest as tool

    for mode in hp.MODES:
        least, _when = tool.fairness(app, mode, 11, 40.0)
        assert least > 0.05


def test_the_bright_edge_of_a_gap_tells_which_side_was_close(app):
    g = _classic(app)
    row = hp.Row(ORBIT, 30.0, 0b111110)                     # sector 0 is open
    g.pa = 0.1
    assert g._near_side(row) == -1 and g._close_call(row)
    g.pa = SECTOR - 0.1
    assert g._near_side(row) == 1


# ---------------------------------------------------------------- shapes
def test_the_shaft_only_ever_rises():
    x = np.linspace(0, art3d.RIM, 400)
    y, k = art3d.height(x), art3d.slope(x)
    assert y[0] == 0 and (np.diff(y) >= 0).all()
    assert np.allclose(np.diff(y) / np.diff(x), (k[1:] + k[:-1]) / 2, atol=0.01)


def test_pieces_land_in_their_sector():
    m = art3d.place([0.0, math.pi / 2], 3.0, 1.0, 0.5, 1.0, 1.0, 1.0)
    assert np.allclose(m[0, :3, 3], (3.0, 1.0, 0.5)) and np.allclose(m[1, :3, 3], (-0.5, 1.0, 3.0))


# ---------------------------------------------------------------- the engine window
def test_walls_are_drawn_where_the_rules_have_them(played):
    a, g = played
    g.started = True
    g.rows = [hp.Row(200.0, 46.0, 0b010110), hp.Row(420.0, 110.0, 0b111011)]
    for row in g.rows:
        g_rows, g.rows = g.rows, [row]
        m, _t = g.view.wall_pieces()["box"]
        g.rows = g_rows
        assert len(m) == bin(row.mask).count("1")
        for k, s in zip(m, [s for s in range(6) if (row.mask >> s) & 1], strict=True):
            out = np.array([math.cos(g.rot + (s + 0.5) * SECTOR), math.sin(g.rot + (s + 0.5) * SECTOR)])
            inner = (k @ np.array([-0.5, 0, 0, 1]))[[0, 2]] @ out * art3d.UNIT
            outer = (k @ np.array([0.5, 0, 0, 1]))[[0, 2]] @ out * art3d.UNIT
            assert inner == pytest.approx(row.a, abs=0.01) and outer == pytest.approx(row.a + row.th, abs=0.01)
            corner = (k @ np.array([-0.5, 0, 0.5, 1]))[[0, 2]] * art3d.UNIT
            assert np.linalg.norm(corner) == pytest.approx(row.a / C30, abs=0.01)


def test_no_wall_sticks_out_of_the_core(played):
    a, g = played
    g.started = True
    g.rows = [hp.Row(HEX_A - 40.0, 46.0, 63)]
    for m, _t in g.view.wall_pieces().values():
        r = np.linalg.norm(m[:, [0, 2], 3], axis=1) * art3d.UNIT
        assert (r >= HEX_A - 56).all()
    assert (g.view.wall_pieces()["box"][0][:, 0:3:2, 3] ** 2).sum(axis=1).min() ** 0.5 * art3d.UNIT > HEX_A - 6


@pytest.mark.parametrize("size", [(1280, 720), (1024, 768), (1720, 720), (800, 1000)])
def test_walls_are_seen_as_early_as_in_the_flat_game(size):
    """The flat window shows 360 units from the middle to its nearest edge: no window here may show less, however the
    camera leans."""
    a, g = _engine(size)
    try:
        for t in np.linspace(0, 40, 25):
            g.time = float(t)
            g.pulse = 0.0
            a.step(1)
            for q in np.linspace(0, math.tau, 24, endpoint=False):
                x, y = g.view.project(art3d.point(q, 350 / art3d.UNIT))
                assert -1 <= x <= g.view.ui_size[0] + 1 and -1 <= y <= g.view.ui_size[1] + 1, (t, q)
    finally:
        close_engine(a)


def test_a_run_from_the_first_key_to_the_next_try(played):
    a, g = played
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_RIGHT, mod=0, unicode="", scancode=0))
    a.step(2)
    assert g.started
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_RIGHT, mod=0, unicode="", scancode=0))
    for _ in range(3600):
        a.step(1)
        if g.dead:
            break
    assert g.dead and g.hit_row is not None and g.view.way_out() is not None
    assert not (g.hit_row.mask >> g.view.way_out()) & 1
    assert g.view.hud.title and g.view.hud.tip.endswith(".")
    a.step(40)
    assert a.top is g                                        # the end is looked at before the results come
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_r, mod=0, unicode="", scancode=0))
    a.step(60)
    assert a.current_game is not g and not a.current_game.dead


def test_a_new_level_spreads_over_the_old_one(played):
    a, g = played
    g.started, g._hits = True, lambda row: False
    g.t = 9.99
    a.step(3)
    assert g.level == 2 and g.view.stage == 1 and g.view.old_stage == 0
    near, far = g.view.colour([1.0, 20.0])
    assert not np.allclose(near, far)
    a.step(120)
    assert np.allclose(*g.view.colour([1.0, 20.0]))


def test_holding_still_for_reduced_motion(played):
    a, g = played
    a.settings["reduced_motion"] = True
    g.pulse = 1.0
    one = g.view.camera()
    g.time += 3.0
    two = g.view.camera()
    assert one.position == two.position == (0.0, one.position[1], 0.0)


def test_the_end_says_what_would_have_helped(played):
    from arcadium.games.hex_pulse.hud3d import ending

    _a, g = played
    g.t, g.level = 22.0, 3
    assert ending(g, 1, 1) == ("Caught", "The way out was one side to the right.")
    assert ending(g, -1, 2)[1] == "The way out was 2 sides to the left."
    g.view.hud.best_at_start = 23.5
    assert ending(g, 1, 0)[0] == "So close"
    g.view.hud.best_at_start = 20.0
    assert ending(g, 1, 0)[0] == "New best"


@pytest.mark.parametrize("side", [-1, 1])
def test_a_close_call_throws_sparks(played, side):
    a, g = played
    g.started = True
    row = hp.Row(ORBIT, 30.0, 0b111110)                     # sector 0 is open
    g.pa = 0.08 if side < 0 else SECTOR - 0.08
    assert g._close_call(row) and g._near_side(row) == side
    g._on_close_call(row)
    assert g.close_calls == 1 and g.view.fx3d.sparks.alive.any()
    a.step(30)


def test_a_whole_run_on_the_engine():
    """A pilot who grazes the side of every gap, so that all a run can show is shown: walls, close calls, levels, an end."""
    a, g = _engine((640, 360), "Hyper")
    try:
        random.seed(5)
        g.started, g.t = True, 6.0

        def steer():
            ahead = [r for r in g.rows if r.a + r.th > ORBIT * C30 - 12 and r.mask]
            if ahead and not ahead[0].rated:
                edges = [s for s in range(6) if not (ahead[0].mask >> s) & 1 and (ahead[0].mask >> (s + 5) % 6) & 1]
                g.pa = min(edges, key=lambda s: abs((s * SECTOR - g.pa + math.pi) % math.tau - math.pi)) * SECTOR + hp.HIT_MARGIN + 0.02
            return 0.0

        g._steer = steer
        for _ in range(60 * 20):
            a.step(1)
            if g.close_calls >= 8 and g.level >= 2 or g.dead:
                break
        assert not g.dead and g.close_calls >= 8 and g.level >= 2
        g._steer = lambda: 0.0
        for _ in range(60 * 20):
            a.step(1)
            if g.dead:
                break
        a.step(60)
        assert g.dead
    finally:
        close_engine(a)
