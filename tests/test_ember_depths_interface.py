"""Ember Depths' interface: what it says is true and gives nothing away, somebody new is introduced and hints come when they help and
then stop, the end of a run tells how it went, a press goes on but not by accident, and nothing lies on anything else in any window."""

import datetime
import math
import random

import numpy as np
import pygame
import pytest

from arcadium.core.progress import DailyChallenge
from arcadium.games.base import by_id
from arcadium.games.depths import data, dungeon, hud3d, panels3d, plan3d, sound
from arcadium.games.depths import game as dg
from arcadium.games.depths.world import FloorItem, World

from . import test_ember_depths_3d as kit3d
from .test_ember_depths_3d import SHAPES, Delver, _button, _foe, _hits, _key, _open, _own_chance, _press, _room, _Spy, _state

depths = kit3d.engine                                   # the same small window
INFO = by_id("depths")
TODAY = DailyChallenge(datetime.date(2026, 3, 4), "depths", "Daily", 77)
REMEMBERED = ("shown", "met", "tips", "deepest")


def _forget(app):
    app.settings["reduced_motion"] = False
    saved = app.storage.game("depths")
    for key in [k for k in saved if k.startswith("best")]:
        del saved[key]
    for told in REMEMBERED:
        app.storage.game_data("depths").pop(told, None)


@pytest.fixture
def engine(depths):
    """Every test meets a player who has never played this."""
    _forget(depths)
    yield depths
    _forget(depths)


def _window(app, monkeypatch, shape):
    monkeypatch.setattr(type(app.engine.gfx), "ui_size", property(lambda _s: shape))


def _said(app, spy, steps=1):
    """What is to be read just now, and where."""
    app.step(steps)
    spy.said.clear()
    app.step(1)
    return [(w, b) for w, b, colour in spy.said if len(colour) < 4 or colour[3] > 3]


def _words(app, spy, steps=1):
    return {w for w, _b in _said(app, spy, steps)}


def _clear(said, shape, but=()):
    """All of it lies in the window, and no word on another."""
    for i, (one, box) in enumerate(said):
        assert box[0] >= -1 and box[0] + box[2] <= shape[0] + 1 and box[1] >= -1 and box[1] + box[3] <= shape[1] + 1, (one, shape)
        for two, other in said[i + 1:]:
            assert one in but and two in but or not _hits(box, other, 2.0), (one, two, shape)


def _under_way(app, depth=1, **k):
    """A run that has begun, by somebody who knows everybody and needs no hint."""
    g = _open(app, depth, empty=True, **k)
    g.w.turn, g.view.hud.start_a = 5, 0.0
    g.view.hud.new, g.view.hud.told_of = set(), set(hud3d.TIPS)
    g.story = [(depth, g.w.hp, g.w.max_hp, g.w.oil)] * 5
    _room(g)
    app.step(30)                                        # (what is worn has come to its place)
    return g


def _play(app, mode="Normal", before=None, daily=None):
    """A run in the classic window with nobody in it."""
    _forget(app)
    app.storage.game("depths")["seen_help"] = True
    if before:
        app.storage.submit("depths", before, mode)
    app.launch(INFO, mode, daily=daily)
    g = app.current_game
    g.w = World(11)
    g.w.mons, g.w.mon_at, g.w.items = [], {}, {}
    g.w.events.clear()
    return g


def _run(app, seed=3, best=None, deep=4, by="a Moss Brute", won=False, device="keyboard", calm=False, up=True):
    """A run that somebody has really played, down to that floor, and that is over now."""
    if best:
        app.storage.submit("depths", best, "Normal")
    g = _open(app, 1, seed=seed, device=device, calm=calm)
    play = Delver(g, curious=20)
    view, g.view = g.view, None                         # (nobody looks on)
    for _ in range(4000):
        if g.w.depth >= deep or g.w.won:
            break
        play()
        g._beat(9.0)
    g.view = view
    g.w.hp = g.w.hp if won else 0
    g.w.alive, g.w.won, g.w.last_hit_by = won, won, by
    g._act("wait")
    g._beat(9.0)
    if not g.over:
        g._finish(won)
    while not view.loaded:                              # (the last floor stands there again)
        app.step(1)
    app.step(3)
    g.input.last_device = device
    assert g.over
    if up:
        g.over_t = 4.0
        app.step(3)
        assert g._results is not None
    app.toasts.items.clear()
    return g


# ---------------------------------------------------------------- numbers and words
def test_everybody_is_spoken_of_as_one_would():
    names = [data.the(k) for k in data.MONSTERS]
    assert not any(n.startswith("The ") for n in names) and len(set(names)) == len(names)
    assert {data.some(k) for k in ("grunt", "imp", "boss1", "boss2")} == {"a Gloomling", "an Imp", "the Warden of the Hollow", "the Lantern Eater"}
    assert set(hud3d.MEET) == set(data.MONSTERS) and set(dg.HELPS) == set(data.MONSTERS) | {"poison"}
    assert set(plan3d.TINTS) == set(dg.PLACES) and set(panels3d.FELLED) == set(data.MONSTERS)
    assert set(panels3d.GOOD) < set(data.POTIONS)


