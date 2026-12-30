"""Spectre Hunter: a night-time run-and-gun platformer with a stage select and an endless course."""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import Input
from ...core.tilemap import EMPTY, Camera2D, TileMap
from ...core.tween import clamp, damp, out_cubic
from ...gfx import draw, icons, theme
from ...gfx.text import draw_paragraph, draw_text, draw_vtext, fit_vtext
from ...ui import hud
from ..base import GameScene
from . import actors as A
from . import art
from . import levels as L

T = L.TILE
STAGE_COLORS = [theme.AMBER, theme.GREEN, theme.ORANGE, theme.TEAL, theme.CYAN, theme.VIOLET]
ENDLESS_THEMES = ["town", "graveyard", "roofs", "finale"]
RADIANT_TIME = 7.0
OIL_PER_MOTE = 3.5
MAX_HP = 5

# on-screen buttons for mouse and touch: name -> (centre x, centre y, radius, icon)
BUTTONS = {
    "left": (92, 628, 54, "chevron_left"),
    "right": (222, 628, 54, "chevron_right"),
    "up": (340, 586, 34, "chevron_up"),
    "down": (340, 668, 34, "chevron_down"),
    "jump": (1040, 640, 54, "up"),
    "fire": (1182, 580, 66, "bolt"),
}
BUTTON_LABELS = {"jump": "Jump", "fire": "Fire", "up": "Climb", "down": "Down"}

# what a gamepad feels of each moment (see ``SpectreHunter.fx``): the heavy motor, the light one, for how many ms
RUMBLE = {
    "shoot": (0.0, 0.14, 40), "ready": (0.0, 0.25, 70), "beam": (0.45, 0.6, 170), "land": (0.4, 0.15, 80),
    "banish": (0.0, 0.2, 55), "hurt": (0.7, 0.5, 220), "fallen": (1.0, 0.6, 450), "rekindle": (0.1, 0.3, 200),
    "radiant": (0.2, 0.5, 250), "heart": (0.0, 0.3, 100), "lantern": (0.15, 0.3, 180), "cave_in": (0.25, 0.0, 120),
    "slam": (0.2, 0.0, 90), "seal": (0.6, 0.3, 350), "awaken": (0.8, 0.5, 400), "rush": (0.5, 0.2, 300),
    "strike": (0.35, 0.1, 120), "crack": (0.3, 0.4, 90), "finale": (1.0, 1.0, 700), "won": (0.3, 0.5, 350),
}

ENDLESS_KILL = 5            # points for a spectre in Endless, where a metre and a mote are one each

# what put the lantern out: the title it gets, and how to do better next time
ENDINGS = {
    "wisp": ("Snuffed out", "Wisps drift towards you. Shoot them before they get close."),
    "bat": ("Caught by a bat", "A bat dives at where you were. Keep moving, or shoot it first."),
    "shade": ("Run down", "A shade stops and winds up before it charges. Jump over it."),
    "poltergeist": ("Haunted", "A poltergeist can't be hurt inside a wall. Wait for it to come out."),
    "object": ("Struck down", "Poltergeists throw at where you stand. Keep moving, or break it with a beam."),
    "orb": ("Lost to an orb", "Your shots break the orbs."),
    "boss": ("Swept away", "A boss that vanishes comes back at the edge and rushes. Jump as it comes."),
    "strike": ("Struck by moonlight", "The light marks the ground before it falls. Step out of it."),
    "spikes": ("On the spikes", "Hold jump for a longer leap."),
    "fall": ("Lost in the dark", "Hold jump for a longer leap."),
}


def fmt_time(sec: float) -> str:
    sec = int(sec)
    return f"{sec // 60}:{sec % 60:02d}"


_FULL_MOON = None


def _full_moon():
    # the same round moon that hangs over every stage, drawn large and scaled down so its edge is smooth
    global _FULL_MOON
    if _FULL_MOON is None:
        c = pygame.Surface((240, 240), pygame.SRCALPHA)
        pygame.draw.circle(c, (230, 232, 255), (120, 120), 102)
        for x, y, r in ((92, 96, 24), (152, 146, 17), (138, 72, 11), (86, 160, 13), (172, 98, 8)):
            pygame.draw.circle(c, (206, 208, 236), (x, y), r)
        _FULL_MOON = pygame.transform.smoothscale(c, (80, 80))
    return _FULL_MOON


