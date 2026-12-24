"""Word Rescue in the engine window: the same rules as the classic one, clicks that land on the keys you see, pages
that turn without holding the game up, and a daily challenge that deals everybody the same words."""

import datetime
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.core.tween import Wobble
from arcadium.games.base import by_id
from arcadium.games.word_rescue import art3d, cast3d, desk3d, hud3d, life3d, sound, view3d, words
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
        given = set(g.revealed)                                 # the first two words come with their first letter
        assert given == (set() if g.words_solved == 2 else {g.letters[0]})
        for _ in range(12):
            engine.step(1, STEP)
        assert [t.k for t in v.tiles] == [float(c in given) for c in g.letters]
        g.guess(next(c for c in g.letters[2:] if c not in given))
        shown = set(g.revealed)
        for _ in range(12):
            engine.step(1, STEP)
        for t in v.tiles:
            assert t.k == float(t.ch in shown) and not t.missed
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
    v.event("right", letter=g.letters[0], hinted=True)
    v.event("wrong", letter="Q", slot=1)
    v.event("pop", slot=0)
    v.event("solved", gain=100, parts=[("Word", 100)], won_back=True)
    v.event("hint", letter="A", index=0, cost=40)
    v.event("refused", why="No")
    v.event("land")
    v.event("word")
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
    for _ in range(18):                                         # a look back at the run first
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


# ---------------------------------------------------------------- feel: sound
def test_the_loops_repeat_without_a_seam():
    rate = 22050
    for key, make in sound.loops().items():
        x = make(rate)
        step = np.abs(np.diff(x, axis=0)).mean(axis=0).max()
        assert np.abs(x[0] - x[-1]).max() < step * 5 + 1e-3, key
        assert x.dtype == np.float32 and 0.3 < np.abs(x).max() <= 0.55 and abs(x.mean()) < 0.01, key


def test_every_sound_the_game_asks_for_exists_and_is_clean():
    import re
    from pathlib import Path

    assert set(PLACES) == set(sound.BEDS) == set(sound.BED_LEVEL) == set(sound.FAR) == set(life3d.MOVES) == set(life3d.FLIERS) == set(life3d.MOTES)
    asked = {name for what, _least, _most in sound.FAR.values() for name, _v in what} | set(sound.SOON)
    for name in ("game.py", "view3d.py"):
        asked |= set(re.findall(r'"(wr_\w+)"', (Path(wr.__file__).parent / name).read_text())) - {"wr_heart"}
    assert asked == set(sound.SHOTS)
    for name, recipe in sound.SHOTS.items():
        signal, loudness, room = recipe(22050, np.random.default_rng(1), 1.0)
        assert np.isfinite(signal).all() and 0.03 < len(signal) / 22050 < 4.0 and np.abs(signal).max() > 0, name
        assert -40.0 < loudness < 0.0 and 0.0 <= room <= 1.0, name
    rungs = [sound.rung(n) for n in range(1, 15)]
    assert rungs == sorted(rungs) and rungs[0] == 1.0 and sound.rung(0) == 1.0


class _Ears:
    """Records what the game asks the audio and the gamepad for."""

    def __init__(self, g, monkeypatch):
        self.loops, self.plays, self.rumbles = {}, [], []
        monkeypatch.setattr(g.app.audio, "loop", lambda key, make, volume, pan=0.0: self.loops.__setitem__(key, volume))
        monkeypatch.setattr(g.app.audio, "play", lambda name, volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0:
                            self.plays.append((name, volume, pitch, pan)))
        monkeypatch.setattr(g.input, "rumble", lambda low, high, ms: self.rumbles.append((low, high, ms)))

    def named(self, name):
        return [p for p in self.plays if p[0] == name]


def _pass(g, seconds):
    for _ in range(round(seconds * 60)):
        g.update(1 / 60)


