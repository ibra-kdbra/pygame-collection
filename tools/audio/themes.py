"""A theme for every other game. Each has its own tune, chords, tempo, groove and band; ``perform`` arranges them all.

A tune is written as notes and lengths, ``e2 g2 b4 r8``, in steps of the bar; each note is the nearest of its name to
the one before (``'`` asks for the one above, ``,`` for the one below) that stays within the tune's range. ``a|b|c|d / x`` is eight bars: the four, then again ending in ``x``.
Every theme has two layers: ``base``, and ``lift``, which comes in when the game gets busy.
"""

from __future__ import annotations

import re
from functools import lru_cache

import kit
import numpy as np
from kit import SR, TAU, Mix, adsr, band, drive, fade, hz, noise, room, saw, square, stereo, sweep
from songs import clap, hat, hit, kick, player, snare_gated, syn_bass, syn_lead, syn_pad, syn_pluck, tom

from arcadium.core.music import parse_chord, voicing

THEMES: dict = {}


# ---------------------------------------------------------------------------- more players for the band
def _t(sec):
    return np.arange(int(sec * SR)) / SR


def _end(x, rel=0.03):
    return fade(stereo(x) if x.ndim == 1 else x, 0, rel)


def epiano(m, dur, vel=0.8):
    t = _t(min(dur + 0.25, 2.5))
    f = hz(m)
    x = np.sin(TAU * f * t + 1.5 * vel * np.exp(-t / 0.35) * np.sin(TAU * f * t)) + 0.22 * vel * np.sin(TAU * f * 14 * t) * np.exp(-t / 0.05)
    return _end(x * np.exp(-t / 0.9) * 0.2, 0.2)


def organ(m, dur, vel=0.8):
    t = _t(dur + 0.04)
    f = hz(m) * (1 + 0.0025 * np.sin(TAU * 6.1 * t))
    p = TAU * np.cumsum(f) / SR
    return _end(sum(g * np.sin(p * k) for k, g in ((0.5, 0.5), (1, 1), (1.5, 0.45), (2, 0.6), (3, 0.3), (4, 0.25), (8, 0.12))) * adsr(len(t), 0.004, 1, 1, 0.03) * 0.09)


def chip(m, dur, vel=0.8, duty=0.25):
    t = _t(dur + 0.02)
    f = hz(m) * 2 ** (0.2 * np.clip((t - 0.16) / 0.2, 0, 1) * np.sin(TAU * 6 * t) / 12)
    return _end(sweep(square(f, len(t), duty), 5200, 0) * adsr(len(t), 0.002, 0.2, 0.6, 0.02) * 0.14, 0.01)


def string(m, dur, vel=0.8, bright=0.5, ring=1.0):
    """A plucked string: a burst of noise going round and round, a little duller each time."""
    period = SR / hz(m)
    p = max(8, int(period))
    rng = np.random.default_rng(int(m) * 7 + 1)
    loop = rng.uniform(-1, 1, p)
    for _ in range(int((1 - bright) * 6)):
        loop = (loop + np.roll(loop, 1)) / 2
    loop -= loop.mean()
    out = []
    keep = 0.5 ** (p / SR / (0.35 * ring))
    for _ in range(int((min(dur, 3) + 0.2) * SR / p) + 1):
        out.append(loop)
        loop = (0.5 * loop + 0.25 * np.roll(loop, 1) + 0.25 * np.roll(loop, -1)) * keep if len(out) % (1 + int(200 / p)) == 0 else loop * keep
    x = np.concatenate(out)
    return _end(kit.varispeed(stereo(x), p / period)[:, 0] * 0.35 * vel, 0.12)


def upright(m, dur, vel=0.8):
    x = string(m, dur, vel, 0.2, 1.6)
    t = np.arange(len(x)) / SR
    return x + stereo(np.sin(TAU * hz(m) * t) * np.exp(-t / 0.35) * np.minimum(1, (t[-1] - t) / 0.1) * 0.22 * vel)


def twang(m, dur, vel=0.8):
    x = string(m, dur + 0.2, vel, 0.9, 1.8)
    t = np.arange(len(x)) / SR
    return band(drive(x * (1 - 0.35 * (0.5 + 0.5 * np.sin(TAU * 7.5 * t)))[:, None], 1.6), 0, 3400)


def sub(m, dur, vel=0.8):
    t = _t(dur + 0.03)
    f = hz(m) * (1 + 0.6 * np.exp(-t / 0.012))
    p = TAU * np.cumsum(f) / SR
    return _end(drive(np.sin(p) + 0.2 * np.sin(2 * p), 1.8) * adsr(len(t), 0.003, 0.4, 0.75, 0.03) * 0.3)


def acid(m, dur, vel=0.8):
    t = _t(dur + 0.02)
    return _end(drive(sweep(saw(hz(m), len(t)), 220 + 2600 * vel ** 2 * np.exp(-t / 0.09), 0.75), 2) * adsr(len(t), 0.002, 0.2, 0.6, 0.02) * 0.2)


def kalimba(m, dur, vel=0.8):
    t = _t(1.1)
    f = hz(m)
    x = np.sin(TAU * f * t) * np.exp(-t / 0.33) + 0.3 * np.sin(TAU * f * 5.43 * t) * np.exp(-t / 0.04) + 0.12 * np.sin(TAU * f * 2 * t) * np.exp(-t / 0.15)
    return _end(x * 0.25 * vel)


def musicbox(m, dur, vel=0.8):
    t = _t(1.6)
    f = hz(m)
    x = sum(g * np.sin(TAU * f * k * t) * np.exp(-t / d) for k, g, d in ((1, 1, 0.55), (2.76, 0.4, 0.2), (5.4, 0.25, 0.08), (8.9, 0.12, 0.03)))
    return _end(x * 0.2 * vel)


def whistle(m, dur, vel=0.8, wob=0.25):
    t = _t(dur + 0.08)
    f = hz(m) * 2 ** ((-0.8 * np.exp(-t / 0.03) + wob * np.clip((t - 0.12) / 0.2, 0, 1) * np.sin(TAU * 5.6 * t)) / 12)
    air = band(noise(len(t), int(m)), hz(m) * 0.8, hz(m) * 1.6) * 0.25
    return _end((np.sin(TAU * np.cumsum(f) / SR) + air) * adsr(len(t), 0.03, 0.5, 0.85, 0.07) * 0.18 * vel)


def theremin(m, dur, vel=0.8):
    return whistle(m, dur, vel, 0.6)


def accordion(m, dur, vel=0.8):
    t = _t(dur + 0.05)
    x = square(hz(m) * 1.004, len(t), 0.3) + square(hz(m) * 0.996, len(t), 0.3) + 0.4 * square(hz(m) * 2, len(t), 0.4)
    return _end(sweep(x, 2600, 0.1) * adsr(len(t), 0.02, 0.5, 0.85, 0.05) * 0.08)


def clav(m, dur, vel=0.8):
    t = _t(min(dur, 0.5) + 0.05)
    x = band(square(hz(m), len(t), 0.15), 250)
    return _end(sweep(x, 900 + 5000 * vel * np.exp(-t / 0.05), 0.5) * np.exp(-t / 0.2) * 0.2)


def brass(m, dur, vel=0.8):
    t = _t(dur + 0.06)
    x = saw(hz(m) * 1.003, len(t)) + saw(hz(m) * 0.997, len(t), 0.4)
    return _end(sweep(x, 400 + 3800 * vel * np.minimum(1, t / 0.05) * np.exp(-t / 0.6), 0.1) * adsr(len(t), 0.015, 0.3, 0.75, 0.05) * 0.1)


def choir(notes, dur, seed=0):
    n = int((dur + 0.8) * SR)
    t = np.arange(n) / SR
    x = sum(saw(hz(k + 0.08 * (j - 1)) * (1 + 0.004 * np.sin(TAU * (4.7 + 0.4 * j) * t + k)), n, 0.3 * j) for k in notes for j in range(3))
    x = band(x, 350, 900, 2) + 0.6 * band(x, 1000, 1500, 2)
    return stereo(x * adsr(n, 0.3, 1, 0.9, 0.8) * 0.05)


def strings(notes, dur, seed=0):
    parts = [player("violins")(n + (12 if n < 55 else 0), dur, 0.7) for n in notes]
    out = np.zeros((max(map(len, parts)), 2))
    for p in parts:
        out[: len(p)] += p
    return out


