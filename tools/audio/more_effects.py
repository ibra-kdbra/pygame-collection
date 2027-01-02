"""The rest of the recorded effects: the other shared sounds, and those that belong to one game. See ``effects.py``.

What is not here stays synthesized on purpose: animals, machines and voices heard far away, for which there is no
recording to build from.
"""

from __future__ import annotations

import math

import kit
import numpy as np
from effects import FIELD, OUT, field, lay, low, ours, play, rush, scale, sound
from kit import SR, TAU, band, drive, fade, midi, noise, stereo, varispeed
from songs import hit
from themes import accordion, kalimba, musicbox, string, whistle


def run(who, notes, gap=0.05, sec=0.4, vel=0.8, wide=0.5):
    """Notes one after another, walking from left to right."""
    n = scale(notes)
    return [(gap * i, play(who, x, sec, vel), 1, wide * (2 * i / max(1, len(n) - 1) - 1)) for i, x in enumerate(n)]


def syn(f, note, sec=0.3, vel=0.8):
    return f(midi(note), sec, vel)


def glide(sec, a, b, curve=1.0, wob=0.0):
    """A slide whistle."""
    n = int(sec * SR)
    k = np.linspace(0, 1, n)
    f = a * (b / a) ** (k ** curve) * (1 + wob * np.sin(TAU * 7 * k * sec))
    return fade(stereo(np.sin(TAU * np.cumsum(f) / SR) + 0.15 * np.sin(TAU * 2 * np.cumsum(f) / SR)), 0.02, sec * 0.25) * 0.2


def boing(hz=150, sec=0.5):
    """A spring: a twang whose pitch shakes itself still."""
    t = np.arange(int(sec * SR)) / SR
    f = hz * (1 + 0.9 * np.minimum(1, t / 0.09)) * (1 + 0.14 * np.sin(TAU * 13 * t) * np.exp(-t / 0.16))
    p = TAU * np.cumsum(f) / SR
    return fade(stereo((np.sin(p) + 0.4 * np.sin(3 * p) + 0.2 * np.sin(5 * p)) * np.exp(-t / 0.17)), 0, 0.08) * 0.3


def many(name, count, sec, lo, hi, seed, cut=0.2, late=1.0):
    """A handful of something, landing all over the place."""
    rng = np.random.default_rng(seed)
    k = len(list(FIELD.glob(f"{name}-*.ogg")))
    return [(float(sec * rng.uniform() ** late), field(f"{name}-{1 + i % min(k, 5)}", float(rng.uniform(lo, hi)), cut), float(rng.uniform(0.3, 1)) * (1 - 0.5 * i / count), float(rng.uniform(-0.8, 0.8))) for i in range(count)]


def glass(count=16, sec=0.5, seed=1, lo=94, hi=114):
    rng = np.random.default_rng(seed)
    return [(float(t), play("glock", float(rng.uniform(lo, hi)), 0.15, 0.7), float(rng.uniform(0.15, 0.45)), float(rng.uniform(-0.8, 0.8))) for t in np.minimum(rng.exponential(sec / 3, count), sec)]


def air(sec, a, b, peak=0.4, seed=1):
    return rush(sec, a, b, peak, seed)


def shut(k=1, speed=0.8):
    return lay((0, field(f"thud-{k}", speed), 1), (0, field(f"knock-{k}", speed), 0.6), (0, low(0.15, 140, 60, 0.05), 0.6))


def add(name, *takes, wet=0.08, size=0.5):
    sound(name, wet, size)(lambda: [t() for t in takes])


def each(name, make, over, wet=0.08, size=0.5):
    sound(name, wet, size)(lambda: [make(x) for x in over])


# ---------------------------------------------------------------------------- shared
each("blip", lambda n: lay((0, play("xylo", n, 0.08, 0.6), 1), (0, play("marimba", n, 0.1, 0.6, -12), 0.6)), scale("C6 D6 F6"))
each("bounce", lambda k: lay((0, boing(150 * k, 0.32), 0.8), (0, hit("Conga-HitN_v3", 0.2, k), 0.8)), (1, 1.12, 0.92))
each("jump", lambda k: lay((0, glide(0.16, 300 * k, 780 * k, 0.8), 0.7), (0, play("violins_pizz", 72 + round(4 * k), 0.12), 0.6), (0, field("cloth-3", 1.6, 0.15), 0.4)), (1, 1.12, 0.9))
each("drop", lambda k: lay((0, field(f"knock-{k}", 0.9), 1), (0, hit("LogDrumLo_MedM_v3", 0.25, 1 + 0.06 * k), 0.8), (0, low(0.12, 160, 70, 0.05), 0.6)), (1, 2, 3))
each("step", lambda k: field(f"step-wood-{k}", 1.0), (1, 2, 3, 4, 5))
each("rotate", lambda k: lay((0, hit("Ratchet1-Crank", 0.08, 1.3 * k), 0.4), (0, field("swing-3", 1.2 * k), 0.4), (0.03, hit("Claves1_Hit_v2", 0.08, 1.1 * k), 0.8)), (1, 1.08, 0.94))
each("match", lambda s: lay(*run("marimba", s, 0.06, 0.25), *run("glock", s, 0.06, 0.4, 0.5)), ("F5 A5 C6", "A5 C6 F6", "C6 F6 A6"), wet=0.12)
add("clear", lambda: lay(*run("harp", "F4 A4 C5 F5 A5 C6 F6", 0.035, 0.5), (0.05, air(0.4, 700, 5200, 0.6), 0.4), (0.22, hit("Triangle3-Hit_v1", 0.6), 0.3)), lambda: lay(*run("harp", "A4 C5 F5 A5 C6 F6 A6", 0.035, 0.5), (0.05, air(0.4, 700, 5600, 0.6, 2), 0.4), (0.22, hit("Triangle3-Hit_v1", 0.6), 0.3)), wet=0.16)
each("shoot", lambda k: lay((0, hit("Snare2-HitNS_v3", 0.1, 1.4), 0.6), (0, glide(0.13, 1500 * k, 260 * k, 0.5), 0.9), (0, low(0.1, 260, 90, 0.04), 0.7)), (1, 1.1, 0.92))
each("laser", lambda k: lay((0, drive(glide(0.24, 2600 * k, 300 * k, 0.45, 0.02), 3), 0.35), (0, stereo(string(60 + k, 0.2, 0.9, 1.0)), 0.8), (0, air(0.2, 6000, 900, 0.1, 4), 0.3)), (1, 1.12, 0.9), wet=0.12)
add("charge", lambda: lay(*[(0.055 * i, play("harp", 53 + 2 * i, 0.12, 0.45 + 0.04 * i), 0.5 + 0.04 * i) for i in range(12)], (0, air(0.8, 200, 4200, 0.9), 0.7)))
each("splash", lambda k: lay((0, field(f"splash-{k}", 1.0), 1), (0, low(0.2, 150, 60, 0.08), 0.4)), (1, 2))
each("flap", lambda k: lay((0, field(f"cloth-{k}", 1.5, 0.18), 1), (0, air(0.14, 900, 300, 0.3, k), 0.7)), (1, 2, 3, 4))
each("slice", lambda k: lay((0, field(f"draw-{k}", 1.3, 0.25), 0.9), (0, air(0.2, 1500, 6000, 0.35, k), 0.8)), (1, 2, 3))
each("horn", lambda n: lay((0, drive(sum(accordion(m, 0.32) for m in n), 2.5), 1), (0, play("horn", n[0], 0.3, 0.95), 0.6)), ((65, 69), (64, 68)))
# ---------------------------------------------------------------------------- one game each
each("tb_thud", lambda k: lay((0, shut(k, 0.75), 1), (0, play("marimba", "D3", 0.25), 0.7)), (1, 2, 3), wet=0.12)
each("tb_tick", lambda k: field(f"knock-{k}", 1.5, 0.1), (1, 2, 3))
add("tb_slide", lambda: lay((0, field("draw-1", 0.6, 0.5), 0.8), (0, air(0.45, 400, 1500, 0.4), 0.5), (0.4, field("knock-2", 0.8), 0.6)))
add("tb_fall", lambda: lay((0, glide(0.7, 620, 110, 1.3), 1), (0, air(0.7, 1800, 200, 0.3), 0.6)), wet=0.2, size=1.4)
each("tb_crack", lambda k: lay((0, field(f"mine-{k}", 1.4, 0.25), 0.8), *glass(9, 0.15, k)), (1, 2, 3))
# Tumble Block (in D) is made of finished ones from here on: glass and gold, four kinds of ground, and a lake
def chime(steps: float, sec: float = 1.2) -> np.ndarray:
    """A small bell with a harp under it, ``steps`` semitones over D."""
    return ours("gq_chime", 1, 2 ** (steps / 12), sec)


def chimes(steps, gap: float, sec: float = 1.2, at: float = 0.0, wide: float = 0.5) -> list:
    return [(at + gap * i, chime(k, sec), 1.0 - 0.04 * i, wide * (2 * i / max(1, len(steps) - 1) - 1)) for i, k in enumerate(steps)]


def drips(count: int, sec: float, seed: int, late: float = 1.0) -> list:
    """Drops falling back into the water."""
    rng = np.random.default_rng(seed)
    return [(float(sec * rng.uniform() ** late), ours("sh_drip", i % 3, float(rng.uniform(0.7, 1.7)), 0.16), float(rng.uniform(0.15, 0.5)), float(rng.uniform(-0.8, 0.8))) for i in range(count)]


