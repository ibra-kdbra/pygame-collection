"""Arcadium's recorded sound effects, built from real things being struck, plucked, dropped and walked on.

    python tools/audio/effects.py                  # all of them, into arcadium/assets/audio/sfx
    python tools/audio/effects.py coin win --wav OUT
    python tools/audio/effects.py tb_splash tb_air_dusk        # some are made of finished ones, and need no recordings

Each function gives the takes of one sound, which the game plays in turn. A take is levelled to the loudness of the
synthesized sound it replaces, so the balance inside each game stays as it was. The menus are tuned to F, like the
launcher's song, and Lantern Maze to D, like its own.
"""

from __future__ import annotations

import argparse
import ast
import importlib
import math
import os
import sys
from functools import lru_cache
from pathlib import Path

import numpy as np
import pygame

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import kit  # noqa: E402
from kit import SR, band, fade, midi, noise, pan, stereo, sweep, varispeed  # noqa: E402
from songs import hit, player, syn_pluck  # noqa: E402

from arcadium.core import dsp, sfx  # noqa: E402

OUT = Path(__file__).resolve().parents[2] / "arcadium/assets/audio/sfx"
FIELD = Path(os.environ.get("ARCADIUM_FIELD_SRC", kit.SRC / "field"))        # footsteps, fire, rain: see CREDITS.md
MADE: dict = {}
LOUD = {"lm_toll": -28.0,          # only the stuff of a ferry's and a buoy's bell
        "sk_crash": -27.0, "hx_end": -17.0, "hx_land": -19.0, "hx_near": -24.0, "hx_break": -20.0, "hx_fall": -22.0, "hx_start": -22.0, "hx_best": -21.0,
        "mo_flap": -31.0, "mo_gate": -23.0, "mo_gate_blue": -23.0, "mo_close": -21.0, "mo_spark": -24.0, "mo_spark_night": -24.0, "mo_reeds": -24.0, "mo_lift": -23.0,
        "gc_lift": -30.0, "gc_land": -26.0, "gc_swap": -25.0, "gc_bad": -25.0, "gc_match": -22.0, "gc_jet": -21.0, "gc_bomb": -20.0, "gc_prism": -22.0, "gc_made": -25.0,
        "gc_level": -22.0, "gc_tick": -28.0, "gc_shuffle": -26.0, "gc_end": -23.0, "gc_best": -23.0,
        "fu_wood": -22.0, "fu_land": -23.0, "fu_let": -35.0, "fu_ring": -24.0, "fu_bead": -24.0, "fu_slat": -24.0, "fu_shut": -27.0, "fu_box": -21.5, "fu_box_few": -23.0, "fu_full": -28.0,
        "fu_even": -25.0, "fu_won": -23.0, "fu_lost": -25.0, "fu_best": -26.0, "fu_bird": -33.5, "fu_pop": -33.0, "fu_owl": -35.0, "fu_creak": -35.0, "fu_tool": -33.0, "fu_cloth": -36.0,
        "sp_turn_palm": -35.0, "sp_turn_lily": -35.0, "sp_turn_night": -35.0, "sp_fall_palm": -31.0, "sp_fall_lily": -31.0, "sp_fall_night": -31.0, "sp_bite": -24.0, "sp_gold": -22.5, "sp_snail": -24.0,
        "sp_awake": -28.0, "sp_gone": -32.0, "sp_faster": -31.0, "sp_close": -33.0, "sp_warn": -29.0, "sp_pots": -24.0, "sp_wall": -19.5, "sp_pot": -19.5, "sp_body": -20.0, "sp_leaves": -26.0,
        "sp_lost": -26.0, "sp_best": -24.0, "sp_bird": -31.0, "sp_drop": -33.0, "sp_iron": -36.0, "sp_leaf": -35.0, "sp_gecko": -34.0, "sp_fish": -32.0, "sp_frog": -33.0, "sp_plink": -33.0,
        "sp_wings": -36.0, "sp_cricket": -36.0, "sp_owl": -35.0, "sp_moth": -37.0,
        "mo_press": -23.0, "mo_hour": -29.0, "mo_hit": -23.5, "mo_splash": -20.0, "mo_best": -23.0,
        **{f"hx_wall_{p}": -20.0 for p in ("lacquer", "clockwork", "ice", "foundry", "above")},
        **{f"hx_{k}_{p}": -26.0 for p in ("lacquer", "clockwork", "ice", "foundry", "above") for k in ("beat", "off")}}      # sounds with nothing older to match


def sound(name: str, wet: float = 0.0, size: float = 0.5):
    def keep(f):
        MADE[name] = (f, wet, size)
        return f
    return keep


def field(name: str, speed: float = 1.0, sec: float | None = None) -> np.ndarray:
    x = varispeed(kit.read(FIELD / f"{name}.ogg"), speed)
    if sec:
        x = fade(x[: int(sec * SR)], 0, sec * 0.4)
    return x * (0.2 / kit._loud(FIELD / f"{name}.ogg"))