@pytest.mark.parametrize("seed", [2, 9, 23])
def test_all_the_health_you_lost_is_put_down_to_somebody(app, monkeypatch, seed):
    _own_chance(monkeypatch, seed)
    g = _play(app)
    g.w = World(seed)
    play, lost, kinds = Delver(g, spare=False), 0, {data.some(k) for k in data.MONSTERS}
    for _ in range(1200):
        if g.over:
            break
        play()
        g._beat(9.0)
        g._events((g.w.px, g.w.py))                     # (and something that takes no turn)
        g._beat(9.0)
        assert sum(g.w.hurt_by.values()) == g.w.damage_taken >= lost
        lost = g.w.damage_taken
    assert lost > 20 and g.over and g.w.last_hit_by in g.w.hurt_by
    assert set(g.w.hurt_by) - kinds <= {"an exploding Powder Keg", "poison", "the dark"}
    assert g.killer in {*data.MONSTERS, "poison", "dark"}
    assert len(g.story) == g.w.turn and [d for d, *_ in g.story] == sorted(d for d, *_ in g.story) and g.story[-1][1] == 0
    assert all(0 <= hp <= most and 0 <= oil <= data.OIL_MAX for _d, hp, most, oil in g.story)


CASES = {
    "nobody was here before": (None, "a Gloomling", [], "Lost in the Undercroft", "Gloomlings are weak alone"),
    "a healing potion": (None, "a Moss Brute", [("potion", "heal")], "Lost in the Undercroft", "You still had a potion of Healing."),
    "the dark": (None, "the dark", [("scroll", "teleport")], "Lost in the Undercroft", "One flask of oil burns for"),
    "a way out": (None, "an Imp", [("scroll", "teleport")], "Lost in the Undercroft", "You still had a scroll of Teleport."),
    "fire": (None, "an exploding Powder Keg", [("scroll", "fire")], "Lost in the Undercroft", "You still had a scroll of Fire."),
    "fire is no help against poison": (None, "poison", [("scroll", "fire")], "Lost in the Undercroft", "Try a potion you don't know while you are well"),
    "potions nobody tried": (None, "a Scuttler", [("potion", "vigor"), ("potion", "murk")], "Lost in the Undercroft", "You never tried the 2 potions you carried."),
    "close": (1050, "a Scuttler", [], "So close", "50 more to reach your best."),
    "level": (1000, "a Scuttler", [], "Level with your best", "One more creature"),
    "better": (900, "the Lantern Eater", [], "Your best yet", "You need not fell the Lantern Eater"),
    "far off": (9000, "a Pale Wraith", [], "Lost in the Undercroft", "A Pale Wraith's touch"),
}


@pytest.mark.parametrize("case", CASES)
def test_the_end_says_what_would_have_helped(app, case):
    before, by, pack, title, tip = CASES[case]
    g = _play(app, before=before)
    g.w.inv = [{"k": k, "id": i} for k, i in pack]
    g.w.known = {i for k, i in pack if i == "heal"} | {i for k, i in pack if k == "scroll"}
    g.w.hp, g.w.alive, g.w.last_hit_by = 0, False, by
    g._finish(False)
    assert g.score == 1000 and g.ending()[0] == title and g.ending()[1].startswith(tip)


def test_out_of_the_dark_is_out_of_the_dark(app):
    g = _play(app, before=10 ** 6)
    g.w.turn, g.w.hp, g.w.won = 1204, 9, True
    assert g.ending() == ("Out of the dark", "Ten floors in 1,204 turns, with 9 health left.")


@pytest.mark.parametrize("before,gold,times", [(1040, 45, 1), (1040, 40, 0), (None, 500, 0)])
def test_a_new_best_is_marked_once_as_it_happens(app, monkeypatch, before, gold, times):
    g = _play(app, before=before)
    heard = []
    monkeypatch.setattr(g, "hear", lambda name, *_a, **_k: heard.append(name))
    for n in (0, gold, gold + 5, gold + 5):
        g.w.gold = min(n, gold) if not times else n
        g._act("wait")
        g._beat(9.0)
        app.step(2)
    assert heard.count("ed_best") == times and g.beaten == bool(times)
    assert "ed_best" in sound.SHOTS and "best" in dg.RUMBLE


def test_the_daily_challenge_is_measured_by_today(app):
    _forget(app)
    app.storage.submit("depths", 50_000, "Daily")
    app.launch(INFO, "Daily", daily=TODAY)
    g = app.current_game
    assert g.daily is not None and g.before is None
    g.before, g.score = 1000, 3000
    assert g.ending()[0] == "Today's best"


