"""What the measurements of Ember Depths changed: nobody aims from out of the dark, imps are worth nothing and bosses a floor each,
blows that keep up with armour. And that the made-up players know no more than a player sees."""

import argparse
import copy
import importlib.util
import json
import random
from pathlib import Path
from types import SimpleNamespace

import pytest

from arcadium.games.base import by_id
from arcadium.games.depths import data, dungeon
from arcadium.games.depths.world import Mon, World

TRUE = dungeon.distance_map, dungeon.fov
TOOL = Path(__file__).resolve().parents[1] / "tools" / "ember_depths_playtest.py"


def _hall(depth=6, seed=3, oil=100.0):
    """One long bare room, with you at its left end."""
    w = World(seed)
    w.descend_to(depth)
    w.mons, w.mon_at, w.items = [], {}, {}
    f = w.floor
    for y in range(dungeon.H):
        for x in range(dungeon.W):
            f.tiles[y * dungeon.W + x] = dungeon.FLOOR if 2 <= x <= 40 and 8 <= y <= 14 else dungeon.WALL
    w.px, w.py, w.oil, w.max_hp, w.hp = 4, 11, oil, 900, 900
    w._dm = None
    w.refresh_vision()
    return w


def _put(w, kind, x, y, awake=True):
    m = w.spawn_mon(kind, x, y, awake)
    m.alert = 99 * awake
    return m


def _aimed(w, kind):
    """What somebody of this kind did from afar in the last turn."""
    want = {"caster": "bolt", "summoner": "summon", "boss1": "windup", "boss2": "bolt"}[kind]
    return any(e[0] == want for e in w.events)


# ---------------------------------------------------------------- out of the dark
@pytest.mark.parametrize("kind", ["caster", "summoner", "boss1", "boss2"])
def test_nobody_aims_from_out_of_the_dark(kind):
    w = _hall(oil=40.0)
    m = _put(w, kind, 13, 11)
    assert 4 < w.light_radius() < 5, "it stands far beyond the light, and sees you well"
    m.cd = 0
    lit = []
    for _ in range(12):
        w.oil = 40.0
        w.wait()
        if _aimed(w, kind):
            break
        lit.append((m.x, m.y) in w.visible)
    else:
        raise AssertionError("and it does come and aim")
    assert m.x <= 8 and lit[-1] and lit.count(True) >= 1, "whoever aims stood in the light the turn before"


@pytest.mark.parametrize("oil", [0.0, 8.0, 16.0, 30.0])
@pytest.mark.parametrize("kind", ["caster", "summoner"])
def test_little_light_is_no_shelter(kind, oil):
    """They keep their distance, but not beyond the light: from there they could never aim."""
    w = _hall(oil=oil)
    m, aimed, far = _put(w, kind, 13, 11), 0, 0
    for turn in range(40):
        w.oil = oil
        w.events.clear()
        w.wait()
        for imp in [o for o in w.mons if o.kind == "imp"]:
            imp.alive = False
            del w.mon_at[imp.x, imp.y]
        w.mons = [o for o in w.mons if o.alive]
        aimed += _aimed(w, kind)
        far += turn > 10 and (m.x, m.y) not in w.visible
    assert aimed >= 5 and not far


def _first_aimed(w, m, kind):
    """In which turn somebody aims who stands where they are."""
    for turn in range(1, 9):
        w.events.clear()
        w.hp = 900
        w.wait()
        if _aimed(w, kind):
            return turn
    return None


@pytest.mark.parametrize("woken", ["awake from the start", "by the noise", "by the light", "by a wound", "come back to"])
@pytest.mark.parametrize("kind", ["caster", "summoner", "boss1", "boss2"])
def test_whoever_is_first_seen_or_woken_gives_you_a_turn(kind, woken):
    w = _hall()
    m = _put(w, kind, 9, 11, awake=woken in ("awake from the start", "come back to"))
    m.cd = 0 if woken in ("by the noise", "by a wound") else m.cd               # (put to sleep when it was about to aim)
    if woken == "by the noise":
        w._noise()
    elif woken == "by a wound":
        w._damage_mon(m, 1, "fire")
    elif woken == "by the light":
        m.cd, w.rng = 0, SimpleNamespace(random=lambda: 0.0, randint=lambda a, b: a, shuffle=lambda x: None)
    elif woken == "come back to":
        m.cd, at = 0, (w.px, w.py)                                              # it was about to aim when you left
        w.descend_to(7)
        w.descend_to(6, up=True)
        w.px, w.py = at
        w._dm = None
        w.refresh_vision()
    assert (m.x, m.y) in w.visible and m.awake == (woken != "by the light")
    assert _first_aimed(w, m, kind) == 2


