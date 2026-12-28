"""A bomb, a beam, a bolt or a swing of the sword lasts a moment, and in that moment it hits everybody it reaches, and nobody
twice. Whoever comes while it lasts counts too: the games once remembered whom they had hit by where they were in memory, and
somebody new who got the place of somebody gone came through unhurt."""

import pytest

from arcadium.games.base import by_id
from arcadium.games.grove_quest import entities as E
from arcadium.games.grove_quest.game import ATK_T
from arcadium.games.sky_ace import enemies as S
from arcadium.games.spectre_hunter import actors as A

NEW = 40        # one after another: enough for a place in memory to be used again


def _launch(app, game: str, mode: str):
    app.launch(by_id(game), mode)
    app.step(3)
    return app.current_game


# ---------------------------------------------------------------- Sky Ace
def _bombing(app):
    g = _launch(app, "sky_ace", "Normal")
    g.enemies, g.bombs = [], 1
    g._bomb()
    g.bomb_t = 0.3
    return g


def test_sky_aces_bomb_spares_nobody_who_comes_while_it_goes_off(app):
    g = _bombing(app)
    for _ in range(NEW):
        g.enemies = [S.Fighter(g, 0, 0)]
        g.enemies[0].x, g.enemies[0].y = g.px + 10, g.py - 10
        g._update_bomb(0.001)
        assert g.enemies[0].dead


def test_sky_aces_bomb_hits_a_boss_once(app):
    g = _bombing(app)
    boss = S.Boss(g, 0)
    boss.x, boss.y, boss.entered = g.px, g.py - 60, True
    g.enemies = [boss]
    for _ in range(NEW):
        g._update_bomb(0.001)
    assert boss.hp == boss.max_hp - 14
    g.bombs, g.bomb_t = 1, 0.0
    g._bomb()                                    # and the next bomb hits it again
    g.bomb_t = 0.3
    g._update_bomb(0.001)
    assert boss.hp == boss.max_hp - 28


# ---------------------------------------------------------------- Grove Quest
def _swinging(app):
    g = _launch(app, "grove_quest", "Adventure")
    p = g.player
    g.room.enemies, g.room.shots, p.face, p.swing_hit = [], [], 0, set()
    return g, p


def _swing(g, p) -> None:
    p.atk = ATK_T - 0.08                         # in the middle of it
    g.update_attack(0.001)


def test_a_swing_of_the_sword_hits_whoever_comes_into_it_and_nobody_twice(app):
    g, p = _swinging(app)
    for _ in range(NEW):
        g.room.enemies = [E.Slime(p.x, p.y + 30)]
        _swing(g, p)
        assert g.room.enemies[0].hp == E.Slime.max_hp - 1
    tough = E.Slime(p.x, p.y + 30)
    tough.hp = 10
    g.room.enemies = [tough]
    for _ in range(3):
        _swing(g, p)
    assert tough.hp == 9


# ---------------------------------------------------------------- Spectre Hunter
def _hunting(app):
    g = _launch(app, "spectre_hunter", "Story")
    g.begin_stage(0)
    g.started, g.enemies, g.eshots, g.bolts = True, [], [], []
    return g


def _wisp(g, x: float, y: float, hp: int = 1):
    e = A.Wisp(g, x, y)
    e.active, e.hp = True, hp
    return e


@pytest.mark.parametrize("what", ["beam", "bolt"])
def test_a_beam_and_a_piercing_bolt_hit_whoever_comes_into_them_and_nobody_twice(app, what):
    g = _hunting(app)
    x, y = g.player.cx + 100, g.player.cy - 40
    beam, bolt = A.Beam(x - 60, y, 0.0, 200), A.Bolt(x, y, 0.0, dmg=3, pierce=99)
    bolt.vx = bolt.vy = 0.0

    def shoot():
        if what == "beam":
            g._beam_damage(beam)
        else:
            g.bolts = [bolt]
            g._update_shots(0.001)

    for _ in range(NEW):
        g.enemies = [_wisp(g, x, y)]
        shoot()
        assert g.enemies[0].dead
    tough = _wisp(g, x, y, 10)
    g.enemies = [tough]
    for _ in range(3):
        shoot()
    assert tough.hp == 7