def ours(name: str, take: int = 0, speed: float = 1.0, sec: float | None = None, start: float = 0.0) -> np.ndarray:
    """One of the finished effects, as material for another: it is in the repository, so what is made of these alone can be
    made without the recordings."""
    path = OUT / f"{name}.{take}.ogg"
    if not path.exists():
        path = Path(__file__).parent / "parts" / path.name            # no game plays it any more, but another sound is made of it
    x = varispeed(kit.read(path)[int(start * SR):], speed)
    if start:
        x = fade(x, 0.004, 0)
    if sec:
        x = fade(x[: int(sec * SR)], 0, sec * 0.4)
    return x * (0.2 / kit._loud(path))


def lay(*parts) -> np.ndarray:
    """Sounds on top of one another: (seconds in, sound, gain) or with a place from left to right as well."""
    n = max(int(p[0] * SR) + len(p[1]) for p in parts)
    out = np.zeros((n, 2))
    for at, x, g, *where in parts:
        i = int(at * SR)
        out[i:i + len(x)] += pan(x, where[0] if where else 0) * g
    return out


def play(who: str, note: str | float, sec: float = 0.3, vel: float = 0.8, up: float = 0) -> np.ndarray:
    return player(who)((midi(note) if isinstance(note, str) else note) + up, sec, vel)


def rush(sec: float, hz0: float, hz1: float, peak: float = 0.4, seed: int = 1, res: float = 0.35) -> np.ndarray:
    """Air going by."""
    n = int(sec * SR)
    k = np.linspace(0, 1, n)
    cut = hz0 * (hz1 / hz0) ** k
    env = np.where(k < peak, (k / peak) ** 2, ((1 - k) / (1 - peak)) ** 1.6)
    return np.stack([band(sweep(noise(n, seed + c), cut, res), 120) for c in (0, 1)], 1) * env[:, None] * 0.6


def low(sec: float, hz0: float, hz1: float, fall: float) -> np.ndarray:
    n = int(sec * SR)
    t = np.arange(n) / SR
    f = hz1 + (hz0 - hz1) * np.exp(-t / (fall * 0.35))
    return stereo(np.sin(kit.TAU * np.cumsum(f) / SR) * np.exp(-t / fall) * np.minimum(1, t / 0.002)) * 0.4


def scale(notes: str) -> list:
    return notes.split()


# ---------------------------------------------------------------------------- the menus
@sound("hover", 0.06)
def hover():
    """Running along the shelf with a mallet: each thing you pass is the next note."""
    return [lay((0, play("marimba", n, 0.09, 0.5), 1)) for n in scale("F5 A5 C6 D6 C6 A5")]


@sound("click", 0.06)
def click():
    return [lay((0, hit("Claves1_Hit_v2", 0.12), 0.5), (0, play("xylo", "C6", 0.12), 0.8), (0.045, play("marimba", n, 0.2), 0.9)) for n in scale("F6 A5 F6")]


@sound("tick", 0.04)
def tick():
    return [lay((0, hit("Claves1_Hit_v1", 0.08, s), 1), (0, play("xylo", "C7", 0.05, 0.4), 0.3)) for s in (1.0, 1.06, 0.95)]


@sound("toggle", 0.05)
def toggle():
    return [lay((0, hit("LogDrumHi_MedM_v2", 0.15, 1.5), 1), (0.05, play("marimba", n, 0.12), 0.8)) for n in ("C6", "D6")]


@sound("open", 0.14)
def open_():
    return [lay(*[(0.045 * i, play("harp", n, 0.25, 0.7), 1, i * 0.25 - 0.3) for i, n in enumerate(scale(s))], (0, field("cloth-1", 1.3, 0.25), 0.25))
            for s in ("F5 A5 C6 F6", "F5 C6 D6 F6")]


@sound("back", 0.1)
def back():
    return [lay((0, play("marimba", "C6", 0.1), 0.9), (0.06, play("marimba", n, 0.2), 1), (0, field("cloth-2", 1.2, 0.2), 0.2)) for n in ("F5", "A5")]


@sound("error", 0.06)
def error():
    """No. (Two plucks that do not get on.)"""
    return [lay(*[(at, play("cello_pizz", n, 0.12, 0.9), 1) for at, n in ((0, "F3"), (0, "E3"), (0.13, "E3"), (0.13, "Eb3"))], (0, hit("LogDrumLo_MedM_v2", 0.2), 0.6), (0.13, hit("LogDrumLo_MedM_v2", 0.25, 0.85), 0.7))]


# ---------------------------------------------------------------------------- good things
@sound("coin", 0.12)
def coin():
    return [lay((0, play("glock", a, 0.1, 0.8), 0.7), (0.07, play("glock", b, 0.5, 0.9), 1), (0.07, hit("Triangle6-HitM_v1", 0.4, 1.2), 0.25)) for a, b in (("C7", "F7"), ("D7", "G7"), ("A6", "D7"))]


