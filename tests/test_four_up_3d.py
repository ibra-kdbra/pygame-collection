"""Four Up on the engine: the same rules in both windows, discs that lie where the rules put them, every way of pointing at a
column, the winning four, and the slat that empties the frame."""

import random

import numpy as np
import pygame
import pytest

from arcadium.games.base import by_id
from arcadium.games.four_up import _SCRIPT, art3d, hud3d, view3d
from arcadium.games.four_up import game as rules
from arcadium.games.four_up import logic as L

from .conftest import close_engine, needs_graphics

INFO = by_id("four_up")
SHAPES = [(1280, 360), (640, 360), (480, 360), (360, 360), (202, 360)]          # 32:9, 16:9, 4:3, square, upright


def _app(size=(640, 360)):
    from arcadium.app import App
    from arcadium.core.storage import Storage

    needs_graphics()
    st = Storage(memory=True)
    st.game("four_up")["seen_help"] = True
    a = App(headless=True, audio=False, engine=True, storage=st, window_size=size)
    return a


@pytest.fixture(scope="module")
def engine():
    a = _app()
    yield a
    close_engine(a)


def _fresh(a, mode="2 Players", device="mouse"):
    """A run in the engine window, with the first turn begun."""
    random.seed(4)
    old = a.current_game
    a.launch(INFO, mode, replace=old is not None)
    while a.current_game in (old, None):
        a.step(1)
    a.step(2)
    a.input.last_device = device
    _until(a.current_game, "turn")
    return a.current_game


def _until(g, state: str, most: int = 900) -> None:
    for _ in range(most):
        if g.state == state:
            return
        g.update(1 / 60)
    raise AssertionError((g.state, state))


def _play(g, columns) -> None:
    for c in columns:
        _until(g, "turn")
        assert g._drop(c), c
        _until(g, "drop")
        for _ in range(900):
            g.update(1 / 60)
            if g.state != "drop":
                break


FOUR = [0, 0, 1, 1, 2, 2, 3]          # along the bottom row for the first player


def _send(kind, **kw) -> None:
    pygame.event.post(pygame.event.Event(kind, **kw))


def _key(a, key) -> None:
    for kind in (pygame.KEYDOWN, pygame.KEYUP):
        _send(kind, key=key, mod=0, unicode="", scancode=0)
    a.step(2)


def _on_screen(g, p):
    """Where a place in the world is, in UI pixels."""
    cam, (w, h) = g.view.camera(), g.view.ui_size
    q = cam.projection(w / h) @ cam.view() @ np.append(p, 1.0)
    return (q[0] / q[3] * 0.5 + 0.5) * w, (0.5 - q[1] / q[3] * 0.5) * h


def _window(a, g, column, row=2):
    """Where in the window (its own pixels) a hole is."""
    x, y = _on_screen(g, (*art3d.spot(column, row), art3d.GAP + art3d.BOARD))
    k = a.engine.window_size[1] / 1080
    return round(x * k), round(y * k)


def _click(a, pos, touch=False) -> None:
    _send(pygame.MOUSEBUTTONDOWN, pos=pos, button=1, touch=touch)
    a.step(1)
    _send(pygame.MOUSEBUTTONUP, pos=pos, button=1, touch=touch)
    a.step(1)


def _resting(g) -> dict:
    return {(d.c, d.r): d.p for d in g.discs}


# ---------------------------------------------------------------- the rules and where things lie
@pytest.mark.parametrize("mode", INFO.modes)
def test_both_windows_play_the_same_game(app, engine, mode):
    columns = [3, 3, 2, 4, 4, 1, 5]
    games = []
    for g in (rules.FourUp(app, INFO, mode), _fresh(engine, mode)):
        random.seed(2)
        g._turn_update = lambda dt: None          # (the CPU keeps its hands off)
        _play(g, columns)
        games.append(g)
    flat, deep = games
    assert flat.view is None and deep.view is not None
    assert flat.board.cells == deep.board.cells and flat.total_discs == deep.total_discs == len(columns)
    assert deep.view.hour.name == {"Vs CPU": "Morning", "Vs CPU Hard": "Firing night", "2 Players": "Evening"}[mode]


