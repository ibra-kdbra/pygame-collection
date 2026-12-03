import math

import pytest

np = pytest.importorskip("numpy")

from arcadium.core import dsp, music, sfx  # noqa: E402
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
