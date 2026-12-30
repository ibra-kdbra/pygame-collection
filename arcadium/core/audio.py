"""Audio manager: synthesised sound effects and notes, and streamed music.

Sound effects are rendered once per variant (two or three slightly different
takes that play in turn, so repeated sounds never machine-gun) and cached;
other pitches are resampled from those takes. Sounds a game defines are
pre-rendered a few per frame so their first use never hitches.

Recorded effects and songs (:mod:`arcadium.core.recorded`) come first where there
are any. Other music is composed and rendered while it plays (see
:mod:`arcadium.core.music`): a few milliseconds of work per frame keep a couple of bars ready, which are
queued back to back on a reserved channel. When the song changes the old one fades
out before the new one starts.

Which effects are heard when several start at once is decided in :mod:`arcadium.core.mix`.

If the mixer cannot start (no audio device, headless CI, no NumPy) every call
becomes a silent no-op, so games never need to guard audio code.
"""

from __future__ import annotations

import random
import threading
import time
from collections import deque

import pygame

from ..config import IS_WEB
from . import mix
from .soundspec import Sfx, midi_to_freq
from .turns import short_turns

RATE = 44100
MUSIC_FADE_MS = 900          # a song coming in
MUSIC_OUT_MS = 350           # and one going: the next waits for it, two songs in two keys never play together
SOUND_CACHE = 360            # rendered sounds kept (pitched copies included)
WARM_BUDGET = 0.006          # seconds per frame spent pre-rendering sounds
MUSIC_BUDGET = 0.004         # seconds per frame spent rendering music once a little is ready
MUSIC_AHEAD = 2              # finished chunks (about a bar each) kept ready behind the queued one
LOOP_CHANNELS = 6            # channels kept for looping sounds (engines, wind, rain)
LOOP_FADE_MS = 160           # a loop nobody refreshed this frame fades out over this long
DUCK_IN, DUCK_OUT = 0.08, 1.4   # seconds the music and the loops take to step back, and to return
GIVE_WAY_MS = 40             # how fast a sound that has to make way fades
MUSIC_LEVEL = 0.7            # under the effects: a song's loudest notes are no louder than what the player does
PANEL = 0.45                 # how far the music steps back behind a menu
TRACK_CHANNELS = 2           # channels kept for a soundtrack a game plays itself (one can fade as the next starts)

# Legacy wave names used by ``note()`` callers -> instrument in the music module.
_NOTE_INSTRUMENT = {"pluck": ("pluck", {"bright": 0.55, "ring": 1.2}), "bell": ("mallet", {"kind": "glass", "decay": 1.2}),
                    "marimba": ("mallet", {"kind": "marimba", "decay": 0.7}), "triangle": ("tri", {}),
                    "sine": ("keys", {}), "keys": ("keys", {}), "square": ("chip", {"shape": "square"}),
                    "saw": ("lead", {"shape": "saw", "rolloff": 0.2}), "chip": ("chip", {})}