def test_a_disc_comes_to_lie_where_the_rules_put_it(engine):
    g = _fresh(engine)
    _play(g, [3, 3, 3, 0])
    for _ in range(60):
        g.update(1 / 60)
    shown = view3d.pieces(g)[:len(g.discs)]
    for d, (p, x, y, z, *_) in zip(g.discs, shown, strict=True):
        assert p == d.p == g.board.cells[d.c][d.r] and z == 0.0
        assert (x, y) == pytest.approx(art3d.spot(d.c, d.r))


def test_a_disc_settles_once_and_never_bounces_high(engine):
    g = _fresh(engine)
    g._drop(6)
    d, heights = g.discs[-1], []
    while not d.settled:
        g._update_discs(1 / 240)
        if d.landed:
            heights.append(view3d.height(d.y) - art3d.spot(d.c, d.r)[1])
    assert 0.002 < max(heights) < 0.012 and d.bounces == 2


def test_the_ghost_and_the_waiting_disc_follow_the_column(engine):
    g = _fresh(engine)
    g.sel = 5
    for _ in range(60):
        g.update(1 / 60)
    player, x, y, *_ = view3d.pieces(g)[-1]
    assert player == g.board.to_move and x == pytest.approx(art3d.spot(5, 0)[0], abs=1e-3) and y > art3d.TOP + art3d.DISC


# ---------------------------------------------------------------- pointing at it
@pytest.mark.parametrize("size", SHAPES)
def test_the_pointer_finds_the_column_you_see_in_every_window(engine, size):
    g = _fresh(engine)
    view = g.view
    view.ui_size = (size[0] * 3, size[1] * 3)
    for c in range(L.W):
        for r in (0, L.H - 1, L.H + 0.5):                       # the lowest hole, the highest and where the disc waits
            for dx in (-0.4, 0.0, 0.4):
                assert view.column_at(_on_screen(g, (*art3d.spot(c + dx, r), 0.01))) == c, (c, r, dx)
    assert view.column_at(_on_screen(g, (*art3d.spot(-1, 2), 0.0))) is None
    assert view.column_at(_on_screen(g, (*art3d.spot(L.W, 2), 0.0))) is None
    assert view.column_at(_on_screen(g, (0.0, 0.0, 0.5))) is None          # (the table)


@pytest.mark.parametrize("size", SHAPES)
def test_the_frame_the_piles_and_the_rounds_won_are_in_every_window(engine, size):
    g = _fresh(engine)
    view = g.view
    w, h = view.ui_size = (size[0] * 3, size[1] * 3)
    corners = [(s * (art3d.HALF_W + 0.04), y, 0.0) for s in (-1, 1) for y in (0.0, art3d.TOP + 0.03)]
    if view.narrow:
        corners += [(s * (art3d.ASIDE + 0.16), y, z) for s in (-1, 1) for y, z in ((0.22, art3d.FRONT), (0.0, art3d.FRONT + 0.15))]
    else:
        corners += [(s * (art3d.PILES + 0.08), y, z) for s in (-1, 1) for y, z in ((0.22, 0.0), (0.0, 0.33))]
    for p in corners:
        x, y = _on_screen(g, p)
        assert 0 <= x <= w and 0 <= y <= h, (p, x, y)


@pytest.mark.parametrize("touch", [False, True])
def test_a_mouse_and_a_finger_drop_into_the_column_they_let_go_of(engine, touch):
    g = _fresh(engine, device="touch" if touch else "mouse")
    _click(engine, _window(engine, g, 5), touch=touch)
    assert _resting(g) == {(5, 0): 0}


def test_arrows_space_numbers_and_a_gamepad_drop_too(engine):
    g = _fresh(engine, device="keyboard")
    _key(engine, pygame.K_RIGHT)
    _key(engine, pygame.K_SPACE)
    assert _resting(g) == {(4, 0): 0}
    _until(g, "turn")
    _key(engine, pygame.K_1)
    assert _resting(g)[0, 0] == 1
    _until(g, "turn")
    for button in (pygame.CONTROLLER_BUTTON_DPAD_LEFT, pygame.CONTROLLER_BUTTON_A):
        for kind in (pygame.CONTROLLERBUTTONDOWN, pygame.CONTROLLERBUTTONUP):
            _send(kind, button=button, instance_id=0)
        engine.step(2)
    assert len(g.discs) == 3 and g.discs[-1].c < 4