@sound("pickup", 0.12)
def pickup():
    return [lay(*[(0.05 * i, play("marimba", n, 0.15), 1) for i, n in enumerate(scale(s))], (0.1, play("glock", scale(s)[-1], 0.4, 0.6), 0.5, 0.2)) for s in ("C6 F6 A6", "A5 D6 F6", "C6 G6 C7")]


@sound("score", 0.12)
def score():
    return [lay((0, play("glock", n, 0.4, 0.8), 1), (0, play("violins_pizz", n, 0.2, 0.8, -12), 0.8)) for n in ("F6", "A6", "C7")]


@sound("bell", 0.2, 0.9)
def bell():
    return [lay((0, play("glock", "F6", 1.6, 0.9), 1), (0, play("glock", "C7", 1.6, 0.6), 0.4), (0, hit("Triangle3-HitFM_v1", 1.4), 0.3))]


@sound("powerup", 0.2, 0.9)
def powerup():
    run = scale("F4 A4 C5 F5 A5 C6 F6 A6")
    return [lay(*[(0.045 * i, play("harp", n, 0.5, 0.85), 0.9, i * 0.2 - 0.7) for i, n in enumerate(run)], (0.1, hit("BellTree_Stroke1", 1.2), 0.4, 0.4),
                *[(0.36, play("violins", n, 0.5, 0.9), 0.45) for n in ("A5", "C6")], (0.36, hit("Triangle3-Hit_v1", 0.8), 0.3))]


@sound("win", 0.22, 1.2)
def win():
    """The whole band stands up: ta ta-ta TAA."""
    out = []
    for at, sec, top in ((0, 0.12, "C5"), (0.2, 0.08, "F5"), (0.32, 0.08, "A5"), (0.44, 1.1, "C6")):
        last = sec > 1
        out += [(at, play("horn", top, sec, 0.95, -12), 1, -0.2), (at, play("violins", top, sec, 0.95), 0.7, 0.3), (at, play("glock", top, max(sec, 0.3), 0.8, 12), 0.35),
                (at, play("cello_spic" if not last else "cello", "F3", sec, 0.95), 0.6), (at, hit("Snare2-HitSN_v7", 0.2), 0.3 if not last else 0.7)]
    out += [(0.44, play("horn", "A4", 1.1, 0.95), 0.7), (0.44, play("violins", "F5", 1.1, 0.95), 0.6), (0.44, play("violins", "A5", 1.1, 0.95), 0.5),
            (0.44, hit("cymbal-crash1_ff", 1.8), 0.5), (0.44, hit("BDrumNewhit_v6", 0.8), 0.9)]
    out += [(0.6 + 0.05 * i, play("harp", n, 0.6, 0.7), 0.4, 0.4 - 0.1 * i) for i, n in enumerate(scale("F5 A5 C6 F6 A6 C7 F7"))]
    return [fade(lay(*out), 0, 0.6)]


# ---------------------------------------------------------------------------- bad things
@sound("lose", 0.14, 0.9)
def lose():
    """Oh well. A horn that has heard it all before, sinking a little further each time."""
    out = []
    for i, (n, sec) in enumerate((("C4", 0.24), ("B3", 0.24), ("Bb3", 0.24), ("A3", 0.95))):
        x = play("horn", n, sec, 0.8)
        if sec > 0.5:                                                              # the last one gives up altogether
            t = np.arange(len(x)) / SR
            pos = np.cumsum(2 ** ((-0.35 * np.sin(kit.TAU * 5.5 * t) - 2.2 * np.clip((t - 0.4) / 0.7, 0, 1) ** 2) / 12))
            x = np.stack([np.interp(pos, np.arange(len(x)), x[:, c]) for c in (0, 1)], 1)
        out += [(0.29 * i, x, 1), (0.29 * i, play("cello_pizz", n, 0.25, 0.9, -12), 0.8)]
    return [lay(*out, (0.87, hit("BDrumNewhit_v4", 0.7), 0.7))]


@sound("hit", 0.08)
def hit_():
    return [lay((0, field(f"thud-{k}", 0.95), 0.9), (0, hit("Conga-HitN_v3", 0.2, 0.7), 0.7), (0, hit("Snare2-HitNS_v5", 0.1), 0.35), (0, low(0.18, 170, 62, 0.07), 0.8)) for k in (1, 2, 3)]


@sound("hurt", 0.08)
def hurt():
    return [lay((0, field(f"flesh-{k}"), 0.8), (0, play("cello_pizz", n, 0.12, 0.95), 0.8), (0.03, play("xylo", n, 0.1, 0.8, 24), 0.35), (0, low(0.15, 200, 80, 0.06), 0.5)) for k, n in ((1, "Eb3"), (2, "D3"), (3, "E3"))]


