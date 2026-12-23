"""Word Rescue in the engine window: the same rules as the classic one, clicks that land on the keys you see, pages
that turn without holding the game up, and a daily challenge that deals everybody the same words."""

import datetime
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.games.base import by_id
from arcadium.games.word_rescue import art3d, cast3d, desk3d, view3d, words
from arcadium.games.word_rescue import game as wr
from arcadium.games.word_rescue.places3d import PLACES

from .conftest import close_engine

STEP = 1 / 20


def _wrong(g, n):
    return [c for c in "QXZJKVBWGFYPUMCDHLOINSRTAE" if c not in g.letters][:n]


def _launch(app, mode, seed):
    """Start a run whose words come from ``seed``, the way a daily challenge does."""
    app.launch(by_id("word_rescue"), mode, daily=DailyChallenge(datetime.date(2026, 1, 1), "word_rescue", mode, seed))


def _solve(g):
    for ch in sorted(set(g.letters) - g.revealed):
        g.guess(ch)


# ---------------------------------------------------------------- the rules (classic window, no GPU needed)
def _classic(app, mode="Mixed", seed=5):
    _launch(app, mode, seed)
    app.step(2)
    return app.current_game


def test_the_classic_window_still_shows_its_own_notes(app):
    g = _classic(app)
    assert g.view is None and not getattr(g, "native", False)
    assert set(g.key_rects) == set(desk3d.LETTERS) and g.key_rects["Q"].w == wr.KEY_W
    _solve(g)
    assert [it[2] for it in g.floaters.items] == [f"+{g.score}"]
    surf = pygame.Surface((wr.WIDTH, wr.HEIGHT))
    g.draw(surf)


def test_the_words_dealt_do_not_depend_on_how_you_got_there(app):
    """The same seed (a daily challenge) brings the same words, whatever happened during the one before."""
    runs = []
    for style in ("clean", "messy"):
        g = _classic(app, seed=77)
        seen = []
        for n in range(4):
            seen.append(g.word)
            if style == "messy":                        # balloons, hints and confetti all have a chance of their own
                for ch in _wrong(g, 1 + n % 3):
                    g.guess(ch)
                    for _ in range(4):
                        g.update(STEP)
                if n % 2:
                    g.use_hint()
            _solve(g)
            while g.state == "win":
                g.update(STEP if style == "clean" else 1 / 45)
        runs.append(seen)
        app.back_to_hub()
    assert runs[0] == runs[1]


def test_a_hint_gives_the_same_letter_for_the_same_seed(app):
    given = []
    for extra in (0, 2):
        g = _classic(app, seed=31)
        for ch in _wrong(g, extra):
            g.guess(ch)
            for _ in range(4):
                g.update(STEP)
        g.use_hint()
        given.append((g.word, sorted(g.revealed)))
        app.back_to_hub()
    assert given[0] == given[1]


def test_a_hint_is_refused_when_only_one_letter_is_left_or_none_remain(app):
    g = _classic(app)
    assert g.can_hint() and g.hints_left == wr.MAX_HINTS
    g.use_hint()
    g.use_hint()
    assert g.hints_left == 0 and not g.can_hint()
    shown = set(g.revealed)
    g.use_hint()
    assert g.revealed == shown


# ---------------------------------------------------------------- the engine window (GPU)
@pytest.fixture(scope="module")
def engine():
    from arcadium.app import App
    from arcadium.core.storage import Storage

    try:
        a = App(headless=True, audio=False, engine=True, window_size=(480, 270), storage=Storage(memory=True))
    except Exception as e:  # noqa: BLE001
        pytest.skip(f"no engine: {e}")
    if a.engine is None:
        pytest.skip("no OpenGL 4.3")
    a.storage.game("word_rescue")["seen_help"] = True
    yield a
    close_engine(a)


def _open(app, mode="Animals", seed=5, calm=False, pictures=False):
    """A run in the engine window. Without ``pictures`` everything moves but the 3D scene isn't rendered, which is most
    of a frame's time on a machine with no graphics card."""
    app.settings["reduced_motion"] = calm
    _launch(app, mode, seed)
    app.step(1)
    g = app.current_game
    assert g.native and g.view is not None and g.view.loaded
    g.view.r.__dict__.pop("render", None)
    if not pictures:
        g.view.r.render = lambda _frame: None
    return g