def test_moments_are_heard_and_felt(app, monkeypatch):
    g = _classic(app, seed=5)
    ears = _Ears(g, monkeypatch)
    _pass(g, 1.0)
    letters = sorted(set(g.letters))
    g.guess(letters[0])
    assert ears.named("wr_key") and ears.rumbles == [wr.RUMBLE["right"]] and not ears.named("wr_tile")
    _pass(g, 0.4)
    assert len(ears.named("wr_tile")) == g.letters.count(letters[0])            # each of its tiles knocks as it comes round
    g.guess(letters[0])
    assert ears.rumbles[-1] == wr.RUMBLE["spent"] and len(ears.named("wr_key")) == 1
    g.guess(_wrong(g, 1)[0])
    assert ears.named("wr_clunk") and ears.rumbles[-1] == wr.RUMBLE["wrong"]
    _pass(g, 0.3)
    assert len(ears.named("wr_pop")) == 1 and ears.rumbles[-1] == wr.RUMBLE["pop"]
    if g.can_hint():
        g.use_hint()
        assert ears.named("wr_lamp") and wr.RUMBLE["hint"] in ears.rumbles
    _solve(g)
    _pass(g, 1.0)
    assert len(ears.named("wr_solved")) == 1 and wr.RUMBLE["solved"] in ears.rumbles
    pitches = [p for _n, _v, p, _pan in ears.named("wr_tile")]
    assert pitches == sorted(pitches) and pitches[-1] > pitches[0]              # a step higher for every letter found
    while g.state != "play":
        g.update(1 / 60)
    assert ears.named("wr_carriage")
    for ch in _wrong(g, g.cap):
        g.guess(ch)
        _pass(g, 0.25)
    while not g.landed:
        g.update(1 / 60)
    assert ears.named("wr_fall") and ears.named("wr_net") and ears.rumbles[-1] == wr.RUMBLE["land"]
    _pass(g, 1.5)
    assert ears.named("wr_lost")


def test_the_heart_beats_only_while_one_balloon_is_left(app, monkeypatch):
    from arcadium.core.audio import LOOP_CHANNELS

    g = _classic(app, seed=9)
    ears = _Ears(g, monkeypatch)
    for ch in _wrong(g, g.cap - 1):
        assert "wr_heart" not in ears.loops
        g.guess(ch)
        _pass(g, 0.5)
    ears.loops.clear()
    _pass(g, 1.0)
    assert g.alive == 1 and ears.loops["wr_heart"] > 0.4 and len(ears.loops) <= LOOP_CHANNELS
    _solve(g)
    _pass(g, 1.0)
    ears.loops.clear()
    _pass(g, 0.1)
    assert "wr_heart" not in ears.loops


def test_far_sounds_keep_their_own_time_and_chance(app, monkeypatch):
    g = _classic(app, "Home", seed=5)
    ears = _Ears(g, monkeypatch)
    state = random.getstate()
    for _ in range(60 * 60):
        g._sounds(1 / 60)
    heard = [p for p in ears.plays if p[0] in {n for n, _v in sound.FAR["Home"][0]}]
    assert 2 <= len(heard) == len(ears.plays) <= 16 and random.getstate() == state
    assert list(ears.loops) == ["wr_air_home"] and ears.loops["wr_air_home"] == sound.BED_LEVEL["Home"]


def test_one_place_fades_into_the_next_as_the_page_turns(engine, monkeypatch):
    g = _open(engine, "Mixed", seed=11)
    ears = _Ears(g, monkeypatch)
    _settle(engine, g)
    first = g.category
    while g.category == first:
        word = g.word
        _solve(g)
        while g.word == word:
            engine.step(1, STEP)
    both = 0
    for _ in range(60):
        ears.loops.clear()
        engine.step(1, STEP)
        both += len([k for k in ears.loops if k.startswith("wr_air_")]) == 2
    assert both >= 4 and set(ears.loops) == {sound.air(g.category)}
    order = [n for n, *_ in ears.plays if n in ("wr_solved", "wr_carriage", "wr_fold", "wr_leaf", "wr_rise")]
    assert order[-5:] == ["wr_solved", "wr_carriage", "wr_fold", "wr_leaf", "wr_rise"]