@sound("explode", 0.16, 1.0)
def explode():
    n = int(1.5 * SR)
    t = np.arange(n) / SR
    fire = np.stack([sweep(noise(n, 40 + c), 260 + 5200 * np.exp(-t / 0.11), 0.1) for c in (0, 1)], 1) * (np.exp(-t / 0.26) * np.minimum(1, t / 0.002))[:, None]
    rng = np.random.default_rng(6)
    bits = [(float(at), field(f"mine-{1 + k % 5}", float(rng.uniform(1.2, 2.2)), 0.18), 0.35 * (1 - at), float(rng.uniform(-0.8, 0.8))) for k, at in enumerate(rng.uniform(0.18, 0.9, 9))]
    return [lay((0, kit.drive(fire, 2.2), 0.55), (0, hit("BDrumNewhit_v7", 1.2, 0.8), 1), (0, low(0.9, 120, 34, 0.35), 1.1), (0, field("thud-4", 0.7), 0.8), *bits)]


@sound("boom", 0.2, 1.2)
def boom():
    return [lay((0, hit("BDrumNewhit_v7", 1.4, 0.75), 1), (0, hit("BDrumNewhit_v5", 1.0, 0.5), 0.6), (0, low(1.1, 95, 32, 0.4), 1), (0, field("thunder-2", 0.9, 1.4), 0.3))]


@sound("heartbeat", 0.05)
def heartbeat():
    return [lay((0, hit("BDrumNewhit_v3", 0.3, 0.9), 1), (0, low(0.2, 80, 48, 0.09), 0.9), (0.2, hit("BDrumNewhit_v2", 0.3, 0.8), 0.7), (0.2, low(0.2, 70, 44, 0.09), 0.6))]


# ---------------------------------------------------------------------------- things that move
@sound("whoosh", 0.08)
def whoosh():
    return [lay((0, rush(0.38, 380, 2600 * k, 0.45, s), 1), (0.08, field(f"swing-{s}", 0.6), 0.35)) for s, k in ((1, 1.0), (2, 1.25), (3, 0.85))]


@sound("swap", 0.04)
def swap():
    return [lay((0, rush(0.12, 900, 3800, 0.5, s), 0.5), (0.05, hit("LogDrumHi_MedM_v1", 0.12, 1.4 + 0.1 * s), 1)) for s in (1, 2, 3)]


@sound("pop", 0.05)
def pop():
    return [lay((0, low(0.09, 260 * k, 760 * k, 0.03), 1), (0, play("marimba", n, 0.08, 0.7), 0.6), (0, hit("Claves1_Hit_v1", 0.04), 0.3)) for k, n in ((1, "C6"), (1.1, "D6"), (0.92, "A5"))]


@sound("land", 0.05)
def land():
    return [lay((0, field(f"thud-{k}", 1.1), 0.8), (0, low(0.12, 130, 60, 0.05), 0.8), (0, field(f"step-dirt-{k}", 1.0), 0.4)) for k in (2, 3, 5)]


@sound("zap", 0.12)
def zap():
    """Close! A bright flick upwards."""
    return [lay(*[(0.028 * i, stereo(syn_pluck(midi(n), 0.1, 0.95)), 0.8, 0.5 - 0.35 * i) for i, n in enumerate(scale(s))], (0, rush(0.2, 1500, 7000, 0.3, 5), 0.3), (0.08, play("glock", scale(s)[-1], 0.3, 0.7, 12), 0.25))
            for s in ("A4 E5 A5 C6", "C5 G5 C6 E6", "D5 A5 C6 F6")]


# ---------------------------------------------------------------------------- Neon Highway
@sound("nh_crash", 0.14, 0.9)
def nh_crash():
    """Metal, glass and a wheel trim going its own way."""
    out = []
    for take in range(2):
        rng = np.random.default_rng(take + 3)
        glass = [(float(at), play("glock", float(rng.uniform(96, 112)), 0.12, 0.7), float(rng.uniform(0.1, 0.35)), float(rng.uniform(-0.9, 0.9))) for at in rng.exponential(0.16, 22) + 0.03]
        trim = [(0.42 + sum(0.13 * 0.86 ** j for j in range(k)), hit("BrakeDrum1_Hammer_v1", 0.16, 1.7 + 0.03 * k), 0.24 * 0.86 ** k, 0.2 + 0.07 * k) for k in range(9)]
        out.append(lay((0, hit("BrakeDrum1_Hammer_v3", 0.6, 0.55), 0.9, -0.2), (0.015, hit("Anvil_Hit1_v3", 0.5, 0.5), 0.6, 0.3), (0, hit("BDrumNewhit_v7", 0.8, 0.9), 1), (0, low(0.5, 150, 45, 0.18), 1),
                       (0, kit.drive(rush(0.7, 5000, 400, 0.02, take), 3), 0.6), (0.05, field(f"clang-{take + 1}", 0.6), 0.5), *glass, *trim))
    return out


