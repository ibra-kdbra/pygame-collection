"""Ember Depths rules: the turn loop, monsters, items and the player.

Nothing here draws. ``World.events`` collects short tuples (hits, bolts, pick-ups ...)
that the scene turns into tweens, particles and sound.
"""

from __future__ import annotations

import random

from . import data, dungeon
from .data import MAX_DEPTH, MONSTERS, OIL_MAX

C_GOOD = (140, 235, 160)
C_BAD = (255, 130, 120)
C_INFO = (200, 206, 235)
C_WARN = (255, 205, 100)
C_ITEM = (150, 215, 255)

DIRS8 = ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1))


class Mon:
    __slots__ = ("kind", "x", "y", "hp", "max_hp", "awake", "alive", "cd", "uid", "disguised", "fuse", "wind",
                 "alert", "phase", "flip", "rx", "ry", "bump", "bx", "by", "flash", "wdir", "seen", "in_wall", "dmg", "rear")

    def __init__(self, kind: str, x: int, y: int, depth: int, uid: int):
        st = MONSTERS[kind]
        self.kind = kind
        self.x, self.y = x, y
        scale = 1.0 + 0.07 * max(0, depth - st["first"]) if not kind.startswith("boss") else 1.0
        self.max_hp = self.hp = max(1, int(round(st["hp"] * scale)))
        # what armour stops grows as fast as armour does, or nothing but mages and wraiths would hurt far down
        bonus = 0 if kind.startswith("boss") else depth // (4 if kind in data.PIERCING else 2)
        self.dmg = (st["dmg"][0] + bonus, st["dmg"][1] + bonus)
        self.awake = False
        self.alive = True
        self.cd = 2                      # turns until somebody who aims from afar is ready
        self.uid = uid
        self.disguised = kind == "mimic"
        self.fuse = 0
        self.wind = False
        self.alert = 0
        self.phase = 0
        self.flip = 0
        self.rx, self.ry = float(x), float(y)
        self.bump = 0.0
        self.bx = self.by = 0.0
        self.flash = 0.0
        self.wdir = (0, 0)
        self.seen = False
        self.in_wall = False
        self.rear = False          # a boss that has raised its weapon and will strike next turn

    @property
    def name(self) -> str:
        return "Treasure chest" if self.disguised else MONSTERS[self.kind]["name"]


class FloorItem:
    __slots__ = ("x", "y", "k", "d")

    def __init__(self, x, y, k, d=None):
        self.x, self.y, self.k, self.d = x, y, k, d or {}