def test_a_finger_can_pause(engine, monkeypatch):
    g = _fresh(engine, device="touch")
    paused = []
    monkeypatch.setattr(engine, "auto_pause", lambda *q: paused.append(1))
    x, y, w, h = g.view.hud.buttons()["pause"]
    k = engine.engine.window_size[1] / 1080
    _click(engine, (round((x + w / 2) * k), round((y + h / 2) * k)), touch=True)
    assert paused and not g.discs


# ---------------------------------------------------------------- the end of a round
def test_the_four_stands_out_without_colour_and_the_rest_steps_back(engine):
    g = _fresh(engine)
    _play(g, FOUR)
    for _ in range(40):
        g.update(1 / 60)
    assert g.state == "round_end" and sorted(g.line) == [(c, 0) for c in range(4)]
    lit = {(d.c, d.r): piece[5] for d, piece in zip(g.discs, view3d.pieces(g), strict=True)}
    assert all(v == 1.0 if cell in g.line else v < 0.4 for cell, v in lit.items())
    place = g.view.kit.place
    laid = []
    real = place.four
    place.four = lambda r, line, shown: laid.append((line, shown)) or real(r, line, shown)
    try:
        engine.step(1)
    finally:
        del place.four
    assert laid and sorted(laid[0][0]) == sorted(g.line) and min(laid[0][1]) == 1.0


def test_the_slat_is_pulled_and_the_next_round_begins_with_an_empty_frame(engine):
    g = _fresh(engine)
    _play(g, FOUR)
    _until(g, "clear")
    assert view3d.pulled(g) == 0.0 and len(view3d.pieces(g)) == len(FOUR)
    heights = []
    for _ in range(30):
        g.update(1 / 60)
        heights.append(sum(p[2] for p in view3d.pieces(g)))
    assert view3d.pulled(g) == 1.0 and heights == sorted(heights, reverse=True) and len(view3d.pieces(g)) < len(FOUR) + 1
    for _ in range(20):
        g.update(1 / 60)
    assert g.state == "clear" and len(view3d.pieces(g)) == 0, "all of it is in the box before the next round"
    _until(g, "serve")
    assert g.round == 2 and not g.discs and g.wins == [1, 0]
    for _ in range(30):
        g.update(1 / 60)
    assert view3d.pulled(g) == 0.0


def test_the_end_of_a_round_can_be_skipped(engine):
    g = _fresh(engine, device="keyboard")
    _play(g, FOUR)
    for _ in range(60):
        g.update(1 / 60)
    _key(engine, pygame.K_SPACE)
    assert g.state == "clear"
    _key(engine, pygame.K_SPACE)
    assert g.state == "serve" and g.round == 2 and not g.discs


def test_reduced_motion_is_short_and_calm(engine):
    engine.settings["reduced_motion"] = True
    try:
        g = _fresh(engine)
        _play(g, FOUR)
        _until(g, "clear")
        g.update(0.35)
        left = view3d.pieces(g)
        assert len(left) == len(FOUR) and len({round(p[2] - art3d.spot(0, d.r)[1], 4) for d, p in zip(g.discs, left, strict=True)}) == 1     # all together
        assert max(abs(p[4]) for p in left) <= 0.06                     # and none of them turns
        n = 0
        while g.state == "clear":
            g.update(1 / 60)
            n += 1
        assert n / 60 + 0.35 <= rules.CLEAR_CALM + 0.05 < rules.CLEAR_TIME
    finally:
        engine.settings["reduced_motion"] = False


def test_the_board_of_the_last_round_stays_up_behind_the_results(engine):
    g = _fresh(engine)
    g.wins, g.round = [2, 0], 3
    _play(g, FOUR)
    for _ in range(600):
        g.update(1 / 60)
        if g.over:
            break
    assert g.over and g.state == "match_end" and len(view3d.pieces(g)) == len(FOUR)
    engine.step(60)
    assert engine.stack[-1] is g                                    # the match is told on the table first
    for _ in range(round(rules.SHOWN * 60)):
        g.update(1 / 60)
    assert engine.stack[-1] is not g and g in engine.stack          # and the results come by themselves