class _Music:
    """One song being rendered and played on one channel.

    Fades are done by stepping the channel volume each frame: SDL's own fades
    are reset whenever a queued chunk starts.
    """

    def __init__(self, name: str, channel, audio: Audio):
        from . import music, recorded

        self.name = name
        self.channel = channel
        self.audio = audio
        if recorded.has_song(name) and not IS_WEB:        # they are read on a thread
            self.gen = recorded.stream(name, audio.rate, lambda: audio.intensity or 0.0)
        else:
            self.gen = music.stream(name if name in music.SONGS else recorded.INSTEAD.get(name, "arcade"), audio.rate, seed=random.Random().randrange(1 << 30))
        self.ready: deque = deque()
        self.lengths: deque = deque()       # seconds of each piece that has been handed over and not heard to the end
        self.at = 0.0                       # where in the song the piece being heard begins, and when it did
        self.since = 0.0
        self.started = False
        self.level = 0.0
        self.target = 1.0

    def pump(self, budget: float) -> None:
        end = time.perf_counter() + budget
        while len(self.ready) < MUSIC_AHEAD and time.perf_counter() < end:
            item = next(self.gen)
            if item is False:       # still being read from disk
                return
            if item is not None:
                self.ready.append(self.audio.make_sound(item))

    def feed(self) -> None:
        ch = self.channel
        now = time.perf_counter()
        if self.started and len(self.lengths) > 1 and ch.get_queue() is None:      # the next piece has begun
            due = self.since + self.lengths[0]
            self.at += self.lengths.popleft()
            self.since = due if abs(now - due) < 0.06 else now      # seen up to a frame late: go by its length
        if not self.ready:
            return
        # The first piece, or it fell behind: go on from what is ready. While the mixer changes over to the queued piece it
        # is not busy for a moment either, and starting then would drop that piece: an empty queue tells the two apart.
        if not self.started or ch.get_queue() is None and not ch.get_busy():
            snd = self.ready.popleft()
            self.at += sum(self.lengths)
            self.lengths.clear()
            self.audio.start(ch, snd, volume=None if self.started else 0.0)
            self.started, self.since = True, now
        elif ch.get_queue() is None:
            snd = self.ready.popleft()
            ch.queue(snd)
        else:
            return
        self.lengths.append(snd.get_length())

    @property
    def heard(self) -> float | None:
        """Seconds of the song that have been heard so far, or None before it begins."""
        return self.at + time.perf_counter() - self.since if self.started else None

    def urgent(self) -> bool:
        return not self.started or not self.ready or self.channel.get_queue() is None

    def update(self, dt: float) -> bool:
        """Advance fades and keep the channel fed; returns False once faded out and stopped."""
        step = dt * 1000.0 / (MUSIC_FADE_MS if self.target > 0.0 else MUSIC_OUT_MS)
        if self.target > self.level:
            self.level = min(self.target, self.level + step)
        else:
            self.level = max(self.target, self.level - step)
        if self.target <= 0.0 and self.level <= 0.0:
            self.audio.halt(self.channel)
            return False
        self.feed()
        if self.target > 0.0 and len(self.ready) < MUSIC_AHEAD:
            self.pump(0.012 if self.urgent() else MUSIC_BUDGET)
            self.feed()
        if self.started:
            self.channel.set_volume(self.level * MUSIC_LEVEL * self.audio.music_volume * (1.0 - self.audio.ducked) * (1.0 - PANEL * self.audio.panel))
        return True