# ---------------------------------------------------------------- feel: motion
def test_every_moment_the_game_tells_of_is_shown():
    import re
    from pathlib import Path

    told = set(re.findall(r'\._tell\(\s*"(\w+)"', Path(wr.__file__).read_text()))
    shown = {n[4:] for n in dir(view3d.RescueView) if n.startswith("_on_")}
    assert told == shown
    assert set(wr.RUMBLE) - told == {"spent", "page", "hat"}                    # a key already used, the leaf, the hat coming down


def test_the_camera_is_back_before_a_key_counts_again(engine):
    """It leans in on a rescue and on a fall, but never while a letter can be typed, so clicks land where they are aimed."""
    g = _open(engine, seed=9)
    v = g.view
    _settle(engine, g)
    nearest, live = 0.0, 0.0
    for _ in range(2):
        word = g.word
        _solve(g)
        while g.word == word:
            engine.step(1, STEP)
            nearest = max(nearest, v.close)
        live = max(live, v.close)
    for ch in _wrong(g, g.cap):
        g.guess(ch)
        for _ in range(12):
            engine.step(1, STEP)
            if g.state == "play":
                live = max(live, v.close)
                assert float(np.abs(v.knock.value).max()) < 0.03                # a burst only nudges it
    while g.state != "play":
        engine.step(1, STEP)
        nearest = max(nearest, v.close)
    assert nearest > 0.7 and max(live, v.close) < 0.12


def test_the_hat_is_thrown_up_by_the_net_and_comes_down_again(engine, monkeypatch):
    g = _open(engine, seed=9)
    ears = _Ears(g, monkeypatch)
    v = g.view
    _settle(engine, g)
    for ch in _wrong(g, g.cap):
        g.guess(ch)
        for _ in range(6):
            engine.step(1, STEP)
    highest = 0.0
    while g.state != "play":
        engine.step(1, STEP)
        highest = max(highest, v.hat_up)
    assert 0.3 < highest < 0.8 and v.hat_up == 0.0 and not v.hat_off
    assert len(ears.named("wr_pat")) == 1 and wr.RUMBLE["hat"] in ears.rumbles


def test_moments_leave_something_in_the_air_and_it_clears(engine):
    g = _open(engine, seed=5)
    v, fx = g.view, g.view.fx3d
    _settle(engine, g)
    for kind, kw in (("right", dict(letter=g.letters[0], hinted=False)), ("wrong", dict(letter="Q", slot=2)), ("pop", dict(slot=2)),
                     ("land", {}), ("solved", dict(gain=100, parts=[("Word", 100)], won_back=False)), ("hint", dict(letter="A", index=0, cost=40))):
        fx.clear()
        v.event(kind, **kw)
        engine.step(1, STEP)
        assert fx.darts or fx.rings or any(len(p.alive) for p in fx.pools if p is not fx.motes), kind
    for _ in range(100):
        engine.step(1, STEP)
    assert not fx.darts and not fx.rings and not any(len(p.alive) for p in fx.pools if p is not fx.motes)
    assert 0 < len(fx.motes.alive) < 40                                         # what hangs in the air of the page
    for spring in (v.tilt, v.bob, v.nudge, v.carriage, v.knock):
        assert float(np.abs(spring.value).max()) < 0.01


def test_reduced_motion_keeps_everything_still(engine):
    g = _open(engine, seed=9, calm=True)
    v = g.view
    try:
        for ch in _wrong(g, g.cap):
            g.guess(ch)
            for _ in range(8):
                engine.step(1, STEP)
                assert all(not np.any(spring.value) for spring in (v.tilt, v.bob, v.nudge, v.carriage, v.knock))
                assert v.close == v.hat_up == v.jolt == 0.0 and v.feed == 1.0 and not np.any(v.look)
                assert not len(v.fx3d.motes.alive) and not len(v.fx3d.beads.alive)
    finally:
        engine.settings["reduced_motion"] = False


