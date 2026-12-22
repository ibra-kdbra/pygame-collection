"""Spectre Hunter remake: the target scenes for the Direction phase (docs/remakes/spectre-hunter.md).

    python tools/demos/spectre_hunter_target.py

The last street of stage 1, from the game's own map: the hunter runs down a line of lamps with a shade charging in
and wisps overhead. Everything is the engine and everything is made in code: no downloaded assets.

Keys: Left/Right walk the street, H hides the HUD.
``--look`` picks a scene: town (default), graveyard, manor, roofs, vaults or finale, each on its own stage's map;
``--look cast`` lines up the hunter's poses, the spectres and what they throw, and ``--look bosses`` the two bosses,
all at their sizes in the game.
"""

from __future__ import annotations

import math

import pygame
from common import Demo, run

from arcadium.engine import Frame, mesh
from arcadium.engine import math3d as m3
from arcadium.engine.material import Material
from arcadium.engine.renderer3d import Camera, Fog, PointLight, Renderer3D
from arcadium.games.spectre_hunter import art, levels
from arcadium.games.spectre_hunter.art3d import BY_THEME, environment
from arcadium.games.spectre_hunter.cast3d import Cast
from arcadium.games.spectre_hunter.stage3d import Stage, camera
from arcadium.games.spectre_hunter.surfaces3d import Surfaces

THEMES = [s["theme"] for s in levels.STAGES]
G = 4.0                          # the ground line
SHOULDER = 1.19                  # the blaster's line above the hunter's feet

# each scene: where the camera looks, the hunter (pose, clock, x, y, options), then everybody else
SCENES = {
    "town": dict(at=(191.0, 9.0), hunter=("run", 0.06, 187.0, G, dict(speed=1.0, aim=0.0)),
                 bolts=[(189.7, G + SHOULDER, 0.0), (193.0, G + SHOULDER, 0.0)],
                 wisps=[(193.4, 7.5, -1), (200.6, 8.2, -1)], shades=[(197.0, G, "charge", -1), (181.7, G, "walk", 1)]),
    "graveyard": dict(at=(136.0, 9.0), hunter=("up", 0.2, 130.6, 8.2, dict(aim=-0.12)),
                      bolts=[(134.2, 9.0, -0.12)], polters=[(139.4, 8.0, "wind", -1, 1)], thrown=[(136.4, 9.7, 0, 0.7)],
                      shades=[(142.6, G, "wind", -1), (123.0, G, "walk", 1)]),
    "manor": dict(at=(215.0, 9.0), hunter=("idle", 0.4, 210.4, 8.0, dict(aim=-0.03, charge=1.0, oil=1.0)),
                  boss=("duchess", 220.2, 7.6, "cast", -1, 0.9), beam=16.0,
                  orbs=[(216.6, 6.2), (215.5, 7.5), (217.7, 5.1), (216.2, 10.4), (217.6, 11.5)]),
    "roofs": dict(at=(58.0, 9.0), hunter=("up", 0.3, 54.6, 6.3, dict(aim=0.18)), bolts=[(58.2, 8.1, 0.18)],
                  bats=[(61.4, 8.7, -1, 0.0), (65.5, 7.4, -1, 0.7), (49.2, 9.6, 1, 0.3)], shades=[(68.0, G, "walk", -1)]),
    "vaults": dict(at=(36.5, 9.0), hunter=("run", 0.55, 31.6, G, dict(speed=1.0, aim=0.1)), bolts=[(35.2, G + 1.5, 0.1)],
                   shades=[(39.4, G, "wind", -1)], polters=[(43.6, 6.6, "throw", -1, 2)], thrown=[(41.0, 6.6, 2, 2.6)]),
    "finale": dict(at=(238.0, 9.0), hunter=("up", 0.3, 230.6, 8.3, dict(aim=0.0, oil=0.8)), bolts=[(233.4, 9.5, 0.0), (236.2, 9.5, 0.0)],
                   boss=("regent", 244.2, 8.6, "cast", -1, 0.7),
                   orbs=[(244.2 + 4.4 * math.cos(a), 8.6 + 4.4 * math.sin(a)) for a in
                         [math.radians(d) for d in range(135, 256, 24)]]),
}