SYNTHS = dict(epiano=epiano, organ=organ, chip=chip, guitar=lambda m, d, v=0.8: string(m, d, v, 0.55, 1.4), upright=upright, twang=twang, sub=sub, acid=acid,
              kalimba=kalimba, musicbox=musicbox, whistle=whistle, theremin=theremin, accordion=accordion, clav=clav, brass=brass, bass=syn_bass, lead=syn_lead,
              pluck=lambda m, d, v=0.8: stereo(syn_pluck(m, d, v)))
PADS = dict(pad=syn_pad, choir=choir, strings=strings)


@lru_cache(maxsize=4000)
def _again(name, m, dur, vel):
    return SYNTHS[name](m, dur, vel)


def instrument(name):
    """A synthesizer plays the same note the same way; a recorded player takes turns between its takes."""
    return (lambda m, dur, vel=0.8: _again(name, m, round(dur, 4), vel)) if name in SYNTHS else player(name)


# ---------------------------------------------------------------------------- the drummer
def _synthperc(name, sec):
    return fade(kit.read(kit.SRC / f"synthperc/samples/{name}.flac")[: int(sec * SR)], 0, sec * 0.3) * 0.5


VOICES = {
    "kick": lambda k: kick(47), "thud": lambda k: kick(54, 0.4, 0.3) * 0.6 + _fit(hit("BDrumNewhit_v5", 0.4), 0.3) * 0.6, "boom": lambda k: hit("BDrumNewhit_v6", 0.9),
    "snare": lambda k: hit("Snare2-HitSN_v7", 0.3), "soft": lambda k: hit("Snare2-HitSN_v3", 0.2), "gate": lambda k: snare_gated(room(2, 5200, 9)), "clap": lambda k: clap(2 + k),
    "tight": lambda k: _synthperc("Snare14", 0.25), "hat": lambda k: hat(False, k + 1), "open": lambda k: hat(True, k + 1), "shaker": lambda k: _synthperc("Shaker04", 0.15),
    "ride": lambda k: hit("susCymb1-hitstick_mp", 0.6), "rim": lambda k: hit("Claves1_Hit_v2", 0.12, 0.8), "clave": lambda k: hit("Claves1_Hit_v3", 0.2),
    "conga": lambda k: hit("Conga-HitN_v2", 0.4), "quinto": lambda k: hit("Quinto-HitN_v2", 0.3), "tumba": lambda k: hit("Tumba-HitN_v2", 0.45), "bell": lambda k: hit("Cowbell1_Hit_v2", 0.2),
    "tamb": lambda k: hit("Tamb1-Hit_v1", 0.25), "guiro": lambda k: hit("Guiro-Hit", 0.25), "logs": lambda k: hit("LogDrumHi_MedM_v2" if k % 2 else "LogDrumLo_MedM_v2", 0.3),
    "tri": lambda k: hit("Triangle6-HitM_v1", 0.5), "sleigh": lambda k: hit("Sleighbells_Hit", 0.25), "tom": lambda k: tom((45, 50, 55)[k]), "clank": lambda k: hit("BrakeDrum1_Hammer_v2", 0.2, 1.3),
    "tap": lambda k: hit("Snare2-taps", 0.15),
}


def _fit(x, sec):
    n = int(sec * SR)
    y = np.zeros((n, 2))
    y[: min(n, len(x))] = x[:n]
    return y


@lru_cache(maxsize=None)
def voice(name, k):
    return VOICES[name](k)


# groove -> what always plays, and what joins in: voice, sixteen steps (twelve in three-time and swing), level, place
GROOVES = {
    "disco": ("kick X...X...X...X..., clap ....x.......x..., open ..x...x...x...x. .5 .2, hat x.ox..oxx.ox..ox .4 -.2", "tamb ....x.......x... .6 -.4, conga ..x..xx...x..x.x .6 .5, shaker oxoxoxoxoxoxoxox .4 .3"),
    "house": ("kick X...X...X...X..., rim ...x..x....x..x. .5 .3, open ..x...x...x...x. .45", "clap ....X.......X..x .8, shaker xoxxxoxxxoxxxoxx .4 -.3, tumba ..x....x..x....x .5 .5"),
    "techno": ("kick X...X...X...X..., hat ..x...x...x...x. .6, rim ...x.....x..x... .4 .4", "tight ....x.......x..o .7, hat xoooxoooxoooxooo .4 -.3, tom ..........x..x.x .6 -.3"),
    "break": ("kick X.....x...X....., snare ....X..o.o..X..o .9, hat x.x.x.x.x.x.x.x. .5 .2", "shaker oxoxoxoxoxoxoxox .4 -.3, tamb ....x.......x... .5, tom ..............xx .6 .4"),
    "dnb": ("kick X.........X....., snare ....X..o.o..X..o .9, hat x.xxx.xxx.xxx.xx .4 .2", "open ..x...x...x...x. .4 -.2, conga .x....x..x....x. .5 .5, tight .......x.......x .4 -.4"),
    "hiphop": ("kick X......x.x......, snare ....X.......X... .8, hat x.x.x.xxx.x.x.x. .4 .2", "rim ..x....x...x..x. .4 -.4, shaker oxoxoxoxoxoxoxox .35 .4, open ..............x. .4"),
    "twostep": ("kick X.........x....., snare ....X.......X..o .7, hat ..x..xx...x..xx. .5 .2", "rim ...x..x..x....x. .5 -.4, shaker xoxoxoxoxoxoxoxo .4 .3, clap ....x.......x... .5"),
    "ska": ("thud X...x...X...x..., soft ....x.......x... .9, hat ..x...x...x...x. .7 .2", "snare ....x.......x.xx .7, tamb ..x...x...x...x. .5 -.4, bell x...x...x...x... .3 .4"),
    "surf": ("thud X...x.x.X...x..., snare ..x.X.x...x.X.x. .6, ride x...x...x...x... .5 .3", "tom x.x.........x.xx .6 -.3, tamb ....x.......x... .6 -.3"),
    "chacha": ("thud X.....x.X.....x., bell x...x...x...x... .4 .3, conga ..x...xx..x...xx .7 -.3", "guiro X.xxX.xxX.xxX.xx .5 .5, quinto .x..x....x..x..x .6 .4, clap ....x.......x... .4"),
    "samba": ("boom o...X.o.o...X.o. .8, shaker xoxxxoxxxoxxxoxx .5 .3, rim x..x..x...x..x.. .6 -.3", "tamb ..x...x...x...x. .5 .4, quinto .xx..x.x.xx..x.x .6 .5, tri x.x.x.x.x.x.x.x. .25 -.5"),
    "afro": ("thud X..x..x.X..x..x., conga x..xx.x.x..xx.x. .8 -.3, shaker x.xxx.xxx.xxx.xx .5 .3", "bell x.x.xx.x.x.xx.x. .35 .4, quinto ...x..xx...x..xx .7 .5, tumba x.......x....x.. .7 -.5"),
    "reggaeton": ("kick X...X...X...X... .9, soft ...x..x....x..x. .9, hat x.x.x.x.x.x.x.x. .35", "tumba x.x..x.xx.x..x.x .6 -.4, tamb ...x..x....x..x. .5 .4, clave x..x..x...x.x... .4 .5"),
    "gallop": ("tumba X.xxX.xxX.xxX.xx .8 -.2, boom X.......X....... .8, tamb ....x.......x... .6 .3", "quinto ..xx..xx..xxx.xx .7 .4, clap ....x.......x... .6, shaker xoxoxoxoxoxoxoxo .4 -.4"),
    "march": ("boom X.......X......., tap x.xxx.x.x.xxx.xx .8 .2, snare ....x.......x... .6", "snare x..xx.x.x..xx.xx .5, tamb ....x.......x... .5 -.3, tom x.......x.....xx .6"),
    "tiptoe": ("logs x...x...x...x.x. .8 -.2, tri ....x.......x... .3 .4", "shaker ..x...x...x...x. .5 .3, rim x..x..x...x.x... .5 -.4, tap ....x.......x.xx .5"),
    "toy": ("thud X.......X....... .8, logs ....x..x....x... .8 .3, tri ..x...x...x...x. .25 -.3", "clap ....x.......x... .5, sleigh x.x.x.x.x.x.x.x. .35 .3, tamb ......x.......x. .5 -.4"),
    "soft": ("thud X.....x......... .7, rim ....x.......x... .5 .3, shaker o.x.o.x.o.x.o.x. .4 -.2", "conga ..x..x....x..x.x .5 .4, tri x.......x....... .3 -.4, soft ....x.......x..o .5"),
    "deep": ("boom X.......x......., logs ......x.......x. .4 .4", "tumba x..x..x.x..x..x. .7 -.3, tom ............x.xx .5 .3, tap x.x.x.x.x.x.x.x. .3"),
    "factory": ("thud X...x...X...x..., clank ....x.......x.x. .4 .4, hat ..x...x...x...x. .4 -.2", "logs x..x..x.x..x..x. .6 -.4, clap ....x.......x... .6, shaker xoxoxoxoxoxoxoxo .35 .3"),
    # twelve steps
    "swing": ("ride x..x.xx..x.x .5 .3, thud X.....x..... .7, hat ...x.....x.. .5 -.2", "soft ....x.x...x. .6, tamb ...x.....x.. .5 -.4, clap ...x.....x.. .5"),
    "shuffle": ("thud X..x..X..x.., snare ...X.....X.. .7, hat x.xx.xx.xx.x .5 .2", "tamb ...x.....x.. .6 -.4, conga ..x..xx...xx .6 .5, bell x..x..x..x.. .25 .4"),
    "waltz": ("thud X..........., soft ....x...x... .6, tri ....x...x... .25 .4", "tamb x.x.x.x.x.x. .35 -.3, clap ....x...x... .4, logs x...x.x.x... .5 .3"),
    "sixeight": ("thud X..x..X..x.. .7, shaker x.ox.ox.ox.o .5 .3, rim ...x.....x.. .5 -.2", "conga x.xx..x.xx.x .6 .4, tamb ......x..... .6 -.3, tri x.....x..... .3"),
}