class Audio:
    def __init__(self, settings, enabled: bool = True):
        self.settings = settings
        self.enabled = False
        self.rate = RATE
        self.channels = 2
        self._float = False
        self._sounds: dict = {}            # (name, variant, pitch) -> Sound
        self._custom: dict[str, Sfx] = {}
        self._turn: dict[str, int] = {}     # round-robin position per sound
        self._cooldown: dict[str, float] = {}
        self._pending: deque = deque()      # (name, variant) waiting to be pre-rendered
        self._maker = None                  # the thread that does it, while there is anything to do
        self._music: _Music | None = None
        self._fading: list[_Music] = []
        self._music_name: str | None = None
        self._music_channels: list = []
        self._silence = None
        self._loop_channels: list = []
        self._track_channels: list = []
        self._loop_sounds: dict = {}        # key -> Sound
        self._loop_making: dict = {}        # key -> its samples once made on the background thread, None until then
        self._loops: dict = {}              # key -> [channel, touched this frame]
        self.time = 0.0
        self.intensity = None               # how much is going on, 0..1: a scene may set it, and songs with layers follow
        self.ducked = 0.0                   # how far the music and the loops are turned down just now, under something important
        self._duck = 0.0                    # and how far they are on their way to
        self.panel = 0.0                    # 0..1: how far a menu over the game has turned the music down
        self.behind_panel = False           # whether there is one
        self.voices: list[mix.Voice] = []   # the effects sounding now
        self.instead: dict = {}             # shared sound -> what the running game plays in its place, None for nothing
        self._told = -1e9                   # when an alarm or a reward was last heard
        self._loud: dict = {}               # (name, variant) -> how loud its recording is
        if enabled:
            self._init_mixer()

    def _init_mixer(self) -> None:
        try:
            from . import music, recorded, sfx  # noqa: F401 - needs NumPy; without it the game runs silent
        except ImportError:
            return
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.pre_init(RATE, -16, 2, 1024 if IS_WEB else 512)
                pygame.mixer.init()
            init = pygame.mixer.get_init()
            if not init:
                return
            self.rate, fmt, self.channels = init
            self._float = fmt in (32784, 33056)  # 32-bit float output
            pygame.mixer.set_num_channels(32)
            pygame.mixer.set_reserved(2 + LOOP_CHANNELS + TRACK_CHANNELS)
            self._music_channels = [pygame.mixer.Channel(0), pygame.mixer.Channel(1)]
            self._loop_channels = [pygame.mixer.Channel(2 + i) for i in range(LOOP_CHANNELS)]
            self._track_channels = [pygame.mixer.Channel(2 + LOOP_CHANNELS + i) for i in range(TRACK_CHANNELS)]
            self.enabled = True
            import numpy as np

            self._silence = self.make_sound(np.zeros((32, 2), np.float32))
            for i in range(pygame.mixer.get_num_channels()):   # the mixer may still be playing for an earlier Audio
                self.halt(pygame.mixer.Channel(i))
        except Exception:
            self.enabled = False

    # ------------------------------------------------------------------ volumes
    @property
    def sfx_volume(self) -> float:
        return self.settings["master"] * self.settings["sfx"]

    @property
    def music_time(self) -> float | None:
        """How far into its song the music is, in seconds, for a scene that moves to the beat; None in silence."""
        return self._music.heard if self.enabled and self._music is not None else None

    @property
    def music_volume(self) -> float:
        return self.settings["master"] * self.settings["music"]

    def apply_volumes(self) -> None:
        if self.enabled and self._music is not None and self._music.started:
            self._music.channel.set_volume(self._music.level * MUSIC_LEVEL * self.music_volume)

    def halt(self, channel, fade_ms: int = 0) -> None:
        """Stop a channel that may have a sound queued. (Stopping or fading a channel starts its
        queued sound, so the queue is swapped for a moment of silence first.)"""
        if not self.enabled or channel is None:
            return
        try:
            if channel.get_queue() is not None and self._silence is not None:
                channel.queue(self._silence)
            if fade_ms:
                channel.fadeout(fade_ms)
            else:
                channel.stop()
        except pygame.error:
            pass

    def start(self, channel, sound, loops: int = 0, volume: float | None = None) -> None:
        """Play ``sound`` on ``channel`` now, whatever the channel was doing.

        Always start queued music through this. Calling ``channel.play`` while another sound is queued
        corrupts memory inside pygame's mixer, and the program crashes some time later.
        """
        self.halt(channel)
        if volume is not None:           # after the halt, which can leave a fading channel turned down
            channel.set_volume(volume)
        channel.play(sound, loops=loops)

    def track_channel(self):
        """A channel for a soundtrack the game plays itself, apart from the ones ``play_music`` uses."""
        if not self.enabled:
            return None
        idle = [ch for ch in self._track_channels if not ch.get_busy()]
        ch = (idle or self._track_channels)[0]
        self._track_channels.remove(ch)          # the one used longest ago comes first next time
        self._track_channels.append(ch)
        return ch

    # ------------------------------------------------------------------ buffers
    def make_sound(self, x) -> pygame.mixer.Sound:
        """A mixer Sound from a float stereo array in -1..1."""
        import numpy as np

        if self.channels == 1:
            x = x.mean(axis=1)
        elif self.channels > 2:
            x = np.repeat(x, self.channels // 2, axis=1)[:, : self.channels]
        if self._float:
            data = np.ascontiguousarray(np.clip(x, -1.0, 1.0), dtype=np.float32)
        else:
            data = np.ascontiguousarray(np.clip(x * 32767.0, -32767, 32767).astype(np.int16))
        return pygame.mixer.Sound(buffer=data.tobytes())

    # ------------------------------------------------------------------ sfx
    def define(self, name: str, sfx: Sfx | None = None, **params) -> None:
        """Register a custom sound effect, e.g. ``audio.define("laser2", wave="saw", freq=900)``."""
        new = sfx or Sfx(**params)
        if self._custom.get(name) == new:
            return                                 # another run of the same game: what is made stays
        self._custom[name] = new
        self._sounds = {k: v for k, v in list(self._sounds.items()) if k[0] != name}      # (lists: the maker may be adding to them)
        self._loud = {k: v for k, v in list(self._loud.items()) if k[0] != name}
        if self.enabled:
            self._pending.append((name, 0))

    def _source(self, name: str):
        from . import sfx

        return self._custom.get(name) or sfx.RECIPES.get(mix.STAND_IN.get(name, name))

    def _takes(self, name: str) -> list:
        """The recordings of ``name``, unless a game has made one of the shared sounds its own."""
        from . import recorded, sfx

        return [] if name in self._custom and name in sfx.RECIPES else recorded.effects().get(name, [])

    def _variants(self, name: str) -> int:
        from . import sfx

        takes = self._takes(name)
        if takes:
            return len(takes)
        return 1 if (name in sfx.NO_VARIANTS or name.startswith("note:")) else 3

    def _render(self, name: str, variant: int):
        """The take ``variant`` of ``name`` at its own pitch, cached."""
        key = (name, variant, 1.0)
        snd = self._sounds.get(key)
        takes = self._takes(name) if snd is None else []
        if takes:
            snd = pygame.mixer.Sound(str(takes[variant % len(takes)]))
            self._store(key, snd)
        elif snd is None:
            source = self._source(name)
            if source is None:
                return None
            if name.startswith("note:"):
                x = self._render_note(source)
            else:
                from . import sfx

                x = sfx.render(source, self.rate, 1.0, variant, name)
            snd = self.make_sound(x)
            self._store(key, snd)
        return snd

    def _render_note(self, spec):
        import numpy as np

        from . import dsp, music, sfx

        inst, params = spec
        wave, midi, duration, volume = inst
        name, p = _NOTE_INSTRUMENT.get(wave, _NOTE_INSTRUMENT["pluck"])
        rng = np.random.default_rng(int(midi * 7) + 3)
        x = music.INSTRUMENTS[name](midi_to_freq(midi), duration, 0.85, self.rate, rng, {**p, **params})
        x = dsp.fade_edges(np.asarray(x, dtype=np.float64), self.rate, 0.001, 0.03)
        stereo = dsp.to_stereo(x, 0.0, width=0.4, sr=self.rate)
        wet = dsp.convolve(x, sfx.room_ir(self.rate))
        out = np.zeros_like(wet)
        out[: len(stereo)] += stereo
        out += wet * 0.12 * 10 ** ((dsp.loudness(stereo, self.rate) - dsp.loudness(wet, self.rate)) / 20)
        return dsp.normalize(out, self.rate, -22.0 + 10 * np.log10(max(volume, 0.01) / 0.3)).astype(np.float32)

    def _pitched(self, name: str, variant: int, pitch: float):
        key = (name, variant, pitch)
        snd = self._sounds.get(key)
        if snd is not None:
            return snd
        base = self._render(name, variant)
        if base is None or pitch == 1.0:
            return base
        import numpy as np

        raw = pygame.sndarray.array(base).astype(np.float32)
        if raw.ndim == 1:
            raw = raw[:, None]
        n = max(1, int(len(raw) / pitch))
        pos = np.arange(n) * pitch
        out = np.stack([np.interp(pos, np.arange(len(raw)), raw[:, c]) for c in range(raw.shape[1])], axis=1)
        snd = pygame.sndarray.make_sound(np.ascontiguousarray(out.astype(raw.dtype if self._float else np.int16)))
        self._store(key, snd)
        return snd

    def _store(self, key, snd) -> None:
        self._sounds[key] = snd
        if len(self._sounds) > SOUND_CACHE:
            for k in list(self._sounds)[: len(self._sounds) - SOUND_CACHE]:
                if k[2] != 1.0:  # keep the base takes, drop old pitched copies first
                    self._sounds.pop(k, None)

    def warm(self, *names: str) -> None:
        """Render sounds now so their first use never causes a hitch."""
        if self.enabled:
            for n in names:
                if self._render(n, 0) is not None:
                    self._loudness(n, 0)
                    self._pending.extend((n, v) for v in range(1, len(self._takes(n))) if (n, v) not in self._loud)

    def play(self, name: str, volume: float = 1.0, pitch: float = 1.0, pan: float = 0.0, cooldown: float = 0.0):
        """Play a sound effect. ``pan`` is -1 (left) .. 1 (right)."""
        name = self.instead.get(name, name)
        if not self.enabled or name is None:
            return None
        if cooldown:
            last = self._cooldown.get(name, -1e9)
            if self.time - last < cooldown:
                return None
            self._cooldown[name] = self.time
        role = mix.role_of(name)
        self.voices = [v for v in self.voices if v.end > self.time and v.channel.get_sound() is v.sound]
        heard, gone = mix.admit(self.voices, name, role, self.time)
        if not heard:
            return None
        try:
            count = self._variants(name)
            turn = self._turn.get(name, 0)
            self._turn[name] = turn + 1
            snd = self._pitched(name, turn % count, round(pitch, 2))
            if snd is None:
                return None
            for v in gone:
                self.halt(v.channel, 0 if v.start == self.time else GIVE_WAY_MS)     # one of this frame was not heard yet
                self.voices.remove(v)
            ch = snd.play()
            if mix.ROLES[role].duck:
                self._told = self.time
            volume = mix.gain(role, self._loudness(name, turn % count), volume)
            self._duck = max(self._duck, mix.ROLES[role].duck * min(1.0, volume * 1.5))
            if ch is not None:
                self.voices.append(mix.Voice(name, role, self.time, self.time + snd.get_length(), ch, snd))
                v = min(1.0, volume * self.sfx_volume)
                if pan:
                    pan = max(-1.0, min(1.0, pan))
                    ch.set_volume(v * min(1.0, 1 - pan), v * min(1.0, 1 + pan))
                else:
                    ch.set_volume(v)
            if turn + 1 < count:
                self._pending.append((name, turn + 1))
            return ch
        except Exception:
            return None

    def just_told(self) -> bool:
        """Whether an alarm or a reward was heard in the last few seconds."""
        return self.time - self._told < 4.0

    def _loudness(self, name: str, variant: int) -> float:
        key = (name, variant)
        if key not in self._loud:
            from . import dsp

            x = pygame.sndarray.array(self._render(name, variant)).astype("float32")
            self._loud[key] = dsp.loudness(x if self._float else x / 32768, self.rate)
        return self._loud[key]

    def note(self, midi: float, duration: float = 0.5, wave: str = "pluck", volume: float = 0.45, **params):
        """Play a musical note on one of the music instruments (``wave`` names it: pluck, bell,
        marimba, keys, triangle, square, saw)."""
        if not self.enabled:
            return None
        name = f"note:{wave}:{midi}:{round(duration, 3)}:{volume}"
        if name not in self._custom:
            self._custom[name] = ((wave, midi, duration, volume), params)
        return self.play(name)

    def stop_all(self) -> None:
        if self.enabled:
            for i in range(len(self._music_channels), pygame.mixer.get_num_channels()):
                self.halt(pygame.mixer.Channel(i))
        self._loops.clear()
        self.voices.clear()

    # ------------------------------------------------------------------ loops
    def warm_loop(self, key: str, make) -> None:
        """Render a looping sound now: ``make(rate)`` returns a float stereo array in -1..1 with no seam."""
        if self.enabled and key not in self._loop_sounds:
            try:
                from . import recorded

                self._loop_sounds[key] = self.make_sound(recorded.loop(key, make, self.rate))
            except Exception:  # a broken loop only silences itself
                self._loop_sounds[key] = None

    def prepare_loops(self, loops: dict) -> None:
        """Make looping sounds on a background thread, one after another; until its turn has come a loop stays silent
        instead of holding the game up. ``loops`` is {key: make}, as for ``warm_loop``."""
        from . import recorded

        new = {k: make for k, make in loops.items() if k not in self._loop_sounds and k not in self._loop_making}
        if not self.enabled or not new or IS_WEB:           # without threads a loop is made when it is first heard
            return
        self._loop_making.update(dict.fromkeys(new))
        rate, making = self.rate, self._loop_making

        def work() -> None:
            with short_turns():
                for key, make in new.items():
                    try:
                        making[key] = recorded.loop(key, make, rate)
                    except Exception:  # a broken loop only silences itself
                        making[key] = False

        threading.Thread(target=work, name="arcadium-loops", daemon=True).start()

    def loop(self, key: str, make, volume: float, pan: float = 0.0) -> None:
        """Keep a looping sound playing at ``volume`` for as long as this is called every frame.

        A loop that is not called for a frame (its scene paused or closed) fades out by itself.
        """
        if not self.enabled:
            return
        if key in self._loop_making and key not in self._loop_sounds:
            made = self._loop_making[key]
            if made is None:
                return
            self._loop_sounds[key] = None if made is False else self.make_sound(made)
        slot = self._loops.get(key)
        if slot is None:
            if volume <= 0.001:
                return
            self.warm_loop(key, make)
            snd = self._loop_sounds.get(key)
            busy = {id(v[0]) for v in self._loops.values()}
            free = [ch for ch in self._loop_channels if id(ch) not in busy]
            if snd is None or not free:
                return
            ch = free[0]
            self._loop_making.pop(key, None)
            self.start(ch, snd, loops=-1)
            slot = self._loops[key] = [ch, True]
        ch = slot[0]
        slot[1] = True
        v = max(0.0, min(1.0, volume * self.sfx_volume * (1.0 - self.ducked)))
        pan = max(-1.0, min(1.0, pan))
        try:
            ch.set_volume(v * min(1.0, 1 - pan), v * min(1.0, 1 + pan))
        except pygame.error:
            pass

    def loops_playing(self) -> list[str]:
        return list(self._loops)

    def _update_loops(self) -> None:
        for key, slot in list(self._loops.items()):
            if slot[1]:
                slot[1] = False
                continue
            try:
                slot[0].fadeout(LOOP_FADE_MS)
            except pygame.error:
                pass
            del self._loops[key]

    # ------------------------------------------------------------------ music
    def play_music(self, name: str | None) -> None:
        if not self.enabled or name == self._music_name:
            return
        from . import music, recorded

        self._music_name = name
        self.intensity = None
        old = self._music
        self._music = None
        if old is not None:
            old.target = 0.0
            if old.started:
                self._fading.append(old)
            else:
                self.halt(old.channel)
        if name is None or (name not in music.SONGS and name not in recorded.INSTEAD and name not in recorded.SONGS):
            return
        busy = {id(m.channel) for m in self._fading}
        free = [c for c in self._music_channels if id(c) not in busy]
        if not free:  # switching faster than the fades: cut the oldest one short
            oldest = self._fading.pop(0)
            self.halt(oldest.channel)
            free = [oldest.channel]
        try:
            self._music = _Music(name, free[0], self)
        except Exception:
            self._music = None

    def update(self, dt: float) -> None:
        self.time += dt
        if not self.enabled:
            return
        self._update_loops()
        if self._duck > self.ducked:
            self.ducked = min(self._duck, self.ducked + dt / DUCK_IN)
        else:
            self.ducked = max(0.0, self.ducked - dt / DUCK_OUT)
            self._duck = 0.0
        self.panel = min(1.0, self.panel + dt / 0.25) if self.behind_panel else max(0.0, self.panel - dt / 0.6)
        try:
            self._fading = [m for m in self._fading if m.update(dt)]
            if self._music is not None and not self._fading:
                self._music.update(dt)
            elif self._music is not None and len(self._music.ready) < MUSIC_AHEAD:
                self._music.pump(MUSIC_BUDGET)
        except Exception:
            self._music = None
        if self._pending and IS_WEB:                # no threads there: a little in every frame
            end = time.perf_counter() + WARM_BUDGET
            while self._pending and time.perf_counter() < end:
                self._make_next()
        elif self._pending and (self._maker is None or not self._maker.is_alive()):
            self._maker = threading.Thread(target=self._make_all, name="arcadium-sounds", daemon=True)
            self._maker.start()

    def _make_all(self) -> None:
        with short_turns():
            while self._pending:
                self._make_next()

    def _make_next(self) -> None:
        name, variant = self._pending.popleft()
        recipe = self._custom.get(name)
        try:
            if self._render(name, variant) is not None:
                self._loudness(name, variant)
        except Exception:  # a broken definition only costs that one sound
            self._custom.pop(name, None)
            return
        if self._custom.get(name) is not recipe:    # defined anew meanwhile: that one is waiting too
            self._sounds.pop((name, variant, 1.0), None)
            self._loud.pop((name, variant), None)
