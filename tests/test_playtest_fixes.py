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


def test_blockfall_start_key_is_not_a_move(app):
    sc = launch(app, "blockfall", "Marathon")
    y0 = sc.piece.y
    key(pygame.K_SPACE)            # Space is hard drop once the run is going
    app.step(2)
    assert sc.started
    assert sc.piece is not None and sc.piece.y == y0
    assert not any(any(row) for row in sc.grid)


def test_blockfall_hold_into_a_blocked_spawn_ends_the_run_cleanly(app):
    import arcadium.games.blockfall.logic as L

    sc = launch(app, "blockfall", "Marathon")
    key(pygame.K_DOWN)
    app.step(2)
    assert sc.started
    for y in range(L.ROWS):
        for x in range(L.COLS):
            if (x, y) not in {(c, r) for c, r in sc.piece.cells()}:
                sc.grid[y][x] = 1
    sc.hold_kind = "I" if sc.piece.kind != "I" else "T"   # a different shape cannot fit the freed cells
    sc.can_hold = True
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_c, mod=0, unicode="c", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_LEFT, mod=0, unicode="", scancode=0))
    app.step(3)                     # used to raise AttributeError on the dead piece
    assert sc.piece is None and sc.over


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


def test_minefield_long_press_flags_on_touch_only(app):
    from arcadium.games.minefield.logic import FLAG

    sc = launch(app, "minefield", "Beginner")
    pos = sc.cell_rect(0).center
    for touch, expect in ((False, False), (True, True)):
        sc.field.state[0] = 0
        sc.press = None
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=touch))
        app.step(40)               # longer than the long-press time
        assert (sc.field.state[0] == FLAG) is expect, touch
        pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=touch))
        app.step(2)
        if sc.over:
            break