def test_whoever_loses_you_in_the_dark_has_to_begin_again():
    w = _hall(oil=40.0)
    m = _put(w, "caster", 8, 11)
    m.cd = 0
    w.oil = 0.0
    w.refresh_vision()
    assert (m.x, m.y) not in w.visible
    w.wait()
    assert not _aimed(w, "caster") and m.cd == 2, "ready to aim, but your light has gone from it"
    m.cd = 4
    m.x, m.y = 30, 11
    w._act(m, 26 ** 2)
    assert m.cd == 3, "and it never makes anybody quicker"


# ---------------------------------------------------------------- what a run is worth
def test_a_score_is_floors_and_bosses_and_creatures_and_gold():
    w = _hall(depth=7)
    w.gold = 123
    for kind in ("grunt", "imp", "imp", "boss1", "caster", "boss2"):
        w._kill(_put(w, kind, 20, 11))
    assert w.kills_by == {"grunt": 1, "imp": 2, "boss1": 1, "caster": 1, "boss2": 1}
    assert w.kills == 4 and w.bosses == 2
    assert w.score == 7 * 1000 + 2 * 1000 + 4 * 50 + 123


def test_a_keg_that_bursts_by_itself_is_counted_once():
    w = _hall()
    keg = _put(w, "bloat", 5, 11)
    for _ in range(6):
        w.wait()
    assert not keg.alive and w.kills == 1 and w.kills_by == {"bloat": 1}


def test_both_windows_show_what_the_bosses_brought(app):
    app.storage.game("depths")["seen_help"] = True
    app.launch(by_id("depths"), "Normal")
    g = app.current_game
    shown = []
    g.game_over = lambda *a, **kw: shown.append((a, kw))
    g.w.gold, g.w.kills_by, g.w.kills = 40, {"boss1": 1, "grunt": 2}, 3
    assert g._score_now() == g.w.score == 1000 + 1000 + 40 + 150
    g.w.alive, g.w.hp = False, 0
    g._finish(False)
    text = repr(shown)
    assert "Bosses x 1,000" in text and "+1,000" in text and g.score == 2190
    stats = shown[0][1]["stats"]
    assert len(stats) == 4 and sum(int(v.strip("+").replace(",", "")) for _k, v in stats) == 2190, "there is room for four, and they add up"
    g.w.kills_by, g.w.kills = {"grunt": 2}, 2
    g._finish(False)
    assert [k for k, _v in shown[1][1]["stats"]] == ["Depth x 1,000", "Gold", "Kills x 50", "Turns"]


def test_the_end_panel_names_the_imps_that_brought_nothing():
    from arcadium.games.depths import panels3d

    said = []
    canvas = SimpleNamespace(text=lambda t, *a, **k: said.append(t), rect=lambda *a, **k: None, circle=lambda *a, **k: None)
    for kills, imps, words in ((0, 0, "Nobody"), (0, 1, "1 imp"), (1, 0, "1 creature"), (42, 93, "42 creatures and 93 imps")):
        me = SimpleNamespace(ended={"felled": []}, game=SimpleNamespace(w=SimpleNamespace(kills=kills, kills_by={"imp": imps})))
        said.clear()
        panels3d.Panels._whom(me, canvas, 0, 0, 300, 20, 1.0, 1.0)
        assert said == ["FELLED", words]


# ---------------------------------------------------------------- blows and armour
@pytest.mark.parametrize("kind", [k for k in data.MONSTERS if not k.startswith("boss")])
def test_blows_that_armour_stops_grow_as_fast_as_armour(kind):
    low, high = data.MONSTERS[kind]["dmg"]
    for depth in range(1, data.MAX_DEPTH + 1):
        more = depth // (4 if kind in ("bloat", "caster", "wraith") else 2)
        assert Mon(kind, 0, 0, depth, 1).dmg == (low + more, high + more)


