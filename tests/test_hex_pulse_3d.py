"""Hex Pulse on the engine: the walls drawn where the rules have them, seen in time, and the run played to its end."""

import math
import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.hex_pulse import game as hp
from arcadium.games.hex_pulse import track
from arcadium.games.hex_pulse.places import FLOOR, UNIT
from arcadium.games.hex_pulse.render import C30, HEX_A, ORBIT, SECTOR

from .conftest import close_engine


def _classic(app, mode="Normal", seed=3):
    random.seed(seed)                                       # as the app does for a daily challenge
    g = hp.HexPulse(app, by_id("hex_pulse"), mode)
    g._fill_rows()
    return g


def _row(a, mask, D=0.0, **kw):
    """A wall ``a`` units out just now."""
    row = hp.Row(0, [s for s in range(6) if not (mask >> s) & 1], D, **kw)
    row.a = a
    return row


def _engine(size=(1280, 720), mode="Normal"):
    from arcadium.app import App
    from arcadium.core.storage import Storage

    st = Storage(memory=True)
    st.game("hex_pulse")["seen_help"] = True
    st.game_data("hex_pulse")["reached"] = 4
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
        seen = {(r.T, r.mask, r.D): None for r in g.rows}
        while len(seen) < 60:
            if noise:
                random.random()
            g._advance(dt)
            seen.update({(r.T, r.mask, r.D): None for r in g.rows})
        return list(seen)[:60]

    assert walls(1 / 60, False) == walls(1 / 97, True)


def test_every_wall_lands_on_the_beat_and_none_in_the_fall():
    for mode in track.MODES:
        for first in range(5):
            t = track.Track(random.Random(first), mode, first)
            for _ in range(12):
                rows = t.fill(t.start, track.LENGTH)
                assert len(rows) >= 6
                assert all(r.T % 2 == 0 and t.start + track.LEAD <= r.T <= r.T + r.D <= t.end - track.OUT for r in rows)
                assert all(a.T + a.D <= b.T for a, b in zip(rows, rows[1:], strict=False))
                assert all(r.mask != 63 and (r.thin & ~r.mask) == 0 for r in rows)
                t.next_place()
        assert t.place == (4 + 12) % 5


def test_a_ring_of_the_clockwork_is_in_place_long_before_it_lands():
    row = track.Row(40, {0}, click=1)
    assert row.twist(10) == pytest.approx(-SECTOR) and row.twist(33) == 0.0 == row.twist(40)


def test_thin_ice_breaks_and_slows_the_craft(app):
    g = _classic(app)
    row = _row(ORBIT - 10, 0b111111 & ~0b100, thin=(0,))
    g.pa = 0.5 * SECTOR
    assert not g._hits(row) and g.chill == hp.CHILL and not row.mask & 1
    g.pa = 1.5 * SECTOR
    assert g._hits(row)


def test_a_place_can_be_chosen_only_once_it_has_been_reached(app):
    g = _classic(app)
    g.choose(1)
    assert g.stage == 0
    g.reached = 2
    g.choose(-1)
    assert g.stage == 2 == g.track.place


def test_hex_pulse_plays_no_instruments(app):
    """Its own sounds take the place of the shared ones that are played on instruments, only while it is open."""
    g = _classic(app)
    assert g.info.music is None and app.audio.instead
    g.exit()
    assert not app.audio.instead


def test_every_wall_can_be_passed(app):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    import hex_pulse_playtest as tool

    for mode in hp.MODES:
        for first in range(5):
            least, _when = tool.fairness(app, mode, 11 + first, 16.0, first)
            assert least > 0.05


def test_the_bright_edge_of_a_gap_tells_which_side_was_close(app):
    g = _classic(app)
    row = _row(ORBIT, 0b111110)                     # sector 0 is open
    g.pa = 0.1
    assert g._near_side(row) == -1 and g._close_call(row)
    g.pa = SECTOR - 0.1
    assert g._near_side(row) == 1


# ---------------------------------------------------------------- the engine window
def test_walls_are_drawn_where_the_rules_have_them(played):
    a, g = played
    g.started = True
    for row in (_row(200.0, 0b010110), _row(260.0, 0b111011)):
        g.rows = [row]
        sides = np.array(g.view.sides())
        assert len(sides) == bin(row.mask).count("1")
        assert np.allclose(sides[:, 0] * UNIT, row.a) and np.allclose((sides[:, 0] + sides[:, 1]) * UNIT, row.a + row.th)
        want = [g.rot + (s + 0.5) * SECTOR for s in range(6) if (row.mask >> s) & 1]
        assert np.allclose(sides[:, 3], want)
        # and the triangles themselves: no nearer than the rules say, and with nothing left over from another frame
        walls = g.view.art.place(g.stage)[1]
        got = np.concatenate(list(walls.triangles(sides, sides[:, 5] > 0).values()))
        assert np.hypot(got[:, 0], got[:, 2]).min() * UNIT == pytest.approx(row.a / C30, abs=0.1)     # a side is straight: its ends are its corners
        a.step(1)
        for mesh in walls.live.values():
            assert all(v.vertices == mesh.index_count for v in mesh._vaos.values())


def test_no_wall_sticks_out_of_the_core_or_the_floor(played):
    _a, g = played
    g.started = True
    g.rows = [_row(HEX_A - 40.0, 63), _row(FLOOR * UNIT - 30, 63), _row(FLOOR * UNIT + 5, 63)]
    sides = np.array(g.view.sides())
    assert sides[:, 0].min() * UNIT > HEX_A * 0.8 and (sides[:, 0] + sides[:, 1]).max() < FLOOR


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
                x, y = g.view.project((math.cos(q) * 350 / UNIT, 0.0, math.sin(q) * 350 / UNIT))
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


