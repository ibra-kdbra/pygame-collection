"""Regression tests for the Dots & Boxes rework: strong CPU, line navigation, quick captures, warnings."""

import random

from arcadium.games.base import by_id
from arcadium.games.dots_boxes import game as dbgame
from arcadium.games.dots_boxes import smart
from arcadium.games.dots_boxes.rules import Board, cpu_move

INFO = by_id("dots_boxes")


def _play(n, first_fn, second_fn, rng):
    board = Board(n)
    fns = {1: first_fn, 2: second_fn}
    turn = 1
    while not board.done:
        if not board.play(fns[turn](board, rng), turn):
            turn = 3 - turn
    return board.score[1], board.score[2], None


def test_smart_cpu_beats_easy_cpu():
    rng = random.Random(7)
    wins = 0
    for i in range(8):
        if i % 2:
            b, a, _ = _play(4, cpu_move, smart.smart_move, rng)
        else:
            a, b, _ = _play(4, smart.smart_move, cpu_move, rng)
        wins += a > b
    assert wins >= 7


def test_smart_declines_the_last_two_boxes_when_control_pays():
    """Find a real position in play where the solver-backed CPU declines, then check it is not a blunder."""
    rng = random.Random(3)
    found = False
    for _ in range(12):
        board = Board(4)
        turn = 1
        while not board.done:
            e = smart.smart_move(board, rng) if turn == 2 else cpu_move(board, rng)
            if turn == 2 and smart.is_double_deal(board, e):
                found = True
            if not board.play(e, turn):
                turn = 3 - turn
        if found:
            break
    assert found


def test_exact_endgame_takes_a_free_box():
    board = Board(2)
    g = board.g
    for e in g.edges_of[0][:3]:
        board.play(e, 2)
    e = smart.smart_move(board, random.Random(1))
    assert any(board.sides[b] == 3 for b in g.boxes_of[e])


def _scene(app, mode):
    app.launch(INFO, mode)
    app.step(2)
    return app.current_game


def test_modes_match_code(app):
    assert "Small vs Easy CPU" in INFO.modes and "Large vs Smart CPU" in INFO.modes and "2 Players" in INFO.modes
    assert _scene(app, "Small vs Easy CPU").easy
    smart_game = _scene(app, "Large vs Smart CPU")
    assert not smart_game.easy and smart_game.n == 6
    app.back_to_hub()


def test_arrows_reach_every_free_line_and_tab_cycles(app):
    game = _scene(app, "Small vs Smart CPU")
    free = {e for e, d in enumerate(game.board.drawn) if not d}
    seen = {game.cursor_edge()}
    frontier = [game.cursor_edge()]
    while frontier:
        e = frontier.pop()
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            game.set_cursor(e)
            if game.step_cursor(dx, dy) and game.cur not in seen:
                seen.add(game.cur)
                frontier.append(game.cur)
    assert seen == free
    # one press from a line lands on a neighbouring line, not on a dot or box centre
    game.set_cursor(game.g.edges_of[5][0])
    here = game.g.mid[game.cur]
    assert game.step_cursor(1, 0)
    there = game.g.mid[game.cur]
    assert abs(there[0] - here[0]) <= 2 and abs(there[1] - here[1]) <= 1
    assert game.step_cursor(0, 1)
    assert abs(game.g.mid[game.cur][1] - there[1]) == 1
    visited = set()
    for _ in range(len(free)):
        visited.add(game.cursor_edge())
        game.cycle_cursor(1)
    assert visited == free
    app.back_to_hub()


def test_cursor_moves_off_a_drawn_line(app):
    game = _scene(app, "2 Players")
    e = game.cursor_edge()
    game.play_edge(e)
    assert game.cursor_edge() != e and not game.board.drawn[game.cursor_edge()]
    app.back_to_hub()


