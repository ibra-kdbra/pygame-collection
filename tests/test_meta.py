"""Trophies, the daily challenge and the profile."""

import datetime as dt
import json
import random
import re
from pathlib import Path

import pygame
import pytest

from arcadium.core import progress as prog
from arcadium.core.storage import Storage
from arcadium.games.base import discover
from arcadium.hub.daily import DailyOverlay
from arcadium.hub.home import HomeScene
from arcadium.hub.profile import ProfileOverlay

GAMES = discover()
DAILY_GAMES = [g for g in GAMES if g.daily]
ROOT = Path(__file__).resolve().parents[1] / "arcadium" / "games"


def key(k):
    pygame.event.post(pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="", scancode=0))
    pygame.event.post(pygame.event.Event(pygame.KEYUP, key=k, mod=0, unicode="", scancode=0))


# --------------------------------------------------------------------------- declarations
def test_daily_modes_are_real_modes():
    assert len(DAILY_GAMES) >= 20
    for info in DAILY_GAMES:
        if info.modes:
            assert info.daily_mode in info.modes, info.id
        else:
            assert info.daily is True and info.daily_mode is None, info.id


def test_achievements_are_well_formed():
    ids = [a.id for a in prog.meta_achievements()]
    assert len(ids) == len(set(ids))
    for info in GAMES:
        seen = set()
        for a in info.achievements:
            assert re.fullmatch(r"[a-z0-9_]+", a.id), (info.id, a.id)
            assert a.id not in seen, (info.id, a.id)
            seen.add(a.id)
            assert a.title and a.title[0].isupper() and not a.title.endswith("."), (info.id, a.title)
            assert a.description.endswith("."), (info.id, a.id)
            assert len(a.title) <= 26, (info.id, a.title)
            assert len(a.description) <= 72, (info.id, a.description)


def test_every_game_has_trophies_with_distinct_titles():
    titles = [a.title.lower() for a in prog.meta_achievements()]
    for info in GAMES:
        assert 3 <= len(info.achievements) <= 5, info.id
        assert sum(a.secret for a in info.achievements) <= 1, info.id
        titles += [a.title.lower() for a in info.achievements]
    dupes = sorted({t for t in titles if titles.count(t) > 1})
    assert not dupes, f"trophy titles used twice: {dupes}"


def test_every_unlock_in_code_is_declared():
    pattern = re.compile(r"""\.unlock\(\s*["']([a-z0-9_]+)["']""")
    for info in GAMES:
        declared = {a.id for a in info.achievements}
        for path in (ROOT / info.id).rglob("*.py"):
            for ach_id in pattern.findall(path.read_text(encoding="utf-8")):
                assert ach_id in declared, f"{info.id}: '{ach_id}' unlocked in {path.name} but not declared"


def test_games_never_use_an_unseeded_private_rng():
    """``random.Random()`` would ignore the daily seed; derive from the global stream instead."""
    for path in ROOT.rglob("*.py"):
        assert "random.Random()" not in path.read_text(encoding="utf-8"), path


# --------------------------------------------------------------------------- rotation
def test_rotation_covers_every_game_each_cycle_without_repeats():
    n = len(prog.daily_pool(GAMES))
    start = dt.date(2026, 1, 1)
    days = [prog.challenge_for(start + dt.timedelta(days=i), GAMES) for i in range(n * 4)]
    for a, b in zip(days, days[1:], strict=False):
        assert a.game_id != b.game_id
        assert a.seed != b.seed
    first = start.toordinal() // n * n + n          # first day of the next full cycle
    for c in range(2):
        cycle = [prog.challenge_for(dt.date.fromordinal(first + c * n + i), GAMES).game_id for i in range(n)]
        assert sorted(cycle) == sorted(g.id for g in prog.daily_pool(GAMES))


def test_challenge_is_stable_and_matches_the_game():
    day = dt.date(2026, 12, 9)
    a, b = prog.challenge_for(day, GAMES), prog.challenge_for(day, list(reversed(GAMES)))
    assert a == b
    info = next(g for g in GAMES if g.id == a.game_id)
    assert a.mode == info.daily_mode
    assert prog.challenge_for(day, [g for g in GAMES if not g.daily]) is None