def test_the_deepest_floor_is_remembered_for_each_mode(app):
    g = _play(app)
    for depth in (2, 3):
        g.w.descend_to(depth)
    g.w.hp, g.w.alive = 0, False
    g._finish(False)
    app.back_to_hub()
    for mode, deep in (("Normal", 3), ("Daily", 0)):
        app.launch(INFO, mode)
        assert app.current_game.deepest == deep
        app.back_to_hub()


def test_the_classic_window_says_the_same_and_waits_no_longer(app):
    g = _play(app, before=1050)
    g.w.hp, g.w.alive, g.w.last_hit_by = 0, False, "a Scuttler"
    g._finish(False)
    app.step(round(60 * 1.3) + 40)
    assert app.top is not g and (app.top.title, app.top.subtitle) == g.ending()


# ---------------------------------------------------------------- the map, and going where it says
@pytest.mark.parametrize("window", ["classic", "engine"])
def test_the_map_takes_you_to_the_stairs_once_they_are_found(app, engine, window):
    a = engine if window == "engine" else app
    g = _under_way(a) if a is engine else _play(a)
    w = g.w
    g.map_mode = 1
    a.step(3)
    _key(a, pygame.K_RETURN, 3)
    assert g.map_mode == 0 and not g.path and w.log[-1][0] == "You have not found the stairs yet."
    for i in range(len(w.explored)):
        w.explored[i] = 1
    g.map_mode = 1
    a.step(3)
    if a is engine:
        g.input.last_device = "gamepad"
        _button(a, pygame.CONTROLLER_BUTTON_A, 1)
    else:
        _key(a, pygame.K_RETURN, 1)
    assert g.map_mode == 0 and g.path and tuple(g.path[-1]) == w.floor.exit


def test_a_click_on_the_big_map_walks_there_and_beside_it_closes_it(engine):
    g = _under_way(engine, device="mouse")
    w, hud = g.w, g.view.hud
    far = dungeon.distance_map(w.floor, w.px, w.py)
    there = max((p for p, d in far.items() if d and w.explored[p[1] * dungeon.W + p[0]] and p not in (w.floor.exit, w.floor.start)), key=far.get)
    x, y, s = hud._map_at()
    g.map_mode = 1
    engine.step(20)
    _press(engine, g, (x + (there[0] + 0.5) * s, y + (there[1] + 0.5) * s), steps=1)
    assert g.map_mode == 0 and g.path and tuple(g.path[-1]) == there
    g.path = []
    dark = next(p for p in far if not w.explored[p[1] * dungeon.W + p[0]])         # (there is a way, but you don't know it)
    for at in ((x + (dark[0] + 0.5) * s, y + (dark[1] + 0.5) * s), (8, 540)):
        g.map_mode = 1
        engine.step(20)
        _press(engine, g, at, steps=1)
        assert g.map_mode == 0 and not g.path
    assert hud.map_tile((x - 4, y + 9)) is None and hud.map_tile((x + 1, y + 1)) == (0, 0)


def test_a_plan_shows_what_you_have_seen_and_no_more():
    w = World(5)
    w.descend_to(4)
    img = plan3d.paint(w.floor, w.explored, plan3d.TINTS["hollow"], w.visible)
    seen = plan3d.known(w.explored)
    assert img.shape == (dungeon.H, dungeon.W, 4) and (img[..., 3] > 0).tolist() == seen.tolist() and 5 < seen.sum() < seen.size / 2
    open_ = np.array(list(w.floor.tiles)).reshape(dungeon.H, dungeon.W) != dungeon.WALL
    edge = plan3d.edge(open_, seen)
    for y, x in zip(*np.nonzero(edge), strict=True):
        assert open_[y, x] and seen[y, x] and any(not seen[b, a] for a, b in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)) if 0 <= a < dungeon.W and 0 <= b < dungeon.H)
    floors = plan3d.all_floors(w)
    assert [f is not None for f in floors] == [w.floors.get(d) is not None or d == 4 for d in range(1, 11)] and floors[3] == (w.floor, w.explored)


def test_a_chest_that_bites_is_a_chest_until_it_does(engine, monkeypatch):
    """Neither the plan, nor the list of who is near, nor a hint, nor an introduction gives it away."""
    spy = _Spy(monkeypatch)
    g = _under_way(engine, 4)
    hud, w = g.view.hud, g.w
    hud.new, hud.told_of, hud.tip_wait = {"mimic"}, set(), 0.0
    m = _foe(g, "mimic", 2, 0, disguised=True)
    words = _words(engine, spy, 90)
    assert m.uid not in hud.near_a and hud.meet is None and hud.tip_now is None and not any("imic" in word for word in words)
    assert ("chest", m.x, m.y) in plan3d.things(w, []) and "foe" not in {k for k, *_ in plan3d.things(w, [])}
    m.disguised = False
    words = _words(engine, spy, 30)
    assert m.uid in hud.near_a and hud.meet[0] == "mimic"
    assert ("foe", m.x, m.y) in plan3d.things(w, []) and "Mimic" in words