each("tb_lime", lambda k: lay((0, ours("sh_step_stone", k, 0.8, 0.35), 1), (0.004, ours("mt_land", k % 3, 1.2, 0.1), 0.6), (0.05, ours("lm_pebble", k % 3, 1.3, 0.3), 0.2)), (0, 2, 4), wet=0.1)
each("tb_sand", lambda k: lay((0, ours("dr_step", k, 0.62, 0.3), 1), (0, ours("sh_step_stone", k, 0.65, 0.3), 0.7)), (0, 2, 4))
each("tb_snow", lambda k: lay((0, ours("mt_slip", 0, k, 0.36), 1), (0, band(ours("dr_step", 1, 0.8, 0.25), 1200), 0.35)), (1.25, 1.4, 1.12), wet=0.03)
each("tb_slick", lambda k: lay((0, ours("sh_step_slate", k, 0.85, 0.25), 1), (0.004, ours("mt_tock", k, 0.9, 0.5), 0.5), (0.01, chime(24, 0.6), 0.16)), (0, 1, 2), wet=0.16)
each("tb_ring", lambda k: lay((0, chime(0, 1.0), 1), (0, ours("mt_tock", k, 1.0, 0.25), 0.35)), (0, 1, 2), wet=0.12)
each("tb_bump", lambda k: lay((0, ours("sh_clang", k, 1.5, 0.22), 0.8), (0, ours("wr_clunk", k, 1.2, 0.2), 0.8), (0.07, ours("sh_clang", k, 1.7, 0.12), 0.3)), (0, 1, 2))
each("tb_press", lambda k: lay((0, ours("mt_gate", 0, k, 0.3), 0.7), (0, ours("sk_bolts", 0, 1.2 * k, 0.09), 0.5), (0.05, chime(0, 1.0), 0.7)), (1.3, 1.45), wet=0.14)
add("tb_pour", lambda: lay((0, ours("splash", 1, 0.62, 1.3), 0.6), *[(0.17 * i, ours("lm_step_water", i % 3, 0.8 + 0.09 * i), 0.7 - 0.07 * i, 0.5 * (-1) ** i) for i in range(6)], *drips(14, 1.3, 3)), wet=0.12, size=1)
add("tb_gulp", lambda: lay((0, ours("splash", 0, 0.5, 1.1), 0.7), (0.2, ours("lm_fill", 0, 0.72, 0.6), 1), (0.1, air(0.9, 1500, 250, 0.3), 0.4)), wet=0.12, size=1)
each("tb_lock", lambda k: lay((0, ours("wr_clunk", k, 0.72, 0.4), 1), (0, ours("mt_rail", 0, 0.8), 0.5), (0, low(0.18, 130, 58, 0.07), 0.8), (0.02, chime(-5, 0.7), 0.2)), (0, 1, 2), wet=0.14)
add("tb_rising", lambda: lay((0, ours("lm_slab", 0, 0.85, 1.7), 1), (0, ours("splash", 1, 0.5, 1.5), 0.45), (0.3, ours("splash", 0, 0.7, 1.0), 0.3, 0.4), *drips(16, 1.5, 5), (0.35, chime(-12, 1.4), 0.25), (0.5, chime(-5, 1.4), 0.25)), wet=0.16, size=1.2)
each("tb_creak", lambda k: lay((0, ours("sh_crumble", k % 2, 1.35 + 0.1 * k, 0.4), 1), (0.03, ours("wr_creak", k, 1.7, 0.3), 0.35)), (0, 1, 2))
each("tb_crumbs", lambda s: lay(*[(float(t), ours("mt_splash", 0, 1.5 + 0.17 * i, 0.3), 0.8 - 0.08 * i, 0.6 * (-1) ** i) for i, t in enumerate(np.sort(np.random.default_rng(s).uniform(0, 0.55, 7)))]), (1, 2, 3), wet=0.14)
each("tb_splash", lambda k: lay((0, ours("splash", k, 0.62), 1), (0.03, ours("mt_splash", 0, 0.75), 0.6), (0, low(0.35, 130, 45, 0.13), 0.7), *drips(18, 1.3, 7 + k, 1.4)), (0, 1), wet=0.16, size=1)
each("tb_ice", lambda k: lay((0, ours("sh_glass", k, 0.62, 1.5), 0.9), (0, ours("tb_crack", k, 0.7, 0.9), 0.9), (0.06, ours("splash", k % 2, 0.7), 0.6), (0, low(0.3, 150, 50, 0.1), 0.7), (0.05, glide(0.5, 2600, 300, 0.4), 0.25)), (0, 1, 2), wet=0.2, size=1.4)
add("tb_split", lambda: lay((0, air(0.6, 500, 4200, 0.6), 0.4), (0, chime(0), 1), *chimes((2, 4, 7), 0.1, 1.2, 0.1, -0.7), *chimes((0, 4, 9), 0.1, 1.2, 0.14, 0.7)), wet=0.2, size=1.2)
add("tb_join", lambda: lay((0, ours("sh_clang", 0, 1.5, 0.15), 0.4), (0, chime(7, 0.5), 0.6, -0.6), (0, chime(4, 0.5), 0.6, 0.6), (0.13, chime(0, 1.6), 1), (0.13, chime(-12, 1.6), 0.8)), wet=0.16)
each("tb_pick", lambda k: lay((0, chime(0, 0.5), 1), (0, ours("mt_tock", k, 1.3, 0.12), 0.4)), (0, 1), wet=0.1)
each("tb_undo", lambda k: lay((0, fade(ours("tb_thud", k, 1.2, 0.3)[::-1], 0.05, 0.01), 0.9), (0, fade(chime(-5, 0.3)[::-1], 0.05, 0.01), 0.5), (0.3, ours("tb_tick", k, 0.9), 0.4)), (0, 1), wet=0.03)
add("tb_hint", lambda: lay(*chimes((7, 12), 0.11, 0.9)), wet=0.15)
add("tb_home", lambda: lay((0, air(0.7, 1600, 200, 0.3), 0.6), (0, glide(0.6, 587, 147, 1.2), 0.3), (0.3, ours("sk_height", 0, 1.0), 0.9), *chimes((-12, -5, 0, 4, 7, 12, 16, 19, 24), 0.07, 1.8, 0.32, 0.7)), wet=0.22, size=1.6)
each("tb_fish", lambda k: lay((0, ours("mt_slap", 0, 1.3 * k, 0.25), 0.4), (0.3, ours("mt_splash", 0, 1.1 * k, 0.6), 1), (0.32, low(0.08, 300, 700, 0.03), 0.4)), (1.0, 1.2, 0.88), wet=0.25, size=1.2)
add("tb_bell", lambda: band(ours("lm_toll", 0, 1.0), 0, 1800), wet=0.5, size=2.4)
each("tb_groan", lambda k: ours("lm_groan", k, 0.6), (0, 1, 2), wet=0.4, size=2.2)
each("tb_gust", lambda k: lay((0, ours("sk_gust", k, 1.12), 1), (0.3, band(air(2.2, 2600, 5600, 0.5, k), 2000), 0.15)), (0, 1, 2))
each("tb_drop", lambda k: lay((0, ours("lm_plink", k, 1.0), 1), (0.2, ours("lm_plink", k, 1.12), 0.35)), (0, 1, 2), wet=0.4, size=2.2)
add("tb_shoal", lambda: lay((0, ours("lm_shimmer", 0, 1.0), 0.6, -0.6), (0.4, ours("lm_shimmer", 0, 1.125), 0.7, 0.0), (0.85, ours("lm_shimmer", 0, 1.0), 0.6, 0.6), (0, air(2.0, 700, 1400, 0.5), 0.3)), wet=0.25, size=1.8)
# ----------------------------------------------------------------------------
add("hd_boost", lambda: lay(*run("harp", "B3 F#4 B4 D5 F#5 B5", 0.03, 0.6), (0, air(0.6, 400, 6500, 0.3), 1), (0, low(0.4, 110, 45, 0.2), 0.8)), wet=0.16)
each("hd_near", lambda s: air(0.24, 900, 5200, 0.4, s), (1, 2, 3))
add("hd_sector", lambda: lay(*run("glock", "B5 D6 F#6 B6", 0.07, 0.8), *run("horn", "B3 F#4", 0.14, 0.6)), wet=0.2, size=1.4)
add("hd_warp", lambda: lay((0, air(1.5, 150, 7000, 0.75), 1), *[(0.09 * i, play("harp", 47 + 3 * i, 0.2, 0.5), 0.5) for i in range(12)], (1.1, hit("BDrumNewhit_v7", 0.8, 0.8), 1)), wet=0.18, size=1.2)
each("pt_flip", lambda k: band(field(f"cloth-{k}", 2.4, 0.1), 1500, tilt=2), (1, 2, 3, 4), wet=0.03)
each("pt_deal", lambda k: lay((0, band(field(f"cloth-{k}", 2.8, 0.07), 1500), 1), (0.03, field(f"knock-{k}", 1.8, 0.05), 0.4)), (1, 2, 3), wet=0.03)
each("sa_shot", lambda k: lay((0, field(f"thud-{k}", 1.7, 0.1), 0.8), (0, hit("Snare2-HitNS_v5", 0.06, 1.3), 0.6)), (1, 2, 3), wet=0.03)
each("sa_efire", lambda k: lay((0, glide(0.12, 800 * k, 330 * k, 0.6), 0.6), (0, hit("Quinto-HitN_v2", 0.1, 1.3), 0.6)), (1, 1.1))
each("sa_hit", lambda k: field(f"clang-{k}", 1.5, 0.12), (1, 2, 3, 4), wet=0.04)
add("sa_alarm", lambda: lay(*[(0.14 * i, play("horn", n, 0.1, 0.95), 1) for i, n in enumerate(("Bb4", "F4"))]))
each("jl_crumble", lambda s: lay(*many("mine", 6, 0.22, 0.7, 1.3, s)), (1, 2, 3))
each("kr_tick", lambda n: play("marimba", n, 0.1), ("C5",))
add("kr_fail", lambda: lay((0, play("cello_pizz", "C3", 0.25, 0.95), 1), (0, play("cello_pizz", "C#3", 0.25, 0.95), 1), (0, field("clang-4", 0.6), 0.4)))
add("fl_miss", lambda: play("cello_pizz", "Eb4", 0.15))
add("bp_thud", lambda: lay((0, low(0.12, 320, 130, 0.04), 1), (0, field("flesh-2", 1.2, 0.1), 0.4)), wet=0.04)
each("bp_snap", lambda n: lay((0, syn(kalimba, n), 1), (0, low(0.05, 500, 900, 0.02), 0.6)), scale("C6 E6 G6"))
add("bp_row", lambda: lay(*many("knock", 7, 0.2, 0.7, 1.1, 2), (0, low(0.25, 110, 50, 0.1), 0.8)))
each("gq_chime", lambda n: lay((0, play("glock", n, 0.8), 1), (0, play("harp", n, 0.6, 0.7, -12), 0.8)), ("G5", "D6"), wet=0.25, size=1.2)
add("gq_dash", lambda: lay((0, air(0.22, 700, 3800, 0.3), 1), *many("step-forest", 3, 0.12, 1.2, 1.6, 1, 0.12)))
# ---------------------------------------------------------------------------- Dune Runner
each("dr_step", lambda k: field(f"step-sand-{k}", 1.05, 0.2), (1, 2, 3, 4, 5, 6), wet=0)
add("dr_slide", lambda: lay(*[(0.09 * i, field(f"step-sand-{i + 1}", 0.7, 0.3), 1 - 0.13 * i) for i in range(5)], (0, air(0.5, 900, 400, 0.2), 0.5)), wet=0)
each("dr_thump", lambda k: lay((0, field(f"thud-{k}", 0.8), 0.8), (0, field(f"step-sand-{k}", 0.6, 0.3), 0.8), (0, low(0.2, 110, 45, 0.08), 0.8)), (1, 2, 3), wet=0)
add("dr_sand", lambda: lay((0, air(1.0, 500, 2600, 0.3), 0.6), *many("step-sand", 12, 0.8, 0.8, 1.4, 3, 0.25)), wet=0)
# ---------------------------------------------------------------------------- Marble Garden (in D)
each("mt_tock", lambda k: lay((0, play("xylo", 98 + k, 0.08), 0.5), (0, field(f"step-rock-{k}", 1.5, 0.12), 0.8), (0, play("glock", 103 + k, 0.2, 0.6), 0.25)), (1, 2, 3), wet=0.12)
each("mt_brush", lambda k: lay((0, field(f"step-grass-{k}", 0.9, 0.35), 1), (0.04, field(f"step-forest-{1 + k % 2}", 1.1, 0.35), 0.5)), (1, 2, 3))
add("mt_slap", lambda: lay((0, field("splash-1", 1.4, 0.4), 1), (0, field("flesh-1", 1.3, 0.1), 0.4)))
each("mt_rim", lambda k: field(f"clang-{k}", 2.0, 0.1), (1, 2, 3))
add("mt_splash", lambda: lay((0, field("splash-2", 1.1), 1), (0.06, low(0.18, 300, 700, 0.06), 0.4)))
each("mt_boing", lambda k: lay((0, boing(150 * k), 1), (0, play("violins_pizz", 62 + 12 * (k > 1), 0.2), 0.4)), (1, 1.122))
add("mt_plate", lambda: lay((0, field("clang-2", 0.9, 0.3), 0.8), (0, air(0.5, 500, 5200, 0.2), 0.7), *run("glock", "D6 A6 D7", 0.04, 0.4)))
each("mt_litter", lambda k: band(field(f"step-forest-{k}", 1.5, 0.15), 700), (1, 2), wet=0.03)
each("mt_land", lambda k: lay((0, field(f"step-rock-{k}", 0.9, 0.2), 1), (0, low(0.12, 160, 70, 0.05), 0.7), (0.11, field(f"step-rock-{k + 1}", 1.4, 0.1), 0.35)), (1, 2, 3), wet=0.12)
add("mt_fall", lambda: lay((0, glide(1.7, 1175, 147, 1.4), 1), (0, air(1.8, 2200, 250, 0.2), 0.5), (1.75, field("step-sand-2", 1.0, 0.2), 0.3)), wet=0.2, size=1.5)
add("mt_back", lambda: lay((0, low(0.08, 300, 800, 0.03), 0.8), (0.06, play("glock", "A5", 0.5), 0.8), (0.14, play("glock", "D6", 0.5), 0.8)), wet=0.15)
add("mt_cup", lambda: lay((0, field("knock-2", 1.3, 0.12), 0.8), *[(0.09 * i + 0.012 * i * i, field(f"step-rock-{1 + i % 6}", 1.7, 0.08), 0.5 - 0.05 * i, 0.7 * (-1) ** i) for i in range(8)], *[(0.1 + a, x, 0.7, p) for a, x, _, p in run("glock", "D6 F#6 A6", 0.12, 0.9)]), wet=0.16)
add("mt_home", lambda: lay(*run("glock", "D5 F#5 A5 D6 F#6 A6 D7", 0.11, 1.4), *run("harp", "D3 A3 D4 F#4 A4 D5 A5", 0.11, 1.4), (0.66, play("violins", "F#5", 1.1, 0.7), 0.5), (0.66, play("violins", "A5", 1.1, 0.7), 0.5), (0.66, hit("Triangle3-HitFM_v1", 1.4), 0.3)), wet=0.25, size=1.6)
add("mt_over", lambda: lay(*[(0.05 * i + 0.006 * i * i, hit("Ratchet1-Crank", 0.06, 1.2 - 0.04 * i), 0.35) for i in range(14)], (1.2, play("glock", "D5", 1.2, 0.8, -12), 1), (1.5, play("cello_pizz", "A2", 0.8), 0.9), (1.5, play("glock", "A4", 1.2, 0.8, -12), 0.8)), wet=0.18)
each("mt_tick", lambda s: hit("Claves1_Hit_v1", 0.1, s), (0.8, 0.68))
each("mt_gem", lambda s: lay(*run("glock", s, 0.07, 0.6), (0, syn(musicbox, s.split()[1], 0.5), 0.5)), ("A6 D7", "F#6 A6", "D7 F#7"), wet=0.2, size=1)
add("mt_all", lambda: lay(*run("glock", "D6 F#6 A6 D7 F#7", 0.08, 0.9), *run("harp", "D4 A4 D5 F#5 A5", 0.08, 1.0), (0.3, hit("BellTree_Stroke2", 1), 0.3)), wet=0.22, size=1.2)
add("mt_flag", lambda: lay((0, field("cloth-1", 1.1, 0.35), 1), (0.05, field("swing-2", 0.8), 0.4), *[(0.2 + a, x, 0.8, p) for a, x, _, p in run("marimba", "A5 D6 F#6 A6", 0.1, 0.3)]), wet=0.12)
add("mt_rail", lambda: field("knock-3", 1.5, 0.12))
each("mt_star", lambda n: lay((0, play("glock", n, 1.2), 1), (0, syn(musicbox, n, 1.0), 0.6), (0, hit("Triangle3-Hit_v1", 1.0), 0.3), (0, air(0.6, 2500, 7500, 0.2), 0.2)), ("D6", "F#6", "A6"), wet=0.25, size=1.4)
add("mt_dim", lambda: lay((0, play("glock", "A5", 0.6, 0.5), 1), (0.12, play("glock", "F5", 0.6, 0.4), 0.8)), wet=0.15)
add("mt_swish", lambda: lay((0, field("leaves-1", 1.0, 0.8), 0.8), (0, air(0.7, 700, 2400, 0.4), 0.4)))
each("mt_creak", lambda k: field(f"creak-{k}", 0.65), (1, 2, 3))
add("mt_rise", lambda: lay((0, air(1.4, 200, 1800, 0.6), 0.8), *run("harp", "D3 A3 D4 E4 A4 D5", 0.16, 0.9)), wet=0.25, size=1.5)
add("mt_clouds", lambda: air(1.1, 1600, 250, 0.35, 5), wet=0.15, size=1.2)
add("mt_apple", lambda: lay((0, field("step-forest-1", 1.3, 0.2), 0.5), (0.35, field("thud-2", 1.2), 1), (0.35, field("step-grass-2", 1.0, 0.25), 0.7)))
each("mt_owl", lambda k: field(f"owl-{k}"), (1, 2, 3), wet=0.35, size=1.8)
add("mt_chime", lambda: lay(*[(t, play("glock", n, 1.0, 0.6), g, p) for t, n, g, p in ((0, "A5", 1, -0.4), (0.3, "D6", 0.8, 0.2), (0.42, "F#6", 0.6, 0.5), (0.95, "B5", 0.8, -0.1), (1.3, "A6", 0.5, 0.3))]), wet=0.35, size=1.8)
add("mt_slip", lambda: lay(*[(0.13 * i, field(f"step-snow-{1 + i % 5}", 0.6, 0.4), 0.5 + 0.1 * i) for i in range(5)], (0.75, field("thud-3", 0.7), 0.8)), wet=0.12)
# ---------------------------------------------------------------------------- Skyline Stack (in D)
each("sk_land", lambda k: lay((0, field(f"knock-{k}", 0.55, 0.16), 1), (0, low(0.24, 120, 52, 0.09), 1.1), (0, field(f"thud-{k}", 0.7, 0.2), 0.7)), (1, 2, 3), wet=0.05)
each("sk_cut", lambda k: fade(lay((0, field(f"draw-{k}", 1.3, 0.26), 0.9), *glass(7, 0.22, k))[: int(0.4 * SR)], 0, 0.2), (1, 2, 3), wet=0.05)
add("sk_bolts", lambda: lay((0, low(0.2, 130, 58, 0.08), 0.9), *[(0.05 * i, field(f"clang-{1 + i}", 1.3, 0.07), 0.6, 0.4 - 0.8 * i) for i in range(2)]), wet=0.04)
add("sk_true", lambda: lay((0, play("glock", "D5", 0.6), 1), (0, syn(musicbox, "D6", 0.5), 0.5)), wet=0.12, size=0.8)
add("sk_grow", lambda: lay(*run("glock", "D5 F#5 A5 D6", 0.07, 0.5)), wet=0.12, size=0.8)
each("sk_crash", lambda s: lay((0, low(0.3, 90, 40, 0.12), 1), *many("mine", 6, 0.4, 0.6, 1.1, s, 0.2)), (1, 2), wet=0.2)
add("sk_ten", lambda: lay(*run("glock", "D5 A5 D6 F#6", 0.1, 0.8)), wet=0.16, size=1)
add("sk_height", lambda: lay(*run("harp", "D4 F#4 A4 D5 F#5 A5 D6", 0.08, 0.9)), wet=0.18, size=1)
add("sk_missed", lambda: lay((0, air(0.8, 1800, 200, 0.2), 1), (0, field("clang-1", 0.6), 0.4), (0.1, play("cello_pizz", "D3", 0.3), 0.7), (0.3, play("cello_pizz", "C#3", 0.4), 0.7)))
add("sk_best", lambda: lay(*run("glock", "D5 F#5 A5 D6 F#6 A6", 0.09, 0.8), *run("horn", "D4 A4", 0.27, 0.6)), wet=0.18, size=1)
add("sk_end", lambda: lay((0, hit("BDrumNewhit_v7", 1.0, 0.7), 1), *run("cello_pizz", "A3 F#3 D3", 0.2, 0.6)), wet=0.15, size=1)
add("sk_lights", lambda: lay(*run("xylo", "D5 E5 F#5 A5 B5 D6 E6 F#6 A6 B6 D7", 0.12, 0.2)), wet=0.18, size=1.1)
add("sk_top", lambda: lay(*run("glock", "D5 F#5 A5 D6 A5 D6 F#6 A6 D7", 0.13, 1.4), *run("horn", "D4 F#4 A4 D5", 0.27, 1.2), (1.1, hit("cymbal-crash1_ff", 2.0), 0.4), (1.1, hit("BDrumNewhit_v6", 0.9), 0.8)), wet=0.25, size=1.6)
add("sk_pigeons", lambda: lay(*many("cloth", 18, 1.2, 1.5, 2.4, 4, 0.12)), wet=0.15, size=1)
add("sk_clock", lambda: lay(*[(1.1 * i, varispeed(play("glock", "D5", 2.4, 0.8), 0.25)[: int(2.6 * SR)], 1) for i in range(3)]), wet=0.4, size=2.2)
each("sk_thunder", lambda k: field(f"thunder-{k}", 0.9, 4.0), (1, 2, 3), wet=0.1)
each("sk_gust", lambda k: field(f"gust-{k}", 0.85), (1, 2, 3))
each("sk_steel", lambda k: field(f"creak-{k}", 0.35), (1, 2, 3), wet=0.3, size=1.8)
# ---------------------------------------------------------------------------- Spectre Hunter
each("sh_step_stone", lambda k: field(f"step-rock-{k}", 0.95), (1, 2, 3, 4, 5, 6), wet=0.14)
each("sh_step_grass", lambda k: field(f"step-grass-{k}", 1.0), (1, 2, 3, 4, 5), wet=0)
each("sh_step_rug", lambda k: lay((0, field(f"step-wood-{k}", 0.8), 0.7), (0, field(f"thud-{k}", 1.3, 0.12), 0.5)), (1, 2, 3, 4), wet=0.04)
each("sh_step_slate", lambda k: lay((0, field(f"step-rock-{k}", 1.2), 1), (0.02, field(f"knock-{k}", 1.6, 0.06), 0.3)), (1, 3, 5), wet=0.05)
each("sh_rung", lambda k: field(f"step-wood-{k}", 1.2), (1, 2, 3, 4))
each("sh_thud", lambda k: lay((0, field(f"thud-{k}", 0.9), 1), (0, low(0.15, 120, 50, 0.06), 0.8)), (1, 2, 3))
each("sh_ping", lambda n: lay((0, syn(musicbox, n, 0.3), 1), (0, play("xylo", n, 0.1), 0.5)), ("D6", "F6", "A6"))
add("sh_full", lambda: lay(*run("glock", "D6 F6 A6", 0.04, 0.5)), wet=0.15)
each("sh_snuff", lambda k: lay((0, air(0.35, 3200, 300, 0.05, k), 1), (0, play("cello_pizz", 50 + k, 0.2), 0.5)), (1, 2, 3), wet=0.12)
add("sh_shade_out", lambda: lay((0, air(0.7, 2600, 200, 0.15), 1), (0, syn(whistle, "D5", 0.6), 0.5), (0.1, play("harp", "D4", 0.6), 0.7), (0.17, play("harp", "Ab3", 0.6), 0.7)), wet=0.2, size=1.2)
each("sh_wail", lambda k: lay((0, glide(0.8, 520 * k, 240 * k, 1.6, 0.03), 1), (0, air(0.8, 1200, 500, 0.3), 0.4)), (1, 1.15), wet=0.25, size=1.4)
each("sh_flap", lambda k: lay(*[(0.11 * i, field(f"cloth-{1 + (k + i) % 4}", 1.4, 0.15), 1 - 0.2 * i) for i in range(4)]), (0, 1))
each("sh_slam", lambda k: lay((0, shut(k, 0.65), 1), (0.02, field("creak-1", 1.2, 0.2), 0.2)), (1, 2, 3), wet=0.2, size=1.2)
each("sh_paper", lambda k: lay(*[(0.06 * i, band(field(f"cloth-{1 + (k + i) % 4}", 2.0, 0.15), 1200, tilt=2), 1) for i in range(4)]), (0, 1))
each("sh_glass", lambda s: lay((0, field("clang-1", 2.0, 0.08), 0.5), *glass(24, 0.5, s)), (1, 2, 3))
each("sh_clang", lambda k: lay((0, field(f"clang-{k}", 0.8), 1), (0, hit("Anvil_Hit1_v2", 0.5, 0.8), 0.4)), (1, 2, 3), wet=0.18, size=1)
# an iron gate comes down (made of finished ones: chains run out, then the weight of it lands)
add("sh_portcullis", lambda: lay(*[(0.045 * i, ours("sh_clang", i % 3, 1.5 + 0.06 * i, 0.09), 0.16 + 0.03 * i, 0.3 * (-1) ** i) for i in range(6)], (0.27, ours("sh_slam", 0, 0.55), 1), (0.27, ours("sh_clang", 1, 0.42), 0.7), (0.27, ours("sh_clang", 2, 0.3), 0.45), (0.27, low(0.7, 88, 36, 0.3), 1.1)), wet=0.35, size=2.2)
each("sh_rumble", lambda k: band(ours("sk_thunder", k, 0.62, 4.4), 0, 420), (0, 1, 2), wet=0.35, size=2.4)
each("sh_pillar", lambda s: lay((0, field("dig-1", 0.7, 0.4), 0.8), *many("mine", 5, 0.3, 0.5, 0.9, s, 0.3)), (1, 2), wet=0.15)
add("sh_gather", lambda: lay((0, air(0.75, 250, 4500, 0.9), 1), *[(0.07 * i, play("harp", 50 + 3 * i, 0.2, 0.5), 0.6) for i in range(9)]))
add("sh_kindle", lambda: lay((0, air(0.35, 500, 4200, 0.25), 1), (0, field("fire-1", 1.3, 0.6), 0.5), (0.08, play("glock", "D6", 0.5), 0.5)))
each("sh_owl", lambda k: field(f"owl-{k}"), (1, 2, 3), wet=0.35, size=1.8)
each("sh_creak", lambda k: field(f"creak-{k}", 0.75), (1, 2, 3), wet=0.18)
each("sh_drip", lambda k: lay((0, low(0.05, 900 * k, 1500 * k, 0.02), 1), (0, field("step-water-1", 2.4, 0.06), 0.15)), (1, 1.2, 0.85), wet=0.5, size=1.8)
# ---------------------------------------------------------------------------- Word Rescue (in D)
each("wr_key", lambda k: lay((0, field(f"knock-{1 + k % 5}", 1.7, 0.06), 0.8), (0.022, hit("Snare2-taps", 0.05, 1.3), 0.7), (0.022, field(f"clang-{1 + k % 5}", 2.4, 0.05), 0.2)), range(5), wet=0.03)
each("wr_clunk", lambda k: lay((0, field(f"thud-{k}", 1.0), 1), (0, field(f"knock-{k}", 0.7), 0.6)), (1, 2, 3))
each("wr_tile", lambda n: lay((0, field("knock-2", 1.2, 0.12), 0.7), (0.05, play("marimba", n, 0.3), 1)), ("D5", "F#5", "A5"))
add("wr_blank", lambda: field("knock-3", 0.9, 0.15))
add("wr_carriage", lambda: lay(*[(0.035 * i, hit("Ratchet1-Crank", 0.03, 1.5), 0.4, 0.8 - 0.08 * i) for i in range(20)], (0.72, field("clang-2", 1.2, 0.15), 0.8, -0.7)))
add("wr_lamp", lambda: lay((0, field("knock-1", 2.0, 0.05), 0.5), (0.05, play("glock", "A6", 0.8), 1), (0.05, hit("Triangle3-Hit_v1", 0.8), 0.3)), wet=0.15)
add("wr_solved", lambda: lay(*run("marimba", "D5 E5 F#5 A5 B5 D6", 0.055, 0.25), *run("violins_pizz", "D4 E4 F#4 A4 B4 D5", 0.055, 0.25), (0.36, hit("Triangle6-Hit_v1", 1.2, 1.3), 0.6), (0.36, play("glock", "D7", 1.2, 0.9), 1), (0.36, play("violins", "D5", 0.6), 0.5), (0.36, play("violins", "F#5", 0.6), 0.5)), wet=0.18, size=1)
add("wr_life", lambda: lay(*run("harp", "D5 F#5 A5 D6", 0.08, 0.6), (0.24, play("glock", "D7", 0.6), 0.6)), wet=0.16)
each("wr_fold", lambda k: lay(*[(0.08 * i, field(f"cloth-{1 + (i + k) % 4}", 1.2, 0.2), 1 - 0.15 * i) for i in range(4)], (0.3, field("knock-2", 0.7, 0.1), 0.5)), (0, 1))
add("wr_leaf", lambda: lay((0, air(0.5, 300, 1600, 0.5), 1), (0.45, field("thud-1", 1.1), 0.7), (0.45, field("cloth-1", 1.0, 0.25), 0.6)))
add("wr_rise", lambda: lay(*[(0.1 * i, field(f"knock-{1 + i % 5}", 0.9 + 0.1 * i, 0.12), 0.8) for i in range(5)], *run("marimba", "D4 F#4 A4 D5 F#5", 0.1, 0.2)))
each("wr_pop", lambda k: lay((0, drive(fade(np.stack([band(noise(int(0.09 * SR), k + c), 300, 9000) for c in (0, 1)], 1), 0, 0.08), 3), 0.5), (0, low(0.09, 420, 110, 0.03), 1), (0, hit("Snare2-HitNS_v6", 0.08), 0.7)), (1, 2, 3))
each("wr_creak", lambda k: field(f"creak-{k}", 0.9), (1, 2, 3))
add("wr_fall", lambda: glide(0.65, 1175, 220, 1.2), wet=0.1)
add("wr_lift", lambda: glide(0.65, 294, 1175, 1.0))
add("wr_net", lambda: lay((0, field("thud-3", 0.8), 1), (0.02, boing(110, 0.6), 0.8), (0.05, stereo(string(50, 0.6, 0.9)), 0.4)))
add("wr_pat", lambda: field("step-grass-1", 1.2, 0.15))
add("wr_lost", lambda: lay(*[(0.17 * i, play("marimba", n, 0.4), 1) for i, n in enumerate(("A4", "F4", "D4"))], (0.34, play("cello_pizz", "D3", 0.5), 0.7)))
add("wr_clink", lambda: lay((0, play("glock", "F#7", 0.7), 1), (0.015, play("glock", "A7", 0.7, 0.6), 0.7), (0, field("clang-1", 2.6, 0.05), 0.3)))
add("wr_star", lambda: lay(*run("glock", "D7 B6 A6 F#6 E6 D6 B5 A5", 0.09, 0.8, 0.6), (0, air(1.0, 6500, 1500, 0.2), 0.3)), wet=0.25, size=1.6)
add("wr_chime", lambda: lay((0, play("glock", "D5", 1.6), 1), (0.8, play("glock", "D5", 1.6), 0.9)), wet=0.25, size=1.2)
# ---------------------------------------------------------------------------- the smaller games' own
each("db_p1", lambda k: lay((0, field(f"draw-{k}", 1.7, 0.16), 0.7), (0.05, play("marimba", "G5", 0.2), 0.9)), (1, 2, 3), wet=0.05)
each("db_p2", lambda k: lay((0, field(f"draw-{k}", 1.5, 0.16), 0.7), (0.05, play("marimba", "D5", 0.2), 0.9)), (1, 2, 3), wet=0.05)
add("dl_crit", lambda: lay((0, field("clang-2", 1.0, 0.3), 0.8), (0, field("flesh-3", 0.8), 1), (0, hit("Anvil_Hit1_v3", 0.4), 0.4), (0, low(0.25, 160, 50, 0.1), 0.9)), wet=0.18, size=1)
add("dl_drink", lambda: lay(*[(0.13 * i, low(0.09, 260 + 60 * i, 480 + 70 * i, 0.04), 1) for i in range(3)], (0.42, play("glock", "Eb6", 0.5, 0.5), 0.5)), wet=0.12)
each("dl_miss", lambda k: field(f"swing-{k}", 0.8), (1, 2, 3, 4), wet=0.1)
# Hex Pulse: the places themselves and no instruments. A wall lands in what its place is made of, with weight under it


