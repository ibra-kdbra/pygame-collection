"""Flip Lane: late ramp, link cost for misses, first-run captions and the HUD pip fix."""

import random

import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.flip_lane import game as fl

INFO = by_id("flip_lane")


def make(app, mode="Easy", seed=5, taught=False):
    random.seed(seed)
    app.storage.game_data("flip_lane")["taught"] = taught
    return INFO.load_scene()(app, INFO, mode)


def step(g, taps=False, dt=1 / 60):
    g.input.pressed_keys = {pygame.K_SPACE} if taps else set()
    g.input.held_keys = set()
    g.input.mouse_pressed = set()
    g.input.consumed = False
    g.update(dt)


def half(it):
    return fl.SQ / 2 if it.kind == "sq" else it.w / 2


def oracle(g, secs):
    """Flip as soon as the column ahead needs the other side and nothing is on the orbs."""
    for _ in range(int(secs * 60)):
        if g.over:
            break
        items = [i for i in g.items if not i.done]
        ahead = [i for i in items if i.x + half(i) > fl.OX - fl.ORB_R - 10]
        tap = False
        if ahead:
            left = min(i.x - half(i) for i in ahead)
            it = next(i for i in ahead if abs(i.x - half(i) - left) < 5)
            if it.kind == "sq":
                req = it.lane if it.col == 0 else 1 - it.lane
            else:
                ol = 1 - it.lane
                req = ol if it.col == 0 else 1 - ol
            blocking = [b for b in items if b.x + half(b) > fl.OX - fl.ORB_R - 14
                        and b.x - half(b) < fl.OX + fl.ORB_R + (14 if b.kind == "bar" else 6)]
            tap = req != g.flips % 2 and not blocking
        step(g, tap)


def test_difficulty_keeps_rising_after_100_seconds(app):
    g = make(app)
    speeds = []
    for t in (100, 160, 220):
        g.run_t = t
        speeds.append(g._speed())
    assert speeds[0] < speeds[1] < speeds[2]
    gaps = []
    for t in (40, 100, 220):
        g.run_t = t
        gaps.append(g._chain_gap())
    assert gaps[0] > gaps[1] > gaps[2]
    assert gaps[2] < 0.5          # double flips come closer than half a second


def test_late_run_spawns_quick_chains_and_short_bars(app):
    g = make(app, "Hard")
    g.started = True
    g.run_t = 150
    g.cols = 10
    chains = 0
    widths = []
    for _ in range(80):
        n = len(g.items)
        g._spawn_column()
        widths += [i.w for i in g.items[n:] if i.kind == "bar"]
        if g.chain_left > 0:
            chains += 1
            assert g.gap_t < 0.5
    assert chains >= 10
    assert max(widths) <= 140 + 30 + 1   # shrunk from the early 170 (+30 on Hard)


def test_missed_column_costs_one_link_and_zero_links_ends_the_run(app):
    g = make(app)
    g.started = True
    g.cols = 5
    g.plan = 0
    start = g.links
    # two squares of one column both miss: one link
    a = fl.Item("sq", 0, 0, fl.OX, fl.SQ, 9)
    b = fl.Item("sq", 1, 1, fl.OX, fl.SQ, 9)
    g.combo = 7
    g._miss(a)
    g._miss(b)
    assert g.links == start - 1 and g.combo == 0
    for cid in (10, 11):
        g._miss(fl.Item("sq", 0, 0, fl.OX, fl.SQ, cid))
    assert g.links == 0 and g.over and g.dead


def test_hard_has_fewer_links(app):
    assert make(app, "Hard").max_links < make(app, "Easy").max_links


def test_long_streak_mends_a_link(app):
    g = make(app)
    g.started = True
    g.links = 1
    g.combo = 19
    g._collect(fl.Item("sq", 0, 0, fl.OX, fl.SQ, 3))
    assert g.links == 2


def test_bar_death_names_the_colour(app):
    g = make(app)
    g.started = True
    g._die(1, None)
    assert g.over and "pink" in g._results["subtitle"]


def test_first_run_captions_then_never_again(app):
    g = make(app, taught=False)
    g.started = True
    for _ in range(3):
        g._spawn_column()
    assert g.hint_cols == {0, 1, 2}
    # clearing the gate (column 2) counts as learned
    gate = next(i for i in g.items if i.kind == "bar")
    g._clear_gate(gate)
    assert app.storage.game_data("flip_lane")["taught"] is True
    again = make(app, taught=True)
    again.started = True
    again._spawn_column()
    assert not again.hint_cols


def test_combo_pips_do_not_cover_the_multiplier_value(app, monkeypatch):
    g = make(app)
    g.started = True
    g.combo = 7
    tiles, dots = [], []
    real_stat, real_circle = fl.hud.stat, fl.draw.circle

    def stat(surf, rect, *a, **k):
        r = real_stat(surf, rect, *a, **k)
        tiles.append((a[0], r))
        return r

    monkeypatch.setattr(fl.hud, "stat", stat)
    monkeypatch.setattr(fl.draw, "circle", lambda s, c, p, r, w=0: dots.append((p, r)) or real_circle(s, c, p, r, w))
    g._draw_hud(pygame.Surface((1280, 720)))
    combo = next(r for label, r in tiles if label.startswith("Combo"))
    pips = [p for p, r in dots if r == 4]
    assert len(pips) == 5 and all(p[1] > combo.bottom for p in pips)


def test_same_seed_gives_the_same_columns(app):
    def layout():
        g = make(app, seed=77)
        g.started = True
        g.run_t = 120
        for _ in range(20):
            g._spawn_column()
        return [(i.kind, i.col, i.lane, i.w) for i in g.items]

    assert layout() == layout()


@pytest.mark.parametrize("mode", ["Easy", "Hard"])
def test_late_patterns_are_fair_for_a_prompt_player(app, mode):
    """A player who flips the moment the rail is clear survives the 150 s patterns."""
    g = make(app, mode)
    step(g, True)
    g.run_t = 150
    oracle(g, 40)
    assert not g.over
    assert g.cols > 15 and g.flips > 8     # the run really played out


def test_idle_player_still_dies_early(app):
    g = make(app)
    step(g, True)
    for _ in range(60 * 30):
        step(g)
        if g.over:
            break
    assert g.over
