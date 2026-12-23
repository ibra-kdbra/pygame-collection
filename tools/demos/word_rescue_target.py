"""Word Rescue remake: the target scenes for the Direction phase (docs/remakes/word-rescue.md).

    python tools/demos/word_rescue_target.py

A pop-up book stands open on a desk at dusk beside an old typewriter. The explorer hangs from the balloons over the
page, and the word stands on the typewriter's carriage in wooden tiles. Everything is the engine and everything is
made in code: no downloaded assets.

Keys: type a letter, or click its key, to guess it. Left/Right turn to another place, 1 to 5 change the explorer's
mood, Backspace starts the word again, Tab hides the HUD.
``--look`` picks a place: animals (default), space, food, nature, home or travel. ``--look cast`` lines up the
explorer's five moods, the balloons, and every state of a tile and a key.
"""

from __future__ import annotations

import math

import pygame
from common import Demo, run

from arcadium.engine import Frame
from arcadium.engine import math3d as m3
from arcadium.engine.renderer3d import Camera, Renderer3D
from arcadium.games.word_rescue import art3d, cast3d, desk3d, words
from arcadium.games.word_rescue.places3d import PLACES, build

# each place: the word, the letters guessed (right and wrong), the balloons left, the explorer's mood, hints, the score
SCENES = {
    "Animals": dict(word="ELEPHANT", ok="EAT", bad="S", balloons=(0, 1, 2, 3, 4), mood="neutral", hints=2, score=1240, words=4, streak=6),
    "Space": dict(word="ROCKET", ok="ETOC", bad="", balloons=(0, 1, 2, 3, 4, 5), mood="happy", hints=2, score=2310, words=7, streak=9),
    "Food": dict(word="STRAWBERRY", ok="RYB", bad="OU", balloons=(0, 1, 3, 4), mood="worried", hints=1, score=860, words=3, streak=2, lives=2),
    "Nature": dict(word="WATERFALL", ok="AT", bad="IO", balloons=(1, 3, 4), mood="worried", hints=2, score=1980, words=6, streak=0),
    "Home": dict(word="LANTERN", ok="N", bad="IOSU", balloons=(1,), mood="scared", hints=0, score=3120, words=10, streak=0, lives=1),
    "Travel": dict(word="LIGHTHOUSE", ok="HTLIG", bad="AN", balloons=(0, 1, 2, 4), mood="neutral", hints=1, score=2740, words=8, streak=4),
}
TOP = 0.36                       # the top of the hat with every balloon left, and how far it comes down with none
DROP = 0.9
GROW = 1.15                      # the explorer and balloons are drawn a little larger than modelled