class Target(Demo):
    title = "Spectre Hunter · target scenes"
    help_lines = ("Left/Right walk · H hide HUD",)

    def setup(self):
        ctx = self.ctx
        key = getattr(getattr(self, "args", None), "look", None) or "town"
        self.key = key
        self.line_up = key in ("cast", "bosses")
        self.frame = Frame(ctx, self.size)
        self.r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=1)
        self.r.shadow_near, self.r.shadow_distance = 24.0, 62.0    # from just before the play line to the far wall
        self.surf = Surfaces(ctx)
        self.cast = Cast(ctx, self.surf)
        self.hud = True
        self.walk = 0.0
        self.move = 0
        if self.line_up:
            self._setup_line_up()
            return
        i = THEMES.index(key)
        self.scene = SCENES[key]
        self.map = m = levels.build_stage(i)
        self.stage = Stage(ctx, self.surf, key)
        self.stage.load(m, [(n, x, y) for _s, x, y, n in art.make_decor(m, key, seed=11 + i)])
        self.items = [(e["type"], e["c"] + 0.5, m.rows - e["r"] - 0.5) for e in m.entities if e["type"] in ("mote", "heart")]
        self.lit = tuple(range(len(self.stage.lanterns)))
        self.frame.post.update(bloom=0.12, threshold=1.0, vignette=0.35, contrast=1.05)
        self.frame.post.update(self.stage.look.post)

    def event(self, e):
        if e.type in (pygame.KEYDOWN, pygame.KEYUP) and e.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self.move = 0 if e.type == pygame.KEYUP else (1 if e.key == pygame.K_RIGHT else -1)
        if e.type == pygame.KEYDOWN and e.key == pygame.K_h:
            self.hud = not self.hud

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        self.walk += self.move * 7.3 * dt

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {len(self.r.lights)} lights"]

    # ---------------------------------------------------------------- a stage
    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        r, cast, sc, st = self.r, self.cast, self.scene, self.stage
        w, h = self.size
        t = 8.0 if self.args.headless else self.time
        cx, cy = sc["at"][0] + self.walk, sc["at"][1]
        self.cx = cx
        # everyone first, so their light can be gathered
        parts, lights = [], []
        kind, clock, hx, hy, kw = sc["hunter"]
        parts.append((cast.hunter.pose(kind, clock, **kw), hx, hy))
        gun = cast.hunter.gun @ [0.2, 0, 0, 1.0]
        k = kw.get("charge", 0.0)
        lights.append(PointLight((hx + gun[0] + 0.35 * (1 if gun[0] > 0 else -1), hy + gun[1] + 0.1, 1.9), (255, 206, 150), 5.0 + 10 * k,
                                 7.0 + 3 * k))
        for x, y, a in sc.get("bolts", ()):
            parts.append((cast.bolt(x, y, a), 0, 0))
            lights.append(PointLight((x, y, 1.0), (255, 200, 130), 7.0, 5.0))
        for x, y, face in sc.get("wisps", ()):
            parts.append((cast.wisp.pose(t + x, face), x, y))
            parts.append((cast.halo(x, y, 1.5, (70, 170, 255), 0.45), 0, 0))
            lights.append(PointLight((x, y, 0.9), (110, 200, 255), 9.0, 6.5))
        for x, y, pose, face in sc.get("shades", ()):
            parts.append((cast.shade.pose(pose, t + x, face), x, y))
        for x, y, pose, face, thing in sc.get("polters", ()):
            parts.append((cast.poltergeist.pose(pose, t, face, thing=thing), x, y))
        for x, y, thing, spin in sc.get("thrown", ()):
            parts.append((cast.poltergeist.item(thing, m3.rotate_z(spin)), x, y))
        for x, y, face, phase in sc.get("bats", ()):
            parts.append((cast.bat.pose(0.13 + phase * 0.3 + (0 if self.args.headless else self.time), face), x, y))
        for x, y in sc.get("orbs", ()):
            parts.append((cast.orb(x, y), 0, 0))
            lights.append(PointLight((x, y, 0.8), (255, 130, 225), 3.0, 4.0))
        if "boss" in sc:
            who, x, y, pose, face, wind = sc["boss"]
            parts.append((cast.bosses[who].pose(pose, t, face, wind), x, y))
            lights.append(PointLight((x - 1.5, y + 2.2, 3.0), cast.bosses[who].SPEC[who]["rim"], 26.0, 10.0))
        if "beam" in sc:
            a = kw["aim"]
            x0, y0 = hx + 0.85 * math.cos(a), hy + SHOULDER + 0.85 * math.sin(a)
            end = (x0 + sc["beam"] * math.cos(a), y0 + sc["beam"] * math.sin(a), 0.24)
            parts.append((cast.beam((x0, y0, 0.24), end, 0.9), 0, 0))
            lights += [PointLight((x0 + d, y0, 1.2), (170, 215, 255), 12.0, 6.0) for d in (1.0, 4.5, 8.0)]
        for name, x, y in self.items:
            if abs(x - cx) < 20:
                parts.append((cast.mote(x, y, t) if name == "mote" else cast.heart(x, y, t), 0, 0))
        r.begin(camera(w / h, cx, cy), st.env, lights=st.lights(cx, t, self.lit) + lights, fog=st.fog, time=self.time)
        st.draw(r, cx, cy, t, self.lit, gate_open="boss" not in sc)
        self._put(parts)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    def _put(self, parts) -> None:
        for pieces, x, y in parts:
            at = m3.translate(x, y, 0.0)
            for part, mat, m, tint in pieces:
                self.r.draw(part, mat, at @ m, **({} if tint is None else {"tint": tint}))

    # ---------------------------------------------------------------- the line-ups
    def _setup_line_up(self):
        look = BY_THEME["town"]
        self.env = environment(self.ctx, look, (512, 256), 32)
        flags = self.surf.pair("flags")
        plaster = self.surf.pair("plaster")
        self.floor = mesh.Mesh(self.ctx, mesh.plane(90.0, 14.0, 1, uv_scale=1.0))
        self.back = mesh.Mesh(self.ctx, mesh.box(90.0, 40.0, 0.2, uv_scale=1.0))
        self.floor_mat = Material("floor", base_color=(150, 146, 170), base_color_tex=flags[0], normal_tex=flags[1],
                                  uv_scale=(0.5, 0.5), roughness=0.5)
        self.back_mat = Material("back", base_color=(84, 86, 116), base_color_tex=plaster[0], normal_tex=plaster[1],
                                 uv_scale=(0.25, 0.25), roughness=0.9)
        self.frame.post.update(bloom=0.12, threshold=1.0, vignette=0.3, contrast=1.04, exposure=1.2)

    def _line(self):
        c, run_ = self.cast, dict(speed=1.0)
        if self.key == "bosses":
            who = c.bosses
            return 18.4, 3.35, [("", (c.hunter.pose("idle", 0.4), 0.2, 0.0)),
                                ("The Mourning Duchess", (who["duchess"].pose("idle", 0.4), 3.0, 3.0)),
                                ("", (who["duchess"].pose("cast", 0.4, -1, 1.0), 7.1, 3.0)),
                                ("The Pale Regent", (who["regent"].pose("idle", 0.4), 11.2, 3.0)),
                                ("", (who["regent"].pose("cast", 0.4, -1, 1.0), 15.1, 3.0))]
        h = c.hunter
        row = [("Idle", h.pose("idle", 0.4)), ("Run", h.pose("run", 0.05, **run_)), ("Shoot", h.pose("run", 0.55, aim=0.0, **run_)),
               ("Charged", h.pose("up", 0.2, aim=0.6, charge=1.0)), ("Fall", h.pose("fall", 0.2)),
               ("Climb", h.pose("climb", 0.2, climb=0.3)), ("Hurt", h.pose("hurt", 0.1))]
        out = [(name, (p, 0.6 + 1.42 * i, {"Charged": 0.35, "Fall": 0.3, "Climb": 0.25}.get(name, 0.0)))
               for i, (name, p) in enumerate(row)]
        ghosts = [("Wisp", c.wisp.pose(0.35), 1.1), ("Shade", c.shade.pose("walk", 0.3), 0.0),
                  ("Winding up", c.shade.pose("wind", 0.32), 0.0), ("Charging", c.shade.pose("charge", 0.3), 0.0),
                  ("Poltergeist", c.poltergeist.pose("float", 0.4), 1.0), ("Throwing", c.poltergeist.pose("wind", 0.4), 1.0),
                  ("Bat", c.bat.pose(0.14), 1.4)]
        out += [(name, (p, 10.9 + 1.5 * i + {"Winding up": -0.1, "Charging": -0.2, "Poltergeist": 0.1}.get(name, 0.0), y))
                for i, (name, p, y) in enumerate(ghosts)]
        return 21.2, 1.35, out

    def _draw_line_up(self):
        r = self.r
        w, h = self.size
        width, cy, line = self._line()
        dist = 24.0
        cx = width / 2 - 0.55
        cam = Camera(position=(cx, cy, dist), target=(cx, cy, 0), fov=math.degrees(2 * math.atan(width / 2 / dist / (w / h))),
                     near=1.0, far=300.0)
        lights = [PointLight((cx + d * width, 4.2, 3.2), (255, 226, 190), 38.0, 14.0) for d in (-0.4, -0.13, 0.13, 0.4)]
        r.begin(cam, self.env, lights=lights, fog=Fog(density=0.0), time=0.0)
        r.draw(self.floor, self.floor_mat, m3.translate(cx, 0, 0))
        r.draw(self.back, self.back_mat, m3.translate(cx, 0, -3.6))
        self._put([p for _n, p in line])
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit = self._canvas()
        k = h / 1080
        c.begin(self.window.screen, self.size, scale=k)
        ppm = w / k / width
        for name, (_p, x, _y) in line:
            if name:
                sx, sy = w / k / 2 + (x - cx) * ppm, 540 + cy * ppm + 52
                tw = c.measure(name, 21, "semibold") + 28
                c.rect(sx - tw / 2, sy, tw, 38, (12, 14, 24, 205), radius=19)
                c.text(name, sx, sy + 19, 21, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "canvas"):
            self.canvas = Canvas(self.ctx)
            self.icons = kit.Icons(self.ctx)
        return self.canvas, kit

    def _hud(self):
        c, kit = self._canvas()
        w, h = self.size
        k = h / 1080
        W = w / k
        amber, red = (255, 184, 92), (255, 92, 112)
        c.begin(self.window.screen, self.size, scale=k)
        # top left: hearts, and the lantern's light with the charge it takes marked on it
        kit.glass(c, 48, 40, 330, 122)
        for i in range(5):
            self.icons.draw(c, "heart" if i < 4 else "heart_outline", 90 + i * 52, 82, 34, red if i < 4 else kit.FAINT)
        light = self.scene["hunter"][4].get("oil", 0.62)
        c.text("LANTERN", 76, 126, 15, kit.DIM, weight="semibold", tracking=0.12)
        c.rect(166, 116, 184, 10, (255, 255, 255, 36), radius=5)
        c.glow(166 + 184 * light, 121, 34, (*amber, 120))
        c.rect(166, 116, 184 * light, 10, amber, radius=5)
        # top centre: the score, and how far there is to go with the lanterns on the way
        c.text("SCORE", W / 2, 62, 17, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text("12,480", W / 2, 122, 62, kit.TEXT, weight="bold", align="center", shadow=(0, 6, 18, (0, 0, 0, 150)))
        if "boss" not in self.scene:
            x0, tw = W / 2 - 190, 380
            c.rect(x0, 148, tw, 6, (255, 255, 255, 46), radius=3)
            u = self.scene["hunter"][2] / self.map.cols
            c.rect(x0, 148, tw * u, 6, kit.TEXT, radius=3)
            for x, _y in self.stage.lanterns:
                on = x / self.map.cols < u
                if on:
                    c.glow(x0 + tw * x / self.map.cols, 151, 20, (*amber, 130))
                c.circle(x0 + tw * x / self.map.cols, 151, 6, amber if on else (120, 128, 156))
            c.circle(x0 + tw * u, 151, 8, kit.TEXT, border=3, border_color=(20, 22, 34))
        else:
            who = self.scene["boss"][0]
            col = self.cast.bosses[who].SPEC[who]["rim"]
            bw, x0, y0 = 760.0, W / 2 - 380, 966.0
            kit.glass(c, x0 - 28, y0 - 24, bw + 56, 100)
            c.text({"duchess": "THE MOURNING DUCHESS", "regent": "THE PALE REGENT"}[who], W / 2, y0 + 12, 22, kit.TEXT,
                   weight="bold", align="center", tracking=0.12)
            c.rect(x0, y0 + 34, bw, 14, (255, 255, 255, 34), radius=7)
            c.rect(x0, y0 + 34, bw * 0.64, 14, col, radius=7)
            for j in (1, 2):
                c.rect(x0 + bw * j / 3 - 2, y0 + 32, 4, 18, (20, 20, 30), radius=2)
        # top right: motes and the clock
        kit.glass(c, W - 48 - 330, 40, 330, 92)
        for label, value, x in (("MOTES", "46", W - 350), ("TIME", "1:52", W - 196)):
            c.text(label, x, 74, 15, kit.DIM, weight="semibold", tracking=0.12)
            c.text(value, x, 114, 34, kit.TEXT, weight="bold")
        c.end()


if __name__ == "__main__":
    run(Target)