def _settle(app, g):
    for _ in range(60):
        app.step(1, STEP)
        if g.view.phase is None and g.view.away == 0.0:
            return
    raise AssertionError("the page never came to rest")


def _click(app, g, px, py):
    """Press the mouse at a pixel of the classic layout, wherever the window shows it."""
    x, y = g.view.pick_ui(px, py)
    k = app.engine.window_size[1] / 1080
    pos = (round(x * k), round(y * k))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=1))
    pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONUP, pos=pos, button=1))
    app.step(1)


def test_every_key_is_where_the_camera_shows_it_at_any_window_shape(engine):
    g = _open(engine)
    v = g.view
    for size in ((1920, 1080), (1440, 1080), (2520, 1080), (3840, 1080)):
        v.ui_size = tuple(map(float, size))
        vp = art3d.camera(size[0] / size[1])
        vp = vp.projection(size[0] / size[1]) @ vp.view()
        spots = desk3d.key_spots()
        for ch, spot in spots.items():
            q = vp @ np.array([*spot, 1.0])
            seen = (size[0] / 2 * (1 + q[0] / q[3]), size[1] / 2 * (1 - q[1] / q[3]))     # where the renderer puts it
            assert v.project(*spot) == pytest.approx(seen, abs=0.05)
            assert g._key_at(v.pick(seen)) == ch
        assert not any(g.hint_rect.colliderect(r) for r in g.key_rects.values())
        y, z = desk3d.BAR_AT
        for dx in (-1.4, 0.0, 1.4):
            assert g.hint_rect.collidepoint(v.pick(v.project(desk3d.X0 + dx, y, z)))


def test_clicking_and_typing_both_guess(engine):
    g = _open(engine)
    right, wrong = g.letters[0], _wrong(g, 1)[0]
    _click(engine, g, *g.key_rects[right].center)
    assert g.revealed == {right}
    _click(engine, g, *g.key_rects[wrong].center)
    assert g.wrong == {wrong}
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=ord(g.letters[1].lower()), mod=0, unicode=g.letters[1].lower()))
    engine.step(1)
    assert g.letters[1] in g.revealed
    _click(engine, g, *g.hint_rect.center)
    assert g.hints_used == 1


def test_a_finger_on_a_key_guesses_and_leaves_no_ring_behind(engine):
    g = _open(engine)
    letter = g.letters[0]
    x, y = g.view.pick_ui(*g.key_rects[letter].center)
    w, h = engine.engine.gfx.ui_size
    ww, wh = engine.engine.window_size
    pos = (round(x / w * ww), round(y / h * wh))
    for finger, mouse in ((pygame.FINGERDOWN, pygame.MOUSEBUTTONDOWN), (pygame.FINGERUP, pygame.MOUSEBUTTONUP)):
        # the system sends both for a finger: its own event, and a mouse press marked as a touch
        pygame.event.post(pygame.event.Event(finger, touch_id=1, finger_id=1, x=x / w, y=y / h, dx=0.0, dy=0.0))
        pygame.event.post(pygame.event.Event(mouse, pos=pos, button=1, touch=True))
    engine.step(2)
    assert g.revealed == {letter}
    assert g.hovered() is None and g.focused() is None


def test_the_arrows_reach_every_key_and_the_hint(engine):
    g = _open(engine)
    g.input.last_device = "keyboard"
    seen = set()
    for row in range(3):
        g.cursor = [row, 0]
        for _ in wr.ROWS[row]:
            seen.add(g.focused())
            g._move_cursor(0, 1)
    g._move_cursor(1, 0)
    assert seen == set(desk3d.LETTERS) and g.focused() == "hint"
    g._move_cursor(-1, 0)
    assert g.focused() in desk3d.LETTERS