def slab(k, *parts, weight=1.0):
    return lay((0, low(0.45, 125, 40, 0.17), 1.5 * weight), *parts)


each("hx_wall_lacquer", lambda k: slab(k, (0, field(f"thud-{k}", 0.8, 0.5), 0.8), (0, field(f"knock-{k}", 0.7, 0.3), 0.5)), (1, 2, 3, 4), wet=0.14, size=1.2)
each("hx_wall_clockwork", lambda k: slab(k, (0, field(f"thud-{k}", 0.95, 0.35), 0.6), (0, field(f"mine-{k}", 0.8, 0.4), 0.8), (0.07, field(f"knock-{k}", 1.5, 0.1), 0.35)), (1, 2, 3, 4), wet=0.12, size=1.0)
each("hx_wall_ice", lambda k: slab(k, (0, field(f"step-snow-{k}", 0.55, 0.45), 0.9), (0, field(f"mine-{k}", 1.7, 0.16), 0.5), (0.03, field(f"step-rock-{k}", 1.9, 0.12), 0.5), weight=0.8), (1, 2, 3, 4), wet=0.3, size=2.2)
each("hx_wall_foundry", lambda k: slab(k, (0, field(f"thud-{k}", 0.6, 0.6), 0.8), (0, band(field(f"clang-{k}", 0.55, 0.8), 0, 4500), 0.8)), (1, 2, 3, 4), wet=0.14, size=1.4)
each("hx_wall_above", lambda k: slab(k, (0, field(f"step-rock-{k}", 0.6, 0.35), 0.9), (0, field(f"cloth-{k}", 0.6, 0.5), 0.8), (0, air(0.4, 1800, 260, 0.08, k), 0.6)), (1, 2, 3, 4), wet=0.16, size=1.8)
each("hx_beat_lacquer", lambda k: field(f"knock-{k}", 0.62, 0.28), (1, 2, 3, 4), wet=0.14, size=1.2)
each("hx_off_lacquer", lambda k: field(f"knock-{k}", 1.4, 0.12), (1, 3, 4), wet=0.14, size=1.2)
each("hx_beat_clockwork", lambda k: band(field(f"mine-{k}", 1.9, 0.12), 450), (1, 3), wet=0.14, size=1.0)
each("hx_off_clockwork", lambda k: band(field("nock-1", 1.8 * k, 0.08), 500), (1, 1.12), wet=0.12, size=1.0)
each("hx_beat_ice", lambda k: lay((0, field(f"creak-{k}", 0.6, 0.5), 0.8), (0, field(f"step-snow-{k}", 0.8, 0.2), 0.7)), (1, 2, 3), wet=0.35, size=2.4)
each("hx_off_ice", lambda k: low(0.06, 1000 * k, 1700 * k, 0.02), (1, 1.22, 0.86), wet=0.5, size=2.2)
each("hx_beat_foundry", lambda k: band(field(f"clang-{k}", 1.1, 0.3), 280, 7000), (1, 2, 3, 4), wet=0.16, size=1.3)
each("hx_off_foundry", lambda k: field(f"thud-{k}", 1.3, 0.2), (1, 2, 3, 4), wet=0.1, size=1.0)
each("hx_beat_above", lambda k: lay((0, field(f"cloth-{k}", 0.8, 0.4), 1), (0, air(0.35, 500, 1800, 0.3, k), 0.5)), (1, 2, 3), wet=0.2, size=2)
each("hx_off_above", lambda k: field(f"swing-{k}", 1.7, 0.12), (1, 2, 3), wet=0.2, size=2)
each("hx_near", lambda k: lay((0, field(f"swing-{k}", 1.5, 0.3), 1), (0.02, field(f"clang-{k}", 2.2, 0.08), 0.25)), (1, 2, 3, 4), wet=0.08)
each("hx_break", lambda s: lay((0, field("mine-4", 1.5, 0.2), 0.8), (0, field(f"step-snow-{s}", 0.9, 0.3), 0.8), *many("step-rock", 14, 0.4, 1.8, 3.0, s, 0.08), (0, low(0.2, 160, 60, 0.08), 0.6)), (1, 2, 3), wet=0.2, size=1.4)
add("hx_fall", lambda: air(0.85, 180, 5200, 0.96), wet=0.05)
add("hx_land", lambda: lay((0, band(field("thunder-1", 0.8, 2.6), 0, 1800), 0.8), (0, low(1.4, 95, 32, 0.5), 1.8), (0, air(0.9, 4200, 200, 0.04), 0.6)), wet=0.2, size=2)
add("hx_end", lambda: lay((0, field("tree-fall-1", 0.9, 1.6), 0.5), (0, field("clang-3", 0.4, 1.4), 0.7), (0, band(field("thunder-2", 0.7, 2.8), 0, 1500), 0.7), (0, low(1.6, 100, 28, 0.55), 1.8)), wet=0.16, size=1.6)
add("hx_start", lambda: lay((0, air(0.5, 250, 3600, 0.85), 1), (0.42, field("knock-2", 0.7, 0.3), 0.8), (0.42, low(0.3, 120, 42, 0.12), 1)), wet=0.14, size=1.2)
add("hx_best", lambda: lay((0, air(0.9, 300, 5200, 0.6), 0.9), *[(0.12 * i, field(f"knock-{i + 1}", 0.8 + 0.18 * i, 0.2), 0.8, 0.3 * i - 0.45) for i in range(4)], (0.48, field("splash-1", 0.7, 0.8), 0.4)), wet=0.2, size=1.6)
# Flutter: silk and water, with the flame and the bronze of the lamps, and no instruments
def drip(hz, fall=0.035, sec=0.16, up=1.7):
    """A drop meeting water: a bubble that rises, too short to be a note."""
    t = np.arange(int(sec * SR)) / SR
    f = hz * (1 + (up - 1) * (1 - np.exp(-t / 0.03)))
    return fade(stereo(np.sin(TAU * np.cumsum(f) / SR) * np.exp(-t / fall)), 0.001, 0.03) * 0.5


def ember(k, speed=1.5, sec=0.5):
    """A flame that leans over: half a second of the fire, from another place each time, its cracks held down."""
    x = field("fire-1", speed)
    i = int((0.7 + 1.9 * k) * SR)
    x = band(fade(x[i:i + int(sec * SR)], 0.05, sec * 0.5), 200, 5000)
    lid = 4 * np.sqrt((x ** 2).mean()) + 1e-6
    return np.tanh(x / lid) * 0.2


def sip(k, up=1.0):
    """What a spark is: a drop, and a crumb of flame in it."""
    return [(0, drip(620 * up * k), 0.75), (0.055, drip(940 * up * k, 0.022, 0.1), 0.35), (0, band(field("nock-1", 2.0 * k, 0.06), 900), 0.14)]


each("mo_flap", lambda k: lay((0, band(field(f"cloth-{k % 4 + 1}", 1.62 + 0.05 * (k % 3), 0.16), 240), 0.6), (0, air(0.17, 200, 900, 0.3, k), 1.1)), range(8), wet=0.05)
each("mo_gate", lambda k: lay((0, air(0.42, 420, 1700, 0.35, k), 2.2), (0.06, band(field(f"splash-{k % 2 + 1}", 0.62 + 0.07 * k, 0.5), 150, 3200), 0.45), (0.02, ember(k), 0.5)), (1, 2, 3, 4, 5), wet=0.1, size=0.9)
each("mo_gate_blue", lambda k: lay((0, air(0.42, 520, 2500, 0.35, k), 2.2), (0.06, band(field(f"splash-{k % 2 + 1}", 0.72 + 0.07 * k, 0.45), 200, 3600), 0.4), (0.03, band(field(f"clang-{k}", 1.7, 0.35), 400, 3800), 0.16)), (1, 2, 3, 4), wet=0.14, size=1.0)
each("mo_close", lambda k: lay((0, band(field(f"swing-{k}", 1.5, 0.28), 450), 0.7), (0.02, band(field(f"cloth-{k}", 2.2, 0.2), 800), 0.6), (0.03, band(field(f"clang-{k}", 2.3, 0.35), 800, 7000), 0.3)), (1, 2, 3, 4), wet=0.16, size=1.0)
each("mo_spark", lambda k: lay(*sip(k)), (1, 1.03, 0.97, 1.015), wet=0.14, size=1.0)
each("mo_spark_night", lambda k: lay(*sip(k), *[(at + 0.1, x, 0.7 * g, 0.35) for at, x, g in sip(k, 1.08)]), (1, 1.03, 0.97, 1.015), wet=0.18, size=1.2)
each("mo_reeds", lambda k: (lambda x: x * (np.linspace(0, 1, len(x)) ** 1.5)[:, None])(band(field("leaves-1", 1.2 + 0.1 * k), 450)[int(k * 2 * SR):int((k * 2 + 1.05) * SR)]), (1, 2), wet=0.08)
each("mo_lift", lambda k: lay((0, air(1.9, 240, 2100, 0.45, k), 2.0), (0.1, band(field("leaves-1", 1.1, 1.5), 400), 0.25)), (1, 2), wet=0.12, size=1.2)
each("mo_press", lambda k: lay((0, air(1.9, 1900, 230, 0.3, k), 2.0), (0.05, band(field(f"gust-{k}", 0.8, 1.6), 60), 0.5)), (1, 2), wet=0.12, size=1.2)
each("mo_hour", lambda k: lay((0, ember(k, 1.1, 0.9), 0.8), (0, air(0.9, 160, 800, 0.4, k), 1.4)), (1, 2), wet=0.15, size=1.4)
each("mo_hit", lambda k: lay((0, field(f"thud-{k}", 0.9, 0.4), 0.8), (0, low(0.4, 130, 46, 0.14), 1.6), (0, field("step-rock-3", 0.8, 0.3), 0.6), (0, band(field(f"clang-{k}", 0.8, 0.9), 150, 4000), 0.3),
                              *[(0.12 + 0.085 * i, band(field(f"cloth-{i % 4 + 1}", 1.7 + 0.1 * i, 0.09), 250), 0.4 - 0.05 * i) for i in range(5)]), (2, 3), wet=0.14, size=1.0)
add("mo_splash", lambda: lay((0, field("splash-1", 0.85, 1.1), 1), (0, low(0.5, 120, 40, 0.17), 1), (0.05, field("step-water-2", 0.7, 0.6), 0.4), (0.16, band(air(1.3, 8000, 3000, 0.06, 8), 2400), 0.9), *drips(7, 2.0, 5, 1.0)), wet=0.16, size=1.2)
add("mo_best", lambda: lay((0, ember(3, 1.2, 1.2), 0.8), (0, air(1.1, 260, 3400, 0.6), 1.6), *[(0.16 * i, drip(560 * 1.16 ** i), 0.55, 0.3 * i - 0.45) for i in range(4)]), wet=0.24, size=1.6)
# Four Up: fired clay and wood in a quiet room, and no instruments. Nothing in it runs on: a steady noise is heard as water
def clay(hz, fall=0.03, sec=0.22, hard=1.0):
    """A thick fired disc that is struck: the uneven partials of a plate, soon still."""
    t = np.arange(int(sec * SR)) / SR
    parts = ((1, 1.0), (1.73, 0.75 * hard), (2.33, 0.55 * hard), (3.91, 0.35 * hard), (5.2, 0.2 * hard))
    x = sum(k * np.sin(TAU * hz * r * t + 1.7 * i) * np.exp(-t * (1 + 0.45 * i) / fall) for i, (r, k) in enumerate(parts) if hz * r < 17000)
    return fade(stereo(x), 0.0006, 0.04) * 0.3


def near(name, speed, sec, lo=0, hi=0):
    """The first moment of a recording, as loud as every other one."""
    x = field(name, speed)[: int(sec * SR)]
    x = fade(band(x, lo, hi) if lo or hi else x, 0.001, sec * 0.5)
    return x * (0.2 / max(1e-4, np.sqrt((x[: int(0.12 * SR)] ** 2).mean())))


def knock(sec, a, b, fall):
    """The weight of something that is set down."""
    t = np.arange(int(sec * SR)) / SR
    return fade(stereo(np.sin(TAU * np.cumsum(b + (a - b) * np.exp(-t / 0.04)) / SR) * np.exp(-t / fall)), 0.001, 0.05) * 0.5


def alone(name, lo, hi, over, pad, least, longest=1.6):
    """The moments of a recording that stand out from what runs on under it, each by itself and without that, the clearest first."""
    x = field(name).mean(1)
    n, h = 1024, 256
    w, count = np.hanning(n), (len(x) - n) // h
    spec = np.array([np.fft.rfft(x[i * h:i * h + n] * w) for i in range(count)])
    size, f = np.abs(spec), np.fft.rfftfreq(n, 1 / SR)
    keep = np.clip((size - over * np.median(size, 0)) / (size + 1e-9), 0, 1) * ((f > lo) & (f < hi))
    keep = (keep + np.roll(keep, 1, 0) + np.roll(keep, -1, 0)) / 3
    y, norm = np.zeros(len(x)), np.zeros(len(x))
    for i in range(count):
        y[i * h:i * h + n] += np.fft.irfft(spec[i] * keep[i], n) * w
        norm[i * h:i * h + n] += w * w
    y /= np.maximum(norm, 0.5)
    loud = np.sqrt(np.convolve(y ** 2, np.ones(441) / 441, "same"))
    at = np.flatnonzero(loud > 0.16 * np.percentile(loud, 99.8))
    out = []
    for g in np.split(at, np.flatnonzero(np.diff(at) > pad * SR) + 1):
        if least * SR < g[-1] - g[0] < longest * SR:
            z = fade(stereo(y[max(0, g[0] - 400):g[-1] + 1600].copy()), 0.004, 0.03)
            out.append((np.abs(z).max(), z / np.abs(z).max() * 0.3))
    return [z for _loud, z in sorted(out, key=lambda v: -v[0])]


def strike(k, wood):
    """A disc that comes to rest, on the wood or on another disc, and touches once more."""
    j = 0.975 + 0.01 * (k * 3 % 6)
    return lay((0, clay(1040 * j, 0.024, 0.16, 0.8), 1.15), (0, near(f"knock-{k % 5 + 1}", 0.95 * j, 0.11, 120, 5200), 1.0 if wood else 0.45), (0, knock(0.13, 205, 105, 0.036), 1.25 if wood else 0.7),
               (0.055, clay(1240 * j, 0.012, 0.08, 0.6), 0.2))


def boxed(count, sec, seed):
    """Discs that fall into a wooden box, one upon the other."""
    rng = np.random.default_rng(seed)
    out = []
    for i, at in enumerate(np.sort(sec * rng.uniform(0, 1, count) ** 0.9)):
        j, g, p = rng.uniform(0.82, 1.12), rng.uniform(0.5, 0.85), rng.uniform(-0.4, 0.4)
        out += [(at, clay(980 * j, 0.02, 0.2, 0.9), g, p), (at, near(f"knock-{i % 5 + 1}", 0.7 * j, 0.16, 70, 3800), 0.8 * g, p), (at, knock(0.16, 150, 82, 0.05), 0.9 * g, p),
                (at + rng.uniform(0.06, 0.16), clay(1200 * j, 0.014, 0.08, 0.8), 0.28, p)]
    return lay(*out)


def pots(count, sec, hz=880):
    """What stands on the shelves answers, from left to right."""
    steps = (1, 1.19, 1.34, 1.5, 1.78, 2.0, 2.25)[:count]
    return [(sec * i / count * (1.1 - 0.1 * i / count), lay((0, clay(hz * r, 0.085, 0.45, 0.7), 1), (0, near(f"knock-{i % 5 + 1}", 1.3 + 0.08 * i, 0.05, 300), 0.25)), 0.95 - 0.04 * i, 0.8 * (2 * i / (count - 1) - 1)) for i, r in enumerate(steps)]


def lid(at):
    return [(at, near("thud-2", 0.9, 0.22, 60, 2600), 1.25), (at, near("knock-1", 0.62, 0.18, 70, 3600), 1.0), (at, knock(0.22, 135, 66, 0.07), 1.9), (at + 0.11, near("knock-3", 0.8, 0.1, 100, 3000), 0.45)]


each("fu_wood", lambda k: strike(k, True), range(5), wet=0.05, size=0.35)
each("fu_land", lambda k: strike(k, False), range(6), wet=0.05, size=0.35)
each("fu_let", lambda k: lay((0, clay(1500 + 40 * k, 0.010, 0.06, 0.6), 0.55), (0.03, near(f"knock-{k}", 2.1, 0.03, 900, 7000), 0.3)), (1, 2, 3, 4), wet=0.05, size=0.35)
each("fu_ring", lambda k: lay((0, near(f"clang-{k}", 2.5, 0.14, 1200, 9000), 0.3), (0, clay(1150, 0.045, 0.34), 1.15), (0, knock(0.1, 200, 110, 0.03), 0.5)), (1, 2, 3, 4), wet=0.05, size=0.35)
each("fu_bead", lambda k: lay((0, clay(2350 * k, 0.016, 0.08, 0.7), 1), (0, near("knock-5", 1.5 * k, 0.06, 250, 6000), 0.7), (0.07, clay(2420 * k, 0.010, 0.06, 0.5), 0.35)), (1, 1.02), wet=0.05, size=0.35)
each("fu_slat", lambda k: lay((0, near("draw-2", 0.75 * k, 0.24, 160, 5000), 1.2), (0.17, near("knock-3", 0.8 * k, 0.14, 90, 4500), 1), (0.17, knock(0.14, 170, 95, 0.05), 1)), (1, 1.05), wet=0.05, size=0.35)
each("fu_shut", lambda k: lay((0, near("draw-1", 0.9 * k, 0.2, 200, 5000), 0.8), (0.18, near("knock-1", k, 0.12, 100, 4500), 1.1), (0.18, knock(0.1, 200, 110, 0.035), 0.9)), (1, 1.05), wet=0.05, size=0.35)
each("fu_box", lambda k: boxed(20, 0.62, k), (1, 2, 3), wet=0.06, size=0.4)
each("fu_box_few", lambda k: boxed(9, 0.42, k), (4, 5), wet=0.06, size=0.4)
each("fu_full", lambda k: lay((0, clay(820 * k, 0.016, 0.1, 0.6), 1), (0, near("knock-2", 1.1 * k, 0.06, 150, 4000), 0.5), (0.09, clay(780 * k, 0.014, 0.1, 0.6), 0.8)), (1, 1.03), wet=0.05, size=0.35)
add("fu_even", lambda: lay((0, clay(1040, 0.05, 0.3), 1), (0.13, clay(1130, 0.05, 0.3), 1), (0.13, near("knock-4", 1.2, 0.08, 200, 4000), 0.3)), wet=0.05, size=0.35)
add("fu_won", lambda: lay(*pots(7, 0.68), *lid(1.0)), wet=0.1, size=0.5)
add("fu_lost", lambda: lay(*lid(0), (0.42, clay(760, 0.05, 0.3, 0.7), 0.6), (0.66, clay(680, 0.06, 0.35, 0.7), 0.5)), wet=0.1, size=0.5)
add("fu_best", lambda: lay(*pots(4, 0.44, 1000)), wet=0.1, size=0.5)
sound("fu_bird", 0.1, 0.6)(lambda: [band(x, 120, 7000) for x in alone("birds-1", 2200, 9500, 4.0, 0.16, 0.06)[:5]])
sound("fu_pop", 0.06, 0.5)(lambda: alone("fire-1", 300, 9000, 6.0, 0.03, 0.004)[:8])
each("fu_owl", lambda k: band(field(f"owl-{k}", 0.95), 250, 1500, 4), (1, 2, 3), wet=0.12, size=0.8)
each("fu_creak", lambda k: near(f"creak-{k}", 0.85, 0.5, 120, 2600), (1, 2), wet=0.1, size=0.6)
each("fu_tool", lambda k: band(lay((0, near(f"knock-{k}", 0.8, 0.1), 1), (0.13, near(f"knock-{k % 5 + 1}", 0.9, 0.08), 0.5)), 120, 2200), (2, 4, 5), wet=0.18, size=0.7)
each("fu_cloth", lambda k: band(near(f"cloth-{k}", 0.9, 0.3), 120, 3000), (2, 3), wet=0.08, size=0.6)
# Gem Cascade: heavy stones on marble and the water that carries them, and no instruments
def rock(k, speed=1.0, sec=0.2, lo=90, hi=0):
    return band(field(f"step-rock-{k}", speed, sec), lo, hi)