# ---------------------------------------------------------------- before the first step
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("device", ["keyboard", "mouse", "touch", "gamepad"])
def test_the_start_fits_every_window(engine, monkeypatch, shape, device):
    engine.storage.submit("depths", 123_456, "Normal")
    engine.storage.game_data("depths")["deepest"] = {"Normal": 7}
    g = _open(engine, 1, device=device, empty=True)
    _window(engine, monkeypatch, shape)
    spy, hud = _Spy(monkeypatch), g.view.hud
    for cards in (True, False):
        hud.cards = cards
        said = _said(engine, spy, 70)
        g.floor_banner = None
        said = _said(engine, spy)
        _clear(said, shape)
        words = {w for w, _b in said}
        assert {"touch": "Tap where you want to go", "mouse": "Click where you want to go"}.get(device, "Take a step to begin") in words
        assert device == "touch" or {"keyboard": "Arrows", "mouse": "Click", "gamepad": "Stick"}[device] in words
        assert any("123,456 to beat" in w for w in words) == (not cards)
        low = hud._start_low()
        assert low < hud.slot(0).y - 10 and (not hud._stacked or not hud.point_a or low < min(hud.buttons()[name].y for name in hud3d.BUTTONS) - 10)
        assert all(b[1] + b[3] <= low for w, b in said if "to beat" in w or "to begin" in w or "to strike" in w or w in ("Walk there", "Walk and strike"))


def test_the_drawings_are_for_the_first_three_games_of_each_mode(engine, monkeypatch):
    spy, shown = _Spy(monkeypatch), []
    for mode in ("Normal",) * 5 + ("Daily",):
        g = _open(engine, 1, mode=mode)
        shown.append("Nothing moves until" in " ".join(_words(engine, spy, 60)) or "you do" in _words(engine, spy))
        g._act("wait")
        g._beat(9.0)
        engine.step(30)
        assert g.view.hud.start_a == 0.0 and "Take a step to begin" not in _words(engine, spy)
    assert shown == [True, True, True, False, False, True]


def test_a_look_at_a_run_is_not_a_game_played(engine):
    """Whoever leaves before the first step gets to see the drawings again."""
    for _ in range(5):
        g = _open(engine, 1)
        engine.step(40)
        assert g.view.hud.cards


@pytest.mark.parametrize("best,deep,words", [(None, 0, "Ten floors down there is a way out"), (4200, 3, "4,200 to beat. The deepest you have been is floor 3 of ten"),
                                             (17000, 10, "17,000 to beat")])
def test_it_says_what_there_is_to_beat(engine, best, deep, words):
    if best:
        engine.storage.submit("depths", best, "Normal")
        engine.storage.game_data("depths")["deepest"] = {"Normal": deep}
    assert _open(engine, 1).view.hud._goal() == words


# ---------------------------------------------------------------- while it goes on
@pytest.mark.parametrize("shape", SHAPES)
@pytest.mark.parametrize("device", ["keyboard", "touch"])
def test_who_is_near_fits_every_window(engine, monkeypatch, shape, device):
    engine.storage.submit("depths", 123_456, "Normal")
    g = _under_way(engine, 5, device=device)
    w, hud = g.w, g.view.hud
    w.inv = [{"k": "potion", "id": p} for p in ("heal", "murk", "vigor", "clarity")]
    w.poison, w.murk, w.clarity, w.gold = 12, 0, 22, 1234
    crowd = [_foe(g, kind, dx, dy, **more) for kind, dx, dy, more in (("brute", 1, 0, {"wind": True}), ("bloat", 0, 1, {"fuse": 1}), ("summoner", -1, 0, {}), ("caster", 0, -1, {}), ("wraith", 1, 1, {}))]
    crowd[2].awake = False
    _window(engine, monkeypatch, shape)
    spy = _Spy(monkeypatch)
    said = _said(engine, spy, 40)
    assert set(hud.near_a) == {m.uid for m in crowd} and all(a == 1.0 for a in hud.near_a.values())
    own = {"zz", "!", "z"}                              # (over their heads as well)
    x, y, wide_, high = hud._near_at()
    _clear([s for s in said if s[0] not in own], shape)
    plan = hud._plan_at()
    listed = pygame.Rect(x, y, wide_ * hud3d.NEAR - 8, high) if hud.upright else pygame.Rect(x - 8, y, wide_ + 16, high * hud3d.NEAR + 20)
    assert not listed.colliderect(pygame.Rect(*plan)) and listed.right <= shape[0] and not any(listed.colliderect(r) for r in hud.buttons().values())
    if hud.upright:
        assert listed.bottom < 372, "a boss's bar has its place under it"
    else:
        assert {"About to strike", "Glim Mage", "and 1 more"} <= {n for n, _b in said}, "whoever sleeps comes last"