def drum(m: Mix, groove: str, bar: int, last: bool, rest: bool) -> None:
    for part, text in zip(("drums", "perc"), GROOVES[groove], strict=True):
        for item in text.split(","):
            name, pat, *more = item.split()
            g, p = float(more[0]) if more else 1.0, float(more[1]) if len(more) > 1 else 0.0
            if len(pat) != m.steps:
                raise ValueError(f"{groove} {name}: {len(pat)} steps")
            for i, c in enumerate(pat):
                if c == "." or (rest and name in ("kick", "thud", "boom", "snare", "clap") and i):
                    continue
                if last and name in ("hat", "shaker", "ride") and i >= m.steps * 3 // 4:
                    continue
                if name in ("kick", "thud") and part == "drums" and c == "X":
                    m.kicks.append(m.when(bar, i))
                m.put(part, m.when(bar, i), voice(name, (bar * 5 + i) % 3), g * {"X": 1.0, "x": 0.7, "o": 0.38}[c] * float(m.rng.uniform(0.9, 1.06)), p, 0.003)
    if last:
        for k in range(4):
            m.put("drums", m.when(bar, m.steps - 4 + k), voice("snare" if groove in ("break", "dnb", "surf", "march", "shuffle", "ska") else "tom" if groove in ("disco", "house", "techno") else "logs", k % 3), 0.35 + 0.12 * k, 0.3 - 0.2 * k)


# ---------------------------------------------------------------------------- the arranger
def eight(text: str) -> list[str]:
    head, _, tail = text.partition(" / ")
    a = [x.strip() for x in head.split("|")]
    if len(a) == 8:
        return a
    t = [x.strip() for x in tail.split("|")] if tail.strip() else []
    if len(a) != 4:
        raise ValueError(text)
    return a + a[: 4 - len(t)] + t


def notes(bars: list[str], steps: int, start: int) -> list[tuple]:
    out, prev = [], start
    for b, line in enumerate(bars):
        i = 0
        for tok in line.split():
            name, shift, k = re.fullmatch(r"([a-g][#b]?|r)([',]*)(\d+)", tok).groups()
            if name != "r":
                pc = ({"c": 0, "d": 2, "e": 4, "f": 5, "g": 7, "a": 9, "b": 11}[name[0]] + name[1:].count("#") - name[1:].count("b")) % 12
                near = [n for n in range(pc, 128, 12) if not shift or (n > prev) == (shift == "'")]
                prev = min(near, key=lambda n: abs(n - prev) + 2 * max(0, abs(n - start - 3) - 9))
                out.append((b, i, int(k), prev))
            i += int(k)
        if i != steps:
            raise ValueError(f"bar {b} is {i} steps, not {steps}: {line}")
    return out


def held(pat: str):
    """The hits of a pattern and how long each lasts."""
    at = [i for i, c in enumerate(pat) if c not in "-."]
    for a, b in zip(at, [*at[1:], len(pat)], strict=True):
        dot = pat.find(".", a, b)
        yield a, pat[a], (dot if dot > 0 else b) - a


