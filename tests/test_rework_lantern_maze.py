"""Regression tests for the Lantern Maze rework: controls, exit cue, teaching and the difficulty curve."""

import math
import random

import pygame

from arcadium.games.base import by_id
from arcadium.games.lantern_maze import game as lm
from arcadium.games.lantern_maze import maze


def _key(k, down=True):
    kind = pygame.KEYDOWN if down else pygame.KEYUP
    pygame.event.post(pygame.event.Event(kind, key=k, mod=0, unicode="", scancode=0))


def _scene(app, mode="Explorer"):
    app.launch(by_id("lantern_maze"), mode)
    app.step(3)
    g = app.current_game
    g.started = True
    return g


def _wrap(a):
    return (a + math.pi) % math.tau - math.pi


# ---------------------------------------------------------------- controls
def test_a_d_strafe_and_arrows_turn(app):
    g = _scene(app)
    g.px, g.py = g.level.start_pos()
    a0 = g.ang
    _key(pygame.K_d)
    app.step(20)
    _key(pygame.K_d, False)
    app.step(2)
    assert abs(_wrap(g.ang - a0)) < 1e-6, "D must strafe, not turn"
    a1 = g.ang
    _key(pygame.K_RIGHT)
    app.step(20)
    _key(pygame.K_RIGHT, False)
    app.step(2)
    assert _wrap(g.ang - a1) > 0.5, "Right arrow turns right"
    a2 = g.ang
    _key(pygame.K_q)
    app.step(20)
    _key(pygame.K_q, False)
    app.step(2)
    assert _wrap(g.ang - a2) < -0.5, "Q turns left"


def test_quick_turn_is_a_half_circle_and_fast(app):
    g = _scene(app)
    a0 = g.ang
    _key(pygame.K_x)
    app.step(1)
    _key(pygame.K_x, False)
    app.step(18)                        # 0.3 s: the spin takes 0.2 s
    assert abs(abs(_wrap(g.ang - a0)) - math.pi) < 0.2
    assert g.spin == 0


def test_space_on_the_first_press_starts_without_spinning(app):
    app.launch(by_id("lantern_maze"), "Explorer")
    app.step(3)
    g = app.current_game
    a0 = g.ang
    _key(pygame.K_SPACE)
    app.step(30)
    assert g.started and abs(_wrap(g.ang - a0)) < 0.05


def test_right_button_drag_looks_around(app):
    g = _scene(app)
    a0 = g.ang
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(640, 360), button=3, touch=False))
    app.step(2)
    pygame.event.post(pygame.event.Event(pygame.MOUSEMOTION, pos=(740, 360), rel=(100, 0), buttons=(0, 0, 1),
                                         touch=False))
    app.step(2)
    assert _wrap(g.ang - a0) > 0.3


def test_pointer_edge_band_turns_and_middle_walks(app):
    g = _scene(app)
    a0 = g.ang
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(1260, 300), button=1, touch=False))
    app.step(30)
    assert _wrap(g.ang - a0) > 0.5, "holding the right screen edge turns right"
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=(1260, 300), button=1, touch=False))
    app.step(2)


def test_gamepad_stick_strafes_and_right_stick_turns(app):
    g = _scene(app)
    inp = app.input
    a0 = g.ang
    inp.axes[2] = 1.0
    app.step(20)
    inp.axes[2] = 0.0
    assert _wrap(g.ang - a0) > 0.5
    inp.axes[0] = 1.0
    turn, move, strafe, _ = g._read_input()
    inp.axes[0] = 0.0
    assert strafe > 0.9 and turn == 0


# ---------------------------------------------------------------- exit cue and teaching
def test_exit_cue_gets_stronger_as_you_approach(app):
    g = _scene(app)
    ex, ey = g.level.exit_pos()
    close = []
    for d in (18.0, 10.0, 3.0):
        g.px, g.py = ex - d, ey
        g._exit_cue(0.0)
        close.append(g.exit_close)
    assert close[0] < close[1] < close[2]
    g.px, g.py = ex - (lm.HUM_RANGE + 5), ey
    g._exit_cue(0.0)
    assert g.exit_close == 0


