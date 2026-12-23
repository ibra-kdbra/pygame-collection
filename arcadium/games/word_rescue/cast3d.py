"""Word Rescue's explorer, balloons and safety net for the engine, modelled and posed in code.

``pose`` returns pieces as (mesh, material, matrix, tint) ready for ``Renderer3D.draw``. Without a GL context the
pieces are plain ``MeshData``, so tests can measure a pose. The explorer is a painted wooden toy, 1.53 units from its
soles to the top of its hat; it hangs from the balloons' knot by a rope in each hand.
"""

from __future__ import annotations

import math

import numpy as np

from ...engine import math3d as m3
from ...engine import mesh, textures
from ...engine.figure import Figure, between, limb
from ...engine.fx3d import hoop
from ...engine.material import Material, srgb_to_linear
from .art import BALLOON_COLORS

TALL = 1.53                    # soles to the top of the hat
HEAD = (0.0, 1.09, 0.0)        # the middle of the head, and its radius
HEAD_R = 0.255
SHOULDER = (0.17, 0.775)       # out to the side, up
UPPER, FORE = 0.25, 0.25
HANDS = (0.45, 1.13)           # where the hands hold the ropes: out, up
KNOT_UP = 0.25                 # the balloons' knot above the hat
SEAT = 0.35                    # the soles hang this far below what it sits on
MOODS = ("neutral", "worried", "scared", "happy", "dizzy")
NET_HALF, NET_DEEP = 1.36, 0.38    # the net's posts stand this far out and this far front and back
NET_RIM = 0.52                 # the rim above the page's floor

# each balloon round the knot: across, up from the knot, depth (the classic layout, with room to go round in 3D)
SPOTS = ((-0.74, 1.12, -0.12), (0.0, 1.5, 0.12), (0.74, 1.12, -0.12), (-0.36, 0.7, 0.3), (0.36, 0.7, 0.3), (0.0, 1.02, -0.42))
BALLOON = (0.345, 0.4)         # a balloon's half width and half height


def _on_head(across: float, up: float, out: float = 0.0):
    """A point on the face: angles across and up from straight ahead, ``out`` above the skin."""
    r = HEAD_R + out
    return np.array([r * math.sin(across) * math.cos(up), r * math.sin(up), r * math.cos(across) * math.cos(up)])


