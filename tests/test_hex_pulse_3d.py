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
    g.enter()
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


def test_the_first_walls_wait_and_a_run_comes_to_an_end():
    import random

    from arcadium.games.hex_pulse import track as tr

    t = tr.Track(random.Random(1))
    t.press = 0.0
    assert t.slack(0.0) > 1.4 * t.slack(0.25) > 1.4 * t.slack(1.2)              # nobody is hurried at first
    loose = t.slack(0.9)
    t.press = 1.0
    assert t.slack(0.9) < loose - 0.3                                           # some phrases press, others let you breathe
    early = t.need({0}, {1}, 1.2)
    t.press, t.seconds = 0.0, tr.LATE[2]
    assert t.slack(1.2) == pytest.approx(1.0) and t.need({0}, {1}, 1.2) < early  # and in the end all of them press


def test_time_gathers_speed_again_after_a_pause(app):
    g = _classic(app)
    g.resume()
    assert g.back >= hp.BACK[1]                                 # nothing to come back to before the first key
    g.started = True
    g._hits = lambda row: False
    for _ in range(60):
        g.update(1 / 60)
    t = g.t
    g.resume()
    for _ in range(24):
        g.update(1 / 60)
    assert g.t == t
    for _ in range(36):
        g.update(1 / 60)
    assert t < g.t < t + 0.4
    for _ in range(60):
        g.update(1 / 60)
    t = g.t
    g.update(1 / 60)
    assert g.t == pytest.approx(t + 1 / 60)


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
    g.t, g.view.hud.best_at_start = 2.8, 3.1                 # everything is close to a best of three seconds
    assert ending(g, 1, 0)[0] == "Caught"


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


# ---------------------------------------------------------------- the interface
def _click(a, x, y, hold=False):
    """A click on what is at these UI pixels, by the window's own events."""
    k = a.engine.window.size[1] / 1080
    at = (round(x * k), round(y * k))
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=at, rel=(1, 1), buttons=(0, 0, 0), touch=False))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=at, button=1, touch=False))
    a.step(1)
    if not hold:
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=at, button=1, touch=False))
        a.step(1)


def _press(a, key):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode="", scancode=0))
    a.step(1)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=key, mod=0, unicode="", scancode=0))
    a.step(1)


def _middle(r):
    return r[0] + r[2] / 2, r[1] + r[3] / 2


def _end(a, g):
    """The run ends at the next wall."""
    g.started, g._steer = True, lambda: 0.0
    g._hits = lambda row: True
    while not g.dead:
        a.step(1)


def test_a_place_is_chosen_by_clicking_its_picture_and_the_run_does_not_start(played):
    a, g = played
    _click(a, *_middle(g.view.hud.tiles()[2]), hold=True)
    a.step(20)                                              # held down, it still does not steer
    assert g.first == g.stage == g.view.stage == 2 and not g.started and g.visits == [(2, 0.0)]
    g.reached = 2
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(0, 0), button=1, touch=False))
    _click(a, *_middle(g.view.hud.tiles()[4]))              # one that is still locked
    assert g.first == 2 and not g.started
    _click(a, 700, 540, hold=True)                          # and anywhere else it does
    assert g.started and g._steer() == -1


def test_down_goes_on_to_the_next_picture(played):
    a, g = played
    _press(a, pygame.K_DOWN)
    assert g.first == 1 and not g.started
    _press(a, pygame.K_UP)
    assert g.first == 0 and not g.started


def test_the_next_try_begins_where_the_last_one_did(played):
    a, g = played
    g.begin_in(2)
    _press(a, pygame.K_RIGHT)
    assert g.started
    _end(a, g)
    a.step(60)
    _press(a, pygame.K_r)
    a.step(60)
    n = a.current_game
    assert n is not g and n.first == n.stage == n.view.stage == n.track.place == 2 and n.visits == [(2, 0.0)]
    n.data["reached"] = 0                                   # a save that says less than it did
    assert hp.HexPulse(a, by_id("hex_pulse"), "Normal").first == 0


def test_the_end_remembers_the_way_the_run_went(played):
    a, g = played
    g.started, g._hits = True, lambda row: False
    g._on_close_call(_row(100, 3))
    g._on_close_call(_row(100, 3))
    g._break(_row(100, 63, thin=(0,)), 0)
    g.now = g.track.end - 0.5
    g.rows.clear()
    a.step(8)
    assert [p for p, _t in g.visits] == [0, 1] and 0 < g.visits[1][1] <= g.t
    assert [k for _t, k in g.marks] == ["close", "close", "break"] and g.best_run == 2


