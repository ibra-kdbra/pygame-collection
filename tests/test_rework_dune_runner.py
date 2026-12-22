"""Dune Runner: jump buffer, honest drone rules, sinkholes with coyote time, a late second axis, cheats."""

import random

import pygame

from arcadium.games.base import by_id
from arcadium.games.dune_runner import game as dr

INFO = by_id("dune_runner")


def make(app, seed=4):
    random.seed(seed)
    return INFO.load_scene()(app, INFO, None)


def step(g, jump=False, held=False, duck=False, dt=1 / 60):
    pressed, holding = set(), set()
    if jump:
        pressed.add(pygame.K_SPACE)
    if held or jump:
        holding.add(pygame.K_SPACE)
    if duck:
        holding.add(pygame.K_DOWN)
    g.input.pressed_keys = pressed
    g.input.held_keys = holding
    g.input.mouse_pressed = set()
    g.input.consumed = False
    g.update(dt)


def start(g):
    step(g, jump=True)
    assert g.started
    for _ in range(60):
        step(g)
    assert g.on_ground
    g.obstacles.clear()
    g.cooldown = 1e9


def test_jump_pressed_just_before_landing_still_jumps(app):
    g = make(app)
    start(g)
    step(g, jump=True)
    # fall until about 0.1 s before touchdown, then press again
    while g.fy < dr.GROUND_Y - 60 or g.vy < 0:
        step(g)
    while g.fy < dr.GROUND_Y - 12 and not g.on_ground:
        step(g)
    jumps = g.jumps
    step(g, jump=True)
    for _ in range(30):
        step(g)
        if g.jumps > jumps:
            break
    assert g.jumps == jumps + 1


def test_a_very_early_press_is_not_remembered(app):
    g = make(app)
    start(g)
    step(g, jump=True)
    while g.vy < 0:
        step(g)
    jumps = g.jumps
    step(g, jump=True)                      # at the apex, far above the ground
    for _ in range(80):
        step(g)
    assert g.jumps == jumps


