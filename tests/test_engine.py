import json

from arcadium.core import synth
from arcadium.core.storage import Settings, Storage, _clean
from arcadium.core.tween import Timer, Tweener, clamp, damp, out_back


def test_storage_rejects_garbage(tmp_path):
    path = tmp_path / "save.json"
    path.write_text("{not json")
    s = Storage(path=path)
    assert s.data["games"] == {}
    path.write_text(json.dumps({"games": [1, 2, 3], "favorites": "x", "settings": {"master": "loud"}}))
    s = Storage(path=path)
    assert s.data["games"] == {} and s.data["favorites"] == []
    assert Settings(s)["master"] == Settings.DEFAULTS["master"]


def test_storage_roundtrip_and_best(tmp_path):
    path = tmp_path / "save.json"
    s = Storage(path=path)
    assert s.submit("g", 10) is True
    assert s.submit("g", 5) is False
    assert s.submit("g", 12) is True
    assert s.submit("t", 30.0, higher_is_better=False) is True
    assert s.submit("t", 40.0, higher_is_better=False) is False
    assert s.submit("g", float("nan")) is False
    s.toggle_favorite("g")
    s.save()
    again = Storage(path=path)
    assert again.best("g") == 12
    assert again.best("t") == 30.0
    assert again.is_favorite("g")


def test_clean_limits_depth_and_types():
    deep = {"a": {"b": {"c": {"d": {"e": {"f": {"g": {"h": {"i": {"j": 1}}}}}}}}}}
    out = _clean(deep)
    assert isinstance(out, dict)
    assert _clean({"x": object()}) == {}
    assert _clean({1: "bad key"}) == {}


def test_tweens_and_timers():
    class Obj:
        v = 0.0

    o = Obj()
    tw = Tweener()
    tw.to(o, "v", 10.0, 0.5)
    for _ in range(40):
        tw.update(1 / 60)
    assert abs(o.v - 10.0) < 1e-6 and not tw.busy()
    t = Timer(0.1)
    fired = sum(t.tick(1 / 60) for _ in range(60))
    assert 9 <= fired <= 10
    assert clamp(2) == 1 and clamp(-1) == 0
    assert abs(damp(0, 10, 1000, 1) - 10) < 1e-6
    assert abs(out_back(1.0) - 1.0) < 1e-9


def test_synth_presets_render_both_paths():
    for spec in list(synth.PRESETS.values())[:8]:
        py = synth.render_py(spec, 8000)
        assert len(py) == int(spec.duration * 8000)
        assert max(abs(v) for v in py) <= 1.5
    if synth.np is not None:
        for spec in synth.PRESETS.values():
            data = synth.render_np(spec, 22050)
            assert data.shape[0] == int(spec.duration * 22050)
        loop = synth.render_track(synth.TRACKS["menu"], 11025)
        assert loop is not None and float(abs(loop).max()) <= 1.0


def test_multi_touch_tracking():
    import pygame

    from arcadium.core.input import Input

    inp = Input()
    inp.begin_frame()
    for fid, x in ((1, 0.25), (2, 0.75)):
        inp.process(pygame.event.Event(pygame.FINGERDOWN, finger_id=fid, x=x, y=0.5, dx=0, dy=0, touch_id=0,
                                       pressure=1.0))
    assert set(inp.touches) == {1, 2} and set(inp.touches_started) == {1, 2}
    assert inp.last_device == "touch"
    left = pygame.Rect(0, 0, 640, 720)
    assert inp.touch_in(left) == 1 and inp.touch_started_in(left.move(640, 0)) == 2
    inp.begin_frame()
    assert not inp.touches_started and len(inp.touches) == 2
    inp.process(pygame.event.Event(pygame.FINGERMOTION, finger_id=2, x=0.1, y=0.5, dx=0, dy=0, touch_id=0,
                                   pressure=1.0))
    inp.process(pygame.event.Event(pygame.FINGERUP, finger_id=1, x=0.25, y=0.5, dx=0, dy=0, touch_id=0,
                                   pressure=1.0))
    assert set(inp.touches) == {2} and 1 in inp.touches_ended and inp.touches[2][0] < 640
    inp.release_all()
    assert not inp.touches


def test_per_mode_score_order_and_format(tmp_path):
    from arcadium.games.base import GameInfo

    info = GameInfo(id="t", title="T", tagline="", description="", category="arcade", entry="game:T",
                    modes=["Points", "Trial"], reverse_score_modes=("Trial",),
                    format_mode_score=lambda v, m: f"{v}s" if m == "Trial" else f"{v} pts")
    assert info.ranks_higher("Points") and not info.ranks_higher("Trial")
    assert info.fmt(12, "Trial") == "12s" and info.fmt(12, "Points") == "12 pts" and info.fmt(None) == "—"
    store = Storage(tmp_path / "save.json")
    assert store.submit("t", 50, "Trial", info.ranks_higher("Trial"))
    assert store.submit("t", 40, "Trial", info.ranks_higher("Trial"))
    assert not store.submit("t", 45, "Trial", info.ranks_higher("Trial"))
    assert store.best("t", "Trial") == 40