def test_the_classic_window_has_no_slat_to_wait_for(app):
    random.seed(1)
    g = rules.FourUp(app, INFO, "2 Players")
    _play(g, FOUR)
    seen = set()
    for _ in range(300):
        g.update(1 / 60)
        seen.add(g.state)
    assert "clear" not in seen and g.round == 2


# ---------------------------------------------------------------- the place
# ---------------------------------------------------------------------------- what is heard and felt
def _listen(g, monkeypatch) -> tuple[list, list]:
    """Everything the game asks to be heard (when, what, how), and felt. The workshop keeps quiet meanwhile."""
    heard, felt, at = [], [], [0.0]
    update = g.update
    monkeypatch.setattr(g, "update", lambda dt: (at.__setitem__(0, at[0] + dt), update(dt))[1])
    monkeypatch.setattr(g.place, "update", lambda *_: None)
    monkeypatch.setattr(g, "unlock", lambda *_: False)
    monkeypatch.setattr(g.audio, "play", lambda name, *v, **k: heard.append((at[0], name, k)))
    monkeypatch.setattr(g.input, "rumble", lambda *v: felt.append(v))
    return heard, felt


def test_a_round_is_heard_from_the_hand_to_the_box(engine, monkeypatch):
    g = _fresh(engine)
    heard, felt = _listen(g, monkeypatch)
    _play(g, FOUR)
    _until(g, "clear")
    _until(g, "turn")
    names = [n for _t, n, _k in heard]
    assert names == ["fu_let", "fu_wood", "fu_let", "fu_land"] * 3 + ["fu_let", "fu_wood"] + ["fu_ring"] * 4 + ["fu_bead", "fu_slat", "fu_box_few", "fu_shut"]
    assert len(felt) == 7 + 4 + 1                                # every landing, every ring and the box
    lands = [k for _t, n, k in heard if n == "fu_land"]
    assert lands[0]["pan"] < lands[-1]["pan"]                    # from where it happens


def test_a_disc_sounds_higher_the_higher_it_lies(engine, monkeypatch):
    g = _fresh(engine)
    heard, _felt = _listen(g, monkeypatch)
    _play(g, [3] * 6)
    mine = [k["pitch"] for _t, n, k in heard if n in ("fu_land", "fu_wood")][::2]
    assert mine == sorted(mine) and mine[0] < mine[-1]


def test_the_box_is_heard_when_the_discs_reach_it(engine, monkeypatch):
    g = _fresh(engine)
    heard, _felt = _listen(g, monkeypatch)
    _play(g, FOUR)
    _until(g, "clear")
    before, box = len(view3d.pieces(g)), None
    while g.state == "clear":
        g.update(1 / 60)
        if len(view3d.pieces(g)) < before and box is None:
            box = g.state_t
    slat = next(t for t, n, _k in heard if n == "fu_slat")
    assert abs(next(t for t, n, _k in heard if n.startswith("fu_box")) - slat - box) < 0.12


def test_the_bead_touches_the_rail_when_it_is_heard(engine):
    g = _fresh(engine)
    _play(g, FOUR)
    high = []
    while g.line_t < rules.BEAD + 0.1:
        high.append(view3d.bead(g))
        g.update(1 / 60)
    assert high[0][0] == 0 and high[0][1] > 1.0 and high[-1][1] == 0.0          # out of sight at first
    assert [h for _p, h in high] == sorted((h for _p, h in high), reverse=True)