def perform(t: dict) -> tuple[Mix, dict]:
    form, steps = t["form"], t["steps"]
    m = Mix(t["bpm"], len(form) * 8, steps=steps, swing=t["swing"], seed=len(t["name"]) * 31 + t["bpm"].__hash__() % 97)
    g = {"lead": 0, "second": -1, "bass": -7, "comp": -8, "drums": -5, "perc": -10, "arp": -8, "pad": -11, "double": -7, **t["mix"]}
    wet = t["wet"]
    m.part("bass", "base", g["bass"], duck=t["duck"])
    m.part("comp", "base", g["comp"], reverb=wet - 6, duck=t["duck"] * 0.6, low=170, pan=-0.2)
    m.part("lead", "base", g["lead"], reverb=wet, echo=t["echo"], low=180)
    m.part("second", "base", g["second"], reverb=wet, echo=t["echo"], low=180, pan=0.12)
    m.part("drums", "base", g["drums"], reverb=-26)
    m.part("perc", "lift", g["perc"], reverb=-20)
    m.part("arp", "lift", g["arp"], reverb=wet, echo=t["echo"], low=250, duck=t["duck"], pan=0.25)
    m.part("pad", "lift", g["pad"], reverb=wet, low=220, duck=t["duck"])
    m.part("double", "lift", g["double"], reverb=wet, pan=-0.3, low=300)
    prev = None
    seen: dict = {}
    for s, sec in enumerate(form):
        take = seen[sec] = seen.get(sec, -1) + 1
        chords, tune = eight(t["chords" + sec]), eight(t["tune" + sec])
        for i in range(8):
            bar = s * 8 + i
            here = chords[i].split()                                  # one chord, or two sharing the bar
            for h, sym in enumerate(here):
                a, z = steps * h // len(here), steps * (h + 1) // len(here)
                prev = v = voicing(sym, t["mid"], prev)
                _, ivs, bass_pc = parse_chord(sym)
                r = t["low"] + (bass_pc - t["low"]) % 12
                third = next((x for x in ivs if x in (3, 4)), 5)
                fifth = next((x for x in ivs if x in (6, 7, 8)), 7)
                who, pat = t["bass"]
                for at, c, k in held(pat):
                    if a <= at < z:
                        m.put("bass", m.when(bar, at), instrument(who)(r + {"R": 0, "O": 12, "5": fifth, "3": third, "6": 9, "4": 5, "L": -1, "7": 10}[c], k * m.step * 0.95, 0.9 if at == 0 else 0.72), 1, 0, 0.003)
                who, pat = t["comp"]
                for at, c, k in held(pat):
                    if a <= at < z:
                        for j, n in enumerate(v):
                            m.put("comp", m.when(bar, at) + 0.005 * j, instrument(who)(n, k * m.step * 0.9, 0.75 if c == "X" else 0.55), 1, 0, 0.003)
                who, pat = t["arp"]
                for at, c, k in held(pat):
                    if a <= at < z:
                        m.put("arp", m.when(bar, at), instrument(who)(v[int(c) % len(v)] + 12 * (int(c) // len(v)) + t["up"], k * m.step, 0.8 if at % 4 == 0 else 0.6))
                m.put("pad", m.when(bar, a), PADS[t["pad"]](v, (z - a) * m.step, bar))
            drum(m, t["groove"], bar, i == 7, sec == "B" and i < 2 and t["breath"])
        lead, second = (t["lead"], "lead") if sec == "A" else (t["second"], "second")
        for b, i, k, n in notes(tune, steps, t["at"]):
            when, dur, vel = m.when(s * 8 + b, i), k * m.step * 0.93, 0.85 if i % 4 == 0 else 0.72
            m.put(second, when, instrument(lead)(n, dur, vel), 1, 0, 0.004)
            if take or sec == "B":
                m.put("double", when, instrument(t["double"])(n + t["oct"], dur, vel * 0.8), 1, 0, 0.004)
    return m, m.finish(room(*t["room"]), t["delay"], -17.5, tilt=t["tilt"])


def theme(name, bpm, groove, chordsA, tuneA, chordsB, tuneB, lead, second, bass, comp, arp, double="glock", pad="pad", **kw):
    """Twelve-step grooves count a waltz's or a swing's bar; ``bpm`` is always the speed of the foot."""
    steps = len(GROOVES[groove][0].split()[1].rstrip(","))
    if groove in ("swing", "shuffle"):
        bpm *= 0.75                                                   # three steps to the beat, not four
    elif groove == "sixeight":
        bpm *= 1.0
    THEMES[name] = {**dict(name=name, bpm=bpm, groove=groove, chordsA=chordsA, tuneA=tuneA, chordsB=chordsB, tuneB=tuneB, lead=lead, second=second, bass=bass, comp=comp,
                           arp=arp, double=double, pad=pad, steps=steps, form="AABA", swing=0.0, at=72, mid=60, low=33, up=12, oct=12, mix={}, wet=-14, echo=-99, delay=3,
                           duck=0.3, room=(1.4, 6500, 5), tilt=2.2, breath=True), **kw}


# ---------------------------------------------------------------------------- shooting, dodging, smashing
theme("astro_drift", 132, "surf", "Em|Em|C|B7 / Em|Am|C D|Em", "e3 g3 b2 a2 g2 f#2 e2 | b'3 a3 g2 e4 r4 | c'3 b3 g2 e2 f#2 g2 e2 | f#6 a2 b4 d#4 / e4 r2 b2 e4 r2 g2 | a3 g3 e2 c4 e4 | g3 e3 g2 f#3 a3 d2 | e6 b2 e4 r4",
      "C|D|Em|Em / C|D|Am|B7", "e6 g2 c4 e4 | d6 c2 a4 f#4 | g6 a2 b4 e4 | b8 r8 / g6 e2 c4 g4 | f#6 a2 d4 a4 | c6 b2 a4 e4 | f#4 a4 b4 d#4",
      "twang", "theremin", ("bass", "R.R.O.R.R.R.O.5."), ("organ", "....x-......x-.."), ("pluck", "0.1.2.3.4.3.2.1."), "chip", "choir", echo=-15)
theme("brickstorm", 138, "break", "Em7|Em7|G|A / Em7|Em7|C|D", "e2 r1 e1 g2 e2 b'2 a2 g2 e2 | d2 e2 r2 g2 e4 r4 | g2 r1 g1 b2 g2 d'2 b2 a2 g2 | a4 c#4 e4 r4 / e,2 r1 e1 g2 e2 b'2 a2 g2 e2 | d2 e2 r2 b'2 e4 r4 | c4 g2 e2 g4 c4 | d4 a2 f#2 a4 d4",
      "C|D|Em|G / C|D|B7|B7", "e4 r2 e2 g4 e4 | f#4 r2 f#2 a4 d4 | b4 r2 b2 e4 b4 | d4 b4 g8 / e4 r2 e2 g4 c4 | d4 r2 a2 f#4 a4 | b3 d#3 f#2 a3 f#3 d#2 | b4 r4 b4 r4",
      "brass", "lead", ("acid", "R.RR..R.O.R.5.7."), ("organ", "X--.....x-......"), ("acid", "0.2.1.3.2.4.3.1."), "chip", form="AABA", mix=dict(arp=-12))
theme("neon_arena", 172, "dnb", "Cm7|Cm7|Abmaj7|Bb / Cm7|Eb|Abmaj7|G7", "g8 eb4 f4 | g4 c4 bb8 | c8 g4 eb4 | f12 d4 / g8 eb4 f4 | g4 bb4 eb8 | c8 eb4 c4 | b8 d4 g4",
      "Ab|Bb|Cm|Eb / Ab|Bb|G7|G7", "eb6 d2 c8 | d6 f2 bb8 | g'6 f2 eb4 c4 | bb12 g4 / ab6 g2 eb8 | f6 d2 bb'8 | b4 g4 d4 g4 | f4 d4 b8",
      "lead", "pluck", ("sub", "R--...R.....O-R."), ("epiano", "x-....x-...x-..."), ("pluck", "0..2..1..3..2.4."), "chip", form="ABAB", wet=-12, echo=-14, duck=0.5)
theme("grid_defense", 124, "techno", "Dm|Dm|Bb|C / Dm|F|Gm|A7", "d2 d2 r2 f2 d2 r2 a'2 g2 | f2 e2 d2 r2 d4 r4 | bb2 bb2 r2 d2 bb2 r2 f'2 d2 | e4 g4 c4 r4 / d2 d2 r2 f2 d2 r2 a'2 g2 | f2 a2 c2 r2 a4 r4 | bb2 a2 g2 r2 d4 g4 | a4 c#4 e4 r4",
      "Gm|Dm|Bb|A7 / Gm|Dm|A7|A7", "g6 a2 bb4 d4 | a6 g2 f4 d4 | f6 g2 bb4 d4 | c#8 a8 / bb6 a2 g4 d4 | f6 e2 d4 a4 | c#4 e4 g4 e4 | a8 r8",
      "acid", "lead", ("acid", "R..R..O.R..R7.O."), ("pluck", "..x...x...x..x.."), ("chip", "0.3.1.4.2.5.3.1."), "pluck", echo=-13, duck=0.5)
theme("hex_pulse", 140, "techno", "Fm|Fm|Db|Eb / Fm|Ab|Db|C7", "f1 r1 f1 r1 ab2 c2 r2 f2 eb2 c2 | ab2 c2 r2 f,2 ab4 r4 | db1 r1 db1 r1 f2 ab2 r2 db2 c2 ab2 | bb4 g4 eb4 r4 / f1 r1 f1 r1 ab2 c2 r2 f2 eb2 c2 | eb2 c2 r2 ab2 c4 r4 | db2 c2 ab2 f2 ab4 db4 | c4 e4 g4 r4",
      "Db|Eb|Fm|Ab / Db|Eb|C7|C7", "f4 ab4 db8 | g,4 bb4 eb8 | c4 ab4 f8 | eb4 ab4 c8 / f4 db4 ab8 | g4 eb4 bb8 | c2 e2 g2 bb2 g2 e2 c2 e2 | c8 r8",
      "chip", "lead", ("bass", "R.O.R.O.R.O.R.O."), ("chip", "x..x..x...x..x.."), ("chip", "0123421001234543"), "pluck", mix=dict(arp=-13), form="ABAB", echo=-14, duck=0.55)
theme("sky_ace", 126, "march", "Bb|F/A|Gm|Eb / Bb|Eb|F|Bb", "f4 bb6 c2 d4 | c6 bb2 a4 f4 | g4 bb6 d2 g4 | eb12 r4 / f,4 bb6 c2 d4 | eb6 d2 bb4 g4 | a4 c4 f4 eb4 | d4 bb8 r4",
      "Eb|F|Dm|Gm / Eb|Cm|F|F7", "g6 f2 eb4 bb'4 | a6 g2 f4 c4 | f6 e2 d4 a4 | d4 bb4 g8 / g'6 f2 eb4 bb4 | c6 d2 eb4 g4 | f4 a4 c4 a4 | f8 r8",
      "horn", "violins", ("cello_spic", "R.R.R.5.R.R.R.5."), ("brass", "x...x.x.x...x.x."), ("violins_spic", "0.121.2.0.121.3."), "glock", "strings", at=65, low=36, up=0, wet=-12)
theme("rush_hour", 124, "break", "F7|F7|Bb7|F7 / F7|F7|Gm7|C7", "c2 r1 c1 eb2 c2 f2 r2 a2 r2 | c2 a2 f2 r2 eb'2 c4 r2 | d2 r1 d1 f2 d2 bb2 r2 ab2 r2 | a2 c2 a2 f2 c4 r4 / c'2 r1 c1 eb2 c2 f2 r2 a2 r2 | c2 a2 f2 r2 a2 f4 r2 | g2 bb2 d2 r2 f2 d2 bb2 g2 | e4 g4 c4 r4",
      "Bb7|Bb7|F7|F7 / Bb7|G7|C7|C7", "d3 d1 f4 r2 ab2 f2 d2 | bb'4 r4 bb,4 r4 | c3 c1 eb4 r2 f2 eb2 c2 | a4 r4 a4 r4 / d3 d1 f4 r2 ab2 f2 d2 | b4 d4 g4 b4 | c2 bb2 g2 e2 c4 e4 | g4 r4 c4 r4",
      "horn", "clav", ("bass", "R..R..O.R.3.5.6."), ("clav", "..x.x..x..x.x..x"), ("brass", "3..........3.4.."), "brass", at=65, up=0, form="AABA", mix=dict(second=-2))
theme("spectre_hunter", 126, "break", "Dm|Dm|Gm|A7 / Dm|Bb|Gm A7|Dm", "d3 e3 f2 a2 r2 f2 d2 | g#2 a4 r2 f4 r4 | g3 a3 bb2 d2 r2 bb2 g2 | a4 c#4 e4 r4 / d,3 e3 f2 a2 r2 f2 d2 | f2 d4 r2 bb4 r4 | g3 bb3 d2 c#3 a3 e2 | d4 r4 d4 r4",
      "Bb|F|Gm|Dm / Bb|F|E7|A7", "d8 bb4 f'4 | c8 a4 f4 | bb8 d4 g4 | f8 d8 / f8 d4 bb4 | a8 c4 f4 | g#4 b4 d4 e4 | c#8 a8",
      "organ", "theremin", ("bass", "R..RR.O.R..R5.7."), ("clav", "..x...xx..x...x."), ("harp", "0.1.2.3.2.1.3.4."), "xylo", "choir", at=62, form="AABA", wet=-11)
# ---------------------------------------------------------------------------- running and jumping
theme("jungle_leap", 122, "afro", "C|F|G|C / C|Am|F G|C", "e2 r1 g1 r2 g2 a2 g2 e2 c2 | f2 r1 a1 r2 a2 c2 a2 f4 | g2 r1 b1 r2 b2 d2 b2 g2 b2 | c4 g2 e2 c4 r4 / e2 r1 g1 r2 g2 a2 g2 e2 c2 | e2 r1 a1 r2 c2 b2 a2 e4 | f2 a2 c2 a2 g2 b2 d2 b2 | c4 e4 c4 r4",
      "F|C|G|Am / F|C|D7|G7", "a4 r2 f2 c'4 a4 | g4 r2 e2 c4 e4 | d4 r2 b2 g'4 d4 | c4 a4 e8 / a4 r2 c2 f4 a4 | g4 r2 e2 g4 c4 | f#2 a2 c2 a2 f#2 d2 f#2 a2 | b4 g4 d4 g4",
      "marimba", "flute", ("upright", "R..5..O.R..5..3."), ("guitar", "..xx..xx..xx..xx"), ("kalimba", "0.2.1.3.2.4.3.1."), "xylo", echo=-20, low=36)
theme("tile_rush", 136, "samba", "E|A|B7|E / E|C#m|F#m B7|E", "b2 b2 g#2 b2 e4 b4 | c#2 c#2 a2 c#2 e4 c#4 | d#2 d#2 b2 d#2 f#4 a4 | g#4 e4 b4 r4 / b2 b2 g#2 b2 e4 b4 | c#2 e2 g#2 e2 c#4 g#4 | a2 f#2 c#2 f#2 d#2 f#2 a2 f#2 | e4 g#4 e4 r4",
      "A|E|B|C#m / A|E|F#7|B7", "c#3 e3 a4 r2 e4 | b3 g#3 e4 r2 g#4 | f#3 b3 d#4 r2 b4 | g#'4 e4 c#8 / c#3 e3 a4 r2 c#4 | b3 g#3 e4 r2 b'4 | a#2 c#2 e2 c#2 a#2 f#2 a#2 c#2 | b4 d#4 f#4 r4",
      "kalimba", "whistle", ("upright", "R...5...R...5.O."), ("guitar", "x..x..x...x..x.."), ("marimba", "0.1.2.3.4.3.2.1."), "glock", low=35)
theme("rebound", 144, "ska", "A|D|E|A / A|F#m|Bm E|A", "a2 c#2 e2 r2 e2 f#2 e2 c#2 | d2 f#2 a2 r2 a4 f#4 | g#2 e2 b'2 r2 b2 g#2 e2 g#2 | a4 e4 c#4 r4 / a,2 c#2 e2 r2 e2 f#2 e2 c#2 | f#2 a2 c#2 r2 a4 f#4 | d'4 b2 f#2 g#4 e4 | a4 r2 e2 a4 r4",
      "D|A|E|F#m / D|A|B7|E7", "f#6 g2 a4 d4 | c#6 b2 a4 e4 | g#6 a2 b4 e4 | c#8 a8 / f#6 a2 d4 f#4 | e6 c#2 a4 e4 | d#4 f#4 a4 b4 | g#4 b4 e4 r4",
      "horn", "organ", ("upright", "R...3...5...6..."), ("organ", "..x...x...x...x."), ("clav", "..0...1...2...1."), "xylo", at=65)
theme("dune_runner", 140, "gallop", "E|F|E|Dm / E|F|Dm|E", "e4 f2 g#2 a2 g#2 f2 e2 | f4 a4 c4 a4 | b3 a3 g#2 f4 e4 | d4 f4 a4 r4 / e4 f2 g#2 a2 g#2 f2 e2 | f4 a4 c4 f4 | a3 g3 f2 d4 f4 | e8 r8",
      "Am|G|F|E / Am|G|F|E", "a4 e'4 e2 d2 c2 b2 | d4 b4 g4 r4 | c4 a4 a2 g2 f2 a2 | g#4 b4 e4 r4 / a,4 e'4 e2 f2 e2 d2 | d4 g4 b4 g4 | a2 g2 f2 e2 f4 c4 | b4 g#4 e4 r4",
      "guitar", "flute", ("upright", "R.RR5.RRR.RRO.RR"), ("guitar", "x...x.x.x...x.x."), ("guitar", "0123210121012321"), "violins_pizz", "strings", at=64, mix=dict(arp=-11), wet=-15, low=36)
theme("flutter", 112, "sixeight", "F|C/E|Dm|Bb / F|Bb|Gm C|F", "c2 f2 a2 g2 f2 c2 | e4 g2 c6 | d2 f2 a2 g2 f2 a2 | bb4 a2 f6 / c2 f2 a2 g2 a2 c2 | d4 c2 bb6 | g2 bb2 d2 c2 g2 e2 | f6 r6",
      "Bb|C|Am|Dm / Bb|C|F|C7", "d4 bb2 f'4 d2 | c4 g2 e4 g2 | a4 c2 e4 c2 | a6 f6 / bb4 d2 f4 bb2 | g4 e2 c4 e2 | f4 a2 c4 a2 | g6 e6",
      "flute", "whistle", ("cello_pizz", "R.....5....."), ("harp", "x-x-x-x-x-x-"), ("glock", "0...1...2..."), "harp", "strings", low=36, up=0, wet=-11, duck=0.1, mix=dict(arp=-13))
theme("serpent", 98, "reggaeton", "Em|F|Em|Dm / Em|F|G F|Em", "e2 f1 e1 r2 g2 f2 e2 d2 e2 | c2 f4 r2 a4 r4 | b2 a1 g1 r2 b2 a2 g2 f2 g2 | f4 d4 a4 r4 / e2 f1 e1 r2 g2 f2 e2 d2 e2 | f2 a4 r2 c4 r4 | b2 d2 b2 g2 a2 f2 c2 f2 | e4 r4 e4 r4",
      "Am|G|F|Em / Am|G|F|E", "c3 b1 a4 e4 a4 | d3 c1 b4 g4 b4 | c3 b1 a4 f4 c4 | b'8 g8 / c3 b1 a4 e4 a4 | b3 d1 g4 d4 b4 | a3 g1 f4 a4 c4 | b4 g#4 e8",
      "accordion", "flute_stac", ("sub", "R--.R.-.R--.5.R."), ("guitar", "...x..x....x..x."), ("kalimba", "0..1..2...3..1.."), "xylo", low=28)
theme("wall_weaver", 150, "dnb", "C#m|A|E|B / C#m|A|F#m|G#7", "g#3 g#3 e2 c#4 e4 | a3 a3 e2 c#4 e4 | g#3 g#3 b2 e4 b4 | f#8 d#4 r4 / g#3 g#3 e2 c#4 e4 | a3 c#3 e2 a4 e4 | f#3 a3 c#2 a4 f#4 | g#4 c4 d#4 r4",
      "A|B|C#m|E / A|B|G#7|G#7", "e6 c#2 a8 | f#6 d#2 b8 | g#'6 e2 c#8 | b4 g#4 e8 / c#6 e2 a8 | b6 a2 f#8 | g#4 c4 d#4 f#4 | g#8 r8",
      "chip", "epiano", ("sub", "R.....R...O..R.."), ("epiano", "x-....x-..x-...."), ("chip", "0.2.4.1.3.5.2.4."), "pluck", mix=dict(arp=-13), form="ABBA", echo=-14, at=68)
theme("orbit_dash", 118, "disco", "Bbmaj7|Gm7|Cm7|F7 / Bbmaj7|Gm7|Ebmaj7|F7", "d2 r1 d1 f2 r2 a2 f2 d2 r2 | bb2 r1 d1 f2 r2 d4 bb4 | c2 r1 eb1 g2 r2 bb2 g2 eb2 r2 | a4 c4 eb4 r4 / d2 r1 d1 f2 r2 a2 f2 d2 r2 | g2 r1 f1 d2 r2 bb4 d4 | eb2 g2 bb2 r2 d2 bb2 g2 r2 | f4 a4 c4 r4",
      "Ebmaj7|F|Dm7|Gm7 / Ebmaj7|F|Cm7|F7", "g6 bb2 d8 | c6 a2 f8 | f6 a2 c4 a4 | bb4 g4 d8 / g6 bb2 d4 g4 | f6 c2 a8 | g4 bb4 eb4 g4 | f8 eb8",
      "epiano", "lead", ("bass", "R.O.R.O.R.O.3.5."), ("clav", "..x..x....x..x.x"), ("pluck", "0.2.3.2.4.2.3.1."), "glock", "strings")
theme("ring_drift", 86, "hiphop", "Dm9|G7|Cmaj7|Am7 / Dm9|G7|Cmaj7|A7", "f3 e3 d2 a4 r4 | b3 a3 g2 d4 r4 | e3 d3 c2 g4 b4 | a8 r8 / f'3 e3 d2 a4 c4 | b3 d3 f2 d4 b4 | c3 e3 g2 e4 b4 | c#4 e4 a4 r4",
      "Fmaj7|Em7|Dm7|Cmaj7 / Fmaj7|Em7|Dm7|G7", "a4 c4 e6 c2 | b4 g4 d6 e2 | f4 a4 c6 a2 | g8 e8 / a4 e4 c6 e2 | d4 b4 g6 b2 | a4 c4 f4 a4 | b8 g8",
      "epiano", "flute", ("sub", "R--..R....5-..R."), ("epiano", "x---..x-........"), ("kalimba", "0...2...1..3...."), "musicbox", swing=0.18, wet=-12, low=31)
theme("spin_cycle", 124, "shuffle", "Gm|Gm|Cm|D7 / Gm|Eb|Cm D7|Gm", "d2 d1 g2 bb1 d2 bb1 g3 | f2 d1 bb2 d1 g3 r3 | eb2 eb1 g2 c1 eb2 c1 g3 | f#3 a3 d3 r3 / d,2 d1 g2 bb1 d2 bb1 g3 | bb2 g1 eb2 g1 bb3 r3 | c2 eb1 g3 f#2 d1 a3 | g3 d3 g3 r3",
      "Eb|Bb|Cm|Gm / Eb|Bb|A7|D7", "g3 bb3 eb3 bb3 | f3 d3 bb'3 f3 | eb2 d1 c3 g3 c3 | bb6 d6 / g,3 bb3 eb3 g3 | f2 g1 f3 d3 bb3 | c#2 e1 g3 e3 a,3 | c3 a3 f#3 r3",
      "accordion", "clav", ("upright", "R..5..R..5.L"), ("piano", "...x.....x.."), ("violins_pizz", "0.12.32.13.2"), "xylo", at=74, form="ABAB")
theme("flip_lane", 130, "twostep", "Am7|Fmaj7|Dm7|Em7 / Am7|Fmaj7|Dm7|E7", "e2 r2 c2 e2 r2 g2 e4 | c2 r2 a2 c2 r2 e2 c4 | d2 r2 f2 a2 r2 c2 a4 | b4 g4 e4 r4 / e2 r2 c2 e2 r2 a2 g4 | e2 r2 c2 a2 r2 c2 f4 | f2 r2 d2 f2 r2 a2 d,4 | e4 g#4 b4 r4",
      "Fmaj7|G|Am|C / Fmaj7|G|E7|E7", "a6 g2 e4 c4 | b6 a2 g4 d4 | c6 b2 a4 e4 | g8 e8 / a6 c2 e4 c4 | d6 b2 g4 b4 | g#4 b4 d4 b4 | e8 r8",
      "pluck", "lead", ("sub", "R--...O..R....5."), ("organ", "...x..x...x..x.."), ("epiano", "0..2..3..1..4..2"), "glock", form="AABA", echo=-13)
theme("hyperdrive", 138, "house", "Bm|G|D|A / Bm|G|Em|F#7", "f#2 d2 b2 f#2 d2 b2 f#'2 d2 | g2 d2 b2 g'2 d2 b2 g'2 a2 | f#2 d2 a2 f#'2 d2 a2 f#'2 a2 | e8 c#8 / f#2 d2 b2 f#2 d2 b2 f#'2 d2 | g2 d2 b2 g'2 b2 a2 g2 d2 | e2 b2 g2 e'2 g2 f#2 e2 b2 | a#4 c#4 f#4 r4",
      "G|A|Bm|D / G|A|F#|F#7", "d8 b'8 | a8 c#8 | d12 c#4 | a8 f#8 / g8 b8 | a8 e8 | f#6 e2 c#4 a#4 | c#8 f#8",
      "pluck", "lead", ("bass", "..RR..RR..RR..RO"), ("pluck", "x.x..x.x..x.x..x"), ("pluck", "0213243502132435"), "lead", at=78, oct=0, wet=-10, echo=-11, duck=0.6, mix=dict(double=-9))
theme("skyline_stack", 104, "soft", "Dmaj7|Bm7|Gmaj7|A7 / Dmaj7|Bm7|Em7 A7|D", "f#3 a3 d2 c#4 a4 | b3 a3 f#2 d4 f#4 | g3 b3 d2 b4 f#'4 | e8 r4 a,4 / f#3 a3 d2 c#4 a4 | d3 c#3 a2 f#4 b4 | g3 b3 e2 c#3 a3 g2 | f#8 r8",
      "Gmaj7|A|F#m7|Bm7 / Gmaj7|A|G A|D", "b4 d4 f#6 d2 | c#4 e4 a6 e2 | c#4 a4 e'6 c#2 | d8 b8 / b4 d4 g6 f#2 | e4 c#4 a6 c#2 | d4 g4 e4 a4 | f#8 d8",
      "piano", "violins", ("upright", "R-----5.O---5.3."), ("epiano", "x-....x-..x-...."), ("harp", "0.1.2.3.4.3.2.1."), "glock", "strings", wet=-12)
# ---------------------------------------------------------------------------- bricks, balls and boards
theme("blockfall", 116, "house", "Gm7|Gm7|Cm7|D7 / Gm7|Bb|Ebmaj7|D7", "g2 bb2 r1 d2 r1 f2 d2 bb2 r2 | c2 bb2 r1 g2 r1 d'4 r4 | eb2 c2 r1 g2 r1 bb2 g2 eb2 r2 | f#2 a2 c2 a2 d4 r4 / g,2 bb2 r1 d2 r1 f2 d2 bb2 r2 | d2 f2 r1 bb2 r1 f4 r4 | g2 eb2 r1 bb2 r1 d2 bb2 g2 r2 | a4 f#4 d4 r4",
      "Ebmaj7|F|Gm7|Bb / Ebmaj7|F|D7|D7", "bb6 g2 eb'4 d4 | c6 a2 f4 a4 | bb6 d2 g4 f4 | d8 bb8 / g6 bb2 eb4 g4 | f6 eb2 c4 a4 | f#4 a4 c4 eb4 | d8 r8",
      "clav", "pluck", ("bass", "R..R.R..R..R.5.7"), ("organ", "..x...x...x..x.."), ("marimba", "0.2.1.3.2.4.1.3."), "xylo", form="ABAB", at=67)
theme("block_roll", 96, "soft", "D|G/D|Bm|A / D|G|Em A|D", "a2 d2 f#2 a2 r4 f#4 | b2 g2 d2 g2 r4 b4 | d2 b2 f#2 b2 r4 d4 | c#4 a4 e4 r4 / a2 d2 f#2 a2 r4 d4 | b2 g2 b2 d2 r4 b4 | g4 e2 b2 c#4 e4 | d8 r8",
      "G|D/F#|Em|Bm / G|D/F#|Em|A7", "b8 d4 g4 | f#8 a4 d4 | e8 b4 g4 | f#12 r4 / g8 b4 d4 | a8 d4 f#4 | g4 e4 b4 e4 | c#8 a8",
      "kalimba", "flute", ("upright", "R-----..5---..O."), ("harp", "x-------x-------"), ("musicbox", "0.1.2.1.3.2.1.2."), "glock", wet=-10, echo=-15)
theme("bubble_pop", 112, "samba", "C|Am|Dm|G7 / C|Am|F G|C", "g2 e2 r2 g2 c4 a2 g2 | e2 c2 r2 e2 a4 r4 | f2 d2 r2 f2 a4 g2 f2 | d2 b2 r2 d2 g4 r4 / g2 e2 r2 g2 c4 d2 e2 | c2 a2 r2 e2 a4 r4 | f2 a2 c2 a2 b2 g2 d2 b'2 | c4 r4 c4 r4",
      "F|G|Em|Am / F|G|C|G7", "a3 c3 f2 e4 c4 | b3 d3 g2 f4 d4 | e3 d3 b2 g4 b4 | c8 a8 / a3 c3 f2 a4 f4 | g3 f3 d2 b4 d4 | e4 g4 c4 g4 | f4 d4 b4 r4",
      "whistle", "marimba", ("upright", "R...5...R...5.3."), ("guitar", "x.xx.xx.x.xx.xx."), ("marimba", "0..1..2..3..2.1."), "xylo", low=36)
theme("paddle_duel", 140, "disco", "G|G|C|D / G|Em|C D|G", "g2 b2 d2 r2 g2 r2 d2 r2 | b2 d2 g2 r2 b,4 r4 | c2 e2 g2 r2 c2 r2 g2 r2 | f#2 a2 d2 a2 f#4 r4 / g,2 b2 d2 r2 g2 r2 d2 r2 | e2 g2 b2 r2 g2 r2 e2 r2 | c2 e2 g2 c2 d2 a2 f#2 a2 | g4 r4 g4 r4",
      "Em|C|G|D / Em|C|A7|D7", "e4 g2 b2 e4 b4 | c4 e2 g2 c,4 g'4 | b4 d2 g2 b,4 d4 | a8 f#8 / e4 g2 b2 e4 g4 | e4 c2 g2 e4 c'4 | c#2 e2 g2 e2 c#2 a2 c#2 e2 | d4 f#4 a4 r4",
      "chip", "chip", ("bass", "R.O.R.O.R.O.5.O."), ("pluck", "x.....x...x....."), ("chip", "0.1.2.1.3.1.2.1."), "xylo", at=67, mix=dict(arp=-14), echo=-18)
theme("four_up", 120, "chacha", "Am|Dm|E7|Am / Am|F|Dm E7|Am", "a2 r2 c2 e2 r2 e2 d2 c2 | d2 r2 f2 a2 r2 a2 f4 | g#2 r2 b2 d2 r2 d2 b2 g#2 | a4 e4 c4 r4 / a,2 r2 c2 e2 r2 a2 g2 e2 | f2 r2 a2 c2 r2 c2 a4 | d2 a2 f2 d2 e2 g#2 b2 d2 | c4 a4 a4 r4",
      "F|G|C|Am / F|G|E7|E7", "c'4 a2 f2 a4 c4 | b4 g2 d2 g4 b4 | c4 g2 e2 g4 c4 | e8 c8 / a4 f2 c2 f4 a4 | b4 d2 g2 d4 b4 | g#2 b2 e2 b2 g#2 e2 g#2 b2 | e4 r4 e4 r4",
      "piano", "flute", ("upright", "R..5..O...R.5.3."), ("piano", "x..x..x.x..x..x."), ("piano", "3.432.1.3.432.1."), "violins_pizz", at=69, low=33)
theme("noughts", 112, "swing", "C|A7|Dm7|G7 / C|A7|D7 G7|C", "e2 g1 c2 g1 e3 r3 | c#2 e1 g2 e1 a3 r3 | f2 a1 d2 a1 f3 r2 e1 | d2 f1 b2 a1 g3 r3 / e2 g1 c2 g1 e3 g3 | a2 g1 e2 c#1 a3 r3 | f#2 a1 c2 a1 b2 g1 d2 b1 | c3 g3 c3 r3",
      "F|Fm|C|A7 / F|Fm|D7|G7", "a3 c3 f3 c3 | ab3 c3 f6 | e3 g3 c3 g3 | c#6 e6 / a3 c3 f3 a3 | ab3 f3 c6 | f#2 a1 c3 a3 f#3 | g3 b3 d3 r3",
      "piano", "musicbox", ("upright", "R..3..5..6.."), ("guitar", "x..x..x..x.."), ("glock", "...0.....1.."), "violins_pizz", low=36, mix=dict(arp=-14))
theme("dots_boxes", 126, "waltz", "G|Em|C|D7 / G|Em|Am D7|G", "d4 b4 g'4 | e4 b2 g2 e'4 | c4 e4 g4 | f#4 d8 / d4 b4 g'4 | b4 g2 e2 b4 | c4 e4 f#4 | g8 r4",
      "C|G|Am|Em / C|G|A7|D7", "e2 g2 c4 g4 | d2 g2 b4 g4 | c2 e2 a4 e4 | b8 g4 / e2 g2 c4 e4 | d2 b2 g4 d4 | c#2 e2 g4 e4 | f#4 a4 r4",
      "musicbox", "violins_pizz", ("cello_pizz", "R...5...5..."), ("piano", "....x...x..."), ("harp", "0.1.2.3.2.1."), "marimba", low=36)
theme("gem_cascade", 114, "house", "A|F#m7|D|E / A|F#m7|Bm7|E7", "e2 c#2 a'2 r2 e2 r2 c#2 e2 | f#2 c#2 a'2 r2 e4 c#4 | d2 f#2 a2 r2 d2 r2 a2 f#2 | g#4 b4 e4 r4 / e2 c#2 a'2 r2 e2 r2 c#2 a'2 | c#2 a2 f#2 r2 a4 c#4 | d2 b2 f#2 r2 b2 r2 d2 f#2 | e4 d4 b4 r4",
      "D|E|C#m7|F#m / D|E|A|E", "f#8 a4 d4 | g#,8 b4 e4 | e4 c#4 g#8 | a8 c#8 / f#8 d4 a4 | b8 g#4 e4 | c#4 e4 a4 c#4 | b8 r8",
      "glock", "harp", ("bass", "R...R..RO...5..."), ("pluck", "x..x..x...x..x.."), ("harp", "0123432101234321"), "musicbox", mix=dict(arp=-11), oct=0, wet=-11, echo=-14, at=79)
theme("crate_pusher", 108, "swing", "Bb|G7|Cm7|F7 / Bb|G7|C7 F7|Bb", "f3 r2 f1 g2 f1 d3 | b3 r2 d1 f2 d1 b3 | c3 r2 eb1 g2 eb1 c3 | a2 c1 eb3 f3 r3 / f3 r2 f1 g2 bb1 d3 | b3 r2 g1 f2 d1 b3 | e2 g1 bb3 a2 f1 eb3 | d3 bb3 bb3 r3",
      "Eb|Ebm6|Bb|G7 / Eb|Ebm6|C7|F7", "g3 bb3 eb3 bb3 | gb3 bb3 c6 | d2 bb1 f3 bb3 d3 | b6 g6 / g3 bb3 eb3 g3 | gb3 eb3 c6 | bb2 g1 e3 g3 c3 | a3 c3 f3 r3",
      "cello_pizz", "whistle", ("upright", "R..3..5..6.."), ("piano", "..x..x..x..x"), ("marimba", "0..1..2..1.."), "marimba", at=62, low=34, oct=12)
theme("twofold", 92, "hiphop", "Amaj7|F#m7|Dmaj7|E / Amaj7|F#m7|Bm7|E7", "c#2 e2 g#4 r2 e2 c#4 | a2 c#2 e4 r2 c#2 a4 | f#2 a2 c#4 r2 a2 f#4 | g#4 b4 e4 r4 / c#2 e2 g#4 r2 b2 a4 | e2 c#2 a4 r2 f#2 a4 | b2 d2 f#4 r2 d2 b4 | g#4 d'4 b4 r4",
      "Dmaj7|E|C#m7|F#m7 / Dmaj7|E|Dmaj7|E7", "a6 f#2 c#'8 | b6 g#2 e8 | g#6 b2 e8 | c#8 a8 / f#6 a2 d8 | e6 d2 b8 | a4 c#4 f#4 a4 | g#8 e8",
      "marimba", "epiano", ("sub", "R--...R...5-..O."), ("epiano", "x--...x-..x-...."), ("pluck", "0...1...2...3.1."), "musicbox", swing=0.14, wet=-12, low=33, at=73)
theme("minefield", 112, "tiptoe", "Dm|Gm6|A7|Dm / Dm|Bb|Em7b5 A7|Dm", "a4 r2 g#2 a2 f2 d4 | bb4 r2 a2 bb2 g2 e4 | c#4 r2 e2 g2 e2 c#4 | d4 a4 f4 r4 / a4 r2 g#2 a2 f2 d4 | f4 r2 e2 f2 d2 bb4 | g'4 e2 bb2 a2 c#2 e2 g2 | f4 d4 d4 r4",
      "Gm|Dm|A7|Dm / Gm|Dm|E7|A7", "d6 bb2 g4 bb4 | a6 f2 d4 f4 | e6 g2 c#4 e4 | d8 a8 / bb6 d2 g4 d4 | f6 d2 a4 d4 | g#4 b4 d4 b4 | c#4 a4 e4 r4",
      "violins_pizz", "accordion", ("cello_pizz", "R...r...5...R.L.".replace("r", "5")), ("piano", "....x.......x..."), ("xylo", "0.....1...2....."), "marimba", low=38, at=69)
theme("pair_up", 100, "toy", "F|Dm|Bb|C / F|Dm|Gm C|F", "a2 c2 a2 f2 g4 a4 | f2 a2 f2 d2 a4 r4 | bb2 d2 bb2 f2 g4 bb4 | g2 e2 c2 e2 g4 r4 / a2 c2 a2 f2 g4 a4 | f2 a2 d2 a2 f4 r4 | g2 bb2 d2 bb2 g2 e2 c2 e2 | f4 a4 f4 r4",
      "Bb|C|Am|Dm / Bb|C|F|C7", "d4 bb4 f4 bb4 | e4 c4 g4 c4 | c4 a4 e4 a4 | f'8 d8 / d4 bb4 f4 d'4 | c4 e4 g4 e4 | f4 c4 a4 c4 | bb4 g4 e4 r4",
      "musicbox", "kalimba", ("cello_pizz", "R...5...R...5..."), ("harp", "x...x...x...x..."), ("marimba", "0.1.2.1.0.1.2.1."), "glock", "strings", low=36, at=77, oct=0)
theme("patience", 88, "swing", "Ebmaj7|Cm7|Fm7|Bb7 / Ebmaj7|Cm7|Fm7 Bb7|Eb", "g3 bb3 d3 bb3 | g5 eb1 c6 | ab3 c3 eb3 c3 | d5 bb1 f6 / g3 bb3 eb3 d3 | c5 g1 eb6 | ab2 c1 eb3 d2 bb1 ab3 | g6 r6",
      "Abmaj7|Abm6|Gm7|C7 / Abmaj7|Abm6|F7|Bb7", "c3 eb3 g6 | f3 cb3 ab6 | bb3 d3 f6 | e6 bb6 / c3 eb3 g3 c3 | cb3 ab3 f6 | a3 c3 eb3 a3 | ab6 f6",
      "piano", "epiano", ("upright", "R..3..5..6.."), ("epiano", "..x-----x---"), ("harp", "0..1..2..3.."), "violins", "strings", low=27, wet=-13, duck=0.1, oct=0, mix=dict(double=-11))
theme("rps_duel", 104, "gallop", "Em|Em|C|D / Em|G|D|Em", "e2 r2 b'6 a2 g4 | f#2 g2 f#2 d2 e4 r4 | c'2 r2 g6 e2 c4 | d2 e2 f#2 a2 d4 r4 / e,2 r2 b'6 a2 g4 | d2 g2 b2 g2 d4 r4 | f#2 r2 a6 g2 f#4 | e8 r8",
      "C|G|D|Em / C|G|B7|B7", "e4 g4 c6 b2 | d4 b4 g6 b2 | a4 d4 f#6 a2 | g8 e8 / e4 g4 c6 e2 | d4 b4 g6 d'2 | d#4 f#4 a4 f#4 | b8 r8",
      "whistle", "horn", ("guitar", "R...5...R...O..."), ("guitar", "x..xx.x.x..xx.x."), ("twang", "0.1.2.1.3.1.2.1."), "violins", "choir", low=40, at=64, wet=-10, echo=-17, oct=0)
theme("tile_slide", 90, "soft", "Gmaj7|D/F#|Em7|Cmaj7 / Gmaj7|D/F#|Am7 D7|G", "b2 d2 g4 f#4 d4 | a2 d2 f#4 e4 d4 | g2 b2 e4 d4 b4 | c8 g8 / b2 d2 g4 a4 b4 | a2 f#2 d4 a4 f#4 | e2 c2 a4 f#2 a2 c4 | b8 r8",
      "Cmaj7|D|Bm7|Em7 / Cmaj7|D|Am7|D7", "e4 g4 b6 g2 | f#4 a4 d6 a2 | f#4 d4 a'6 f#2 | g8 e8 / e4 c4 g'6 e2 | d4 f#4 a6 d,2 | e4 g4 c4 e4 | d8 a8",
      "piano", "marimba", ("cello_pizz", "R-------5---R---"), ("marimba", "x.x.x.x.x.x.x.x."), ("harp", "0.2.1.3.2.4.3.1."), "glock", "strings", low=36, wet=-11, duck=0.1, mix=dict(comp=-11))
theme("word_rescue", 116, "march", "D|G|A7|D / D|Bm|E7 A7|D", "a2 a1 b1 a2 f#2 d'4 a4 | b2 b1 c#1 b2 g2 d4 r4 | e2 e1 f#1 g2 e2 c#4 e4 | f#4 a4 d4 r4 / a2 a1 b1 a2 f#2 d'4 f#4 | d2 b1 c#1 d2 b2 f#4 r4 | g#2 b2 d2 b2 c#2 e2 g2 e2 | d4 f#4 d4 r4",
      "G|D|A|Bm / G|D|E7|A7", "b6 d2 g4 d4 | a6 f#2 d'4 a4 | c#6 e2 a4 e4 | d8 b8 / b6 d2 g4 b4 | a6 f#2 d4 a'4 | g#4 e4 b'4 d4 | c#4 a4 e4 r4",
      "accordion", "xylo", ("cello_pizz", "R...5...R...5..."), ("accordion", "....x.......x..."), ("glock", "0...1...2...1..."), "xylo", "strings", low=38, mix=dict(comp=-12), at=69)
# ---------------------------------------------------------------------------- wandering
theme("depths", 84, "deep", "Cm|Abmaj7|Fm|G7 / Cm|Eb|Fm G7|Cm", "g6 f2 eb4 c4 | eb8 c4 g4 | ab6 c2 f4 ab4 | g8 d8 / g'6 f2 eb4 c4 | g'8 bb4 g4 | f4 ab4 g4 b4 | c12 r4",
      "Ab|Bb|Gm|Cm / Ab|Fm|G|G7", "c8 eb8 | d8 f8 | d6 c2 bb8 | c4 eb4 g8 / c,8 eb4 ab4 | c8 ab4 f4 | g8 b4 d4 | f4 d4 b8",
      "cello", "horn", ("cello_pizz", "R.....R.5.....R."), ("harp", "x...x...x...x..."), ("harp", "0.1.2.3.4.3.2.1."), "flute", "choir", at=55, low=36, up=0, wet=-9, duck=0.0, mix=dict(second=-2, comp=-9), room=(2.6, 4500, 7))
theme("grove_quest", 96, "tiptoe", "G|C/G|Em|D / G|C|Am D|G", "d2 g2 b4 a2 g2 d4 | e2 g2 c4 b2 g2 e4 | g2 b2 e4 d2 b2 g4 | a4 f#4 d4 r4 / d2 g2 b4 a2 g2 d'4 | e2 c2 g4 e2 g2 c4 | a4 c2 e2 f#4 d4 | g8 r8",
      "C|G/B|Am|Em / C|G/B|A7|D7", "g8 e4 c'4 | b8 g4 d4 | c8 e4 a4 | g8 b8 / c8 g4 e4 | d8 g4 b4 | c#4 e4 a4 g4 | f#8 d8",
      "flute", "violins", ("cello_pizz", "R...5...O...5..."), ("harp", "x-x-x-x-x-x-x-x-"), ("kalimba", "0..1..2..3..2.1."), "glock", "strings", low=36, wet=-10, duck=0.0)
theme("marble_tilt", 100, "tiptoe", "D|Bm|G|A7 / D|F#m|G A|D", "f#2 a2 d4 a2 f#2 a4 | b2 f#2 d4 f#2 b2 d4 | b2 g2 d4 g2 b2 d4 | c#4 e4 a,4 r4 / f#2 a2 d4 a2 d2 f#4 | c#2 a2 f#4 a2 c#2 f#4 | d2 b2 g4 e'2 c#2 a4 | d8 r8",
      "G|D|Em|A / G|D|E7|A7", "d4 b2 d2 g8 | f#4 d2 f#2 a8 | g4 e2 g2 b8 | a4 e4 c#8 / b4 d2 g2 b8 | a4 f#2 d2 a8 | g#4 b4 e4 d4 | c#8 r8",
      "harp", "flute_stac", ("cello_pizz", "R...O...5...R.5."), ("violins_pizz", "..x...x...x...x."), ("glock", "0...1...2.1....."), "marimba", "strings", low=38, wet=-11, duck=0.0)