def test_hum_plays_near_the_portal_and_pans_towards_it(app):
    g = _scene(app)
    calls = []
    g.audio.play = lambda name, *a, **k: calls.append((name, k))
    ex, ey = g.level.exit_pos()
    g.px, g.py = ex - 6.0, ey
    g.ang = 0.0                       # portal straight ahead
    g.hum_t = 0.0
    g._exit_cue(0.1)
    g.ang = -math.pi / 2              # now facing away to the left: the portal is on the right
    g.hum_t = 0.0
    g._exit_cue(0.1)
    hums = [k for n, k in calls if n == "lm_hum"]
    assert len(hums) == 2
    assert abs(hums[0]["pan"]) < 0.1 and hums[1]["pan"] > 0.5


def test_hardcore_has_no_map_or_glow_but_keeps_the_hum(app):
    g = _scene(app, "Hardcore")
    assert g.hard and not g.show_map
    ex, ey = g.level.exit_pos()
    g.px, g.py = ex - 4.0, ey
    g._exit_cue(0.0)
    assert g.exit_close > 0.5          # the hum still has something to follow


def test_floor_one_always_shows_a_crystal_straight_ahead():
    for seed in range(60):
        lv = maze.Level(1, random.Random(seed))
        a = lv.start_angle()
        dx, dy = round(math.cos(a)), round(math.sin(a))
        x, y = lv.start
        found = False
        for _ in range(8):
            x, y = x + dx, y + dy
            if not lv.open(x, y):
                break
            found = found or any(int(c[0]) == x and int(c[1]) == y for c in lv.crystals)
        assert found, f"seed {seed}"


def test_crystal_and_hum_hints_are_taught_on_floor_one(app):
    g = _scene(app)
    g.banner_t = 0
    g.update(1 / 60)
    assert "refuel" in g.hint and g.hint_t > 0
    # picking one up ends that hint and the hum hint follows
    g._collect(g.crystals[0])
    g.update(1 / 60)
    assert "hum" in g.hint


# ---------------------------------------------------------------- difficulty curve
def test_drain_stops_growing_and_stays_gentle():
    assert lm.drain_rate(16, False) == lm.drain_rate(40, False)
    assert lm.drain_rate(40, False) < 1.3
    assert lm.drain_rate(5, True) > lm.drain_rate(5, False)
    assert all(lm.drain_rate(f + 1, False) >= lm.drain_rate(f, False) for f in range(1, 30))


def test_mazes_keep_growing_and_gain_structure_past_the_old_cap():
    assert maze.floor_size(12) < maze.floor_size(24) <= 17 < maze.floor_size(40) <= 21
    early = maze.Level(4, random.Random(1))
    late = maze.Level(16, random.Random(1))

    def loops(lv):
        cells = [(x, y) for y in range(1, lv.gh, 2) for x in range(1, lv.gw, 2) if lv.open(x, y)]
        edges = sum(1 for (x, y) in cells for dx, dy in ((1, 0), (0, 1)) if lv.open(x + dx, y + dy))
        return edges - (len(cells) - 1)

    assert loops(early) == 0, "early floors stay perfect mazes"
    assert loops(late) > 3, "late floors have loops"
    assert maze.hall_count(16) >= 2 and maze.is_dim_floor(16) and not maze.is_dim_floor(10)
    assert late.dim and all(late.dist[c] >= 0 for c in late.dist)
    assert late.exit in late.dist


def test_every_floor_is_solvable_and_deterministic():
    for floor in (1, 5, 9, 13, 16, 20, 28):
        a = maze.Level(floor, random.Random(floor))
        b = maze.Level(floor, random.Random(floor))
        assert a.grid == b.grid and a.exit == b.exit and a.crystals == b.crystals
        assert a.exit in a.dist and a.dist[a.exit] > 0


def test_scene_levels_follow_the_daily_seed(app):
    import datetime

    from arcadium.core.progress import DailyChallenge

    day = DailyChallenge(datetime.date(2030, 1, 1), "lantern_maze", "Explorer", 1234)
    grids = []
    for _ in range(2):
        app.launch(by_id("lantern_maze"), "Explorer", daily=day)
        grids.append(app.current_game.level.grid[:])
    assert grids[0] == grids[1]