def test_low_drones_are_jumped_and_high_drones_are_ducked(app):
    g = make(app)
    start(g)
    mid, low = dr.Obstacle("drone_mid", dr.FOX_X - 40), dr.Obstacle("drone_low", dr.FOX_X - 40)
    stand = pygame.Rect(dr.FOX_X - dr.STAND_W // 2, dr.GROUND_Y - dr.STAND_H, dr.STAND_W, dr.STAND_H)
    duck = pygame.Rect(dr.FOX_X - dr.STAND_W // 2, dr.GROUND_Y - dr.DUCK_H, dr.DUCK_W, dr.DUCK_H)
    for phase in (0.0, 1.57, 3.14, 4.71):          # at every point of the bob
        mid.phase = low.phase = phase
        assert mid.rect().colliderect(stand) and not mid.rect().colliderect(duck)
        assert low.rect().colliderect(stand) and low.rect().colliderect(duck)
    assert "Duck" in dr.HINTS["drone_mid"] and "Jump" in dr.HINTS["drone_low"]


def test_drone_sprites_are_distinct(app):
    assert dr.art.drone(False) is not dr.art.drone(True)
    a, b = dr.art.drone(False), dr.art.drone(True)
    assert pygame.image.tobytes(a, "RGBA") != pygame.image.tobytes(b, "RGBA")


def test_hint_shows_on_first_encounter_then_stops_after_a_few_runs(app):
    g = make(app)
    start(g)
    app.storage.game_data("dune_runner").pop("hints", None)
    for run in range(dr.HINT_RUNS + 1):
        g = make(app)
        start(g)
        o = dr.Obstacle("drone_low", dr.WIDTH - 200)
        g.obstacles.append(o)
        g._teach(o)
        assert (g.hint_left > 0) == (run < dr.HINT_RUNS)


def test_ducking_under_a_high_drone_survives_and_low_drone_kills_a_duck(app):
    g = make(app)
    start(g)
    g.obstacles.append(dr.Obstacle("drone_mid", dr.FOX_X + 300))
    for _ in range(120):
        step(g, duck=True)
    assert not g.dead
    g = make(app)
    start(g)
    g.obstacles.append(dr.Obstacle("drone_low", dr.FOX_X + 300))
    for _ in range(120):
        step(g, duck=True)
    assert g.dead


def sinkhole_run(app, lead, width=380.0, speed=900.0):
    """Press jump when the pit edge is ``lead`` seconds away; True if the fox lived."""
    g = make(app)
    start(g)
    g.speed = speed
    g.obstacles.append(dr.Obstacle("pit", dr.FOX_X + 700, width))
    pressed = False
    for _ in range(200):
        g.speed = speed
        pit = g.obstacles[0] if g.obstacles else None
        go = bool(pit) and not pressed and pit.x - dr.FOX_X <= speed * lead
        pressed = pressed or go
        step(g, jump=go, held=pressed and not g.on_ground)
        if g.dead:
            return False
    return True


def test_sinkhole_kills_a_runner_who_never_jumps_and_a_held_jump_clears_it(app):
    g = make(app)
    start(g)
    g.obstacles.append(dr.Obstacle("pit", dr.FOX_X + 300, 300))
    for _ in range(200):
        step(g)
    assert g.dead and g.pit_death
    assert sinkhole_run(app, 0.1)


def test_coyote_time_forgives_a_jump_just_after_the_edge(app):
    assert sinkhole_run(app, -0.05)           # fox is already over the hole when the jump lands
    assert not sinkhole_run(app, -0.2)        # too late is still too late


def test_second_axis_appears_late_not_early(app):
    def kinds(t, n=150):
        g = make(app, seed=9)
        g.t = g.course_t = t
        g.plan.clear()
        seen = []
        for _ in range(n):
            if not g.plan:
                g._refill_plan()
            seen.append(g.plan.pop(0)[0])
        return seen

    early = kinds(40)
    late = kinds(200)
    assert "pit" not in early
    assert late.count("pit") >= 5
    # patterns carry explicit tight edge gaps only in the late game
    g = make(app)
    g.t = g.course_t = 40
    g.plan.clear()
    for _ in range(100):
        g._refill_plan()
    assert all(edge is None for _, edge in g.plan)
    g.t = g.course_t = 200
    g.plan.clear()
    for _ in range(100):
        g._refill_plan()
    assert any(edge is not None and edge < 0.65 for _, edge in g.plan)


def test_speed_keeps_creeping_after_the_old_plateau(app):
    g = make(app)
    speeds = []
    for t in (100, 150, 250, 400):
        g.t = t
        speeds.append(g.target_speed)
    assert speeds[1] < speeds[2] < speeds[3] <= 1200
    g.course_t = 100
    assert g._late() < 0.3
    g.course_t = 300
    assert g._late() == 1.0


def test_planned_pairs_leave_room_to_land_and_rejump(app):
    """Time between one obstacle clearing the fox and the next arriving is at least half a second (hops)."""
    g = make(app)
    g.t = g.course_t = 160
    g.speed = g.course_v = 900.0
    for a, b in (("cactus_a", "cactus_a"), ("drone_mid", "drone_low"), ("drone_low", "drone_mid"), ("pit", "spire_s")):
        first = dr.Obstacle(a, 0, 300)
        d = g._delay_dist(first, b, 0.55)
        va = 900.0 + (150.0 if first.flyer else 0.0)
        vb = 900.0 + (150.0 if b.startswith("drone") else 0.0)
        run = dr.WIDTH + 60 - dr.FOX_X
        arrive_a = (run + first.w) / va                 # first obstacle fully past the fox
        arrive_b = d / 900.0 + run / vb                  # second one reaches the fox
        assert arrive_b - arrive_a > 0.5


def test_autopilot_cheat_still_runs_and_disables_trophies(app):
    g = make(app)
    start(g)
    g.cheats["autopilot"] = True
    g.cheated = True
    for _ in range(60 * 40):
        step(g)
        if g.dead:
            break
    assert not g.dead
    assert not g.unlocked("first_dodge") and not g.unlocked("distance_3000")
    g._crash(dr.Obstacle("spire_s", 0))
    assert g._results["subtitle"].startswith("Cheats were used")


def test_typing_a_code_sets_cheated_and_keeps_the_secret_trophy(app):
    g = make(app)
    start(g)
    for ch in "IMMORTAL":
        g.handle(pygame.event.Event(pygame.KEYDOWN, key=getattr(pygame, f"K_{ch.lower()}"), mod=0, unicode=ch))
    assert g.cheated and g.cheats["immortal"]
    assert g.unlocked("secret_word")


def test_same_seed_same_obstacles(app):
    def layout():
        g = make(app, seed=31)
        g.t = 170
        out = []
        for _ in range(40):
            if not g.plan:
                g._refill_plan()
            out.append(g.plan.pop(0))
        return out

    assert layout() == layout()
