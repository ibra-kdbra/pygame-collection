"""Audio manager: lazy synthesized sound effects, notes and looping music.

If the mixer cannot start (no audio device, headless CI, a browser that has not
been clicked yet) every call becomes a silent no-op, so games never need to
guard audio code.
"""

from __future__ import annotations

import pygame

from . import synth
from .synth import PRESETS, Sfx

MUSIC_FADE_MS = 700


class Audio:
    def __init__(self, settings, enabled: bool = True):
        self.settings = settings
        self.enabled = False
        self.rate = 22050
        self.channels = 1
        self._sounds: dict = {}
        self._custom: dict[str, Sfx] = {}
        self._music_cache: dict[str, pygame.mixer.Sound] = {}
        self._music_name: str | None = None
        self._music_channel: pygame.mixer.Channel | None = None
        self._cooldown: dict[str, float] = {}
        self.time = 0.0
        if enabled:
            self._init_mixer()

    def _init_mixer(self) -> None:
        try:
            if not pygame.mixer.get_init():
                pygame.mixer.pre_init(22050, -16, 2, 512)
                pygame.mixer.init()
            init = pygame.mixer.get_init()
            if not init:
                return
            self.rate, _fmt, self.channels = init
            pygame.mixer.set_num_channels(32)
            pygame.mixer.set_reserved(1)
            self._music_channel = pygame.mixer.Channel(0)
            self.enabled = True
        except Exception:
            self.enabled = False

    # ------------------------------------------------------------------ volumes
    @property
    def sfx_volume(self) -> float:
        return self.settings["master"] * self.settings["sfx"]

    @property
    def music_volume(self) -> float:
        return self.settings["master"] * self.settings["music"]

    def apply_volumes(self) -> None:
        if self.enabled and self._music_channel:
            self._music_channel.set_volume(self.music_volume)

    # ------------------------------------------------------------------ sfx
    def define(self, name: str, sfx: Sfx | None = None, **params) -> None:
        """Register a custom sound effect, e.g. ``audio.define("laser2", wave="saw", freq=900)``."""
        self._custom[name] = sfx or Sfx(**params)
        self._sounds = {k: v for k, v in self._sounds.items() if k[0] != name}

    def _sound(self, name: str, pitch: float = 1.0):
        key = (name, round(pitch, 2))
        snd = self._sounds.get(key)
        if snd is None:
            spec = self._custom.get(name) or PRESETS.get(name)
            if spec is None:
                return None
            if key[1] != 1.0:
                spec = synth.pitched(spec, key[1])
            samples = synth.render(spec, self.rate)
            snd = pygame.mixer.Sound(buffer=synth.to_int16(samples, self.channels))
            self._sounds[key] = snd
        return snd

    def warm(self, *names: str) -> None:
        """Pre-render sounds so their first use never causes a hitch."""
        if self.enabled:
            for n in names:
                self._sound(n)

    def play(self, name: str, volume: float = 1.0, pitch: float = 1.0, pan: float = 0.0, cooldown: float = 0.0):
        """Play a sound effect. ``pan`` is -1 (left) .. 1 (right)."""
        if not self.enabled:
            return None
        if cooldown:
            last = self._cooldown.get(name, -1e9)
            if self.time - last < cooldown:
                return None
            self._cooldown[name] = self.time
        try:
            snd = self._sound(name, pitch)
            if snd is None:
                return None
            ch = snd.play()
            if ch is not None:
                v = max(0.0, min(1.0, volume * self.sfx_volume))
                if pan:
                    pan = max(-1.0, min(1.0, pan))
                    ch.set_volume(v * min(1.0, 1 - pan), v * min(1.0, 1 + pan))
                else:
                    ch.set_volume(v)
            return ch
        except Exception:
            return None

    def note(self, midi: float, duration: float = 0.5, wave: str = "pluck", volume: float = 0.45):
        """Play a musical note (used by music and rhythm games)."""
        if not self.enabled:
            return None
        name = f"note:{wave}:{midi}:{duration}"
        if name not in self._custom:
            self._custom[name] = Sfx(wave, synth.midi_to_freq(midi), None, duration, 0.004, duration * 0.4,
                                     0.5, min(0.15, duration * 0.4), volume)
        return self.play(name)

    def stop_all(self) -> None:
        if self.enabled:
            for i in range(1, pygame.mixer.get_num_channels()):
                pygame.mixer.Channel(i).stop()

    # ------------------------------------------------------------------ music
    def play_music(self, name: str | None) -> None:
        if not self.enabled or name == self._music_name:
            return
        self._music_name = name
        ch = self._music_channel
        if ch is None:
            return
        if name is None:
            ch.fadeout(MUSIC_FADE_MS)
            return
        snd = self._music_cache.get(name)
        if snd is None:
            track = synth.TRACKS.get(name)
            if track is None:
                return
            try:
                data = synth.render_track(track, self.rate)
            except Exception:
                data = None
            if data is None:
                return
            snd = pygame.mixer.Sound(buffer=synth.to_int16(data, self.channels))
            self._music_cache[name] = snd
        ch.set_volume(self.music_volume)
        ch.play(snd, loops=-1, fade_ms=MUSIC_FADE_MS)

    def update(self, dt: float) -> None:
        self.time += dt