@sound("nh_rumble", 0)
def nh_rumble():
    return [lay((0, band(field(f"step-sand-{k}", 0.8, 0.16), 0, 2600), 1), (0, low(0.1, 90, 60, 0.05), 0.7)) for k in (1, 2, 3, 4)]


@sound("nh_tick", 0.05)
def nh_tick():
    return [lay((0, hit("Cowbell1_Hit_v2", 0.1, 1.5), 0.7), (0, play("xylo", "A6", 0.08), 0.8))]


# ---------------------------------------------------------------------------- Lantern Maze
def steps(files: list, speed: float, *more):
    return [lay((0, field(f, speed * (1 + 0.03 * (i % 3 - 1))), 1), *[(at, make(i), g) for at, make, g in more]) for i, f in enumerate(files)]


@sound("lm_step_stone", 0.2, 1.1)
def lm_step_stone():
    return steps([f"step-rock-{k}" for k in (1, 2, 3, 4, 5, 6)], 0.95, (0, lambda i: low(0.08, 130, 70, 0.03), 0.4))


@sound("lm_step_brick", 0.08)
def lm_step_brick():
    return steps(["step-wood-1", "step-wood-2", "step-wood-3", "step-wood-4", "step-wood-5"], 0.85, (0, lambda i: field(f"step-sand-{i % 5 + 1}", 1.1, 0.14), 0.4))


@sound("lm_step_earth", 0.05)
def lm_step_earth():
    return steps([f"step-dirt-{k}" for k in (1, 2, 4, 6, 7, 8)], 0.95, (0.02, lambda i: field(f"step-forest-{i % 2 + 1}", 1.1, 0.2), 0.3))


@sound("lm_step_water", 0.22, 1.2)
def lm_step_water():
    return steps(["step-water-1", "step-water-2", "step-water-3"], 1.0, (0, lambda i: low(0.1, 120, 70, 0.04), 0.3))


@sound("lm_step_wet", 0.2, 1.2)
def lm_step_wet():
    return steps(["step-rock-2", "step-rock-4", "step-rock-6"], 0.9, (0.02, lambda i: field(f"step-water-{i + 1}", 1.4, 0.18), 0.35))


@sound("lm_step_rock", 0.26, 1.6)
def lm_step_rock():
    return steps([f"step-rock-{k}" for k in (7, 1, 3, 5)], 0.75, (0, lambda i: low(0.14, 105, 52, 0.06), 0.7))


@sound("lm_bump", 0.12)
def lm_bump():
    return [lay((0, field(f"thud-{k}", 0.85), 1), (0.03, field(f"clang-{k}", 1.7, 0.12), 0.3), (0.1, field(f"clang-{k + 1}", 1.9, 0.1), 0.16)) for k in (1, 2, 3)]


@sound("lm_swish", 0.1)
def lm_swish():
    return [lay((0, field(f"cloth-{k}", 1.0, 0.4), 1), (0.05, rush(0.25, 400, 1400, 0.4, k), 0.4)) for k in (1, 2, 3, 4)]


@sound("lm_paper", 0.05)
def lm_paper():
    return [lay((0, band(field(f"cloth-{k}", 1.9, 0.3), 1400, tilt=3), 1), (0.09, band(field(f"reap-{k}", 1.7, 0.2), 1800), 0.5)) for k in (1, 2, 3)]


@sound("lm_beam", 0.22, 1.2)
def lm_beam():
    return [field(f"creak-{k}", 0.8) for k in (1, 2, 3)]


@sound("lm_chain", 0.3, 1.6)
def lm_chain():
    rng = np.random.default_rng(5)
    return [lay(*[(0.08 * k + float(rng.uniform(0, 0.05)), field(f"clang-{k % 5 + 1}", float(rng.uniform(1.3, 1.9)), 0.16), 0.9 - 0.08 * k, 0.1 * k - 0.4) for k in range(9)]) for _ in range(2)]


@sound("lm_slab", 0.3, 1.8)
def lm_slab():
    return [lay((0, field("dig-1", 0.55), 1), (0.35, field("mine-3", 0.5), 0.6), (0.9, field("thud-5", 0.6), 0.9), (0.9, low(0.5, 90, 40, 0.2), 0.8))]


@sound("lm_owl", 0.35, 2.0)
def lm_owl():
    return [field(f"owl-{k}") for k in (1, 2, 3)]


@sound("lm_toll", 0.35, 2.4)
def lm_toll():
    return [lay((0, play("glock", "D5", 2.4, 0.8, -12), 1), (0, varispeed(play("glock", "D5", 2.4, 0.8), 0.25)[: 3 * SR], 0.6))]


