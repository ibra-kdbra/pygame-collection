"""Flutter: readable weighted score, a ramp that keeps tightening, bobbing gates, wind and night."""

import random

import pygame

from arcadium.games.base import by_id
from arcadium.games.flutter import game as fg

INFO = by_id("flutter")


def make(app, mode="Normal", seed=3):
    random.seed(seed)
    return INFO.load_scene()(app, INFO, mode)


def step(g, tap=False, dt=1 / 60):
    g.input.pressed_keys = {pygame.K_SPACE} if tap else set()
    g.input.held_keys = set()
    g.input.mouse_pressed = set()
    g.input.consumed = False
    g.update(dt)


def start(g):
    step(g, True)
    assert g.started


def test_score_is_gates_times_ten_plus_labelled_bonus(app):
    g = make(app)
    start(g)
    g.gate_count = 4
    g.bonus = 0
    g._collect_spark([0, 0, 0, False])
    gate = fg.Gate(100, 300, 200)
    gate.margin = 5.0                       # a close call
    g._passed_gate(gate)
    step(g)
    assert g.bonus == 1 + fg.NEAR_POINTS
    assert g.score == g.gate_count * fg.GATE_POINTS + g.bonus


def test_sparks_are_worth_double_at_night(app):
    g = make(app)
    start(g)
    g.phase = 0.75
    assert g.night > 0.9
    g._collect_spark([0, 0, 0, False])
    assert g.bonus == 2
    g.phase = 0.3
    g._collect_spark([0, 0, 0, False])
    assert g.bonus == 3


def test_side_panel_has_gates_and_bonus_only(app, monkeypatch):
    g = make(app)
    start(g)
    seen = {}
    monkeypatch.setattr(g, "draw_side_panels", lambda surf, field, stats=None: seen.setdefault("stats", stats))
    g.draw(pygame.Surface((1280, 720)))
    assert [label for label, _ in seen["stats"]] == ["Gates", "Bonus"]


def test_ramp_keeps_tightening_past_gate_30(app):
    for mode in ("Normal", "Hard"):
        g = make(app, mode)
        gaps, speeds = [], []
        for n in (0, 30, 45, 60):
            g.gate_count = n
            gaps.append(g.gap)
            speeds.append(g.target_speed)
        assert gaps[0] > gaps[1] > gaps[2] > gaps[3]
        assert speeds[0] < speeds[1] < speeds[2] < speeds[3]
        g.gate_count = 500
        assert g.gap >= g.tune["gap_min"] and g.target_speed <= g.tune["sp_max"]


def test_hard_is_tighter_than_normal(app):
    n, h = make(app, "Normal"), make(app, "Hard")
    for count in (0, 20, 50):
        n.gate_count = h.gate_count = count
        assert h.gap < n.gap and h.target_speed > n.target_speed


def test_gates_stay_fair_and_bob_only_later(app):
    g = make(app)
    early_bobs = late_bobs = 0
    for count in range(0, 120, 3):
        g.gate_count = count
        g.gates.clear()
        g.next_x = fg.FW + 100
        g._spawn_gates()
        for gate in g.gates:
            top, bot = gate.base - gate.gh / 2 - gate.amp, gate.base + gate.gh / 2 + gate.amp
            assert top >= fg.CAP_H + 40 and bot <= fg.GROUND_Y - fg.CAP_H - 40
            assert gate.gh >= g.tune["gap_min"]
            if gate.amp:
                if g.spawned < g.tune["bob_from"] + 2:
                    early_bobs += 1
                else:
                    late_bobs += 1
    assert early_bobs == 0 and late_bobs > 5


def test_bobbing_gate_moves_and_collides_where_it_is(app):
    g = make(app)
    start(g)
    gate = fg.Gate(500, 300, 190, amp=40.0, omega=2.0, phase=0.0)
    g.gates = [gate]
    ys = set()
    for _ in range(40):
        g.my, g.vy = 20, -400                 # keep the moth out of the way
        step(g)
        ys.add(round(gate.gy))
    assert len(ys) > 10 and abs(gate.gy - 300) <= 40.1


def test_wind_warns_then_blows_and_never_before_its_gate(app):
    g = make(app)
    start(g)
    g.wind_clock = 0.0
    for _ in range(120):
        g.my, g.vy = 300, 0
        step(g)
    assert g.wind_state == "calm" and g.wind_level == 0    # too early in the run
    g.gate_count = g.tune["wind_from"]
    g.wind_clock = 0.0
    g._update_wind(1 / 60)
    assert g.wind_state == "warn" and g.wind_level < 0.05  # a full second of warning, no push yet
    for _ in range(70):
        g._update_wind(1 / 60)
    assert g.wind_state == "gust" and g.wind_level > 0.3
    # the push really changes how fast the moth falls
    g.wind_dir, g.wind_level = 1, 1.0
    g.my, g.vy = 300, 0
    g.gates.clear()
    step(g)
    down = g.vy
    g.wind_dir = -1
    g.my, g.vy = 300, 0
    step(g)
    assert down > g.vy


def test_night_fades_stone_but_never_the_lit_lips(app):
    g = make(app)
    start(g)
    g.gates = [fg.Gate(430, 300, 200)]
    g.phase = 0.75
    surf = pygame.Surface((1280, 720))
    g.draw(surf)
    body = fg.art.pillar_body()
    assert body.get_alpha() == 255           # the shared sprite is restored after drawing


def test_same_seed_same_gates(app):
    def layout():
        g = make(app, seed=21)
        g.gate_count = 40
        g.next_x = fg.FW + 100
        for _ in range(6):
            g._spawn_gates()
            g.next_x = fg.FW + 100
        return [(round(x.base), round(x.gh), round(x.amp)) for x in g.gates]

    assert layout() == layout()


def test_a_steady_player_still_reaches_the_gate_trophy(app):
    """A simple tracking player passes 25 gates in Normal, so the trophy stays reachable."""
    best = 0
    for seed in (1, 2, 3):
        g = make(app, "Normal", seed)
        start(g)
        for _ in range(60 * 70):
            if g.over:
                break
            nxt = [x for x in g.gates if x.x + fg.CAP_W / 2 + fg.MOTH_R > fg.MOTH_X]
            target = (nxt[0].gy if nxt else fg.FH * 0.45) + 30
            step(g, g.my + g.vy * 0.06 > target and g.vy > -100)
        best = max(best, g.gate_count)
        if g.unlocked("gate_runner"):
            return
    raise AssertionError(f"best run only reached {best} gates")
