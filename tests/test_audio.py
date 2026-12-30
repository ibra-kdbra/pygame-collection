import math

import pytest

np = pytest.importorskip("numpy")

from arcadium.core import dsp, mix, music, sfx  # noqa: E402
from arcadium.core.soundspec import Sfx  # noqa: E402

SR = 44100


def test_lowpass_matches_direct_recursion():
    rng = np.random.default_rng(3)
    x = rng.standard_normal(3000)
    p = math.exp(-dsp.TAU * 700 / SR)
    ref = np.empty_like(x)
    s = 0.0
    for i, v in enumerate(x):
        s = (1 - p) * v + p * s
        ref[i] = s
    assert np.abs(dsp.lowpass(x, 700, SR, 1) - ref).max() < 1e-9
    # streaming in two halves with carried state gives the same result
    a = dsp.one_pole(x[:1234], 700, SR)
    b = dsp.one_pole(x[1234:], 700, SR, a[-1])
    assert np.abs(np.concatenate([a, b]) - ref).max() < 1e-9


def test_bandpass_rejects_rumble():
    t = np.arange(SR) / SR
    low = dsp.bandpass(np.sin(dsp.TAU * 30 * t), 2000, SR, 1.0)
    mid = dsp.bandpass(np.sin(dsp.TAU * 2000 * t), 2000, SR, 1.0)
    assert np.abs(low[SR // 2:]).max() < 0.05 * np.abs(mid[SR // 2:]).max()


@pytest.mark.parametrize("name", sorted(sfx.RECIPES))
def test_library_sounds_are_clean(name):
    x = sfx.render(sfx.RECIPES[name], SR, 1.0, 0, name)
    assert x.dtype == np.float32 and x.ndim == 2 and x.shape[1] == 2
    assert 0.02 * SR < len(x) < 6 * SR
    assert np.isfinite(x).all() and np.abs(x).max() <= 1.0
    # click-free edges
    assert np.abs(x[0]).max() < 0.02 and np.abs(x[-1]).max() < 0.02


@pytest.mark.parametrize("wave", ["sine", "square", "saw", "triangle", "noise", "pluck", "bell"])
def test_specs_render_every_wave(wave):
    spec = Sfx(wave=wave, freq=440, freq_end=660, duration=0.2, volume=0.4, vibrato=0.3, arp=((0.1, 1.5),))
    x = sfx.render(spec, SR, 1.0, 1, "custom")
    assert np.isfinite(x).all() and np.abs(x).max() <= 1.0 and len(x) > 0.15 * SR


def test_chords_and_voicing():
    assert music.parse_chord("Am7") == (9, (0, 3, 7, 10), 9)
    assert music.parse_chord("Em7/D")[2] == 2
    v = music.voicing("Cmaj7", 60)
    assert sorted(n % 12 for n in v) == [0, 4, 7, 11] and max(v) - min(v) < 12
    nxt = music.voicing("Fmaj7", 60, v)
    assert sum(abs(a - b) for a, b in zip(sorted(v), sorted(nxt), strict=True)) <= 6


def test_song_data_is_consistent():
    for name, song in music.SONGS.items():
        for key in song.intro + song.loop:
            assert key in song.sections, (name, key)
        for sname, sec in song.sections.items():
            assert sec.bars % len(sec.chords) == 0, (name, sname)
            for chord in sec.chords:
                for sym in chord.split():
                    music.parse_chord(sym)
            for part_name, pattern in sec.play.items():
                part = song.parts[part_name]
                if part.role == "drums":
                    assert all(len(seq) == 16 and d in music.DRUM_LEVEL for d, seq in pattern.items())
                elif part.role == "melody":
                    for bar in pattern:
                        assert len(bar) == 16, (name, sname, part_name)
                        for tok in bar:
                            if tok not in "-.":
                                music.note_to_midi(tok)
                elif pattern != "whole":
                    assert len(pattern) == 16, (name, sname, part_name)


@pytest.mark.parametrize("name", sorted(music.SONGS))
def test_songs_stream_seamlessly(name):
    gen = music.stream(name, SR)
    chunks = []
    got = 0
    steps = 0
    while got < 12 * SR:
        item = next(gen)
        steps += 1
        if item is not None:
            assert item.dtype == np.float32 and item.shape[1] == 2
            chunks.append(item)
            got += len(item)
    assert steps > 20  # the work is spread over many small steps
    x = np.concatenate(chunks)
    assert np.isfinite(x).all() and np.abs(x).max() < 1.0
    rms = 20 * math.log10(float(np.sqrt(np.mean(x[4 * SR:] ** 2))) + 1e-12)
    assert -30 < rms < -12, rms
    # no jumps where one chunk meets the next
    edges = np.cumsum([len(c) for c in chunks])[:-1]
    jumps = np.abs(x[edges] - x[edges - 1]).max()
    assert jumps < 0.25


def test_audio_manager_with_dummy_driver():
    import pygame

    from arcadium.core.audio import Audio

    pygame.mixer.quit()
    audio = Audio({"master": 0.8, "music": 0.6, "sfx": 0.8})
    if not audio.enabled:
        pytest.skip("no mixer available")
    try:
        audio.define("zap", wave="saw", freq=900, freq_end=300, duration=0.15)
        audio.warm("click")
        for i in range(4):
            audio.play("click", pitch=1.0 + 0.05 * i, pan=-0.5)
            audio.play("zap")
        audio.note(64, 0.4, "bell")
        audio.note(40, 0.3, "triangle")
        audio.play("no-such-sound")
        audio.play_music("menu")
        for _ in range(120):
            audio.update(1 / 60)
        assert audio._music is not None and audio._music.started
        audio.play_music("calm")
        for _ in range(30):
            audio.update(1 / 60)
        audio.play_music(None)
        audio.update(1 / 60)
        assert audio._music is None
    finally:
        pygame.mixer.quit()


# ---------------------------------------------------------------- channels that have a sound queued
# Channel.play while another sound is queued corrupts memory inside pygame's mixer: the program crashes a little
# later, somewhere unrelated. Nothing may ever do it, so these tests watch every play rather than wait for a crash.

@pytest.fixture
def watched_mixer(monkeypatch):
    """The mixer with every Channel checked: playing over a queued sound fails the test on the spot."""
    import pygame

    real = pygame.mixer.Channel

    class Watched:
        def __init__(self, n):
            self.n, self.ch = n, real(n)

        def __getattr__(self, name):
            return getattr(self.ch, name)

        def play(self, *args, **kw):
            assert self.ch.get_queue() is None, f"channel {self.n}: play() over a queued sound"
            return self.ch.play(*args, **kw)

    pygame.mixer.quit()
    monkeypatch.setattr(pygame.mixer, "Channel", Watched)
    yield pygame.mixer
    pygame.mixer.quit()


def _audio():
    from arcadium.core.audio import Audio

    audio = Audio({"master": 0.8, "music": 0.6, "sfx": 0.8})
    if not audio.enabled:
        pytest.skip("no mixer available")
    return audio


def _play_until_queued(audio, song):
    audio.play_music(song)
    for _ in range(400):
        audio.update(1 / 60)
        if audio._music.started and audio._music.channel.get_queue() is not None:
            return audio._music.channel
    raise AssertionError("the song never had a second part queued")


def test_starting_a_sound_clears_what_was_queued(watched_mixer):
    audio = _audio()
    ch = _play_until_queued(audio, "menu")
    tone = audio.make_sound(np.zeros((SR, 2), np.float32))
    for fade in (0, 300):                          # stopped dead, or caught in the middle of a fade
        ch.queue(tone)
        audio.halt(ch, fade)
        audio.start(ch, tone, volume=0.5)
        assert ch.get_sound() is tone and ch.get_queue() is None
        assert ch.get_volume() == pytest.approx(0.5, abs=0.01)


def test_a_second_audio_takes_over_a_mixer_that_is_still_playing(watched_mixer):
    first = _audio()
    ch = _play_until_queued(first, "menu")
    second = _audio()                              # the first one was never told to stop
    assert ch.get_queue() is None
    _play_until_queued(second, "calm")


def test_a_games_own_track_never_shares_a_channel_with_the_menu_song(watched_mixer):
    from arcadium.games.pulse_runner import levels, music

    audio = _audio()
    lv = levels.LEVELS[0]
    menu = {ch.n for ch in audio._music_channels} | {ch.n for ch in audio._loop_channels}
    used = []
    for _ in range(3):                             # die, start again while the last take still fades
        track = music.track(lv, levels.build(lv), audio)
        ch = audio.track_channel()
        assert track.start(0.0, ch)
        for _ in range(200):
            track.update()
            if ch.get_queue() is not None:
                break
        assert ch.get_queue() is not None
        used.append(ch.n)
        track.stop(300)
        _play_until_queued(audio, "menu")          # back in the hub: its song starts while the track fades
        audio.play_music(None)
    assert not menu & set(used)
    assert used[0] != used[1]                      # the new take has a channel of its own while the old one fades
    music.clear()


def test_only_the_audio_manager_starts_channels():
    """Games go through ``audio.start`` and ``audio.track_channel``; both keep clear of queued sounds."""
    import re
    from pathlib import Path

    import arcadium

    root = Path(arcadium.__file__).parent
    bad = re.compile(r"find_channel|\b(?:ch|chan|channel)\.play\(")
    for path in root.rglob("*.py"):
        if path.name == "audio.py" and path.parent.name == "core":
            continue
        assert not bad.search(path.read_text(encoding="utf-8")), f"{path.relative_to(root)} starts a channel itself"


# ---------------------------------------------------------------- loops made on a thread
def test_a_loop_made_on_a_thread_stays_silent_until_it_is_ready(watched_mixer):
    import threading
    import time

    audio = _audio()
    go = threading.Event()

    def hum(rate):
        go.wait(10)
        return np.full((rate, 2), 0.1, np.float32)

    def broken(rate):
        raise ValueError("no such sound")

    audio.prepare_loops({"broken": broken, "hum": hum})
    audio.prepare_loops({"hum": broken})                   # already being made: the first recipe stands
    for _ in range(3):
        audio.loop("hum", hum, 0.5)
        audio.update(1 / 60)
    assert not audio.loops_playing()
    go.set()
    until = time.monotonic() + 10
    while not audio.loops_playing() and time.monotonic() < until:
        audio.loop("broken", broken, 0.5)                  # one that can't be made only silences itself
        audio.loop("hum", hum, 0.5)
        time.sleep(0.002)
    assert audio.loops_playing() == ["hum"]
    audio.update(1 / 60)
    audio.update(1 / 60)                                   # not asked for any more: it fades out
    assert not audio.loops_playing()


# ---------------------------------------------------------------------------- recorded songs and effects
def test_recorded_songs_loop_in_layers_that_follow_the_play(watched_mixer):
    import pygame

    from arcadium.core import recorded

    watched_mixer.init(SR, -16, 2)
    for song, stems in recorded.SONGS.items():
        assert recorded.has_song(song), song
        lengths = {len(recorded.read(recorded.stem_path(song, s))) for s in stems}
        assert max(lengths) - min(lengths) <= 64, (song, lengths)            # or the layers would drift apart
    now = [0.0]
    gen = recorded.stream("neon_highway", pygame.mixer.get_init()[0], lambda: now[0])
    first = next(c for c in gen if c is not False)
    now[0] = 1.0
    glide, full = next(gen), next(gen)
    assert first.shape[1] == 2 and np.isfinite(full).all() and np.abs(full).max() <= 1.0
    assert np.abs(glide[0] - first[-1]).max() < 0.3
    rms = lambda x: float(np.sqrt((x ** 2).mean()))  # noqa: E731
    assert rms(full) > rms(first) * 1.1                                       # flat out, more of the band is playing


def test_missing_recordings_fall_back_to_the_composed_song(monkeypatch, tmp_path):
    from arcadium.core import recorded

    monkeypatch.setattr(recorded, "ROOT", tmp_path)
    assert not recorded.has_song("neon_highway")
    assert set(recorded.INSTEAD) <= set(recorded.SONGS) and set(recorded.INSTEAD.values()) <= set(music.SONGS)


def test_every_game_has_a_theme_of_its_own():
    from arcadium.core import recorded
    from arcadium.games.base import discover

    themes = {g.id: g.music for g in discover()}
    assert {k for k, v in themes.items() if v is None} == {"flutter", "gem_cascade", "hex_pulse", "key_rush", "pulse_runner"}      # a place that is heard instead, or music of their own
    assert all(v == k and recorded.has_song(v) for k, v in themes.items() if v), themes


def _names(a):
    return [v.name for v in a.voices]


def _wait(a, seconds):
    for _ in range(round(seconds * 60)):
        a.update(1 / 60)


def test_one_moment_is_one_sound_and_the_important_one_wins(watched_mixer):
    a = _audio()
    for order in (("step", "swap", "coin", "explode"), ("explode", "coin", "swap", "step")):
        for name in order:
            a.play(name)
        assert _names(a) == ["explode"], order
        _wait(a, 3)
    a.play("swap")
    _wait(a, 0.1)
    a.play("explode")                                    # not the same moment: both are heard
    assert _names(a) == ["swap", "explode"]


def test_effects_never_pile_up(watched_mixer):
    a = _audio()
    names = ["swap", "pop", "hit", "coin", "step", "explode", "bounce", "tick", "win", "land", "lm_owl"]
    for i in range(200):
        a.play(names[i * 7 % len(names)])
        _wait(a, 0.06)
        now = _names(a)
        assert len(now) <= mix.MOST and len(set(now)) == len(now), now
        for role, r in mix.ROLES.items():
            assert sum(v.role == role for v in a.voices) <= r.most


def test_steps_keep_a_pace_and_a_tune_is_left_alone(watched_mixer):
    a = _audio()
    assert a.play("step") and not a.play("tick")
    for midi in (60, 64, 67):
        a.note(midi)
    a.play("explode")
    assert sum(n.startswith("note:") for n in _names(a)) == 3


def test_loudness_follows_the_role():
    loud = {r: mix.gain(r, -20.0, 1.0) for r in mix.ROLES}
    assert loud["alarm"] > loud["reward"] > loud["action"] > loud["routine"] == loud["place"]
    assert mix.gain("action", -40.0, 1.0) == 1.0                                 # a quiet recording is not turned up
    assert 0 < mix.gain("action", -20.0, 0.2) < mix.gain("action", -20.0, 1.0)
    assert mix.gain("action", -20.0, 0.0) == 0.0


def test_every_sound_with_a_role_exists():
    from pathlib import Path

    import arcadium

    from arcadium.core import recorded, sfx

    code = "\n".join(p.read_text(encoding="utf-8") for p in Path(arcadium.__file__).parent.rglob("*.py") if p.name != "mix.py")
    known = set(recorded.effects()) | set(sfx.RECIPES)
    assert set(mix.STAND_IN) <= set(recorded.effects()) and set(mix.STAND_IN.values()) <= set(sfx.RECIPES)
    assert not [n for n in mix.ROLE_OF if n not in known and f'"{n}"' not in code]


def test_the_music_steps_back_for_what_matters_and_behind_a_menu(watched_mixer):
    a = _audio()
    a.play("step")
    _wait(a, 0.2)
    assert a.ducked == 0.0
    a.play("explode")
    _wait(a, 0.1)
    assert a.ducked > 0.3
    _wait(a, 2)
    assert a.ducked == 0.0
    a.behind_panel = True
    _wait(a, 0.5)
    assert a.panel == 1.0


def test_recorded_effects_are_clean(watched_mixer):
    import pygame

    from arcadium.core import recorded

    watched_mixer.init(SR, -16, 2)
    takes = recorded.effects()
    assert {"hover", "click", "nh_crash", "lm_step_stone"} <= set(takes)
    for files in takes.values():
        for f in files:
            x = pygame.sndarray.array(pygame.mixer.Sound(str(f))).astype(float) / 32768
            assert 0.02 * SR < len(x) < 6 * SR and np.abs(x).max() < 0.99, f
            assert np.abs(x[-1]).max() < 0.02, f                              # no click at the end


def test_a_game_that_redefines_a_shared_sound_keeps_its_own(watched_mixer):
    from arcadium.core.audio import Audio

    a = Audio({"master": 0.8, "music": 0.6, "sfx": 0.8})
    assert a._takes("hit")
    a.define("hit", Sfx(wave="sine", freq=300, duration=0.1))
    assert a._takes("hit") == []


def test_a_game_can_ask_how_far_into_the_song_it_is(watched_mixer):
    a = _audio()
    assert a.music_time is None
    _play_until_queued(a, "menu")
    m = a._music
    first = m.lengths[0]
    m.since -= first                                        # as if the first piece had been heard to its end
    begun = m.since + first
    m.channel.stop()
    a.start(m.channel, a.make_sound(np.zeros((a.rate, 2), np.float32)))      # the next is playing, nothing is queued
    m.ready.clear()
    m.feed()
    assert m.at == pytest.approx(first) and m.since >= begun
    assert a.music_time == pytest.approx(first, abs=0.5)


def test_no_piece_of_a_song_is_dropped_while_the_mixer_changes_over(watched_mixer):
    """Between two pieces the channel is not busy for a moment, with the next one still waiting: that is not a gap."""
    a = _audio()
    _play_until_queued(a, "menu")
    m = a._music

    class Between:
        def get_busy(self):
            return False

        def get_queue(self):
            return "the next piece"

        def __getattr__(self, name):
            raise AssertionError(f"{name}: nothing may be started or queued now")

    kept, m.channel = m.channel, Between()
    m.ready.append(a._silence)
    waiting = len(m.ready)
    m.feed()
    m.channel = kept
    assert len(m.ready) == waiting


def test_sounds_are_made_beside_the_game_and_kept_for_the_next_run(monkeypatch):
    import threading
    import time

    from arcadium.core import sfx
    from arcadium.core.audio import Audio

    a = Audio({"master": 1.0, "sfx": 1.0, "music": 1.0}, True)
    if not a.enabled:
        pytest.skip("no mixer")
    made, real = [], sfx.render
    monkeypatch.setattr(sfx, "render", lambda *x, **k: made.append(threading.current_thread()) or real(*x, **k))

    def run():
        for i in range(4):
            a.define(f"mine{i}", wave="sine", freq=300 + i, duration=0.1)
        until = time.monotonic() + 10
        while (a._pending or (a._maker and a._maker.is_alive())) and time.monotonic() < until:
            a.update(1 / 60)
            time.sleep(0.005)

    run()
    assert len(made) == 4 and threading.main_thread() not in made
    assert all((f"mine{i}", 0, 1.0) in a._sounds for i in range(4))
    run()
    assert len(made) == 4                                    # the same recipes again: nothing to do
    a.define("mine0", wave="sine", freq=900, duration=0.1)
    assert ("mine0", 0, 1.0) not in a._sounds