@pytest.mark.parametrize(("winner", "sound"), [(0, "fu_won"), (1, "fu_lost")])
@pytest.mark.parametrize("hurry", [False, True])
def test_the_end_of_a_match_is_heard_once_even_in_a_hurry(engine, monkeypatch, winner, sound, hurry):
    g = _fresh(engine, "Vs CPU")
    heard, _felt = _listen(g, monkeypatch)
    g.wins = [2, 2]
    g.line = [(0, 0), (1, 0), (2, 0), (3, 0)]
    monkeypatch.setattr(g.board, "winning_line", lambda: g.line)
    monkeypatch.setattr(hud3d, "lesson", lambda _g: ("", None, None))           # (no disc was dropped: there is nothing to learn)
    g._end_round(winner)
    if hurry:
        g._advance()
    for _ in range(300):
        g.update(1 / 60)
        if g.state == "match_end":
            break
    assert [n for _t, n, _k in heard if n in ("fu_won", "fu_lost")] == [sound]
    engine.back_to_hub()


def test_a_full_column_says_no_and_looking_along_the_columns_is_silent(engine, monkeypatch):
    g = _fresh(engine, device="keyboard")
    _play(g, [3] * 6)
    _until(g, "turn")
    heard, felt = _listen(g, monkeypatch)
    g._move_sel(1)
    g._move_sel(-1)
    assert not heard
    g._try_drop(3)
    assert [n for _t, n, _k in heard] == ["fu_full"] and len(felt) == 1


@pytest.mark.parametrize("mode", INFO.modes)
def test_nothing_in_the_workshop_runs_on(engine, monkeypatch, mode):
    """A steady noise is heard as running water: single things only, with silence between, and no song."""
    g = _fresh(engine, mode)
    heard, at = [], 0.0
    monkeypatch.setattr(g.audio, "play", lambda name, *_v, **_k: heard.append((at, name)) or True)
    monkeypatch.setattr(g.audio, "loop", lambda *_v, **_k: pytest.fail("a loop"))
    while at < 120:
        g.place.update(g, 1 / 60)
        at += 1 / 60
    names = {n for _t, n in heard}
    assert g.music is None and names == {f"fu_{n}" for n in rules.sound.HOUR[mode].split()}
    assert 30 < len(heard) < 90 and all(b[0] - a[0] > 0.1 for a, b in zip(heard, heard[1:], strict=False))


def test_every_sound_is_recorded_and_silent_when_it_is_over():
    import numpy as np

    from arcadium.core import recorded

    takes = recorded.effects()
    wanted = {*rules.sound.SHOTS, *(f"fu_{n}" for v in rules.sound.HOUR.values() for n in v.split())}
    assert wanted == {n for n in takes if n.startswith("fu_")}
    pygame.mixer.init(44100, -16, 2, 512)
    for n in ("fu_bird", "fu_pop", "fu_owl", "fu_land", "fu_ring"):
        for path in takes[n]:
            x = np.abs(recorded.read(path).astype(float)).max(axis=1)
            assert x[-int(0.02 * 44100):].max() < 0.1 * x.max(), path.name


# ---------------------------------------------------------------------------- whose turn it is
def test_your_disc_waits_where_you_were_and_not_over_the_cpus_column(engine):
    g = _fresh(engine, "Vs CPU", device="keyboard")
    g.think_min = 99
    g._drop(1)
    _until(g, "turn")
    g.cpu_move = g.sel = 5
    g.think_t = g.state_t
    _until(g, "drop")
    _until(g, "turn")
    assert g.human_turn and g.sel == 1


def test_the_disc_is_over_the_pointer_when_your_turn_comes(engine):
    a = engine
    g = _fresh(a, "2 Players")
    for c in (5, 2):
        _send(pygame.MOUSEMOTION, pos=_window(a, g, c), rel=(1, 1), buttons=(0, 0, 0))
        a.step(1)
        g._drop(0)
        _until(g, "turn")
        assert g.sel == c


def test_nothing_begins_before_the_place_is_made(engine):
    g = _fresh(engine)
    g.view.loaded = False
    before = g.state, g.state_t, g.play_time
    g.update(0.5)
    assert (g.state, g.state_t) == before[:2] and g.play_time == 0.0
    g.view.loaded = True


# ---------------------------------------------------------------------------- what is written over it
def _ended(a, mode="2 Players", device="keyboard"):
    """A match that has just ended 3-0, with the panel up."""
    g = _fresh(a, mode, device)
    g._turn_update = lambda dt: None
    g.wins, g.round = [2, 0], 3
    _play(g, FOUR)
    _until(g, "match_end")
    a.step(3)
    a.input.last_device = device
    g.view.hud.end_age = 2.0
    return g