class Explorer(Figure):
    """A little explorer: a wide straw hat, a red scarf, a rucksack, and a face that shows how things are going."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        paint = dict(roughness=0.42)
        self.skin = Material("skin", base_color=(255, 206, 164), **paint)
        self.shirt = Material("shirt", base_color=(38, 170, 164), **paint)
        self.trouser = Material("trousers", base_color=(54, 72, 134), **paint)
        self.boot = Material("boots", base_color=(112, 66, 48), roughness=0.35)
        self.straw = Material("straw", base_color=(240, 192, 104), roughness=0.62, double_sided=True)
        self.band = Material("band", base_color=(168, 78, 54), **paint)
        self.scarf = Material("scarf", base_color=(238, 66, 78), roughness=0.55)
        self.pack = Material("pack", base_color=(246, 138, 58), roughness=0.55)
        self.strap = Material("strap", base_color=(126, 76, 52), roughness=0.5)
        self.gold = Material("gold", base_color=(255, 206, 96), metallic=0.8, roughness=0.3)
        self.hair = Material("hair", base_color=(104, 58, 42), roughness=0.6)
        self.ink = Material("face", base_color=(44, 26, 44), roughness=0.2)
        self.white = Material("eyes", base_color=(255, 255, 255), roughness=0.25)
        self.blush = Material("blush", base_color=(255, 142, 130), roughness=0.55)
        self.tongue = Material("tongue", base_color=(236, 92, 104), roughness=0.4)
        self.rope = Material("rope", base_color=(236, 214, 170), roughness=0.85)

        t = self.tube
        at = m3.translate
        self.body = t([(0.42, 0.15, 0.125), (0.5, 0.185, 0.15), (0.62, 0.19, 0.155), (0.74, 0.18, 0.145), (0.82, 0.13, 0.115),
                       (0.86, 0.07, 0.07)], 22)
        self.hips = t([(0.36, 0.12, 0.105), (0.42, 0.168, 0.14), (0.5, 0.188, 0.153)], 22)
        self.belt = t([(0.49, 0.193, 0.158), (0.545, 0.196, 0.161)], 22)
        self.buckle = self.mk(mesh.extrude([(-0.035, 0.485), (0.035, 0.485), (0.035, 0.55), (-0.035, 0.55)], 0.02, 0.005)[0]
                              .transformed(at(0, 0, 0.155)))
        cross = []
        for s in (-1, 1):
            cross.append(mesh.sweep([(s * 0.12, 0.83, 0.075), (s * 0.115, 0.75, 0.13), (s * 0.02, 0.66, 0.163), (-s * 0.1, 0.56, 0.148)],
                                    0.02, 6))
        self.straps = self.mk(mesh.merge(cross))
        self.rucksack = self.mk(mesh.merge([mesh.extrude(_round_box(0.4, 0.4, 0.1), 0.16, 0.03)[k].transformed(at(0, 0.66, -0.31))
                                            for k in (0, 1)]))
        self.bedroll = self.mk(mesh.cylinder(0.075, 0.46, 18).transformed(at(0, 0.9, -0.2) @ m3.rotate_z(math.pi / 2)))
        self.head = self.mk(mesh.sphere(HEAD_R, 32, 20))
        self.ears = self.mk(mesh.merge([mesh.sphere(0.05, 12, 8).transformed(at(s * (HEAD_R - 0.005), -0.02, 0)) for s in (-1, 1)]))
        self.nose = self.mk(mesh.sphere(0.03, 12, 8).transformed(at(*_on_head(0, -0.06, 0.008))))
        self.locks = self.mk(mesh.merge([
            mesh.sphere(HEAD_R * 1.03, 28, 16).transformed(at(0, 0.02, -0.035) @ m3.scale(1.0, 0.98, 0.98)),
            mesh.sphere(HEAD_R * 0.905, 28, 16).transformed(at(0, 0.081, 0.012)),              # down to the fringe, for when the hat is off
            *(mesh.sphere(0.055, 10, 8).transformed(at(*_on_head(a, 0.42, -0.015)) @ m3.scale(1.0, 0.8, 0.6)) for a in (-0.62, -0.28, 0.1, 0.46))]))
        # the hat: a wide brim with a gentle wave, and a dented crown
        rim = [(0.0, 0.235), (0.004, 0.34), (0.012, 0.435), (0.03, 0.45), (0.022, 0.43), (0.016, 0.34), (0.014, 0.23)]
        self.brim = self.mk(mesh.loft([[(x, y + (0.035 * math.cos(2 * math.atan2(z, x)) if r > 0.25 else 0), z) for x, y, z in mesh.ring(r, r * 0.96, y, 40)]
                                       for y, r in rim], caps=False))
        self.crown = t([(0.0, 0.243, 0.235), (0.1, 0.232, 0.226), (0.22, 0.2, 0.196), (0.285, 0.15, 0.148), (0.295, 0.08, 0.08), (0.28, 0.02, 0.02)], 30)
        self.hatband = t([(0.008, 0.248, 0.24), (0.075, 0.24, 0.232)], 30, caps=False)
        self.badge = self.mk(mesh.extrude([(0, -0.04), (0.032, 0), (0, 0.04), (-0.032, 0)], 0.016, 0.004)[0].transformed(at(0, 0.045, 0.238)))
        self.wrap = self.mk(mesh.torus(0.125, 0.05, 28, 12).transformed(m3.scale(1.05, 0.9, 1.0)))
        self.tail = t([(0.0, 0.03, 0.02), (0.06, 0.045, 0.02), (0.2, 0.055, 0.018), (0.22, 0.05, 0.012)], 12)
        # limbs, built up the y axis from the joint
        self.arm = t([(0.0, 0.066, 0.066), (UPPER * 0.6, 0.06, 0.06), (UPPER, 0.055, 0.055)], 14)
        self.fore = t([(0.0, 0.056, 0.056), (FORE * 0.72, 0.054, 0.054), (FORE * 0.8, 0.06, 0.06), (FORE * 0.86, 0.05, 0.05)], 14)
        self.joint = self.ball(0.056, 14, 10)
        self.cap = self.ball(0.07, 14, 10)
        self.hand = self.ball(0.062, 16, 12)
        self.leg = t([(0.0, 0.05, 0.05), (0.02, 0.078, 0.078), (0.18, 0.074, 0.074), (0.3, 0.084, 0.084)], 16)     # hangs from the hip
        foot = [mesh.sphere(0.1, 20, 12).transformed(at(0, 0.05, 0.05) @ m3.scale(0.84, 0.72, 1.35)),
                mesh.tube([(0.02, 0.078, 0.085), (0.1, 0.08, 0.082), (0.15, 0.086, 0.088), (0.17, 0.08, 0.08)], 16)]
        self.shoe = self.mk(mesh.merge(foot))
        self.sole = self.mk(mesh.extrude([(0.092 * math.cos(a), 0.05 + 0.142 * math.sin(a)) for a in np.linspace(0, math.tau, 24, endpoint=False)],
                                         0.026, 0.006)[1].transformed(m3.rotate_x(math.pi / 2) @ m3.scale(1, 1, -1)))
        self.line = self.mk(mesh.cylinder(0.011, 1.0, 8, caps=False).transformed(at(0, 0.5, 0)))
        self.faces = {m: self._face(m) for m in MOODS}
        self.lids = {m: self._lids(k) for m, k in (("neutral", 1.0), ("worried", 1.12), ("scared", 1.36))}      # happy and dizzy eyes don't blink

    # ------------------------------------------------------------------ faces
    def _face(self, mood: str) -> list:
        """The features of a mood, as (mesh, material) in the head's frame."""
        ink, white, red = [], [], []
        at = m3.translate

        def dot(into, across, up, rx, ry, out=0.0, deep=0.012):
            n = _on_head(across, up) / HEAD_R
            turn = m3.look_at((0, 0, 0), -n, (0, 1, 0)).T
            into.append(mesh.sphere(1.0, 16, 10).transformed(at(*_on_head(across, up, out)) @ turn @ m3.scale(rx, ry, deep)))

        def line(into, pts, r=0.011, out=0.004):
            into.append(mesh.sweep([_on_head(a, u, out) for a, u in pts], r, 6))

        arc = lambda cx, cy, rx, ry, a0, a1, n=9: [(cx + rx * math.cos(a), cy + ry * math.sin(a)) for a in np.linspace(a0, a1, n)]  # noqa: E731
        ex, ey = 0.36, 0.06
        for s in (-1, 1):
            if mood == "happy":
                line(ink, arc(s * ex, ey - 0.03, 0.12, 0.13, 0.25, math.pi - 0.25), 0.014)
            elif mood == "dizzy":
                for a in (-1, 1):
                    line(ink, [(s * ex - 0.09, ey - 0.09 * a), (s * ex, ey), (s * ex + 0.09, ey + 0.09 * a)], 0.013)
            else:
                wide = {"neutral": 0.0, "worried": 0.3, "scared": 1.0}[mood]
                if wide:
                    dot(white, s * ex, ey, 0.036 + 0.012 * wide, 0.043 + 0.014 * wide, 0.0, 0.012)
                r = 0.037 - 0.01 * wide
                dot(ink, s * ex + 0.03, ey, r, r * 1.3, 0.006 if wide else 0.0, 0.012)
                dot(white, s * ex + 0.03 + 0.045, ey + 0.05, 0.009, 0.011, 0.016 if wide else 0.011, 0.006)
                lift = 0.05 + 0.05 * wide
                inner, outer = (0.32, 0.2) if wide else (0.26, 0.23)
                line(ink, [(s * (ex - 0.14), ey + inner + lift * wide), (s * ex, ey + (inner + outer) / 2 + 0.04 + lift * wide),
                           (s * (ex + 0.14), ey + outer + lift * wide * 0.3)], 0.011)
        if mood == "neutral":
            line(ink, arc(0.02, -0.26, 0.17, 0.12, math.pi + 0.35, math.tau - 0.35), 0.011)
        elif mood == "worried":
            line(ink, arc(0.02, -0.42, 0.13, 0.09, 0.35, math.pi - 0.35), 0.012)
        elif mood == "scared":
            dot(ink, 0.02, -0.38, 0.034, 0.045, 0.0, 0.012)
            dot(red, 0.02, -0.45, 0.02, 0.018, 0.006, 0.01)
        elif mood == "happy":
            mouth = arc(0.02, -0.26, 0.23, 0.26, math.pi, math.tau, 12)
            pts = [_on_head(a, u, 0.004) for a, u in mouth]
            top = [_on_head(0.02 - 0.23 + 0.46 * k / 11, -0.26, 0.004) for k in range(12)]
            grid = np.array([*top, *pts])
            idx = [i for k in range(11) for i in (k, 12 + k, 12 + k + 1, k, 12 + k + 1, k + 1)]
            nrm = grid / np.linalg.norm(grid, axis=1, keepdims=True)
            ink.append(mesh.MeshData(grid, nrm, None, idx))
            dot(red, 0.02, -0.44, 0.034, 0.018, 0.0, 0.01)
        else:
            line(ink, [(-0.17 + 0.075 * k, -0.33 + (0.045 if k % 2 else -0.045)) for k in range(6)], 0.012)
        cheeks = []
        for s in (-1, 1):
            dot(cheeks, s * 0.62, -0.16, 0.045, 0.034, -0.004, 0.01)
        return [(self.mk(mesh.merge(parts)), mat) for parts, mat in ((ink, self.ink), (white, self.white), (red, self.tongue), (cheeks, self.blush))
                if parts]

    def _lids(self, size: float) -> list:
        """Closed eyes, to lay over open ones: skin, and a line of lashes."""
        skin, ink = [], []
        for s in (-1, 1):
            across, up = s * 0.36 + 0.02, 0.06
            turn = m3.look_at((0, 0, 0), -_on_head(across, up) / HEAD_R, (0, 1, 0)).T
            skin.append(mesh.sphere(1.0, 16, 10).transformed(m3.translate(*_on_head(across, up, 0.004)) @ turn
                                                             @ m3.scale(0.045 * size, 0.054 * size, 0.018)))
            arc = np.linspace(math.pi + 0.45, math.tau - 0.45, 8)
            ink.append(mesh.sweep([_on_head(across + 0.15 * size * math.cos(a), up + 0.02 + 0.13 * size * math.sin(a), 0.022) for a in arc], 0.01, 6))
        return [(self.mk(mesh.merge(skin)), self.skin), (self.mk(mesh.merge(ink)), self.ink)]

    # ------------------------------------------------------------------ poses
    def pose(self, mood: str = "neutral", t: float = 0.0, face: float = 0.32, swing: float = 0.0, kick: float = 0.0,
             lean: float = 0.0, holding: bool = True, arms: float = 0.0, knot=None, still: bool = False, sit: float = 0.0, *,
             look=(0.0, 0.0), shut: bool = False, hat=(0.0, 0.0), wave: float = 0.0, tuck: float = 0.0):
        """The explorer about its soles. ``face`` turns it towards the word, ``swing`` swings the legs, ``kick`` makes them
        run in the air, ``lean`` tilts it about the knot, ``arms`` raises the hands when not holding (-1 down .. 1 up),
        ``sit`` puts the legs out in front (the body stays where it is: lower it by ``SEAT`` to sit on the same spot).
        ``knot`` is where the ropes meet, in the explorer's own frame (straight above the hat unless given).

        ``look`` turns the head further towards the word and up, ``shut`` closes the eyes, ``hat`` lifts the hat off the head
        and tips it, ``wave`` takes the hand on the word's side off its rope to wave (0..1), ``tuck`` pulls the legs up."""
        out = []
        put = out.append
        calm = 0.0 if still else 1.0
        root = m3.translate(0, TALL, 0) @ m3.rotate_z(lean) @ m3.translate(0, -TALL, 0)
        turn = root @ m3.rotate_y(face)
        for part, mat in ((self.hips, self.trouser), (self.body, self.shirt), (self.belt, self.strap), (self.buckle, self.gold),
                          (self.straps, self.strap), (self.rucksack, self.pack), (self.bedroll, self.scarf)):
            put((part, mat, turn, None))
        put((self.wrap, self.scarf, turn @ m3.translate(0, 0.865, 0.0), None))
        flap = 0.25 * math.sin(t * 2.3) * calm
        for a, b in ((2.55, 0.35), (2.95, -0.15)):
            put((self.tail, self.scarf, turn @ m3.translate(0.1, 0.865, 0.1) @ m3.rotate_z(a + flap * 0.4) @ m3.rotate_x(b - 0.2), None))
        # the head looks a little further round than the body
        nod = {"happy": -0.1, "scared": 0.1, "worried": 0.06, "dizzy": 0.12}.get(mood, 0.0)
        tilt = 0.1 * math.sin(t * 3.0) * calm if mood == "dizzy" else 0.05
        head = turn @ m3.translate(*HEAD) @ m3.rotate_y(0.1 + look[0]) @ m3.rotate_z(-tilt) @ m3.rotate_x(nod - look[1])
        put((self.head, self.skin, head, None))
        put((self.ears, self.skin, head, None))
        put((self.nose, self.skin, head, None))
        put((self.locks, self.hair, head @ m3.translate(0, 0.0, -0.012), None))
        for part, mat in self.faces[mood]:
            put((part, mat, head, None))
        if shut and mood in self.lids:
            for part, mat in self.lids[mood]:
                put((part, mat, head, None))
        worn = head @ m3.translate(0, 0.135 + hat[0], -0.015) @ m3.rotate_z(hat[1]) @ m3.rotate_x(-0.13)
        for part, mat in ((self.brim, self.straw), (self.crown, self.straw), (self.hatband, self.band), (self.badge, self.gold)):
            put((part, mat, worn, None))
        # arms: hands on the ropes, or thrown up, or down by its sides
        knot = np.array((0.0, TALL + KNOT_UP, 0.0) if knot is None else knot, np.float64)
        for s in (-1, 1):
            sh = (root @ np.array([s * SHOULDER[0], SHOULDER[1], 0.0, 1.0]))[:3]
            if holding:
                hand = (root @ np.array([s * HANDS[0], HANDS[1], 0.1, 1.0]))[:3]
                grip = hand
                if wave > 0.0 and s > 0:                     # the rope hangs where it was while the hand is off waving
                    up = (root @ np.array([0.5 + 0.13 * math.sin(t * 15.0) * calm, 1.12, 0.26, 1.0]))[:3]
                    hand = hand + (up - hand) * wave
                    grip = grip + (0.08 * wave, -0.1 * wave, -0.06 * wave)
            else:
                hand = (root @ np.array([s * (0.4 + 0.05 * arms), 0.8 + 0.34 * arms, 0.12, 1.0]))[:3]
            elbow = limb(sh, hand, UPPER, FORE, (s * 1.0, -0.6, -0.1))
            put((self.cap, self.shirt, m3.translate(*sh), None))
            put((self.arm, self.shirt, between(sh, elbow), None))
            put((self.joint, self.shirt, m3.translate(*elbow), None))
            put((self.fore, self.shirt, between(elbow, hand), None))
            put((self.hand, self.skin, m3.translate(*hand), None))
            if holding:
                put((self.line, self.rope, between(grip, knot, 1.0), None))
        # legs: they hang from the hips, and the boots follow
        for s in (-1, 1):
            a = s * swing + kick * 0.75 * math.sin(t * 13 + (math.pi if s > 0 else 0.0)) + 1.3 * sit + 0.9 * tuck
            hip = turn @ m3.translate(s * 0.09, 0.43, 0.0) @ m3.rotate_y(s * 0.3 * sit) @ m3.rotate_x(-a) @ m3.rotate_z(s * 0.05)
            put((self.leg, self.trouser, hip @ m3.translate(0, -0.3, 0), None))
            ankle = hip @ m3.translate(0, -0.43, 0) @ m3.rotate_x(a * 0.4)
            put((self.shoe, self.boot, ankle, None))
            put((self.sole, self.strap, ankle, None))
        return out