each("gc_lift", lambda k: lay((0, rock(k, 1.7, 0.07, 300), 0.8)), (1, 2, 3), wet=0.08, size=1.4)
each("gc_land", lambda k: lay((0, rock(k % 5 + 1, 1.25 + 0.05 * (k % 3), 0.1, 160), 0.8), (0, low(0.09, 210, 120, 0.025), 1.2)), range(6), wet=0.1, size=1.8)
each("gc_swap", lambda k: lay((0, band(field(f"mine-{k}", 1.1, 0.16), 200, 5000), 0.4), (0.10, rock(k, 1.1, 0.14, 120), 0.8), (0.02, band(field("step-water-1", 1.4, 0.2), 300), 0.25)), (2, 3, 4), wet=0.13, size=1.8)
each("gc_bad", lambda k: lay((0, band(field(f"thud-{k}", 1.3, 0.14), 80, 2200), 0.8), (0.08, band(field(f"thud-{k}", 1.15, 0.16), 80, 2000), 0.8)), (3, 4), wet=0.12, size=1.8)
each("gc_match", lambda k: lay((0, rock(k, 0.95, 0.22), 0.9), (0, low(0.26, 170, 92, 0.075), 2.2), (0.045, band(field(f"mine-{k}", 1.2, 0.18), 300, 6000), 0.3), (0.02, drip(300, 0.06, 0.24), 1.0),
                                 (0.01, band(field(f"splash-{k % 2 + 1}", 1.5, 0.35), 400), 0.4)), (1, 2, 3, 4, 5), wet=0.16, size=2.2)
each("gc_jet", lambda k: lay((0, band(air(0.75, 5200, 1400, 0.08, k), 250), 1.6), (0, band(field("splash-2", 0.85, 0.75), 150), 0.8), (0, air(0.5, 300, 2600, 0.35, k + 4), 1.2),
                               *[(0.03 * i, rock(i % 5 + 1, 1.1 + 0.06 * i, 0.07, 400), 0.35, (i - 3.5) / 6) for i in range(8)]), (1, 2), wet=0.16, size=2.2)
add("gc_bomb", lambda: lay((0, low(0.6, 120, 42, 0.17), 2.4), (0, field("splash-1", 0.75, 0.9), 0.9), (0, field("thud-2", 0.85, 0.4), 0.7), (0.03, band(field("dig-1", 0.9, 0.5), 150, 5000), 0.35),
                               *[(0.1 + 0.07 * i, rock(i % 5 + 1, 1.0 + 0.09 * i, 0.09, 400), 0.4 - 0.035 * i, 0.5 * (-1) ** i) for i in range(9)]), wet=0.16, size=2.2)
add("gc_prism", lambda: lay((0, air(0.8, 900, 7000, 0.25, 7), 1.2), (0, air(0.7, 200, 900, 0.2, 8), 1.4),
                                *[(0.03 + 0.036 * i, drip(440 * 1.05 ** i, 0.035, 0.14), 0.7, 0.05 * i * (-1) ** i) for i in range(12)]), wet=0.18, size=2.2)
each("gc_made", lambda k: lay((0, rock(k, 1.3, 0.15, 120), 0.8), (0.02, band(field("clang-2", 2.4, 0.3), 700, 7000), 0.34), (0.11, band(field("clang-4", 2.8, 0.3), 900, 8000), 0.28)), (2, 4), wet=0.16, size=1.8)
add("gc_level", lambda: lay((0, air(1.3, 250, 3200, 0.55, 11), 1.6), (0.1, fade(band(kit.read(FIELD / "lake-1.ogg")[int(20 * SR):int(22.4 * SR)], 250), 0.5, 1.6) * 4, 1.0), (0, band(field("splash-1", 0.6, 1.2), 100), 0.35),
                                *[(0.12 + 0.08 * i, drip(420 * 1.09 ** i, 0.05, 0.2), 0.6, (i - 3) / 6) for i in range(7)]), wet=0.16, size=2.2)
each("gc_tick", lambda k: lay((0, band(field("knock-1", 1.2 * k, 0.09), 200, 4000), 0.8), (0, drip(600 * k, 0.04, 0.16, 1.5), 1.0)), (1, 1.03), wet=0.12, size=1.8)
add("gc_shuffle", lambda: lay((0, air(0.8, 250, 1400, 0.5, 3), 1.6), *[(0.05 * i, rock(i % 5 + 1, 1.2 + 0.04 * (i % 4), 0.1, 200), 0.5, 0.5 * (-1) ** i) for i in range(12)]), wet=0.14, size=2.0)
add("gc_end", lambda: lay((0, air(1.8, 4200, 340, 0.08, 9), 1.8), (0.75, field("thud-2", 1.0, 0.4), 0.8), (0.75, low(0.35, 120, 60, 0.1), 1.8), (0.75, rock(2, 0.8, 0.3), 0.6), (1.05, drip(330, 0.07, 0.28), 0.7)), wet=0.2, size=2.4)
add("gc_best", lambda: lay((0, air(1.1, 260, 3400, 0.6, 5), 1.5), *[(0.13 * i, rock(i + 1, 0.9 + 0.12 * i, 0.2), 0.7, 0.3 * i - 0.45) for i in range(4)], *[(0.2 + 0.12 * i, drip(480 * 1.14 ** i), 0.6, 0.45 - 0.3 * i) for i in range(4)]), wet=0.2, size=2.2)
each("nc_x", lambda k: lay((0, field(f"draw-{k}", 1.6, 0.1), 0.8), (0.1, field(f"draw-{k}", 1.8, 0.1), 0.8), (0.1, play("marimba", "E5", 0.15), 0.6)), (1, 2, 3), wet=0.05)
each("nc_o", lambda k: lay((0, field(f"draw-{k}", 0.9, 0.24), 0.9), (0.14, play("marimba", "C5", 0.15), 0.6)), (1, 2, 3), wet=0.05)
add("nc_local", lambda: lay(*run("marimba", "C5 E5 G5", 0.07, 0.25)))
# Neon Arena (in C minor) is made of finished ones: glass, steel, sparks, and the hum of a tube
def tone_c(steps: float, sec: float = 1.0) -> np.ndarray:
    """The small bell again, ``steps`` semitones over C."""
    return chime(steps - 2, sec)


def tones_c(steps, gap: float, sec: float = 1.0, at: float = 0.0, wide: float = 0.5) -> list:
    return chimes([k - 2 for k in steps], gap, sec, at, wide)


def tube(sec: float, hz: float = 130.8, to: float | None = None, attack: float = 0.01, bright: float = 2600) -> np.ndarray:
    """Gas with current in it: a buzz at twice the mains, and its hiss."""
    n = int(sec * SR)
    f = np.geomspace(hz, to or hz, n)
    p = np.cumsum(f) / SR
    side = [band(2 * ((p * k + 0.3 * k) % 1) - 1, 90, bright) + 0.5 * band(noise(n, 7), 3000, 9000) * np.maximum(0, np.sin(TAU * p)) ** 4 for k in (1.0, 1.004)]
    return fade(np.stack(side, 1), attack, sec * 0.5) * 0.25


def sparks(k: int, speed: float = 1.0, sec: float = 0.2) -> np.ndarray:
    """Current that jumps, without the hum under it."""
    return band(ours("td_arc", k % 3, speed, sec), 1400)


def shards(k: int, speed: float = 1.0, sec: float | None = None, start: float = 0.0) -> np.ndarray:
    return ours("sh_glass", k % 3, speed, sec, start)


each("ne_shot", lambda k: lay((0, drive(glide(0.07, 3100 * k, 900 * k, 0.5), 2), 0.3), (0, air(0.07, 7000, 2400, 0.05, int(10 * k)), 0.8), (0, ours("mt_tock", int(3 * k) % 3, 1.7 * k, 0.05), 0.35), (0, sparks(int(5 * k), 1.5, 0.05), 0.25)), (1, 1.06, 0.94, 1.03), wet=0.02)
each("ne_tink", lambda k: lay((0, ours("wr_clink", 0, 2 ** (1 / 12), 0.3), 0.7), (0, ours("mt_rim", k, 1.1, 0.1), 0.6), (0, shards(k, 1.9, 0.12), 0.25)), (0, 1, 2), wet=0.05)
each("ne_clink", lambda k: lay((0, ours("sh_clang", k, 2.1, 0.16), 1), (0.004, ours("mt_rim", k, 0.8, 0.14), 0.4)), (0, 1, 2), wet=0.05)
each("ne_rail", lambda k: lay((0, ours("bk_metal", k, 0.62, 0.42), 1), (0, ours("tb_tick", k % 3, 1.2, 0.08), 0.3)), (0, 1, 2, 3), wet=0.14)
each("ne_bulb", lambda k: lay((0, ours("wr_pop", k, 0.85, 0.12), 0.8), (0, low(0.09, 420, 150, 0.03), 0.8), (0.004, shards(k, 1.6, 0.35), 0.6)), (0, 1, 2), wet=0.08)
each("ne_strike", lambda k: lay(*[(t, lay((0, ours("tb_tick", k, 2.6, 0.03), 0.5), (0.003, sparks(k + i, 1.2, 0.05), 0.5), (0.003, tube(0.05), 0.5)), g) for i, (t, g) in enumerate(((0, 0.8), (0.1 + 0.02 * k, 0.5), (0.2, 1.0)))]), (0, 1, 2), wet=0.06)
each("ne_catch", lambda k: lay((0, ours("tb_tick", k, 2.3, 0.04), 0.5), (0, sparks(k, 1.0, 0.1), 0.35), (0.01, tube(0.34, attack=0.004), 0.9), (0.015, tone_c(7 + 5 * (k == 1), 0.3), 0.3)), (0, 1, 2), wet=0.08)
each("ne_pop", lambda k: lay((0, low(0.13, 430 - 40 * k, 95, 0.045), 1), (0, ours("wr_pop", k % 3, 0.8, 0.1), 0.5), (0.003, shards(k, 1.18 + 0.07 * k, 0.5), 0.9), (0, air(0.2, 5000, 900, 0.05, k + 1), 0.45)), (0, 1, 2, 3), wet=0.08)
each("ne_smash", lambda k: lay((0, low(0.26, 260, 58, 0.09), 1.1), (0, ours("tb_crack", k, 0.8, 0.5), 0.6), (0.004, shards(k, 0.85, 1.0), 0.9), (0, ours("sh_clang", k, 0.75, 0.3), 0.35), (0, air(0.35, 4200, 400, 0.05, k + 4), 0.5)), (0, 1, 2), wet=0.14, size=0.8)
add("ne_burst", lambda: lay((0, ours("boom", 0, 0.8), 1.1), (0, low(0.9, 150, 31, 0.32), 1), (0, shards(0, 0.62, 2.2), 0.9, -0.5), (0.05, shards(1, 0.72, 2.0), 0.8, 0.5), (0.02, ours("tb_crack", 1, 0.55, 1.2), 0.6), (0, air(1.2, 3600, 180, 0.04, 8), 0.6), *tones_c((-12, -5, 3), 0.02, 1.8, 0.02)), wet=0.24, size=1.6)
each("ne_link", lambda k: lay((0, ours("wr_pop", k, 1.25, 0.07), 0.7), (0, low(0.06, 640, 230, 0.02), 0.6), (0.003, shards(k + 1, 1.9, 0.16), 0.5)), (0, 1, 2), wet=0.06)
each("ne_gem", lambda k: lay((0, tone_c(0, 0.36), 1), (0, ours("wr_clink", 0, 2 ** ((1 - 7) / 12), 0.2), 0.35), (0, ours("mt_tock", k, 1.5, 0.06), 0.3)), (0, 1, 2), wet=0.1)
add("ne_step", lambda: lay(*tones_c((0, 7, 12), 0.045, 0.7), (0.02, air(0.4, 1800, 6000, 0.4, 3), 0.2)), wet=0.16)
add("ne_bomb", lambda: lay((0, ours("boom", 0, 0.7), 1.2), (0, low(1.2, 130, 28, 0.42), 1.2), (0, sparks(0, 0.5, 0.7), 0.7, -0.4), (0.06, sparks(1, 0.45, 0.8), 0.6, 0.4), (0, tube(0.8, 65.4, attack=0.002, bright=1800), 1.1), (0, air(1.4, 7200, 210, 0.03, 5), 0.9), (0.12, shards(2, 0.7, 2.0), 0.5)), wet=0.24, size=1.8)
each("ne_empty", lambda k: lay((0, ours("tb_tick", k, 1.4, 0.1), 1), (0.07, ours("tb_tick", k + 1, 1.1, 0.12), 0.7), (0, ours("mt_rim", k, 0.6, 0.06), 0.2)), (0, 1), wet=0.03)
add("ne_lost", lambda: lay((0, ours("explode", 0, 0.8), 0.8), (0, low(0.7, 210, 38, 0.2), 1), (0, shards(0, 0.8, 1.9), 1, -0.3), (0.03, shards(2, 1.0, 1.5), 0.7, 0.4), (0, ours("tb_crack", 0, 0.75, 0.8), 0.6), (0.05, tube(1.3, 261.6, 39.2, 0.01, 1500), 0.9)), wet=0.2, size=1.4)
add("ne_back", lambda: lay((0, tube(0.62, 130.8, 523.3, 0.3, 3800), 0.6), (0, air(0.62, 500, 4600, 0.9, 6), 0.8), *[(0.09 * i, sparks(i, 1.3, 0.05), 0.3) for i in range(6)], *tones_c((0, 7, 12), 0.0, 1.0, 0.58)), wet=0.2, size=1.1)
add("ne_gift", lambda: lay(*tones_c((0, 3, 7, 12, 15), 0.07, 0.9), (0, ours("wr_clink", 0, 2 ** (1 / 12), 0.6), 0.3)), wet=0.2)
add("ne_best", lambda: lay(*tones_c((0, 3, 7, 12, 15, 19, 24), 0.075, 1.3), (0.3, tube(1.3, 130.8, attack=0.12), 0.35), (0.5, ours("wr_clink", 0, 2 ** (1 / 12), 0.8), 0.3), *tones_c((-12, -5, 3), 0.0, 1.8, 0.5)), wet=0.26, size=1.4)
each("ne_letter", lambda k: lay((0, ours("wr_clunk", k, 1.6, 0.12), 0.8), (0.03, sparks(k, 1.0, 0.09), 0.35), (0.14, sparks(k + 1, 1.2, 0.06), 0.3), (0.24, tube(1.0, 130.8, attack=0.008), 0.6), (0.24, tone_c(0, 1.3), 1), (0.24, tone_c(-12, 1.3), 0.5)), (0, 1), wet=0.24, size=1.2)
add("ne_sign", lambda: lay(*tones_c((-5, -2, 0, 2, 7, 12), 0.08, 1.8), (0.3, tube(1.6, 130.8, attack=0.3), 0.4), *[(0.4 + 0.02 * i, tone_c(k, 2.0), 0.4, p) for i, (k, p) in enumerate(((-12, 0), (-5, -0.5), (3, 0.5), (10, -0.3), (14, 0.3)))]), wet=0.28, size=1.6)
add("ne_off", lambda: lay((0, ours("sh_slam", 0, 1.0), 1), (0, ours("wr_clunk", 0, 0.8, 0.3), 0.8), (0, ours("bk_metal", 1, 0.5, 0.4), 0.25), (0.02, tube(0.95, 130.8, 32.7, 0.005, 1300), 1)), wet=0.32, size=1.9)
add("ne_on", lambda: lay((0, ours("wr_clunk", 1, 0.9, 0.3), 1), (0, ours("bk_metal", 2, 0.55, 0.4), 0.25), *[(0.12 + 0.13 * i, lay((0, ours("tb_tick", i % 3, 1.5 + 0.08 * i, 0.06), 0.7), (0.004, sparks(i, 1.1, 0.05), 0.25)), 1, -0.7 + 0.35 * i) for i in range(5)], (0.1, tube(1.3, 32.7, 130.8, 0.5, 1500), 0.8)), wet=0.28, size=1.7)
add("ne_wave", lambda: lay((0, tone_c(-5, 0.7), 0.7), (0.16, tone_c(0, 0.9), 1), (0.16, tone_c(-12, 0.9), 0.5), (0.1, tube(0.5, 130.8, attack=0.1), 0.25)), wet=0.2)
each("ne_drip", lambda k: lay((0, ours("lm_plink", k, 0.9), 1), (0.24, ours("sh_drip", k, 1.2, 0.5), 0.4)), (0, 1, 2), wet=0.4, size=1.4)
each("ne_buzz", lambda s: lay(*[(float(t), lay((0, ours("tb_tick", i % 3, 2.2, 0.04), 0.5), (0, sparks(i + s, 1.0, 0.09), 0.4), (0.004, tube(d + 0.03, attack=0.003), 1)), 1) for i, (t, d) in enumerate(zip(np.cumsum(np.random.default_rng(s).uniform(0.08, 0.3, 7)), (0.04, 0.08, 0.03, 0.4, 0.06, 0.12, 0.03), strict=True))]), (1, 2, 3), wet=0.2)
each("ne_can", lambda s: lay(*[(float(t), ours("sh_clang", i % 3, float(1.75 + 0.1 * np.sin(i * 2.4)), 0.13), float((1 - t / 2) * (0.5 + 0.5 * (i % 2))), float(-0.6 + 0.6 * t)) for i, t in enumerate(np.cumsum(np.random.default_rng(s).uniform(0.06, 0.2, 12)))], (0, air(1.8, 500, 1400, 0.4, s), 0.25)), (1, 2), wet=0.2)
each("ne_ball", lambda s: lay((0, band(ours("nh_rumble", 0, 0.7, 1.9), 40, 900), 0.8), (0, air(1.95, 180, 600, 0.85, s), 0.7), (1.86, ours("drop", s, 1.0, 0.2), 1), *[(float(1.86 + 0.6 * x ** 2), ours("mt_tock" if i % 3 else "drop", i % 3, float(0.42 + 0.3 * x), 0.2), float(1 - 0.6 * x), float(np.sin(i * 2.1))) for i, x in enumerate(np.random.default_rng(s).uniform(0, 1, 13))]), (1, 2), wet=0.4, size=2.0)
each("ne_coin", lambda k: ours("coin", k, 0.9), (0, 1), wet=0.2)
each("ne_cards", lambda s: lay((0, air(1.8, 350, 1300, 0.45, s), 0.5), *[(float(1.6 * x), ours("pt_flip", i % 4, float(0.9 + 0.5 * ((i * 0.37) % 1))), float(0.3 + 0.7 * np.sin(np.pi * x)), float(1.6 * x - 0.8)) for i, x in enumerate(np.sort(np.random.default_rng(s).uniform(0, 1, 18)))]), (1, 2), wet=0.12)
# Ember Depths (in C minor) is made of finished ones: stone and water underfoot, steel, wood and shell, coins, and fire
def crackle(count: int, sec: float, seed: int, late: float = 1.0) -> list:
    """Embers spitting."""
    rng = np.random.default_rng(seed)
    return [(float(sec * rng.uniform() ** late), band(ours("tb_crack", i % 3, float(rng.uniform(2.2, 3.6)), 0.03), 900), float(rng.uniform(0.15, 0.6)), float(rng.uniform(-0.7, 0.7))) for i in range(count)]


def rubble(count: int, sec: float, seed: int, big: float = 0.8) -> list:
    """Stones that come down after the rest."""
    rng = np.random.default_rng(seed)
    return [(float(sec * rng.uniform() ** 1.4), ours(("lm_pebble", "lm_grit", "mt_land")[i % 3], i % 3, float(big * rng.uniform(0.7, 1.3)), 0.3), float(rng.uniform(0.2, 0.7)), float(rng.uniform(-0.8, 0.8))) for i in range(count)]