@pytest.mark.parametrize(("first", "columns", "said"), [
    (0, [6, 0, 6, 0, 6, 0, 5, 0], ("win", (6, 3))),                 # three of their own stood ready
    (0, [6, 0, 5, 0, 6, 0, 5, 0], ("block", (0, 3))),               # one disc would have stopped it
    (1, [1, 6, 2, 6, 3, 5, 4], ("double", None)),                   # open at both ends
])
def test_why_a_round_was_lost(first, columns, said):
    b = L.Board(first)
    for c in columns:
        assert not b.won()
        b.play(c)
    assert b.won()
    assert L.turning(first, columns) == said


def test_the_reason_is_true_of_every_round_that_was_played():
    """Of many rounds that were really played: every reason is true of the board it is about."""
    dice, seen = random.Random(5), {}
    for _ in range(3000):
        b, columns = L.Board(dice.randrange(2)), []
        while not b.won() and not b.full:
            columns.append(dice.choice(b.legal()))
            b.play(columns[-1])
        if not b.won():
            continue
        kind, hole = L.turning(b.first, columns)
        seen[kind] = seen.get(kind, 0) + 1
        before = L.Board(b.first)
        for c in columns[:-2]:
            before.play(c)
        me = before.to_move
        if kind in ("win", "block"):                                # a disc there, by that player, makes a four
            assert before.height(hole[0]) == hole[1]
            before.cells[hole[0]][hole[1]] = me if kind == "win" else 1 - me
            assert any(all(before.cells[c][r] == (me if kind == "win" else 1 - me) for c, r in line) and hole in line for line in L._LINES)
        elif kind == "opened":
            assert columns[-1] == columns[-2]
        else:
            assert all(_loses(before, c) for c in before.legal())
    assert set(seen) == {"win", "block", "opened", "double"} and min(seen.values()) > 20, seen


def _loses(b, c) -> bool:
    """Whether the other side can win right after a disc in column ``c``."""
    after = L.Board(b.first)
    after.pos, after.mask, after.moves = b.pos, b.mask, b.moves
    after.cells = [list(col) for col in b.cells]
    after.play(c)
    return bool(L.winning_cells(after.pos, after.mask) & L.playable(after.mask))


def test_the_match_is_remembered_round_by_round(engine):
    g = _fresh(engine)
    _play(g, _SCRIPT)
    told = g.told_rounds[0]
    assert told.winner == 0 and told.columns == _SCRIPT and told.discs == 10 and hud3d.shape(told.lines) == "on a diagonal"
    _until(g, "turn")
    assert sum(v is not None for col in told.cells for v in col) == len(_SCRIPT)         # (and not wiped with the frame)


def test_a_bead_is_in_its_seat_when_it_has_come_down(engine):
    g = _fresh(engine)
    _play(g, FOUR)
    hud = g.view.hud
    assert g.wins == [1, 0] and hud._won(0) == 0
    while g.line_t < rules.BEAD:
        g.update(1 / 60)
    assert hud._won(0) == 1 and hud._won(1) == 0


@pytest.mark.parametrize("size", SHAPES)
def test_the_players_are_clear_of_the_waiting_disc_and_of_each_other(engine, size):
    g = _fresh(engine)
    view = g.view
    view.ui_size = w, _h = size[0] * 3, size[1] * 3
    left, right, k = view.hud.cards()
    end = left + hud3d.CARD * k
    assert left >= 30 and end <= w / 2 - 8 and right == pytest.approx(w - left) and k > 0.6
    x, y = view.project((art3d.spot(0, 0)[0] - art3d.DISC, view.waiting, 0.0))
    r = x - view.project((art3d.spot(0, 0)[0], view.waiting, 0.0))[0]
    assert end <= x or y + r > 36 + 110 * k, "a disc over the first column would hide a name"