@sound("lm_crystal", 0.2, 1.2)
def lm_crystal():
    return [lay(*[(0.04 * i, play("glock", n, 0.8, 0.8), 0.9 - 0.15 * i, 0.2 * i - 0.2) for i, n in enumerate(scale("D5 A5 D6"))], (0, hit("Triangle6-Hit_v1", 0.7), 0.25))]


@sound("lm_cluster", 0.25, 1.4)
def lm_cluster():
    return [lay(*[(0.045 * i, play("glock", n, 1.2, 0.85), 0.9 - 0.08 * i, 0.2 * i - 0.5) for i, n in enumerate(scale("D5 F#5 A5 D6 F#6 A6"))],
                *[(0.045 * i, play("harp", n, 1.0, 0.8, -12), 0.6) for i, n in enumerate(scale("D5 A5 D6"))], (0, field("mine-1", 1.3), 0.35), (0.05, hit("BellTree_Stroke2", 1.0), 0.25))]


@sound("lm_hum", 0.3, 1.6)
def lm_hum():
    return [lay((0, play("flute", "D4", 0.45, 0.6), 1), (0, play("violins", "D5", 0.45, 0.4), 0.25), (0.02, play("glock", "D5", 0.6, 0.5), 0.3))]


@sound("lm_through", 0.3, 2.0)
def lm_through():
    run = scale("D3 A3 D4 F#4 A4 D5 F#5 A5 D6 F#6 A6 D7")
    return [lay(*[(0.055 * i, play("harp", n, 1.2, 0.85), 0.9, i * 0.13 - 0.7) for i, n in enumerate(run)], (0, rush(1.0, 300, 4200, 0.7, 3), 0.5), (0.3, hit("BellTree_Stroke3", 1.6), 0.4),
                *[(0.4, play("violins", n, 1.0, 0.7), 0.4) for n in ("D5", "F#5", "A5")], (0, hit("BDrumNewhit_v5", 0.9), 0.6))]


@sound("lm_out", 0.2, 1.2)
def lm_out():
    return [lay((0, rush(0.3, 900, 200, 0.1, 1), 0.8), (0.28, field("clang-2", 1.5, 0.15), 0.3), (0.36, field("clang-4", 1.6, 0.15), 0.25), (0.6, rush(0.9, 5200, 1800, 0.04, 2, 0.1), 0.35),
                *[(0.35 + 0.22 * i, play("cello_pizz", n, 0.3, 0.8), 0.8) for i, n in enumerate(scale("F3 E3 Eb3 D3"))])]


@sound("lm_dark", 0.35, 2.4)
def lm_dark():
    return [lay((0, play("cello", "D3", 1.2, 0.8), 1), (0, play("cello", "F3", 1.2, 0.7), 0.7), (0.6, play("cello", "A2", 1.7, 0.8), 1), (0.6, hit("BDrumNewhit_v4", 1.0, 0.8), 0.8))]


# ---------------------------------------------------------------------------- finishing, and what goes on and on
@lru_cache(maxsize=1)
def _games() -> dict:
    """The sounds the games make for themselves: their ``SHOTS``, and what they ``define`` or list as ``name: dict(...)``."""
    out = {}
    for p in sorted((Path(sfx.__file__).parents[1] / "games").glob("*/*.py")):
        if p.name == "sound.py":
            out.update(getattr(importlib.import_module(f"arcadium.games.{p.parent.name}.sound"), "SHOTS", {}))
        for n in ast.walk(ast.parse(p.read_text())):
            found = []
            if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "define" and n.args:
                found = [(n.args[0], n.keywords)]
            elif isinstance(n, ast.Dict):
                found = [(k, v.keywords) for k, v in zip(n.keys, n.values, strict=True) if isinstance(v, ast.Call) and getattr(v.func, "id", "") == "dict"]
            for k, words in found:
                try:
                    out.setdefault(ast.literal_eval(k), sfx.Sfx(**{w.arg: ast.literal_eval(w.value) for w in words}))
                except (TypeError, ValueError):          # not a sound, or not written out in full
                    pass
    return {k: sfx.Sfx(**v) if isinstance(v, dict) else v for k, v in out.items()}


def previous(name: str) -> float:
    """How loud the synthesized sound of this name is."""
    if name in LOUD:
        return LOUD[name]
    source = sfx.RECIPES.get(name) or _games().get(name)
    return dsp.loudness(sfx.render(source, SR, 1.0, 0, name), SR)


def finish(x: np.ndarray, wet: float, size: float, loud: float) -> np.ndarray:
    x = band(x, 32)
    if wet:
        ir = kit.room(size, 6500, 4, 0.006)
        n = len(x) + len(ir)
        tail = np.fft.irfft(np.fft.rfft(x, n, axis=0) * np.fft.rfft(ir, n, axis=0), n, axis=0)
        tail[: len(x)] += x / max(wet, 1e-3)
        x = tail
    level = np.abs(x).max(axis=1)
    last = np.nonzero(level > 0.0016 * level.max())[0][-1]
    x = fade(x[: last + 1], 0, 0.03)
    x = x * kit.db(loud - dsp.loudness(x, SR))
    peak = np.abs(x).max()
    return np.tanh(x / 0.9) * 0.9 if peak > 0.8 else x