@pytest.mark.parametrize("info", DAILY_GAMES, ids=lambda g: g.id)
def test_daily_runs_are_reproducible(app, info):
    """Same seed, same inputs: the game's own randomness lines up frame for frame."""
    ch = prog.DailyChallenge(dt.date(2026, 3, 14), info.id, info.daily_mode, 987654321)
    states = []
    for _ in range(2):
        app.launch(info, ch.mode, daily=ch)
        assert app.current_game.daily is ch and app.current_game.mode == ch.mode
        app.step(90)
        states.append(random.getstate())
        app.back_to_hub()
        app.step(2)
    assert states[0] == states[1]


# --------------------------------------------------------------------------- trophies
def test_unlock_is_idempotent_and_announced(app):
    p = app.progress
    assert p.unlock(None, "first_run") is True
    assert p.unlock(None, "first_run") is False
    assert p.has(prog.META_ID, "first_run")
    assert p.this_run == [("First steps", "Finish a run in any game.")]
    assert p.count() == 1
    assert app.storage.dirty


def test_unknown_trophy_never_crashes(app, capsys):
    info = GAMES[0]
    assert app.progress.unlock(info, "no_such_trophy") is False
    assert app.progress.unlock(info, "no_such_trophy") is False
    assert capsys.readouterr().out.count("no_such_trophy") == 1
    assert app.progress.count() == 0


def test_trophy_milestones(app, monkeypatch):
    from arcadium.games.base import Achievement

    info = GAMES[0]
    fake = [Achievement(f"t{i}", f"Trophy {i}", "Test.") for i in range(30)]
    monkeypatch.setattr(type(info), "achievement", lambda self, i: next((a for a in fake if a.id == i), None))
    for a in fake[:24]:
        app.progress.unlock(info, a.id)
    assert not app.progress.has(prog.META_ID, "trophies_25")
    app.progress.unlock(info, fake[24].id)
    assert app.progress.has(prog.META_ID, "trophies_25")


def test_finishing_runs_awards_meta_trophies(app):
    info = next(g for g in GAMES if g.id == "skyline_stack")
    app.launch(info)
    scene = app.current_game
    for i in range(10):
        scene.over = False
        scene.game_over(10 + i)
    assert app.progress.has(prog.META_ID, "first_run")
    assert app.progress.has(prog.META_ID, "bests_10")
    assert [r[2] for r in app.progress.recent_bests()][:3] == [19, 18, 17]
    assert not app.storage.daily["days"]  # not a daily run


def test_explorer_after_ten_games(app):
    for info in GAMES[:10]:
        app.storage.record_play(info.id, 5.0)
    app.progress.session_ended()
    assert app.progress.has(prog.META_ID, "explorer")
    assert not app.progress.has(prog.META_ID, "grand_tour")


# --------------------------------------------------------------------------- daily records
def _ch(day, info):
    return prog.DailyChallenge(day, info.id, info.daily_mode, 1)


def test_daily_best_and_streaks(app):
    p = app.progress
    info = next(g for g in DAILY_GAMES if g.ranks_higher(g.daily_mode))
    d0 = dt.date(2026, 5, 1)
    assert p.record_daily(_ch(d0, info), 100, info) is True
    assert p.record_daily(_ch(d0, info), 50, info) is False
    assert p.record_daily(_ch(d0, info), 150, info) is True
    entry = p.day_entry(d0.isoformat())
    assert entry["best"] == 150 and entry["runs"] == 3
    assert p.has(prog.META_ID, "daily_first")

    for i in range(1, 7):
        p.record_daily(_ch(d0 + dt.timedelta(days=i), info), 1, info)
    assert p.streak(d0 + dt.timedelta(days=6)) == (7, 7)
    assert p.has(prog.META_ID, "streak_3") and p.has(prog.META_ID, "streak_7")
    # today is still open: yesterday's streak survives until it is over
    assert p.streak(d0 + dt.timedelta(days=7)) == (7, 7)
    assert p.streak(d0 + dt.timedelta(days=8)) == (0, 7)


def test_daily_lower_is_better(app):
    info = next((g for g in DAILY_GAMES if not g.ranks_higher(g.daily_mode)), None)
    if info is None:
        pytest.skip("no daily game ranks lower scores higher")
    d = dt.date(2026, 5, 1)
    app.progress.record_daily(_ch(d, info), 90, info)
    assert app.progress.record_daily(_ch(d, info), 60, info) is True
    assert app.progress.day_entry(d.isoformat())["best"] == 60