def test_the_match_at_the_end_can_be_played_again_or_left_for_the_results(engine):
    g = _ended(engine)
    _key(engine, pygame.K_RETURN)
    engine.step(2)
    assert engine.stack[-1] is not g                                # Enter: the results
    engine.back_to_hub()
    g = _ended(engine)
    g.view.hud.end_age = 0.2
    _key(engine, pygame.K_SPACE)
    assert engine.stack[-1] is g and engine.current_game is g       # too soon: whoever was in a hurry hasn't let go yet
    g.view.hud.end_age = 2.0
    _key(engine, pygame.K_SPACE)
    engine.step(40)
    assert engine.current_game is not g and engine.current_game.mode == g.mode and engine.current_game.wins == [0, 0]
    for name in ("results", "again"):
        g = _ended(engine, device="mouse")
        x, y, w, h = g.view.hud.buttons()[name]
        k = engine.engine.window_size[1] / 1080
        _click(engine, (round((x + w / 2) * k), round((y + h / 2) * k)))
        engine.step(40)
        assert (engine.stack[-1] is not g and g in engine.stack) if name == "results" else engine.current_game is not g


# ---------------------------------------------------------------------------- what the playtest changed
def _replies(seed: int) -> tuple:
    """What the hard CPU answers to somebody who always drops the same discs, as far as they go."""
    dice, cfg, plan = random.Random(seed), rules.MODES["Vs CPU Hard"], iter([3, 2, 4, 3, 1, 5])
    b, tt, taste, out = L.Board(0), {}, dice.getrandbits(32) | 1, []
    for c in plan:
        if b.won() or not b.can_play(c):
            break
        b.play(c)
        s = L.Search(b, cfg["depth"], tt, dice, taste)
        s.step(10_000)
        out.append(L.pick_move(s, dice))
        b.play(out[-1])
    return tuple(out)


def test_the_hard_cpu_doesnt_play_the_same_round_twice():
    assert len({_replies(seed) for seed in range(8)}) >= 5


def test_a_cpu_with_any_taste_takes_its_four_and_stops_yours():
    for columns, answer in (([0, 6, 0, 6, 0], 0), ([0, 6, 0, 6, 1, 6, 2], 6)):
        b = L.Board(0)
        for c in columns:
            b.play(c)
        for taste in (1, 0x9E3779B1, 0xFFFFFFFF):
            s = L.Search(b, 7, {}, random.Random(1), taste)
            s.step(10_000)
            assert L.pick_move(s, random.Random(2)) == answer


def test_the_cpu_is_careless_when_it_leads_and_the_hard_one_never_is(app):
    g = rules.FourUp(app, INFO, "Vs CPU")
    slips = []
    for g.wins in ([2, 0], [1, 0], [0, 0], [0, 1], [0, 2]):
        slips.append(g._slips())
    assert slips == sorted(slips) and slips[0][1] >= 0.03 and slips[-1][0] <= 0.8 and slips[0] < slips[2] < slips[-1]
    g = rules.FourUp(app, INFO, "Vs CPU Hard")
    g.wins = [0, 2]
    assert g._slips() == (0.0, 0.0)


@pytest.mark.parametrize("fps", [20, 60, 240])
def test_the_hard_cpu_thinks_to_the_end_at_any_frame_rate(app, fps):
    random.seed(6)
    g = rules.FourUp(app, INFO, "Vs CPU Hard")
    thought = []
    drop = g._drop
    g._drop = lambda c: (g.human_turn or thought.append(g.search.done), drop(c))[1]
    for c in (3, 2, 4):
        while not (g.state == "turn" and g.human_turn):
            g.update(1 / fps)
        g._drop(c if g.board.can_play(c) else g.board.legal()[0])
    while len(thought) < 3:
        g.update(1 / fps)
    assert all(thought)


@pytest.mark.parametrize("touch", [False, True])
def test_a_press_while_the_cpus_disc_falls_is_not_lost(engine, touch):
    g = _fresh(engine, "Vs CPU", "touch" if touch else "mouse")
    g._drop(3)
    _until(g, "turn")
    g._drop(3)                                                      # the CPU's
    assert g.state == "drop"
    _click(engine, _window(engine, g, 5), touch=touch)
    assert len(g.discs) == 2
    for _ in range(90):
        engine.step(1)
        if len(g.discs) == 3:
            break
    assert (g.discs[-1].p, g.discs[-1].c) == (0, 5)