def test_the_page_turns_between_words_and_the_game_never_waits_for_it(engine):
    g = _open(engine)
    v = g.view
    _settle(engine, g)
    word = g.word
    _solve(g)
    while g.word == word:
        engine.step(1, STEP)
    assert v.away > 0.85                                 # the explorer is out of the picture before the leaf moves
    phases = []
    g.guess(g.letters[0])                                # and the next word is on already
    assert g.revealed == {g.letters[0]}
    for _ in range(60):
        if v.phase not in phases[-1:]:
            phases.append(v.phase)
        if v.phase is None:
            break
        if v.phase == "leaf":
            assert v.up == 0.0 and v.away > 0.0
        engine.step(1, STEP)
    assert phases == ["fold", "leaf", "rise", None] and v.page == g.category
    assert g.state == "play" and g.revealed == {g.letters[0]}


def test_a_page_that_is_not_ready_only_makes_the_leaf_wait(engine, monkeypatch):
    g = _open(engine, "Mixed", seed=11)
    v = g.view
    _settle(engine, g)
    word, first = g.word, g.category
    monkeypatch.setattr(v.kit, "warm", lambda *_a, **_k: False)
    _solve(g)
    while g.word == word:
        engine.step(1, STEP)
    for _ in range(20):
        engine.step(1, STEP)
    assert v.phase == "fold" and v.page == first and v.up == 0.0
    g.guess(g.letters[0])
    assert g.letters[0] in g.revealed                    # the word can be played meanwhile
    monkeypatch.undo()
    _settle(engine, g)
    assert v.page == g.category


def test_the_tiles_carry_the_word_and_show_only_what_was_found(engine):
    g = _open(engine, seed=8)
    v = g.view
    for _ in range(3):
        _settle(engine, g)
        assert [t.ch for t in v.tiles] == g.letters
        assert [t.k for t in v.tiles] == [0.0] * len(g.letters)
        g.guess(g.letters[2])
        for _ in range(12):
            engine.step(1, STEP)
        for t in v.tiles:
            assert t.k == (1.0 if t.ch == g.letters[2] else 0.0) and not t.missed
        _w, _h, xs = desk3d.tile_layout(len(g.letters))
        assert [t.x for t in v.tiles] == pytest.approx(xs, abs=0.01)
        word = g.word
        _solve(g)
        while g.word == word:
            engine.step(1, STEP)
        assert all(t.ch in word.upper() for t in v.tiles if t.k > 0.5)       # never a glimpse of the next word


def test_each_lost_balloon_lowers_the_explorer_until_the_net_catches_it(engine):
    g = _open(engine, seed=9)
    v = g.view
    _settle(engine, g)
    floor = art3d.BOOK[1]
    hats = [v.hat]
    for ch in _wrong(g, g.cap):
        g.guess(ch)
        for _ in range(14):
            engine.step(1, STEP)
            if g.landed:
                break
            assert v.hat - cast3d.TALL * view3d.GROW > floor
        hats.append(v.hat)
    assert all(b < a for a, b in zip(hats, hats[1:], strict=False))
    assert g.state == "lose" and g.lives == wr.MAX_LIVES - 1
    while not g.landed:
        engine.step(1, STEP)
    for _ in range(14):
        engine.step(1, STEP)
        assert v.net_sag < cast3d.NET_RIM - 0.02                                # the net never reaches the floor
    assert v.sit > 0.9
    assert all(t.missed and t.k > 0.5 for t in v.tiles if t.ch not in g.revealed)
    while g.state == "lose":
        engine.step(1, STEP)
    _settle(engine, g)
    assert v.sit < 0.05 and not any(t.missed for t in v.tiles) and v.hat == pytest.approx(view3d.TOP, abs=0.05)


def test_the_picture_never_touches_the_games_chance(engine):
    g = _open(engine, seed=3, pictures=True)
    v = g.view
    state = random.getstate()
    v.event("pop", slot=0)
    v.event("solved", gain=100, won_back=True)
    v.event("hint", letter="A", index=0, cost=40)
    v.event("land")
    for _ in range(4):
        g.time += STEP
        v.draw(engine.engine.gfx)
    assert random.getstate() == state