each("ed_step_stone", lambda k: lay((0, ours("lm_step_stone", k, 0.9), 1), (0.004, ours("lm_grit", k % 3, 1.3, 0.12), 0.2), (0, low(0.07, 120, 60, 0.03), 0.4)), (0, 1, 2, 3, 4, 5), wet=0.12, size=0.9)
each("ed_step_clay", lambda k: lay((0, ours("lm_step_brick", k, 0.86), 1), (0, ours("lm_step_earth", k, 0.9, 0.2), 0.5)), (0, 1, 2, 3, 4), wet=0.06)
each("ed_step_water", lambda k: lay((0, ours("lm_step_water", 2 * (k % 2), 0.86 + 0.05 * k), 1), (0.05, ours("lm_step_wet", k % 3, 0.9), 0.4), *drips(3, 0.4, 20 + k)), (0, 1, 2, 3), wet=0.16, size=1.2)
each("ed_step_rock", lambda k: lay((0, ours("lm_step_rock", k, 0.84), 1), (0.01, ours("lm_pebble", k % 3, 1.6, 0.14), 0.25), (0, low(0.08, 110, 52, 0.035), 0.5)), (0, 1, 2, 3), wet=0.12, size=1)
each("ed_leather", lambda k: lay((0, ours("wr_creak", k, 1.9, 0.14), 0.7), (0.02, ours("flap", k, 0.8, 0.12), 0.5)), (0, 1, 2), wet=0.02)
each("ed_mail", lambda s: lay(*[(0.022 * i, ours("wr_clink", 0, 1.7 + 0.21 * ((i * 5 + s) % 7), 0.05), 0.7 - 0.08 * i, 0.3 * (-1) ** i) for i in range(6)]), (0, 1, 2, 3), wet=0.03)
each("ed_plate", lambda k: lay((0, ours("sh_clang", k, 2.0, 0.07), 0.8), (0.035, ours("bk_metal", k, 1.1, 0.06), 0.4), (0.05, ours("wr_creak", k, 1.5, 0.08), 0.25)), (0, 1, 2), wet=0.04)
each("ed_bump", lambda k: lay((0, ours("lm_bump", k, 0.95), 1), (0, low(0.12, 130, 55, 0.05), 0.7), (0.05, ours("wr_clink", 0, 1.4 + 0.1 * k, 0.09), 0.18)), (0, 1, 2), wet=0.08)
each("ed_creak", lambda k: ours("wr_creak", k, 1.25, 0.3), (0, 1, 2), wet=0.05)
each("ed_patter", lambda s: lay(*[(0.03 * i, ours("tb_tick", (i + s) % 3, 2.1 + 0.2 * ((i * 3 + s) % 4), 0.03), 0.9 - 0.1 * i, 0.25 * (-1) ** i) for i in range(6)]), (0, 1, 2), wet=0.08)
each("ed_slap", lambda k: lay((0, ours("mt_slap", 0, 0.8 * k, 0.14), 0.7), (0, ours("lm_step_wet", int(3 * k) % 3, 0.8 * k, 0.16), 0.8)), (1.0, 1.12, 0.9), wet=0.07)
each("ed_stave", lambda k: lay((0, ours("wr_clunk", k, 0.95, 0.14), 1), (0.02, ours("wr_creak", k, 1.2, 0.12), 0.3)), (0, 1, 2), wet=0.08)
each("ed_tread", lambda k: lay((0, low(0.32, 92, 36, 0.12), 1.3), (0, ours("sh_step_stone", k, 0.5, 0.4), 0.9), (0.03, ours("lm_grit", k, 0.8, 0.25), 0.35), *rubble(4, 0.5, 30 + k, 1.3)), (0, 1, 2), wet=0.16, size=1.1)
each("ed_robe", lambda k: lay((0, ours("lm_rustle", k, 0.9, 0.3), 0.8), (0, ours("flap", k, 0.6, 0.25), 0.6)), (0, 1), wet=0.08)
each("ed_swing", lambda k: lay((0, ours("lm_swish", k, 1.35), 1), (0.01, band(ours("slice", k % 3, 1.3, 0.16), 2400), 0.3)), (0, 1, 2, 3), wet=0.03)
each("ed_swing_big", lambda k: lay((0, ours("lm_swish", k, 0.85), 1), (0, air(0.24, 320, 1300, 0.5, k + 3), 0.8)), (0, 1, 2, 3), wet=0.04)
each("ed_cut", lambda k: lay((0, ours("slice", k, 1.1, 0.18), 0.8), (0, ours("sh_clang", k, 1.35, 0.12), 0.35), (0.004, ours("sh_thud", k, 1.1, 0.14), 0.9), (0, low(0.1, 190, 70, 0.04), 0.7)), (0, 1, 2), wet=0.07)
each("ed_chop", lambda k: lay((0, ours("wr_clunk", k, 0.72, 0.2), 0.9), (0, ours("sh_thud", k, 0.8, 0.2), 1), (0, ours("sh_clang", k, 0.95, 0.12), 0.35), (0, low(0.16, 150, 48, 0.06), 1)), (0, 1, 2), wet=0.08)
each("ed_bash", lambda k: lay((0, low(0.24, 130, 38, 0.09), 1.2), (0, ours("sh_thud", k, 0.62, 0.26), 1), (0, ours("bk_metal", k, 0.55, 0.2), 0.5), (0.02, ours("tb_crack", k, 0.8, 0.2), 0.3)), (0, 1, 2), wet=0.1)
each("ed_glass", lambda k: lay((0, ours("slice", k, 1.4, 0.14), 0.6), (0, tone_c((12, 15, 19)[k], 0.7), 0.7), (0.003, shards(k, 1.7, 0.25), 0.35), (0, ours("sh_thud", k, 1.2, 0.1), 0.6)), (0, 1, 2), wet=0.14)
each("ed_soft", lambda k: lay((0, ours("lm_step_wet", k, 0.62, 0.22), 1), (0, low(0.12, 210, 80, 0.045), 0.8), (0.01, ours("mt_slap", 0, 0.7 + 0.08 * k, 0.12), 0.5)), (0, 1, 2), wet=0.05)
each("ed_shell", lambda k: lay((0, ours("tb_crack", k, 1.25, 0.14), 0.8), (0, ours("wr_clunk", k, 1.5, 0.1), 0.8), (0.02, ours("tb_tick", k, 1.2, 0.05), 0.3)), (0, 1, 2), wet=0.06)
each("ed_wood", lambda k: lay((0, ours("wr_clunk", k, 0.8, 0.22), 1), (0, ours("tb_drop", k, 1.0, 0.2), 0.2), (0.01, ours("wr_creak", k, 1.5, 0.15), 0.35), (0, low(0.1, 170, 80, 0.04), 0.6)), (0, 1, 2), wet=0.07)
each("ed_cloth", lambda k: lay((0, ours("flap", k, 0.7, 0.2), 1), (0, ours("sh_thud", k, 0.9, 0.14), 0.7)), (0, 1, 2), wet=0.05)
each("ed_iron", lambda k: lay((0, ours("sh_clang", k, 0.8, 0.7), 1), (0, ours("bk_metal", k, 0.6, 0.5), 0.5), (0, low(0.14, 170, 60, 0.05), 0.6)), (0, 1, 2), wet=0.16, size=0.9)
each("ed_crit", lambda k: lay((0, ours("sh_clang", k, 1.15, 0.5), 0.8), (0, ours("sh_thud", k, 0.7, 0.25), 1), (0, low(0.26, 170, 38, 0.1), 1.1), (0, tone_c(12, 0.6), 0.35), (0, ours("slice", k, 0.9, 0.2), 0.5)), (0, 1, 2), wet=0.12)
each("ed_hurt", lambda k: lay((0, ours("sh_thud", k, 0.72, 0.24), 1.1), (0, ours("flap", k, 0.75, 0.2), 0.7), (0, low(0.22, 165, 44, 0.08), 1), (0.03, ours("wr_clink", 0, 1.2, 0.12), 0.12)), (0, 1, 2), wet=0.06)
each("ed_ring", lambda k: lay((0, ours("sh_clang", k, 1.7, 0.35), 1), (0, ours("wr_clink", 0, 1.3, 0.2), 0.3)), (0, 1, 2), wet=0.1)
each("ed_gone", lambda k: lay((0, ours("sh_dissolve", k, 1.25, 0.7), 1), (0, low(0.2, 190, 55, 0.08), 0.6), *crackle(8, 0.6, 40 + k)), (0, 1), wet=0.12)
add("ed_warden_down", lambda: lay((0, ours("sk_crash", 0, 0.85), 0.9), (0, low(1.0, 120, 28, 0.35), 1.2), *[(0.12 + 0.17 * i, ours("sh_clang", i % 3, 0.7 + 0.13 * i, 0.5), 0.8 - 0.1 * i, 0.5 * (-1) ** i) for i in range(6)], *rubble(10, 1.4, 50), *tones_c((-12, -5, 3), 0.02, 2.0, 0.5)), wet=0.24, size=1.6)
add("ed_eater_down", lambda: lay((0, ours("boom", 0, 0.75), 1), (0, low(1.4, 110, 26, 0.5), 1.2), (0.1, ours("sh_kindle", 0, 0.7), 0.9), (0.15, air(1.6, 260, 4200, 0.5, 9), 0.8), *crackle(26, 1.8, 51), *tones_c((-12, -5, 0, 4, 7, 12, 16), 0.09, 2.0, 0.45)), wet=0.24, size=1.7)
each("ed_bolt_hit", lambda k: lay((0, ours("td_arc", k, 0.9, 0.3), 0.6), (0, ours("sh_thud", k, 0.95, 0.2), 0.9), (0, low(0.18, 260, 60, 0.07), 0.8), (0.01, tone_c(3, 0.4), 0.25)), (0, 1, 2), wet=0.12)
add("ed_blast", lambda: lay((0, ours("boom", 0, 0.9), 1.1), (0, low(0.8, 140, 30, 0.28), 1.2), (0, ours("tb_crack", 0, 0.5, 0.8), 0.6), (0.02, ours("wr_clunk", 0, 0.6, 0.4), 0.5), (0.05, air(0.9, 2600, 200, 0.05, 4), 0.7), *rubble(9, 1.0, 52)), wet=0.2, size=1.3)
add("ed_fire", lambda: lay((0, ours("sh_kindle", 0, 0.75), 1), (0, air(1.0, 240, 2600, 0.25, 5), 1), (0, low(0.6, 120, 40, 0.25), 0.8), *crackle(24, 1.0, 53)), wet=0.14, size=1.1)
add("ed_flare", lambda: lay((0, ours("sh_kindle", 0, 1.15, 0.8), 0.8), (0, air(0.8, 260, 1600, 0.35, 6), 0.7), *crackle(10, 0.8, 54)), wet=0.14, size=1)
each("ed_hiss", lambda s: lay((0, air(1.4, 2600, 4800, 0.2, s), 0.8), (0, air(1.2, 620, 420, 0.2, s + 3), 0.4), *crackle(5, 1.2, 55 + s)), (1, 2), wet=0.16, size=1.1)
add("ed_oil", lambda: lay((0, ours("lm_fill", 0, 1.1), 1), (0.12, ours("lm_cask", 0, 1.05), 0.8), (0.42, ours("sh_kindle", 0, 1.3, 0.5), 0.4), (0.42, tone_c(7, 0.6), 0.25)), wet=0.06)
add("ed_out", lambda: lay((0, ours("lm_out", 0, 1.0), 1), (0, low(0.5, 140, 45, 0.2), 0.6)), wet=0.16, size=1.1)
each("ed_low", lambda k: lay((0, ours("sh_snuff", k, 1.2, 0.3), 0.8), (0.02, tone_c(-5, 0.5), 0.5), (0.16, tone_c(-9, 0.7), 0.5)), (0, 1), wet=0.12)
each("ed_gold", lambda k: lay((0, ours("coin", k, 0.95), 1), *[(0.045 * i, ours("wr_clink", 0, 1.35 + 0.17 * ((i * 3 + k) % 5), 0.12), 0.55 - 0.07 * i, 0.4 * (-1) ** i) for i in range(5)]), (0, 1, 2), wet=0.07)
each("ed_bottle", lambda k: lay((0, ours("wr_clink", 0, 1.0 + 0.09 * k, 0.4), 1), (0.05, ours("sh_drip", k, 1.4, 0.16), 0.4), (0.09, ours("mt_rim", k, 1.2, 0.1), 0.3)), (0, 1, 2), wet=0.06)
each("ed_scroll", lambda k: lay((0, ours("sh_paper", k, 0.95), 1), (0.1, ours("pt_flip", k, 0.8), 0.5)), (0, 1), wet=0.03)
each("ed_take_steel", lambda k: lay((0, ours("slice", k, 0.8, 0.35), 0.7), (0.05, ours("sh_clang", k, 1.5, 0.45), 0.8)), (0, 1), wet=0.1)
each("ed_take_armour", lambda k: lay((0, ours("flap", k, 0.75, 0.22), 0.8), (0.09, ours("wr_creak", k, 1.3, 0.2), 0.5), (0.16, ours("sh_clang", k, 1.8, 0.14), 0.4), (0.24, ours("sh_thud", k, 1.1, 0.14), 0.6)), (0, 1), wet=0.06)
add("ed_chest", lambda: lay((0, ours("wr_clunk", 1, 1.0, 0.16), 0.8), (0.08, ours("sh_creak", 1, 0.9, 0.5), 0.9), (0.48, ours("wr_clunk", 0, 0.7, 0.3), 1), (0.5, ours("coin", 0, 0.8), 0.5), (0.56, ours("coin", 1, 0.95), 0.4, 0.3)), wet=0.12)
each("ed_drop", lambda k: lay((0, ours("drop", k, 0.9), 0.9), (0.03, ours("lm_grit", k, 1.2, 0.14), 0.3)), (0, 1, 2), wet=0.08)
add("ed_drink", lambda: lay((0, ours("wr_pop", 0, 0.9, 0.1), 0.6), (0.1, ours("dl_drink", 0, 0.95), 1)), wet=0.05)
add("ed_heal", lambda: lay(*tones_c((0, 3, 7, 12), 0.07, 1.1), (0, air(0.7, 700, 3200, 0.5, 7), 0.25)), wet=0.18)
add("ed_clarity", lambda: lay(*tones_c((7, 14, 19, 24), 0.09, 1.4), (0, ours("lm_shimmer", 0, 1.0), 0.3)), wet=0.28, size=1.4)
add("ed_map", lambda: lay((0, ours("sh_paper", 0, 0.9), 0.5), *tones_c((0, 7, 10, 14), 0.08, 1.2, 0.12), (0.1, ours("lm_shimmer", 0, 1.0), 0.3)), wet=0.24, size=1.2)
add("ed_down", lambda: lay(*[(0.17 * i, ours("lm_step_stone", i, 0.86 - 0.04 * i), 0.9 - 0.13 * i) for i in range(5)], (0.1, air(1.3, 900, 160, 0.4, 8), 0.6), (0.2, low(0.9, 90, 38, 0.35), 0.5), (0.1, tone_c(-12, 1.6), 0.3)), wet=0.3, size=1.8)
add("ed_arrive", lambda: lay((0, ours("lm_slab", 0, 0.9, 1.0), 0.8), (0.5, ours("sh_step_stone", 1, 0.7, 0.3), 0.6), (0.3, tone_c(-12, 1.6), 0.4), (0.3, tone_c(-5, 1.6), 0.3)), wet=0.24, size=1.6)
add("ed_best", lambda: lay(*tones_c((0, 3, 7, 12, 19), 0.09, 1.3), (0, ours("sh_kindle", 0, 1.1), 0.5), (0.3, ours("wr_clink", 0, 2 ** (1 / 12), 0.7), 0.3), *tones_c((-12, -5), 0.0, 1.7, 0.5)), wet=0.24, size=1.4)
add("ed_won", lambda: lay(*tones_c((-12, -5, 0, 4, 7, 12, 16, 19, 24), 0.09, 2.0), (0.1, air(1.4, 500, 5200, 0.6, 9), 0.4), (0.7, ours("sh_kindle", 0, 0.9), 0.4)), wet=0.26, size=1.6)
each("ed_drip", lambda k: lay((0, ours("lm_plink", k, 0.94), 1), (0.22, ours("sh_drip", k, 1.0, 0.5), 0.35)), (0, 1, 2), wet=0.45, size=2.2)
each("ed_slab", lambda k: lay((0, band(ours("lm_slab", 0, k, 1.8), 0, 1600), 1), (0.2, ours("lm_pebble", 1, 0.9), 0.2)), (0.75, 0.9), wet=0.4, size=2.2)
each("ed_chain", lambda k: ours("lm_chain", k, 0.92), (0, 1), wet=0.3, size=1.8)
add("ed_door", lambda: lay((0, band(ours("sh_creak", 0, 0.6), 0, 2200), 0.6), (0.8, band(ours("sh_slam", 0, 0.75), 0, 1400), 1)), wet=0.45, size=2.4)
each("ed_crack", lambda k: lay((0, ours("tb_crack", k, 0.72, 0.6), 1), (0.01, ours("lm_pebble", k, 1.0), 0.4), *crackle(6, 0.8, 60 + k)), (0, 1, 2), wet=0.24, size=1.4)
each("ed_groan", lambda k: ours("lm_groan", k, 0.72), (0, 1, 2), wet=0.36, size=2.2)
each("ed_scurry", lambda k: ours("lm_scurry", 0, k), (1.0, 1.12), wet=0.12, size=0.9)
each("ed_wings", lambda k: ours("lm_wings", k, 1.1), (0, 1, 2), wet=0.2, size=1.2)
each("ed_fish", lambda k: ours("tb_fish", k, 0.95), (0, 1, 2), wet=0.2, size=1.4)
each("ed_gulp", lambda k: lay((0, ours("lm_fill", 0, 0.62 * k, 1.1), 1), *drips(8, 1.2, int(70 * k))), (1.0, 1.15), wet=0.28, size=1.6)
each("pr_jump", lambda k: lay((0, glide(0.12, 380 * k, 800 * k, 0.8), 0.7), (0, field("cloth-3", 1.8, 0.1), 0.4)), (1, 1.08), wet=0.04)
each("pr_land", lambda k: lay((0, field(f"thud-{k}", 1.3, 0.1), 1), (0, low(0.08, 140, 70, 0.03), 0.6)), (1, 2, 3), wet=0.03)
add("pr_pad", lambda: boing(190, 0.3), wet=0.05)
add("pr_flip", lambda: lay((0, air(0.22, 600, 4200, 0.5), 1), (0.03, play("harp", "C5", 0.3), 0.5), (0.08, play("harp", "G5", 0.3), 0.5)))
add("pr_cp", lambda: lay(*run("glock", "G6 C7", 0.08, 0.5)))
add("pr_perfect", lambda: lay(*run("glock", "C6 E6 G6 C7", 0.05, 0.6), (0.1, hit("Triangle3-Hit_v1", 0.5), 0.3)), wet=0.15)
add("pr_die", lambda: lay((0, field("mine-4", 0.8), 0.9), (0, low(0.3, 220, 45, 0.12), 1), *glass(10, 0.3, 8)), wet=0.1)
each("rb_ring", lambda n: lay((0, play("glock", n, 0.4), 1), (0, hit("Triangle6-HitM_v1", 0.3), 0.3)), scale("A6 C#7 E7"), wet=0.12)
add("rb_gate", lambda: lay((0, field("draw-2", 0.7, 0.4), 0.8), *run("glock", "A5 E6 A6", 0.07, 0.6)), wet=0.14)
add("rb_spring", lambda: boing(170, 0.4), wet=0.05)
add("rb_flag", lambda: lay((0, field("cloth-1", 1.2, 0.3), 1), *run("glock", "C#6 E6 A6", 0.07, 0.5)))
each("rb_pop", lambda k: lay((0, low(0.1, 440, 130, 0.03), 1), (0, field(f"flesh-{k}", 1.4, 0.08), 0.4)), (1, 2), wet=0.05)
each("rd_beat", lambda k: hit("BDrumNewhit_v3", 0.22, 1.0), (1,), wet=0.02)
add("rd_go", lambda: lay(*run("marimba", "D5 A5", 0.08, 0.25)))
each("rd_pick", lambda s: lay(*run("glock", s, 0.05, 0.35)), ("D6 A6", "F6 C7"), wet=0.12)
# the maze and the haunted town, again
add("lm_light", lambda: lay((0, air(0.35, 500, 3800, 0.25), 0.9), (0.05, field("fire-1", 1.2, 0.6), 0.5), (0.1, play("harp", "D5", 0.8), 0.6)), wet=0.16)
add("lm_fill", lambda: lay(*[(0.1 * i, low(0.09, 240 + 45 * i, 420 + 60 * i, 0.04), 1) for i in range(5)], (0.5, play("glock", "D6", 0.6, 0.5), 0.5)), wet=0.14)
add("lm_cask", lambda: lay((0, field("knock-4", 0.6), 1), (0.05, field("creak-3", 1.3, 0.25), 0.4), (0.2, low(0.2, 200, 420, 0.08), 0.5)), wet=0.18, size=1)
add("lm_low", lambda: lay((0, play("cello_pizz", "D3", 0.4), 1), (0.3, play("cello_pizz", "C#3", 0.5), 1), (0, air(0.4, 1200, 300, 0.1), 0.4)), wet=0.18, size=1)
each("lm_pebble", lambda k: lay(*[(0.11 * i * 0.9 ** i, field(f"step-rock-{1 + (i + k) % 6}", 2.2, 0.06), 1 - 0.17 * i, 0.2 * i - 0.4) for i in range(5)]), (0, 2, 4), wet=0.4, size=1.8)
each("lm_grit", lambda k: field(f"step-sand-{k}", 1.4, 0.15), (1, 2, 3), wet=0.15)
each("lm_groan", lambda k: field(f"creak-{k}", 0.4), (1, 2, 3), wet=0.35, size=2)
each("lm_plink", lambda k: low(0.05, 900 * k, 1500 * k, 0.02), (1, 1.2, 0.85), wet=0.55, size=2)
add("lm_shimmer", lambda: lay(*run("glock", "A6 D7 F#7", 0.09, 0.8, 0.5), (0, hit("BellTree_Stroke1", 1), 0.3)), wet=0.3, size=1.8)
each("lm_rustle", lambda k: field(f"step-forest-{k}", 1.1, 0.4), (1, 2), wet=0.12)
each("lm_wings", lambda k: lay(*[(0.08 * i, field(f"cloth-{1 + (k + i) % 4}", 1.9, 0.09), 1 - 0.12 * i, 0.25 * i - 0.7) for i in range(6)]), (0, 1, 2), wet=0.25, size=1.6)
add("lm_scurry", lambda: lay(*[(0.055 * i, field(f"step-dirt-{1 + i % 8}", 2.2, 0.05), 1, 0.15 * i - 0.6) for i in range(9)]), wet=0.2, size=1.2)
add("sh_bolt", lambda: lay((0, air(0.22, 5200, 700, 0.1), 0.8), (0, play("harp", "D5", 0.2), 0.7), (0, low(0.12, 300, 90, 0.04), 0.7)), lambda: lay((0, air(0.22, 5200, 700, 0.1, 2), 0.8), (0, play("harp", "F5", 0.2), 0.7), (0, low(0.12, 300, 90, 0.04), 0.7)), wet=0.05)
add("sh_beam", lambda: lay((0, air(0.8, 4200, 1200, 0.1), 1), *run("harp", "D4 A4 D5 F5 A5 D6", 0.03, 0.6), (0, low(0.5, 130, 45, 0.2), 0.9)), wet=0.14)
each("sh_orb", lambda n: lay((0, play("glock", n, 0.5), 1), (0, play("harp", n, 0.4, 0.6, -12), 0.6)), scale("D6 F6 A6"), wet=0.18)
each("sh_mote", lambda n: play("glock", n, 0.2, 0.5), scale("D7 F7 A7"), wet=0.12)
each("sh_crumble", lambda s: lay(*many("mine", 9, 0.45, 0.6, 1.4, s, 0.2)), (1, 2), wet=0.1)
each("sh_dissolve", lambda s: lay((0, air(0.4, 1500, 6000, 0.3, s), 0.8), *glass(8, 0.3, s, 100, 114)), (1, 2), wet=0.15)
add("sh_warn", lambda: lay(*[(0.13 * i, play("violins_spic", n, 0.12, 0.95), 1) for i, n in enumerate(("D5", "Ab5", "D5"))]))
add("sk_go", lambda: lay((0, field("clang-2", 1.4, 0.06), 1), (0, field("knock-2", 1.2, 0.06), 0.8)), wet=0.03)
# Astro Drift (in E minor) is made of finished ones: stone, ice, iron and glass, brass plates, and gas
def tone_e(steps: float, sec: float = 1.0) -> np.ndarray:
    """The small bell once more, ``steps`` semitones over the E in the middle."""
    return chime(steps - 10, sec)