# ---------------------------------------------------------------- what is seen, worked out once
def test_the_view_is_right_after_every_turn():
    """It is only worked out again when the light has changed: it must never show."""
    again = 0
    for seed in (1, 2, 3):
        w, rng = World(seed), random.Random(seed)
        for turn in range(260):
            if turn % 60 == 59:
                w.descend_to(min(data.MAX_DEPTH, w.depth + 3))
            w.hp, w.oil = w.max_hp, max(w.oil, rng.choice((0.0, 30.0)))
            before = w.light_radius()
            w.player_move(*rng.choice(((1, 0), (-1, 0), (0, 1), (0, -1))))
            again += w.light_radius() != before
            if not w.alive:
                break
            kept = set(w.visible)
            w.refresh_vision()
            assert set(w.visible) == kept
    assert again > 3


# ---------------------------------------------------------------- the measurements themselves
def _tool():
    spec = importlib.util.spec_from_file_location("ember_depths_playtest", TOOL)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def tool():
    yield _tool()
    dungeon.distance_map, dungeon.fov = TRUE


def test_the_quicker_ways_to_look_and_walk_find_the_same(tool):
    """The rules ask for both nearly every turn, so the tool has its own. They must not change a single thing."""
    for seed, depth in ((1, 2), (5, 7), (9, 10)):
        f = World.peek(seed, depth).floor
        rng = random.Random(seed)
        spots = [(x, y) for y in range(dungeon.H) for x in range(dungeon.W) if f.walkable(x, y)]
        for x, y in rng.sample(spots, 12):
            assert dungeon.distance_map(f, x, y) == TRUE[0](f, x, y)
            for radius in (1.5, 4.2, 7.0):
                assert dungeon.fov(f, x, y, radius) == TRUE[1](f, x, y, radius)


def test_a_made_up_player_knows_no_more_than_you_do(tool):
    """Everybody and everything out of sight is moved about, and it makes no difference to what they do next."""
    done = 0
    for seed in (2, 4):
        w = World(seed)
        p = tool.Player(w, "expert", seed)
        for turn in range(260):
            if turn % 13 == 5:
                acts = []
                for swapped in (False, True):
                    v = copy.deepcopy(p)
                    if swapped:
                        hidden = [m for m in v.w.mons if m.alive and not v.w.monster_visible(m)]
                        for m in hidden:
                            del v.w.mon_at[m.x, m.y]
                        v.w.mons = [m for m in v.w.mons if m not in hidden]
                        for at in [a for a in v.w.items if not v.w.explored[a[1] * dungeon.W + a[0]]]:
                            del v.w.items[at]
                        for m in hidden:                        # a mimic is still a chest to whoever sees it
                            if m.disguised and v.w.explored[m.y * dungeon.W + m.x]:
                                v.w.mons.append(m)
                                v.w.mon_at[m.x, m.y] = m
                    said = []
                    v.w._end_turn = lambda skip_monsters=False, said=said: said.append("turn")
                    v()
                    acts.append((v.w.px, v.w.py, len(v.w.inv), v.w.hp, said, v.goal, v.path))
                assert acts[0] == acts[1], (seed, turn)
                done += 1
            p()
            del w.events[:]
            if not w.alive or w.won:
                break
    assert done > 20


def test_the_made_up_players_play_the_same_run_twice(tool):
    a, b = (tool.play("average", 11, longest=500) for _ in range(2))
    assert a == b and a["turns"] > 100 and a["score"] >= 1000 * a["depth"]
    assert tool.play("average", 11, longest=500, dice=2) != a, "and somebody else plays another run in the same dungeon"


def test_the_report_has_a_table_for_every_part(tool, monkeypatch):
    real, bare = tool.play("novice", 3), tool.empty(3, 4, 100.0)
    asked = []

    class Pool:
        def __init__(self, _jobs): ...
        def __enter__(self): return self
        def __exit__(self, *_a): ...

        def map(self, _play, jobs, chunksize=1):
            asked.extend(jobs)
            return [dict(bare if json.loads(j)[0] == "empty" else real) for j in jobs]

    monkeypatch.setattr(tool, "ProcessPoolExecutor", Pool)
    args = argparse.Namespace(runs=5, jobs=1, only=None)
    text = tool.report(tool.measure(args), args)
    assert len(set(asked)) == len(asked), "nothing is played twice"
    heads = [h[3:] for h in text.splitlines() if h.startswith("## ")]
    assert heads == ["How far they get", "From a novice (0) to an expert (1)", "Ways to play", "The bosses", "What a floor costs in light", "Daily challenges"]
    rows = [r for r in text.splitlines() if r.startswith("|")]
    for a, b in zip(rows, rows[1:], strict=False):
        assert a.count("|") == b.count("|") or "---" not in b, "every row has a cell for every column"
    args.only = "light"
    assert set(tool.measure(args)) == {"light"}