def test_reduced_motion_swaps_the_page_without_a_leaf(engine):
    g = _open(engine, "Mixed", seed=11, calm=True)
    v = g.view
    assert v.phase is None and v.up == 1.0 and v.away == 0.0
    first = g.category
    while g.category == first:
        word = g.word
        _solve(g)
        while g.word == word:
            engine.step(1, STEP)
            assert v.phase is None and v.up == 1.0 and v.away == 0.0
    assert v.page == g.category
    engine.settings["reduced_motion"] = False


def test_a_whole_run_ends_on_the_results(engine):
    g = _open(engine, seed=21)
    trophies = engine.storage.game("word_rescue")
    for _ in range(wr.MAX_LIVES):
        for ch in _wrong(g, g.cap):
            g.guess(ch)
            for _ in range(4):
                engine.step(1, STEP)
        while g.state in ("popping", "lose") and not g.over:
            engine.step(1, STEP)
    assert g.over and g.lives == 0
    assert trophies["plays"] >= 1
    g.view.r.__dict__.pop("render", None)
    for _ in range(8):
        engine.step(1, STEP * 2)
    assert engine.top is not g and engine.top.overlay        # the results are up, over the book
    assert engine.engine.read().std() > 10


def test_the_paper_is_kept_only_while_it_is_new(engine):
    g = _open(engine)
    kit = g.view.kit
    for n in range(4, 11):
        for title in ("Food", "Home"):
            kit.ask_card(title, n)
            assert kit.card(title, n) is not None
    assert len(kit._cards) == view3d.CARDS
    assert kit._cards[-1] == ("card", "Home", 10)


def test_loading_happens_on_a_thread_and_the_game_waits(engine, monkeypatch):
    """The real path: the desk is laid in the background behind a loading picture, and the word starts after it."""
    made = []
    keep = engine.engine._shared.pop("word_rescue.kit", None)
    build = view3d.Kit.__init__

    def threaded(self, host):
        build(self, host)
        self.ahead = view3d.Ahead(threaded=True)
        made.append(self)

    monkeypatch.setattr(view3d.Kit, "__init__", threaded)
    try:
        _launch(engine, "Food", 4)
        engine.step(1)
        g = engine.current_game
        assert not g.view.loaded and g.state_t == 0.0
        for _ in range(2000):
            engine.step(1)
            pygame.time.wait(4)
            if g.view.loaded:
                break
        assert g.view.loaded
        engine.step(3)
        assert g.state_t > 0.0 and g.view.page == "Food"
    finally:
        engine.back_to_hub()
        engine.engine._shared.pop("word_rescue.kit", None)
        made[0].release()
        if keep is not None:
            engine.engine._shared["word_rescue.kit"] = keep


# ---------------------------------------------------------------- the book and its parts (no GPU needed)
def test_layers_stand_up_from_the_back_forward():
    for up in np.linspace(0, 1, 21):
        k = [art3d._stand(float(up), i, 5) for i in range(5)]
        assert all(0.0 <= v <= 1.15 for v in k)                  # a little past straight, never flat on its face
        assert all(a >= min(b, 1.0) for a, b in zip(k, k[1:], strict=False))
    assert [art3d._stand(1.0, i, 5) for i in range(5)] == [1.0] * 5
    assert [art3d._stand(0.0, i, 5) for i in range(5)] == [0.0] * 5


def test_sitting_puts_the_boots_out_in_front():
    ex = cast3d.Explorer()

    def boots(sit):
        pts = []
        for part, mat, m, _tint in ex.pose("dizzy", still=True, face=0.0, sit=sit, holding=False):
            if mat is ex.boot:
                pts.append(part.positions @ m[:3, :3].T + m[:3, 3])
        return np.concatenate(pts)

    stand, sat = boots(0.0), boots(1.0)
    assert sat[:, 2].min() > stand[:, 2].min() + 0.2
    assert sat[:, 1].min() == pytest.approx(cast3d.SEAT, abs=0.12)        # what it sits on is level with its boots


def test_every_kind_of_word_has_a_page_and_a_paper():
    assert set(PLACES) == set(words.CATEGORIES)
    assert desk3d.card_picture("Animals", 10).shape[2] == 4
    x, y, w, h = desk3d.hint_rect()
    assert w > 300 and h > 50 and math.isfinite(x + y)