@pytest.mark.parametrize("how", ["again", "results", "enter", "beside", "escape"])
def test_the_ways_on_after_the_end(played, how):
    a, g = played
    if how in ("again", "results", "beside"):
        a.input.last_device = "mouse"
    _end(a, g)
    a.step(60)
    b = g.view.hud.buttons()
    if how == "beside":                                     # whoever still holds a side has not asked to go on
        _click(a, 300, 300)
        a.step(20)
        assert a.top is g
        return
    if how in b:
        _click(a, *_middle(b[how]))
    else:
        _press(a, pygame.K_RETURN if how == "enter" else pygame.K_ESCAPE)
    a.step(60)
    if how == "again":
        assert a.current_game is not g and not a.current_game.dead
    else:
        assert a.top is not g and a.current_game is g


def test_touch_has_a_pause_button_that_does_not_steer(played):
    a, g = played
    g.started, g._hits = True, lambda row: False
    a.step(2)
    a.input.last_device = "touch"
    x, y, _r = g.view.hud.pause_at()
    assert g.view.hud.at((x, y)) == "pause"
    a.input.last_device = "keyboard"
    assert g.view.hud.at((x, y)) is None


def c_time(c, t):
    """How much of the panel the time takes, with the space after it."""
    return max(c.measure(f"{int(t)}", 96, "bold") + c.measure(".0", 46, "bold"), 128) + 36


@pytest.mark.parametrize("size", [(960, 1080), (1024, 768), (1280, 720), (2560, 1080), (3840, 1080)])
def test_nothing_lies_over_anything_else_in_any_window(size):
    a, g = _engine(size)
    try:
        hud = g.view.hud
        for device in ("keyboard", "mouse", "touch", "gamepad"):
            a.input.last_device = device
            a.step(8)
        W, H = g.view.ui_size
        tiles = hud.tiles()
        assert all(x >= 40 and y > 150 and x + w < W / 2 - 200 and y + h < H - 190 for x, y, w, h in tiles)
        assert all(q[1] >= p[1] + p[3] + 10 for p, q in zip(tiles, tiles[1:], strict=False))
        x, y, w, h = hud.panel()
        assert x >= 40 and x + w <= W - 40 and y > H / 2
        for bx, by, bw, bh in hud.buttons().values():
            assert by >= y + h + 10 and bx >= x and bx + bw <= x + w and by + bh < H - 10
        g.t, g.visits, g.marks, g.walls = 230.4, [(i % 5, i * 15.5) for i in range(15)], [(float(i), "close") for i in range(200)], 460
        g.close_calls, g.best_run = 200, 12
        _end(a, g)
        a.step(100)
        assert a.engine.read().std() > 5
        c, room = a.engine.gfx.canvas, w - 80 - c_time(a.engine.gfx.canvas, g.t)
        hud.title = "New best"
        kept = hud.facts(c, room)
        assert len(kept) >= 2 and sum(f[3] + 34 for f in kept) + c.measure(hud.title, 46, "bold") <= room
        if hud.narrow:                                      # trophy notices are over the panel, not on its buttons
            assert g.toast_low > H - y
    finally:
        close_engine(a)


def test_what_a_place_asks_is_drawn_and_holds_still_for_reduced_motion():
    from arcadium.games.hex_pulse import signs3d

    class Lines(list):
        def line(self, *p):
            self.append(p)

        def circle(self, *p):
            self.append(p)

    def drawn(place, t, still=False):
        c = Lines()
        signs3d.rule(c, 100, 100, 50, place, t, (255, 0, 0), 1.0, still)
        assert all(0 <= v <= 200 for p in c for v in p[:2])      # inside its frame
        return c

    for place in range(5):
        assert drawn(place, 0.4) != drawn(place, 1.1)
        assert drawn(place, 0.4, True) == drawn(place, 1.1, True)


def test_the_craft_in_the_drawings_is_never_in_a_wall():
    """They teach the rule, so they keep it: where a ring is at the craft, the craft is in its gap."""
    from arcadium.games.hex_pulse import signs3d

    for place in range(5):
        for i in range(400):
            c = type("C", (list,), {"line": lambda s, *p: s.append(p), "circle": lambda s, *p: None})()
            signs3d.rule(c, 0, 0, 100, place, i / 400 * signs3d.LOOP, (255, 0, 0))
            craft = [p for p in c if abs(p[4] - 100 * 0.11 * 0.42) < 1e-6]
            cx, cy = (sum(p[k] for p in craft) / 3 for k in (0, 1))
            for p in c:
                if abs(p[4] - 8.5) < 1e-6:                  # a side of a wall
                    d = np.array((p[2] - p[0], p[3] - p[1]))
                    k = np.clip(np.dot((cx - p[0], cy - p[1]), d) / (d @ d), 0, 1)
                    assert math.hypot(cx - p[0] - d[0] * k, cy - p[1] - d[1] * k) > 9, (place, i / 400)