def tones_e(steps, gap: float, sec: float = 1.0, at: float = 0.0, wide: float = 0.5) -> list:
    return chimes([k - 10 for k in steps], gap, sec, at, wide)


def debris(name: str, takes: int, count: int, sec: float, seed: int, lo: float, hi: float, cut: float = 0.14, late: float = 1.7) -> list:
    """What comes off, and patters on the hull."""
    rng = np.random.default_rng(seed)
    return [(float(0.012 + sec * t), ours(name, i % takes, float(rng.uniform(lo, hi)), cut), float(rng.uniform(0.2, 0.75)) * float(1 - 0.7 * t), float(rng.uniform(-0.8, 0.8))) for i, t in enumerate(np.sort(rng.uniform(0, 1, count) ** late))]


each("ad_fire", lambda k: lay((0, drive(glide(0.1, 2300 * k, 480 * k, 0.45), 2.2), 0.42), (0, ours("bk_laser", int(9 * k) % 2, 1.7 * k, 0.1), 0.5), (0, air(0.08, 6500, 1800, 0.05, int(10 * k)), 0.7), (0, low(0.05, 260, 110, 0.02), 0.35)), (1, 1.05, 0.95, 1.02), wet=0.04)
each("ad_kick", lambda k: lay((0, ours("sh_thud", k, 1.15, 0.2), 1), (0, air(0.34, 1700, 300, 0.1, k + 1), 0.8), (0, ours("ed_flare", 0, 0.6, 0.3), 0.25)), (0, 1), wet=0.03)
each("ad_near", lambda k: lay((0, air(0.6, 170, 95, 0.45, k), 1.6), (0.03, ours("hd_near", k, 0.55), 0.35), (0, ours("sh_crumble", k % 2, 0.7, 0.55), 0.35)), (0, 1, 2), wet=0.05)
add("ad_jump", lambda: lay((0, glide(0.52, 165, 1319, 1.7, 0.02), 0.6), (0, glide(0.52, 247, 1978, 1.7, 0.02), 0.25), (0, air(0.54, 260, 6400, 0.92, 3), 1.1), (0, fade(ours("lm_crystal", 0, 0.9, 0.52)[::-1], 0.3, 0.01), 0.7), (0.5, ours("td_arc", 1, 1.6, 0.06), 0.4)), wet=0.16, size=1.1)
add("ad_arrive", lambda: lay((0, ours("bk_tough", 0, 0.8, 0.3), 1), (0, low(0.24, 180, 52, 0.09), 1), (0, air(0.55, 6400, 420, 0.04, 6), 0.8), *tones_e((0, 7, 12), 0.012, 1.0), (0, ours("sh_dissolve", 0, 1.1, 0.9), 0.3)), wet=0.22, size=1.3)
add("ad_ready", lambda: lay((0, tone_e(0, 0.4), 0.7, -0.3), (0.07, tone_e(7, 0.5), 0.9, 0.3)), wet=0.1)
each("ad_wait", lambda k: lay((0, ours("tb_tick", k, 1.3, 0.1), 1), (0.07, ours("tb_tick", k + 1, 1.0, 0.12), 0.7), (0, ours("bk_metal", k, 0.55, 0.08), 0.25)), (0, 1), wet=0.03)
add("ad_lost", lambda: lay((0, ours("nh_crash", 1, 0.8, 1.9), 1), (0, ours("explode", 0, 0.75), 0.8), (0, low(0.8, 190, 34, 0.24), 0.9), *debris("bk_metal", 4, 16, 1.2, 3, 0.4, 1.0, 0.3), (0.05, ours("sh_glass", 2, 0.9, 1.4), 0.4, 0.3), (0.3, glide(1.3, 659, 165, 0.8, 0.012), 0.22)), wet=0.22, size=1.6)
add("ad_back", lambda: lay((0, air(0.2, 600, 4300, 0.85, 4), 1.0), (0.16, ours("sh_thud", 1, 1.1, 0.25), 0.8), (0.17, air(0.45, 2600, 500, 0.06, 5), 0.4), *tones_e((0, 7, 12), 0.0, 1.0, 0.16)), wet=0.2, size=1.1)
# (five kinds of rock: each cracks, thumps and falls to pieces in its own way)
each("ad_stone", lambda k: lay((0, ours("bk_brick", k, 0.8), 1), (0, low(0.2, 170, 62, 0.07), 0.9), (0, ours("ed_step_rock", k, 0.8, 0.5), 0.6), *debris("lm_pebble", 3, 9, 0.35, k, 0.6, 1.3, 0.2), (0, air(0.4, 1800, 350, 0.05, k), 0.3)), (0, 1, 2), wet=0.12, size=0.9)
each("ad_ice", lambda k: lay((0, ours("tb_ice", k, 1.15, 0.9), 0.9), (0, low(0.18, 210, 80, 0.06), 0.8), (0, ours("tb_crack", k, 1.0, 0.4), 0.6), *debris("sh_glass", 3, 8, 0.4, 7 + k, 1.1, 2.0, 0.2)), (0, 1, 2), wet=0.18, size=1.1)
each("ad_basalt", lambda k: lay((0, ours("bk_tough", k, 0.75), 1), (0, ours("ed_crack", k, 0.7, 0.8), 0.7), (0, low(0.26, 130, 44, 0.09), 0.8), (0.03, ours("ed_hiss", k % 2, 1.1, 0.9), 0.4), *debris("ed_step_rock", 4, 7, 0.4, 17 + k, 0.45, 0.8, 0.25)), (0, 1, 2), wet=0.12, size=1)
each("ad_moss", lambda k: lay((0, ours("ed_wood", k, 0.9), 0.9), (0, ours("ed_shell", k, 0.8), 0.9), (0, low(0.22, 260, 123, 0.09), 0.8), (0.03, low(0.2, 420, 196, 0.07), 0.35), *debris("ed_shell", 3, 8, 0.4, 27 + k, 1.3, 2.4, 0.12), (0, air(0.35, 1500, 420, 0.06, k + 3), 0.3)), (0, 1, 2), wet=0.24, size=1.4)
each("ad_iron", lambda k: lay((0, ours("ed_iron", k, 0.62), 0.9), (0, ours("sh_clang", k, 0.6, 0.6), 0.5), (0, low(0.22, 190, 70, 0.08), 0.9), *debris("bk_metal", 4, 7, 0.4, 37 + k, 0.7, 1.4, 0.16), (0, air(0.3, 2400, 600, 0.05, k + 6), 0.25)), (0, 1, 2), wet=0.18, size=1.2)
each("ad_heart", lambda k: lay((0, tone_e(0, 1.0), 1), (0, ours("wr_clink", 0, 2 ** (-14 / 12), 0.35), 0.35), (0, ours("mt_tock", k, 1.4, 0.08), 0.25), (0.02, tone_e(12, 0.6), 0.2, 0.4)), (0, 1, 2), wet=0.24, size=1.3)
add("ad_come", lambda: lay((0, glide(0.62, 1319, 330, 0.7, 0.03), 0.8), (0, air(0.6, 5200, 700, 0.1, 8), 0.8), (0, ours("td_arc", 2, 0.8, 0.2), 0.4)), wet=0.24, size=1.4)
each("ad_efire", lambda k: lay((0, drive(glide(0.24, 494 * k, 165 * k, 0.8), 2.5), 0.45), (0, ours("ed_shell", int(3 * k) % 3, 1.1, 0.15), 0.6), (0, low(0.14, 260 * k, 110, 0.06), 0.6)), (1, 1.07), wet=0.1)
each("ad_dart", lambda k: lay((0, drive(glide(0.17, 1700 * k, 390 * k, 0.6), 3), 0.45), (0, ours("bk_laser", 1, 1.25 * k, 0.18), 0.6), (0, air(0.12, 7000, 2200, 0.05, int(12 * k)), 0.5)), (1, 1.08), wet=0.08)
each("ad_wreck", lambda k: lay((0, ours("explode", 0, 1.0), 0.8), (0, ours("sk_crash", k, 1.2, 1.1), 0.5), (0, ours("sh_clang", k, 0.55, 0.65), 0.6), *debris("bk_metal", 4, 14, 0.9, 47 + k, 0.45, 1.1, 0.26), (0.02, ours("sh_glass", k, 0.9, 1.2), 0.45), (0.04, glide(0.7, 659, 165, 0.7, 0.05), 0.35)), (0, 1), wet=0.2, size=1.3)
add("ad_beat1", lambda: lay((0, ours("heartbeat", 0, 1.0, 0.3), 1), (0, low(0.24, 124, 82.4, 0.12), 0.8)), wet=0.05)
add("ad_beat2", lambda: lay((0, ours("heartbeat", 0, 0.944, 0.3), 1), (0, low(0.24, 117, 77.8, 0.12), 0.8)), wet=0.05)
add("ad_rise", lambda: lay((0, air(1.5, 60, 240, 0.88, 2), 2.0), (0, fade(ours("boom", 0, 0.75, 1.5)[::-1], 0.8, 0.02), 0.6), (0.1, air(1.4, 240, 1300, 0.9, 5), 0.35), (0, glide(1.45, 41.2, 82.4, 1.4), 0.7)), wet=0.18, size=1.5)
add("ad_wave", lambda: lay((0, tone_e(-5, 0.7), 0.7), (0.16, tone_e(0, 0.9), 1), (0.16, tone_e(-12, 0.9), 0.5)), wet=0.22, size=1.2)
add("ad_clear", lambda: lay(*tones_e((-12, -5, -2, 3), 0.08, 1.7), (0.05, ours("lm_shimmer", 0, 0.75), 0.14), (0.1, glide(1.5, 165, 165), 0.16), (0.1, glide(1.5, 247, 247), 0.12)), wet=0.28, size=1.7)
add("ad_flawless", lambda: lay(*tones_e((-12, -8, -5, 0, 4, 7, 12), 0.075, 1.8, 0.0, 0.7), (0.3, ours("lm_shimmer", 0, 1.0), 0.2), (0.1, glide(1.7, 165, 165), 0.16), (0.1, glide(1.7, 247, 247), 0.12)), wet=0.28, size=1.7)
add("ad_fly", lambda: lay((0, air(1.15, 110, 1500, 0.96, 1), 1.5), (1.02, air(1.45, 1500, 100, 0.04, 2), 1.5), (0.1, air(2.2, 2200, 6000, 0.45, 3), 0.35), (0, glide(1.05, 82.4, 165, 1.6), 0.55), (1.05, glide(1.4, 165, 82.4, 0.6), 0.55), (1.02, ours("boom", 0, 0.9), 0.55), (0.2, fade(ours("hd_warp", 0, 0.9, 1.0)[::-1], 0.6, 0.05), 0.2)), wet=0.24, size=1.8)
add("ad_gift", lambda: lay(*tones_e((0, 3, 7, 12, 15), 0.07, 0.9), (0, ours("wr_clink", 0, 2 ** (-14 / 12), 0.6), 0.3)), wet=0.2)
add("ad_best", lambda: lay(*tones_e((-12, -9, -5, 0, 3, 7, 12), 0.08, 1.5, 0.0, 0.7), *tones_e((0, 7, 12), 0.05, 1.2, 0.62, 0.9), (0.3, ours("lm_shimmer", 0, 1.0), 0.2), (0.3, glide(1.4, 165, 165), 0.14)), wet=0.25)
add("ad_step", lambda: lay(*tones_e((0, 7, 12), 0.045, 0.8), (0.02, air(0.4, 1800, 6000, 0.4, 3), 0.2)), wet=0.18)
each("ad_grains", lambda s: lay((0, air(2.2, 1400, 3000, 0.5, s), 0.35), *[(float(0.1 + 2.0 * t), ours(("lm_pebble", "ed_patter")[i % 2], i % 3, 1.5 + 0.5 * ((i * 0.37) % 1), 0.07), float(0.15 + 0.7 * np.sin(np.pi * t)), float(1.6 * t - 0.8)) for i, t in enumerate(np.sort(np.random.default_rng(s).uniform(0, 1, 30)))]), (1, 2), wet=0.14)
each("ad_crack", lambda k: lay((0, glide(0.55, 3400, 140, 0.3), 0.8), (0, ours("tb_ice", k, 0.6, 1.6), 0.8), (0.34, glide(0.5, 4100, 180, 0.3), 0.4, 0.4), (0.52, glide(0.5, 2700, 120, 0.3), 0.3, -0.4), (0.1, air(1.6, 110, 60, 0.2, k), 0.8)), (0, 1), wet=0.45, size=2.4)
add("ad_geyser", lambda: lay((0, air(3.0, 170, 420, 0.2, 1), 1.1), (0.1, air(3.0, 1600, 5200, 0.28, 2), 0.9), (0, ours("tb_pour", 0, 0.6, 1.6), 0.5), *[(float(1.0 + 0.17 * i), tone_e(float((12, 15, 19, 22, 24)[(3 * i) % 5]), 0.5), 0.13, float(0.6 * np.sin(i * 2.1))) for i in range(11)]), wet=0.35, size=2)
add("ad_comet", lambda: lay((0, air(3.4, 900, 2600, 0.5, 4), 0.8), (0.3, ours("lm_shimmer", 0, 0.75), 0.25, -0.5), (1.3, ours("lm_shimmer", 0, 0.67), 0.25, 0.5), *[(at, tone_e(k, 1.1), 0.16) for at, k in ((0.2, 0), (0.7, 7), (1.1, 10), (1.5, 12), (2.0, 7), (2.4, 3))]), wet=0.36, size=2)
each("ad_erupt", lambda k: lay((0, ours("sk_thunder", k, 0.7, 3.6), 1), (0, low(1.2, 90, 30, 0.5), 0.8), (0.1, ours("ed_blast", 0, 0.6), 0.6), *[(0.3 + 0.17 * i, band(ours("tb_crack", i % 3, 1.2, 0.08), 0, 2400), 0.4 - 0.03 * i, 0.5 * (-1) ** i) for i in range(12)]), (0, 2), wet=0.4, size=2.2)
each("ad_bolt", lambda k: lay(*[(float(t), ours("td_arc", i % 3, float(1.2 + 0.4 * (i % 4)), 0.05), float(0.8 - 0.6 * t), float(np.sin(i * 1.7))) for i, t in enumerate(np.sort(np.random.default_rng(k).uniform(0, 0.95, 18) ** 1.6))], (0, air(0.6, 2400, 700, 0.05, k), 0.3)), (0, 1), wet=0.12)
add("ad_slag", lambda: lay((0, ours("ed_hiss", 0, 0.8), 0.5), *[(float(0.05 + 2.1 * t), ours("bk_metal", i % 4, float(0.55 + 0.5 * ((i * 0.37) % 1)), 0.09), float(0.6 - 0.4 * t), float(0.8 - 1.6 * t)) for i, t in enumerate(np.sort(np.random.default_rng(5).uniform(0, 1, 22) ** 1.5))]), wet=0.18)
each("ad_storm", lambda k: lay((0, ours("sk_thunder", k, 0.85), 1), (0, band(air(2.6, 420, 70, 0.05, k), 0, 1500), 0.7)), (0, 1, 2), wet=0.45, size=2.4)
add("ad_spores", lambda: lay(*[(float(2.0 * i / 17), tone_e(float((-5, 0, 3, 5, 7, 10, 12)[(5 * i) % 7]), 0.7), float(0.15 + 0.5 * np.sin(np.pi * (i + 1) / 19)), float(0.8 * np.sin(i * 1.3))) for i in range(18)]), wet=0.4, size=2)
add("ad_rocket", lambda: lay((0, band(air(3.8, 80, 300, 0.3, 2), 0, 2400), 1.4), (0.1, band(ours("sk_thunder", 0, 0.6, 3.6), 0, 1600), 0.6), (0.2, air(3.5, 500, 1500, 0.35, 3), 0.35)), wet=0.35, size=2.2)


# Paddle Duel (in G): glass on leather, a table of wood and brass, and three clockwork gentlemen. What passes far off, and the cat,
# stay synthesized; so do its two notes that are nobody's but the ball's
def tone_g(steps: float, sec: float = 1.0) -> np.ndarray:
    """And the small bell for the last time, ``steps`` semitones over the G in the middle."""
    return chime(steps - 7, sec)


def tones_g(steps, gap: float, sec: float = 1.0, at: float = 0.0, wide: float = 0.5, loud: float = 1.0) -> list:
    return [(t, x, g * loud, pan) for t, x, g, pan in chimes([k - 7 for k in steps], gap, sec, at, wide)]


def ticks(times, k: int = 0, speed: float = 1.0, loud: float = 1.0) -> list:
    """Teeth on a wheel, one after another: (when, how much higher, how loud)."""
    return [(float(at), ours("mt_tick", (i + k) % 2, float(speed * high), 0.05), float(loud * g), 0.12 * (-1) ** i) for i, (at, high, g) in enumerate(times)]


def slower(sec: float, gap: float, more: float) -> list:
    """When something ticks that is running down."""
    out, at = [], 0.0
    while at < sec:
        out.append(at)
        at, gap = at + gap, gap * more
    return out


