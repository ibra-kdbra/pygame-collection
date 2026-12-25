"""Regression tests for bugs found in the playtest audit."""

import pygame

from arcadium.games.base import discover

GAMES = {g.id: g for g in discover()}


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


def launch(app, game_id, mode=None):
    app.launch(GAMES[game_id], mode)
    app.step(3)
    return app.current_game


def test_bubble_pop_stone_only_board_always_gets_a_bomb(app):
    from arcadium.games.bubble_pop.logic import BOMB, STONE

    sc = launch(app, "bubble_pop", "Arcade")
    g = sc.grid
    for r, c, _ in list(g.cells()):
        g.rows[r][c] = None
    for c in range(4):
        g.put(0, c, STONE)
    assert sc._pick() == BOMB


def test_neon_arena_starting_key_keeps_both_bombs(app):
    for mode in GAMES["neon_arena"].modes:
        sc = launch(app, "neon_arena", mode)
        before = sc.bombs
        key(pygame.K_SPACE)
        app.step(15)
        assert sc.started and sc.bombs == before


def test_tile_rush_pits_close_before_the_stand_still_timer(app):
    from arcadium.games.tile_rush.game import FLOOR

    sc = launch(app, "tile_rush")
    for level in (1, 5, 9, 15, 30):
        sc.level = level
        here = sc.idx(sc.gx, sc.gy)
        sc.state[here] = FLOOR
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            if sc.inside(sc.gx + dx, sc.gy + dy):
                sc.state[sc.idx(sc.gx + dx, sc.gy + dy)] = FLOOR
                assert sc._begin_hop(dx, dy)
                break
        assert sc.life[here] <= sc.dwell - 0.5, level
        sc.hop = None


def test_hand_duel_read_meter_ignores_flat_predictions(app):
    sc = launch(app, "rps_duel", "Classic")
    sc.player_pick, sc.cpu_pick = sc.pool[0], sc.pool[1]
    sc._resolve()
    assert sc.read_rounds == 0 and sc.read_hits == 0


def test_depths_daily_mode_keeps_its_label(app):
    sc = launch(app, "depths", "Daily")
    assert sc.daily_run and sc.daily is None and sc.daily_label