BEDS = {            # loops that are recordings: (file, low cut, high cut, how much of the synthesized loop stays under it)
    "nh_rain": ("rain-1", 200, 0, 0.0), "lm_burn": ("fire-1", 150, 0, 0.15),
    "lm_air_roots": ("crickets-1", 200, 7000, 0.6), "lm_air_cisterns": ("lake-1", 80, 5000, 0.5),
    "mt_air_meadow": ("birds-1", 150, 0, 0.35), "mt_air_dusk": ("lake-1", 60, 6000, 0.4), "mt_air_orchard": ("leaves-1", 120, 0, 0.4),
    "mt_air_lantern": ("crickets-1", 200, 8000, 0.4), "mt_stream": ("lake-1", 300, 0, 0.6),
    "sk_air_rooftops": ("breeze-1", 80, 0, 0.6), "sh_air_graveyard": ("crickets-1", 200, 7000, 0.4), "sh_air_roofs": ("breeze-1", 60, 0, 0.5),
    "wr_air_nature": ("birds-1", 150, 0, 0.5), "wr_air_home": ("fire-1", 100, 0, 0.4), "wr_air_travel": ("lake-1", 60, 0, 0.5),
    "dr_breeze": ("breeze-1", 100, 0, 0.3), "dr_crickets": ("crickets-1", 200, 9000, 0.2),
    "hx_bed_lacquer": ("underwater-1", 40, 5000, 0.2), "hx_bed_clockwork": ("breeze-1", 40, 1500, 0.2), "hx_bed_ice": ("breeze-1", 300, 0, 0.3),
    "hx_bed_foundry": ("fire-1", 60, 0, 0.1), "hx_bed_above": ("breeze-1", 60, 0, 0.3),
    "mo_water": ("lake-1", 110, 0, 0.0), "mo_flame": ("fire-1", 80, 3200, 0.0), "mo_wind": ("breeze-1", 120, 0, 0.0), "gc_water": ("lake-1", 200, 0, 0.35)}
SKIP = {"mo_water": 10.5, "gc_water": 17.1}      # seconds to leave out: something plops by the microphone 9.7 s into the lake, and again at 12
FAST = {"gc_water": 1.25}      # played quicker: a smaller stream


MIXES = {           # and loops mixed from finished ones: (((loop, low cut, high cut, how loud), ...), how much of the synthesized loop)
    "tb_air_meadow": ((("mt_stream", 200, 7000, 1.0), ("mt_air_meadow", 1500, 0, 0.5)), 0.35),
    "tb_air_dusk": ((("mt_air_dusk", 60, 3000, 1.0), ("mt_air_lantern", 1500, 8000, 0.45)), 0.5),
    "tb_air_frost": ((("dr_breeze", 90, 0, 1.0),), 0.6), "tb_air_neon": ((("lm_air_cisterns", 90, 4000, 1.0),), 1.3),
    "ne_air_motel": ((("mt_stream", 500, 7000, 0.5), ("nh_rain", 900, 6000, 0.3)), 1.2), "ne_air_diner": ((("sk_air_rooftops", 90, 4000, 0.6),), 1.3),
    "ne_air_lucky": ((("dr_breeze", 90, 0, 0.8),), 1.0),
    "ed_air_undercroft": ((("lm_air_roots", 60, 3500, 1.0),), 0.8), "ed_air_hollow": ((("dr_breeze", 60, 1400, 1.0),), 0.9),
    "ed_air_sunken": ((("lm_air_cisterns", 60, 5000, 1.0), ("mt_stream", 300, 5000, 0.35)), 0.7), "ed_burn": ((("lm_burn", 60, 0, 1.0),), 0.4),
    "ad_air_thaw": ((("dr_breeze", 400, 0, 0.7), ("lm_air_cisterns", 60, 900, 0.5)), 1.2), "ad_air_forge": ((("lm_burn", 200, 6000, 0.5), ("sk_air_rooftops", 40, 700, 0.6)), 1.2),
    "ad_air_reef": ((("mt_stream", 200, 3000, 0.45), ("tb_air_dusk", 80, 2500, 0.5)), 1.2),
    "pd_air_garden": ((("mt_air_orchard", 200, 7000, 0.7), ("mt_air_meadow", 1200, 0, 0.45), ("mt_stream", 400, 4000, 0.2)), 0.9), "pd_air_salon": ((("lm_burn", 100, 7000, 0.8),), 1.1),
    "pd_air_midnight": ((("sk_air_rooftops", 60, 2500, 0.7),), 1.2), "pd_air_terrace": ((("mt_air_dusk", 80, 3500, 0.8), ("dr_breeze", 200, 3000, 0.4)), 1.0),
    "bf_air_dawn": ((("dr_breeze", 120, 1800, 0.6), ("mt_air_meadow", 1800, 0, 0.35)), 0.9), "bf_air_noon": ((("mt_air_dusk", 90, 5000, 0.8), ("lm_air_cisterns", 200, 5000, 0.5)), 0.8),
    "bf_air_dusk": ((("sk_air_rooftops", 90, 2600, 0.6),), 1.2), "bf_air_aurora": ((("dr_breeze", 110, 0, 1.0),), 0.8),
    "bf_air_eclipse": ((("dr_breeze", 140, 4000, 0.8), ("dr_crickets", 1500, 9000, 0.25)), 0.8)}