def test_daily_history_is_pruned_and_ignores_bad_scores(app):
    info = DAILY_GAMES[0]
    d0 = dt.date(2025, 1, 1)
    for i in range(prog.DAYS_KEPT + 15):
        app.progress.record_daily(_ch(d0 + dt.timedelta(days=i), info), i, info)
    days = app.storage.daily["days"]
    assert len(days) == prog.DAYS_KEPT
    assert min(days) == (d0 + dt.timedelta(days=15)).isoformat()
    assert app.progress.record_daily(_ch(d0, info), "lots", info) is False
    assert app.progress.record_daily(_ch(d0, info), True, info) is False


def test_daily_run_is_recorded_on_game_over(app):
    info = next(g for g in DAILY_GAMES if g.id == "skyline_stack")
    ch = prog.DailyChallenge(prog.today(), info.id, info.daily_mode, 42)
    app.launch(info, ch.mode, daily=ch)
    app.current_game.game_over(7)
    assert app.progress.day_entry(ch.key)["best"] == 7
    app.current_game.restart()
    assert app.current_game.daily is ch


# --------------------------------------------------------------------------- save file
def test_save_cleaning_drops_bad_meta_data(tmp_path):
    path = tmp_path / "save.json"
    path.write_text(
        '{"version": 1, "trophies": {"g": {"ok": 5, "bad": "x", "b": true}, "h": 3},'
        ' "daily": {"days": {"2026-01-02": {"game": "noughts", "best": 4, "runs": 2, "mode": 9},'
        ' "nonsense": {"game": "x"}, "2026-01-03": {"best": 1}}, "longest": "lots"}}',
        encoding="utf-8",
    )
    s = Storage(path=path)
    assert s.data["trophies"] == {"g": {"ok": 5}}
    assert list(s.daily["days"]) == ["2026-01-02"]
    assert s.daily["days"]["2026-01-02"]["mode"] is None
    assert s.daily["longest"] == 0
    s.reset()
    assert s.data["trophies"] == {} and s.daily["days"] == {}


def test_a_save_from_before_games_were_removed_loads_and_does_not_count(tmp_path, app):
    """A removed game's data stays in the save; nothing shows it or counts it, and nothing trips over it."""
    day = prog.today().isoformat()
    path = tmp_path / "save.json"
    path.write_text(json.dumps({
        "version": 1,
        "favorites": ["minefield"],
        "games": {"minefield": {"best:Marathon": 900, "plays": 4, "runs": 4, "time": 60.0, "last": 5}},
        "meta": {"recent": [["minefield", "Marathon", 900, 5]]},
        "trophies": {"minefield": {"tetra": 5}, prog.META_ID: {"first_run": 5}},
        "daily": {"days": {day: {"game": "minefield", "best": 4, "runs": 1}}, "longest": 1},
    }), encoding="utf-8")
    app.storage = Storage(path=path)

    assert app.progress.count() == 1
    app.progress.session_ended()
    assert not app.progress.has(prog.META_ID, "explorer")
    app.push(HomeScene(app))
    for k in (pygame.K_t, pygame.K_ESCAPE, pygame.K_p):
        key(k)
        app.step(30)
    assert isinstance(app.top, ProfileOverlay)
    assert app.storage.game("minefield")["best:Marathon"] == 900          # kept, not deleted


# --------------------------------------------------------------------------- screens
def test_daily_overlay_opens_and_launches(app):
    app.push(HomeScene(app))
    app.step(3)
    key(pygame.K_t)
    app.step(20)
    assert isinstance(app.top, DailyOverlay)
    ch = app.top.ch
    key(pygame.K_RETURN)
    app.step(40)
    assert app.current_game is not None
    assert app.current_game.info.id == ch.game_id and app.current_game.daily == ch


def test_profile_overlay_renders_both_tabs(app):
    app.push(HomeScene(app))
    app.step(3)
    app.progress.unlock(None, "first_run")
    for info in GAMES[:3]:
        app.storage.record_play(info.id, 60.0)
    key(pygame.K_p)
    app.step(20)
    profile = app.top
    assert isinstance(profile, ProfileOverlay)
    key(pygame.K_e)
    app.step(20)
    assert profile.tab == 1
    for _ in range(3):
        pygame.event.post(pygame.event.Event(pygame.MOUSEWHEEL, x=0, y=-3, flipped=False, precise_x=0.0,
                                             precise_y=-3.0, which=0))
        app.step(4)
    key(pygame.K_ESCAPE)
    app.step(30)
    assert isinstance(app.top, HomeScene)