def test_a_number_while_the_cpus_disc_falls_is_not_lost(engine):
    g = _fresh(engine, "Vs CPU", "keyboard")
    g._drop(3)
    _until(g, "turn")
    g._drop(3)
    _key(engine, pygame.K_2)
    for _ in range(90):
        engine.step(1)
        if len(g.discs) == 3:
            break
    assert (g.discs[-1].p, g.discs[-1].c) == (0, 1)


def test_the_second_click_of_a_double_one_is_not_the_next_players(engine):
    g = _fresh(engine)
    at = _window(engine, g, 5)
    _click(engine, at)
    engine.step(8)
    _click(engine, at)
    for _ in range(70):
        engine.step(1)
    assert len(g.discs) == 1 and g.state == "turn"


def test_a_finger_can_pause_while_the_cpu_thinks(engine, monkeypatch):
    g = _fresh(engine, "Vs CPU", "touch")
    g._drop(3)
    _until(g, "turn")
    paused = []
    monkeypatch.setattr(engine, "auto_pause", lambda *q: paused.append(1))
    x, y, w, h = g.view.hud.buttons()["pause"]
    k = engine.engine.window_size[1] / 1080
    _click(engine, (round((x + w / 2) * k), round((y + h / 2) * k)), touch=True)
    assert paused and not g.human_turn


def test_the_disc_that_was_dropped_last_is_marked_on_your_turn_only(engine, monkeypatch):
    g = _fresh(engine, "Vs CPU")
    marked = []
    monkeypatch.setattr(g.view.kit.place, "last", lambda _r, c, row: marked.append((c, row)))
    engine.step(2)
    g._drop(3)
    _until(g, "turn")
    engine.step(2)
    assert not marked                                               # the CPU needs no help
    while not (g.human_turn and g.state == "turn"):
        engine.step(1)
    engine.step(2)
    assert set(marked) == {(g.discs[-1].c, g.discs[-1].r)} and g.discs[-1].p == 1


# ---------------------------------------------------------------------------- windows of their own: these come last
def test_what_is_written_fits_in_every_window():
    """Every word of every moment, as the canvas is asked to draw it, is inside the window."""
    from arcadium.engine.canvas import Canvas

    real = Canvas.text
    for size in ((202, 360), (360, 360), (640, 360)):
        a = _app(size)
        words = []

        def text(c, said, x, y, size=24.0, *v, _words=words, **kw):
            long = c.measure(said, size, kw.get("weight", "regular"))
            x0 = x - {"left": 0, "center": long / 2, "right": long}[kw.get("align", "left")]
            _words.append((said, x0, x0 + long, y))
            return real(c, said, x, y, size, *v, **kw)
        Canvas.text = text
        try:
            for mode in INFO.modes:
                for device in ("mouse", "touch", "keyboard", "gamepad"):
                    g = _fresh(a, mode, device)
                    a.step(1)
                    g._turn_update = lambda dt: None
                    g.wins, g.round = [0, 2], 3
                    _play(g, FOUR)
                    a.step(1)
                    while g.state_t < 1.0:
                        g.update(1 / 60)
                    a.step(2)
                    _until(g, "serve")
                    a.step(1)
                    g.wins = [2, 2]
                    _play(g, [0, 1, 0, 1, 0, 1, 0])
                    _until(g, "match_end")
                    g.view.hud.end_age = 2.0
                    a.step(2)
        finally:
            Canvas.text = real
        w, h = a.current_game.view.ui_size
        close_engine(a)
        said = {t for t, *_ in words}
        assert {"Your turn", "Results", "So close", "You win the round", "Player 2 wins the match", "CPU needs one more round"} <= said
        assert not [q for q in words if q[1] < 4 or q[2] > w - 4 or not 0 < q[3] < h]


def test_closing_lets_go_of_everything():
    a = _app()
    g = _fresh(a)
    a.step(2)
    shared = g.view.kit
    made = list(shared.place.made)
    shared.release()
    assert all(m.vbo is None for m in made if hasattr(m, "vbo")) and not shared.skies
    a.engine._shared.pop("four_up.kit")
    close_engine(a)