def finished(name: str) -> np.ndarray:
    """A loop as the game has it: its pieces, each running into the next."""
    path = OUT.parent / "loops" / f"{name}.ogg"
    from arcadium.core import recorded

    pygame.mixer.init(SR, -16, 2, 512)
    x = recorded.read(path) / 32768
    return x / 10 ** (dsp.loudness(x, SR) / 20)


def bed(name: str, old: np.ndarray) -> tuple:
    """What a loop is made of besides the synthesized one, and how much of that is kept."""
    if name in BEDS:
        file, lo, hi, under = BEDS[name]
        x = band(varispeed(kit.read(FIELD / f"{file}.ogg")[int(SKIP.get(name, 0) * SR):], FAST.get(name, 1.0)), lo, hi)
        return x, under
    parts, under = MIXES[name]
    n = 2 * len(old) + SR
    return sum(band(np.tile(x, (n // len(x) + 1, 1))[:n], lo, hi) * k for x, lo, hi, k in ((finished(file), lo, hi, k) for file, lo, hi, k in parts)), under


def beds(only=()) -> dict:
    made = {}
    for g in ("lantern_maze", "marble_tilt", "skyline_stack", "spectre_hunter", "word_rescue", "dune_runner", "block_roll", "neon_arena", "depths", "hex_pulse", "astro_drift", "flutter", "gem_cascade", "paddle_duel", "blockfall"):
        made.update(importlib.import_module(f"arcadium.games.{g}.sound").loops())
    made["nh_rain"] = importlib.import_module("arcadium.games.neon_highway.sound").rain
    missing = {*BEDS, *MIXES} - set(made)
    if missing:
        raise KeyError(f"no such loops: {sorted(missing)}; there are {sorted(made)}")
    out = {}
    for name in only or (*BEDS, *MIXES):
        old = np.asarray(made[name](SR), dtype=float)
        x, under = bed(name, old)
        k, n = SR, (min(len(x) - SR, 24 * SR) // len(old)) * len(old) or len(old)
        ramp = np.sin(np.linspace(0, math.pi / 2, k))[:, None]
        y = x[: n].copy()
        y[:k] = y[:k] * ramp + x[n:n + k] * ramp[::-1]                             # the end runs into the beginning
        y *= kit.db(dsp.loudness(old, SR) - dsp.loudness(y, SR))
        out[name] = y * (1 - 0.4 * under) + np.tile(old, (n // len(old), 1)) * under
        out[name] *= min(1.0, 0.95 / np.abs(out[name]).max())
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sounds", nargs="*")
    ap.add_argument("--wav", type=Path)
    args = ap.parse_args()
    from effects import MADE        # this file runs as the main program; the others fill in the copy they import
    from more_effects import add    # noqa: F401 - registers the rest

    for name, (make, wet, size) in MADE.items():
        if args.sounds and name not in args.sounds:
            continue
        loud = previous(name)
        for old in OUT.glob(f"{name}.*.ogg"):
            old.unlink()
        takes = [finish(x, wet, size, loud) for x in make()]
        for i, x in enumerate(takes):
            kit.write(OUT / f"{name}.{i}.ogg", x, 5)
        if args.wav:
            args.wav.mkdir(parents=True, exist_ok=True)
            kit.write_wav(args.wav / f"{name}.wav", np.concatenate([np.concatenate([x, np.zeros((SR // 4, 2))]) for x in takes]))
        print(f"{name:16} {len(takes)} takes  {len(takes[0]) / SR:5.2f} s  {dsp.loudness(takes[0], SR):6.1f} (was {loud:6.1f})  peak {max(np.abs(x).max() for x in takes):.2f}")
    named = [n for n in args.sounds if n in BEDS or n in MIXES]
    if named or not args.sounds or "loops" in args.sounds:
        for name, x in beds(() if "loops" in args.sounds else named).items():
            kit.write_looped(OUT.parent / "loops" / f"{name}.ogg", x, 3)
            print(f"{name:16} loop {len(x) / SR:5.1f} s")


if __name__ == "__main__":
    main()