def _round_box(w: float, h: float, r: float) -> list:
    from .paper3d import rrect

    return rrect(-w / 2, -h / 2, w, h, r)


class Balloons(Figure):
    """Six glossy balloons tied to one knot."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        prof = []
        for k in range(17):                                  # an egg, drawn down to its neck
            a = math.pi * k / 16
            y = -math.cos(a)
            low = max(0.0, -y - 0.55)
            r = max(0.004, math.sin(a) * (1.0 + 0.13 * y) * BALLOON[0] * 0.99 * (1 - low * 0.32))
            prof.append((y * BALLOON[1] - low * 0.05, r, r))
        self.skin = self.tube(prof, 36, caps=False)
        self.neck = self.mk(mesh.merge([mesh.tube([(-0.5, 0.042, 0.042), (-0.485, 0.04, 0.04), (-0.44, 0.016, 0.016), (-0.41, 0.05, 0.05)], 14)]))
        self.string = self.mk(mesh.cylinder(0.0065, 1.0, 6, caps=False).transformed(m3.translate(0, 0.5, 0)))
        self.ring = self.mk(mesh.torus(0.036, 0.013, 18, 8).transformed(m3.rotate_x(math.pi / 2)))
        self.white = Material("string", base_color=(250, 246, 236), roughness=0.8)
        self.gold = Material("ring", base_color=(255, 206, 96), metallic=0.85, roughness=0.25)
        self.mats = [Material(f"balloon{i}", base_color=c, roughness=0.09, emissive=c, emissive_strength=0.16, rim=_mix(c, (255, 255, 255), 0.45),
                              rim_strength=0.55, rim_power=2.4) for i, c in enumerate(BALLOON_COLORS)]

    @staticmethod
    def spot(slot: int, t: float = 0.0, phase: float = 0.0, still: bool = False):
        """Where a balloon floats, from the knot."""
        x, y, z = SPOTS[slot]
        if still:
            return x, y, z
        return x + 0.03 * math.sin(t * 1.5 + phase), y + 0.03 * math.cos(t * 1.2 + phase), z

    def pose(self, slots, t: float = 0.0, sway: float = 0.0, still: bool = False, nudge=None):
        """The balloons in ``slots`` (an index, or (index, size) while one fills or is about to burst), about the knot.
        ``nudge`` is how far each slot's balloon has been knocked from its place (six rows of x, y, z)."""
        out = [(self.ring, self.gold, m3.identity(), None)]
        turn = m3.rotate_z(sway)
        for item in slots:
            slot, size = item if isinstance(item, tuple) else (item, 1.0)
            if size <= 0.01:
                continue
            p = (turn @ np.array([*self.spot(slot, t, slot * 1.7, still), 1.0]))[:3]
            if nudge is not None:
                p = p + nudge[slot]
            lean = -math.atan2(p[0], p[1] + 0.9) * 0.55
            m = m3.translate(*p) @ m3.rotate_z(lean) @ m3.scale(size)
            out.append((self.skin, self.mats[slot], m, None))
            out.append((self.neck, self.mats[slot], m, None))
            tie = (m @ np.array([0.0, -0.49, 0.0, 1.0]))[:3]
            out.append((self.string, self.white, between((0, 0, 0), tie, 1.0), None))
        return out

    def loose(self, slot: int, age: float):
        """The string of a balloon that burst ``age`` seconds ago, dropping from the knot (nothing once it is down)."""
        k = age / 0.55
        if k >= 1.0:
            return []
        x, y, z = SPOTS[slot]
        long = math.hypot(x, y - 0.5) * (1.0 - 0.55 * k * k)
        a = math.atan2(x, y - 0.5) + (math.pi if x >= 0 else -math.pi) * 0.92 * k ** 1.7      # it swings over and down on its own side
        return [(self.string, self.white, between((0, 0, 0), (long * math.sin(a), long * math.cos(a), z * (1 - k)), 1.0), None)]