def test_what_moves_on_a_page_stays_on_it():
    times = np.arange(0.0, 120.0, 0.05)
    for place in PLACES:
        for layer in life3d.MOVES[place]:
            mats = np.array([life3d.stir(place, layer, t) for t in times])
            top = mats @ np.array([0.0, 4.0, 0.0, 1.0])
            assert np.abs(top[:, :2] - (0.0, 4.0)).max() < 0.45, (place, layer)
            assert np.linalg.norm(np.diff(top, axis=0), axis=1).max() < 0.04, (place, layer)          # nothing jumps
        assert life3d.stir(place, "no such layer", 1.0) is None
        assert life3d.stir(place, "no such layer", 1.0, 0.5) is not None        # a knock shakes every layer
        light = np.array([life3d.flicker(place, t) for t in times])
        assert light.min() > 0.3 and light.max() < 2.2
        for f in life3d.FLIERS[place]:
            at = np.array([life3d.flight(f, t)[0] for t in times])
            assert np.abs(at[:, 0]).max() < 2.15 and at[:, 1].min() > 0.3 and at[:, 1].max() < 4.9, (place, f[0])
            assert np.linalg.norm(np.diff(at, axis=0), axis=1).max() < 0.12, (place, f[0])


def test_a_wobble_swings_past_its_rest_and_settles_at_any_frame_rate():
    ends = []
    for dt in (1 / 240, 1 / 60, 1 / 20):
        w = Wobble(60.0, 5.0)
        w.kick(1.0)
        values = [w.update(dt) for _ in range(round(3.0 / dt))]
        assert max(values) > 0.05 and min(values) < -0.02 and abs(values[-1]) < 0.002
        ends.append(max(values))
    assert max(ends) - min(ends) < 0.02


# ---------------------------------------------------------------- interface: a word's worth, the ends, fingers (classic window)
def test_a_words_worth_is_the_sum_of_its_parts(app):
    g = _classic(app)
    for wrong, hints, streak in ((0, 0, 0), (2, 1, 3), (g.cap - 1, 2, 0), (0, 0, 30)):
        g.streak, g.hints_used, g.wrong_count = streak, hints, wrong
        for i, b in enumerate(g.balloons):
            b.alive = i >= wrong
        parts = dict(g.worth())
        assert sum(parts.values()) == g._value()
        assert parts["No misses"] == (0 if wrong else 60) and parts["Hints"] == -40 * hints and parts["Streak"] == 15 * min(streak, 10)
        assert sum(parts[k] for k in ("Word", "Balloons", "Hints")) >= 30       # a word is always worth something


def test_how_a_word_was_lost_gives_the_end_its_title_and_a_tip(app):
    g = _classic(app)
    def ending(word, found, hints=0, lives=0):
        g.word, g.letters = word, list(word.upper())
        g.revealed, g.hints, g.lives = set(found), wr.MAX_HINTS - hints, lives
        return g.ending()

    assert ending("mouse", "OUSE") == ("One letter short", "Picture the whole word before the last letter.")
    assert ending("mouse", "MOUS") == ("One letter short", "Try the vowels first.")
    assert ending("zebra", "EBRA") == ("One letter short", "It hid a rare letter: Z.")
    assert ending("zebra", "EBA") == ("So close", "You still had two hints.")
    assert ending("zebra", "EBA", hints=1) == ("So close", "You still had a hint.")
    assert ending("walnut", "AU", hints=2) == ("Out of lives", "Start with E, A, R, I, O and T.")
    assert ending("walnut", "AU", hints=2, lives=1)[0] == "Out of balloons"


def test_the_results_name_the_word_and_look_back_on_the_run(app):
    g = _classic(app, seed=21)
    first = g.word
    _solve(g)
    while g.state != "play":
        g.update(STEP)
    g.lives = 1
    for ch in _wrong(g, g.cap):
        g.guess(ch)
        _pass(g, 0.2)
    while not g.over:
        g.update(STEP)
    r = g._results
    title, tip = g.ending()
    assert r["title"] == title and r["subtitle"] == f"The word was {g.word.upper()}. {tip}"
    assert dict(r["stats"]) == {"Words": 1, "Perfect": 1, "Best streak": 1, "Longest": first.capitalize()}
    assert g.saved == [(first, True)]


def _finger(kind, finger_id, x, y):
    pygame.event.post(pygame.event.Event(kind, touch_id=1, finger_id=finger_id, x=x, y=y, dx=0.0, dy=0.0))