def test_the_most_urgent_are_named_first(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    g = _under_way(engine, 4)
    _window(engine, monkeypatch, (1920, 1080))
    for kind, dx, dy in (("grunt", 1, 0), ("scuttler", 0, 1), ("caster", 2, 0), ("wraith", 0, 2)):
        _foe(g, kind, dx, dy)
    sleeper = _foe(g, "imp", -1, 0)
    sleeper.awake = False
    _foe(g, "brute", 2, 2, wind=True)
    said = _said(engine, spy, 40)
    names = [w for w, _b in said if w in {data.the(k) for k in data.MONSTERS}]
    assert names[0] == "Moss Brute" and len(names) == hud3d.NEAR and "Imp" not in names and "and 2 more" in {w for w, _b in said}


@pytest.mark.parametrize("shape", SHAPES)
def test_the_lantern_swings_with_yours_but_not_into_the_words(engine, monkeypatch, shape):
    g = _under_way(engine)
    _window(engine, monkeypatch, shape)
    hud, lamp, boxes = g.view.hud, g.view.lamp, []
    canvas = type("Canvas", (), {name: lambda _s, *_a, **_k: None for name in ("glow", "ring", "sprite", "image")})()
    canvas.rect = lambda x, y, w, h, *_a, rotation=0.0, **_k: boxes.append(x + w / 2 + abs(w / 2 * math.cos(rotation)) + abs(h / 2 * math.sin(rotation)))
    icons = type("Icons", (), {"draw": lambda *_a, **_k: None})()
    left, k, words = hud._edges()[0], 0.9 if hud.upright else 1.12, 62 if hud.upright else 82
    for swing in (-0.7, -0.1, 0.1, 0.7):
        lamp.swing[0] = swing
        assert hud._lean() * swing < 0
        panels3d.lantern(canvas, icons, left + 28 * k, 28, k, 1.0, hud._lean())
    assert max(boxes) < left + words - 3


def test_health_that_is_gone_is_shown_for_a_moment(engine):
    g = _under_way(engine)
    hud = g.view.hud
    engine.step(30)
    g.w._hurt_player(12, "a Gloomling", armour=False)
    g._act("wait")
    g._beat(9.0)
    engine.step(12)
    left = g.w.hp / g.w.max_hp
    assert hud.hp < left + 0.1 and hud.trail > left + 0.2
    engine.step(120)
    assert hud.hp == pytest.approx(left, abs=0.01) and hud.trail == pytest.approx(left, abs=0.02)


def test_the_score_is_counted_up_and_the_way_to_your_best_with_it(engine, monkeypatch):
    engine.storage.submit("depths", 1500, "Normal")
    spy = _Spy(monkeypatch)
    g = _under_way(engine)
    assert "500 to your best" in _words(engine, spy, 5)
    g.w.gold = 300
    g._act("wait")
    g._beat(9.0)
    engine.step(1)
    assert 1000 < g.view.hud.score < 1300
    assert {"1,300", "200 to your best"} <= _words(engine, spy, 90)
    g.w.gold = 501
    g._act("wait")
    g._beat(9.0)
    assert {"1,501", "New best"} <= _words(engine, spy, 90)


def test_what_you_find_goes_where_you_keep_it(engine):
    g = _under_way(engine)
    hud, w = g.view.hud, g.w
    engine.step(5)
    w.items[(w.px, w.py)] = FloorItem(w.px, w.py, "potion", {"id": "murk"})
    g._act("pickup")
    g._beat(9.0)
    engine.step(2)
    assert len(hud.flights) == 1
    _what, start, to, _t = hud.flights[0]
    assert hud._aim(to) == hud.slot(0).center and math.dist(start, g.view.screen(w.px, w.py, 0.5)) < 60
    engine.step(round(60 * hud3d.FLIGHT) + 3)
    assert not hud.flights
    g._tell("pickup", what="oil", at=(w.px, w.py))
    engine.step(1)
    assert hud.since["oil"] > 1.0 and len(hud.flights) == 1
    engine.step(round(60 * hud3d.FLIGHT) + 3)
    assert hud.since["oil"] < 0.2


def test_what_you_use_has_its_own_two_slots(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    g = _under_way(engine, device="mouse")
    g.w.weapon, g.w.armour = {"k": "weapon", "tier": 3}, {"k": "armour", "tier": 4}
    lo, hi = g.w.atk_range
    words = _words(engine, spy, 5)
    assert {f"{lo}\u2013{hi}", f"+{g.w.defence}"} <= words and {str(n) for n in range(1, 9)} <= words
    for what in ("weapon", "armour"):
        _press(engine, g, g.view.hud.worn(what).center)
        assert g.inv_open
        g.inv_open = False
        engine.step(20)


# ---------------------------------------------------------------- who is new, and hints
def test_somebody_new_is_introduced_in_two_games_and_then_no_more(engine, monkeypatch):
    spy, told = _Spy(monkeypatch), []
    for _ in range(4):
        g = _open(engine, 1, empty=True)
        g.w.turn = 3
        _room(g)
        engine.step(40)
        _foe(g, "scuttler", 2, 0)
        told.append("Scuttler" in _words(engine, spy, 30) and g.view.hud.meet is not None)
        if told[-1]:
            assert g.view.hud.meet[0] == "scuttler" and g.view.hud.tip_now is None
            engine.step(round(60 * hud3d.MEET_TIME))
            assert g.view.hud.meet is not None, "it stays for a few turns as well"
            g.w.turn += hud3d.MEET_TURNS + 1
            engine.step(5)
            assert g.view.hud.meet is None
    assert told == [True, True, False, False]


def _moment(g, tip):
    """Bring about what that hint is for."""
    w = g.w
    if tip in ("heal", "rest", "boss"):
        w.hp = round(0.35 * w.max_hp)
    if tip == "heal":
        w.inv, w.known = [{"k": "scroll", "id": "map"}, {"k": "potion", "id": "heal"}], {"heal"}
    elif tip == "brute":
        _foe(g, "brute", 1, 0, wind=True)
    elif tip == "sleep":
        _foe(g, "grunt", 2, 0).awake = False
    elif tip == "many":
        for dx, dy in ((1, 0), (0, 1), (-1, 0)):
            _foe(g, "grunt", dx, dy)
    elif tip == "oil":
        w.oil = 0.25 * data.OIL_MAX
        w.items[(w.px, w.py - 3)] = FloorItem(w.px, w.py - 3, "oil", {})
        w.explored[(w.py - 3) * dungeon.W + w.px] = 1
    elif tip == "boss":
        _foe(g, "boss1", 2, 0)
    elif tip == "full":
        w.inv = [{"k": "scroll", "id": "map"} for _ in range(data.INV_SLOTS)]
    elif tip == "try":
        w.inv, w.known = [{"k": "potion", "id": "murk"}], set()


@pytest.mark.parametrize("tip", hud3d.TIPS)
def test_each_hint_has_its_moment_and_comes_twice_at_most(engine, monkeypatch, tip):
    said = []
    for _ in range(3):
        g = _under_way(engine)
        hud = g.view.hud
        hud.told_of = set(hud3d.TIPS) - {tip}
        hud.tip_wait = 0.0
        engine.step(20)
        assert hud.tip_now is None, "not before it is of use"
        _moment(g, tip)
        engine.step(4)
        said.append(hud.tip_now[1] if hud.tip_now else None)
        if hud.tip_now:
            assert hud.tip_now[0] == tip and hud._advice(tip) == hud.tip_now[1]
            engine.step(round(60 * hud3d.TIP_TIME) + 5)
            assert hud.tip_now is None or hud.tip_now[0] != tip
    assert said[0] and said[0] == said[1] and said[2] is None
    if tip == "heal":
        assert said[0].endswith("press 2")
    if tip == "oil":
        assert "north of here" in said[0]


@pytest.mark.parametrize("device,words", [("keyboard", "press 1"), ("mouse", "click slot 1"), ("touch", "tap slot 1"), ("gamepad", "X opens the pack")])
def test_everybody_is_told_their_own_button(engine, device, words):
    g = _under_way(engine, device=device)
    g.w.inv, g.w.known = [{"k": "potion", "id": "heal"}], {"heal"}
    assert g.view.hud._advice("heal").endswith(words)


# ---------------------------------------------------------------- the open pack
def test_what_an_unknown_potion_may_be_adds_up_and_gives_nothing_away():
    w = World(4)
    for known in (set(), {"heal"}, {"heal", "murk", "clarity"}):
        w.known = known
        rows = panels3d.odds(w)
        assert sum(k for _p, k in rows) == pytest.approx(1.0) and not {p for p, _k in rows} & known
        assert [k for _p, k in rows] == sorted((k for _p, k in rows), reverse=True)
        total = sum(d["weight"] for p, d in data.POTIONS.items() if p not in known)
        assert all(k == pytest.approx(data.POTIONS[p]["weight"] / total) for p, k in rows)


@pytest.mark.parametrize("shape", SHAPES)
def test_the_pack_fits_with_whatever_is_chosen(engine, monkeypatch, shape):
    g = _under_way(engine, 5, device="mouse")
    w, hud = g.w, g.view.hud
    w.weapon, w.armour = {"k": "weapon", "tier": 5}, {"k": "armour", "tier": 5}
    w.inv = [{"k": "potion", "id": "heal"}, {"k": "potion", "id": "murk"}, {"k": "scroll", "id": "teleport"}, {"k": "weapon", "tier": 5}, {"k": "weapon", "tier": 1}, {"k": "armour", "tier": 4}]
    w.known, w.might = {"heal"}, 2
    w.log = [["You open the chest: a Dread Greatsword (10-16). You put it into your pack for later.", (200, 200, 255), 3]] * 3
    _window(engine, monkeypatch, shape)
    spy = _Spy(monkeypatch)
    g.inv_open = True
    for sel, words in enumerate(({"Drink", "Potion of Healing"}, {"Drink", "Murk"}, {"Read"}, {"Wield", "The same"}, {"Wield", "Weaker", "This one"}, {"Wear", "Weaker", "What you have"})):
        g.inv_sel = sel
        said = _said(engine, spy, 20)
        over = said[max(i for i, (t, _b) in enumerate(said) if t == "Pack"):]
        over = over[next(i for i, (t, _b) in enumerate(over) if t.endswith("/ 8")) - 1:]
        _clear(over, shape)
        assert words <= {t for t, _b in over}, (sel, shape)
        panel = hud.panel()
        for t, (x, y, a, b) in over:
            assert panel.x - 1 <= x and x + a <= panel.right + 1 and panel.y <= y and y + b <= panel.bottom + 50, (t, shape)
    assert not any("Greatsword (10-16). You" in t for t, _b in said), "what was said last has stepped back"


# ---------------------------------------------------------------- when it is over
@pytest.mark.parametrize("shape", SHAPES)
def test_the_end_fits_every_window(engine, monkeypatch, shape):
    _window(engine, monkeypatch, shape)
    spy = _Spy(monkeypatch)
    for kw in (dict(deep=6, best=900), dict(deep=11, won=True, device="gamepad"), dict(deep=1, device="touch", best=10 ** 6)):
        g = _run(engine, **kw)
        said = _said(engine, spy)
        x, y, w, h = g.view.hud._over_box()
        assert x >= 11 and y >= 11 and x + w <= shape[0] - 11 and y + h + 25 <= shape[1]
        _clear(said, shape, but={"HEALTH", "LIGHT"})
        for word, (bx, by, bw, _bh) in said:
            assert bx >= x + 14 and bx + bw <= x + w - 14 and by >= y + 14, (word, shape)
        words = {t for t, _b in said}
        assert {f"{g.score:,}", g.ending()[0], "THE WAY DOWN", "HEALTH", "LIGHT", "WHAT TOOK YOUR HEALTH", "FELLED"} <= words
        assert {str(i) for i in range(1, 11)} <= words
        engine.back_to_hub()
        _forget(engine)


def test_the_end_tells_how_it_went(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    _window(engine, monkeypatch, (1920, 1080))
    g = _run(engine, seed=8, deep=6, best=700)
    w, words, e = g.w, _words(engine, spy), g.view.hud.ended
    assert e["best"] == 700 and {"New best. It was 700", "Your best yet"} <= words
    assert {f"{w.score_depth} floors", f"{w.score_depth * 1000:,}", f"{w.gold:,}", f"{w.kills * 50:,}", f"{w.kills} creatures", f"{w.damage_taken:,} in all"} <= words
    assert sum(n for n, *_ in e["hurt"]) == w.damage_taken and sum(n for k, n in e["felled"] if k != "imp") == w.kills
    assert [f is not None for f in e["floors"]] == [i < w.depth for i in range(10)]
    plans = np.frombuffer(g.view.kit.plans.read(), np.uint8).reshape(2 * dungeon.H, 5 * dungeon.W, 4)[..., 3] > 0
    for i, f in enumerate(e["floors"]):
        x, y = i % 5 * dungeon.W, i // 5 * dungeon.H
        assert plans[y:y + dungeon.H, x:x + dungeon.W].sum() == (plan3d.known(f[1]).sum() if f else 0), "each in its place, as far as you have seen it"
    turns = [e["reached"][d] for d in sorted(e["reached"])]
    assert sorted(e["reached"]) == list(range(1, w.depth + 1)) and turns == sorted(turns) and e["story"] == g.story


def test_a_press_goes_on_but_not_by_accident(engine):
    g = _run(engine, up=False)
    g.over_t = dg.SKIP_AFTER - 0.5
    _key(engine, pygame.K_SPACE, 2)
    assert engine.top is g and g._results is not None, "a key still held from the fight"
    g.over_t = dg.SKIP_AFTER + 0.1
    _key(engine, pygame.K_SPACE, 4)
    assert g._results is None
    engine.step(40)
    assert engine.top is not g and engine.top.title == g.ending()[0]


def test_r_is_straight_back_at_it_and_escape_goes_on(engine):
    g = _run(engine, up=False)
    g.over_t = 1.0
    _key(engine, pygame.K_r, 4)
    g = engine.current_game
    assert engine.top is g and not g.over and g.w.turn == 0 and g._results is None
    g = _run(engine, up=False)
    g.over_t = dg.SKIP_AFTER + 0.1
    _key(engine, pygame.K_ESCAPE, 4)
    engine.step(40)
    assert engine.top is not g and engine.top.title == g.ending()[0]


def test_it_goes_on_by_itself_in_the_end(engine):
    g = _run(engine, up=False)
    g._results_delay = 0.2
    engine.step(60)
    assert dg.LOOK_FOR >= 10 and engine.top is not g


@pytest.mark.parametrize("device,words", [("keyboard", "Press a key to go on, R to play again"), ("mouse", "Click to go on, R to play again"), ("touch", "Tap to go on"),
                                          ("gamepad", "Press A to go on, View to play again")])
def test_it_says_how_to_go_on_with_what_you_hold(engine, monkeypatch, device, words):
    spy = _Spy(monkeypatch)
    g = _run(engine, device=device)
    assert words in _words(engine, spy)
    g.over_t = dg.SKIP_AFTER - 0.4
    assert words not in _words(engine, spy), "it is not said before it works"


# ---------------------------------------------------------------- touch, less motion, and no say in the run
def test_a_finger_on_the_pause_button_pauses_and_goes_nowhere(engine):
    g = _under_way(engine, device="touch")
    engine.step(20)
    _press(engine, g, g.view.hud._pause()[:2], touch=True, steps=3)
    assert engine.top is not g and engine.current_game is g and not g.path and g.w.turn == 5


def test_with_reduced_motion_everything_is_simply_there(engine, monkeypatch):
    spy = _Spy(monkeypatch)
    g = _open(engine, 1, empty=True, calm=True)
    g.floor_banner = None
    first = _said(engine, spy)
    assert {"Take a step to begin"} <= {w for w, _b in first} and first == _said(engine, spy, 25), "nothing comes, goes or swells before the first step"
    g = _under_way(engine, calm=True)
    hud = g.view.hud
    g.w.gold, g.w.hp = 300, 20
    g._act("wait")
    g._beat(9.0)
    engine.step(1)
    assert hud.score == 1300 and hud.trail == hud.hp == pytest.approx(g.health() / g.w.max_hp)
    g._tell("pickup", what="gold", at=(g.w.px, g.w.py))
    g.w.inv.append({"k": "potion", "id": "heal"})
    engine.step(1)
    assert not hud.flights
    foe = _foe(g, "grunt", 2, 0)
    engine.step(1)
    assert hud.near_a[foe.uid] == 1.0
    g.inv_open = True
    engine.step(1)
    assert hud.pack_a == 1.0
    g = _run(engine, calm=True, up=False)
    g.over_t = panels3d.SEE + 0.02
    said = _said(engine, spy)
    assert {f"{g.score:,}", g.ending()[0], "THE WAY DOWN"} <= {w for w, _b in said}, "all at once"
    assert said == _said(engine, spy, 20)


def test_the_interface_has_no_say_in_the_run(engine, monkeypatch):
    """The same hand with and without it: the same Depths, and not one of the game's own dice touched."""
    runs = []
    for show in (False, True):
        _own_chance(monkeypatch, 4)
        engine.back_to_hub() if engine.current_game is not None else None
        engine.launch(INFO, "Daily")
        g = engine.current_game
        kit3d._paint(engine, False)
        g.view.show_hud = show
        play, seen = Delver(g, curious=20), []
        for i in range(160):
            play()
            if show and i % 31 == 5:
                g.map_mode = 1
            engine.step(1)
            g.map_mode = 0
            before = random.getstate(), g.w.rng.getstate()
            if show:
                g.view.hud.update(1 / 60)
            assert before == (random.getstate(), g.w.rng.getstate())
            seen.append(_state(g))
        runs.append(seen)
    assert runs[0] == runs[1] and runs[0][-1][1] > 100


# ---------------------------------------------------------------- the launcher
def test_launcher_art_is_the_rendered_cover(app, monkeypatch):
    import arcadium.games.depths as pkg
    from arcadium.gfx import covers
    from arcadium.hub.home import render_thumbnail

    assert pkg.COVER.exists()
    art = render_thumbnail(INFO, (320, 180), 1.0)
    covers.CACHE.clear()
    monkeypatch.setattr(pkg, "COVER", pkg.COVER.with_name("missing.jpg"))
    drawn = render_thumbnail(INFO, (320, 180), 1.0)             # without the file, the drawing
    a, b = (pygame.surfarray.array3d(s).astype(int) for s in (art, drawn))
    assert np.abs(a - b).mean() > 10
    covers.CACHE.clear()