each("pd_paddle", lambda k: lay((0, ours("tb_tick", k, 0.72, 0.16), 1), (0, ours("ed_leather", k, 1.25, 0.12), 0.7), (0, low(0.17, 172, 92, 0.06), 1.0), (0, ours("mt_tock", k, 1.0, 0.07), 0.35)), (0, 1, 2), wet=0.07)
each("pd_ring", lambda k: lay((0, tone_g(0, 0.9), 1), (0, tone_g(12, 0.6), 0.35), (0, ours("mt_tock", k, 1.2, 0.05), 0.2)), (0, 1), wet=0.14)
each("pd_wall", lambda k: lay((0, low(0.17, 250, 150, 0.06), 1), (0, ours("ed_leather", k, 0.8, 0.14), 0.6), (0, ours("tb_tick", k, 0.5, 0.12), 0.5)), (0, 1, 2), wet=0.05)
each("pd_tip", lambda k: lay((0, ours("sh_clang", k, 2.2, 0.14), 0.4), (0, tone_g(24, 0.45), 0.7), (0, ours("ne_tink", k, 1.0, 0.2), 0.5)), (0, 1, 2), wet=0.1)
each("pd_swipe", lambda k: lay((0, band(ours("mt_brush", k, 1.45, 0.36), 300), 0.8), (0, air(0.34, 900, 3600, 0.8, k), 0.9), (0.02, glide(0.3, 784, 1175, 0.6, 0.02), 0.10)), (0, 1, 2), wet=0.06)
add("pd_launch", lambda: lay((0, tone_g(12, 0.8), 1), (0, tone_g(0, 0.8), 0.6), (0, ours("tb_tick", 1, 1.0, 0.1), 0.4), (0, air(0.36, 500, 2300, 0.7), 0.5)), wet=0.12)
each("pd_count", lambda k: lay((0, tone_g(0, 0.34), 0.7), (0, ours("mt_tock", k, 0.8, 0.12), 0.9), (0, ours("mt_tick", k, 1.0, 0.06), 0.4)), (0, 1), wet=0.08)
each("pd_edge", lambda k: lay((0, ours("sh_clang", k, 2.0, 0.09), 0.3), *[(at, lay((0, ours("drop", (i + k) % 3, 0.85 + 0.05 * i, 0.2), 1), (0, ours("mt_land", (i + k) % 3, 1.1, 0.12), 0.8)), 0.62 ** i, 0.15 * (-1) ** i) for i, at in enumerate((0.075, 0.205, 0.305, 0.380, 0.435, 0.475, 0.505))],
                              (0.1, band(air(1.15, 460, 260, 0.05, k), 150, 1800), 1.6)), (0, 1, 2), wet=0.08)
each("pd_throw", lambda k: lay((0, air(0.56, 380, 1500, 0.7, k), 1), (0, ours("ed_leather", k, 0.9, 0.14), 0.35), (0.02, glide(0.5, 392, 784, 0.7), 0.07)), (0, 1), wet=0.06)
each("pd_land", lambda k: lay(*[(at, lay((0, ours("mt_land", (i + k) % 3, 1.35, 0.14), 1), (0, ours("tb_tick", (i + k) % 3, 1.1, 0.12), 0.7)), g) for i, (at, g) in enumerate(((0.0, 1.0), (0.13, 0.42), (0.21, 0.18)))], (0, tone_g(24, 0.2), 0.12)), (0, 1, 2), wet=0.09)
each("pd_ratchet", lambda k: lay(*ticks(((0, 1.2, 0.8), (0.035, 1.5, 1.0)), k), (0.035, ours("sk_bolts", 0, 1.5, 0.05), 0.35)), (0, 1), wet=0.04)
add("pd_spring", lambda: lay((0, ours("mt_boing", 0, 2.4, 0.12), 0.35), (0, air(0.12, 1800, 5200, 0.95), 0.5), (0.10, ours("wr_clunk", 1, 1.6, 0.16), 0.9), (0.10, ours("sh_clang", 1, 1.7, 0.2), 0.2)), wet=0.06)
add("pd_point", lambda: lay(*tones_g((12, 16, 19, 24), 0.07, 1.0), *tones_g((0, 4, 7, 12), 0.07, 0.9, 0.0, 0.3, 0.6), (0, ours("mt_tick", 0, 1.1, 0.06), 0.4)), wet=0.16)
add("pd_against", lambda: lay((0, tone_g(-5, 0.7), 0.9), (0.15, tone_g(-8, 0.9), 1), (0, ours("tb_tick", 0, 0.6, 0.12), 0.4), (0.15, ours("tb_tick", 1, 0.5, 0.14), 0.5)), wet=0.14)
add("pd_last", lambda: lay(*[(0.055 * i, lay((0, ours("ed_leather", i % 3, 0.55 + 0.01 * i, 0.12), 0.6), (0, low(0.13, 118, 84, 0.05), 1)), 0.30 + 0.045 * i, 0.2 * (-1) ** i) for i in range(18)], (1.02, tone_g(0, 0.9), 0.9, -0.2), (1.02, tone_g(7, 0.9), 0.7, 0.2), (1.02, low(0.35, 130, 60, 0.12), 1.3)), wet=0.16)
add("pd_best", lambda: lay(*tones_g((12, 14, 19, 21, 26, 31), 0.055, 0.9, 0.0, 0.5, 0.8), *[(0.42 + 0.075 * i, tone_g(24 + (0, 4, 9, 2, 7)[i], 0.5), 0.22 - 0.03 * i, 0.5 * (-1) ** i) for i in range(5)], (0.1, ours("lm_shimmer", 0, 1.2), 0.10)), wet=0.24, size=1.3)
add("pd_won", lambda: lay(*tones_g((12, 16, 19, 24, 19, 24, 28, 31), 0.11, 1.5, 0.0, 0.7), *tones_g((0, 4, 7, 12, 7, 12, 16, 19), 0.11, 1.3, 0.0, 0.4, 0.7), *[(0.88, glide(1.8, hz, hz), 0.22, pan) for hz, pan in ((196, -0.4), (247, 0.3), (294, -0.2), (392, 0.4))],
                          *[(1.0 + 0.09 * i, tone_g(24 + (0, 7, 2, 9, 4)[i % 5], 0.6), 0.20, 0.7 * (-1) ** i) for i in range(10)], (0.88, ours("lm_shimmer", 0, 0.94), 0.12)), wet=0.24, size=1.6)
add("pd_lost", lambda: lay(*tones_g((4, 2, 0, -5), 0.21, 1.1, 0.0, -0.3), *[(0.21 * i, ours("tb_tick", i % 3, 0.55, 0.16), 0.4) for i in range(4)], *[(0.86, glide(1.4, hz, hz), 0.22) for hz in (98, 147, 196)], (1.15, ours("drop", 0, 0.5, 0.3), 0.3)), wet=0.2, size=1.3)
each("pd_wind", lambda k: lay(*ticks([(0.30 * turn + 0.032 * i, 0.8 + 0.05 * i + 0.09 * turn, 1.0) for turn in range(3) for i in range(6)], k), *[(0.30 * turn, ours("ed_chain", k, 1.7, 0.2), 0.25) for turn in range(3)]), (0, 1), wet=0.05)
add("pd_bell", lambda: lay(*[(at, lay((0, tone_g(24, 1.2), 1), (0, tone_g(36, 0.8), 0.25), (0, ours("mt_rim", i, 1.4, 0.08), 0.5)), g) for i, (at, g) in enumerate(((0.0, 1.0), (0.16, 0.8)))]), wet=0.16)
each("pd_chips", lambda k: lay(*[(0.030 * i + 0.0015 * i * (i - 1) + (0.12 if i > 6 else 0.0), lay((0, ours("mt_tock", (i + k) % 3, 1.35 + 0.08 * ((i * 5) % 4), 0.05), 1), (0, ours("ne_coin", i % 2, 0.75, 0.05), 0.12)), 0.7 + 0.3 * ((i * 3) % 2), 0.25 * (-1) ** i) for i in range(13)]), (0, 1), wet=0.07)
add("pd_baton", lambda: lay(*[(at, lay((0, ours("mt_tick", i % 2, 0.72, 0.12), 1), (0, ours("tb_tick", i, 1.3, 0.1), 0.5)), g) for i, (at, g) in enumerate(((0.0, 0.8), (0.12, 0.8), (0.27, 1.0)))]), wet=0.16)
each("pd_sigh", lambda k: lay((0, ours("mt_boing", k, 0.6, 0.5), 0.5), (0, glide(0.6, 294, 176, 0.8, 0.05), 0.3), *ticks([(0.05 + 0.05 * i + 0.010 * i * i, 1.0 - 0.08 * i, 0.7) for i in range(5)], k)), (0, 1), wet=0.08)
add("pd_rundown", lambda: lay(*ticks([(at, 1.25 - 0.45 * at / 1.55, 1.0 - 0.45 * at) for at in slower(1.55, 0.034, 1.16)]), (0, glide(1.4, 196, 73.5, 1.3, 0.02), 0.45), (1.55, ours("wr_clunk", 2, 0.7, 0.25), 0.35)), wet=0.08)
add("pd_sprinkler", lambda: band(lay(*[(0.19 * i, lay((0, air(0.14, 2600, 4800, 0.8, i), 1), (0, ours("mt_tick", i % 2, 1.2, 0.04), 0.3)), 0.9, 0.3 * np.sin(0.4 * i)) for i in range(13)], (2.55, air(1.1, 3800, 2400, 0.3, 5), 0.8), *drips(16, 3.4, 8)), 200, 6500), wet=0.12, size=1.2)
each("pd_log", lambda k: lay((0, ours("ed_wood", k, 0.55, 0.4), 1), (0.09, ours("drop", k, 0.6, 0.3), 0.7), (0.05, band(air(1.3, 500, 1300, 0.15, k), 200, 4000), 0.4), *crackle(30, 1.6, 40 + k, 1.7)), (0, 1), wet=0.1)
each("pd_mouse", lambda k: lay((0, ours("ed_scurry", k, 1.25, 0.60), 0.7), (0.95, ours("ed_scurry", 1 - k, 1.4, 0.60), 0.8), *ticks([(at, 1.7, 0.6) for at in (*np.arange(0, 0.62, 0.062), *np.arange(0.95, 1.55, 0.05))], k), (0.70, glide(0.05, 5200, 6100), 0.10), (0.80, glide(0.05, 5200, 6100), 0.10)), (0, 1), wet=0.08)
add("pd_chime", lambda: band(lay(*tones_g((16, 14, 12, 7), 0.42, 1.7, 0.0, 0.0), *[(0.42 * i, ours("mt_rim", i % 3, 0.7, 0.1), 0.25) for i in range(4)]), 0, 4200), wet=0.26, size=1.1)
add("pd_buoy", lambda: band(lay(*[(at, ours("lm_toll", 0, 1.0, 2.1), g) for at, g in ((0.0, 0.8), (0.75, 1.0), (2.05, 0.6))]), 0, 2400), wet=0.45, size=2.4)


# Blockfall (in G minor): stones of glass in settings of lead, and what goes on in six halls. Birds, dogs, boats and trains are far
# away and stay synthesized; so do the ice and the dunes, that sing
def splinters(count: int, sec: float, seed: int, at: float = 0.0, loud: float = 1.0) -> list:
    """Light in small pieces, all over the floor."""
    rng = np.random.default_rng(seed)
    return [(float(at + sec * t), ours("ne_tink", i % 3, float(rng.uniform(1.2, 2.3)), 0.12), float(rng.uniform(0.12, 0.45)) * loud * float(1 - 0.6 * t), float(rng.uniform(-0.8, 0.8))) for i, t in enumerate(np.sort(rng.uniform(0, 1, count)))]


def chord(steps, sec: float, at: float = 0.0, loud: float = 0.2) -> list:
    """Held notes over the G below the middle, from left to right."""
    return [(at, glide(sec, 196 * 2 ** (k / 12), 196 * 2 ** (k / 12)), loud, 0.7 * (-1) ** i * i / max(1, len(steps) - 1)) for i, k in enumerate(steps)]


each("bf_slide", lambda k: lay((0, ours("mt_tick", k % 2, 0.95 + 0.06 * k, 0.05), 0.7), (0, ours("ne_tink", k, 1.3, 0.07), 0.35), (0, ours("tb_tick", k, 1.5, 0.05), 0.5)), (0, 1, 2), wet=0.03)
each("bf_turn", lambda k: lay((0, air(0.16, 1500, 4200, 0.35, k), 0.6), (0, ours("ne_tink", k, 1.1, 0.16), 0.5, -0.2), (0.022, ours("ne_tink", (k + 1) % 3, 1.38, 0.14), 0.4, 0.2), (0.055, ours("mt_tick", k % 2, 0.8, 0.06), 0.6), (0.055, ours("tb_tick", k, 1.2, 0.07), 0.5)), (0, 1, 2), wet=0.06)
each("bf_slip", lambda k: lay((0, air(0.2, 700, 2600, 0.6, k), 0.7), (0, ours("wr_creak", k, 2.3, 0.15), 0.4), (0.04, glide(0.16, 784, 1175, 0.7), 0.10), (0.17, ours("wr_clunk", k, 1.5, 0.12), 0.9), (0.17, ours("ne_tink", k, 1.0, 0.14), 0.35)), (0, 1), wet=0.06)
each("bf_stuck", lambda k: lay((0, ours("mt_tock", k, 0.72, 0.1), 1), (0, ours("tb_tick", k, 0.7, 0.1), 0.6), (0.055, ours("mt_tock", (k + 1) % 3, 0.64, 0.1), 0.6)), (0, 1, 2), wet=0.03)
each("bf_sink", lambda k: lay((0, ours("mt_tick", k % 2, 0.72, 0.05), 0.7), (0, ours("tb_tick", k, 1.25, 0.05), 0.6)), (0, 1, 2), wet=0.02)
each("bf_touch", lambda k: lay((0, ours("tb_tick", k, 0.9, 0.1), 1), (0, ours("mt_tock", k, 0.95, 0.08), 0.5), (0, ours("ne_tink", k, 0.9, 0.12), 0.18)), (0, 1, 2), wet=0.05)
each("bf_set", lambda k: lay(*[(at, lay((0, ours("mt_tick", (i + k) % 2, 0.9 + 0.09 * i, 0.06), 0.8), (0, ours("tb_tick", (i + k) % 3, 0.85 + 0.05 * i, 0.09), 0.7)), g, 0.25 * (-1) ** i) for i, (at, g) in enumerate(((0.0, 1.0), (0.013, 0.7), (0.024, 0.55), (0.038, 0.75)))],
                             (0, ours("wr_clunk", k, 1.25, 0.15), 0.6), (0, low(0.13, 150, 88, 0.05), 0.8)), (0, 1, 2), wet=0.06)
each("bf_note", lambda k: lay((0, tone_g(0, 1.1), 1), (0, tone_g(12, 0.7), 0.22 + 0.06 * k, 0.3)), (0, 1), wet=0.2, size=1.1)
each("bf_drop", lambda k: lay((0, air(0.13, 2800, 420, 0.2, k), 1), (0.022, ours("drop", k, 0.8, 0.25), 1), (0.022, ours("mt_land", k, 0.85, 0.16), 0.8), (0.022, low(0.24, 180, 62, 0.08), 1.2), (0.022, ours("sh_clang", k, 1.7, 0.12), 0.16)), (0, 1, 2), wet=0.07)
each("bf_thud", lambda k: lay((0, ours("sh_thud", k, 0.8, 0.5), 1), (0, low(0.45, 100, 40, 0.16), 1.3), (0.02, ours("ed_chain", k % 2, 1.7, 0.3), 0.16), *debris("mt_tick", 2, 7, 0.24, 60 + k, 0.8, 1.5, 0.05)), (0, 1, 2), wet=0.12, size=1.1)
each("bf_hold", lambda k: lay((0, ours("ed_cloth", k, 1.25, 0.2), 0.7), (0, air(0.15, 900, 2400, 0.5, k), 0.5), (0.13, ours("tb_tick", k, 0.8, 0.12), 0.9), (0.13, ours("ne_tink", k, 0.85, 0.2), 0.35)), (0, 1), wet=0.07)
each("bf_swap", lambda k: lay((0, ours("ed_cloth", k, 1.3, 0.2), 0.7), (0.09, air(0.15, 2400, 1100, 0.4, k), 0.5), *[(at, lay((0, ours("tb_tick", (i + k) % 3, 0.8 + 0.15 * i, 0.1), 0.8), (0, ours("ne_tink", (i + k) % 3, 0.85 + 0.25 * i, 0.2), 0.4)), 1, 0.4 * (-1) ** i) for i, at in enumerate((0.10, 0.20))]), (0, 1), wet=0.07)
for rows, notes in ((1, (0, 7, 12)), (2, (0, 3, 7, 12)), (3, (0, 3, 7, 10, 12, 15)), (4, (0, 3, 7, 10, 12, 15, 19, 24))):
    add(f"bf_row{rows}", lambda rows=rows, notes=notes: lay(
        *[(0.19 * (i / len(notes)) ** 0.9, lay((0, tone_g(k, 0.8 + 0.22 * rows), 1), (0, tone_g(k + 12, 0.7 + 0.15 * rows), 0.4)), 0.75 + 0.04 * i, 0.5 * (2 * i / (len(notes) - 1) - 1)) for i, k in enumerate(notes)],
        (0.05, air(0.30 + 0.10 * rows, 1200, 3600 + 700 * rows, 0.42, rows), 0.35 + 0.12 * rows), (0.15, ours("lm_shimmer", 0, 1.2, 0.5 + 0.3 * rows), 0.05 + 0.05 * rows),
        *([(0.19, low(0.4, 130, 49, 0.14), 0.45 * (rows - 1)), (0.19, ours("sh_thud", rows - 3, 0.7, 0.4), 0.3 * (rows - 2))] if rows > 2 else []),
        *splinters(5 * rows, 0.14 * (1 + rows), rows, 0.23, 0.6)), wet=0.16 + 0.03 * rows, size=0.8 + 0.25 * rows)
add("bf_combo", lambda: lay((0, tone_g(0, 0.8), 1, -0.2), (0.055, tone_g(12, 0.7), 0.65, 0.2), (0, ours("mt_tock", 0, 1.1, 0.06), 0.2)), wet=0.14)
add("bf_twist", lambda: lay((0, air(0.24, 600, 3800, 0.7), 0.9), (0, glide(0.22, 392, 784, 0.6, 0.02), 0.10), (0, ours("wr_creak", 1, 1.8, 0.2), 0.35), (0.19, ours("wr_clunk", 1, 1.2, 0.18), 0.9), *tones_g((12, 17, 24), 0.012, 0.8, 0.19)), wet=0.15)
add("bf_again", lambda: lay(*tones_g((12, 15, 19, 24), 0.05, 0.9), (0.05, air(0.6, 3200, 7000, 0.3), 0.35), (0.05, ours("lm_shimmer", 0, 1.4, 0.8), 0.15)), wet=0.22, size=1.2)
each("bf_fall", lambda k: lay((0, ours("drop", k, 0.72, 0.25), 0.8), (0, low(0.24, 140, 58, 0.08), 1.1), *[(0.008 * i, ours("tb_tick", (i + k) % 3, 0.8 + 0.07 * ((i * 5) % 6), 0.1), 0.5, 0.7 * np.sin(2.1 * i)) for i in range(9)]), (0, 1, 2), wet=0.07)
add("bf_level", lambda: lay(*tones_g((7, 12), 0.12, 1.1), *tones_g((19, 24), 0.12, 0.8, 0.0, 0.3, 0.3), (0, air(0.45, 500, 2600, 0.6), 0.4)), wet=0.2, size=1.1)
add("bf_empty", lambda: lay(*tones_g((0, 3, 7, 10, 12, 15, 19, 22, 24), 0.065, 1.5, 0.0, 0.7), *chord((0, 7, 12, 15), 1.7, 0.35, 0.16), (0.2, ours("lm_shimmer", 0, 0.94), 0.22), (0.2, air(1.4, 1800, 6500, 0.4), 0.3)), wet=0.28, size=1.7)
add("bf_hour", lambda: lay(*ticks([(0.060 * (1 - 0.93 ** k) / 0.07, 0.8 + 0.035 * k, 0.6 + 0.02 * k) for k in range(17)]), *chord((0, 7, 14, 15, 22), 2.2, 0.30, 0.15), (0.05, air(1.5, 260, 3400, 0.45), 0.8), (0.4, ours("lm_shimmer", 0, 0.84), 0.2),
                           *[(0.45 + 0.11 * k, tone_g(12 + (0, 5, 10, 3, 7)[k % 5] + 12 * (k % 2), 0.9), 0.28, 0.7 * (-1) ** k) for k in range(9)]), wet=0.3, size=2.0)