class Target(Demo):
    title = "Word Rescue · target scenes"
    help_lines = ("Type to guess · Left/Right turn the page · Tab hide HUD",)

    def setup(self):
        ctx = self.ctx
        look = (getattr(getattr(self, "args", None), "look", None) or "animals").title()
        self.line_up = look == "Cast"
        self.frame = Frame(ctx, self.size)
        self.r = r = Renderer3D(ctx, self.size, shadow_size=2048, cascades=1)
        r.shadow_near, r.shadow_distance = 10.8, 18.5              # from the front of the desk to the lamp
        r.shadow_softness, r.ssao_radius = 1.6, 0.35
        self.env = art3d.room(ctx)
        self.book = art3d.Book(ctx)
        self.desk = desk3d.Desk(ctx)
        self.explorer, self.balloons, self.net = cast3d.Explorer(ctx), cast3d.Balloons(ctx), cast3d.Net(ctx)
        self.hud = True
        self.press: dict[str, float] = {}
        self._open("Animals" if self.line_up else look)
        self.frame.post.update(bloom=0.1, threshold=1.0, vignette=0.3, contrast=1.03)

    def _open(self, name: str) -> None:
        self.key = name
        self.scene = s = {**SCENES[name]}
        self.ok, self.bad, self.left = set(s["ok"]), set(s["bad"]), list(s["balloons"])
        self.turned = [1.0 if ch in self.ok else 0.0 for ch in s["word"]]
        self.mood = s["mood"]
        self.lift = len(self.left) / 6
        if not self.line_up:
            self.book.load(build(name))
        art3d.light(self.env, PLACES[name])
        self.frame.post.update(PLACES[name].post)

    # ---------------------------------------------------------------- playing with it
    def event(self, e):
        if e.type == pygame.MOUSEBUTTONDOWN and e.button == 1:
            w, h = self.size
            k = min(w / 1280, h / 720)
            px, py = 640 + (e.pos[0] - w / 2) / k, 360 + (e.pos[1] - h / 2) / k
            for ch, (x, y, kw, kh) in desk3d.key_rects().items():
                if x <= px < x + kw and y <= py < y + kh:
                    self._guess(ch)
        if e.type != pygame.KEYDOWN or self.line_up:
            return
        names = list(PLACES)
        if e.key in (pygame.K_LEFT, pygame.K_RIGHT):
            self._open(names[(names.index(self.key) + (1 if e.key == pygame.K_RIGHT else -1)) % len(names)])
        elif e.key == pygame.K_TAB:
            self.hud = not self.hud
        elif e.key == pygame.K_BACKSPACE:
            self.ok, self.bad, self.left, self.mood = set(), set(), [0, 1, 2, 3, 4, 5], "neutral"
        elif pygame.K_1 <= e.key <= pygame.K_5:
            self.mood = cast3d.MOODS[e.key - pygame.K_1]
        elif pygame.K_a <= e.key <= pygame.K_z:
            self._guess(chr(e.key).upper())

    def _guess(self, ch: str) -> None:
        self.press[ch] = 1.0
        if ch in self.ok or ch in self.bad or not self.left:
            return
        if ch in self.scene["word"]:
            self.ok.add(ch)
            self.mood = "happy" if set(self.scene["word"]) <= self.ok else "neutral"
        else:
            self.bad.add(ch)
            self.left.pop()
            self.mood = ("dizzy", "scared", "worried", "worried", "neutral", "neutral")[len(self.left)]

    def update(self, dt):
        if self.frame.size != tuple(self.size):
            self.frame.resize(self.size)
        for i, ch in enumerate(self.scene["word"]):
            goal = 1.0 if ch in self.ok else 0.0
            self.turned[i] += max(-dt * 3, min(dt * 3, goal - self.turned[i]))
        self.press = {ch: k - dt * 6 for ch, k in self.press.items() if k > dt * 6}
        self.lift += (len(self.left) / 6 - self.lift) * min(1.0, dt * 5)

    def stats(self):
        s = self.r.stats
        return [f"{s.get('drawn', 0)} draws · {len(self.r.lights)} lights"]

    # ---------------------------------------------------------------- the scene
    def _put(self, pieces, at) -> None:
        for part, mat, m, tint in pieces:
            self.r.draw(part, mat, at @ m, **({} if tint is None else {"tint": tint}))

    def draw(self):
        if self.line_up:
            return self._draw_line_up()
        w, h = self.size
        r, desk, sc = self.r, self.desk, self.scene
        t = 0.35 if self.args.headless else self.time
        r.begin(art3d.camera(w / h), self.env, lights=self.book.lights(self.key) + desk.lights(), fog=None, time=t)
        desk.draw_room(r)
        self.book.draw(r, self.key)
        x, floor = art3d.BOOK
        self._put(self.net.pose(), m3.translate(x, floor, 0))
        top = TOP - DROP * (1 - self.lift) + 0.03 * math.sin(t * 1.4)
        sway = 0.035 * math.sin(t * 0.9)
        at = m3.translate(x + 0.03 + sway, top - cast3d.TALL * GROW, 0) @ m3.scale(GROW)
        scared = self.mood == "scared"
        self._put(self.explorer.pose(self.mood, t, swing=0.16 * math.cos(t * 1.4), kick=1.0 if scared else 0.0, holding=bool(self.left)), at)
        self._put(self.balloons.pose(self.left, t, sway), at @ m3.translate(0, cast3d.TALL + cast3d.KNOT_UP, 0))
        desk.draw_machine(r, self.key, len(sc["word"]))
        desk.draw_keys(r, {**{c: "ok" for c in self.ok}, **{c: "bad" for c in self.bad}}, self.press, hints=sc["hints"])
        desk.draw_tiles(r, sc["word"], self.turned)
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        if self.hud:
            self._hud()

    # ---------------------------------------------------------------- the line-up
    def _draw_line_up(self):
        r, desk = self.r, self.desk
        w, h = self.size
        width = 12.8
        cy = 1.62
        dist = 26.0
        cam = Camera(position=(0.12, cy + 2.0, dist), target=(0.12, cy, 0), fov=math.degrees(2 * math.atan(width / 2 / dist / (w / h))),
                     near=4.0, far=80.0)
        r.shadow_near, r.shadow_distance = 20.0, 36.0
        r.begin(cam, self.env, lights=[], fog=None, time=0.0)
        r.draw(desk.wall, desk.wall_mat, m3.translate(0, 6.4, 0))
        r.draw(desk.top, desk.desk_mat, m3.translate(0, 0, 4.5))
        t = 0.35
        names = []
        for i, mood in enumerate(cast3d.MOODS):
            x = -5.4 + 1.4 * i
            hop = 0.12 if mood in ("happy", "scared") else 0.0
            self._put(self.explorer.pose(mood, t, still=True, holding=False, arms={"happy": 1.0, "scared": 0.6, "dizzy": -0.4}.get(mood, -0.8),
                                         kick=0.7 if mood == "scared" else 0.0, face=0.2), m3.translate(x, hop, 0))
            names.append((mood.title(), x, 0.0))
        at = m3.translate(3.75, 1.16, -0.4)
        self._put(self.balloons.pose(range(6), t, still=True), at)
        # tiles: hidden, turning, shown, and the keys in their three states
        body, bar, back = desk._tile(0.66, 0.94)
        for i, (turn, label) in enumerate(((0.0, "Hidden"), (0.36, "Turning"), (1.0, "Found"))):
            x = 1.65 + 0.84 * i
            m = m3.translate(x, 0.0, 0.9) @ m3.rotate_y(math.pi * (1 - turn))
            r.draw(body, desk.maple if turn > 0.5 else desk.walnut, m)
            if turn > 0.5:
                r.draw(bar, desk.tick_mat, m)
                r.draw(desk.tile_type["W"], desk.type_mat, m @ m3.translate(0, 0.526, 0.0765) @ m3.scale(0.56, 0.56, 1),
                       tint=desk3d._tint(desk3d.INK))
            else:
                r.draw(back, desk.gilt, m @ m3.rotate_y(math.pi))
            names.append((label, x, 0.9))
        for i, (ch, state, label) in enumerate((("R", "", "Key"), ("E", "ok", "Right"), ("X", "bad", "Wrong"))):
            x = 4.4 + 0.72 * i
            down = {"": 0.0, "ok": 0.03, "bad": desk3d.SINK}[state]
            desk.draw_key(r, ch, state, m3.translate(x, 0.42 - down, 0.9) @ m3.rotate_x(math.radians(58)))
            names.append((label, x, 0.9))
        self.frame.begin()
        r.render(self.frame)
        self.frame.end(self.window.screen)
        c, kit = self._canvas()
        k = h / 1080
        c.begin(self.window.screen, self.size, scale=k)
        vp = cam.projection(w / h) @ cam.view()
        for name, x, z in names:
            q = vp @ [x, 0.0, z, 1.0]
            sx, sy = (q[0] / q[3] * 0.5 + 0.5) * w / k, (0.5 - q[1] / q[3] * 0.5) * 1080 + 34
            tw = c.measure(name, 22, "semibold") + 30
            c.rect(sx - tw / 2, sy, tw, 40, (24, 14, 18, 215), radius=20)
            c.text(name, sx, sy + 20, 22, kit.TEXT, weight="semibold", align="center", anchor="middle")
        c.end()

    # ---------------------------------------------------------------- the interface, sketched
    def _canvas(self):
        from arcadium.engine.canvas import Canvas
        from arcadium.shell import kit

        if not hasattr(self, "_c"):
            self._c = Canvas(self.ctx)
            self.icons = kit.Icons(self.ctx)
        return self._c, kit

    def _hud(self):
        c, kit = self._canvas()
        sc = self.scene
        w, h = self.size
        k = h / 1080
        cx = w / k / 2
        amber, red = (255, 190, 96), (255, 92, 112)
        c.begin(self.window.screen, self.size, scale=k)
        c.gradient(0, 0, w / k, 170, (12, 6, 12, 215), (12, 6, 12, 0))

        def stat(label, value, x, align, colour=kit.TEXT):
            c.text(label, x, 40, 15, kit.DIM, weight="semibold", align=align, tracking=0.12)
            c.text(value, x, 82, 38, colour, weight="bold", align=align)

        # left: lives, words found, the run of words solved
        half = min(cx, 960) - 92                       # a narrow screen keeps everything on it
        x = cx - half
        c.text("LIVES", x, 40, 15, kit.DIM, weight="semibold", tracking=0.12)
        for i in range(3):
            on = i < sc.get("lives", 3)
            self.icons.draw(c, "heart" if on else "heart_outline", x + 17 + i * 44, 70, 40, red if on else kit.FAINT)
        stat("WORDS", str(sc["words"]), x + 190, "left")
        stat("STREAK", str(sc["streak"]), x + 310, "left", amber if sc["streak"] else kit.TEXT)
        # middle: the score; right: the level, and what the word is worth as it stands
        c.text("SCORE", cx, 34, 15, kit.DIM, weight="semibold", align="center", tracking=0.14)
        c.text(f"{sc['score']:,}", cx, 88, 52, kit.TEXT, weight="bold", align="center", shadow=(0, 5, 16, (0, 0, 0, 150)))
        level = words.target_level(sc["words"])
        worth = max(30, 40 + 8 * len(sc["word"]) + round(30 * len(self.left)) - 40 * (2 - sc["hints"])) + int(40 * level)
        worth += (0 if self.bad else 60) + 15 * min(sc["streak"], 10)
        stat("THIS WORD", f"+{worth}", cx + half, "right", amber)
        stat("LEVEL", words.level_label(sc["words"]), cx + half - 178, "right")
        c.end()


if __name__ == "__main__":
    run(Target)