class SpectreHunter(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.endless = mode == "Endless"
        self.state = "select"
        self.glows: list = []
        self.pointers: dict = {}
        self._saw_finger = False
        self.btn_held: set = set()
        self.btn_pressed: set = set()
        self.area_fire = False
        self.area_fire_pressed = False
        self._area_prev = False
        self.area_pos = (0, 0)
        self.show_buttons = False
        self.cursor = 0
        self.card_rects: list = []
        self.cards_ready = False
        self.sel_t = 0.0
        self.fade = 1.0
        self.banner_t = 0.0
        self.m = None
        self.player = None
        self.stage_idx = None
        self.arena = None
        self.boss = None
        self.diff = 1.0
        self.speed = 1.0
        self.spawn_diff = 1.0               # how hard the place being built is (Endless)
        self.ended_by = ""                  # what last hurt the hunter (a key of ENDINGS)
        self.beat = 0                       # footfalls (or rungs) so far
        self._ear = random.Random(19)       # when a far-off sound is heard: never the game's own random numbers
        self._far_t = 6.0
        self._define_sounds()
        self.view = None                    # the engine window's 3D stages (view3d)
        self.view_size = (WIDTH, HEIGHT)    # pointer coordinates: the classic frame or UI pixels
        host = getattr(app, "engine", None)
        if host is not None:
            from .view3d import SpectreView

            self.native = True
            self.toast_corner = True        # trophy notices bottom-left, clear of the hearts and the score
            self.view_size = host.gfx.ui_size
            self.view = SpectreView(host, self)
            self.particles.limit = 0        # the view has its own effects, in 3D
        if self.endless:
            self.start_endless()
        else:
            retry = self.data.pop("retry", None)
            if isinstance(retry, int) and 0 <= retry < len(L.STAGES) and retry < self.unlocked:
                self.begin_stage(retry)
            else:
                self.cursor = min(self.unlocked, len(L.STAGES)) - 1
                self.music = self.info.music
                if self.view is not None:
                    self.view.browse(self.cursor, self.unlocked)

    def exit(self) -> None:
        super().exit()
        if self.view is not None:
            self.view.release()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the stage in 3D and its HUD, or the stage select (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    # ------------------------------------------------------------------ save data
    @property
    def unlocked(self) -> int:
        v = self.data.get("unlocked", 1)
        return v if isinstance(v, int) and not isinstance(v, bool) and 1 <= v <= len(L.STAGES) else 1

    def stage_best(self, i) -> int:
        lst = self.data.get("stage_best")
        if isinstance(lst, list) and i < len(lst) and isinstance(lst[i], int) and not isinstance(lst[i], bool):
            return lst[i]
        return 0

    def _define_sounds(self):
        a = self.audio
        a.define("sh_bolt", wave="saw", freq=1500, freq_end=420, duration=0.11, attack=0.001, decay=0.06, sustain=0.2,
                 release=0.04, volume=0.15)
        a.define("sh_warn", wave="square", freq=880, freq_end=620, duration=0.2, duty=0.3, volume=0.13, vibrato=1.5,
                 vibrato_rate=24)
        a.define("sh_orb", wave="triangle", freq=360, freq_end=190, duration=0.22, volume=0.28)
        a.define("sh_roar", wave="noise", freq=260, freq_end=60, duration=0.55, lowpass=0.18, volume=0.45, decay=0.3)
        a.define("sh_dissolve", wave="triangle", freq=780, freq_end=1500, duration=0.32, volume=0.3,
                 arp=((0.07, 1.25), (0.14, 1.5), (0.21, 2.0)), decay=0.14, release=0.1)
        a.define("sh_mote", wave="sine", freq=1180, duration=0.12, volume=0.22, decay=0.05, release=0.05,
                 arp=((0.04, 1.5),))
        a.define("sh_crumble", wave="noise", freq=300, freq_end=80, duration=0.35, lowpass=0.12, volume=0.35)
        a.define("sh_beam", wave="saw", freq=340, freq_end=1700, duration=0.3, volume=0.22, decay=0.16, vibrato=0.8)
        from . import sound

        self.snd = sound
        for name, spec in sound.SHOTS.items():
            a.define(name, **spec)
        a.warm("sh_bolt", "sh_mote", "sh_dissolve", "jump", "land", "hit", "hurt", "sh_ping", "sh_snuff", "sh_full")
        self._loops = sound.loops()
        for key in ("sh_hum0", "sh_hum1", "sh_hum2", "sh_wisp", "sh_moan"):
            a.warm_loop(key, self._loops[key])

    # ------------------------------------------------------------------ what each moment sounds, looks and feels like
    def fx(self, kind: str, x: float = 0.0, y: float = 0.0, *, force: float = 1.0, **kw) -> None:
        """A moment worth showing at (x, y): the 3D view makes something of it, and a gamepad shakes. It changes
        nothing in the game and never touches its random numbers."""
        low, high, ms = RUMBLE.get(kind, (0.0, 0.0, 0))
        if ms and max(low, high) * force >= 0.1:
            self.input.rumble(low * force, high * force, ms)
        if self.view is not None:
            self.view.fx(kind, x, y, force=force, **kw)

    def hear(self, name: str, x: float, volume: float, pitch: float = 1.0, cooldown: float = 0.0) -> None:
        """Play a sound from where it happens: to its side, and fainter from off the screen."""
        d = (x - self.view_cx) / (WIDTH / 2)
        near = clamp(1.7 - abs(d), 0.0, 1.0)
        if near > 0.03:
            self.audio.play(name, volume * near, pitch=pitch, pan=clamp(d, -1.0, 1.0) * 0.6, cooldown=cooldown)

    def _sounds(self, dt: float) -> None:
        """The continuous sounds: the place's own, the blaster's hum as it charges, the nearest wisp and poltergeist,
        and a boss. Now and then, something far off."""
        a, snd, p = self.audio, self.snd, self.player
        bed = f"sh_air_{self.theme}"
        a.loop(bed, self._loops[bed], snd.BED_LEVEL[self.theme])
        if p.charge > 0.02 and not p.dead:
            for i, w in snd.hum_mix(p.charge):
                a.loop(f"sh_hum{i}", self._loops[f"sh_hum{i}"], (0.07 + 0.17 * p.charge) * w)
        for key, kind, level in (("sh_wisp", "wisp", 0.2), ("sh_moan", "poltergeist", 0.2)):
            xs = [(e.cx - self.view_cx) / (WIDTH / 2) for e in self.enemies if e.kind == kind and not e.dead]
            if xs:
                d = min(xs, key=abs)
                a.loop(key, self._loops[key], level * clamp(1.5 - abs(d)), clamp(d, -1.0, 1.0) * 0.6)
        b = self.boss
        if b is not None and b.engaged and not b.dead:
            key = f"sh_{b.kind_name}"
            d = clamp((b.x - self.view_cx) / (WIDTH / 2), -1.0, 1.0)
            level = (0.16 + 0.05 * b.phase) * (0.35 + 0.65 * clamp(b.fade))
            a.loop(key, self._loops[key], level * (1.0 + 0.6 * bool(b.dying)), d * 0.5)
        self._far_t -= dt
        if self._far_t <= 0:
            name, volume, least, most = snd.FAR[self.theme]
            self._far_t = self._ear.uniform(least, most)
            a.play(name, volume, pitch=self._ear.uniform(0.92, 1.1), pan=self._ear.uniform(-0.8, 0.8))

    def _footfalls(self) -> None:
        """A step each time a foot comes down (two to a stride), on what the place is paved with; a creak each rung."""
        p = self.player
        kind = p.pose()[0]
        beat = int(p.anim * 0.3) if kind == "climb" else int(p.anim / 4)
        if beat == self.beat:
            return
        self.beat = beat
        if kind == "climb":
            self.audio.play("sh_rung", 0.2, pitch=1.0 if beat % 2 else 0.9)
        elif kind == "run":
            k = min(1.0, abs(p.b.vx) / A.RUN)
            c, r = self.m.cell_at(p.cx, p.feet + 4)
            wood = self.m.kind_at(c, r) == "platform"
            name = "sh_rung" if wood else self.snd.STEPS[self.theme]
            self.audio.play(name, 0.1 + 0.14 * k, pitch=1.0 if beat % 2 else 0.92)
            self.fx("step", p.cx + 6 * p.facing, p.feet, force=k, way=p.facing)

    # ------------------------------------------------------------------ pointer input
    def handle(self, e):
        t = e.type
        if t in (pygame.FINGERDOWN, pygame.FINGERMOTION):
            self._saw_finger = True
            w, h = self.view_size
            self.pointers[("f", e.finger_id)] = Input.finger_pos(e) if self.view is None else (e.x * w, e.y * h)
        elif t == pygame.FINGERUP:
            self.pointers.pop(("f", e.finger_id), None)
        elif t == pygame.MOUSEBUTTONDOWN and e.button == 1:
            if getattr(e, "touch", False) and self._saw_finger:
                return
            self.pointers["m"] = self.input.mouse_pos
        elif t == pygame.MOUSEMOTION and "m" in self.pointers:
            if not (getattr(e, "touch", False) and self._saw_finger):
                self.pointers["m"] = self.input.mouse_pos
        elif t == pygame.MOUSEBUTTONUP and e.button == 1:
            self.pointers.pop("m", None)
        elif t == pygame.WINDOWFOCUSLOST:
            self.pointers.clear()

    def resume(self):
        self.pointers.clear()
        self.btn_held = set()

    def on_pause_request(self) -> bool:
        if self.state == "select":
            self.quit_to_menu()
            return True
        return False

    def _btn_at(self, pos):
        x, y = pos
        buttons, slack = BUTTONS, 10
        if self.view is not None:
            from .hud3d import buttons as placed

            buttons, slack = placed(self.view_size), 15
        best, bd = None, 1e9
        for name, (cx, cy, r, _) in buttons.items():
            d = math.hypot(x - cx, y - cy)
            if d <= r + slack and d < bd:
                best, bd = name, d
        return best

    def _pointer_frame(self):
        self.show_buttons = self.input.last_device in ("mouse", "touch")
        held = set()
        area = False
        for key, pos in self.pointers.items():
            b = self._btn_at(pos) if self.show_buttons else None
            if b:
                held.add(b)
            elif key == "m":
                area = True
                self.area_pos = pos
        self.btn_pressed = held - self.btn_held
        self.btn_held = held
        self.area_fire_pressed = area and not self._area_prev
        self.area_fire = area
        self._area_prev = area

    def _controls(self) -> A.Controls:
        inp = self.input
        c = A.Controls()
        bh = self.btn_held
        c.move = clamp(inp.axis()[0] + (1 if "right" in bh else 0) - (1 if "left" in bh else 0), -1, 1)
        c.up = inp.held("up") or "up" in bh
        c.down = inp.held("down") or "down" in bh
        c.jump_pressed = inp.pressed("up") or inp.pressed("action2") or "jump" in self.btn_pressed
        c.hop = inp.pressed("action2") or "jump" in self.btn_pressed
        c.jump_held = inp.held("up") or inp.held("action2") or "jump" in bh
        c.fire_pressed = inp.pressed("action") or "fire" in self.btn_pressed or self.area_fire_pressed
        c.fire_held = inp.held("action") or "fire" in bh or self.area_fire
        if self.area_fire and self.player is not None:
            sx, sy = self.player.shoulder_world()
            if self.view is not None:
                wx, wy = self.view.pick(self.area_pos)
            else:
                wx, wy = self.area_pos[0] + self.cam.x, self.area_pos[1] + self.cam.y
            if math.hypot(wx - sx, wy - sy) > 36:
                c.aim = math.atan2(wy - sy, wx - sx)
        return c

    # ------------------------------------------------------------------ world setup
    def _reset_world(self, m, theme_name):
        self.m = m
        self.theme = theme_name
        m.meta["theme"] = theme_name
        m.set_drawer(art.draw_tile, chunk_px=480)
        self.scenery = art.Scenery(theme_name) if self.view is None else None
        self.enemies: list = []
        self.bolts: list = []
        self.beams: list = []
        self.eshots: list = []
        self.motes: list = []
        self.hearts: list = []
        self.lanterns: list = []
        self.lamps: list = []
        self.lights: list = []
        self.decor: list = []
        self.crumble: dict = {}
        self.gone: dict = {}
        self.crumble_cells: list = []
        self.seal_cells: list = []
        self.exit_pos = None
        self.exit_open = True
        self.arena = None
        self.boss = None
        self.arena_sealed = False
        self.boss_done = False
        self.cam_floor = 0.0
        self.motes_got = 0
        self.kills = 0
        self.ended_by = ""
        self.hits_taken = 0
        self.deaths = 0
        self.shots_hit = 0
        self.oil = 0.0
        self.radiant = 0.0
        self.chain = 0.0
        self.chain_n = 0
        self.stage_time = 0.0
        self.death_t = 0.0
        self.started = False
        self.banner_t = 0.0
        self.progress = 0.0
        self.lead = 0.0
        self.view_cx = 0.0
        self.focus_y = 0.0
        self.max_cam_x = 0.0
        self.start_x = 0.0
        self.max_x = 0.0
        self.particles.clear()
        self.floaters.items.clear()
        self.cam = Camera2D((WIDTH, HEIGHT), (m.width, m.height), rate=6.5)
        bed = f"sh_air_{theme_name}"
        self.audio.warm_loop(bed, self._loops[bed])
        self._far_t = 5.0
        if self.view is not None:
            self.view.fresh()

    def begin_stage(self, i: int):
        self.stage_idx = i
        spec = L.STAGES[i]
        self.spec = spec
        self.state = "play"
        self.music = self.info.music
        m = L.build_stage(i)
        self._reset_world(m, spec["theme"])
        self.score = 0
        self.diff = 1.0
        self.speed = 1.0
        self.spawn_diff = 1.0               # how hard the place being built is (Endless)
        floor_y = 0
        sx = 0
        gate = boss = None
        for e in m.entities:
            k, c, r = e["type"], e["c"], e["r"]
            x = c * T + T / 2
            if k == "start":
                sx, floor_y = x, (r + 1) * T
            elif k == "gate":
                gate = e
            elif k == "boss":
                boss = e
            else:
                self._spawn(k, c, r)
        if gate and boss:
            x0 = gate["c"] * T
            self.arena = (x0, min(x0 + WIDTH, m.width), (gate["r"] + 1) * T)
            self.boss = A.Boss(self, boss["c"] * T + T / 2, boss["r"] * T, spec["boss"], self.arena)
            self.enemies.append(self.boss)
            self.audio.warm_loop(f"sh_{spec['boss']}", self._loops[f"sh_{spec['boss']}"])
        self.exit_open = self.boss is None
        self.player = A.Player(sx, floor_y)
        self.checkpoint = (sx, floor_y)
        self.start_x = sx
        for c in range(m.cols):
            for r in range(m.rows):
                if m.grid[r][c] == L.T_CRUMBLE:
                    self.crumble_cells.append((c, r))
        self.decor = art.make_decor(m, spec["theme"], seed=11 + i)
        self._make_lights()
        self.cam.snap(sx, floor_y - 120)
        self.focus_y = floor_y - 120
        self.cam_floor = self.cam.x
        self._prerender()
        if self.view is not None:
            self.view.enter()

    def _prerender(self):
        """Bake every tile chunk now so scrolling never hitches (the engine window builds its own terrain)."""
        if self.view is None:
            self.m.prewarm()

    def _make_lights(self):
        th = art.THEMES[self.theme]
        m = self.m
        for _spr, x, y, n in self.decor:
            if n == "oil_lamp":
                self.lights.append((x, y - 48, 120, (255, 190, 110), 0.75))
        if th["interior"] and not self.endless:
            for c in range(8, m.cols, 11):
                for r in range(m.rows - 7, 0, -1):
                    if m.get(c, r) == 0 and m.get(c, r - 1) == 0:
                        self.lights.append((c * T + T / 2, (m.rows - 8) * T, 175, th["light"], 0.75))
                        self.decor.append((None, c * T + T / 2, (m.rows - 8) * T, "sconce"))
                        break

    def _spawn(self, kind, c, r, rng=None):
        x, floor, cy = c * T + T / 2, (r + 1) * T, r * T + T / 2
        if kind == "wisp":
            self.enemies.append(A.Wisp(self, x, cy))
        elif kind == "bat":
            self.enemies.append(A.Bat(self, x, cy))
        elif kind == "poltergeist":
            self.enemies.append(A.Poltergeist(self, x, cy))
        elif kind == "shade":
            self.enemies.append(A.Shade(self, x, floor))
        elif kind == "mote":
            self.motes.append(A.Mote(x, cy))
        elif kind == "heart":
            self.hearts.append(A.Heart(x, cy))
        elif kind == "lantern":
            self.lanterns.append({"x": x, "y": floor, "lit": False, "t": 0.0, "k": 0.0})
        elif kind == "lamp":
            self.lamps.append((x, floor))
            self.lights.append((x, floor - 130, 250, (255, 190, 110), 0.85))
        elif kind == "exit":
            self.exit_pos = (x, floor)

    # ------------------------------------------------------------------ endless course
    def start_endless(self):
        self.state = "play"
        self.music = self.info.music
        self.rng = random.Random(random.randrange(1 << 30))
        name = self.rng.choice(ENDLESS_THEMES)
        m = TileMap(192, 18, T, L.KINDS)
        self._reset_world(m, name)
        self.score = 0
        self.stage_idx = None
        self.spec = None
        self.gen_col = 0
        self.start_col = 0
        self.shifted = 0
        self.since_rest = 0                 # chunks since the last lantern
        self.last_chunk = -1
        self._place(L.ENDLESS_START, 0)
        self.gen_col = len(L.ENDLESS_START[0])
        self._extend()
        self._prerender()
        self.cam.snap(self.player.cx, self.player.feet - 120)
        self.focus_y = self.player.feet - 120
        self.max_cam_x = self.cam.x
        if self.view is not None:
            self.view.enter()

    def _place(self, rows, col0):
        m = self.m
        w = len(rows[0])
        off = m.rows - len(rows)
        for r in range(m.rows):
            for c in range(col0, col0 + w):
                m.grid[r][c] = 0
        mapped = []
        for ri, line in enumerate(rows):
            r = ri + off
            for ci, ch in enumerate(line):
                c = col0 + ci
                if c >= m.cols:
                    continue
                if ch in L.LEGEND:
                    m.grid[r][c] = L.LEGEND[ch]
                elif ch in L.ENTITIES:
                    mapped.append((L.ENTITIES[ch], c, r, ch))
        for c in range(col0, min(m.cols, col0 + w)):
            for r in range(m.rows):
                L.cap_ladder(m, c, r)
                if m.grid[r][c] == L.T_CRUMBLE:
                    self.crumble_cells.append((c, r))
        # what lives here goes by where it is on the course, not by who got near it when: a daily is the same for all
        dist = self._along(col0)
        self.spawn_diff = L.endless_diff(dist)
        for kind, c, r, _ch in mapped:
            if kind == "slot":
                if self.rng.random() > min(0.95, 0.6 + 0.08 * self.spawn_diff):
                    continue
                kind = {"w": "wisp", "b": "bat", "s": "shade", "p": "poltergeist"}[L.slot_kind(self.rng, dist)]
            if kind == "heart" and self.rng.random() > L.heart_chance(dist):
                continue
            if kind in L.GROUND_BOUND:
                while r + 1 < m.rows and m.kind_at(c, r + 1) not in ("solid", "platform"):
                    r += 1
                if r + 1 >= m.rows:
                    continue
            if kind == "start":
                self.player = A.Player(c * T + T / 2, (r + 1) * T)
                self.checkpoint = (c * T + T / 2, (r + 1) * T)
                self.start_x = self.player.cx
                self.start_col = c
                continue
            self._spawn(kind, c, r)
        self.decor += art.make_decor(m, self.theme, seed=col0 * 7 + self.shifted, c0=col0, c1=col0 + w)
        for _spr, x, y, n in self.decor[-12:]:
            if n == "oil_lamp":
                self.lights.append((x, y - 48, 120, (255, 190, 110), 0.75))

    @property
    def distance(self) -> float:
        if self.player is None:
            return 0.0
        return max(0.0, (self.max_x - self.start_x) / T)

    def _along(self, col: int) -> float:
        """How far along the Endless course a column of the map is, in metres from the start."""
        return max(0.0, col + self.shifted - self.start_col)

    def spectre_dice(self) -> random.Random:
        """A new spectre's own random numbers. In Endless they come from the course's, so in a daily every player meets
        the same spectres, however they play."""
        return random.Random((self.rng if self.endless else random).randrange(1 << 30))

    def _extend(self):
        m = self.m
        while self.gen_col * T - self.player.cx < 44 * T:
            at = self._along(self.gen_col)
            self.since_rest += 1
            force_rest = self.since_rest >= L.rest_every(at)
            if force_rest:
                self.since_rest = 0
            rows, idx = L.endless_chunk(self.rng, self.last_chunk, at, force_rest)
            w = len(rows[0])
            if self.gen_col + w > m.cols:
                self._shift(72)
            self._place(rows, self.gen_col)
            self.gen_col += w
            self.last_chunk = idx

    def _shift(self, cols):
        """Slide the whole world left so the endless map never runs out of columns."""
        m = self.m
        dx = cols * T
        for row in m.grid:
            row[:-cols] = row[cols:]
            row[-cols:] = bytearray(cols)
        self.gen_col -= cols
        self.shifted += cols
        p = self.player
        p.b.x -= dx
        p.safe = (p.safe[0] - dx, p.safe[1])
        self.checkpoint = (self.checkpoint[0] - dx, self.checkpoint[1])
        self.cam.x -= dx
        self.max_cam_x -= dx
        self.cam_floor -= dx
        self.max_x -= dx
        self.start_x -= dx
        for e in self.enemies:
            e.shift(dx) if hasattr(e, "shift") else self._shift_enemy(e, dx)
        for lst in (self.bolts, self.eshots, self.motes, self.hearts):
            for o in lst:
                o.x -= dx
        for ln in self.lanterns:
            ln["x"] -= dx
        self.lamps = [(x - dx, y) for x, y in self.lamps]
        self.lights = [(x - dx, y, r, c, s) for x, y, r, c, s in self.lights if x - dx > -400]
        self.decor = [(s, x - dx, y, n) for s, x, y, n in self.decor if x - dx > -200]
        self.crumble_cells = [(c - cols, r) for c, r in self.crumble_cells if c - cols >= 0]
        self.crumble = {(c - cols, r): v for (c, r), v in self.crumble.items() if c - cols >= 0}
        self.gone = {(c - cols, r): v for (c, r), v in self.gone.items() if c - cols >= 0}
        for it in self.particles.items:
            it[0] -= dx
        for it in self.floaters.items:
            it[0] -= dx
        self.enemies = [e for e in self.enemies if (e.x if not hasattr(e, "b") else e.b.x) > -300]
        self.lanterns = [ln for ln in self.lanterns if ln["x"] > -300]
        m.invalidate()
        self._prerender()

    @staticmethod
    def _shift_enemy(e, dx):
        if hasattr(e, "b"):
            e.b.x -= dx
        e.x -= dx
        for attr in ("hx", "home", "tx"):
            if hasattr(e, attr):
                setattr(e, attr, getattr(e, attr) - dx)

    # ------------------------------------------------------------------ gameplay helpers
    def glow(self, x, y, r, col, strength=1.0):
        self.glows.append((x, y, r, col, strength))

    def assist(self, mx, my, ang, soft=True):
        """Nudge a shot toward a nearby enemy so keyboard aiming stays forgiving."""
        best, bd = None, 1e9
        lim = 0.5 if soft else 0.1
        for e in self.enemies:
            if e.dead or getattr(e, "phased", False) or abs(e.cx - self.view_cx) > 700:
                continue
            dx, dy = e.cx - mx, e.cy - my
            d = math.hypot(dx, dy)
            if d < 30 or d > 640:
                continue
            diff = (math.atan2(dy, dx) - ang + math.pi) % math.tau - math.pi
            score = d + abs(diff) * 500
            if abs(diff) < lim and score < bd:
                best, bd = diff, score
        return ang + best * 0.85 if best is not None else ang

    def add_bolt(self, x, y, ang):
        r = self.radiant > 0
        self.bolts.append(A.Bolt(x, y, ang, 1, 1 if r else 0, r))
        self.fx("shoot", x, y, aim=ang, big=r)

    def add_beam(self, x, y, ang):
        m = self.m
        length = 900.0
        dx, dy = math.cos(ang), math.sin(ang)
        d = 20.0
        while d < 900:
            if m.kind_at(*m.cell_at(x + dx * d, y + dy * d)) == "solid":
                length = d
                break
            d += 10
        beam = A.Beam(x, y, ang, length)
        self.beams.append(beam)
        self.player.shots += 1
        self.audio.play("sh_beam", 0.7)
        self.shake.add(0.15)
        self.flash.trigger((200, 240, 255), 0.12)
        self.particles.burst(x, y, (210, 245, 255), 9, 0.7)
        self.fx("beam", x, y, end=beam.end, aim=ang)
        self._beam_damage(beam)

    def _beam_damage(self, beam):
        p0 = (beam.x, beam.y)
        p1 = beam.end
        hit_any = False
        for e in self.enemies:
            if e.dead or e in beam.hit:
                continue
            r = e.shot_rect().inflate(12, 12)
            if r.clipline(p0, p1) and e.hurt(self, 3, 1 if math.cos(beam.ang) >= 0 else -1):
                hit_any = True
                beam.hit.add(e)
        for s in self.eshots:
            if not s.dead and pygame.Rect(int(s.x - 14), int(s.y - 14), 28, 28).clipline(p0, p1):
                self._break_shot(s)
        if len(beam.hit) >= 2:
            self.unlock("piercing_light")
        if hit_any:
            self.shots_hit += 1
            self.hitstop(0.05)

    def _break_shot(self, s, color=(190, 150, 255)):
        s.dead = True
        self.particles.burst(s.x, s.y, color, 8, 0.6)
        if s.kind == "orb":
            self.hear("pop", s.x, 0.3, 1.3, 0.03)
        else:
            self.hear(self.snd.BREAKS[s.variant % 3], s.x, 0.45, 1.0, 0.03)
        self.fx("broken", s.x, s.y, thing=None if s.kind == "orb" else s.variant)

    def on_kill(self, e):
        self.kills += 1
        self.unlock("first_light")
        big = e.kind in ("poltergeist", "boss")
        self.hitstop(0.07 if big else 0.04)
        if big:
            self.shake.add(0.15)
        self.audio.play("sh_dissolve", 0.5, pitch=random.uniform(0.9, 1.15), cooldown=0.04)
        if e.kind in self.snd.GOES:
            name, volume = self.snd.GOES[e.kind]
            self.hear(name, e.cx, volume, 1.0 + 0.05 * (self.kills % 3))
        self.fx("banish", e.cx, e.cy, who=e)
        cols = {"wisp": [(120, 220, 255), (240, 255, 255)], "shade": [(255, 120, 90), (110, 80, 170)],
                "poltergeist": [(190, 150, 255), (240, 225, 255)], "bat": [(255, 100, 140), (90, 60, 130)]}.get(
            e.kind, [(255, 255, 255)])
        self.particles.burst(e.cx, e.cy, cols[0], 13, 0.9, colors=cols)
        for _ in range(e.motes):
            self.motes.append(A.Mote(e.cx, e.cy, True, random.uniform(-170, 170), random.uniform(-280, -60)))
        self.floaters.add(e.cx, e.cy - 24, f"+{ENDLESS_KILL if self.endless else 25}", theme.AMBER, 15, 0.7)

    def boss_dying(self, boss):
        for s in self.eshots:
            s.dead = True
            self.fx("broken", s.x, s.y, thing=None)
        self.fx("awaken", boss.x, boss.y, col=boss.spec["col"])
        self.audio.play("sh_portcullis", 0.5, pitch=0.9)
        self.hitstop(0.18)
        self.audio.play("sh_roar", 0.7, pitch=0.7)
        self.flash.trigger((255, 255, 255), 0.35)

    def on_boss_dead(self, boss):
        self.unlock("boss_banished")
        self.boss_done = True
        self.exit_open = True
        for cell in self.seal_cells:
            self.m.grid[cell[1]][cell[0]] = 0
        self.seal_cells.clear()
        self.audio.play("win", 0.6)
        self.audio.play("boom", 0.6, pitch=0.8)
        self.shake.add(0.6)
        self.flash.trigger((255, 255, 255), 0.35)
        for _ in range(boss.motes):
            a = random.uniform(0, math.tau)
            self.motes.append(A.Mote(boss.x, boss.y, True, math.cos(a) * random.uniform(60, 360),
                                     math.sin(a) * random.uniform(60, 360) - 140))
        self.particles.burst(boss.x, boss.y, boss.spec["col"], 34, 1.8, colors=[boss.spec["col"], (255, 255, 255)])
        if self.view is None:               # a banner in the engine window
            self.floaters.add(boss.x, boss.y - 100, "The gate opens", theme.WHITE, 24, 2.2, 30)
        self.fx("finale", boss.x, boss.y, col=boss.spec["col"])

    def collect_mote(self, mote):
        self.motes_got += 1
        self.chain_n = self.chain_n + 1 if self.chain > 0 else 1
        self.chain = 0.55
        self.audio.play("sh_mote", 0.55, pitch=1.0 + min(self.chain_n, 10) * 0.05, cooldown=0.025)
        self.particles.emit(mote.x, mote.y, 3, (255, 224, 140), speed=(30, 90), life=(0.2, 0.4), size=(1.5, 3), glow=True)
        self.fx("mote", mote.x, mote.y)
        if self.radiant <= 0:
            self.oil += OIL_PER_MOTE
            if self.oil >= 100:
                self.oil = 0.0
                self.radiant = RADIANT_TIME
                self.audio.play("powerup", 0.6)
                self.flash.trigger((255, 230, 160), 0.18)
                if self.view is None:       # the engine window's lantern bar says it
                    self.floaters.add(self.player.cx, self.player.cy - 50, "Radiant", theme.AMBER, 20, 1.2)
                self.particles.burst(self.player.cx, self.player.cy, (255, 220, 140), 14, 0.9)
                self.fx("radiant", self.player.cx, self.player.cy)

    def hurt_player(self, dmg, src_x, by=""):
        """Hurt the hunter, knocked away from ``src_x``; ``by`` is what did it (a key of ENDINGS)."""
        p = self.player
        if p.dead or self.over:
            return False
        if not p.hurt(self, dmg, src_x):
            return False
        self.hits_taken += 1
        self.ended_by = by
        self.hitstop(0.09)
        self.shake.add(0.35)
        self.flash.trigger((255, 70, 90), 0.28)
        self.audio.play("hurt", 0.6)
        self.particles.burst(p.cx, p.cy, (255, 120, 140), 9, 0.7)
        if p.hp <= 0:
            self.kill_player()
        else:
            self.fx("hurt", p.cx, p.cy, way=1 if p.b.vx > 0 else -1)
        return True

    def kill_player(self):
        p = self.player
        p.dead = True
        p.b.vy = -430
        p.b.vx = 0
        self.shake.add(0.8)
        self.hitstop(0.14)
        self.flash.trigger((255, 40, 60), 0.4)
        self.audio.play("lose", 0.5)
        self.particles.burst(p.cx, p.cy, (255, 220, 200), 24, 1.2, colors=[(255, 220, 200), (110, 170, 220), (255, 170, 72)])
        self.fx("fallen", p.cx, p.cy)
        self.deaths += 1
        if self.endless:
            self._finish_endless()
        else:
            self.death_t = 1.5

    def respawn(self):
        p = self.player
        x, fy = self.checkpoint
        p.dead = False
        p.hp = MAX_HP
        p.inv = 2.0
        p.lock = 0.0
        p.teleport(x, fy)
        p.safe = (x, fy)
        self.fade = 1.0
        self.cam.snap(x, fy - 120)
        self.focus_y = fy - 120
        self.cam_floor = self.cam.x
        self.bolts.clear()
        self.beams.clear()
        self.eshots.clear()
        if self.arena and not self.boss_done:
            self._unseal()
            b = self.boss
            b.hp = b.max_hp
            b.phase = 0
            b.engaged = False
            b.state = "idle"
            b.st = 0.0
            b.cd = 1.6
            b.inv = 0.0
            b.fade = 1.0
            b.x, b.y = b.cx0, b.home_y
            b.strikes.clear()
            self.enemies = [e for e in self.enemies if not (e.kind == "wisp" and e.active and e.x > self.arena[0])]
        self.floaters.add(x, fy - 90, "Back at the lantern", theme.AMBER, 16, 1.4)
        self.audio.play("sh_kindle", 0.45)
        self.fx("rekindle", x, fy)

    def _unseal(self):
        for c, r in self.seal_cells:
            self.m.grid[r][c] = 0
        self.seal_cells.clear()
        self.arena_sealed = False

    def _seal_arena(self):
        m = self.m
        col = int(self.arena[0] // T)
        for r in range(m.rows):
            if m.grid[r][col] == 0:
                m.grid[r][col] = L.T_SEAL
                self.seal_cells.append((col, r))
        self.arena_sealed = True
        self.boss.engaged = True
        self.audio.play("sh_roar", 0.7, pitch=0.8)
        self.audio.play("sh_portcullis", 0.6)
        self.fx("seal", self.boss.x, self.boss.y, col=self.boss.spec["col"])
        self.shake.add(0.4)
        self.flash.trigger(self.boss.spec["col"], 0.2)
        if self.view is None:               # a banner in the engine window
            self.floaters.add(self.boss.x, self.boss.y - 120, self.boss.spec["name"], theme.WHITE, 22, 2.0, 20)

    # ------------------------------------------------------------------ finishing
    def _finish_stage(self):
        if self.over:
            return
        i = self.stage_idx
        p = self.player
        shots = max(1, p.shots)
        acc = min(1.0, self.shots_hit / shots)
        par = self.spec["par"]
        time_bonus = int(max(0.0, par - self.stage_time) * 4)
        clean = 500 if self.hits_taken == 0 else 0
        if clean and i >= 2:
            self.unlock("untouched")
        acc_bonus = int(acc * 300)
        stage_score = self.motes_got * 10 + self.kills * 25 + time_bonus + clean + acc_bonus + 500
        self.score = stage_score
        best = self.data.get("stage_best")
        if not isinstance(best, list) or len(best) != len(L.STAGES):
            best = [0] * len(L.STAGES)
        best = [v if isinstance(v, int) and not isinstance(v, bool) else 0 for v in best]
        beaten = 0 < best[i] < stage_score
        best[i] = max(best[i], stage_score)
        self.data["stage_best"] = best
        self.data["unlocked"] = max(self.unlocked, min(len(L.STAGES), i + 2))
        times = self.data.get("stage_time")
        if not isinstance(times, list) or len(times) != len(L.STAGES):
            times = [0] * len(L.STAGES)
        if not times[i] or self.stage_time < times[i]:
            times[i] = int(self.stage_time)
        self.data["stage_time"] = times
        self.save()
        total = sum(best)
        last = i == len(L.STAGES) - 1
        self.audio.play("win", 0.7)
        self.flash.trigger((255, 240, 200), 0.3)
        self.particles.burst(p.cx, p.cy, (255, 224, 140), 28, 1.4, colors=[(255, 224, 140), (255, 255, 255), (120, 220, 255)])
        self.hitstop(0.1)
        tally = [("Motes", self.motes_got * 10), ("Spectres", self.kills * 25), ("Time", time_bonus),
                 ("Untouched", clean), ("Aim", acc_bonus), ("Cleared", 500)]
        self.fx("won", p.cx, p.cy, tally=[(name, points) for name, points in tally if points], beaten=beaten)
        stats = [("Time", fmt_time(self.stage_time)), ("Motes", self.motes_got), ("Hits taken", self.hits_taken),
                 ("Accuracy", f"{int(acc * 100)}%")]
        sub = f"{self.spec['name']}: {stage_score:,} points" + (", your best yet" if beaten else "")
        self.game_over(total, won=True, title=self.win_title(), subtitle=sub, stats=stats,
                       delay=1.6 if self.view is None else 4.2,       # the engine window adds the score up first
                       next_action=None if last else (lambda: self.go_stage(i + 1)), next_label="Next stage")

    def win_title(self) -> str:
        return "The night is yours" if self.stage_idx == len(L.STAGES) - 1 else f"Stage {self.stage_idx + 1} clear"

    @property
    def result_label(self) -> str:
        """What the results' big number is: Story submits every stage's best, added up."""
        return self.info.score_label if self.endless else "All stages"

    def go_stage(self, i):
        self.data["retry"] = i
        self.save()
        GameScene.restart(self)

    def restart(self):
        if not self.endless and self.stage_idx is not None:
            self.data["retry"] = self.stage_idx
            self.save()
        super().restart()

    def choose_stage(self):
        """Back to the stage select, from the pause menu."""
        self.data.pop("retry", None)
        super().restart()

    def pause_actions(self) -> list:
        return [] if self.endless else [("Choose a stage", "grid", self.choose_stage)]

    def _endless_score(self) -> int:
        """A point a metre, one a mote and a few a spectre."""
        return int(self.distance) + self.motes_got + self.kills * ENDLESS_KILL

    def _finish_endless(self):
        dist = int(self.distance)
        self.score = self._endless_score()
        title, tip = self.ending()
        self.game_over(self.score, won=False, title=title, subtitle=tip,
                       stats=[("Distance", f"{dist} m"), ("Motes", self.motes_got), ("Spectres", self.kills),
                              ("Time", fmt_time(self.stage_time))], delay=1.2 if self.view is None else 2.6)

    def ending(self) -> tuple[str, str]:
        """The title for what put the lantern out, and a word on how to do better."""
        return ENDINGS.get(self.ended_by, ("Swallowed by the night", ""))

    # ------------------------------------------------------------------ update
    def update(self, dt):
        super().update(dt)
        if self.state == "select":
            self._update_select(dt)
            return
        if self.view is not None and not self.view.loaded:
            return                          # the stage is still being made: nothing moves until it shows
        self._pointer_frame()
        self.banner_t += dt
        self.fade = max(0.0, self.fade - dt * 2.2)
        self.chain = max(0.0, self.chain - dt)
        self._sounds(dt)                    # held through a hitstop and behind the results' first moments, not cut
        if self.over:
            if self.view is not None and self._results is not None and self.view.hud.end_t > 0.9 and self.input.any_pressed():
                self._results_delay = 0.0   # seen enough: on to the results
                self.input.consume()
            return
        if self.frozen:
            return
        self._play(dt)

    def _play(self, dt):
        p = self.player
        c = self._controls()
        if not self.started and (self.input.any_pressed() or abs(c.move) > 0.3 or self.btn_held):
            self.started = True
            self.banner_t = 0.0
        if self.started:
            self.stage_time += dt
        self.view_cx = self.cam.x + WIDTH / 2
        if self.death_t > 0:
            self.death_t -= dt
            if self.death_t <= 0:
                self.respawn()
        if p.dead or not self.started:
            c = A.Controls()
        p.update(self, dt, c)
        self._footfalls()
        self._player_bounds(dt)
        if self.endless:
            self.max_x = max(self.max_x, p.cx)
            self._extend()
            self.diff = L.endless_diff(self.distance)
            self.speed = 1.0 + (self.diff - 1) * 0.15
            self.score = self._endless_score()
            if self.distance >= 400:
                self.unlock("far_run")
        else:
            self.score = self.motes_got * 10 + self.kills * 25
        self.radiant = max(0.0, self.radiant - dt)
        self._update_crumble(dt)
        self._boss_trigger(dt)
        self._camera(dt)
        if self.started:
            self._update_actors(dt)
        self._hazards()
        self._pickups(dt)
        self._exit()
        for ln in self.lanterns:
            ln["t"] += dt
            ln["k"] = damp(ln["k"], 1.0 if ln["lit"] else 0.0, 5, dt)

    def _player_bounds(self, dt):
        p, m = self.player, self.m
        if self.endless:
            # the left edge of the view is a wall: the course only ever goes forward
            lo = self.cam.x + 18
            if p.b.x < lo:
                p.b.x = lo
                p.b.vx = max(p.b.vx, 0)
        if p.b.y > m.height + 60 and not p.dead:
            p.inv = 0.0
            self.hurt_player(1, p.cx, "fall")
            if not p.dead:
                self._put_back()
                self.audio.play("error", 0.4)
                self.floaters.add(p.cx, p.feet - 80, "Oops", theme.TEXT_DIM, 14, 0.8)

    def _put_back(self):
        """After a fall or spikes: to where the hunter last stood safely. In Endless that can be out of view already, and
        nobody can go back there, so it is the first safe ground still in view."""
        p, m = self.player, self.m
        x, fy = p.safe
        if self.endless and x < self.cam.x + 18 + T:
            for c in range(int(self.cam.x // T) + 2, m.cols - 1):
                r = next((r for r in range(m.rows - 1, 2, -1) if m.kind_at(c, r - 1) == m.kind_at(c, r - 2) == EMPTY), 0)
                p.teleport(c * T + T / 2, r * T)
                if p._safe_ground(m):
                    x, fy = p.safe = (p.cx, r * T)
                    break
        p.teleport(x, fy)
        p.inv = 1.6
        self.fx("rekindle", x, fy)

    def _camera(self, dt):
        p = self.player
        tgt_lead = p.facing * 120
        self.lead = damp(self.lead, tgt_lead, 2.6, dt)
        if p.b.on_ground or p.on_ladder:
            self.focus_y = damp(self.focus_y, p.cy, 4.0, dt)
        else:
            self.focus_y = clamp(self.focus_y, p.cy - 140, p.cy + 110)
        self.cam.follow(p.cx, self.focus_y, dt, lead_x=self.lead, lead_y=-30)
        if self.endless:
            self.max_cam_x = max(self.max_cam_x, self.cam.x)
            self.cam.x = self.max_cam_x
        if self.arena_sealed:
            self.cam_floor = damp(self.cam_floor, self.arena[0], 3.0, dt)
            self.cam.x = max(self.cam.x, min(self.cam_floor, self.m.width - WIDTH))
        self.view_cx = self.cam.x + WIDTH / 2

    def _boss_trigger(self, dt):
        if (self.arena and not self.arena_sealed and not self.boss_done and not self.player.dead
                and self.player.cx > self.arena[0] + 6 * T):
            self._seal_arena()

    def _update_crumble(self, dt):
        p, m = self.player, self.m
        if p.b.on_ground and not p.on_ladder and not p.dead:
            r = int((p.feet + 2) // T)
            for c in range(int(p.b.x // T), int((p.b.x + p.b.w) // T) + 1):
                if m.get(c, r) == L.T_CRUMBLE and (c, r) not in self.crumble:
                    self.crumble[(c, r)] = 0.0
                    self.audio.play("tick", 0.3, pitch=0.6, cooldown=0.05)
        for key in list(self.crumble):
            self.crumble[key] += dt
            if self.crumble[key] > 0.5:
                c, r = key
                m.grid[r][c] = 0
                self.gone[key] = 3.2
                del self.crumble[key]
                self.particles.emit(c * T + T / 2, r * T + T / 2, 10, (140, 130, 120), speed=(30, 140), angle=(60, 120),
                                    life=(0.3, 0.7), size=(2, 5), gravity=700, drag=1.2, kind="square")
                self.audio.play("sh_crumble", 0.35, cooldown=0.05)
                self.fx("cave_in", c * T + T / 2, r * T + T / 2)
        for key in list(self.gone):
            self.gone[key] -= dt
            if self.gone[key] <= 0:
                c, r = key
                cell = pygame.Rect(c * T, r * T, T, T)
                if not cell.colliderect(p.b.rect.inflate(4, 4)):
                    m.grid[r][c] = L.T_CRUMBLE
                    del self.gone[key]
                else:
                    self.gone[key] = 0.3

    # ------------------------------------------------------------------ actors
    def _update_actors(self, dt):
        p = self.player
        vcx = self.view_cx
        for e in self.enemies:
            ex = e.b.x if hasattr(e, "b") else e.x
            near = abs(ex - vcx) < 960 or e.kind == "boss"
            if near or e.active:
                e.active = abs(ex - vcx) < 1200 or e.kind == "boss"
                e.update(self, dt)
        # contact damage
        pr = p.hurt_rect()
        if not p.dead and p.inv <= 0:
            for e in self.enemies:
                if e.dead or not e.active or not e.contact:
                    continue
                if e.kind == "boss":
                    if e.deadly and pr.colliderect(e.touch_rect()):
                        self.hurt_player(1, e.x, "boss")
                        break
                    for sr in e.strike_rects():
                        if pr.colliderect(sr):
                            self.hurt_player(1, sr.centerx, "strike")
                            break
                elif getattr(e, "phased", False):
                    continue
                elif pr.colliderect(e.touch_rect()):
                    self.hurt_player(1, e.cx, e.kind)
                    break
        self.enemies = [e for e in self.enemies if not e.dead]
        self._update_shots(dt)

    def _update_shots(self, dt):
        m = self.m
        p = self.player
        for b in self.bolts:
            b.life -= dt
            b.x += b.vx * dt
            b.y += b.vy * dt
            if b.life <= 0:
                b.life = -1
                continue
            if m.kind_at(*m.cell_at(b.x, b.y)) == "solid":
                b.life = -1
                self.particles.sparks(b.x, b.y, (255, 224, 150), 6, direction=180 if b.vx > 0 else 0, spread=70)
                self.hear("sh_ping", b.x, 0.32, 1.0 + 0.06 * (self.player.shots % 3), 0.04)
                self.fx("ping", b.x, b.y, vx=b.vx, vy=b.vy)
                continue
            self.particles.trail(b.x, b.y, (255, 214, 120), 3.5 if b.big else 2.8, 0.18)
            for e in self.enemies:
                if e.dead or e in b.hit or not e.active:
                    continue
                if e.shot_rect().collidepoint(b.x, b.y):
                    if e.hurt(self, b.dmg, 1 if b.vx > 0 else -1):
                        if not b.hit:
                            self.shots_hit += 1
                        b.hit.add(e)
                        if b.pierce > 0:
                            b.pierce -= 1
                        else:
                            b.life = -1
                            break
                    elif e.kind == "boss":
                        b.life = -1
                        self.particles.sparks(b.x, b.y, (255, 255, 255), 5, direction=180 if b.vx > 0 else 0)
                        self.audio.play("tick", 0.3, pitch=0.7, cooldown=0.05)
                        self.fx("ping", b.x, b.y, vx=b.vx, vy=b.vy)
                        break
            if b.life > 0:
                for s in self.eshots:
                    if not s.dead and s.kind == "orb" and (s.x - b.x) ** 2 + (s.y - b.y) ** 2 < 18 * 18:
                        self._break_shot(s, (255, 150, 230))
                        if b.pierce <= 0:
                            b.life = -1
                        break
        self.bolts = [b for b in self.bolts if b.life > 0]
        for bm in self.beams:
            bm.life -= dt
            if bm.life > bm.max_life - 0.12:
                self._beam_damage(bm)
        self.beams = [b for b in self.beams if b.life > 0]
        pr = p.hurt_rect()
        for s in self.eshots:
            s.life -= dt
            s.spin += dt * 8
            if s.kind == "object":
                s.vy += 800 * dt
            s.x += s.vx * dt
            s.y += s.vy * dt
            if s.life <= 0:
                s.dead = True
                continue
            if m.kind_at(*m.cell_at(s.x, s.y)) == "solid":
                self._break_shot(s, (200, 180, 150) if s.kind == "object" else (190, 150, 255))
                continue
            near = pr.inflate(2, 2).collidepoint(s.x, s.y) or (pr.centerx - s.x) ** 2 + (pr.centery - s.y) ** 2 < (s.r + 10) ** 2
            if not p.dead and near and self.hurt_player(1, s.x, s.kind):
                self._break_shot(s)
        self.eshots = [s for s in self.eshots if not s.dead]

    def _hazards(self):
        p, m = self.player, self.m
        if p.dead:
            return
        rect = p.rect()
        for c, r in m.query(rect.inflate(0, 0), "hazard"):
            zone = pygame.Rect(c * T + 6, r * T + 14, T - 12, T - 14)
            if zone.colliderect(rect):
                if p.inv <= 0:
                    self.hurt_player(1, p.cx + (1 if p.b.vx < 0 else -1), "spikes")
                    if not p.dead:
                        self._put_back()
                break

    def _pickups(self, dt):
        p = self.player
        for mo in self.motes:
            mo.update(self, dt)
        self.motes = [mo for mo in self.motes if not mo.dead]
        pr = p.rect()
        for h in self.hearts:
            h.t += dt
            if not h.dead and not p.dead and (h.x - p.cx) ** 2 + (h.y - p.cy) ** 2 < 30 * 30:
                h.dead = True
                if p.hp < MAX_HP:
                    p.hp += 1
                    self.floaters.add(h.x, h.y - 20, "+1 heart", (255, 140, 160), 16, 1.0)
                else:
                    self.motes_got += 5
                    self.floaters.add(h.x, h.y - 20, "+5", theme.AMBER, 16, 0.8)
                self.audio.play("powerup", 0.5, pitch=1.2)
                self.particles.burst(h.x, h.y, (255, 120, 150), 10, 0.8)
                self.fx("heart", h.x, h.y)
        self.hearts = [h for h in self.hearts if not h.dead]
        for ln in self.lanterns:
            if not ln["lit"] and not p.dead and abs(ln["x"] - p.cx) < 30 and abs(ln["y"] - p.feet) < 70:
                ln["lit"] = True
                self.checkpoint = (ln["x"], ln["y"])
                heal = 2 if self.endless and self.distance < L.ENDLESS_FULL else 1
                p.hp = min(MAX_HP, p.hp + heal)
                self.audio.play("bell", 0.6)
                self.particles.burst(ln["x"], ln["y"] - 40, (255, 200, 110), 14, 0.9)
                self.audio.play("sh_kindle", 0.4)
                self.fx("lantern", ln["x"], ln["y"] - 38)
                self.floaters.add(ln["x"], ln["y"] - 100, "Lantern lit" if self.endless else "Checkpoint", theme.AMBER, 16, 1.2)
        del pr

    def _exit(self):
        if self.exit_pos is None or not self.exit_open or self.over or self.player.dead:
            return
        x, y = self.exit_pos
        if pygame.Rect(int(x - 28), int(y - 120), 56, 120).colliderect(self.player.rect()):
            self._finish_stage()

    # ------------------------------------------------------------------ stage select
    def _card_rect(self, i):
        if self.view is not None:
            from .menu3d import press_rect

            return press_rect(i, self.view_size)
        col, row = i % 3, i // 3
        w, h, gap = 372, 238, 24
        x0 = (WIDTH - (3 * w + 2 * gap)) // 2
        return pygame.Rect(x0 + col * (w + gap), 150 + row * (h + gap), w, h)

    def _update_select(self, dt):
        self.sel_t += dt
        inp = self.input
        n = len(L.STAGES)
        if inp.nav("right"):
            self.cursor = (self.cursor + 1) % n
            self.audio.play("hover", 0.5)
        if inp.nav("left"):
            self.cursor = (self.cursor - 1) % n
            self.audio.play("hover", 0.5)
        if inp.nav("down"):
            self.cursor = (self.cursor + 3) % n
            self.audio.play("hover", 0.5)
        if inp.nav("up"):
            self.cursor = (self.cursor - 3) % n
            self.audio.play("hover", 0.5)
        if inp.last_device == "mouse" and inp.mouse_moved:
            for i in range(n):
                if self._card_rect(i).collidepoint(inp.mouse_pos):
                    self.cursor = i
        go = inp.pressed("confirm") or inp.pressed("action")
        if inp.clicked(1):
            for i in range(n):
                if self._card_rect(i).collidepoint(inp.mouse_pos):
                    self.cursor = i
                    go = True
            if self.view is not None and self.view.menu.play_rect().collidepoint(inp.mouse_pos):
                go = True
        if go:
            if self.cursor < self.unlocked:
                self.audio.play("click", 0.7)
                self.begin_stage(self.cursor)
                self.input.consume()
            else:
                self.audio.play("error", 0.5)
                if self.view is not None:
                    self.view.menu.refuse(self.cursor)

    def _minimap(self, i, size):
        key = ("sh_minimap", i, size)

        def make():
            m = L.build_stage(i)
            w, h = size
            base = pygame.Surface((m.cols, m.rows), pygame.SRCALPHA)
            for r in range(m.rows):
                for c in range(m.cols):
                    v = m.grid[r][c]
                    if v:
                        base.set_at((c, r), (*art.minimap_color(v), 255))
            for e in m.entities:
                col = {"lantern": (255, 200, 90), "exit": (120, 255, 170), "boss": (255, 90, 140)}.get(e["type"])
                if col:
                    for dc in (-1, 0, 1):
                        for dr in (-1, 0):
                            base.set_at((min(m.cols - 1, max(0, e["c"] + dc)), max(0, e["r"] + dr)), (*col, 255))
            band = pygame.transform.smoothscale(base, (w, min(h, int(m.rows * w / m.cols * 3.4))))
            out = pygame.Surface((w, h), pygame.SRCALPHA)
            th = art.THEMES[L.STAGES[i]["theme"]]
            out.blit(draw.vgradient((w, h), *th["sky"]), (0, 0))
            out.blit(band, (0, h - band.get_height()))
            return out

        return draw.cached(key, make)

    def _draw_select(self, surf):
        surf.blit(draw.vgradient((WIDTH, HEIGHT), (10, 12, 34), (46, 34, 76)), (0, 0))
        t = self.sel_t
        # a few slow, faint lantern glows give the menu some life without fogging the cards
        for k in range(3):
            gx = (k * 480 + t * 12 * (1 + k % 2)) % (WIDTH + 200) - 100
            draw.glow(surf, (gx, 110 + 40 * math.sin(t * 0.6 + k)), 170, (255, 190, 100), 0.12)
        surf.blit(_full_moon(), (1080, 44))
        draw_vtext(surf, "Choose a stage", (WIDTH // 2, 62), 28, theme.TEXT, anchor="center", weight=1.2)
        draw_text(surf, "Clear a stage to light the way to the next one.", (WIDTH // 2, 100), 16, theme.TEXT_DIM, anchor="center")
        pointer = self.input.last_device in ("mouse", "touch")
        for i, spec in enumerate(L.STAGES):
            self._draw_card(surf, i, spec, i == self.cursor, pointer)
        if pointer:
            draw_text(surf, "Click a stage to play", (WIDTH // 2, HEIGHT - 36), 14, theme.TEXT_FAINT, anchor="center")
        else:
            hints = [("Arrows", "Choose"), ("Enter", "Play"), ("Esc", "Leave")]
            hud.keycaps(surf, hints, ((WIDTH - hud.keycaps_width(hints)) // 2, HEIGHT - 36))

    def _draw_card(self, surf, i, spec, sel, pointer):
        rect = self._card_rect(i)
        locked = i >= self.unlocked
        accent = STAGE_COLORS[i]
        rect = rect.move(0, -6 if sel else 0)
        draw.shadow(surf, rect, theme.RADIUS_L, 20, (0, 10), 140 if sel else 90)
        draw.round_rect(surf, rect, (*(theme.SURFACE_2 if sel else theme.SURFACE), 245), theme.RADIUS_L)
        if sel:
            # white focus ring, the same selection cue as the launcher
            draw.outline_rect(surf, rect.inflate(8, 8), (*theme.FOCUS, 255), theme.RADIUS_L + 4, 2)
        pad = 12
        mm = pygame.Rect(rect.x + pad, rect.y + 44, rect.w - pad * 2, 96)
        surf.blit(self._minimap(i, mm.size), mm.topleft)
        badge = pygame.Rect(rect.x + pad, rect.y + 10, 34, 26)
        draw.round_rect(surf, badge, (*accent, 255), 8)
        draw_vtext(surf, f"{i + 1}", badge.center, 14, theme.TEXT_DARK, anchor="center", weight=1.2)
        title, ts = fit_vtext(spec["name"], 17, rect.w - 130, min_size=12, weight=1.2)
        draw_vtext(surf, title, (badge.right + 10, rect.y + 23), ts, theme.TEXT, anchor="midleft", weight=1.2)
        if spec["boss"]:
            icons.draw_icon(surf, "sword", (rect.right - 26, rect.y + 23), 20, theme.TEXT_DIM)
        if not locked:
            draw_paragraph(surf, spec["blurb"], (rect.x + pad, rect.y + 150, rect.w - pad * 2, 40), 14,
                           theme.TEXT_DIM, line_height=1.3, max_lines=2)
        best = self.stage_best(i)
        if best:
            draw_vtext(surf, f"Best  {best:,}", (rect.x + pad, rect.bottom - 22), 13, theme.TEXT_DIM, anchor="midleft",
                       weight=1.1)
            icons.draw_icon(surf, "check", (rect.right - 26, rect.bottom - 22), 18, theme.GREEN)
        elif not locked:
            draw_vtext(surf, "Not cleared", (rect.x + pad, rect.bottom - 22), 13, theme.TEXT_FAINT, anchor="midleft",
                       weight=1.1)
        if locked:
            veil = pygame.Surface(rect.size, pygame.SRCALPHA)
            pygame.draw.rect(veil, (8, 10, 22, 190), veil.get_rect(), border_radius=theme.RADIUS_L)
            surf.blit(veil, rect.topleft)
            icons.draw_icon(surf, "lock", (rect.centerx, rect.centery - 10), 40, theme.TEXT_DIM)
            draw_vtext(surf, f"Clear stage {i} to unlock", (rect.centerx, rect.bottom - 40), 13, theme.TEXT_DIM,
                       anchor="center", weight=1.1)
        elif sel and not pointer:
            a = 0.5 + 0.5 * math.sin(self.sel_t * 5)
            draw_vtext(surf, "Play", (rect.right - pad, rect.bottom - 22), 13, theme.TEXT, anchor="midright",
                       weight=1.15, alpha=int(150 + 105 * a))

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        if self.state == "select":
            self._draw_select(surf)
            return
        sx, sy = self.shake.offset
        cam = self.cam
        ox, oy = cam.offset
        off = (ox + sx, oy + sy)
        self.glows = []
        self.scenery.draw(surf, cam.x, cam.y, self.time, HEIGHT, self.m.height)
        self._draw_world(surf, off)
        self.scenery.draw_front(surf, cam.x, cam.y, self.time, HEIGHT, self.m.height)
        self._flush_glows(surf, off)
        surf.blit(draw.vignette((WIDTH, HEIGHT), 150), (0, 0))
        self.draw_fx(surf, off)
        self._draw_hud(surf)
        if self.show_buttons:
            self._draw_buttons(surf)
        if self.fade > 0.01:
            veil = draw.cached(("sh_fade", 1), lambda: _black())
            veil.set_alpha(int(255 * clamp(self.fade)))
            surf.blit(veil, (0, 0))
        if not self.started and not self.over:
            dev = self.input.last_device
            txt = "Press any key to start" if dev in ("keyboard", "gamepad") else "Tap anywhere to start"
            self.draw_prompt(surf, txt, HEIGHT - 120)
            if not self.show_buttons:
                hints = [("Arrows", "Run"), ("Up", "Jump"), ("Space", "Fire")]
                hud.keycaps(surf, hints, ((WIDTH - hud.keycaps_width(hints)) // 2, HEIGHT - 76))
        elif self.banner_t < 2.6 and not self.endless and self.spec:
            self._draw_banner(surf)

    def _draw_banner(self, surf):
        t = self.banner_t
        a = clamp(min(t / 0.3, (2.6 - t) / 0.5))
        k = out_cubic(clamp(t / 0.5))
        y = 200 - (1 - k) * 18
        hud.banner(surf, self.spec["name"], (WIDTH // 2, y), 28, sub=f"Stage {self.stage_idx + 1}", alpha=int(255 * a))

    def _flush_glows(self, surf, off):
        ox, oy = off
        for x, y, r, col, st in self.glows:
            sx, sy = x + ox, y + oy
            if -r < sx < WIDTH + r and -r < sy < HEIGHT + r:
                draw.glow(surf, (sx, sy), (int(r) + 7) // 8 * 8, col, round(st * 10) / 10)

    def _draw_world(self, surf, off):
        cam = self.cam
        ox, oy = off
        vx0, vx1 = cam.x - 120, cam.x + WIDTH + 120
        t = self.time
        # set dressing and light sources behind the tiles
        for spr, x, y, n in self.decor:
            if x < vx0 or x > vx1:
                continue
            if n == "sconce":
                fl = 0.8 + 0.2 * math.sin(t * 9 + x)
                pygame.draw.rect(surf, (60, 50, 50), (x + ox - 4, y + oy, 8, 14))
                pygame.draw.circle(surf, (255, 200, 110), (x + ox, y + oy - 4), 6 * fl)
                pygame.draw.circle(surf, (255, 250, 220), (x + ox, y + oy - 4), 3 * fl)
            else:
                surf.blit(spr, (x + ox - spr.get_width() // 2, y + oy - spr.get_height()))
                if n == "oil_lamp":
                    fl = 0.7 + 0.3 * math.sin(t * 11 + x)
                    self.glow(x, y - 48, 110, (255, 190, 110), 0.5 * fl)
        for x, y in self.lamps:
            if vx0 < x < vx1:
                surf.blit(art.lamp_sprite(), (x + ox - 22, y + oy - 150))
        for lx, ly, r, col, st in self.lights:
            if vx0 - r < lx < vx1 + r:
                fl = 1.0 + 0.06 * math.sin(t * 7 + lx)
                self.glow(lx, ly, r, col, st * fl)
        if self.exit_pos:
            x, y = self.exit_pos
            if vx0 < x < vx1:
                surf.blit(art.gate_sprite(self.exit_open), (x + ox - 48, y + oy - 150))
                if self.exit_open:
                    self.glow(x, y - 60, 200, (200, 220, 255), 0.8 + 0.2 * math.sin(t * 3))
        for ln in self.lanterns:
            if vx0 < ln["x"] < vx1:
                surf.blit(art.lantern_sprite(ln["lit"]), (ln["x"] + ox - 20, ln["y"] + oy - 76))
                k = ln["k"]
                self.glow(ln["x"], ln["y"] - 40, 120 + int(110 * k), (255, 190, 100) if k > 0.5 else (90, 130, 190),
                          (0.35 + 0.55 * k) * (1 + 0.06 * math.sin(ln["t"] * 8)))
        self._draw_tiles(surf, off)
        self._draw_dynamic_tiles(surf, off)
        for h in self.hearts:
            if vx0 < h.x < vx1:
                s = art.heart_sprite()
                surf.blit(s, (h.x + ox - 15, h.y + oy - 15 + math.sin(h.t * 3) * 4))
                self.glow(h.x, h.y, 60, (255, 90, 130), 0.6)
        ms = art.mote_sprite()
        for mo in self.motes:
            if vx0 < mo.x < vx1:
                surf.blit(ms, (mo.x + ox - ms.get_width() / 2, mo.y + oy - ms.get_height() / 2 + math.sin(t * 4 + mo.bob) * 2))
                self.glow(mo.x, mo.y, 28, (255, 210, 110), 0.7)
        for e in self.enemies:
            ex = e.b.x if hasattr(e, "b") else e.x
            if vx0 - 150 < ex < vx1 + 150 or e.kind == "boss":
                e.draw(self, surf, off)
        for s in self.eshots:
            self._draw_eshot(surf, s, off)
        for bm in self.beams:
            self._draw_beam(surf, bm, off)
        for b in self.bolts:
            x, y = b.x + ox, b.y + oy
            pygame.draw.circle(surf, (255, 236, 190), (x, y), 6 if b.big else 4.5)
            pygame.draw.circle(surf, (255, 255, 255), (x, y), 3 if b.big else 2.2)
            self.glow(b.x, b.y, 64 if b.big else 48, (255, 190, 100), 0.9)
            pygame.draw.line(surf, (255, 200, 110), (x, y), (x - b.vx * 0.022, y - b.vy * 0.022), 3 if b.big else 2)
        self.player.draw(self, surf, off)

    def _draw_tiles(self, surf, off):
        self.m.draw(surf, off)

    def _draw_dynamic_tiles(self, surf, off):
        m = self.m
        ox, oy = off
        t = self.time
        x0, x1 = self.cam.x - T, self.cam.x + WIDTH + T
        name = self.theme
        for c, r in self.crumble_cells:
            if c * T < x0 or c * T > x1 or m.get(c, r) != L.T_CRUMBLE:
                continue
            cracked = (c, r) in self.crumble
            jx = random.randint(-1, 1) if cracked else 0
            surf.blit(art.crumble_sprite(name, cracked), (c * T + ox + jx, r * T + oy))
        for c, r in self.seal_cells:
            a = 0.6 + 0.4 * math.sin(t * 8 + r)
            col = self.boss.spec["col"] if self.boss else (255, 255, 255)
            rect = pygame.Rect(c * T + ox + 6, r * T + oy, T - 12, T)
            pygame.draw.rect(surf, tuple(int(v * 0.35 * a) for v in col), rect)
            pygame.draw.line(surf, col, (rect.centerx, rect.top), (rect.centerx, rect.bottom), 2)
            if r % 3 == 0:
                self.glow(c * T + T / 2, r * T + T / 2, 70, col, 0.5)

    def _draw_eshot(self, surf, s, off):
        x, y = s.x + off[0], s.y + off[1]
        if not (-30 < x < WIDTH + 30 and -30 < y < HEIGHT + 30):
            return
        if s.kind == "orb":
            col = (255, 130, 230)
            pygame.draw.circle(surf, (120, 40, 130), (x, y), s.r + 2)
            pygame.draw.circle(surf, col, (x, y), s.r)
            pygame.draw.circle(surf, (255, 240, 255), (x, y), s.r * 0.45)
            self.glow(s.x, s.y, 56, col, 0.9)
        else:
            A.draw_object(surf, x, y, s.spin, s.variant)
            self.glow(s.x, s.y, 36, (255, 220, 160), 0.4)

    def _draw_beam(self, surf, bm, off):
        k = bm.life / bm.max_life
        x0, y0 = bm.x + off[0], bm.y + off[1]
        x1, y1 = bm.end[0] + off[0], bm.end[1] + off[1]
        w = 4 + 26 * k
        pygame.draw.line(surf, (190, 230, 255), (x0, y0), (x1, y1), int(w))
        pygame.draw.line(surf, (255, 255, 255), (x0, y0), (x1, y1), max(2, int(w * 0.45)))
        n = max(2, int(bm.length / 150))
        for i in range(n + 1):
            f = i / n
            self.glow(bm.x + (bm.end[0] - bm.x) * f, bm.y + (bm.end[1] - bm.y) * f, 90, (170, 220, 255), 0.7 * k)

    # ------------------------------------------------------------------ HUD
    def _draw_hud(self, surf):
        p = self.player
        # lives and lantern on one tile at the top left
        left = pygame.Rect(32, 24, 214, 84)
        hud.tile(surf, left)
        for i in range(MAX_HP):
            x = left.x + 29 + i * 34
            full = i < p.hp
            flash = p.inv > 1.2 and i == p.hp
            icons.draw_icon(surf, "heart" if full else "heart_outline", (x, left.y + 26), 24,
                            theme.RED if full else (theme.TEXT if flash else theme.TEXT_FAINT))
        radiant = self.radiant > 0
        draw_vtext(surf, "RADIANT" if radiant else "LANTERN", (left.x + 16, left.y + 54), 10,
                   theme.TEXT if radiant else theme.TEXT_FAINT, anchor="midleft", weight=1.05)
        frac = self.radiant / RADIANT_TIME if radiant else self.oil / 100
        hud.bar(surf, pygame.Rect(left.x + 16, left.y + 64, left.w - 32, 8), frac,
                (255, 230, 150) if radiant else theme.AMBER)
        score = pygame.Rect(WIDTH // 2 - 80, 24, 160, 64)
        hud.stat(surf, score, self.info.score_label, self.info.fmt(self.score, self.mode), theme.TEXT, 24)
        if self.endless:
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 130, 24, 130, 64), "DISTANCE", f"{int(self.distance)} m", theme.TEXT,
                     22)
            self.draw_best(surf, (WIDTH - 32, 108), anchor="topright")
        else:
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 104, 24, 104, 64), "MOTES", f"{self.motes_got}", theme.TEXT, 22)
            hud.stat(surf, pygame.Rect(WIDTH - 32 - 104 - 8 - 104, 24, 104, 64), "TIME", fmt_time(self.stage_time),
                     theme.TEXT, 22)
            # progress track: where the hero is between start and gate
            if self.exit_pos and not (self.arena_sealed and not self.boss_done):
                x0, x1 = self.start_x, self.exit_pos[0]
                prog = clamp((p.cx - x0) / max(1.0, x1 - x0))
                tr = pygame.Rect(WIDTH // 2 - 130, 104, 260, 6)
                hud.bar(surf, tr, prog, theme.TEXT_DIM)
                for ln in self.lanterns:
                    fx = tr.x + tr.w * clamp((ln["x"] - x0) / max(1.0, x1 - x0))
                    pygame.draw.circle(surf, theme.AMBER if ln["lit"] else theme.TEXT_FAINT, (fx, tr.centery), 4)
        b = self.boss
        if b and b.engaged and not b.dead:
            self._draw_boss_bar(surf, b)

    def _draw_boss_bar(self, surf, b):
        w = 560
        rect = pygame.Rect((WIDTH - w) // 2, 124, w, 16)
        hud.tile(surf, rect.inflate(8, 8))
        frac = clamp(b.hp / b.max_hp)
        hud.bar(surf, rect, frac, b.spec["col"])
        for k in (1, 2):
            x = rect.x + rect.w * k / 3
            pygame.draw.line(surf, theme.SURFACE, (x, rect.y), (x, rect.bottom - 1), 2)
        draw_vtext(surf, b.spec["name"], (WIDTH // 2, rect.bottom + 22), 14, theme.TEXT, anchor="center", weight=1.15)

    def _draw_buttons(self, surf):
        for name, (cx, cy, r, icon) in BUTTONS.items():
            if name in ("up", "down") and not self._near_ladder():
                a = 70
            else:
                a = 150
            held = name in self.btn_held
            base = draw.cached(("sh_btn", r), lambda r=r: _disc(r))
            base.set_alpha(120 if held else 70)
            surf.blit(base, (cx - r - 2, cy - r - 2))
            icons.draw_icon(surf, icon, (cx, cy - (4 if name in BUTTON_LABELS else 0)), int(r * 0.9),
                            theme.TEXT, alpha=a + 80)
            if name in ("jump", "fire"):
                draw_vtext(surf, BUTTON_LABELS[name], (cx, cy + r * 0.58), 12, theme.TEXT_DIM, anchor="center",
                           weight=1.1, alpha=a + 60)

    def _near_ladder(self):
        p = self.player
        return p is not None and (p.on_ladder or p._ladder_here(self.m) or p._ladder_below(self.m))


def _disc(r):
    """A soft neutral disc for the touch buttons, built once per radius."""
    s = pygame.Surface((r * 2 + 4, r * 2 + 4), pygame.SRCALPHA)
    pygame.draw.circle(s, (*theme.SURFACE_3, 255), (r + 2, r + 2), r)
    return s


def _black():
    s = pygame.Surface((WIDTH, HEIGHT))
    s.fill((0, 0, 0))
    return s