def test_the_craft_falls_into_the_next_place(played):
    a, g = played
    g.started, g._hits = True, lambda row: False
    g.now = g.track.end - 0.5
    g.rows.clear()
    a.step(8)
    assert g.level == 2 and g.stage == g.view.stage == 1 and g.view.since < 3
    down, above = g.view.falling()
    assert down == 0 and above > 0
    a.step(90)
    assert g.view.falling() == (0, 0)


@pytest.mark.parametrize("place", range(5))
def test_every_place_is_drawn(played, place):
    a, g = played
    for _ in range(place):
        g.choose(1)
    assert g.stage == g.view.stage == place
    g.started, g._hits = True, lambda row: False
    a.step(150)
    im = a.engine.read()
    assert im.mean() > 12 and im.std() > 12                  # lit, and not one flat colour


def test_holding_still_for_reduced_motion(played):
    a, g = played
    a.settings["reduced_motion"] = True
    g.pulse = 1.0
    one = g.view.camera()
    g.time += 3.0
    two = g.view.camera()
    assert one.position == two.position == (0.0, one.position[1], one.position[2])


def test_the_end_says_what_would_have_helped(played):
    from arcadium.games.hex_pulse.hud3d import ending

    _a, g = played
    g.t = 22.0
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
    row = _row(ORBIT, 0b111110)                     # sector 0 is open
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
        g.started = True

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


# ---------------------------------------------------------------- how it feels
class _Pad:
    """Keeps what the gamepad was asked to do."""

    def __init__(self, g):
        self.asked = []
        g.input.rumble = lambda low, high, ms: self.asked.append((low, high, ms))


def test_a_small_shake_never_cuts_a_big_one_short(app):
    g = _classic(app)
    pad = _Pad(g)
    g.feel("land")
    g.feel("wall")
    assert pad.asked == [hp.RUMBLE["land"][:3]]
    g._felt[1] = 0.0
    g.feel("wall")
    assert len(pad.asked) == 2


def test_the_craft_comes_down_after_the_fall_and_before_the_first_wall(app):
    """The landing is heard and felt when the craft touches the floor, not when the place changes."""
    g = _classic(app)
    g._hits = lambda row: False
    g.started = True
    told = []
    g._fx = lambda kind, **kw: told.append((kind, g.now))
    while g.level < 2 or g.touch_at is not None:
        g._advance(1 / 240)
    level, touch = (next(t for k, t in told if k == name) for name in ("level", "touch"))
    assert 0 < touch - level <= track.TOUCH + 1 < track.LEAD


def test_close_calls_in_a_row_are_heard_higher(app):
    g = _classic(app)
    heard = []
    g.app.audio.play = lambda name, *a, **kw: heard.append(kw["pitch"])
    for _ in range(3):
        g._on_close_call(_row(100, 0b1))
    assert heard == sorted(heard) and heard[0] == 1.0 < heard[2]


def test_far_off_sounds_change_nothing_and_keep_clear_of_the_walls(app):
    def walls(far):
        g = _classic(app)
        g._hits = lambda row: False
        g.started = True
        if not far:
            g.far_at = 1e9
        at, out = [], []
        g._fx = lambda kind, **kw: at.append((g.now, [r.T for r in g.rows])) if kind == "far" else None
        for _ in range(60 * 60):
            g._advance(1 / 60)
            out += [(r.T, r.mask, r.click) for r in g.rows if r.landed and (r.T, r.mask, r.click) not in out[-9:]]
        return out, at
    (a, heard), (b, none) = walls(True), walls(False)
    assert a == b and len(heard) > 4 and not none
    assert all(min((abs(T - now) for T in rows), default=9) >= 2 for now, rows in heard)


def test_the_air_keeps_out_of_the_way_of_the_craft():
    from arcadium.games.hex_pulse import life3d
    life = life3d.Life(1)
    for place in track.PLACES:
        life.t = 3.7
        life.gust[:] = 0.0
        ms, ts = life.motes(place)
        far = np.hypot(ms[:, 0, 3], ms[:, 2, 3])
        near, bright = ts[far < 3.0, :3], ts[:, :3].max()
        assert np.isfinite(ms).all() and len(ms) <= life3d.AIR[place].many
        assert not len(near) or near.max() < 0.2 * life3d.AIR[place].bright
        assert bright > 0
        for angle in np.linspace(0, math.tau, 7):
            life.far(place, angle)
        if len(life.crack):
            assert np.hypot(life.crack[:, 0], life.crack[:, 2]).min() > 6.0


@pytest.mark.parametrize("place", range(5))
def test_a_wall_that_lands_is_answered_by_the_place(played, place):
    a, g = played
    g._hits = lambda row: False
    g.choose(place)
    g.started = True
    v = g.view
    while not any(r.landed for r in g.rows):
        a.step(1)
    assert len(v.fx3d.sparks.alive) + len(v.fx3d.ice.alive) > 8 and v.life.power == 1.0 and v.life.wave < 0.1
    g._fx("far", angle=1.0)
    g._fx("touch")
    a.step(3)


def test_reduced_motion_keeps_the_air_and_the_lights_still(played):
    a, g = played
    g._hits = lambda row: False
    g.started = True
    a.settings["reduced_motion"] = True
    g.view.life.draw = lambda *_: pytest.fail("the air moves")
    a.step(30)