def test_two_thumbs_type_at_once_in_the_classic_window(app):
    g = _classic(app)
    given, letters = set(g.revealed), g._unrevealed()[:2]
    w, h = pygame.display.get_window_size()
    k = min(w / 1280, h / 720)
    for i, ch in enumerate(letters):
        x, y = g.key_rects[ch].center
        _finger(pygame.FINGERDOWN, i, ((w - 1280 * k) / 2 + x * k) / w, ((h - 720 * k) / 2 + y * k) / h)
    app.step(1)
    assert g.revealed == given | set(letters) and g.guesses == 2


def test_levels_begin_where_the_words_get_harder():
    starts = words.level_starts()
    assert len(starts) == len(words.LEVELS) and starts[0] == 0 and list(starts) == sorted(set(starts))
    assert [words.level_label(n) for n in starts] == list(words.LEVELS)
    news = {n: hud3d.new_level(n) for n in range(40)}
    told = {n for n, what in news.items() if what}
    assert told == set(starts[1:]) - {40} and news[starts[1]][0] == "Easy"
    assert news[starts[2]] == ("Steady", "Five balloons a word from here on") and news[starts[4]] == ("Hard", "Four balloons a word from here on")
    parts = [hud3d.level_part(n) for n in range(starts[-1] + 3)]
    assert all(0.0 <= p <= 1.0 for p in parts) and parts[0] == 0.0 and parts[-1] == 1.0


# ---------------------------------------------------------------- interface: the HUD (GPU)
def _until(app, met, most=400):
    for _ in range(most):
        if met():
            return
        app.step(1, STEP)
    raise AssertionError("it never came")


def _lose(app, g):
    for ch in _wrong(g, g.cap):
        g.guess(ch)
        app.step(4, STEP)


def test_every_finger_types_and_a_touch_screen_can_pause(engine):
    g = _open(engine)
    given, found, missed = set(g.revealed), g._unrevealed()[0], _wrong(g, 1)[0]
    w, h = engine.engine.gfx.ui_size
    for i, ch in enumerate((found, missed)):
        x, y = g.view.pick_ui(*g.key_rects[ch].center)
        _finger(pygame.FINGERDOWN, i, x / w, y / h)
        if not i:                                       # the system's copy of the first finger, as a mouse press
            ww, wh = engine.engine.window_size
            pygame.event.post(pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=(round(x / w * ww), round(y / h * wh)), button=1, touch=True))
    engine.step(1)
    assert g.revealed == given | {found} and g.wrong == {missed} and g.guesses == 2
    assert len(g.view.hud.ripples) == 2                 # one for each finger, and none for the copy
    x, y, _r = g.view.hud.pause_at()
    assert 0 < x < w
    _finger(pygame.FINGERDOWN, 0, x / w, y / h)
    engine.step(1)
    assert engine.top is not g and engine.top.role == "pause"
    engine.top.close()
    engine.step(30, STEP)
    assert engine.top is g and g.guesses == 2 and not g.taps
    g.input.last_device = "mouse"
    assert not g.view.hud.on_pause((x, y))              # a mouse has Esc beside it


def test_hearts_break_and_come_back_and_the_last_one_beats(engine):
    g = _open(engine, seed=9)
    hud = g.view.hud
    _lose(engine, g)
    _until(engine, lambda: g.state == "lose")
    assert g.lives == 2 and set(hud.broke) == {2} and hud.fallen is None
    _until(engine, lambda: g.state == "play")
    assert not hud.broke
    _solve(g)
    assert g.lives == 3 and hud.mended[2] < 0           # still flying up to the others
    _until(engine, lambda: hud.mended.get(2, -1) > 0)
    _until(engine, lambda: not hud.mended)
    beats = {round(hud.beat(), 2) for hud.t in np.linspace(0, 1.05, 30)}
    assert len(beats) > 8 and min(beats) >= 0 and max(beats) <= 1
    at = [hud.heart_at(i) for i in range(wr.MAX_LIVES)]
    assert at == sorted(at) and at[0][0] > 0


