"""Grove Quest: a compact top-down action adventure."""

from __future__ import annotations

import math
import random
from collections import OrderedDict

import pygame

from ...config import WIDTH
from ...core.input import PAD_LB, PAD_RB
from ...core.tween import in_out_cubic
from ...gfx import draw, theme
from ...ui import hud as ui_hud
from ..base import GameScene
from . import art, hud
from . import world as W
from .controls import VirtualPad
from .entities import (DIRV, Bat, Bomb, Boss, Crawler, Flower, Knight, Pickup, Player, Shot, Slime, face_of, norm,
                       push_out, rect_blocked, slide)

T = W.TILE
ATK_T = 0.26
USABLE = hud.USABLE
SPAWNERS = {"slime": Slime, "crawler": Crawler, "flower": Flower, "bat": Bat, "knight": Knight}
PLAY_RECT = pygame.Rect(0, W.HUD_H, W.ROOM_W, W.ROOM_H)
SECRET_ITEMS = ("heart", "seeds30", "seeds50")
MAX_HEARTS = 16          # in half hearts


class Controls:
    """One frame of player intent, merged from keyboard, pad, mouse and touch."""

    __slots__ = ("ax", "ay", "attack", "item", "cycle", "map", "confirm", "back", "up", "down")

    def __init__(self):
        self.ax = self.ay = 0.0
        self.attack = self.item = self.map = self.confirm = self.back = self.up = self.down = False
        self.cycle = 0


class RoomRT:
    """A room as it is right now: tiles with saved changes applied, actors and animated bits."""

    def __init__(self, g, rd, spawn=True):
        self.rd = rd
        self.tm = W.build_tilemap(rd)
        self.enemies: list = []
        self.shots: list = []
        self.bombs: list = []
        self.pickups: list = []
        self.merchant = None
        self.version = 0
        self.chest_ids: dict = {}
        self.sign_ids: dict = {}
        n = s = 0
        for r in range(self.tm.rows):
            for c in range(self.tm.cols):
                t = self.tm.grid[r][c]
                if t in (W.CHEST, W.CHEST_OPEN):
                    self.chest_ids[(c, r)] = n
                    n += 1
                elif t == W.SIGN:
                    self.sign_ids[(c, r)] = s
                    s += 1
        self.apply_flags(g.flags)
        self.scan()
        rnd = random.Random(hash(rd.id) & 0xFFFF)
        self.tufts = []
        if rd.theme == "forest":
            for _ in range(26):
                c, r = rnd.randint(1, W.COLS - 2), rnd.randint(1, W.ROWS - 2)
                if self.tm.grid[r][c] == W.GROUND:
                    self.tufts.append((c * T + rnd.randint(8, 52), r * T + rnd.randint(30, 60), rnd.uniform(0, 6.3), rnd.randint(0, 1)))
        if spawn:
            self.spawn(g)

    def apply_flags(self, flags):
        rid = self.rd.id
        solved = f"s:{rid}" in flags
        tm = self.tm
        for r in range(tm.rows):
            for c in range(tm.cols):
                t = tm.grid[r][c]
                if t == W.CHEST and f"c:{rid}:{self.chest_ids[(c, r)]}" in flags:
                    tm.grid[r][c] = W.CHEST_OPEN
                elif t in (W.DOOR, W.RING_GATE, W.BOSS_DOOR) and f"d:{rid}:{c}:{r}" in flags:
                    tm.grid[r][c] = W.DOORWAY
                elif t == W.CRACK and f"x:{rid}:{c}:{r}" in flags:
                    tm.grid[r][c] = W.RUBBLE
                elif t == W.CRYSTAL and (solved or f"t:{rid}:{c}:{r}" in flags):
                    tm.grid[r][c] = W.CRYSTAL_ON
                elif t == W.PLATE and (solved or f"t:{rid}:{c}:{r}" in flags):
                    tm.grid[r][c] = W.PLATE_ON
                elif t == W.GATE and solved:
                    tm.grid[r][c] = W.GATE_OPEN

    def scan(self):
        """Collect the animated tiles of this room (water, torches, crystals...)."""
        self.waters, self.torches, self.crystals, self.plates, self.chests, self.gates = [], [], [], [], [], []
        g = self.tm.grid
        for r in range(self.tm.rows):
            for c in range(self.tm.cols):
                t = g[r][c]
                if t == W.WATER:
                    self.waters.append((c, r, (c * 0.37 + r * 0.53) * 6))
                elif t == W.TORCH:
                    self.torches.append((c, r))
                elif t in (W.CRYSTAL, W.CRYSTAL_ON):
                    self.crystals.append((c, r, t == W.CRYSTAL_ON))
                elif t in (W.PLATE, W.PLATE_ON):
                    self.plates.append((c, r, t == W.PLATE_ON))
                elif t == W.CHEST:
                    self.chests.append((c, r))
                elif t in (W.GATE,):
                    self.gates.append((c, r))

    def set_tile(self, c, r, t):
        if self.tm.get(c, r) != t:
            self.tm.grid[r][c] = t
            self.version += 1
            self.scan()

    def spawn(self, g):
        rid = self.rd.id
        for e in self.tm.entities:
            kind = e["type"]
            x, y = (e["c"] + 0.5) * T, (e["r"] + 0.5) * T
            if kind in SPAWNERS:
                self.enemies.append(SPAWNERS[kind](x, y))
            elif kind == "boss" and "boss" not in g.flags:
                self.enemies.append(Boss(x, y))
            elif kind == "merchant":
                self.merchant = pygame.Rect(int(x - 44), int(y - 18), 88, 52)
            elif kind == "seeds" and f"e:{rid}:{e['c']}:{e['r']}" not in g.flags:
                self.pickups.append(Pickup(x, y, "seed5", 1e9, f"e:{rid}:{e['c']}:{e['r']}"))
        # entry gaps of the boss arena are open until the fight starts
        # (the scene closes them when the guardian wakes)