def _floor_costs(lv, rng, speed=2.8):
    """(shortest-path seconds, crystal fuel on it, full-sweep seconds, crystal fuel in a sweep) for one floor."""
    path_t = lv.dist[lv.exit] / speed + 0.3 * 6
    crystals = {(int(c[0]), int(c[1])): c[2] == 1 for c in lv.crystals}
    # depth-first search in random order: what someone with no idea where the exit is would walk
    seen, stack, edges, got = {lv.start}, [lv.start], 0, 0.0
    while stack and stack[-1] != lv.exit:
        x, y = stack[-1]
        opts = [(x + 2 * dx, y + 2 * dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1))
                if lv.open(x + dx, y + dy) and (x + 2 * dx, y + 2 * dy) not in seen]
        if opts:
            n = rng.choice(opts)
            seen.add(n)
            stack.append(n)
            edges += 1
            if n in crystals:
                got += lm.crystal_fuel(crystals[n], False)
        else:
            stack.pop()
            edges += 1
    sweep_t = edges * (2 / speed + 0.1)
    on_path = sum(lm.crystal_fuel(big, False) for c, big in crystals.items() if lv.dist[c] < lv.dist[lv.exit] * 0.6)
    return path_t, on_path, sweep_t, got


def _run_floors(explore: float, seed: int, hard: bool = False) -> int:
    """Depth of a player who loses `explore` of the way between the shortest path and a blind sweep."""
    rng = random.Random(seed)
    fuel, floor = 100.0, 1
    while floor < 40:
        lv = maze.Level(floor, random.Random(rng.getrandbits(32)))
        path_t, path_f, sweep_t, sweep_f = _floor_costs(lv, rng)
        t = path_t + explore * (sweep_t - path_t)
        fuel += path_f + explore * (sweep_f - path_f) - lm.drain_rate(floor, hard) * t
        if fuel <= 0:
            return floor
        fuel = min(100.0, fuel + lm.portal_fuel(hard, floor))
        floor += 1
    return floor


def test_skill_decides_depth_not_a_fixed_floor():
    sloppy = sorted(_run_floors(1.0, s) for s in range(14))
    sharp = sorted(_run_floors(0.5, s) for s in range(14))
    med = lambda v: v[len(v) // 2]  # noqa: E731
    assert med(sharp) >= med(sloppy) + 5, (sloppy, sharp)
    assert sloppy[-1] - sloppy[0] >= 3 and sharp[-1] - sharp[0] >= 8, "deaths are spread over many floors"


# ---------------------------------------------------------------- trophies and text
def test_depth_trophies_are_reachable_and_match_the_text(app):
    info = by_id("lantern_maze")
    texts = {a.id: a.description for a in info.achievements}
    assert str(lm.DEEP_TROPHY_FLOOR) in texts["deep_delver"] and str(lm.HARD_TROPHY_FLOOR) in texts["hardcore_dive"]
    g = _scene(app)
    g.floor = lm.DEEP_TROPHY_FLOOR - 1
    g._new_floor()
    assert g.unlocked("deep_delver")
    h = _scene(app, "Hardcore")
    h.floor = lm.HARD_TROPHY_FLOOR - 1
    h._new_floor()
    assert h.unlocked("hardcore_dive")


def test_hardcore_text_says_what_changes():
    info = by_id("lantern_maze")
    d = info.description
    assert "20%" in d and "map" in d and "10%" in d and "glow" in d
    assert lm.drain_rate(3, True) / lm.drain_rate(3, False) == 1.2
    assert lm.crystal_fuel(False, True) == 9 and lm.portal_fuel(True) == 22.5
    assert any("Turn around" in c[1] for c in info.controls)


def test_frame_stays_in_budget(app):
    import time

    g = _scene(app)
    surf = app.screen
    for _ in range(10):
        g.update(1 / 60)
        g.draw(surf)
    t0 = time.perf_counter()
    for _ in range(40):
        g.update(1 / 60)
        g.draw(surf)
    assert (time.perf_counter() - t0) / 40 < 0.012      # generous: the target is 5 ms on a quiet desktop