def test_a_solved_word_adds_up_and_its_points_reach_the_score(engine):
    g = _open(engine)
    hud = g.view.hud
    _solve(g)
    parts, total, _age, home = hud.tally
    assert sum(p for _n, p in parts) == total == g.score == hud.held and not home and all(p for _n, p in parts)
    engine.step(8, STEP)
    assert hud.score.value == 0 and hud.held                    # counted out on the paper first
    _until(engine, lambda: hud.held == 0)
    assert g.state == "win" and g.state_t < 1.5                 # there before the next word is
    _until(engine, lambda: g.state == "play")
    assert hud.tally is None and hud.worth == g._value()
    engine.step(20, STEP)
    assert hud.score.value == pytest.approx(g.score, abs=1)


def test_a_mistake_shows_what_it_took_off_the_word(engine):
    g = _open(engine)
    hud = g.view.hud
    engine.step(2, STEP)
    before = hud.worth
    assert before == g._value()
    g.guess(_wrong(g, 1)[0])
    engine.step(12)
    assert len(hud.costs) == 1 and hud.costs[0][0] == before - g._value() == 90 and hud.worth == g._value()
    engine.step(30, STEP)
    assert not hud.costs
    g.use_hint()
    engine.step(1)
    assert [c[0] for c in hud.costs] == [wr.HINT_COST]
    engine.step(30, STEP)
    g.hints = 0
    g.use_hint()
    engine.step(1)
    assert hud.tip[0] == "No hints left: save a word without one"


def test_the_streak_falls_and_a_new_best_turns_gold(engine):
    engine.storage.submit("word_rescue", 300, "Animals", True)
    g = _open(engine, seed=9)
    hud = g.view.hud
    assert hud.best_at_start == g.best and not hud.beat_best
    hud.best_at_start = 300
    _solve(g)
    engine.step(4, STEP)
    assert g.score > 300 and not hud.beat_best                  # not before the points are home
    _until(engine, lambda: hud.beat_best)
    _until(engine, lambda: g.state == "play")
    g.words_solved = words.level_starts()[1] - 1
    _solve(g)
    _until(engine, lambda: g.state == "play")
    assert g.streak == 2 and hud.banner[0] == "Easy"            # the second level
    _lose(engine, g)
    _until(engine, lambda: hud.fallen is not None)
    assert hud.fallen[0] == 2 and g.streak == 0
    _until(engine, lambda: g.state == "play")
    assert hud.fallen is None and hud.banner is None            # the same level again: nothing to tell


def test_hints_come_twice_and_name_the_key_for_the_device(engine):
    data = engine.storage.game_data("word_rescue")
    data.pop("tips", None)
    for run in range(3):
        g = _open(engine, "Travel", 3)
        g.input.last_device = "keyboard"
        hud = g.view.hud
        hud.tips_done |= set(hud3d.TIPS) - {"hint"}
        for ch in _wrong(g, g.cap - 2):
            g.guess(ch)
            engine.step(4, STEP)
        engine.step(8, STEP)
        assert (hud.tip is not None and hud.tip[3] == "hint" and hud.tip[1] == "Tab") == (run < 2)
        assert data["tips"] == {"hint": min(2, run + 1)}
    data["tips"] = "nonsense"                                   # a damaged save starts again
    g = _open(engine, "Travel", 3)
    g.lives, g.begun = 2, True
    g.view.hud.start_a = 0.0
    engine.step(30, STEP)
    assert g.view.hud.tip[3] == "life" and data["tips"] == {"life": 1}
    assert [hud3d.tip_key("hint", d) for d in ("keyboard", "gamepad", "touch", "mouse")] == ["Tab", "Y", "Hint", "Hint"]
    prompts = [hud3d.control_hints(d)[1] for d in ("keyboard", "gamepad", "touch", "mouse")]
    assert prompts == ["Type a letter to start", "Choose a letter and press A", "Tap a letter to start", "Click a letter to start"]


def test_the_start_panel_goes_with_the_first_letter(engine):
    g = _open(engine)
    hud = g.view.hud
    for device in ("keyboard", "gamepad", "touch", "mouse"):
        g.input.last_device = device
        engine.step(2, STEP)
    assert hud.start_a > 0.99
    g.guess(g.letters[0])
    engine.step(20, STEP)
    assert hud.start_a < 0.02