class Net(Figure):
    """A string net between four candy-striped posts, about the middle of the page's floor."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        stripes = None
        if ctx is not None:
            y, x = np.mgrid[0:64, 0:64] / 64.0
            k = (np.sin((x + y) * math.tau) > 0)[..., None]
            img = np.full((64, 64, 4), 255, np.uint8)
            img[..., :3] = np.where(k, np.array([236, 62, 74]), np.array([252, 246, 238]))
            self.stripes = stripes = textures.Later(ctx, img, repeat=True, bleed=False, name="stripes")
        self.pole = Material("pole", base_color_tex=stripes, uv_scale=(1.0, 3.0), roughness=0.35)
        self.gold = Material("knob", base_color=(255, 206, 96), metallic=0.8, roughness=0.28)
        self.cord = Material("cord", base_color=(250, 244, 230), roughness=0.85)
        spots = [(s * NET_HALF, d * NET_DEEP) for s in (-1, 1) for d in (-1, 1)]
        self.poles = self.mk(mesh.merge([mesh.tube([(0.0, 0.04, 0.04), (NET_RIM + 0.04, 0.036, 0.036)], 14).transformed(m3.translate(x, 0, z))
                                         for x, z in spots]))
        self.knobs = self.mk(mesh.merge([mesh.sphere(0.06, 16, 12).transformed(m3.translate(x, NET_RIM + 0.07, z)) for x, z in spots]))
        self.mesh = self.mk(self._weave())

    @staticmethod
    def dip(u: float, v: float) -> float:
        """How deep the net hangs (0 at the rim, 1 in the middle); u and v run -1..1 along and across it."""
        return (1 - u * u) * (1 - 0.75 * v * v) + 0.16 * (1 - v * v) * u * u

    def _weave(self) -> mesh.MeshData:
        """The net for one unit of sag: draw it scaled by the sag in y."""
        parts = []
        nu, nv = 19, 7

        def point(u, v, lift=0.0):
            return (u * NET_HALF * (1 - 0.04 * (1 - v * v)), -self.dip(u, v) + lift, v * NET_DEEP * (1 - 0.1 * (1 - u * u)))

        for i in range(nu):
            u = -1 + 2 * i / (nu - 1)
            parts.append(mesh.sweep([point(u, v) for v in np.linspace(-1, 1, 9)], 0.0085, 5, caps=False))
        for j in range(nv):
            v = -1 + 2 * j / (nv - 1)
            edge = j in (0, nv - 1)
            parts.append(mesh.sweep([point(u, v) for u in np.linspace(-1, 1, 25)], 0.02 if edge else 0.0085, 6 if edge else 5, caps=False))
        return mesh.merge(parts)

    def pose(self, sag: float = 0.16):
        """``sag`` is how far the middle hangs below the rim."""
        s = max(0.02, sag)
        return [(self.poles, self.pole, m3.identity(), None), (self.knobs, self.gold, m3.identity(), None),
                (self.mesh, self.cord, m3.translate(0, NET_RIM, 0) @ m3.scale(1.0, s, 1.0), None)]

    def release(self) -> None:
        super().release()
        if self.ctx is not None:
            self.stripes.release()


class Bits(Figure):
    """What the effects are made of (``effects3d``): scraps and confetti, soft light, dust and a hoop of light."""

    def __init__(self, ctx=None):
        super().__init__(ctx)
        halo = dust = None
        self.pictures = []
        if ctx is not None:
            y, x = np.mgrid[0:64, 0:64]
            d = np.clip(1.0 - np.hypot(x - 31.5, y - 31.5) / 32.0, 0.0, 1.0)
            img = np.full((64, 64, 4), 255, np.uint8)
            for power in (2.2, 1.3):
                img[..., 3] = 255 * d ** power
                self.pictures.append(textures.Later(ctx, img.copy(), bleed=False, name="soft"))
            halo, dust = self.pictures
        light = dict(base_color=(0, 0, 0), emissive=(255, 255, 255), alpha_mode="add", roughness=1.0, double_sided=True)
        self.card = self.mk(mesh.plane(2.0, 2.0, 1, uv_scale=0.5).transformed(m3.rotate_x(math.pi / 2)))
        self.block = self.mk(mesh.box(1.0, 1.0, 1.0))
        self.hoop = self.mk(hoop())
        # a paper wing, hinged along the y axis, and what is between two of them
        from .paper3d import smooth

        wing = smooth([(0.0, -0.1, 1), (0.1, -0.42), (0.42, -0.5), (0.52, -0.18), (0.4, 0.02), (0.78, 0.12), (0.86, 0.52), (0.5, 0.62), (0.12, 0.34), (0.0, 0.16, 1)])
        self.wing = self.mk(mesh.merge(mesh.extrude(wing, 0.03, 0.006)))
        self.plume = self.mk(mesh.merge(mesh.extrude(smooth([(0.0, -0.16, 1), (0.5, -0.06), (1.25, -0.2, 1), (0.6, 0.16), (0.0, 0.14, 1)]), 0.03, 0.006)))
        self.trunk = self.mk(mesh.sphere(1.0, 12, 8).transformed(m3.scale(0.075, 0.4, 0.075)))
        self.bead = self.mk(mesh.tube([(-1.0, 0.05, 0.05), (-0.92, 0.42, 0.42), (-0.6, 0.86, 0.86), (-0.2, 1.0, 1.0), (0.25, 0.86, 0.86), (0.9, 0.4, 0.4),
                                       (1.6, 0.05, 0.05)], 12))                                 # a drop, its tail up the y axis
        self.soft = Material("glow", base_color_tex=halo, **light)
        self.band = Material("band", **light)
        self.haze = Material("dust", base_color_tex=dust, alpha_mode="blend", roughness=1.0, double_sided=True, casts_shadow=False)
        self.scrap = Material("scrap", roughness=0.35, casts_shadow=False)
        self.card_stock = Material("card", roughness=0.8, double_sided=True)

    @staticmethod
    def tint(colour) -> tuple:
        return (*(srgb_to_linear(c) for c in colour), 1.0)

    def release(self) -> None:
        super().release()
        for p in self.pictures:
            p.release()


def _mix(a, b, k: float) -> tuple:
    return tuple(int(x + (y - x) * k) for x, y in zip(a, b, strict=False))