class World:
    def __init__(self, seed: int):
        self.seed = seed
        self.rng = random.Random(seed ^ 0x5EED)
        self.depth = 0
        self.turn = 0
        self.hp = self.max_hp = data.START_HP
        self.oil = data.OIL_START
        self.gold = 0
        self.kills = 0
        self.might = 0
        self.weapon = {"k": "weapon", "tier": 0}
        self.armour = {"k": "armour", "tier": 0}
        self.inv: list[dict] = []
        self.poison = 0
        self.murk = 0
        self.clarity = 0
        self.alive = True
        self.won = False
        self.log: list[list] = []        # [text, colour, repeats]
        self.events: list[tuple] = []
        self.known: set[str] = set()
        self.floor: dungeon.Floor | None = None
        self.mons: list[Mon] = []
        self.mon_at: dict[tuple[int, int], Mon] = {}
        self.items: dict[tuple[int, int], FloorItem] = {}
        self.explored = bytearray(dungeon.W * dungeon.H)
        self.visible: dict = {}
        self.new_explored = False
        self.px = self.py = 0
        self._uid = 0
        self.kills_by: dict[str, int] = {}
        self.damage_taken = 0
        self.hurt_by: dict[str, int] = {}    # and by whom, in the words of ``last_hit_by``
        self.regen_t = 0
        self._low_oil_warned = 0
        self.dark_turns = 0              # consecutive turns spent with an empty lantern
        self.max_depth = 0
        self.boss_warned: set[int] = set()
        self.floors: dict[int, dict] = {}    # floors left behind, kept so a retreat finds them as they were
        self._dm: dict | None = None
        self.last_hit_by = ""
        # randomised potion look per run: colour and shape are shuffled independently
        r = random.Random(seed ^ 0xB0771E)
        cols, shapes = list(range(6)), list(data.SHAPES)
        r.shuffle(cols)
        r.shuffle(shapes)
        self.look = {pid: (cols[i], shapes[i]) for i, pid in enumerate(data.POTION_ORDER)}
        self.descend_to(1)

    # ------------------------------------------------------------------ naming / stats
    def say(self, text: str, color=C_INFO) -> None:
        last = self.log[-1] if self.log else None
        if last is not None and last[0] == text and last[1] == color:
            last[2] += 1               # repeated message: count it instead of filling the log
            return
        self.log.append([text, color, 1])
        if len(self.log) > 60:
            del self.log[:20]

    def item_name(self, it: dict) -> str:
        k = it["k"]
        if k == "potion":
            if it["id"] in self.known:
                return f"Potion of {data.POTIONS[it['id']]['name']}"
            ci, shape = self.look[it["id"]]
            return data.appearance_name(ci, shape).capitalize()
        if k == "scroll":
            return f"Scroll of {data.SCROLLS[it['id']]['name']}"
        if k == "weapon":
            n, lo, hi = data.WEAPONS[it["tier"]]
            return f"{n} ({lo + self.might}-{hi + self.might})" if it is self.weapon else f"{n} ({lo}-{hi})"
        if k == "armour":
            n, d = data.ARMOURS[it["tier"]]
            return f"{n} (+{d})"
        return k.title()

    def item_info(self, it: dict) -> str:
        k = it["k"]
        if k == "potion":
            if it["id"] in self.known:
                return data.POTIONS[it["id"]]["info"]
            return "Unknown. Drinking it will reveal what it is."
        if k == "scroll":
            return data.SCROLLS[it["id"]]["info"]
        if k == "weapon":
            cur = data.WEAPONS[self.weapon["tier"]]
            n, lo, hi = data.WEAPONS[it["tier"]]
            return "Equipped weapon." if it is self.weapon else f"Wield it: attack {lo}-{hi} (now {cur[1]}-{cur[2]})."
        if k == "armour":
            cur = data.ARMOURS[self.armour["tier"]][1]
            d = data.ARMOURS[it["tier"]][1]
            return "Worn armour." if it is self.armour else f"Wear it: defence {d} (now {cur})."
        return ""

    @property
    def atk_range(self) -> tuple[int, int]:
        _n, lo, hi = data.WEAPONS[self.weapon["tier"]]
        return lo + self.might, hi + self.might

    @property
    def defence(self) -> int:
        return data.ARMOURS[self.armour["tier"]][1]

    def light_radius(self) -> float:
        frac = max(0.0, min(1.0, self.oil / OIL_MAX))
        r = 1.9 + 6.7 * frac
        if self.murk > 0:
            r = max(1.6, r - 3)
        return r

    @property
    def score_depth(self) -> int:
        # the deepest floor counts, so retreating from a boss never costs points
        return MAX_DEPTH + 1 if self.won else max(self.depth, self.max_depth)

    @property
    def bosses(self) -> int:
        """How many of the two bosses you have felled."""
        return self.kills_by.get("boss1", 0) + self.kills_by.get("boss2", 0)

    @property
    def score(self) -> int:
        """1,000 for every floor and for every boss, 50 for everybody felled, and the gold."""
        return (self.score_depth + self.bosses) * 1000 + self.kills * 50 + self.gold

    @property
    def light_turns(self) -> int:
        """Turns of lantern oil left (0 once the flame is out)."""
        return int(self.oil / data.OIL_PER_TURN + 0.999) if self.oil > 0 else 0

    @property
    def dark_in(self) -> int:
        """Turns until the next sting of the dark (only meaningful when the oil is out)."""
        return data.DARK_EVERY - self.dark_turns % data.DARK_EVERY

    # ------------------------------------------------------------------ floors
    def descend_to(self, depth: int, up: bool = False) -> None:
        """Move to ``depth``. A floor visited before is restored as it was left."""
        if self.floor is not None:
            self.floors[self.depth] = dict(floor=self.floor, mons=self.mons, mon_at=self.mon_at, items=self.items,
                                           explored=self.explored)
            if up and self.depth in (5, 10):
                # a boss that was left behind recovers part of its wounds, so retreating is not a free grind
                for m in self.mons:
                    if m.alive and m.kind.startswith("boss"):
                        m.hp = min(m.max_hp, m.hp + (m.max_hp - m.hp) // 2)
                        m.rear = m.wind = False
        self.depth = depth
        self.max_depth = max(self.max_depth, depth)
        saved = self.floors.get(depth)
        if saved is not None:
            self.floor, self.mons, self.mon_at = saved["floor"], saved["mons"], saved["mon_at"]
            self.items, self.explored = saved["items"], saved["explored"]
            self.px, self.py = self.floor.exit if up else self.floor.start
            for m in self.mons:
                m.cd = max(m.cd, 2)
        else:
            self._make_floor()
        self._dm = None
        self.events.append(("descend", depth, up))
        if depth == 1:
            self.say("You step into the Depths. Find the stairs down. Your lantern will not last.", C_WARN)
        elif depth in (5, 10):
            self.say(f"Floor {depth}. Something huge sleeps near the stairs. The way back up is behind you.", C_WARN)
        else:
            self.say(f"Floor {depth}.", C_INFO)
        self.refresh_vision()

    def _make_floor(self) -> None:
        """The floor at ``depth``, as it is before anybody has been there. It comes from the run's seed alone."""
        rng = random.Random(self.seed * 7919 + self.depth * 104729)
        self.floor = dungeon.generate(rng, self.depth, self.depth in (5, 10))
        self.mons = []
        self.mon_at = {}
        self.items = {}
        self.explored = bytearray(dungeon.W * dungeon.H)
        self.px, self.py = self.floor.start
        self._populate(rng)

    @classmethod
    def peek(cls, seed: int, depth: int) -> World:
        """A floor of a run and all that is on it, made apart from the run: for a scene that builds floors before they are needed.
        It is not a world to play in."""
        w = cls.__new__(cls)
        w.seed, w.depth, w._uid = seed, depth, 0
        w._make_floor()
        return w

    def _free_cells(self, rng, avoid_start=True):
        f = self.floor
        cells = []
        for rx, ry, rw, rh in f.rooms:
            for y in range(ry, ry + rh):
                for x in range(rx, rx + rw):
                    if f.at(x, y) == dungeon.FLOOR and (x, y) not in self.items and (x, y) not in self.mon_at:
                        if avoid_start and abs(x - f.start[0]) + abs(y - f.start[1]) < 7:
                            continue
                        cells.append((x, y))
        rng.shuffle(cells)
        return cells

    def spawn_mon(self, kind, x, y, awake=False) -> Mon:
        self._uid += 1
        m = Mon(kind, x, y, self.depth, self._uid)
        m.awake = awake
        self.mons.append(m)
        self.mon_at[(x, y)] = m
        return m

    def _populate(self, rng) -> None:
        f = self.floor
        d = self.depth
        cells = self._free_cells(rng)
        pool = [(k, v["weight"]) for k, v in MONSTERS.items() if v["weight"] and v["first"] <= d]
        kinds = [k for k, _ in pool]
        weights = [w for _, w in pool]
        count = 4 + int(d * 0.9) + rng.randint(0, 2)
        taken = 0

        def take():
            nonlocal taken
            c = cells[taken]
            taken += 1
            return c

        if d in (5, 10):
            # the boss waits close to the stairs, asleep until you come near
            ex, ey = f.exit
            spot = None
            for dx, dy in ((3, 0), (-3, 0), (0, 3), (0, -3), (2, 2), (-2, -2), (2, -2), (-2, 2)):
                if f.at(ex + dx, ey + dy) == dungeon.FLOOR:
                    spot = (ex + dx, ey + dy)
                    break
            spot = spot or (ex, ey)
            self.spawn_mon("boss1" if d == 5 else "boss2", *spot)
            cells = [c for c in cells if c != spot]
        for _ in range(count):
            kind = rng.choices(kinds, weights)[0]
            x, y = take()
            m = self.spawn_mon(kind, x, y)
            m.awake = rng.random() < 0.2 and kind not in ("mimic", "bloat")
        # loot
        for _ in range(rng.randint(5, 7)):
            x, y = take()
            self.items[(x, y)] = FloorItem(x, y, "gold", {"n": int(rng.randint(6, 16) * (1 + d * 0.3))})
        for _ in range(data.OIL_FLASKS + (1 if d >= 6 else 0)):
            x, y = take()
            self.items[(x, y)] = FloorItem(x, y, "oil")
        for _ in range(rng.randint(2, 3)):
            x, y = take()
            self.items[(x, y)] = FloorItem(x, y, "potion", {"id": self._roll_potion(rng)})
        if d + 1 in (5, 10):
            # the floor before a boss always holds one healing flask, and its label is readable
            x, y = take()
            self.items[(x, y)] = FloorItem(x, y, "potion", {"id": "heal", "label": True})
        for _ in range(rng.randint(1, 2)):
            x, y = take()
            self.items[(x, y)] = FloorItem(x, y, "scroll", {"id": rng.choice(list(data.SCROLLS))})
        gear = rng.randint(1, 2)
        for i in range(gear):
            x, y = take()
            tier = min(5, max(0, (d + 1) // 2 + rng.randint(-1, 1)))
            self.items[(x, y)] = FloorItem(x, y, "weapon" if i % 2 == 0 else "armour", {"tier": tier})
        for _ in range(rng.randint(1, 2)):
            x, y = take()
            if d >= 3 and rng.random() < 0.3:
                m = self.spawn_mon("mimic", x, y)
                m.awake = False
            else:
                self.items[(x, y)] = FloorItem(x, y, "chest")
        # keep the stairs and the start free of items
        self.items.pop(f.start, None)
        self.items.pop(f.exit, None)

    @staticmethod
    def _roll_potion(rng) -> str:
        ids = list(data.POTIONS)
        return rng.choices(ids, [data.POTIONS[i]["weight"] for i in ids])[0]

    # ------------------------------------------------------------------ vision
    def refresh_vision(self) -> None:
        f = self.floor
        self.visible = dungeon.fov(f, self.px, self.py, self.light_radius())
        w = dungeon.W
        added = False
        for (x, y) in self.visible:
            i = y * w + x
            if not self.explored[i]:
                self.explored[i] = 1
                added = True
        self.new_explored = self.new_explored or added

    def monster_visible(self, m: Mon) -> bool:
        if m.kind == "wraith" and m.in_wall and (m.x, m.y) not in self.visible:
            return False
        return (m.x, m.y) in self.visible or (self.clarity > 0 and not m.disguised)

    # ------------------------------------------------------------------ player actions
    def player_move(self, dx: int, dy: int) -> str:
        """Move or attack. Returns 'moved', 'attacked', 'opened', 'blocked', 'descended' or 'won'."""
        if not self.alive or self.won:
            return "blocked"
        nx, ny = self.px + dx, self.py + dy
        target = self.mon_at.get((nx, ny))
        if target is not None and target.alive:
            if target.disguised:
                self._reveal_mimic(target, opened=True)
                self._end_turn()
                return "attacked"
            self._player_attack(target)
            self._end_turn()
            return "attacked"
        if not self.floor.walkable(nx, ny):
            return "blocked"
        if dx and dy and not self.floor.walkable(self.px + dx, self.py) and not self.floor.walkable(self.px, self.py + dy):
            return "blocked"
        item = self.items.get((nx, ny))
        if item is not None and item.k == "chest":
            self._open_chest(item)
            self._end_turn()
            return "opened"
        if self.floor.at(nx, ny) == dungeon.DOWN and self.depth + 1 in (5, 10) and self.depth + 1 not in self.boss_warned:
            # one-time warning before a boss floor: stop on the edge, no turn passes
            self.boss_warned.add(self.depth + 1)
            boss = "Warden of the Hollow" if self.depth + 1 == 5 else "Lantern Eater"
            self.say(f"The {boss} waits below. Heal up first. Step on the stairs again to go down.", C_WARN)
            self.events.append(("warn", self.depth + 1))
            return "warned"
        if self.floor.at(nx, ny) == dungeon.UP and self.depth in (5, 10):
            # the way back up from a boss floor: a deliberate retreat to rest and heal
            self.px, self.py = nx, ny
            self.say("You climb back up to catch your breath.", C_INFO)
            self.descend_to(self.depth - 1, up=True)
            self._end_turn(skip_monsters=True)
            return "ascended"
        self.px, self.py = nx, ny
        self.events.append(("step",))
        result = "moved"
        item = self.items.get((nx, ny))
        if item is not None:
            if item.k in ("gold", "oil"):
                self._pickup_here(auto=True)
            else:
                self.say(f"You see a {self._floor_item_name(item)} here. Press G to pick it up.", C_ITEM)
        if self.floor.at(nx, ny) == dungeon.DOWN:
            if self.depth >= MAX_DEPTH:
                self.won = True
                self.say("You climb out of the Depths with the lantern still burning. You escaped!", C_GOOD)
                self.events.append(("won",))
                return "won"
            self.say("You descend.", C_GOOD)
            self.descend_to(self.depth + 1)
            self._end_turn(skip_monsters=True)
            return "descended"
        self._end_turn()
        return result

    def wait(self) -> None:
        if self.alive and not self.won:
            self._end_turn()

    def _floor_item_name(self, item: FloorItem) -> str:
        if item.k in ("potion", "scroll", "weapon", "armour"):
            return self.item_name({"k": item.k, **item.d})
        return {"gold": "pile of gold", "oil": "flask of lantern oil", "chest": "chest"}.get(item.k, item.k)

    def pickup(self) -> bool:
        """Pick up whatever lies underfoot. Costs a turn only when something is taken."""
        if not self.alive or self.won:
            return False
        item = self.items.get((self.px, self.py))
        if item is None:
            self.say("Nothing here to pick up.", C_INFO)
            return False
        if self._pickup_here():
            self._end_turn()
            return True
        return False

    def _pickup_here(self, auto: bool = False) -> bool:
        item = self.items.get((self.px, self.py))
        if item is None:
            return False
        if item.k == "gold":
            n = item.d["n"]
            self.gold += n
            self.say(f"You pick up {n} gold.", C_WARN)
            self.events.append(("pickup", self.px, self.py, "gold", n))
        elif item.k == "oil":
            before = self.oil
            self.oil = min(OIL_MAX, self.oil + data.OIL_FLASK)
            self.say(f"You refill your lantern (+{int(self.oil - before)} oil).", C_WARN)
            self.events.append(("pickup", self.px, self.py, "oil", 0))
            self._low_oil_warned = 0
        else:
            it = {"k": item.k, **{k: v for k, v in item.d.items() if k != "label"}}
            if item.k in ("weapon", "armour") and self._better(it):
                self._equip(it, from_floor=True)
            elif len(self.inv) >= data.INV_SLOTS:
                self.say("Your pack is full. Drop something first.", C_BAD)
                return False
            else:
                if item.d.get("label"):
                    self.known.add("heal")      # the label teaches the player this potion for the rest of the run
                self.inv.append(it)
                self.say(f"You pick up the {self.item_name(it)}.", C_ITEM)
            self.events.append(("pickup", self.px, self.py, item.k, 0))
        del self.items[(self.px, self.py)]
        return True

    def _better(self, it: dict) -> bool:
        if it["k"] == "weapon":
            return it["tier"] > self.weapon["tier"]
        return it["tier"] > self.armour["tier"]

    def _equip(self, it: dict, from_floor=False, slot: int | None = None) -> None:
        if it["k"] == "weapon":
            old, self.weapon = self.weapon, it
            if slot is not None:
                self.inv[slot] = old
            self.say(f"You wield the {data.WEAPONS[it['tier']][0]}.", C_GOOD)
        else:
            old, self.armour = self.armour, it
            if slot is not None:
                self.inv[slot] = old
            self.say(f"You put on the {data.ARMOURS[it['tier']][0]}.", C_GOOD)
        # worn-out starting gear is not worth a pack slot
        if slot is None and (old["tier"] == 0):
            pass
        elif slot is None and len(self.inv) < data.INV_SLOTS:
            self.inv.append(old)
        if slot is not None and old["tier"] == 0:
            self.inv.pop(slot)

    def use_item(self, index: int) -> bool:
        """Use inventory slot ``index``. Returns True if a turn passed."""
        if not self.alive or self.won or not (0 <= index < len(self.inv)):
            return False
        it = self.inv[index]
        k = it["k"]
        if k == "potion":
            self.inv.pop(index)
            self._drink(it["id"])
        elif k == "scroll":
            self.inv.pop(index)
            self._read(it["id"])
        elif k in ("weapon", "armour"):
            self._equip(it, slot=index)
            self.events.append(("equip", k))
        self._end_turn()
        return True

    def drop_item(self, index: int) -> bool:
        if not (0 <= index < len(self.inv)):
            return False
        if (self.px, self.py) in self.items or self.floor.at(self.px, self.py) in (dungeon.DOWN, dungeon.UP):
            self.say("No room to drop that here.", C_INFO)
            return False
        it = self.inv.pop(index)
        self.items[(self.px, self.py)] = FloorItem(self.px, self.py, it["k"], {k: v for k, v in it.items() if k != "k"})
        self.say(f"You drop the {self.item_name(it)}.", C_INFO)
        return True

    def _drink(self, pid: str) -> None:
        was_known = pid in self.known
        self.known.add(pid)
        ci, shape = self.look[pid]
        label = data.appearance_name(ci, shape)
        if not was_known:
            self.say(f"You drink the {label}: it is {data.POTIONS[pid]['name']}!", C_ITEM)
        else:
            self.say(f"You drink the potion of {data.POTIONS[pid]['name']}.", C_ITEM)
        if pid == "heal":
            self._heal(18)
        elif pid == "vigor":
            self.max_hp += 5
            self._heal(5)
            self.say("You feel sturdier.", C_GOOD)
        elif pid == "might":
            self.might += 1
            self.say("Your arm surges with power. Attack +1.", C_GOOD)
        elif pid == "clarity":
            self.clarity = 30
            self.say("Every living thing glows in your mind.", C_GOOD)
        elif pid == "poison":
            self.poison = 6
            self.say("Poison burns through you!", C_BAD)
        elif pid == "murk":
            self.murk = 40
            self.say("The light shrinks around you.", C_BAD)
        self.events.append(("drink", pid))
        self.refresh_vision()

    def _read(self, sid: str) -> None:
        if sid == "teleport":
            f = self.floor
            cells = [(x, y) for (x, y) in self._free_cells(self.rng, avoid_start=False)
                     if abs(x - self.px) + abs(y - self.py) > 10 and f.at(x, y) == dungeon.FLOOR]
            if cells:
                self.px, self.py = cells[0]
            self.say("The world lurches. You are elsewhere.", C_ITEM)
            self.events.append(("teleport", self.px, self.py))
            self._dm = None
        elif sid == "map":
            for i in range(len(self.explored)):
                if self.floor.tiles[i]:
                    self.explored[i] = 1
            # walls around corridors become known too
            for y in range(dungeon.H):
                for x in range(dungeon.W):
                    if self.floor.at(x, y) == dungeon.WALL and any(
                            self.floor.walkable(x + dx, y + dy) for dx, dy in DIRS8):
                        self.explored[y * dungeon.W + x] = 1
            self.new_explored = True
            self.say("A map of the floor burns itself into your memory.", C_ITEM)
            self.events.append(("mapped",))
        elif sid == "fire":
            hit = 0
            for m in list(self.mons):
                if m.alive and self.monster_visible(m) and abs(m.x - self.px) + abs(m.y - self.py) <= 9 \
                        and (m.x - self.px) ** 2 + (m.y - self.py) ** 2 <= 36:
                    self._damage_mon(m, self.rng.randint(9, 15), "fire")
                    hit += 1
            self.say("Fire roars out from your hands!" if hit else "Fire flares and fades. Nothing was near.", C_WARN)
            self.events.append(("fire", self.px, self.py))
        self.refresh_vision()

    def _heal(self, n: int) -> None:
        before = self.hp
        self.hp = min(self.max_hp, self.hp + n)
        if self.hp > before:
            self.events.append(("heal", self.px, self.py, self.hp - before))
            self.say(f"You recover {self.hp - before} health.", C_GOOD)

    def _open_chest(self, item: FloorItem) -> None:
        del self.items[(item.x, item.y)]
        self.say("You pry the chest open.", C_ITEM)
        self.events.append(("open", item.x, item.y))
        gold = int(self.rng.randint(12, 28) * (1 + self.depth * 0.3))
        self.items[(item.x, item.y)] = FloorItem(item.x, item.y, "gold", {"n": gold})
        # a second prize lands on a neighbouring tile
        spots = [(item.x + dx, item.y + dy) for dx, dy in DIRS8
                 if self.floor.at(item.x + dx, item.y + dy) == dungeon.FLOOR and (item.x + dx, item.y + dy) not in self.items
                 and (item.x + dx, item.y + dy) not in self.mon_at]
        if spots:
            sx, sy = self.rng.choice(spots)
            roll = self.rng.random()
            if roll < 0.4:
                self.items[(sx, sy)] = FloorItem(sx, sy, "potion", {"id": self._roll_potion(self.rng)})
            elif roll < 0.6:
                self.items[(sx, sy)] = FloorItem(sx, sy, "scroll", {"id": self.rng.choice(list(data.SCROLLS))})
            elif roll < 0.8:
                tier = min(5, max(0, (self.depth + 2) // 2 + self.rng.randint(0, 1)))
                self.items[(sx, sy)] = FloorItem(sx, sy, "weapon" if self.rng.random() < 0.5 else "armour", {"tier": tier})
            else:
                self.items[(sx, sy)] = FloorItem(sx, sy, "oil")

    # ------------------------------------------------------------------ combat
    def _noise(self, radius=6) -> None:
        for m in self.mons:
            if m.alive and not m.awake and not m.disguised and \
                    (m.x - self.px) ** 2 + (m.y - self.py) ** 2 <= radius * radius:
                self._wake(m)

    @staticmethod
    def _wake(m: Mon) -> None:
        """Nobody aims in the turn they wake."""
        if not m.awake:
            m.awake, m.cd = True, max(m.cd, 2)

    def _player_attack(self, m: Mon) -> None:
        lo, hi = self.atk_range
        dmg = self.rng.randint(lo, hi)
        crit = self.rng.random() < 0.12
        if crit:
            dmg = int(dmg * 1.6) + 1
        if not m.awake:
            dmg += 2   # sneak attack on a sleeper
        self._wake(m)
        m.alert = 10
        self.events.append(("bump", "player", m.x, m.y))
        self._damage_mon(m, dmg, "crit" if crit else "hit")
        self._noise(5)

    def _damage_mon(self, m: Mon, dmg: int, how: str) -> None:
        if not m.alive:
            return
        m.hp -= dmg
        m.flash = 0.15
        if m.disguised:
            m.disguised = False
        self.events.append(("hit", m.x, m.y, dmg, how, m.kind, m))
        verb = "critically hit" if how == "crit" else ("burn" if how == "fire" else "hit")
        self.say(f"You {verb} the {data.the(m.kind)} for {dmg}.", C_GOOD if how != "crit" else C_WARN)
        if m.hp <= 0:
            self._kill(m)
        else:
            self._wake(m)
            if m.kind == "boss1" and m.phase == 0 and m.hp < m.max_hp * 0.5:
                m.phase = 1
                self.say("The Warden roars and calls the hollow to its side!", C_BAD)
                self._summon_around(m, "grunt", 2)
            if m.kind == "boss2" and m.phase == 0 and m.hp < m.max_hp * 0.5:
                m.phase = 1
                self.say("The Lantern Eater shrieks. Wraiths pour out of the dark!", C_BAD)
                self._summon_around(m, "wraith", 2)

    def _summon_around(self, m: Mon, kind: str, n: int) -> None:
        made = 0
        for dx, dy in DIRS8:
            x, y = m.x + dx, m.y + dy
            if made < n and self.floor.walkable(x, y) and (x, y) not in self.mon_at and (x, y) != (self.px, self.py):
                s = self.spawn_mon(kind, x, y, awake=True)
                s.alert = 20
                s.rx, s.ry = float(m.x), float(m.y)
                self.events.append(("summon", x, y))
                made += 1

    def _count(self, m: Mon) -> None:
        """One more. A caller calls imps without end, so they are worth nothing: sparing it must not beat going on."""
        self.kills_by[m.kind] = self.kills_by.get(m.kind, 0) + 1
        self.kills += m.kind != "imp"

    def _kill(self, m: Mon) -> None:
        if not m.alive:
            return
        m.alive = False
        self.mon_at.pop((m.x, m.y), None)
        self._count(m)
        self.events.append(("death", m))
        self.say(f"The {data.the(m.kind)} dies.", C_INFO)
        if m.kind in ("bloat",):
            self._explode(m)
        if m.kind.startswith("boss"):
            tier = min(5, 2 + self.depth // 3)
            for i, k in enumerate(("weapon", "armour")):
                spot = [(m.x + dx, m.y + dy) for dx, dy in ((0, 0), (1, 0), (-1, 0), (0, 1), (0, -1))
                        if self.floor.at(m.x + dx, m.y + dy) == dungeon.FLOOR and (m.x + dx, m.y + dy) not in self.items]
                if spot:
                    sx, sy = spot[min(i, len(spot) - 1)]
                    self.items[(sx, sy)] = FloorItem(sx, sy, k, {"tier": tier})
            self.items.setdefault((m.x, m.y), FloorItem(m.x, m.y, "gold", {"n": 60 + 20 * self.depth}))
            self.say("Something gleams where it fell.", C_WARN)
            self.events.append(("boss_dead", m.x, m.y))
        elif (m.x, m.y) not in self.items and self.rng.random() < 0.28 and m.kind != "imp":
            self.items[(m.x, m.y)] = FloorItem(m.x, m.y, "gold", {"n": self.rng.randint(3, 9) + self.depth})

    def _explode(self, m: Mon) -> None:
        self.events.append(("explode", m.x, m.y))
        lo, hi = m.dmg
        self.say("The Powder Keg bursts!", C_WARN)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                x, y = m.x + dx, m.y + dy
                if (x, y) == (self.px, self.py):
                    self._hurt_player(self.rng.randint(lo, hi), "an exploding Powder Keg", armour=False)
                o = self.mon_at.get((x, y))
                if o is not None and o is not m and o.alive:
                    self._damage_mon(o, self.rng.randint(lo, hi), "fire")

    def _hurt_player(self, amount: int, source: str, armour: bool = True) -> int:
        if armour:
            amount = max(1, amount - self.defence)
        self.hp -= amount
        self.damage_taken += amount
        self.hurt_by[source] = self.hurt_by.get(source, 0) + amount
        self.last_hit_by = source
        self.events.append(("hurt", self.px, self.py, amount))
        if self.hp <= 0:
            self.hp = 0
            self.alive = False
            self.say(f"You were slain by {source}.", C_BAD)
            self.events.append(("dead",))
        return amount

    def _reveal_mimic(self, m: Mon, opened: bool = False) -> None:
        m.disguised = False
        m.awake = True
        m.alert = 20
        self.say("The chest was a Mimic!", C_BAD)
        self.events.append(("reveal", m.x, m.y))
        if opened and abs(m.x - self.px) <= 1 and abs(m.y - self.py) <= 1:
            self._monster_hit(m, "Mimic")

    # ------------------------------------------------------------------ turn engine
    def _end_turn(self, skip_monsters: bool = False) -> None:
        self.turn += 1
        self._dm = None
        # lantern burns, statuses tick
        self.oil = max(0.0, self.oil - data.OIL_PER_TURN)
        frac = self.oil / OIL_MAX
        if self.oil <= 0 and self._low_oil_warned < 3:
            self._low_oil_warned = 3
            self.say("Your lantern gutters out. The dark gnaws at you until you find oil.", C_BAD)
        elif frac < 0.12 and self._low_oil_warned < 2:
            self._low_oil_warned = 2
            self.say("The lantern flickers. When it dies, the dark will hurt you.", C_BAD)
        elif frac < 0.3 and self._low_oil_warned < 1:
            self._low_oil_warned = 1
            self.say("Your lantern burns low. Look for oil flasks.", C_WARN)
        if self.oil <= 0:
            # an empty lantern has teeth: the dark takes health on a steady beat and nothing heals
            self.dark_turns += 1
            if self.dark_turns % data.DARK_EVERY == 0:
                self._hurt_player(1, "the dark", armour=False)
                self.events.append(("dark",))
        else:
            self.dark_turns = 0
        if self.poison > 0:
            self.poison -= 1
            self._hurt_player(1, "poison", armour=False)
            self.events.append(("poison",))
        elif self.hp < self.max_hp and self.oil > 0:
            self.regen_t += 1
            if self.regen_t >= 7:
                self.regen_t = 0
                self.hp += 1
        if self.murk > 0:
            self.murk -= 1
        if self.clarity > 0:
            self.clarity -= 1
        if not self.alive:
            return
        self.refresh_vision()
        if skip_monsters:
            return
        lit = self.light_radius()
        self._monsters_act()
        if self.light_radius() != lit:          # (somebody has drunk of the oil: nothing else changes what is seen)
            self.refresh_vision()

    def _dist_map(self) -> dict:
        if self._dm is None:
            self._dm = dungeon.distance_map(self.floor, self.px, self.py, 36)
        return self._dm

    def _monsters_act(self) -> None:
        order = sorted((m for m in self.mons if m.alive),
                       key=lambda m: (m.x - self.px) ** 2 + (m.y - self.py) ** 2)
        for m in order:
            if not m.alive or not self.alive:
                continue
            d2 = (m.x - self.px) ** 2 + (m.y - self.py) ** 2
            if d2 > 34 * 34:
                continue
            self._act(m, d2)
        self.mons = [m for m in self.mons if m.alive]

    def _sees_player(self, m: Mon, d2: float) -> bool:
        sight = MONSTERS[m.kind]["sight"]
        return d2 <= sight * sight and dungeon.line_clear(self.floor, m.x, m.y, self.px, self.py)

    def _act(self, m: Mon, d2: float) -> None:
        # Nobody aims at you from out of the dark: they have to come into your light (as it was when you took your turn), and only
        # aim a turn after that.
        m.cd = max(m.cd - 1, 0 if (m.x, m.y) in self.visible else 2)
        cheb = max(abs(m.x - self.px), abs(m.y - self.py))
        if m.disguised:
            if cheb <= 1 and self.rng.random() < 0.55:
                self._reveal_mimic(m)
                self._monster_hit(m, "Mimic")
            return
        sees = self._sees_player(m, d2)
        if not m.awake:
            if sees and d2 <= 36 and self.rng.random() < (0.85 if d2 <= 9 else 0.3):
                m.awake = True
                m.alert = 10
                m.cd = max(m.cd, 1)             # (nor does anybody aim in the turn they wake)
                self.events.append(("alert", m))
            else:
                return
        if sees:
            m.alert = 10
        elif m.alert > 0:
            m.alert -= 1
        else:
            self._wander(m)
            return
        getattr(self, "_ai_" + {"boss1": "boss1", "boss2": "boss2"}.get(m.kind, m.kind), self._ai_grunt)(m, cheb, sees)

    # -- movement helpers ------------------------------------------------------
    def _can_enter(self, x, y, m: Mon | None = None) -> bool:
        if (x, y) == (self.px, self.py) or (x, y) in self.mon_at:
            return False
        return self.floor.walkable(x, y)

    def _move_mon(self, m: Mon, x: int, y: int) -> None:
        self.mon_at.pop((m.x, m.y), None)
        m.x, m.y = x, y
        self.mon_at[(x, y)] = m
        m.in_wall = not self.floor.walkable(x, y)

    def _step_toward(self, m: Mon) -> bool:
        dm = self._dist_map()
        here = dm.get((m.x, m.y), 999)
        best, bd = None, here
        for dx, dy in DIRS8:
            x, y = m.x + dx, m.y + dy
            d = dm.get((x, y))
            if d is None or d >= bd or not self._can_enter(x, y):
                continue
            if dx and dy and not self.floor.walkable(m.x + dx, m.y) and not self.floor.walkable(m.x, m.y + dy):
                continue
            best, bd = (x, y), d
        if best:
            self._move_mon(m, *best)
            return True
        return False

    def _step_away(self, m: Mon, within=None) -> bool:
        best, bd = None, (m.x - self.px) ** 2 + (m.y - self.py) ** 2
        for dx, dy in DIRS8:
            x, y = m.x + dx, m.y + dy
            if not self._can_enter(x, y) or within is not None and (x, y) not in within:
                continue
            if dx and dy and not self.floor.walkable(m.x + dx, m.y) and not self.floor.walkable(m.x, m.y + dy):
                continue
            d = (x - self.px) ** 2 + (y - self.py) ** 2
            if d > bd:
                best, bd = (x, y), d
        if best:
            self._move_mon(m, *best)
            return True
        return False

    def _wander(self, m: Mon) -> None:
        if self.rng.random() < 0.35:
            dx, dy = self.rng.choice(DIRS8)
            if self._can_enter(m.x + dx, m.y + dy) and m.kind != "wraith":
                self._move_mon(m, m.x + dx, m.y + dy)

    def _monster_hit(self, m: Mon, who: str | None = None, bonus: int = 0, armour: bool = True) -> None:
        lo, hi = m.dmg
        dmg = self.rng.randint(lo, hi) + bonus
        self.events.append(("bump", m, self.px, self.py))
        taken = self._hurt_player(dmg, data.some(m.kind), armour=armour)
        self.say(f"The {data.the(m.kind)} hits you for {taken}.", C_BAD)

    # -- behaviours ----------------------------------------------------------------
    def _ai_grunt(self, m: Mon, cheb: int, sees: bool) -> None:
        if cheb <= 1:
            self._monster_hit(m)
        else:
            self._step_toward(m)

    _ai_imp = _ai_grunt

    def _ai_mimic(self, m: Mon, cheb: int, sees: bool) -> None:
        self._ai_grunt(m, cheb, sees)

    def _ai_scuttler(self, m: Mon, cheb: int, sees: bool) -> None:
        attacked = False
        for _ in range(2):
            if not self.alive:
                return
            cheb = max(abs(m.x - self.px), abs(m.y - self.py))
            if cheb <= 1 and not attacked:
                self._monster_hit(m)
                attacked = True
            elif attacked:
                self._step_away(m)
            else:
                self._step_toward(m)

    def _ai_brute(self, m: Mon, cheb: int, sees: bool) -> None:
        if cheb <= 1:
            if m.wind:
                m.wind = False
                self._monster_hit(m)
            else:
                m.wind = True
                self.say("The Moss Brute rears back!", C_WARN)
                self.events.append(("windup", m))
        else:
            m.wind = False
            m.flip ^= 1
            if m.flip:
                self._step_toward(m)

    def _ai_bloat(self, m: Mon, cheb: int, sees: bool) -> None:
        if m.fuse:
            if cheb <= 2:
                m.alive = False
                self.mon_at.pop((m.x, m.y), None)
                self._count(m)
                self.events.append(("death", m))
                self._explode(m)
                return
            m.fuse = 0
        if cheb <= 1:
            m.fuse = 1
            self.say("The Powder Keg hisses and starts to swell!", C_WARN)
            self.events.append(("fuse", m))
            return
        m.flip ^= 1
        if m.flip:
            self._step_toward(m)

    def _ai_caster(self, m: Mon, cheb: int, sees: bool) -> None:
        lit = (m.x, m.y) in self.visible
        if sees and cheb <= 7 and m.cd == 0:
            m.cd = 4
            dmg = self.rng.randint(*m.dmg)
            self.events.append(("bolt", m.x, m.y, self.px, self.py, (150, 160, 255)))
            taken = self._hurt_player(dmg, data.some(m.kind), armour=False)
            self.say(f"The Glim Mage's bolt hits you for {taken}.", C_BAD)
        elif lit and cheb <= 2:
            if not self._step_away(m, self.visible) and cheb <= 1:      # (no further than your light reaches, or they would never aim)
                self._monster_hit(m)
        elif cheb > 5 or not lit:
            self._step_toward(m)

    def _ai_summoner(self, m: Mon, cheb: int, sees: bool) -> None:
        imps = sum(1 for o in self.mons if o.alive and o.kind == "imp")
        lit = (m.x, m.y) in self.visible
        if sees and m.cd == 0 and imps < 4:
            m.cd = 5
            self.say("The Hollow Caller sings out. Imps appear!", C_BAD)
            self._summon_around(m, "imp", 2)
        elif lit and cheb <= 2:
            if not self._step_away(m, self.visible) and cheb <= 1:      # (no further than your light reaches, or they would never aim)
                self._monster_hit(m)
        elif cheb > 6 or not lit:
            self._step_toward(m)

    def _ai_wraith(self, m: Mon, cheb: int, sees: bool) -> None:
        if cheb <= 1:
            self._monster_hit(m, armour=False)
            self.oil = max(0.0, self.oil - 4)
            self.say("The Wraith's touch drinks your lantern oil!", C_BAD)
            self.events.append(("drain",))
            return
        sx = (self.px > m.x) - (self.px < m.x)
        sy = (self.py > m.y) - (self.py < m.y)
        for dx, dy in ((sx, sy), (sx, 0), (0, sy)):
            if (dx or dy) and (m.x + dx, m.y + dy) not in self.mon_at and (m.x + dx, m.y + dy) != (self.px, self.py) \
                    and 0 < m.x + dx < dungeon.W - 1 and 0 < m.y + dy < dungeon.H - 1:
                self._move_mon(m, m.x + dx, m.y + dy)
                return

    def _ai_boss1(self, m: Mon, cheb: int, sees: bool) -> None:
        if m.wind:
            # the telegraphed charge: barrel along the chosen line
            m.wind = False
            dx, dy = m.wdir
            self.events.append(("charge", m))
            for _ in range(5):
                nx, ny = m.x + dx, m.y + dy
                if (nx, ny) == (self.px, self.py):
                    self._monster_hit(m, bonus=3)
                    break
                if not self._can_enter(nx, ny):
                    break
                self._move_mon(m, nx, ny)
            m.cd = 5
            return
        ddx, ddy = self.px - m.x, self.py - m.y
        straight = ddx == 0 or ddy == 0 or abs(ddx) == abs(ddy)
        if cheb > 1:
            m.rear = False
        if cheb <= 1:
            # like the Moss Brute, the Warden raises its axe first: step out of reach to dodge the blow
            if m.rear:
                m.rear = False
                self._monster_hit(m)
            else:
                m.rear = True
                self.say("The Warden raises its axe!", C_WARN)
                self.events.append(("windup", m))
        elif straight and 2 <= cheb <= 7 and m.cd == 0 and dungeon.line_clear(self.floor, m.x, m.y, self.px, self.py):
            m.wind = True
            m.wdir = ((ddx > 0) - (ddx < 0), (ddy > 0) - (ddy < 0))
            self.say("The Warden lowers its horns!", C_WARN)
            self.events.append(("windup", m))
        else:
            self._step_toward(m)

    def _ai_boss2(self, m: Mon, cheb: int, sees: bool) -> None:
        m.flip += 1
        if m.flip % 9 == 0:
            self.oil = max(0.0, self.oil - 12)
            self.say("The Lantern Eater swallows your light!", C_BAD)
            self.events.append(("drain",))
            return
        if cheb > 1:
            m.rear = False
        if cheb <= 1:
            if m.rear:
                m.rear = False
                self._monster_hit(m)
            else:
                m.rear = True
                self.say("The Lantern Eater rears up!", C_WARN)
                self.events.append(("windup", m))
        elif sees and cheb <= 7 and m.cd == 0:
            m.cd = 3
            dmg = self.rng.randint(3, 6)
            self.events.append(("bolt", m.x, m.y, self.px, self.py, (255, 190, 80)))
            taken = self._hurt_player(dmg, data.some(m.kind), armour=False)
            self.say(f"A bolt of fire hits you for {taken}.", C_BAD)
        else:
            self._step_toward(m)

    # ------------------------------------------------------------------ queries for the UI
    def stairs_known(self) -> bool:
        x, y = self.floor.exit
        return bool(self.explored[y * dungeon.W + x])

    def hostile_visible_ids(self) -> set:
        return {m.uid for m in self.mons if m.alive and not m.disguised and (m.x, m.y) in self.visible}