def test_a_run_ends_with_its_words_and_a_press_moves_on(engine):
    g = _open(engine, seed=21)
    hud = g.view.hud
    _solve(g)
    _until(engine, lambda: g.state == "play")
    g.saved += [("salamander", True), ("newt", False)] * 12
    g.lives = 1
    _lose(engine, g)
    _until(engine, lambda: g.landed)
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" "))
    engine.step(1)
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=pygame.K_SPACE, mod=0))
    assert not g.over                                           # too soon: nobody could have read it
    _until(engine, lambda: hud.end_t > wr.SKIP_AFTER)
    assert not g.over and engine.top is g
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_SPACE, mod=0, unicode=" "))
    engine.step(3)
    assert g.over and engine.top.role == "results"


def test_the_words_saved_fit_their_panel(engine):
    g = _open(engine)
    hud = g.view.hud
    c = engine.engine.gfx.begin_ui()
    for s in (0.5, 0.75, 1.0):
        wide = 488 * s
        for n in (0, 1, 3, 9, 40):
            g.saved = [(w, i % 2 == 0) for i, w in enumerate((["orangutan", "salamander", "crow", "woodpecker"] * 10)[:n])]
            rows = hud._rows(c, wide, s)
            assert len(rows) <= 4 and all(sum(rw for *_x, rw in row) + 8 * s * (len(row) - 1) <= wide + 1 for row in rows)
            shown = [w for row in rows for w, _clean, _rw in row]
            more = [w for w in shown if w.startswith("and ")]
            assert len(shown) - len(more) + (int(more[0].split()[1]) if more else 0) == n
    c.end()


def test_the_interface_keeps_still_with_reduced_motion(engine):
    g = _open(engine, seed=9, calm=True)
    hud = g.view.hud
    _solve(g)
    engine.step(1)
    assert hud.held == 0 and hud.score.value == g.score and hud.shown.value == hud.tally[1]
    assert hud.beat() == 0.0
    _until(engine, lambda: g.state == "play")
    _lose(engine, g)
    _until(engine, lambda: g.landed)
    engine.step(20, STEP)
    engine.settings["reduced_motion"] = False


def test_the_hint_lamps_go_out_with_the_key(engine):
    g = _open(engine)
    _settle(engine, g)
    desk = g.view.kit.get("desk")
    drawn = []

    class Ink:
        def draw(self, part, mat, *_a, **_k):
            drawn.append((part, mat))

        def draw_instanced(self, *_a, **_k):
            pass

    for live, hints, lamps in ((True, 2, [desk.lit] * 2), (True, 1, [desk.lit, desk.dim]), (False, 2, [desk.resting] * 2), (False, 0, [desk.dim] * 2)):
        drawn.clear()
        desk.draw_keys(Ink(), {}, {}, hints, live=live)
        assert [m for part, m in drawn if part is desk.pip] == lamps
        assert (dict((id(p), m) for p, m in drawn)[id(desk.bar)] is desk.amber) == live