class GroveQuest(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.hard = mode == "Hard"
        self.mode_key = mode or "Adventure"
        self.player = Player()
        self.pad = VirtualPad()
        self.ctl = Controls()
        self.room: RoomRT | None = None
        self.slide_data = None
        self.warp_data = None
        self.dialog = None
        self.itemget = None
        self.shop_sel = 0
        self.menu_sel = 0
        self.confirm_new = False
        self.state = "title"
        self.banner_data = ("", "", 99.0, 1.0)
        self.heart_pulse = 0.0
        self.armor_hint_cd = 0.0
        self.rings: list = []
        self.bake: OrderedDict = OrderedDict()
        self.amb_t = 0.0
        self.door_msg_cd = 0.0
        self.steps_t = 0.0
        self.dead_t = 0.0
        self.win_t = 0.0
        self.restore_fade = 0.0
        self.entry = (W.START_ROOM, 640.0, 320.0)
        self.reset_progress()
        self.dapple = [(random.uniform(0, 1280), random.uniform(0, 640), random.uniform(0, 6.3), random.uniform(0.2, 0.5)) for _ in range(7)]
        self.vig = {}
        self.audio.define("gq_chime", wave="triangle", freq=784, duration=0.45, decay=0.2, sustain=0.3, release=0.2, volume=0.3,
                          arp=((0.08, 1.26), (0.16, 1.5)))
        self.audio.define("gq_dash", wave="noise", freq=1200, freq_end=3600, duration=0.18, attack=0.01, decay=0.08, volume=0.22,
                          lowpass=0.3)
        self.audio.warm("slice", "hit", "hurt", "pop", "coin", "pickup", "open", "land", "shoot", "powerup", "explode", "error",
                        "charge", "whoosh", "step", "gq_chime", "gq_dash")
        art.tileset(False, False)
        art.tileset(True, False)
        self.sv_ok = self.load_save(apply=False)
        self.menu_sel = 0 if self.sv_ok else 1
        self.load_title_room()

    # ------------------------------------------------------------------ progress and saving
    def reset_progress(self):
        self.items: list = []
        self.sel = 0
        self.seeds = self.bombs = self.keys = 0
        self.bosskey = self.has_ring = False
        self.flags: set = set()
        self.visited: set = set()
        self.secrets: set = set()
        self.deaths = 0
        self.kills = 0
        self.sv_time = 0.0
        self.restored = False
        self.restore_fade = 0.0
        self.player.hp = self.player.maxhp = 6

    def _saves(self) -> dict:
        d = self.data
        if not isinstance(d.get("saves"), dict):
            d["saves"] = {}
        return d["saves"]

    def persist(self):
        p = self.player
        x = min(max(self.entry[1], 40.0), W.ROOM_W - 40.0)
        y = min(max(self.entry[2], 40.0), W.ROOM_H - 40.0)
        self._saves()[self.mode_key] = {
            "v": 1, "room": self.entry[0], "x": round(x, 1), "y": round(y, 1), "hp": p.hp, "maxhp": p.maxhp,
            "seeds": self.seeds, "bombs": self.bombs, "keys": self.keys, "bosskey": self.bosskey, "ring": self.has_ring,
            "items": list(self.items), "sel": self.sel, "flags": sorted(self.flags), "visited": sorted(self.visited),
            "secrets": sorted(self.secrets), "deaths": self.deaths, "time": round(self.sv_time, 1), "restored": self.restored,
        }
        self.save()

    def load_save(self, apply=True) -> bool:
        """Read the saved game for this mode. Stored data is never trusted."""
        raw = self._saves().get(self.mode_key)
        try:
            if not isinstance(raw, dict) or raw.get("v") != 1:
                return False
            room = raw["room"]
            if room not in W.ROOMS:
                return False
            hp, maxhp = int(raw["hp"]), int(raw["maxhp"])
            maxhp = max(6, min(MAX_HEARTS, maxhp - maxhp % 2))
            hp = max(1, min(maxhp, hp))
            items = [i for i in raw.get("items", []) if i in USABLE]
            flags = {f for f in raw.get("flags", []) if isinstance(f, str)}
            visited = {v for v in raw.get("visited", []) if v in W.ROOMS}
            secrets = {s for s in raw.get("secrets", []) if isinstance(s, str)}
            vals = dict(seeds=max(0, min(999, int(raw.get("seeds", 0)))), bombs=max(0, min(12, int(raw.get("bombs", 0)))),
                        keys=max(0, min(9, int(raw.get("keys", 0)))), deaths=max(0, int(raw.get("deaths", 0))),
                        sv_time=max(0.0, float(raw.get("time", 0.0))))
            x = min(max(float(raw.get("x", 640)), 40.0), W.ROOM_W - 40.0)
            y = min(max(float(raw.get("y", 320)), 40.0), W.ROOM_H - 40.0)
            if not apply:
                self._peek = (room, x, y, hp, maxhp, len(visited))
                return True
            self.reset_progress()
            p = self.player
            p.hp, p.maxhp = hp, maxhp
            self.items, self.flags, self.visited, self.secrets = items, flags, visited, secrets
            self.seeds, self.bombs, self.keys, self.deaths, self.sv_time = (vals[k] for k in ("seeds", "bombs", "keys", "deaths", "sv_time"))
            self.bosskey, self.has_ring = bool(raw.get("bosskey")), bool(raw.get("ring"))
            self.sel = max(0, min(len(items) - 1, int(raw.get("sel", 0)))) if items else 0
            self.restored = bool(raw.get("restored")) or "boss" in flags
            self.entry = (room, x, y)
            return True
        except (KeyError, TypeError, ValueError):
            return False

    def save_summary(self):
        if not self.sv_ok:
            return None
        room, _x, _y, hp, maxhp, n = self._peek
        return f"{maxhp // 2} hearts  -  {n} rooms explored  -  {W.ROOMS[room].name}"

    def load_title_room(self):
        rid = self._peek[0] if self.sv_ok else W.START_ROOM
        self.room = RoomRT(self, W.ROOMS[rid], spawn=False)
        self.player.x, self.player.y = 640.0, 330.0
        for e in self.room.tm.entities:
            if e["type"] == "start":
                self.player.x, self.player.y = (e["c"] + 0.5) * T, (e["r"] + 0.5) * T
        if self.sv_ok and self._peek[0] != W.START_ROOM:
            self.player.x, self.player.y = self._peek[1], self._peek[2]
        self.restored = bool(self.sv_ok and self._saves().get(self.mode_key, {}).get("restored"))

    def start_game(self, cont: bool):
        if cont and self.load_save(apply=True):
            rid, x, y = self.entry
            self.enter_room(rid, x, y, announce=True)
        else:
            self.reset_progress()
            self.flags.clear()
            start = (640.0, 320.0)
            rd = W.ROOMS[W.START_ROOM]
            tm = W.build_tilemap(rd)
            for e in tm.entities:
                if e["type"] == "start":
                    start = ((e["c"] + 0.5) * T, (e["r"] + 0.5) * T)
            self.enter_room(W.START_ROOM, start[0], start[1], announce=True)
        self.player.inv = 0.8
        self.state = "play"
        self.pad.reset()
        self.audio.play("open", 0.6)

    # ------------------------------------------------------------------ helpers used by actors
    def player_hurtable(self):
        p = self.player
        return self.state == "play" and p.inv <= 0 and p.dash <= 0

    def player_busy(self):
        return self.state != "play"

    def burst(self, x, y, color, n=10):
        self.particles.burst(x, y, color, n, 0.7)

    def floater(self, x, y, text, color=theme.WHITE, size=18):
        self.floaters.add(x, y, text, color, size, 0.9, 40)

    def hit_fx(self, x, y, ux, uy):
        ang = math.degrees(math.atan2(uy, ux)) if (ux or uy) else 270
        self.particles.sparks(x, y, (255, 240, 200), 10, ang, 50, 0.8)
        self.particles.burst(x, y, (255, 255, 255), 6, 0.4, glow=False)
        self.shake.add(0.14)
        self.hitstop(0.035)

    def clink(self, x, y, dx, dy):
        self.particles.sparks(x, y, (210, 220, 255), 9, math.degrees(math.atan2(-dy, -dx)), 40, 0.8)
        self.audio.play("click", 0.6, pitch=1.8, cooldown=0.06)
        self.audio.play("zap", 0.3, pitch=1.2, cooldown=0.08)
        self.shake.add(0.08)

    def banner(self, title, sub=""):
        self.banner_data = (title, sub, 0.0, 2.8)

    def clear_shot(self, x0, y0, x1, y1):
        n = max(2, int(math.hypot(x1 - x0, y1 - y0) / 24))
        tm = self.room.tm
        for i in range(1, n):
            k = i / n
            c, r = int((x0 + (x1 - x0) * k) // T), int((y0 + (y1 - y0) * k) // T)
            if tm.kind_at(c, r) == "solid" and tm.get(c, r) != W.WATER:
                return False
        return True

    def drop(self, x, y, bonus=0.0):
        roll = random.random()
        if self.hard:
            seed, heart, bomb = 0.22, 0.045 + bonus, 0.03
        else:
            seed, heart, bomb = 0.34, 0.10 + bonus, 0.06
        if roll < seed:
            kind = "seed5" if random.random() < 0.12 else "seed"
        elif roll < seed + heart:
            kind = "heart"
        elif roll < seed + heart + bomb and "bombs" in self.items:
            kind = "bomb"
        else:
            return
        self.room.pickups.append(Pickup(x + random.uniform(-6, 6), y + random.uniform(-4, 4), kind))

    def drop_hearts(self, x, y, n):
        for i in range(n):
            self.room.pickups.append(Pickup(x + (i - (n - 1) / 2) * 70, y, "heart", 40.0))

    def enemy_died(self, e):
        self.kills += 1
        col = {"slime": (190, 110, 230), "crawler": (214, 70, 128), "flower": (232, 78, 160), "bat": (130, 90, 170),
               "knight": (190, 200, 230)}.get(e.kind, (255, 255, 255))
        self.particles.burst(e.x, e.y, col, 14, 0.8)
        self.particles.emit(e.x, e.y, 6, (255, 255, 255), speed=(30, 90), life=(0.25, 0.4), size=(8, 12), end_size=0.1, kind="ring")
        self.audio.play("pop", 0.7, pitch=0.8)
        self.shake.add(0.12)
        self.drop(e.x, e.y, 0.25 if e.kind == "knight" else 0.0)
        if e.kind == "knight":
            self.drop(e.x + 24, e.y, 0.2)

    def collect(self, pk):
        p = self.player
        if pk.flag:
            self.flags.add(pk.flag)
        k = pk.kind
        if k == "heart":
            if p.hp < p.maxhp:
                p.hp = min(p.maxhp, p.hp + 2)
                self.heart_pulse = 1.0
                self.floater(pk.x, pk.y - 20, "+1 heart", (255, 120, 140))
            else:
                self.floater(pk.x, pk.y - 20, "+1", (255, 160, 170))
                self.seeds = min(999, self.seeds + 1)
            self.audio.play("powerup", 0.4, pitch=1.4)
        elif k in ("seed", "seed5"):
            n = 1 if k == "seed" else 5
            self.seeds = min(999, self.seeds + n)
            self.floater(pk.x, pk.y - 20, f"+{n}", (170, 240, 130), 16)
            self.audio.play("coin", 0.4, pitch=1.0 + 0.1 * (n > 1), cooldown=0.03)
        elif k == "bomb":
            self.bombs = min(12, self.bombs + 2)
            self.floater(pk.x, pk.y - 20, "+2 bombs", (255, 200, 120), 16)
            self.audio.play("pickup", 0.5)
        self.particles.sparks(pk.x, pk.y, (255, 240, 170), 6, 270, 80, 0.5)

    # -- bombs, shots, triggers
    def shot_hit_tile(self, shot, c, r):
        self.particles.sparks(shot.x, shot.y, (255, 220, 120) if not shot.hostile else (130, 230, 110), 6, 0, 360, 0.5)
        if not shot.hostile and self.room.tm.get(c, r) == W.CRYSTAL:
            self.activate(c, r)

    def activate(self, c, r):
        room = self.room
        t = room.tm.get(c, r)
        if t == W.CRYSTAL:
            room.set_tile(c, r, W.CRYSTAL_ON)
        elif t == W.PLATE:
            room.set_tile(c, r, W.PLATE_ON)
        else:
            return
        self.flags.add(f"t:{room.rd.id}:{c}:{r}")
        x, y = (c + 0.5) * T, (r + 0.5) * T
        self.particles.burst(x, y, (255, 220, 110), 16, 0.8)
        self.audio.play("gq_chime", 0.8)
        self.shake.add(0.1)
        left = sum(1 for rr in range(room.tm.rows) for cc in range(room.tm.cols) if room.tm.grid[rr][cc] in (W.CRYSTAL, W.PLATE))
        if left == 0 and room.gates:
            self.flags.add(f"s:{room.rd.id}")
            for gc, gr in list(room.gates):
                room.set_tile(gc, gr, W.GATE_OPEN)
                self.particles.burst((gc + 0.5) * T, (gr + 0.5) * T, (200, 140, 220), 18, 0.9)
            self.audio.play("open", 0.8)
            self.audio.play("powerup", 0.4, pitch=1.2)
            self.banner("The way opens", "")
            self.shake.add(0.3)
            self.persist()
        elif left == 0:
            self.flags.add(f"s:{room.rd.id}")
        else:
            self.floater(x, y - 30, f"{left} left", (255, 230, 150), 16)

    def explode(self, x, y):
        room = self.room
        R = 104
        self.audio.play("explode", 0.9)
        self.shake.add(0.45)
        self.particles.burst(x, y, (255, 180, 80), 26, 1.2, colors=[(255, 200, 90), (255, 120, 60), (90, 80, 90)])
        self.particles.emit(x, y, 10, (255, 255, 255), speed=(0, 0), life=(0.3, 0.45), size=(R * 0.7, R * 0.9), end_size=0.2, kind="ring")
        self.rings.append([x, y, 0.0])
        for rr in range(room.tm.rows):
            for cc in range(room.tm.cols):
                t = room.tm.grid[rr][cc]
                if t in (W.BUSH, W.TALL, W.CRACK, W.CRYSTAL):
                    cx, cy = (cc + 0.5) * T, (rr + 0.5) * T
                    if math.hypot(cx - x, cy - y) < R + 26:
                        if t == W.CRACK:
                            self.flags.add(f"x:{room.rd.id}:{cc}:{rr}")
                            room.set_tile(cc, rr, W.RUBBLE)
                            self.particles.burst(cx, cy, (160, 150, 170), 24, 1.0)
                            self.floater(cx, cy - 30, "Secret!", (255, 230, 150), 18)
                            self.audio.play("gq_chime", 0.6, pitch=1.2)
                            self.persist()
                        elif t == W.CRYSTAL:
                            self.activate(cc, rr)
                        else:
                            self.cut(cc, rr)
        for e in list(room.enemies):
            if not e.dead and math.hypot(e.x - x, e.y - y) < R + max(e.w, e.h) / 2:
                e.hurt(self, 4, e.x - x, e.y - y, "bomb")
        for s in room.shots:
            if s.hostile and math.hypot(s.x - x, s.y - y) < R:
                s.dead = True

    def cut(self, c, r):
        room = self.room
        t = room.tm.get(c, r)
        if t not in (W.BUSH, W.TALL):
            return
        room.set_tile(c, r, W.GROUND)
        self.unlock("brush_cutter")
        x, y = (c + 0.5) * T, (r + 0.5) * T
        col = [(96, 190, 96), (150, 220, 110), (60, 130, 70)] if self.restored else [(110, 90, 160), (150, 120, 200), (70, 56, 110)]
        self.particles.emit(x, y, 12, col[0], speed=(60, 200), life=(0.3, 0.6), size=(3, 6), end_size=0.2, kind="square",
                            colors=col, spin=(-300, 300), gravity=300)
        self.audio.play("slice", 0.5, pitch=random.uniform(1.0, 1.3), cooldown=0.04)
        self.drop(x, y)

    # -- hurting the warden
    def hurt_player(self, halves, sx, sy):
        p = self.player
        if not self.player_hurtable():
            return
        halves = halves * 2 if self.hard else halves
        p.hp -= halves
        p.inv = 1.15
        ux, uy = norm(p.x - sx, p.y - sy)
        if ux == 0 and uy == 0:
            ux, uy = 0.0, 1.0
        p.kx, p.ky = ux * 330, uy * 330
        p.atk = 0.0
        self.shake.add(0.4)
        self.hitstop(0.07)
        self.flash.trigger((255, 60, 70), 0.28)
        self.audio.play("hurt", 0.8)
        self.particles.burst(p.x, p.y - 10, (255, 90, 110), 14, 0.8)
        self.heart_pulse = 0.6
        if p.hp <= 0:
            p.hp = 0
            self.die()

    def die(self):
        self.state = "dead"
        self.dead_t = 0.0
        self.deaths += 1
        self.shake.add(0.7)
        self.hitstop(0.12)
        self.audio.play("lose", 0.8)
        self.particles.burst(self.player.x, self.player.y - 10, (255, 255, 255), 18, 1.0)
        self.persist()

    def respawn(self):
        rid, x, y = self.entry
        p = self.player
        p.maxhp = max(6, p.maxhp)
        p.hp = p.maxhp if not self.hard else max(6, p.maxhp // 2 + (p.maxhp // 2) % 2)
        p.kx = p.ky = 0.0
        p.inv = 2.0
        p.atk = 0.0
        p.dash = 0.0
        self.enter_room(rid, x, y, announce=False)
        self.state = "play"
        self.banner("Back on your feet", f"Falls: {self.deaths}")
        self.music = "calm"

    # ------------------------------------------------------------------ rooms
    def enter_room(self, rid, x, y, room=None, announce=True):
        self.room = room or RoomRT(self, W.ROOMS[rid])
        p = self.player
        p.x, p.y = x, y
        self.entry = (rid, x, y)
        first = rid not in self.visited
        self.visited.add(rid)
        self.particles.clear()
        self.floaters.items.clear()
        self.rings.clear()
        rd = self.room.rd
        if rd.region == "dun":
            self.unlock("under_the_gate")
        if announce:
            self.banner(rd.name, W.REGION_NAMES[rd.region] if first else "")
        self.persist()

    def begin_slide(self, side):
        nid = W.neighbour(self.room.rd.id, side)
        if nid is None:
            return False
        dx, dy = W.DIRS[side]
        p = self.player
        nx = p.x - dx * W.ROOM_W + dx * 40
        ny = p.y - dy * W.ROOM_H + dy * 40
        nx = min(max(nx, 36.0), W.ROOM_W - 36.0)
        ny = min(max(ny, 36.0), W.ROOM_H - 36.0)
        self.slide_data = dict(dx=dx, dy=dy, t=0.0, dur=0.55, nid=nid, room=RoomRT(self, W.ROOMS[nid]),
                               start=(p.x, p.y), end_new=(nx, ny))
        self.state = "slide"
        p.face = {(1, 0): 2, (-1, 0): 1, (0, 1): 0, (0, -1): 3}[(dx, dy)]
        p.moving = True
        self.audio.play("whoosh", 0.25, pitch=1.2)
        return True

    def begin_warp(self, dest):
        rid, c, r = dest
        self.warp_data = dict(t=0.0, rid=rid, pos=((c + 0.5) * T, (r + 0.5) * T), swapped=False)
        self.state = "warp"
        self.audio.play("open", 0.5, pitch=0.8)

    # ------------------------------------------------------------------ items
    def usable(self):
        return [i for i in USABLE if i in self.items]

    def selected_item(self):
        u = self.usable()
        return u[self.sel % len(u)] if u else None

    def cycle_item(self, d):
        u = self.usable()
        if len(u) > 1:
            self.sel = (self.sel + d) % len(u)
            self.audio.play("tick", 0.5, pitch=1.2)

    def apply_item(self, it, rid=None, idx=None):
        p = self.player
        if it in USABLE:
            if it not in self.items:
                self.items.append(it)
            if it == "bombs":
                self.bombs = min(12, self.bombs + 6)
            u = self.usable()
            self.sel = u.index(it)
        elif it == "keyring":
            self.has_ring = True
        elif it == "key":
            self.keys += 1
        elif it == "bosskey":
            self.bosskey = True
        elif it == "heart":
            p.maxhp = min(MAX_HEARTS, p.maxhp + 2)
            p.hp = p.maxhp
            self.heart_pulse = 1.5
        elif it == "seeds30":
            self.seeds = min(999, self.seeds + 30)
        elif it == "seeds50":
            self.seeds = min(999, self.seeds + 50)
        if it in SECRET_ITEMS and rid is not None:
            self.secrets.add(f"{rid}:{idx}")
            if len(self.secrets) >= 6:
                self.unlock("sharp_eyes")

    def open_chest(self, c, r):
        room = self.room
        idx = room.chest_ids.get((c, r), 0)
        rd = room.rd
        it = rd.chests[idx] if idx < len(rd.chests) else "seeds30"
        self.flags.add(f"c:{rd.id}:{idx}")
        room.set_tile(c, r, W.CHEST_OPEN)
        self.apply_item(it, rd.id, idx)
        self.itemget = dict(item=it, t=0.0)
        self.state = "getitem"
        self.player.pose = 1.0
        self.player.face = 0
        x, y = (c + 0.5) * T, (r + 0.5) * T
        self.particles.burst(x, y, (255, 226, 120), 16, 1.0)
        self.audio.play("open", 0.8)
        self.audio.play("win" if it in ("sling", "bombs", "cloak", "keyring") else "powerup", 0.6)
        self.persist()

    def use_item(self, ctl):
        p = self.player
        it = self.selected_item()
        if it is None or p.item_cd > 0:
            return
        fx, fy = DIRV[p.face]
        if it == "sling":
            p.item_cd = 0.34
            self.room.shots.append(Shot(p.x + fx * 20, p.y - 6 + fy * 20, fx * 560, fy * 560, False, 1, "sling", 0.95, 6))
            self.audio.play("shoot", 0.5, pitch=1.4)
            p.atk = 0.0
            p.pose = 0.0
        elif it == "bombs":
            if self.bombs <= 0:
                self.audio.play("error", 0.4)
                self.floater(p.x, p.y - 50, "No bombs", (255, 180, 120), 16)
                p.item_cd = 0.3
                return
            bx, by = p.x + fx * 30, p.y + fy * 30
            if rect_blocked(self.room.tm, (bx - 10, by - 10, 20, 20)):
                bx, by = p.x, p.y
            self.bombs -= 1
            self.room.bombs.append(Bomb(bx, by))
            p.item_cd = 0.5
            self.audio.play("pop", 0.6, pitch=0.7)
        elif it == "cloak":
            self.try_dash(ctl)

    def try_dash(self, ctl):
        p = self.player
        tm = self.room.tm
        ax, ay = ctl.ax, ctl.ay
        if ax * ax + ay * ay < 0.1:
            ax, ay = DIRV[p.face]
        ux, uy = norm(ax, ay)
        best = max_ok = 0
        s = 4
        while s <= 210:
            x, y = p.x + ux * s, p.y + uy * s
            if not (6 < x < W.ROOM_W - 6 and 6 < y < W.ROOM_H - 6):
                break
            rect = (x - p.w / 2, y - p.h / 2, p.w, p.h)
            if rect_blocked(tm, rect, fly=True):
                break
            max_ok = s
            if not rect_blocked(tm, rect, fly=False):
                best = s
            s += 4
        if best < 40:
            self.audio.play("error", 0.4)
            p.item_cd = 0.25
            return
        p.dash = 0.22
        p.dash_from = (p.x, p.y)
        p.dash_to = (p.x + ux * best, p.y + uy * best)
        p.inv = max(p.inv, 0.35)
        p.item_cd = 0.7
        p.atk = 0.0
        self.audio.play("gq_dash", 0.7)
        _ = max_ok

    # ------------------------------------------------------------------ input
    def read_controls(self):
        inp = self.input
        self.pad.update(inp)
        c = self.ctl
        ax, ay = inp.axis()
        px, py = self.pad.axis
        if px * px + py * py > 0.04:
            ax, ay = px, py
            ln = math.hypot(ax, ay)
            if ln > 1:
                ax, ay = ax / ln, ay / ln
        c.ax, c.ay = ax, ay
        c.attack = inp.pressed("action") or self.pad.attack
        c.item = inp.pressed("action2") or self.pad.item
        c.cycle = (inp.key_pressed(pygame.K_e) - inp.key_pressed(pygame.K_q)) + self.pad.cycle \
            + (PAD_RB in inp.pressed_pad) - (PAD_LB in inp.pressed_pad)
        c.map = inp.key_pressed(pygame.K_TAB) or inp.key_pressed(pygame.K_m) or self.pad.map
        c.confirm = inp.pressed("confirm") or inp.pressed("action") or inp.clicked(1)
        c.back = inp.pressed("back")
        c.up = inp.nav("up")
        c.down = inp.nav("down")
        return c

    def handle(self, event):
        self.pad.handle(event)

    def on_pause_request(self) -> bool:
        if self.state in ("map", "shop", "dialog"):
            if self.state == "dialog":
                self.close_dialog()
            else:
                self.state = "play"
            self.input.consume()
            return True
        return False

    # ------------------------------------------------------------------ dialogs
    def open_dialog(self, pages, title=None, then=None):
        self.dialog = dict(pages=list(pages), i=0, t=0.0, title=title, then=then)
        self.state = "dialog"
        self.pad.reset()

    def close_dialog(self):
        d, self.dialog = self.dialog, None
        self.state = "play"
        if d and d.get("then"):
            d["then"]()

    def talk_merchant(self):
        if "met_moss" in self.flags:
            self.open_shop()
        else:
            self.flags.add("met_moss")
            self.open_dialog(["Psst, warden! Peddler Moss, at your service. I trade in seeds.",
                              "Bomb seeds, healing sap, even hearts if you are rich. Mind the thorns on the way home."],
                             "Peddler Moss", then=self.open_shop)

    def open_shop(self):
        self.state = "shop"
        self.shop_sel = 0
        self.pad.reset()
        self.audio.play("open", 0.4)

    def shop_available(self, key):
        p = self.player
        price = {row[0]: row[3] for row in hud.SHOP_ROWS}[key]
        if key == "bombs5":
            if "bombs" not in self.items:
                return False, "You need the bomb pouch first."
            if self.bombs >= 12:
                return False, "Your pouch is full."
        elif key == "refill":
            if p.hp >= p.maxhp:
                return False, "You feel fine already."
        elif key == "heartc":
            if "shop_heart" in self.flags:
                return False, "Sold out. Thank you!"
            if p.maxhp >= MAX_HEARTS:
                return False, "You could not hold another."
        if self.seeds < price:
            return False, "Not enough seeds."
        return True, ""

    def buy(self, key):
        ok, _why = self.shop_available(key)
        if not ok:
            self.audio.play("error", 0.5)
            return
        p = self.player
        if key == "bombs5":
            self.seeds -= 15
            self.bombs = min(12, self.bombs + 5)
        elif key == "refill":
            self.seeds -= 12
            p.hp = p.maxhp
            self.heart_pulse = 1.0
        else:
            self.seeds -= 90
            p.maxhp += 2
            p.hp = p.maxhp
            self.heart_pulse = 1.5
            self.flags.add("shop_heart")
        self.audio.play("coin", 0.8)
        self.audio.play("powerup", 0.4, pitch=1.3)
        self.persist()

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        if self.frozen:
            return
        dt = min(dt, 0.05)
        self.armor_hint_cd = max(0.0, self.armor_hint_cd - dt)
        self.door_msg_cd = max(0.0, self.door_msg_cd - dt)
        self.heart_pulse = max(0.0, self.heart_pulse - dt)
        title, sub, t, dur = self.banner_data
        self.banner_data = (title, sub, t + dt, dur)
        ctl = self.read_controls()
        if self.over:
            return
        st = self.state
        if st == "title":
            self.update_title(ctl)
        elif st == "play":
            self.sv_time += dt
            self.update_play(dt, ctl)
        elif st == "slide":
            self.sv_time += dt
            self.update_slide(dt)
        elif st == "warp":
            self.update_warp(dt)
        elif st == "dialog":
            self.update_dialog(dt, ctl)
        elif st == "getitem":
            self.update_getitem(dt)
        elif st == "shop":
            self.update_shop(ctl)
        elif st == "map":
            if ctl.map or ctl.back or ctl.confirm:
                self.state = "play"
                self.audio.play("back", 0.4)
        elif st == "dead":
            self.dead_t += dt
            if self.dead_t > 1.9:
                self.respawn()
        elif st == "win":
            self.update_win(dt)
        self.update_ambient(dt)

    # -- title
    def update_title(self, ctl):
        inp = self.input
        if ctl.up or ctl.down:
            self.menu_sel = 1 - self.menu_sel if self.sv_ok else 1
            self.confirm_new = False
            self.audio.play("hover", 0.4)
        clicked = None
        if inp.clicked(1):
            for i, r in enumerate(hud.TITLE_BTNS):
                if r.collidepoint(inp.mouse_pos):
                    clicked = i
        elif inp.mouse_moved and inp.last_device == "mouse":
            for i, r in enumerate(hud.TITLE_BTNS):
                if r.collidepoint(inp.mouse_pos) and (i == 1 or self.sv_ok) and i != self.menu_sel:
                    self.menu_sel = i
                    self.confirm_new = False
        go = clicked if clicked is not None else (self.menu_sel if (inp.pressed("confirm") or inp.pressed("action")) else None)
        if go is None:
            return
        if go == 0 and not self.sv_ok:
            self.audio.play("error", 0.4)
            return
        self.menu_sel = go
        if go == 0:
            self.start_game(True)
        elif self.sv_ok and not self.confirm_new:
            self.confirm_new = True
            self.audio.play("toggle", 0.5)
        else:
            self._saves().pop(self.mode_key, None)
            self.sv_ok = False
            self.start_game(False)

    # -- dialogs, item get, shop
    def update_dialog(self, dt, ctl):
        d = self.dialog
        d["t"] += dt
        if d["t"] > 0.12 and (ctl.confirm or ctl.attack or ctl.back):
            d["i"] += 1
            self.audio.play("tick", 0.6)
            if d["i"] >= len(d["pages"]):
                self.close_dialog()

    def update_getitem(self, dt):
        d = self.itemget
        d["t"] += dt
        self.player.pose = 1.0
        if int(d["t"] * 12) != int((d["t"] - dt) * 12):
            self.particles.emit(self.player.x + random.uniform(-30, 30), self.player.y - 90, 1, (255, 230, 130), speed=(20, 60),
                                life=(0.4, 0.8), size=(2, 4), glow=True)
        if d["t"] > 1.7:
            self.player.pose = 0.0
            it = d["item"]
            self.itemget = None
            self.state = "play"
            self.open_dialog([f"{W.ITEM_NAMES[it]}. {W.ITEM_HELP[it]}"], "You found")

    def update_shop(self, ctl):
        inp = self.input
        if ctl.up:
            self.shop_sel = (self.shop_sel - 1) % 3
            self.audio.play("tick", 0.5)
        if ctl.down:
            self.shop_sel = (self.shop_sel + 1) % 3
            self.audio.play("tick", 0.5)
        if ctl.back or inp.pressed("pause"):
            self.state = "play"
            return
        if inp.clicked(1):
            hit = False
            for i in range(3):
                if hud.shop_row_rect(i).collidepoint(inp.mouse_pos):
                    self.shop_sel = i
                    self.buy(hud.SHOP_ROWS[i][0])
                    hit = True
            if not hit and not hud.SHOP_RECT.collidepoint(inp.mouse_pos):
                self.state = "play"
            return
        if inp.pressed("confirm") or inp.pressed("action"):
            self.buy(hud.SHOP_ROWS[self.shop_sel][0])

    # -- transitions
    def update_slide(self, dt):
        s = self.slide_data
        s["t"] += dt
        p = self.player
        k = min(1.0, s["t"] / s["dur"])
        e = in_out_cubic(k)
        p.x = s["start"][0] + s["dx"] * 40 * e
        p.y = s["start"][1] + s["dy"] * 40 * e
        p.anim += dt * 8
        if k >= 1:
            self.slide_data = None
            nx, ny = s["end_new"]
            self.state = "play"
            self.enter_room(s["nid"], nx, ny, room=s["room"])
            p.inv = max(p.inv, 0.3)

    def update_warp(self, dt):
        w = self.warp_data
        w["t"] += dt
        if w["t"] >= 0.4 and not w["swapped"]:
            w["swapped"] = True
            x, y = w["pos"]
            self.enter_room(w["rid"], x, y)
        if w["t"] >= 0.85:
            self.warp_data = None
            self.state = "play"
            self.player.inv = max(self.player.inv, 0.4)

    def update_win(self, dt):
        self.win_t += dt
        self.restore_fade = max(0.0, 1.0 - self.win_t / 4.5)
        if int(self.win_t * 9) != int((self.win_t - dt) * 9):
            self.particles.emit(random.uniform(0, W.ROOM_W), random.uniform(60, W.ROOM_H - 40), 3, (255, 240, 150), speed=(10, 40),
                                angle=(240, 300), life=(1.0, 2.0), size=(2, 4), glow=True,
                                colors=[(255, 240, 150), (170, 255, 150), (255, 190, 230)])
            self.particles.emit(random.uniform(0, W.ROOM_W), 0, 2, (120, 220, 110), speed=(30, 80), angle=(60, 120), life=(1.5, 2.5),
                                size=(3, 6), kind="square", spin=(-200, 200), gravity=60, colors=[(120, 220, 110), (170, 240, 130)])
        self.player.pose = 0.0
        if self.win_t > 7.0 and not self.over:
            self.finish()

    def update_ambient(self, dt):
        if self.reduced_motion or self.state in ("title", "slide"):
            return
        self.amb_t -= dt
        if self.amb_t <= 0:
            self.amb_t = 0.22
            col = (255, 240, 150) if self.restored else (214, 110, 230)
            self.particles.emit(random.uniform(0, W.ROOM_W), random.uniform(W.ROOM_H * 0.4, W.ROOM_H), 1, col, speed=(6, 18),
                                angle=(250, 290), life=(2.0, 3.5), size=(1.4, 2.4), drag=0.2, glow=True)
        for ring in self.rings:
            ring[2] += dt
        self.rings = [r for r in self.rings if r[2] < 0.4]

    # -- main play update
    def update_play(self, dt, ctl):
        p = self.player
        room = self.room
        p.inv = max(0.0, p.inv - dt)
        p.atk_cd = max(0.0, p.atk_cd - dt)
        p.item_cd = max(0.0, p.item_cd - dt)
        if ctl.cycle:
            self.cycle_item(1 if ctl.cycle > 0 else -1)
        if ctl.map:
            self.state = "map"
            self.pad.reset()
            self.audio.play("open", 0.4)
            return
        if p.dash > 0:
            self.update_dash(dt)
        else:
            self.move_player(dt, ctl)
        # a press during the swing cooldown is kept briefly instead of dropped, so attacks chain cleanly
        self.atk_buf = 0.15 if ctl.attack else max(0.0, getattr(self, "atk_buf", 0.0) - dt)
        if self.atk_buf > 0 and p.atk_cd <= 0 and p.dash <= 0:
            self.atk_buf = 0.0
            self.do_action()
            if self.state != "play":
                return
        if ctl.item:
            self.use_item(ctl)
        self.update_attack(dt)
        # world
        for e in room.enemies:
            e.update(self, dt)
            if (e.touch and not e.dead and e.spawn_grace <= 0 and e.stun <= 0 and e.rect.colliderect(p.hurtbox)
                    and self.player_hurtable()):
                self.hurt_player(e.dmg, e.x, e.y)
        room.enemies = [e for e in room.enemies if not e.dead]
        for lst in (room.shots, room.bombs, room.pickups):
            for o in lst:
                o.update(self, dt)
        room.shots = [s for s in room.shots if not s.dead]
        room.bombs = [b for b in room.bombs if not b.dead]
        room.pickups = [o for o in room.pickups if not o.dead]
        if self.state != "play":
            return
        self.update_tiles_under(dt)
        self.update_boss_trigger()
        self.check_exit()

    def move_player(self, dt, ctl):
        p = self.player
        room = self.room
        ax, ay = ctl.ax, ctl.ay
        moving = ax * ax + ay * ay > 0.04
        speed = 214.0 * (0.4 if p.atk > 0 else 1.0)
        if moving and p.atk <= 0:
            if abs(ax) > abs(ay) + 0.15:
                p.face = 2 if ax > 0 else 1
            elif abs(ay) > abs(ax) + 0.15:
                p.face = 0 if ay > 0 else 3
            else:
                cur = DIRV[p.face]
                if not (cur[0] * ax > 0.1 or cur[1] * ay > 0.1):
                    p.face = face_of(ax, ay)
        k = math.exp(-11 * dt)
        p.kx *= k
        p.ky *= k
        if abs(p.kx) + abs(p.ky) < 6:
            p.kx = p.ky = 0.0
        vx, vy = (ax * speed if moving else 0.0) + p.kx, (ay * speed if moving else 0.0) + p.ky
        slide(room.tm, p, vx * dt, vy * dt, clamp=False)
        if room.merchant:
            push_out(p, room.merchant)
        for e in room.enemies:
            if e.kind == "boss" and e.state != "sleep":
                push_out(p, e.rect)
        p.moving = moving
        if moving:
            p.anim += dt * (7.5 if p.atk <= 0 else 4)
            self.steps_t -= dt
            if self.steps_t <= 0:
                self.steps_t = 0.3
                self.audio.play("step", 0.07, pitch=random.uniform(0.9, 1.2))
            self.try_door(ax, ay)

    def update_dash(self, dt):
        p = self.player
        p.dash = max(0.0, p.dash - dt)
        k = 1 - p.dash / 0.22
        e = 1 - (1 - k) ** 2
        ox, oy = p.x, p.y
        p.x = p.dash_from[0] + (p.dash_to[0] - p.dash_from[0]) * e
        p.y = p.dash_from[1] + (p.dash_to[1] - p.dash_from[1]) * e
        p.moving = True
        p.anim += dt * 14
        self.particles.emit((ox + p.x) / 2, (oy + p.y) / 2 - 8, 2, (180, 230, 255), speed=(10, 40), life=(0.2, 0.35), size=(5, 9),
                            end_size=0.1, glow=True)
        if p.dash <= 0:
            p.kx = p.ky = 0.0

    def try_door(self, ax, ay):
        p = self.player
        room = self.room
        fx, fy = DIRV[p.face]
        x, y = p.x + fx * (p.w / 2 + 8), p.y + fy * (p.h / 2 + 8)
        c, r = int(x // T), int(y // T)
        t = room.tm.get(c, r)
        if t not in (W.DOOR, W.RING_GATE, W.BOSS_DOOR) or (fx * ax + fy * ay) < 0.4:
            return
        ok = (t == W.DOOR and self.keys > 0) or (t == W.RING_GATE and self.has_ring) or (t == W.BOSS_DOOR and self.bosskey)
        if not ok:
            if self.door_msg_cd <= 0:
                self.door_msg_cd = 2.0
                msg = {W.DOOR: "Locked, needs a small key", W.RING_GATE: "Sealed, a key ring may open it",
                       W.BOSS_DOOR: "Sealed, needs the Heartwood Key"}[t]
                self.floater(p.x, p.y - 56, msg, (255, 214, 140), 16)
                self.audio.play("error", 0.4)
            return
        # open every tile of this door (they share one lock)
        stack, seen = [(c, r)], set()
        while stack:
            cc, rr = stack.pop()
            if (cc, rr) in seen or room.tm.get(cc, rr) != t:
                continue
            seen.add((cc, rr))
            stack += [(cc + 1, rr), (cc - 1, rr), (cc, rr + 1), (cc, rr - 1)]
        for cc, rr in seen:
            self.flags.add(f"d:{room.rd.id}:{cc}:{rr}")
            room.set_tile(cc, rr, W.DOORWAY)
            self.particles.burst((cc + 0.5) * T, (rr + 0.5) * T, (255, 226, 130), 14, 0.9)
        if t == W.DOOR:
            self.keys -= 1
        self.audio.play("open", 0.9)
        self.audio.play("powerup", 0.4, pitch=1.2)
        self.shake.add(0.25)
        self.floater(p.x, p.y - 56, "Unlocked", (255, 240, 170), 18)
        self.persist()

    # -- actions
    def do_action(self):
        p = self.player
        room = self.room
        fx, fy = DIRV[p.face]
        for dist in (28, 48):
            x, y = p.x + fx * dist, p.y + fy * dist
            c, r = int(x // T), int(y // T)
            t = room.tm.get(c, r)
            if t == W.CHEST:
                self.open_chest(c, r)
                return
            if t == W.SIGN:
                idx = room.sign_ids.get((c, r), 0)
                pages = room.rd.signs[idx] if idx < len(room.rd.signs) else ["Nothing is written here."]
                self.open_dialog(pages, "Sign")
                self.audio.play("click", 0.5)
                return
        if room.merchant and room.merchant.inflate(60, 50).collidepoint(p.x + fx * 20, p.y + fy * 20):
            self.talk_merchant()
            return
        p.atk = ATK_T
        p.atk_cd = ATK_T + 0.06
        p.swing_hit = set()
        self.audio.play("slice", 0.45, pitch=random.uniform(0.9, 1.1))

    def update_attack(self, dt):
        p = self.player
        if p.atk <= 0:
            return
        p.atk = max(0.0, p.atk - dt)
        el = ATK_T - p.atk
        if not 0.03 <= el <= 0.18:
            return
        room = self.room
        x, y, face = p.x, p.y, p.face
        if face == 0:
            hr = pygame.Rect(int(x - 34), int(y), 68, 66)
        elif face == 3:
            hr = pygame.Rect(int(x - 34), int(y - 66), 68, 64)
        elif face == 1:
            hr = pygame.Rect(int(x - 66), int(y - 30), 64, 60)
        else:
            hr = pygame.Rect(int(x + 2), int(y - 30), 64, 60)
        for e in room.enemies:
            if e.dead or id(e) in p.swing_hit or not e.rect.colliderect(hr):
                continue
            p.swing_hit.add(id(e))
            e.hurt(self, 1, e.x - x, e.y - y, "sword")
        for s in room.shots:
            if s.hostile and hr.collidepoint(s.x, s.y):
                s.dead = True
                self.particles.sparks(s.x, s.y, (255, 255, 200), 8, 0, 360, 0.6)
                self.audio.play("zap", 0.4, cooldown=0.05)
        tm = room.tm
        for r in range(max(0, hr.top // T), min(tm.rows, hr.bottom // T + 1)):
            for c in range(max(0, hr.left // T), min(tm.cols, hr.right // T + 1)):
                t = tm.grid[r][c]
                if t in (W.BUSH, W.TALL):
                    if math.hypot((c + 0.5) * T - x, (r + 0.5) * T - y) < 98:
                        self.cut(c, r)
                elif t == W.CRYSTAL:
                    self.activate(c, r)

    def update_tiles_under(self, dt):
        p = self.player
        room = self.room
        c, r = int(p.x // T), int(p.y // T)
        t = room.tm.get(c, r)
        if t == W.PLATE:
            self.activate(c, r)
        elif t == W.SPIKES and self.player_hurtable():
            self.hurt_player(1, p.x - p.kx, p.y - p.ky - 8)
        elif t in (W.STAIRS_DOWN, W.STAIRS_UP) and p.dash <= 0:
            ch = ">" if t == W.STAIRS_DOWN else "<"
            dest = room.rd.warps.get(ch)
            if dest:
                self.begin_warp(dest)

    def update_boss_trigger(self):
        boss = self.boss_in_room()
        if boss is not None and boss.state == "sleep" and self.player.y > 250:
            boss.wake(self)
            for c in (9, 10):
                self.room.set_tile(c, 0, W.GATE)
                self.particles.burst((c + 0.5) * T, 32, (200, 140, 220), 16, 0.8)
            self.audio.play("open", 0.6, pitch=0.6)
            self.music = "action"

    def boss_in_room(self):
        for e in self.room.enemies:
            if e.kind == "boss":
                return e
        return None

    def boss_active(self):
        b = self.boss_in_room() if self.room else None
        return b if b is not None and b.state not in ("sleep",) else None

    def check_exit(self):
        p = self.player
        side = None
        if p.x < 0:
            side = "W"
        elif p.x > W.ROOM_W:
            side = "E"
        elif p.y < 0:
            side = "N"
        elif p.y > W.ROOM_H:
            side = "S"
        if side and not self.begin_slide(side):
            p.x = min(max(p.x, 20.0), W.ROOM_W - 20.0)
            p.y = min(max(p.y, 20.0), W.ROOM_H - 20.0)

    # -- boss events
    def boss_dying(self):
        self.hitstop(0.25)
        self.flash.trigger((255, 255, 255), 0.4)
        self.shake.add(0.8)
        self.audio.play("boom", 1.0, pitch=0.5)

    def boss_defeated(self, boss):
        self.unlock("grove_healed")
        if self.deaths == 0:
            self.unlock("unbroken")
        self.flags.add("boss")
        self.restored = True
        self.restore_fade = 1.0
        self.win_t = 0.0
        self.state = "win"
        self.music = "calm"
        for c in (9, 10):
            self.room.set_tile(c, 0, W.GATE_OPEN)
        self.drop_hearts(boss.x, boss.y + 90, 2)
        self.banner("The grove lives", "Colour returns to the forest")
        self.audio.play("win", 1.0)
        self.audio.play("gq_chime", 0.8, pitch=0.8)
        self.flash.trigger((255, 255, 220), 0.35)
        self.persist()

    def finish(self):
        t = int(self.sv_time)
        hearts = self.player.maxhp // 2
        secrets = len(self.secrets)
        score = max(100, 10000 - t * 2 - self.deaths * 400 + hearts * 200 + secrets * 500)
        self.score = score
        self.persist()
        self.game_over(score, won=True, title="The grove lives", subtitle="Blightroot is no more. Green returns to every root.",
                       stats=[("Time", f"{t // 60}:{t % 60:02d}"), ("Hearts", hearts), ("Secrets", f"{secrets}/6"),
                              ("Falls", self.deaths)], delay=0.3)

    def objective(self):
        its, fl = self.items, self.flags
        if "boss" in fl:
            return "The grove is healed. Wander freely."
        if "sling" not in its:
            return "Find the chest south of Warden's Rest"
        if "bombs" not in its:
            return "West: strike the crystal across the water"
        if "cloak" not in its:
            return "Bomb the cracked wall in Mossy Ruins"
        if not self.has_ring:
            return "Dash across the Lily Pond for the key ring"
        if self.room.rd.region == "over":
            return "Open the Thorn Gate at the north"
        if "d:dg_7:9:9" in fl:
            return "Face Blightroot in the Heart Arena"
        if self.bosskey:
            return "Open the great door in the Antechamber"
        if "d:dg_4:9:0" not in fl:
            return "Find a small key in Thorn Hall" if "c:dg_2:0" not in fl else "Unlock the north door of Spore Gallery"
        return "Seek the Heartwood Key west of Spore Gallery"

    # ------------------------------------------------------------------ drawing
    def room_image(self, room, restored):
        key = (room.rd.id, restored)
        entry = self.bake.get(key)
        if entry is None or entry[0] != room.version:
            surf = art.bake_room(room.tm, room.rd.theme == "dungeon", restored, hash(room.rd.id) & 0xFFFF)
            entry = (room.version, surf)
            self.bake[key] = entry
            if len(self.bake) > 10:
                self.bake.popitem(last=False)
        else:
            self.bake.move_to_end(key)
        return entry[1]

    def vignette(self, dungeon):
        s = self.vig.get(dungeon)
        if s is None:
            s = draw.vignette((W.ROOM_W, W.ROOM_H), 230 if dungeon else 150).copy()
            if dungeon:
                s.fill((4, 0, 16, 46), special_flags=pygame.BLEND_RGBA_ADD)
            self.vig[dungeon] = s
        return s

    def draw_world(self, surf, room, ox, oy, actors=True, current=True):
        t = self.time
        dungeon = room.rd.theme == "dungeon"
        img = self.room_image(room, self.restored)
        surf.blit(img, (ox, oy))
        if current and self.restore_fade > 0:
            old = self.room_image(room, False)
            old.set_alpha(int(255 * self.restore_fade))
            surf.blit(old, (ox, oy))
            old.set_alpha(255)
        ts = art.tileset(dungeon, self.restored)
        # animated water, grass and light sources
        rip = ts.ripples
        for c, r, ph in room.waters:
            surf.blit(rip[int(t * 3 + ph) % 6], (ox + c * T, oy + r * T))
        for x, y, ph, z in room.tufts:
            k = int((math.sin(t * 1.7 + ph) * 0.5 + 0.5) * 4.99)
            surf.blit(ts.tufts[z][k], (ox + x - 13, oy + y - 22))
        for c, r, on in room.crystals:
            cx, cy = ox + c * T + 32, oy + r * T + 24
            draw.glow(surf, (cx, cy), 44, (255, 210, 100) if on else (110, 130, 220), (0.45 if on else 0.25) + 0.1 * math.sin(t * 4 + c))
        for c, r, on in room.plates:
            if on:
                draw.glow(surf, (ox + c * T + 32, oy + r * T + 32), 36, (255, 210, 100), 0.3)
        for c, r in room.chests:
            a = 0.5 + 0.5 * math.sin(t * 4 + c + r)
            sx, sy = ox + c * T + 32 + math.sin(t * 2 + c) * 12, oy + r * T + 8 - a * 6
            pygame.draw.circle(surf, (255, 240, 170), (int(sx), int(sy)), 2 + int(a * 2))
        for c, r in room.gates:
            draw.glow(surf, (ox + c * T + 32, oy + r * T + 32), 32, (180, 90, 200), 0.22)
        for c, r in room.torches:
            fx, fy = ox + c * T + 32, oy + r * T + 14
            fl = 0.7 + 0.3 * math.sin(t * 13 + c * 3) + 0.1 * math.sin(t * 29)
            draw.glow(surf, (fx, fy + 4), int(90 * fl), (255, 150, 70), 0.42)
            pygame.draw.polygon(surf, (255, 130, 50), [(fx - 7, fy + 6), (fx, fy - 14 * fl), (fx + 7, fy + 6)])
            pygame.draw.polygon(surf, (255, 220, 120), [(fx - 4, fy + 6), (fx, fy - 7 * fl), (fx + 4, fy + 6)])
        if not actors:
            surf.blit(self.vignette(dungeon), (ox, oy))
            return
        boss = None
        for e in room.enemies:
            if e.kind == "boss":
                boss = e
        if boss:
            boss.draw_ground(surf, ox, oy)
        for o in room.pickups:
            o.draw(surf, ox, oy)
        for b in room.bombs:
            b.draw(surf, ox, oy)
        if boss:
            boss.draw(surf, ox, oy)
        drawables = [(e.feet(), e) for e in room.enemies if e is not boss]
        if room.merchant:
            drawables.append((room.merchant.bottom, "merchant"))
        if current and self.state not in ("slide", "title"):
            drawables.append((self.player.y + self.player.h / 2, "player"))
        drawables.sort(key=lambda d: d[0])
        for _y, o in drawables:
            if o == "merchant":
                m = room.merchant
                surf.blit(art.merchant_sprite(), (ox + m.centerx - 56, oy + m.bottom - 82 + math.sin(t * 2) * 1.5))
            elif o == "player":
                self.draw_player(surf, ox, oy)
            else:
                o.draw(surf, ox, oy, self)
        if boss:
            boss.draw_front(surf, ox, oy)
        for s in room.shots:
            s.draw(surf, ox, oy)
        if current:
            for x, y, k in self.rings:
                kk = k / 0.4
                pygame.draw.circle(surf, (255, 230, 170), (int(x + ox), int(y + oy)), int(30 + 90 * kk), max(1, int(6 * (1 - kk))))
            if self.state == "getitem":
                hud.draw_item_get(self, surf, ox, oy)
            self.particles.draw(surf, (ox, oy))
            self.floaters.draw(surf, (ox, oy))
        # light: dappled sun in the grove, drifting violet haze when corrupted
        if not dungeon:
            col = (255, 240, 170) if self.restored else (150, 110, 200)
            st = 0.22 if self.restored else 0.12
            for x, y, ph, sp in self.dapple:
                px = (x + t * 14 * sp) % 1400 - 60
                py = y + math.sin(t * sp + ph) * 24
                draw.glow(surf, (ox + px, oy + py), 150, col, st)
        surf.blit(self.vignette(dungeon), (ox, oy))

    def draw_player(self, surf, ox, oy):
        p = self.player
        if self.state == "dead":
            k = min(1.0, self.dead_t / 0.7)
            spr = art.warden(0, 0, flash=self.dead_t < 0.2)
            spr = pygame.transform.rotozoom(spr, k * 360, 1 - k * 0.6)
            spr.set_alpha(int(255 * (1 - k)))
            surf.blit(spr, (p.x + ox - spr.get_width() / 2, p.y + oy - 20 - spr.get_height() / 2))
            return
        p.draw(surf, ox, oy, self.time)
        if p.atk > 0:
            prog = 1 - p.atk / ATK_T
            k = min(5, int(prog * 6))
            slash = art.slash_arc(p.face, k)
            fx, fy = DIRV[p.face]
            surf.blit(slash, (p.x + ox + fx * 10 - slash.get_width() / 2, p.y + oy - 12 + fy * 10 - slash.get_height() / 2))
            base = {0: 90, 1: 180, 2: 0, 3: 270}[p.face]
            a = math.radians(base - 55 + prog * 110)
            hx, hy = p.x + ox + math.cos(a) * 14, p.y + oy - 12 + math.sin(a) * 14
            tx, ty = p.x + ox + math.cos(a) * 52, p.y + oy - 12 + math.sin(a) * 52
            draw.line(surf, (245, 250, 255), (hx, hy), (tx, ty), 5)
            draw.line(surf, (150, 170, 200), (hx, hy), (hx + (tx - hx) * 0.2, hy + (ty - hy) * 0.2), 7)

    def draw(self, surf):
        surf.fill((8, 10, 16))
        ox, oy = self.shake.offset
        surf.set_clip(PLAY_RECT)
        if self.state == "slide" and self.slide_data:
            s = self.slide_data
            k = in_out_cubic(min(1.0, s["t"] / s["dur"]))
            ax, ay = -s["dx"] * W.ROOM_W * k, -s["dy"] * W.ROOM_H * k
            self.draw_world(surf, self.room, ax + ox, W.HUD_H + ay + oy, actors=True, current=False)
            self.draw_world(surf, s["room"], ax + ox + s["dx"] * W.ROOM_W, W.HUD_H + ay + oy + s["dy"] * W.ROOM_H, actors=True,
                            current=False)
            self.player.draw(surf, ax + ox, W.HUD_H + ay + oy, self.time)
        else:
            self.draw_world(surf, self.room, ox, W.HUD_H + oy)
        if self.state == "warp" and self.warp_data:
            w = self.warp_data
            a = min(1.0, w["t"] / 0.4) if w["t"] < 0.4 else max(0.0, 1 - (w["t"] - 0.4) / 0.45)
            draw.dim(surf, int(255 * a), (4, 6, 12))
        if self.state == "dead":
            a = min(1.0, max(0.0, (self.dead_t - 0.5) / 1.0))
            draw.dim(surf, int(230 * a), (10, 4, 10))
            if self.dead_t > 0.7:
                al = min(255, int(255 * (self.dead_t - 0.7) * 2))
                ui_hud.banner(surf, "You fell", (WIDTH // 2, 350), size=28, alpha=al,
                              sub=f"Falls {self.deaths}  -  waking at the room entrance")
        if self.state in ("play", "slide", "win"):
            hud.draw_banner(self, surf)
        surf.set_clip(None)
        if self.state != "title":
            hud.draw_hud(self, surf)
        else:
            surf.blit(hud._bar(), (0, 0))
        if self.state in ("play", "dialog", "getitem") and self.input.last_device in ("touch", "mouse") and not self.dialog:
            self.pad.draw(surf, self)
        if self.state == "dialog" and self.dialog:
            hud.draw_dialog(self, surf)
        elif self.state == "shop":
            hud.draw_shop(self, surf)
        elif self.state == "map":
            hud.draw_map_overlay(self, surf)
        elif self.state == "title":
            hud.draw_title(self, surf)
        self.flash.draw(surf)
        if self.state == "win":
            a = max(0.0, 1 - self.win_t / 1.2)
            if a > 0:
                draw.dim(surf, int(120 * a), (255, 255, 230))
