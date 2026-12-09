"""Regression tests for the Ember Depths rework: the dark has teeth, the boss floors are fair and readable."""

import random

from arcadium.games.base import discover
from arcadium.games.depths import data, dungeon
from arcadium.games.depths.world import World

GAMES = {g.id: g for g in discover()}


def launch(app, mode="Normal"):
    app.launch(GAMES["depths"], mode)
    app.step(3)
    return app.current_game


def quiet(w):
    """Clear the floor of monsters so a test controls every turn."""
    w.mons = []
    w.mon_at = {}


def beside_stairs(w):
    """Put the player on a floor tile next to the way down; return the step that enters the stairs."""
    ex, ey = w.floor.exit
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if w.floor.at(ex + dx, ey + dy) == dungeon.FLOOR:
            w.px, w.py = ex + dx, ey + dy
            return -dx, -dy
    raise AssertionError("no tile beside the stairs")


# --------------------------------------------------------------------------- the dark


def test_empty_lantern_costs_health_on_a_steady_beat():
    w = World(1)
    quiet(w)
    w.oil = 0.0
    w.hp = w.max_hp
    for _ in range(data.DARK_EVERY * 3):
        w.wait()
    assert w.hp == w.max_hp - 3
    assert w.last_hit_by == "the dark"


def test_nothing_heals_in_the_dark_but_regen_resumes_with_oil():
    w = World(2)
    quiet(w)
    w.oil = 0.0
    w.hp = w.max_hp - 5
    for _ in range(14):
        w.wait()
    assert w.hp < w.max_hp - 5            # the sting outweighs the regen it replaced
    w.oil = 50.0
    w.hp = w.max_hp - 5
    for _ in range(data.DARK_EVERY * 2):
        w.wait()
    assert w.hp > w.max_hp - 5 and w.dark_turns == 0


def test_the_dark_can_kill_and_says_so():
    w = World(3)
    quiet(w)
    w.oil = 0.0
    w.hp = 1
    for _ in range(data.DARK_EVERY):
        w.wait()
    assert not w.alive
    assert any("the dark" in line[0] for line in w.log)


def test_lantern_countdown_is_readable_before_it_hurts():
    w = World(4)
    w.oil = 10 * data.OIL_PER_TURN
    assert w.light_turns == 10
    w.oil = 0
    w.dark_turns = 0
    assert w.dark_in == data.DARK_EVERY
    w.dark_turns = data.DARK_EVERY - 1
    assert w.dark_in == 1


def test_hud_draws_the_lantern_countdown_and_the_dark(app):
    sc = launch(app)
    w = sc.w
    quiet(w)
    sc.floor_banner = None
    w.oil = 8.0
    sc.draw(app.screen)
    w.oil = 0.0
    sc.draw(app.screen)


# --------------------------------------------------------------------------- feedback


def test_blocked_move_nudges_the_player_instead_of_logging(app):
    sc = launch(app)
    w = sc.w
    quiet(w)
    sc.floor_banner = None
    wall = next(((dx, dy) for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)) if not w.floor.walkable(w.px + dx, w.py + dy)),
                None)
    if wall is None:                         # start in the open: walk until a wall is beside us
        for _ in range(40):
            for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                if not w.floor.walkable(w.px + dx, w.py + dy):
                    wall = (dx, dy)
            if wall:
                break
            w.player_move(1, 0)
    assert wall is not None
    before = len(w.log)
    for _ in range(8):
        assert sc._act("move", *wall) == "blocked"
    assert len(w.log) == before
    assert sc.pbump[2] > 0


def test_results_show_the_score_breakdown(app):
    sc = launch(app)
    w = sc.w
    w.depth = w.max_depth = 4
    w.gold, w.kills, w.turn = 250, 7, 321
    w.hp = 1
    w._hurt_player(9, "a Gloomling")
    sc._events((w.px, w.py))
    assert sc.over
    stats = dict(sc._results["stats"])
    assert stats["Depth x 1,000"] == "4,000"
    assert stats["Gold"] == "+250"
    assert stats["Kills x 50"] == "+350"
    assert sc._results["score"] == 4000 + 250 + 350


def test_hud_draws_score_and_boss_bar(app):
    sc = launch(app)
    w = sc.w
    sc.floor_banner = None
    w.descend_to(5)
    boss = next(m for m in w.mons if m.kind == "boss1")
    boss.awake = True
    boss.hp = boss.max_hp // 2
    boss.wind = True
    boss.wdir = (1, 0)
    sc._events((w.px, w.py))
    sc.draw(app.screen)
    assert sc._score_now() == 5000


# --------------------------------------------------------------------------- boss floors


def test_one_time_warning_before_the_boss_floor():
    w = World(5)
    w.descend_to(4)
    quiet(w)
    step = beside_stairs(w)
    turn = w.turn
    assert w.player_move(*step) == "warned"
    assert w.depth == 4 and w.turn == turn            # no turn passes, nothing moves
    assert any("waits below" in line[0] for line in w.log)
    assert w.player_move(*step) == "descended"
    assert w.depth == 5