def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.word_rescue as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    info = by_id("word_rescue")
    art = render_thumbnail(info, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(info, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()


# ---------------------------------------------------------------- playtest: fair words, hints that last, a head start
def _playtest_tool():
    import importlib.util
    from pathlib import Path

    spec = importlib.util.spec_from_file_location("word_rescue_playtest", Path(__file__).parents[1] / "tools" / "word_rescue_playtest.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _next_word(g):
    word = g.word
    while g.word == word:
        g.update(STEP)


def test_hints_last_the_whole_run_and_come_back_one_by_one(app):
    g = _classic(app)
    g.use_hint()
    g.use_hint()
    _solve(g)
    _next_word(g)
    assert g.hints == 0 and g.hints_used == 0 and not g.can_hint()      # none for the next word
    _solve(g)
    _next_word(g)
    assert g.hints == 1
    g.use_hint()
    _solve(g)
    _next_word(g)
    assert g.hints == 0                                                 # a word with a hint brings none back
    for n in (1, 2, 2):
        _solve(g)
        _next_word(g)
        assert g.hints == n
    for ch in _wrong(g, g.cap):
        g.guess(ch)
    _next_word(g)
    assert g.hints == 2                                                 # losing one neither costs nor brings any


def test_the_first_words_and_one_after_a_loss_come_with_their_first_letter(app):
    g = _classic(app)
    for n in range(4):
        given = {g.letters[0]} if n < wr.HEAD_START else set()
        assert g.revealed == given and not g.key_state                  # the key lights as the tile comes round
        while g.slot_delay[0] > 0:
            g.update(STEP)
        g.update(STEP)
        assert g.key_state == dict.fromkeys(given, "ok")
        assert g.guesses == 0 or n and g.wrong_count == 0
        _solve(g)
        _next_word(g)
    for ch in _wrong(g, g.cap):
        g.guess(ch)
    _next_word(g)
    assert g.revealed == {g.letters[0]}
    before = g.guesses
    g.guess(g.letters[0])                                               # already there: it costs nothing
    assert g.guesses == before and not g.wrong
    _solve(g)
    _next_word(g)
    assert not g.revealed and g.lost_here == 0


def test_a_daily_is_the_same_whatever_was_lost_or_met_before(app):
    pt = _playtest_tool()
    day = DailyChallenge(datetime.date(2026, 5, 4), "word_rescue", "Mixed", 4242)
    lines = []
    for name in ("expert", "novice"):
        app.storage.game_data("word_rescue")["met"] = [] if name == "expert" else [w for w, _c in words.ranked("Mixed")[:90]]
        r = pt.play(app, name, "Mixed", 1, 10, daily=day, most=6)
        first = {}
        for m in r["met"]:
            first.setdefault(m["solved"], m["word"])
        lines.append(first)
        app.back_to_hub()
    both = lines[0].keys() & lines[1].keys()
    assert len(both) >= 2 and all(lines[0][n] == lines[1][n] for n in both)
    assert app.starting_daily is None


def test_the_words_met_are_kept_and_a_damaged_save_is_survived(app, monkeypatch):
    data = app.storage.game_data("word_rescue")
    for damaged in ("nonsense", 7, [1, None, "zebra", ["x"]], None):
        data["met"] = damaged
        g = _classic(app)
        assert data["met"][-1] == g.word and all(isinstance(w, str) for w in data["met"])
        app.back_to_hub()
    data["met"] = [f"w{i}" for i in range(2000)]
    g = _classic(app)
    assert len(data["met"]) == wr.REMEMBERED and data["met"][-1] == g.word
    _solve(g)
    _next_word(g)
    assert data["met"][-1] == g.word and len(data["met"]) == wr.REMEMBERED == len(set(data["met"]))
    app.storage.dirty = False
    wrote = []
    monkeypatch.setattr(app.storage, "save", lambda: wrote.append(data["met"][-1]))
    app.back_to_hub()
    assert g.word in wrote                                              # written when the run is left
    monkeypatch.undo()
    data["met"] = [w for w, _c in words.ranked("Animals")][:30]         # an ordinary run leaves out what was met
    pt = _playtest_tool()
    met = set(data["met"])
    r = pt.play(app, "expert", "Animals", 3, 5, most=3)
    assert not met & {m["word"] for m in r["met"][:3]}


def test_every_run_ends_and_asking_for_every_hint_is_no_way_to_win(app):
    pt = _playtest_tool()
    best = {}
    for way in ("", "first"):
        runs = [pt.play(app, "expert", "Mixed", seed, 40, hints=way) for seed in range(5)]
        assert all(r["ended"] for r in runs)
        best[way] = sorted(r["words"] for r in runs)[2]
    assert best["first"] < 1.6 * best[""] and best[""] >= 15


def test_a_lamp_comes_back_on_with_its_hint(engine):
    g = _open(engine)
    _settle(engine, g)
    g.use_hint()
    _solve(g)
    _until(engine, lambda: g.state == "play")
    engine.step(20, STEP)
    assert g.view.lamps == 1 and g.view.relit == 0.0
    _solve(g)
    _until(engine, lambda: g.state == "play")
    _until(engine, lambda: g.view.relit > 0)
    assert g.hints == g.view.lamps == 2
    engine.step(20, STEP)
    assert g.view.relit == 0.0