add("bf_start", lambda: lay((0, ours("wr_clunk", 0, 0.9, 0.2), 0.6), (0, air(0.7, 300, 2200, 0.6), 0.6), *tones_g((0, 7, 12, 19), 0.10, 1.1)), wet=0.24, size=1.3)
each("bf_tick", lambda k: lay((0, tone_g(0, 0.3), 0.7), (0, ours("mt_tock", k, 0.8, 0.12), 0.9), (0, ours("mt_tick", k, 1.0, 0.06), 0.6)), (0, 1), wet=0.08)
add("bf_time", lambda: lay((0, air(1.3, 300, 5200, 0.35), 0.8), *tones_g((0, 7, 12, 15, 19, 24), 0.06, 1.6, 0.0, 0.7), *chord((0, 7, 12, 15, 22), 2.4, 0.30, 0.15), (0.1, ours("lm_shimmer", 0, 0.84), 0.25), (0, low(0.6, 130, 49, 0.2), 0.8)), wet=0.28, size=1.9)
add("bf_won", lambda: lay(*tones_g((0, 3, 7, 12, 15, 19, 24), 0.10, 1.5, 0.0, 0.7), *chord((0, 4, 7, 12, 16, 19), 2.6, 0.85, 0.15), *[(0.95 + 0.10 * i, tone_g(24 + (0, 7, 4, 12)[i % 4], 0.8), 0.24, 0.7 * (-1) ** i) for i in range(14)], (0.85, ours("lm_shimmer", 0, 0.94), 0.2), (0.85, low(0.5, 130, 49, 0.18), 1.0)), wet=0.28, size=1.9)
add("bf_out", lambda: lay((0, ours("sh_thud", 0, 0.6, 0.9), 0.8), (0, low(0.8, 120, 34, 0.28), 1.3), (0, air(1.0, 1800, 120, 0.08), 0.8), *[(0.035 * k, lay((0, ours("mt_tick", k % 2, 1.1 - 0.03 * k, 0.05), 0.7), (0, ours("ne_tink", k % 3, 1.2 - 0.035 * k, 0.14), 0.5)), 1.0 - 0.03 * k, 0.5 * (-1) ** k) for k in range(20)]), wet=0.18, size=1.4)
add("bf_lost", lambda: lay(*tones_g((10, 7, 3, 0), 0.23, 1.2, 0.0, -0.3), *[(0.23 * i, ours("tb_tick", i % 3, 0.55, 0.16), 0.3) for i in range(4)], *chord((-12, -5, 3), 1.4, 0.95, 0.2)), wet=0.24, size=1.5)
add("bf_globe", lambda: lay(*ticks([(at, 0.75 - 0.10 * at, 1.0 - 0.35 * at) for at in slower(2.0, 0.055, 1.10)]), (0, ours("wr_creak", 0, 0.75, 0.7), 0.45), (1.2, ours("wr_creak", 2, 0.6, 0.7), 0.25), (0, air(1.9, 260, 180, 0.15), 0.5)), wet=0.12)
add("bf_page", lambda: lay(*[(at, ours("lm_paper", i % 3, 0.9 + 0.12 * i, 0.4), g, 0.3 * (-1) ** i) for i, (at, g) in enumerate(((0.0, 1.0), (0.45, 0.6), (0.9, 0.75), (1.45, 0.5)))], (0, air(1.9, 900, 1500, 0.4), 0.3), (1.9, ours("pt_flip", 1, 0.8, 0.2), 0.4)), wet=0.14, size=1.0)
add("bf_orange", lambda: lay((0, ours("mt_tock", 0, 0.42, 0.18), 1), (0, low(0.16, 190, 95, 0.06), 0.9), (0.42, ours("mt_tock", 1, 0.46, 0.16), 0.7), (0.42, low(0.14, 190, 100, 0.05), 0.6), (0.86, ours("tb_drop", 1, 1.0), 1.2), *[(t + 1.0, x, g, p) for t, x, g, p in drips(9, 0.9, 71)]), wet=0.35, size=1.5)
add("bf_pigeon", lambda: lay(*[(0.080 * k + 0.0012 * k * k, ours("flap", k % 4, 0.95 - 0.03 * k, 0.14), 0.9 - 0.06 * k, -0.5 + 0.08 * k) for k in range(9)], (1.1, ours("sk_pigeons", 0, 1.0, 1.2), 0.35)), wet=0.3, size=1.9)
add("bf_steam", lambda: lay((0, ours("ed_hiss", 0, 0.7), 1), (0.02, air(2.6, 2200, 3600, 0.12), 0.7), (0, ours("wr_clunk", 2, 0.6, 0.3), 0.6), (0.02, ours("sh_clang", 1, 0.8, 0.5), 0.10)), wet=0.35, size=2.0)
add("bf_icicle", lambda: lay((0, ours("tb_crack", 1, 1.9, 0.1), 0.6), (0.78, ours("sh_glass", 1, 1.35), 0.9), (0.78, ours("tb_ice", 1, 1.5, 0.6), 0.5), *splinters(14, 0.6, 72, 0.8, 0.9)), wet=0.4, size=2.0)
add("bf_orrery", lambda: lay(*ticks([(0.085 * k, 1.1 if k % 3 else 0.8, 0.4 + 0.3 * np.sin(np.pi * k / 26)) for k in range(26)]), *[(0.20 + 0.36 * i, tone_g(12 + k, 1.2), 0.4, 0.6 * (-1) ** i) for i, k in enumerate((0, 10, 7, 15, 12, 19))]), wet=0.3, size=1.8)
add("bf_comet", lambda: lay((0, air(1.8, 7000, 1800, 0.25), 0.5), (0, ours("lm_shimmer", 0, 1.26), 0.3), *[(0.075 * k, tone_g(12 + (0, 3, 5, 7, 10)[(15 - k) % 5] + 12 * ((15 - k) // 5) - 12, 0.9), 0.45 - 0.022 * k, 0.8 - 0.1 * k) for k in range(16)]), wet=0.36, size=2)
add("bf_scope", lambda: lay(*ticks([(0.066 * k + 0.008 * np.sin(k), 0.95 + 0.012 * k, 0.9) for k in range(22)]), (0, ours("wr_creak", 1, 0.9, 0.6), 0.25), (1.52, ours("wr_clunk", 1, 0.8, 0.25), 0.9)), wet=0.24, size=1.4)
add("bf_shutter", lambda: lay(*ticks([(0.045 * k, 0.85 + 0.05 * k, 0.5) for k in range(7)]), *[(at, lay((0, ours("wr_clunk", i, 1.7, 0.1), 0.9), (0, ours("mt_tick", i, 1.2, 0.06), 0.9), (0, ours("sh_clang", i, 2.3, 0.08), 0.15)), g) for i, (at, g) in enumerate(((0.62, 1.0), (0.80, 0.8)))], (0.64, air(0.6, 1500, 500, 0.05), 0.4)), wet=0.12)
# Serpent: a glasshouse after closing time. Single things with silence between them, no instruments, and nothing that runs on. All of it
# is made of sounds that are in the repository already, and of a few that are worked out
def bit(name, k=0, speed=1.0, sec=0.2, lo=0, hi=0, start=0.0):
    """A piece of a finished sound, as loud as every other one. ``k``: which take, as often round as it needs."""
    count = len(list(OUT.glob(f"{name}.*.ogg")))
    x = ours(name, k % count, speed, None, start)[: int(sec * SR)]
    x = fade(band(x, lo, hi) if lo or hi else x, 0.0008, sec * 0.55)
    return x * (0.2 / max(1e-4, np.sqrt((x[: int(0.1 * SR)] ** 2).mean())))


def gulp(hz=300, sec=0.16):
    """Down it goes: a small hollow sound that falls and closes."""
    t = np.arange(int(sec * SR)) / SR
    f = hz * (0.55 + 0.75 * np.exp(-t / 0.045))
    return fade(stereo(np.sin(TAU * np.cumsum(f) / SR) * np.minimum(1, t / 0.012) * np.exp(-t / 0.05)), 0.001, 0.05) * 0.4


def crunch(k, late=0.0):
    """Teeth through a skin: two or three cracks that are never quite together, and the juice."""
    rng = np.random.default_rng(90 + k)
    cracks = [(late + 0.018 * i + 0.006 * rng.uniform(), bit(("mt_litter", "lm_grit")[i % 2], k + i, rng.uniform(0.62, 0.85), 0.05, 350, 7000), 1.0 - 0.28 * i) for i in range(3)]
    return [*cracks, (late, knock(0.09, 210, 95, 0.022), 0.9), (late + 0.03, bit("lm_step_wet", k, 1.3 + 0.1 * (k % 3), 0.11, 300, 5200), 0.55)]


def croak(hz, pulses, rate=26.0):
    """Somebody small with a big opinion: a purse of air that opens so many times a second."""
    sec = pulses / rate + 0.06
    t = np.arange(int(sec * SR)) / SR
    gate = np.clip(np.sin(TAU * rate * t - 0.6), 0, 1) ** 1.6 * (t < pulses / rate) * np.minimum(1, t / 0.03)
    x = sum(a * np.sin(TAU * hz * m * t + m) for m, a in ((1, 1.0), (2.02, 0.55), (3.05, 0.3), (4.9, 0.12)))
    return fade(stereo(x * gate), 0.002, 0.04) * 0.25


def chirp(hz, pulses=4, gap=0.021):
    """One cricket, once: it draws one wing over the other."""
    sec = pulses * gap + 0.05
    t = np.arange(int(sec * SR)) / SR
    env = sum(np.exp(-(((t - 0.012 - i * gap) / 0.0052) ** 2)) * (0.6 + 0.4 * i / max(1, pulses - 1)) for i in range(pulses))
    return fade(stereo(np.sin(TAU * hz * t * (1 - 0.01 * t / sec)) * env), 0.001, 0.02) * 0.2


def flutter(beats, rate, lo, hi, seed, fall=0.9):
    """Small wings: a soft beat of air, so many times a second."""
    n = int((beats / rate + 0.05) * SR)
    t = np.arange(n) / SR
    env = np.abs(np.sin(np.pi * rate * t)) ** 3 * np.exp(-t * fall / (beats / rate)) * (t < beats / rate)
    return fade(np.stack([band(noise(n, seed + c), lo, hi) for c in (0, 1)], 1) * env[:, None], 0.002, 0.03) * 0.4


def heap(names, count, sec, seed, lo, hi, late=1.0, cut=0.16, up=(0.8, 1.3)):
    """Many small things, one after the other and all over the place, fewer and softer towards the end."""
    rng = np.random.default_rng(seed)
    return [(float(sec * (i / count) ** late), bit(names[i % len(names)], i, float(rng.uniform(*up)), cut, lo, hi), float(rng.uniform(0.35, 1.0)) * (1 - 0.7 * i / count), float(rng.uniform(-0.7, 0.7))) for i in range(count)]


def slowly(hz, gap, more, count, down):
    """Drops that fall slower and slower, or faster and faster."""
    at, out = 0.0, []
    for i in range(count):
        out.append((at, drip(hz * down ** i, 0.04, 0.2, 1.5), 0.95 - 0.06 * i, 0.35 * (-1) ** i))
        at += gap * more ** i
    return out


# it turns: scales over cement, through water and over slate
each("sp_turn_palm", lambda k: lay((0, bit("dr_step", k, 1.3 + 0.05 * k, 0.09, 900, 8500), 0.8), (0.012, bit("lm_grit", k, 0.85, 0.06, 700, 6000), 0.3)), range(5), wet=0.05, size=0.5)
each("sp_turn_lily", lambda k: lay((0, bit("lm_step_wet", k, 1.5 + 0.08 * k, 0.12, 320, 5200), 0.6), (0.03, drip(430 + 70 * k, 0.022, 0.11, 1.5), 0.6)), range(4), wet=0.10, size=0.8)
each("sp_turn_night", lambda k: lay((0, bit("lm_grit", k, 1.05 + 0.06 * k, 0.07, 900, 9000), 0.7), (0.008, bit("dr_step", k + 2, 1.0, 0.08, 500, 5200), 0.5)), range(4), wet=0.08, size=0.7)
# a fruit comes down, and bounces once (a quarter of a second later, as it is seen to)
each("sp_fall_palm", lambda k: lay((0, knock(0.14, 200 - 8 * k, 92, 0.030), 1.3), (0, bit("ed_soft", k, 1.15, 0.12, 120, 4200), 0.6), (0.235, knock(0.1, 220, 110, 0.018), 0.45), (0.235, bit("ed_soft", k + 1, 1.5, 0.06, 200, 5000), 0.2)), range(3), wet=0.06, size=0.6)
each("sp_fall_lily", lambda k: lay((0, drip(250 + 34 * k, 0.055, 0.24, 1.9), 1.0), (0.008, bit("ed_fish", k, 1.35, 0.26, 350, 7500), 0.5), (0.20, drip(620 + 60 * k, 0.03, 0.16, 1.5), 0.35, 0.3)), range(3), wet=0.12, size=0.9)
each("sp_fall_night", lambda k: lay((0, knock(0.15, 172 - 6 * k, 78, 0.034), 1.4), (0, bit("gc_land", k, 1.25, 0.08, 150, 3800), 0.35), (0.235, knock(0.1, 190, 92, 0.018), 0.45)), range(3), wet=0.09, size=0.8)
# and is eaten
each("sp_bite", lambda k: lay(*crunch(k), (0.125 + 0.01 * (k % 3), gulp(310 + 16 * (k * 5 % 6)), 0.95)), range(6), wet=0.05, size=0.5)
each("sp_gold", lambda k: lay(*crunch(k + 7), *crunch(k + 9, 0.085), (0.20, gulp(300), 0.9), *[(0.30 + 0.058 * i, bit("lm_pebble", k + i, 1.5 * 1.13 ** i, 0.07, 900, 9500), 0.75 - 0.07 * i, 0.4 * (-1) ** i) for i in range(5)]), range(2), wet=0.10, size=0.7)
each("sp_snail", lambda k: lay((0, bit("ed_shell", k, 1.15, 0.12, 300, 8000), 0.8), (0.03, bit("lm_step_wet", k, 1.0, 0.16, 200, 4000), 0.5), (0.11, gulp(250, 0.2), 0.9), *[(0.24 + a, x, g, p) for a, x, g, p in slowly(880, 0.11, 1.42, 6, 0.84)]), range(2), wet=0.16, size=1.2)
add("sp_awake", lambda: lay(*slowly(400, 0.26, 0.68, 6, 1.17)), wet=0.14, size=1.0)
add("sp_gone", lambda: lay((0, bit("lm_rustle", 0, 1.2, 0.2, 700, 7000), 0.7), (0.10, bit("wr_leaf", 0, 1.4, 0.3), 0.5)), wet=0.10, size=0.8)
# it is pleased with itself, or it was close
each("sp_faster", lambda k: lay(*[(i / 26.0, bit("fu_pop", i + k, 1.15 + 0.03 * i, 0.03, 900, 9000), math.sin(math.pi * (i + 0.5) / 10) ** 0.8, 0.15 * (-1) ** i) for i in range(10)]), (0, 3), wet=0.05, size=0.5)
each("sp_close", lambda k: fade(band(ours("ed_hiss", k, 1.25, 0.42, 0.05), 1700, 9000), 0.03, 0.2), (0, 1), wet=0.06, size=0.6)
# the pots: stone moves under the floor, and then they stand
add("sp_warn", lambda: lay((0, band(ours("lm_slab", 0, 0.95, 1.9), 60, 2600), 0.9), *[(0.15 + 0.55 * i, bit("tb_crumbs", i, 1.1, 0.4, 900, 9000), 0.30, 0.5 * (-1) ** i) for i in range(3)]), wet=0.12, size=0.9)
each("sp_pots", lambda k: lay(*[(0.045 * i + 0.012 * (i * k % 3), clay(430 + 58 * ((i * 3 + k) % 5), 0.05, 0.28, 0.6), 0.75 - 0.06 * i, 0.7 * (-1) ** i) for i in range(5)], (0, knock(0.24, 130, 58, 0.06), 1.5), (0.02, bit("tb_crumbs", k, 1.0, 0.4, 700, 8000), 0.35)), (1, 2), wet=0.12, size=0.9)
# the end
each("sp_wall", lambda k: lay((0, knock(0.3, 150, 52, 0.085), 2.0), (0, bit("gc_land", k, 0.8, 0.14, 90, 4500), 0.6), (0.01, bit("mt_slap", 0, 0.9 + 0.1 * k, 0.16, 200, 4200), 0.55), (0.06, bit("tb_crumbs", k, 1.0, 0.35, 800, 8000), 0.3)), (0, 1), wet=0.10, size=0.8)
each("sp_pot", lambda k: lay((0, knock(0.26, 160, 60, 0.07), 1.7), (0, clay(470 - 30 * k, 0.11, 0.45, 0.9), 1.1), (0.004, bit("gc_land", k + 2, 1.0, 0.12, 200, 6000), 0.5), (0.05, bit("tb_crumbs", k, 0.9, 0.4, 600, 8000), 0.45)), (0, 1), wet=0.12, size=0.9)
each("sp_body", lambda k: lay((0, knock(0.24, 140, 55, 0.07), 1.9), (0, bit("ed_leather", k, 0.75, 0.16, 120, 4000), 0.7), (0.02, bit("dr_step", k, 0.8, 0.14, 500, 6000), 0.4)), (0, 1), wet=0.08, size=0.6)
each("sp_leaves", lambda k: lay(*heap(("mt_litter", "lm_rustle", "mt_litter", "mt_brush"), 17, 1.35, 40 + k, 600, 9000, 1.5, 0.085), (0.0, band(air(0.3, 500, 2000, 0.3, 3 + k), 300), 0.35)), (0, 1), wet=0.12, size=1.0)
add("sp_lost", lambda: lay((0, bit("fu_creak", 1, 0.9, 0.5, 120, 3000), 0.6), (0.46, knock(0.2, 150, 70, 0.05), 1.3), (0.46, bit("fu_wood", 2, 0.8, 0.14), 0.5), (1.05, drip(520, 0.05, 0.25, 1.5), 0.5, 0.4)), wet=0.18, size=1.2)
add("sp_best", lambda: lay(*[(0.13 * i * (1 - 0.03 * i), lay((0, knock(0.13, 190 * 1.09 ** i, 96 * 1.09 ** i, 0.032), 1.3), (0, bit("ed_soft", i, 1.0 + 0.09 * i, 0.1, 150, 4500), 0.5)), 0.95, 0.45 * (2 * i / 5 - 1)) for i in range(6)], (0.78, bit("lm_rustle", 1, 1.0, 0.3, 500, 7000), 0.6)), wet=0.12, size=0.8)
# and who else is there, one at a time
sound("sp_bird", 0.16, 1.2)(lambda: [lay((0, band(ours("fu_bird", k, s), 300, 7000), 1), *([(0.34, band(ours("fu_bird", (k + 1) % 5, s * 1.08), 300, 7000), 0.7)] if k % 2 else [])) for k, s in ((0, 0.52), (1, 0.60), (2, 0.48), (4, 0.57))])
each("sp_drop", lambda k: lay((0, knock(0.05, 560 + 70 * k, 330, 0.011), 1.0), (0.001, bit("wr_pat", 0, 1.7 + 0.15 * k, 0.05, 250, 6000), 0.55), (0.05, drip(900 + 110 * k, 0.018, 0.09, 1.3), 0.22)), range(4), wet=0.14, size=1.1)
each("sp_iron", lambda k: lay((0, bit("tb_creak", k, 1.7, 0.22, 350, 5000), 0.6), (0.01, clay(1450 + 130 * k, 0.03, 0.18, 0.5), 0.45)), range(3), wet=0.24, size=1.6)
each("sp_leaf", lambda k: lay((0, bit("lm_rustle", k, 0.85, 0.28, 400, 6500), 0.8), (0.26, bit("wr_leaf", 0, 1.3 + 0.1 * k, 0.3), 0.6)), range(2), wet=0.12, size=0.9)
each("sp_gecko", lambda k: lay(*[(0.10 * i + 0.01 * (i % 2), lay((0, bit("fu_pop", i + k, 0.62, 0.03, 700, 5200), 1), (0, clay(1250 - 30 * i, 0.008, 0.04, 0.5), 0.5)), 0.6 + 0.1 * min(i, 4)) for i in range(5 + k)]), (0, 1), wet=0.12, size=0.8)
each("sp_fish", lambda k: band(ours("tb_fish", k, 0.9, 1.0), 200, 6500), range(3), wet=0.10, size=1.0)
each("sp_frog", lambda k: lay((0, croak(430 + 40 * k, 7 + 2 * k), 1), (0.46 + 0.08 * k, croak(445 + 40 * k, 5 + k), 0.75)), range(3), wet=0.14, size=1.2)
each("sp_plink", lambda k: lay((0, drip(640 + 170 * k, 0.05, 0.3, 1.6), 1)), range(4), wet=0.24, size=1.6)
each("sp_wings", lambda k: lay((0, flutter(13 + 4 * k, 36, 260, 3200, 11 + k), 1, -0.3), (0.5, flutter(9, 38, 300, 3600, 15 + k), 0.6, 0.4)), range(2), wet=0.06, size=0.7)
each("sp_cricket", lambda k: lay(*[(0.27 * i, chirp(4350 + 130 * k, 4 + k % 2), 1 - 0.15 * i) for i in range(2 + k)]), range(3), wet=0.14, size=1.2)
each("sp_owl", lambda k: band(ours("fu_owl", k, 0.96), 250, 1400), range(3), wet=0.2, size=1.4)
each("sp_moth", lambda k: lay((0, flutter(7 + 3 * k, 17, 180, 2400, 21 + k, 0.6), 1, 0.2)), range(3), wet=0.06, size=0.6)