def test_floor_before_each_boss_holds_a_labelled_healing_flask():
    for seed in range(1, 9):
        w = World(seed)
        for depth in (4, 9):
            w.descend_to(depth)
            flasks = [i for i in w.items.values() if i.k == "potion" and i.d.get("label")]
            assert len(flasks) == 1 and flasks[0].d["id"] == "heal"
    w = World(1)
    w.descend_to(4)
    quiet(w)
    item = next(i for i in w.items.values() if i.d.get("label"))
    w.px, w.py = item.x, item.y
    assert "heal" not in w.known
    assert w.pickup()
    assert "heal" in w.known
    assert w.item_name(w.inv[-1]) == "Potion of Healing"


def test_retreat_up_the_stairs_keeps_floors_and_score():
    w = World(6)
    w.descend_to(4)
    floor4 = w.floor
    quiet(w)
    w.descend_to(5)
    boss = next(m for m in w.mons if m.kind == "boss1")
    boss.hp = 10
    w.px, w.py = w.floor.start[0] + 1, w.floor.start[1]
    assert w.floor.walkable(w.px, w.py)
    assert w.player_move(-1, 0) == "ascended"
    assert w.depth == 4 and w.floor is floor4
    assert (w.px, w.py) == w.floor.exit
    assert boss.hp > 10 and boss.hp < boss.max_hp           # heals part of the way only
    assert w.score_depth == 5                               # the deepest floor still counts
    w.descend_to(5)
    assert any(m is boss for m in w.mons) and (w.px, w.py) == w.floor.start


def test_warden_raises_its_axe_before_every_blow():
    w = World(7)
    w.descend_to(5)
    boss = next(m for m in w.mons if m.kind == "boss1")
    w.mons, w.mon_at = [boss], {(boss.x, boss.y): boss}
    for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
        if w.floor.walkable(boss.x + dx, boss.y + dy) and w.floor.at(boss.x + dx, boss.y + dy) == dungeon.FLOOR:
            w.px, w.py = boss.x + dx, boss.y + dy
            away = (dx, dy)
            break
    boss.awake = True
    hp = w.hp
    w.wait()
    assert boss.rear and w.hp == hp                   # the telegraph turn is free
    w.wait()
    assert w.hp < hp and not boss.rear                # then the blow lands
    w.wait()                                          # raises again
    hp = w.hp
    if w.floor.walkable(w.px + away[0], w.py + away[1]):
        w.player_move(*away)                          # stepping back dodges it
        assert w.hp == hp and not boss.rear


def test_warden_is_beatable_by_a_prepared_player():
    wins = 0
    for seed in range(1, 9):
        random.seed(seed)
        w = World(seed)
        w.descend_to(5)
        w.max_hp = w.hp = 44
        w.weapon = {"k": "weapon", "tier": 3}
        w.armour = {"k": "armour", "tier": 3}
        w.inv = [{"k": "potion", "id": "heal"}, {"k": "potion", "id": "heal"}]
        w.known.add("heal")
        boss = next(m for m in w.mons if m.kind == "boss1")
        boss.awake = True
        w.mons = [boss]
        w.mon_at = {(boss.x, boss.y): boss}
        for dx, dy in ((2, 0), (-2, 0), (0, 2), (0, -2)):
            if w.floor.at(boss.x + dx, boss.y + dy) == dungeon.FLOOR:
                w.px, w.py = boss.x + dx, boss.y + dy
                break
        for _ in range(300):
            if not w.alive or not boss.alive:
                break
            if w.hp < 15 and w.inv:
                w.use_item(0)
                continue
            if max(abs(boss.x - w.px), abs(boss.y - w.py)) <= 1:
                w.player_move(boss.x - w.px, boss.y - w.py)
            else:
                w.wait()
        wins += not boss.alive
    assert wins >= 5


# --------------------------------------------------------------------------- trophies and determinism


def test_trophies_stay_reachable(app):
    sc = launch(app)
    w = sc.w
    w.descend_to(5)
    sc._events((w.px, w.py))
    assert sc.unlocked("going_down") and sc.unlocked("halfway")
    boss = next(m for m in w.mons if m.kind == "boss1")
    w.mons, w.mon_at = [boss], {(boss.x, boss.y): boss}
    w._damage_mon(boss, 999, "hit")
    sc._events((w.px, w.py))
    assert sc.unlocked("warden_felled")
    w.descend_to(10)
    w.floor.tiles[w.floor.exit[1] * dungeon.W + w.floor.exit[0]] = dungeon.DOWN
    quiet(w)
    w.px, w.py = w.floor.exit
    w.px -= 1
    if not w.floor.walkable(w.px, w.py):
        w.px += 2
    assert w.player_move(w.floor.exit[0] - w.px, w.floor.exit[1] - w.py) == "won"
    sc._events((w.px, w.py))
    assert sc.unlocked("out_of_the_dark")


def test_same_seed_plays_out_the_same():
    def play(seed):
        w = World(seed)
        rng = random.Random(99)
        for _ in range(120):
            w.player_move(*rng.choice(((1, 0), (-1, 0), (0, 1), (0, -1))))
            if not w.alive:
                break
        return (w.px, w.py, w.hp, w.oil, w.gold, w.kills, [line[0] for line in w.log[-5:]])

    assert play(12) == play(12)


def test_daily_mode_still_seeds_from_the_date(app):
    a = launch(app, "Daily")
    b = launch(app, "Daily")
    assert a.daily_run and a.daily is None
    assert a.w.seed == b.w.seed
    assert bytes(a.w.floor.tiles) == bytes(b.w.floor.tiles)