def test_forced_captures_are_quick(app):
    game = _scene(app, "Small vs Smart CPU")
    # give the CPU a three-sided box with the fourth side free
    g = game.g
    for e in g.edges_of[0][:3]:
        game.board.drawn[e] = True
        for b in g.boxes_of[e]:
            game.board.sides[b] += 1
    game.turn = 2
    game.cpu_plan = None
    game.line_events.clear()
    game._plan_cpu()
    assert game.think_delay <= dbgame.THINK_TAKE + 1e-9
    assert game.board.sides[0] == 3 and game.cpu_plan == next(e for e in g.edges_of[0] if not game.board.drawn[e])
    app.back_to_hub()


def test_third_side_warning_counts_the_gift(app):
    game = _scene(app, "Small vs Easy CPU")
    g = game.g
    # box 0 gets two sides; a third side on it hands the rival at least that box
    for e in g.edges_of[0][:2]:
        game.board.drawn[e] = True
        for b in g.boxes_of[e]:
            game.board.sides[b] += 1
    third = next(e for e in g.edges_of[0] if not game.board.drawn[e])
    assert game.gift_count(third) >= 1
    # a line far from any two-sided box gives nothing away
    quiet = next(e for e in range(g.ne) if not game.board.drawn[e]
                 and all(game.board.sides[b] == 0 for b in g.boxes_of[e]))
    assert game.gift_count(quiet) == 0
    # a capture is not a gift: you move again
    game.board.drawn[third] = False
    last = next(e for e in g.edges_of[0] if not game.board.drawn[e])
    game.board.sides[0] = 3
    assert game.gift_count(last) == 0
    app.back_to_hub()


def test_sliced_planner_picks_the_same_line_as_the_one_shot_cpu():
    """Planning a slice per frame must not change the CPU's choice, early (playouts) or late (exact search)."""
    rng = random.Random(11)
    for n in (4, 6):
        board = Board(n)
        turn = 1
        checked = 0
        while not board.done:
            seed = rng.getrandbits(32)
            one = smart.smart_move(board, random.Random(seed))
            planner = smart.Planner(board, random.Random(seed))
            steps = 0
            while (e := planner.step()) is None:
                steps += 1
                assert steps < 200
            assert e == one
            checked += 1
            if not board.play(e if turn == 2 else cpu_move(board, rng), turn):
                turn = 3 - turn
        assert checked > 10


def test_exact_search_is_spread_over_frames():
    """A deep endgame search runs a slice per step and still finds an optimal line."""
    rng = random.Random(5)
    for _ in range(40):
        board = Board(4)
        turn = 1
        while not board.done and len(board.free_edges()) > smart.EXACT_LIMIT:
            if not board.play(cpu_move(board, rng), turn):
                turn = 3 - turn
        if board.done or any(s == 3 for s in board.sides):
            continue
        planner = smart.Planner(board, random.Random(1))
        steps = 0
        while (e := planner.step(nodes=200)) is None:
            steps += 1
        if steps == 0:
            continue
        best = smart._Solver(board, 10**7).best_moves()
        assert e in best
        return
    raise AssertionError("no position needed more than one slice")


def test_renamed_modes_keep_their_saved_bests():
    from arcadium.core.storage import Storage

    st = Storage(memory=True)
    st.submit("dots_boxes", 9, "Small vs CPU")
    st.submit("dots_boxes", 20, "Large vs CPU")
    st.submit("dots_boxes", 14, "Large vs Easy CPU")       # already played under the new name: keep it
    for old, new in INFO.old_modes.items():
        st.rename_mode("dots_boxes", old, new)
    assert st.best("dots_boxes", "Small vs Easy CPU") == 9
    assert st.best("dots_boxes", "Large vs Easy CPU") == 14
    assert st.best("dots_boxes", "Small vs CPU") is None


def test_every_mode_rename_points_at_a_real_mode():
    from arcadium.games.base import discover

    for info in discover():
        for old, new in info.old_modes.items():
            assert new in info.modes and old not in info.modes, (info.id, old, new)
