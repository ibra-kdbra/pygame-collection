"""Word Rescue gameplay: guess the word before the balloons pop.

The rules live here and are the same in both windows. The classic window draws itself below; the engine window's scene
(``view3d``) reads the same state and is told of moments through ``_tell``.
"""

from __future__ import annotations

import math
import random

import pygame

from ...config import HEIGHT, WIDTH
from ...core.input import PAD_A, PAD_DOWN, PAD_LEFT, PAD_RIGHT, PAD_UP, PAD_Y, Input
from ...core.tween import approach, clamp, damp, out_back
from ...gfx import draw, icons, theme
from ...gfx.fx import Backdrop
from ...gfx.text import draw_vtext, measure, vtext
from ...ui import hud
from ..base import GameScene
from . import art, words

ACCENT = theme.ORANGE
BALLOONS = 6                        # most balloons a word can have
MAX_LIVES = 3
# which balloon slots fly when a word allows 6, 5 or 4 wrong guesses
SLOT_SETS = {6: (0, 1, 2, 3, 4, 5), 5: (0, 1, 2, 3, 4), 4: (0, 2, 3, 4)}
PANEL = pygame.Rect(48, 112, 400, 576)
NET_Y = 504                         # local y of the net rim inside the panel
FULL_TOP = 224                      # explorer sprite top with every balloon
LAND_TOP = 322                      # ... and when resting in the net
CX = PANEL.w // 2

ROWS = ["QWERTYUIOP", "ASDFGHJKL", "ZXCVBNM"]
KEY_W, KEY_H, KEY_GAP = 58, 62, 8
KB_CENTER = 856
KB_Y = [404, 474, 544]
HINT_COST = 40
MAX_HINTS = 2                       # hints in hand at most: a word saved without one brings one back
HEAD_START = 2                      # words at the start of a run that come with their first letter
REMEMBERED = 500                    # words met lately, kept in the save so that they come back last
# how a gamepad shakes at each moment: the heavy motor, the light one, and for how long (ms)
RUMBLE = {
    "right": (0.0, 0.28, 45), "wrong": (0.3, 0.0, 55), "spent": (0.0, 0.12, 30), "pop": (0.45, 0.65, 110),
    "land": (0.75, 0.3, 190), "solved": (0.2, 0.5, 320), "hint": (0.0, 0.35, 120), "refused": (0.0, 0.12, 30), "page": (0.12, 0.0, 70),
    "hat": (0.0, 0.15, 40),
}
CLEAN_SHEET = 60                    # points for a word without a wrong letter
SKIP_AFTER = 0.9                    # seconds the end of a run shows before a press goes on to the results
VOWELS, RARE = "AEIOU", "JKQVXZ"
SLOT = [(-60, -18), (0, -42), (60, -18), (-30, 22), (30, 22), (0, -4)]   # balloon offsets around the cluster centre
DRAW_ORDER = [5, 3, 4, 0, 2, 1]


class Balloon:
    __slots__ = ("slot", "alive", "scale", "delay", "pop_t", "phase")

    def __init__(self, slot, delay):
        self.slot = slot
        self.alive = True
        self.scale = 0.0
        self.delay = delay
        self.pop_t = -1.0         # >= 0 while the balloon swells just before it bursts
        self.phase = random.uniform(0, math.tau)


class WordRescue(GameScene):
    @property
    def pausable(self):
        # P is a letter in this game: only Esc opens the pause menu
        keys = self.app.input.pressed_keys
        return not (pygame.K_p in keys and pygame.K_ESCAPE not in keys)

    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)
        self.mode = mode if mode in words.MODES else "Mixed"
        self.view = None                    # the engine window's 3D scene (view3d)
        self.view_size = (WIDTH, HEIGHT)    # pointer coordinates: the classic frame or UI pixels
        self.seed = random.getrandbits(48)
        # a daily brings everybody the same words, whatever they have met before
        self.deal = words.Deal(self.mode, self.seed, self._met() if self.daily is None else ())
        self.lost_here = 0             # words lost since the last one saved
        self.hint_back = False         # a hint came back with the last word
        self.confetti = random.Random(self.seed + 0.5)      # falls by its own chance too
        self.backdrop = Backdrop(colors=(ACCENT, theme.PINK, theme.VIOLET), blob_strength=0.2)
        self.bg = art.scene_background(PANEL.w, PANEL.h, NET_Y)
        self.clouds = [[random.uniform(-60, PANEL.w), y, s, art.cloud(int(w), int(w * 0.34))]
                       for y, s, w in ((90, 9, 120), (200, 6, 150), (150, 12, 96))]
        self.balloon_imgs = [art.balloon(c) for c in art.BALLOON_COLORS]
        self.moods = {m: art.explorer(m) for m in ("neutral", "worried", "scared", "happy", "dizzy")}
        self.post = art.net_post()
        self._keys: dict[tuple, pygame.Surface] = {}
        self._build_layout()
        self.score = 0
        self.score_shown = 0.0
        self.words_solved = 0
        self.lives = MAX_LIVES
        self.streak = 0                # words solved in a row without losing a life
        self.cap = BALLOONS            # wrong guesses this word allows
        self.perfect = 0
        self.perfect_run = 0           # consecutive words solved without a wrong letter
        self.longest = ""              # the longest word saved
        self.best_streak = 0
        self.saved: list = []          # the words saved: (word, whether without a wrong letter)
        self.hints = MAX_HINTS         # in hand
        self.hints_total = 0
        self.guesses = 0
        self.begun = False             # a letter or a hint has been tried
        self.hud_pop = 0.0
        self.sag = 0.0
        self.sag_v = 0.0
        self.landed = False
        self.top_v = FULL_TOP
        self.cursor = [1, 4]           # row, column; row 3 is the hint button
        self.key_press = {}
        self.key_shake = {}
        self.taps: list = []           # where fingers have come down since the last frame, in the keys' pixels
        self._saw_finger = False
        self._echo = False             # this frame's click is only the system's copy of a finger
        self.slot_pop: list[float] = []
        self._new_word(first=True)
        self._make_sounds()
        host = getattr(app, "engine", None)
        if host is not None:
            from . import desk3d
            from .view3d import RescueView

            self.native = True
            self.toast_corner = True        # trophy notices bottom-left, clear of the word and the score
            self.view_size = host.gfx.ui_size
            # the keys are the typewriter's: clicks land where the camera shows them
            self.key_rects = {ch: pygame.FRect(r) for ch, r in desk3d.key_rects().items()}
            self.hint_rect = pygame.FRect(desk3d.hint_rect())
            self.view = RescueView(host, self)
            # bursts and confetti happen in the 3D scene instead
            self.particles.limit = 0

    # ------------------------------------------------------------------ what moments sound and feel like
    def _make_sounds(self) -> None:
        a = self.audio
        from . import sound

        self.snd = sound
        for name, recipe in sound.SHOTS.items():
            a.define(name, recipe)
        a.warm(*sound.SOON, "tick")
        self._loops = sound.loops()
        first = sound.air(self.category)
        a.prepare_loops({k: self._loops[k] for k in sorted(self._loops, key=lambda k: k != first)})     # the first place first
        self._ear = random.Random(self.seed + 0.25)     # what is heard has its own chance, never the words'
        self._air: dict[str, float] = {}                # how loud each place is just now
        self._beat = 0.0                                # and the heart, with one balloon left
        self._far_t = self._ear.uniform(4.0, 9.0)
        self._soon: list = []                           # sounds on their way: [seconds, name, x, volume, pitch]

    def feel(self, kind: str) -> None:
        """Shake the gamepad for a moment."""
        low, high, ms = RUMBLE.get(kind, (0.0, 0.0, 0))
        if ms:
            self.input.rumble(low, high, ms)

    def hear(self, name: str, x: float, volume: float, pitch: float = 1.0, after: float = 0.0) -> None:
        """Play a sound from where it happens (``x`` in the classic window's pixels), now or ``after`` some seconds."""
        if after > 0.0:
            self._soon.append([after, name, x, volume, pitch])
        else:
            self.audio.play(name, volume, pitch=pitch, pan=clamp((x - WIDTH / 2) / (WIDTH / 2), -1.0, 1.0) * 0.45)

    def _sounds(self, dt: float) -> None:
        """The place the book is open at, a heart with one balloon left, something far off now and then, and whatever
        was on its way."""
        a, snd = self.audio, self.snd
        place = self.category if self.view is None else self.view.page
        self._air.setdefault(place, 0.0)
        for name, level in list(self._air.items()):
            here = name == place
            level = self._air[name] = approach(level, 1.0 if here else 0.0, dt * (0.9 if here else 1.4))
            if level > 0.0:
                key = snd.air(name)
                a.loop(key, self._loops[key], snd.BED_LEVEL[name] * level)
            elif not here:
                del self._air[name]
        self._beat = approach(self._beat, 1.0 if self.state == "play" and self.alive == 1 else 0.0, dt * 1.6)
        if self._beat > 0.0:
            a.loop("wr_heart", self._loops["wr_heart"], 0.5 * self._beat, -0.2)
        self._far_t -= dt
        if self._far_t <= 0.0:
            what, least, most = snd.FAR[place]
            self._far_t = self._ear.uniform(least, most)
            name, volume = self._ear.choice(what)
            a.play(name, volume, pitch=self._ear.uniform(0.95, 1.06), pan=self._ear.uniform(-0.75, 0.35))
        for it in self._soon:
            it[0] -= dt
        for _t, name, x, volume, pitch in [it for it in self._soon if it[0] <= 0.0]:
            self.hear(name, x, volume, pitch)
        self._soon = [it for it in self._soon if it[0] > 0.0]

    def exit(self) -> None:
        super().exit()
        self.save()                         # the words met: written now, and not in the middle of a word
        if self.view is not None:
            self.view.release()

    def draw_gpu(self, gfx) -> None:
        """The engine window: the book, the typewriter and the HUD (``view3d``)."""
        self.view_size = gfx.ui_size
        self.view.draw(gfx)

    def _tell(self, kind: str, **kw) -> bool:
        """A moment: the gamepad shakes, and the engine window's scene reacts. False in the classic window, which shows
        its own."""
        self.feel(kind)
        if self.view is None:
            return False
        self.view.event(kind, **kw)
        return True

    # ------------------------------------------------------------------ layout
    def _build_layout(self):
        self.key_rects: dict[str, pygame.Rect] = {}
        for r, row in enumerate(ROWS):
            total = len(row) * KEY_W + (len(row) - 1) * KEY_GAP
            x = KB_CENTER - total // 2
            for ch in row:
                self.key_rects[ch] = pygame.Rect(x, KB_Y[r], KEY_W, KEY_H)
                x += KEY_W + KEY_GAP
        kb_right = KB_CENTER + (10 * KEY_W + 9 * KEY_GAP) // 2
        self.hint_rect = pygame.Rect(kb_right - 280, 316, 280, 48)
        self.mini_rect = pygame.Rect(KB_CENTER - (10 * KEY_W + 9 * KEY_GAP) // 2, 316, 280, 48)

    def _key_img(self, ch, state):
        k = (ch, state)
        img = self._keys.get(k)
        if img is None:
            img = art.key_sprite(ch, state, KEY_W, KEY_H)
            self._keys[k] = img
        return img

    # ------------------------------------------------------------------ words
    def _pick_word(self):
        # difficulty comes from the word itself (uncommon letters, few clues), not from length
        word, category = self.deal.word(self.words_solved, self.lost_here)
        self.data["met"] = [w for w in self._met() if w != word][1 - REMEMBERED:] + [word]
        return word, category

    def _met(self) -> list:
        """The words met in this run and those before it, the latest last."""
        met = self.data.get("met")
        return [w for w in met if isinstance(w, str)] if isinstance(met, list) else []

    def _new_word(self, first=False):
        self.word, self.category = self._pick_word()
        self.letters = [c.upper() for c in self.word]
        self.revealed: set[str] = set()
        self.wrong: set[str] = set()
        self.wrong_count = 0
        self.hints_used = 0
        self.slot_pop = [0.0] * len(self.letters)
        self.slot_delay = [0.0] * len(self.letters)
        self.given = None              # the letter on its way that nobody had to guess
        self.state = "play"
        self.state_t = 0.0
        self.cap = words.balloons_for(self.words_solved)
        self.balloons = [Balloon(i, 0.1 + 0.09 * n) for n, i in enumerate(SLOT_SETS[self.cap])]
        self.landed = False
        self.sag_v = 0.0
        self.sag = 0.0
        self.missed_show = False
        self.target_top = FULL_TOP
        if first:
            self.top_v = FULL_TOP + 40
        self.expression = "neutral"
        self.key_state: dict[str, str] = {}
        if self.words_solved < HEAD_START or self.lost_here:
            self._start_off(quiet=first)
        if not first:
            self.hear("wr_carriage", KB_CENTER, 0.8)
            if self.hint_back:
                self.hear("wr_lamp", self.hint_rect.centerx, 0.4, 1.25, after=0.55)
        self.hint_back = False
        self._tell("word")

    def _start_off(self, quiet: bool) -> None:
        """The first letter is given, for the first words of a run and after one was lost: its tiles come round by
        themselves once the word is up, and its key lights with them."""
        ch = self.letters[0]
        self.revealed.add(ch)
        self.given = ch
        for n, i in enumerate(i for i, c in enumerate(self.letters) if c == ch):
            self.slot_delay[i] = 0.75 + 0.07 * n
            if not quiet:
                self.hear("wr_tile", self._slot_center(i)[0], 0.6, self.snd.rung(1), self.slot_delay[i] + 0.13)

    @property
    def alive(self) -> int:
        return sum(1 for b in self.balloons if b.alive)

    @property
    def hints_left(self) -> int:
        return self.hints

    def worth(self) -> list:
        """What solving this word now would bring, part by part: balloons kept and a clean sheet count most, length
        barely. However many hints a word took, it is worth something."""
        kept = round(180 * self.alive / self.cap)
        hints = HINT_COST * self.hints_used
        word = max(40 + 8 * len(self.word), 30 + hints - kept)
        return [("Word", word), ("Balloons", kept), ("No misses", CLEAN_SHEET if self.wrong_count == 0 else 0),
                ("Streak", 15 * min(self.streak, 10)), ("Level", int(40 * words.target_level(self.words_solved))), ("Hints", -hints)]

    def _value(self) -> int:
        """Points for solving this word now."""
        return 0 if self.state == "lose" else sum(points for _name, points in self.worth())

    def _unrevealed(self) -> list[str]:
        return sorted({c for c in self.letters if c not in self.revealed})

    def can_hint(self) -> bool:
        """A hint is there for the asking: some left, and more than one letter still hidden."""
        return self.state == "play" and self.hints_left > 0 and len(self._unrevealed()) > 1

    # ------------------------------------------------------------------ actions
    def guess(self, ch: str):
        ch = ch.upper()
        if self.state != "play":
            return
        self.begun = True
        if ch in self.revealed or ch in self.wrong:
            self.key_shake[ch] = 0.3
            self.audio.play("tick", 0.4, pitch=0.7, cooldown=0.05)
            self.feel("spent")
            return
        self.guesses += 1
        self.key_press[ch] = 1.0
        x = self.key_rects[ch].centerx
        if ch in self.letters:
            self.hear("wr_key", x, 0.75, 0.94 + 0.02 * (ord(ch) * 5 % 7))        # no two keys strike quite alike
            self._reveal(ch)
        else:
            self.hear("wr_clunk", x, 0.85)
            self._miss(ch)

    def _slot_geometry(self):
        n = len(self.letters)
        slot_w = min(60, int((700 - 10 * (n - 1)) / n))
        total = n * slot_w + (n - 1) * 10
        x0 = KB_CENTER - total // 2
        return slot_w, x0

    def _slot_center(self, i):
        slot_w, x0 = self._slot_geometry()
        return x0 + i * (slot_w + 10) + slot_w / 2, 252

    def _reveal(self, ch, hinted=False):
        self.revealed.add(ch)
        self.key_state[ch] = "ok"
        n = 0
        for i, c in enumerate(self.letters):
            if c == ch:
                self.slot_pop[i] = 0.0
                self.slot_delay[i] = 0.07 * n
                n += 1
                x, y = self._slot_center(i)
                self.particles.burst(x, y, theme.GREEN, 10, 0.5)
                # each tile knocks as it comes round, a step higher for every letter found
                self.hear("wr_tile", x, 0.8, self.snd.rung(len(self.revealed) + n - 1), self.slot_delay[i] + 0.13)
        self._tell("right", letter=ch, hinted=hinted)
        if not self._unrevealed():
            self._word_solved()
        elif not hinted:
            self.expression = "neutral" if self.alive > 2 else "worried"

    def _miss(self, ch):
        self.wrong.add(ch)
        self.key_state[ch] = "bad"
        self.key_shake[ch] = 0.45
        self.wrong_count += 1
        if self.wrong_count >= self.cap:
            self.state = "popping"        # the last balloon is bursting: no more input until the fall starts
        alive = [b for b in self.balloons if b.alive and b.pop_t < 0]
        b = random.choice(alive)
        b.pop_t = 0.0
        self.hear("wr_squeak", PANEL.x + CX, 0.6, self._ear.uniform(0.9, 1.12))
        self._tell("wrong", letter=ch, slot=b.slot)
        self.shake.add(0.12)

    def _pop(self, b: Balloon):
        """The balloon bursts: particles, ring, scraps and a drop of the whole rig."""
        b.alive = False
        self._tell("pop", slot=b.slot)
        x, y = self._balloon_pos(b)
        color = art.BALLOON_COLORS[b.slot]
        self.particles.burst(x + PANEL.x, y + PANEL.y, color, 14, 1.0, colors=[color, theme.WHITE, theme.shade(color, 1.4)])
        self.particles.emit(x + PANEL.x, y + PANEL.y, 1, color, speed=(0, 0), life=(0.35, 0.35), size=(14, 14), end_size=3.2,
                            kind="ring", drag=0)
        self.particles.emit(x + PANEL.x, y + PANEL.y, 5, color, speed=(60, 180), life=(0.8, 1.3), size=(3, 6), gravity=520,
                            drag=1.5, kind="square", spin=(-400, 400))
        self.hear("wr_pop", x + PANEL.x, 0.95, self._ear.uniform(0.9, 1.1))
        if self.state == "play":
            self.hear("wr_creak", PANEL.x + CX, 0.8, self._ear.uniform(0.9, 1.1), 0.12)
        self.shake.add(0.2)
        self.hud_pop = 0.6
        left = self.alive
        if self.state != "win":
            self.target_top = FULL_TOP + (LAND_TOP - FULL_TOP) * (self.cap - left) / self.cap
            self.top_v -= 8              # a little jolt makes the pop feel like a loss of lift
            self.expression = "scared" if left <= 1 else "worried" if left <= 3 else "neutral"
        if left == 0:
            self._word_lost()

    def _word_lost(self):
        self.state = "lose"
        self.state_t = 0.0
        self.expression = "scared"
        self.lives -= 1
        self.lost_here += 1
        self.streak = 0
        self.perfect_run = 0
        self.hear("wr_fall", PANEL.x + CX, 0.7)
        if not self._tell("lost") and self.lives > 0:
            # popped above the word (the hint cost uses the same band): below it they would cross the underlines
            self.floaters.add(KB_CENTER, 208, "Life lost", theme.RED, 18, 1.6, 0)
            self.floaters.add(360, 100, "-1 life", theme.RED, 16, 1.6, 8)

    def _land(self):
        self.landed = True
        self.sag_v = 360.0
        self.expression = "dizzy"
        self._tell("land")
        px = PANEL.x + CX
        self.particles.emit(px, PANEL.y + NET_Y - 10, 14, (230, 220, 255), speed=(40, 160), angle=(190, 350), life=(0.4, 0.8),
                            size=(2, 4), drag=3)
        self.hear("wr_net", px, 0.95)
        self.hear("wr_lost", px, 0.7, after=0.5)
        hidden = [i for i, c in enumerate(self.letters) if c not in self.revealed]
        for n, i in enumerate(hidden):                  # the letters nobody found turn round, one by one
            self.hear("wr_blank", self._slot_center(i)[0], 0.6, 1.0 - 0.03 * min(n, 9), 0.13 + 0.05 * n)
        self.shake.add(0.3)

    def _word_solved(self):
        self.state = "win"
        self.state_t = 0.0
        self.expression = "happy"
        parts = [(name, points) for name, points in self.worth() if points]
        gain = self._value()
        self.score += gain
        self.hud_pop = 1.0
        self.words_solved += 1
        self.lost_here = 0
        if not self.hints_used and self.hints < MAX_HINTS:
            self.hints += 1
            self.hint_back = True
        self.streak += 1
        self.best_streak = max(self.best_streak, self.streak)
        self.longest = max(self.longest, self.word, key=len)
        self.saved.append((self.word, self.wrong_count == 0))
        self.unlock("first_word")
        if self.words_solved >= 8:
            self.unlock("streak_8")
        won_back = False
        if self.wrong_count == 0:
            self.perfect += 1
            self.perfect_run += 1
            self.unlock("no_misses")
            if self.perfect_run >= 3:
                self.unlock("perfect_3")
            if self.lives < MAX_LIVES:
                self.lives += 1
                won_back = True
        else:
            self.perfect_run = 0
        self.target_top = FULL_TOP - 34
        n = len(self.letters)
        for i in range(n):
            x, y = self._slot_center(i)
            self.particles.sparks(x, y - 10, theme.AMBER, 6, direction=270, spread=70)
        if not self._tell("solved", gain=gain, parts=parts, won_back=won_back):
            self.floaters.add(KB_CENTER, 207, f"+{gain}", theme.AMBER, 22, 1.3, 0)
            if won_back:
                self.floaters.add(360, 100, "+1 life", theme.GREEN, 16, 1.6, 8)
        self.particles.burst(PANEL.x + CX, PANEL.y + 190, theme.AMBER, 18, 1.2, colors=theme.VIBRANT)
        self.flash.trigger(theme.AMBER, 0.1)
        self.hear("wr_solved", KB_CENTER, 0.85, after=0.2 + max(self.slot_delay))         # once the last tile is round
        if won_back:
            self.hear("wr_life", PANEL.x + CX, 0.7, after=0.95)

    def ending(self) -> tuple[str, str]:
        """How near a lost word was, and a word on how to do better."""
        hidden = self._unrevealed()
        title = {1: "One letter short", 2: "So close"}.get(len(hidden), "Out of balloons" if self.lives > 0 else "Out of lives")
        if self.hints_left and len(hidden) > 1:
            return title, "You still had two hints." if self.hints_left == 2 else "You still had a hint."
        if any(c in VOWELS for c in hidden):
            return title, "Try the vowels first."
        rare = next((c for c in hidden if c in RARE), None)
        if rare:
            return title, f"It hid a rare letter: {rare}."
        return title, "Picture the whole word before the last letter." if len(hidden) == 1 else "Start with E, A, R, I, O and T."

    def _end_run(self):
        self.state = "over"
        self.missed_show = True
        title, tip = self.ending()
        stats = [("Words", self.words_solved), ("Perfect", self.perfect), ("Best streak", self.best_streak),
                 ("Longest", self.longest.capitalize() or "-")]
        self.game_over(self.score, title=title, subtitle=f"The word was {self.word.upper()}. {tip}", stats=stats,
                       delay=0.6 if self.view is None else 1.4)         # the engine window looks back on the run first

    def use_hint(self):
        if not self.can_hint():
            self.audio.play("error", 0.3, pitch=1.3, cooldown=0.1)
            self._tell("refused", why="One letter left: this one is yours" if self.hints_left else "No hints left: save a word without one")
            return
        letter = random.Random(f"{self.seed} {self.word} {self.hints_used}").choice(self._unrevealed())
        self.begun = True
        self.hints_used += 1
        self.hints -= 1
        self.hints_total += 1
        index = self.letters.index(letter)
        x, y = self._slot_center(index)
        if not self._tell("hint", letter=letter, index=index, cost=HINT_COST):
            # above the letters: below them the figure would drift across the underlines
            self.floaters.add(x, y - 34, f"-{HINT_COST}", theme.TEXT_DIM, 18, 0.9, 16)
        self.particles.sparks(x, y, theme.AMBER, 8, direction=270, spread=80)
        self.hear("wr_lamp", self.hint_rect.centerx, 0.75)
        self.hud_pop = 0.5
        self._reveal(letter, hinted=True)

    # ------------------------------------------------------------------ geometry of the rig
    def _balloon_pos(self, b: Balloon):
        """Position of a balloon (panel-local) with the shared sway applied."""
        sway = 0.0 if self.reduced_motion else math.sin(self.time * 0.9) * 0.07
        kx, ky = self._knot()
        ox, oy = SLOT[b.slot]
        bob = 0.0 if self.reduced_motion else 3.0
        ox += math.sin(self.time * 1.5 + b.phase) * bob
        oy += math.cos(self.time * 1.2 + b.phase) * bob
        c, s = math.cos(sway), math.sin(sway)
        return kx + ox * c - (oy - 84) * s, ky + ox * s + (oy - 84) * c

    def _knot(self):
        sway = 0.0 if self.reduced_motion else math.sin(self.time * 0.7) * 7
        return CX + sway, self.top_v - 14

    # ------------------------------------------------------------------ input
    def handle(self, e):
        """Every finger types, however many are down; the mouse press the system makes of the first one is not needed then."""
        if e.type == pygame.FINGERDOWN:
            self._saw_finger = True
            w, h = self.view_size
            self.taps.append(Input.finger_pos(e) if self.view is None else self.view.pick((e.x * w, e.y * h)))
        elif e.type == pygame.MOUSEBUTTONDOWN and getattr(e, "touch", False) and self._saw_finger:
            self._echo = True

    def resume(self):
        self.taps.clear()

    @property
    def pointer(self) -> tuple[float, float]:
        """Where the pointer is, in the pixels the keys' areas are in."""
        p = self.input.mouse_pos
        return p if self.view is None else self.view.pick(p)

    def hovered(self) -> str | None:
        """The key under the pointer: a letter, or "hint"."""
        if self.input.last_device != "mouse" or self.state != "play":
            return None
        p = self.pointer
        return self._key_at(p) or ("hint" if self.hint_rect.collidepoint(p) else None)

    def focused(self) -> str | None:
        """The key chosen with the arrows or the D-pad: a letter, or "hint"."""
        if self.input.last_device not in ("keyboard", "gamepad") or self.state != "play":
            return None
        r, c = self.cursor
        return "hint" if r == 3 else ROWS[r][c]

    def _key_at(self, p):
        for ch, r in self.key_rects.items():
            if r.collidepoint(p):
                return ch
        return None

    def _move_cursor(self, dr, dc):
        r, c = self.cursor
        if r == 3:
            if dr < 0:
                self.cursor = [2, 3]
            return
        if dc:
            n = len(ROWS[r])
            c = (c + dc) % n
        if dr:
            nr = max(0, r + dr)
            if nr > 2:
                self.cursor = [3, 0]
                self.audio.play("hover", 0.5, cooldown=0.04)
                return
            c = min(len(ROWS[nr]) - 1, c)
            r = nr
        self.cursor = [r, c]
        self.audio.play("hover", 0.5, cooldown=0.04)

    def _handle_input(self):
        inp = self.input
        taps, self.taps = self.taps, []
        if inp.clicked(1) and not self._echo:
            taps.append(self.pointer)
        self._echo = False
        if inp.consumed:
            return
        if self.view is not None and any(self.view.hud.on_pause(self.view.pick_ui(*p)) for p in taps):
            self.app.auto_pause()
            return
        if self.state != "play":
            return
        for k in range(pygame.K_a, pygame.K_z + 1):
            if inp.key_pressed(k):
                self.guess(chr(k))
        pad = inp.pressed_pad
        for key, pad_btn, dr, dc in ((pygame.K_LEFT, PAD_LEFT, 0, -1), (pygame.K_RIGHT, PAD_RIGHT, 0, 1),
                                     (pygame.K_UP, PAD_UP, -1, 0), (pygame.K_DOWN, PAD_DOWN, 1, 0)):
            if inp.key_pressed(key) or pad_btn in pad:
                self._move_cursor(dr, dc)
        if inp.key_pressed(pygame.K_TAB) or PAD_Y in pad:
            self.use_hint()
        if inp.key_pressed(pygame.K_RETURN) or inp.key_pressed(pygame.K_SPACE) or PAD_A in pad:
            r, c = self.cursor
            if r == 3:
                self.use_hint()
            else:
                self.guess(ROWS[r][c])
        for p in taps:
            self._press(p)

    def _press(self, p) -> None:
        """A click or a finger at ``p``, in the pixels the keys' areas are in."""
        ch = self._key_at(p)
        if self.view is not None:
            self.view.hud.tap(self.view.pick_ui(*p))
        if ch:
            for r, row in enumerate(ROWS):
                if ch in row:
                    self.cursor = [r, row.index(ch)]
            self.guess(ch)
        elif self.hint_rect.collidepoint(p):
            self.use_hint()

    def _seen_enough(self) -> bool:
        """In the engine window a press skips the last look back at the run, once there has been time to read it."""
        if self.view is None or self.lives > 0 or self.view.hud.end_t < SKIP_AFTER or not self.input.any_pressed():
            return False
        self.input.consume()
        if not self.over:
            self._end_run()
        self._results_delay = 0.0
        return True

    # ------------------------------------------------------------------ frame
    def update(self, dt):
        super().update(dt)
        self.backdrop.update(dt)
        if self.view is not None and not self.view.loaded:
            self.taps.clear()
            return                          # the desk is still being laid: nothing moves until it shows
        self.state_t += dt
        self._sounds(dt)
        if self._seen_enough():
            return
        self._handle_input()
        for c in self.clouds:
            c[0] += c[2] * dt
            if c[0] > PANEL.w + 20:
                c[0] = -c[3].get_width()
        # balloons: spawn growth and pop swell
        for b in self.balloons:
            if not b.alive:
                continue
            if b.delay > 0:
                b.delay -= dt
            elif b.scale < 1:
                b.scale = min(1.0, b.scale + dt * 4.0)
            if b.pop_t >= 0:
                b.pop_t += dt
                if b.pop_t > 0.09:
                    self._pop(b)
        if self.given and self.slot_delay[0] <= 0:
            self.key_state[self.given] = "ok"
            self.given = None
        for i in range(len(self.slot_pop)):
            if self.slot_delay[i] > 0:
                self.slot_delay[i] -= dt
            elif self.slot_pop[i] < 1:
                self.slot_pop[i] = min(1.0, self.slot_pop[i] + dt / 0.35)
        for d in (self.key_press, self.key_shake):
            for k in list(d):
                d[k] = max(0.0, d[k] - dt * (4 if d is self.key_press else 1))
                if d[k] <= 0:
                    del d[k]
        # explorer height follows the balloons
        if self.state == "lose":
            if not self.landed:
                self.top_v = approach(self.top_v, LAND_TOP, (30 + 50 * min(1.0, self.state_t / 0.8)) * dt)
                if self.top_v >= LAND_TOP:
                    self._land()
            else:
                self.top_v = LAND_TOP + self.sag * 0.7
                if self.state_t > (2.6 if self.lives > 0 else 3.2) and self.state == "lose":
                    if self.lives > 0:
                        self._new_word()
                    else:
                        self._end_run()
        elif self.state == "win":
            self.top_v = damp(self.top_v, self.target_top, 5, dt)
            if self.state_t > 1.5:
                self._new_word()
        else:
            self.top_v = damp(self.top_v, self.target_top, 4, dt)
        # net spring
        target = 6.0 if self.landed else 0.0
        self.sag_v += (-110 * (self.sag - target) - 5.5 * self.sag_v) * dt
        self.sag += self.sag_v * dt
        self.hud_pop = damp(self.hud_pop, 0.0, 6, dt)
        self.score_shown = damp(self.score_shown, self.score, 8, dt)
        if self.view is None and self.state == "win" and not self.reduced_motion and self.confetti.random() < dt * 14:
            self.particles.emit(self.confetti.randint(PANEL.x + 40, PANEL.right - 40), PANEL.y + 30, 2, theme.AMBER,
                                speed=(20, 90), angle=(60, 120), life=(1.0, 1.6), size=(3, 5), gravity=240, drag=0.6,
                                kind="square", spin=(-300, 300), colors=theme.VIBRANT)

    # ------------------------------------------------------------------ drawing
    def draw(self, surf):
        self.backdrop.draw(surf, motion=not self.reduced_motion)
        ox, oy = self.shake.offset
        self._draw_scene(surf, ox, oy)
        self._draw_word(surf)
        self._draw_hint_row(surf)
        self._draw_keyboard(surf)
        self.draw_fx(surf)
        self._draw_hud(surf)

    # -- scene -----------------------------------------------------------------
    def _draw_net(self, surf, base):
        """Two posts with a sagging mesh between them."""
        bx, by = base
        left, right = 64, PANEL.w - 64
        rim_y = NET_Y - 36
        sag = max(-10.0, min(46.0, self.sag + (10 if self.landed else 0)))
        n = 11
        top = []
        low = []
        for i in range(n + 1):
            t = i / n
            s = math.sin(math.pi * t)
            x = left + (right - left) * t
            top.append((bx + x, by + rim_y + sag * 0.35 * s))
            low.append((bx + left + 26 + (right - left - 52) * t, by + rim_y + 44 + sag * s))
        mesh = (236, 232, 255)
        for a, b in zip(top, low, strict=False):
            pygame.draw.aaline(surf, mesh, a, b)
        for a, b in zip(top[:-1], low[1:], strict=False):
            pygame.draw.aaline(surf, (170, 164, 214), a, b)
        for k in (0.34, 0.67):
            pts = [(top[i][0] + (low[i][0] - top[i][0]) * k, top[i][1] + (low[i][1] - top[i][1]) * k) for i in range(n + 1)]
            pygame.draw.aalines(surf, (200, 196, 240), False, pts)
        pygame.draw.aalines(surf, theme.WHITE, False, top)
        pygame.draw.aalines(surf, (214, 210, 246), False, low)
        for x in (left, right):
            surf.blit(self.post, (bx + x - 7, by + rim_y - 8))
            pygame.draw.rect(surf, (214, 210, 246), (bx + x - 7 + 4, by + rim_y + 44, 6, NET_Y - rim_y - 30), border_radius=3)

    def _draw_scene(self, surf, ox, oy):
        px, py = PANEL.x + ox, PANEL.y + oy
        draw.shadow(surf, PANEL.move(ox, oy), 22, 26, (0, 10), 150)
        surf.blit(self.bg, (px, py))
        prev_clip = surf.get_clip()
        surf.set_clip(PANEL.move(ox, oy))      # clouds and balloons never leave the window
        for x, y, _s, img in self.clouds:
            surf.blit(img, (px + x, py + y))
        base = (px, py)
        self._draw_net(surf, base)
        kx, ky = self._knot()
        # strings first, then balloons, so balloons overlap the lines
        alive = [b for b in self.balloons if b.alive]
        for b in alive:
            bxp, byp = self._balloon_pos(b)
            sc = out_back(clamp(b.scale)) if b.pop_t < 0 else 1.0
            sc = max(0.01, sc)
            pygame.draw.aaline(surf, (240, 236, 255), (px + bxp, py + byp + 36 * sc), (px + kx, py + ky))
        if alive:
            pygame.draw.circle(surf, (255, 214, 110), (px + kx, py + ky), 4)
        for b in sorted(self.balloons, key=lambda b: DRAW_ORDER.index(b.slot)):
            if not b.alive:
                continue
            bxp, byp = self._balloon_pos(b)
            sc = out_back(clamp(b.scale))
            if b.pop_t >= 0:
                sc *= 1 + 0.28 * min(1.0, b.pop_t / 0.09)
            img = self.balloon_imgs[b.slot]
            if abs(sc - 1) > 0.02:
                w = max(2, int(img.get_width() * sc))
                h = max(2, int(img.get_height() * sc))
                img = pygame.transform.smoothscale(img, (w, h))
            surf.blit(img, img.get_rect(center=(px + bxp, py + byp)))
            if b.pop_t >= 0:
                pygame.draw.circle(surf, theme.WHITE, (px + bxp - 14, py + byp - 18), 3)
        self._draw_explorer(surf, px, py, kx, ky, bool(alive))
        surf.set_clip(prev_clip)

    def _draw_explorer(self, surf, px, py, kx, ky, holding):
        k = art.ES
        top = self.top_v
        ex = kx - 50 * k if holding else CX - 50 * k
        sprite = self.moods[self.expression]
        sx0 = px + ex
        sy0 = py + top
        # legs: swing gently, kick when scared, stand still in the net
        scared = self.expression == "scared"
        swing = 0 if self.reduced_motion else math.sin(self.time * (5.0 if scared else 1.6)) * (0.45 if scared else 0.22)
        if self.landed:
            swing = 0.0
        for side, hx in ((-1, 44), (1, 56)):
            ang = swing * side
            hip = (sx0 + hx * k, sy0 + 108 * k)
            foot = (hip[0] + math.sin(ang) * 26 * k, hip[1] + math.cos(ang) * 26 * k)
            draw.line(surf, art.PANTS, hip, foot, 8)
            pygame.draw.ellipse(surf, art.BOOT, (foot[0] - 8 + side * 2, foot[1] - 3, 17, 10))
        surf.blit(sprite, (sx0, sy0))
        for side, hx in ((-1, 33), (1, 67)):
            sh = (sx0 + hx * k, sy0 + 74 * k)
            if holding:
                hand = (sx0 + (50 + side * 44) * k, sy0 + 40 * k)
                draw.line(surf, (236, 232, 255), hand, (px + kx, py + ky), 2)
            else:
                lift = -16 if self.expression == "dizzy" else 14
                hand = (sh[0] + side * 22 * k, sh[1] + lift * k)
            draw.line(surf, art.SHIRT, sh, hand, 9)
            pygame.draw.circle(surf, art.SKIN, hand, 6)

    # -- word ------------------------------------------------------------------
    def _draw_word(self, surf):
        # category + length pill
        label = f"{words.LABELS[self.category]}  /  {len(self.letters)} letters"
        w = measure(label, 14, 1.1) + 44
        pill = pygame.Rect(0, 0, w, 32)
        pill.center = (KB_CENTER, 176)
        hud.tile(surf, pill)
        icons.draw_icon(surf, "sparkle", (pill.x + 20, pill.centery), 15, theme.TEXT_DIM)
        draw_vtext(surf, label, (pill.x + 34, pill.centery), 14, theme.TEXT, anchor="midleft", weight=1.1)
        slot_w, x0 = self._slot_geometry()
        show_all = self.state in ("lose", "over")
        revealing_all = self.landed or self.state == "over"
        for i, ch in enumerate(self.letters):
            cx = x0 + i * (slot_w + 10) + slot_w / 2
            cy = 252
            known = ch in self.revealed
            bar = pygame.Rect(0, 0, slot_w, 6)
            bar.center = (cx, cy + 36)
            if known:
                draw.round_rect(surf, bar, theme.GREEN, 3)
            elif show_all and revealing_all:
                draw.round_rect(surf, bar, ACCENT, 3)
            else:
                draw.round_rect(surf, bar, theme.SURFACE_3, 3)
            if known or (show_all and revealing_all):
                color = theme.TEXT if known else ACCENT
                p = self.slot_pop[i] if known else 1.0
                if p <= 0 and self.slot_delay[i] > 0:
                    continue
                img = vtext(ch, 46, color, 1.25)
                k = out_back(clamp(p))
                if k < 0.98 or k > 1.02:
                    img = pygame.transform.smoothscale(img, (max(2, int(img.get_width() * (0.4 + 0.6 * k))),
                                                              max(2, int(img.get_height() * (0.4 + 0.6 * k)))))
                surf.blit(img, img.get_rect(center=(cx, cy)))
                if known and p < 1:
                    draw.glow(surf, (cx, cy), 36, theme.GREEN, 0.35 * (1 - p))

    def _draw_hint_row(self, surf):
        # balloon tally: filled = flying, outlined with a cross = popped
        r = self.mini_rect
        draw_vtext(surf, "BALLOONS", (r.x, r.y + 6), 10, theme.TEXT_FAINT, weight=1.05)
        for i, b in enumerate(sorted(self.balloons, key=lambda b: b.slot)):
            cx, cy = r.x + 12 + i * 30, r.y + 34
            if b.alive:
                pygame.draw.circle(surf, art.BALLOON_COLORS[b.slot], (cx, cy), 10)
                pygame.draw.circle(surf, theme.mix(art.BALLOON_COLORS[b.slot], theme.WHITE, 0.6), (cx - 3, cy - 3), 3)
            else:
                draw.circle(surf, theme.TEXT_FAINT, (cx, cy), 10, 2)
                icons.draw_icon(surf, "close", (cx, cy), 10, theme.TEXT_FAINT, 2.4)
        # hint button
        h = self.hint_rect
        enabled = self.can_hint()
        hov = h.collidepoint(self.input.mouse_pos) and self.input.last_device == "mouse" and enabled
        focus = self.cursor[0] == 3 and self.input.last_device in ("keyboard", "gamepad")
        bg = theme.mix(theme.SURFACE_2, theme.SURFACE_3, 0.6 if hov else 0.0)
        draw.round_rect(surf, h, bg, theme.RADIUS_M)
        col = theme.TEXT if enabled else theme.TEXT_FAINT
        icons.draw_icon(surf, "bulb", (h.x + 26, h.centery), 22, col)
        draw_vtext(surf, "Hint", (h.x + 50, h.centery), 15, theme.TEXT if enabled else theme.TEXT_FAINT, anchor="midleft",
                   weight=1.1)
        left = self.hints
        for i in range(MAX_HINTS):
            draw.circle(surf, theme.TEXT_DIM if i < left else theme.SURFACE, (h.x + 134 + i * 16, h.centery), 5)
        draw_vtext(surf, f"-{HINT_COST}", (h.x + 178, h.centery), 12, theme.TEXT_DIM, anchor="midleft", weight=1.1)
        kw = measure("TAB", 10, 1.05) + 14
        kr = pygame.Rect(0, 0, kw, 22)
        kr.midright = (h.right - 12, h.centery)
        draw.round_rect(surf, kr, theme.SURFACE, 6)
        draw_vtext(surf, "TAB", kr.center, 10, theme.TEXT_DIM, anchor="center", weight=1.05)
        if focus:
            draw.outline_rect(surf, h.inflate(6, 6), theme.FOCUS, 17, 2)

    def _draw_keyboard(self, surf):
        inp = self.input
        show_cursor = inp.last_device in ("keyboard", "gamepad") and self.state == "play"
        hover = self._key_at(inp.mouse_pos) if inp.last_device in ("mouse", "touch") else None
        for ch, rect in self.key_rects.items():
            state = self.key_state.get(ch, "idle")
            img = self._key_img(ch, state)
            r = rect.copy()
            press = self.key_press.get(ch, 0.0)
            if ch == hover and state == "idle":
                r.y -= 3
            if self.key_shake.get(ch):
                r.x += int(math.sin(self.key_shake[ch] * 60) * 4 * min(1.0, self.key_shake[ch] / 0.3))
            if press > 0.01:
                s = 1 - 0.1 * press
                scaled = pygame.transform.smoothscale(img, (int(KEY_W * s), int(KEY_H * s)))
                surf.blit(scaled, scaled.get_rect(center=r.center))
            else:
                surf.blit(img, r)
            if ch == hover and state == "idle":
                draw.outline_rect(surf, r.inflate(4, 4), (*theme.FOCUS, 150), 14, 2)
        if show_cursor and self.cursor[0] < 3:
            ch = ROWS[self.cursor[0]][self.cursor[1]]
            r = self.key_rects[ch]
            pulse = 0.5 + 0.5 * math.sin(self.time * 6)
            draw.outline_rect(surf, r.inflate(8, 8), (*theme.FOCUS, int(190 + 65 * pulse)), 16, 2)

    # -- HUD -------------------------------------------------------------------
    def _chip(self, surf, center, label, value, w=170):
        rect = pygame.Rect(0, 0, w, 66)
        rect.center = center
        hud.stat(surf, rect, label, value, size=22)
        return rect

    def _draw_hud(self, surf):
        self._chip(surf, (170, 52), "Words", str(self.words_solved))
        lives = self._chip(surf, (360, 52), "Lives", None)
        for i in range(MAX_LIVES):
            on = i < self.lives
            icons.draw_icon(surf, "heart" if on else "heart_outline", (lives.centerx + (i - 1) * 34, lives.y + 43), 22,
                            theme.RED if on else theme.TEXT_FAINT)
        self._chip(surf, (WIDTH - 360, 52), "Level", words.level_label(self.words_solved))
        self._chip(surf, (WIDTH - 170, 52), "This word", f"{self._value():,}")
        draw_vtext(surf, f"{int(round(self.score_shown)):,}", (WIDTH // 2, 46), 38 + int(5 * self.hud_pop), theme.TEXT,
                   anchor="center", weight=1.2, shadow=True)
        draw_vtext(surf, "SCORE", (WIDTH // 2, 82), 10, theme.TEXT_FAINT, anchor="center", weight=1.05)
        self.draw_best(surf, (WIDTH - 32, 96), anchor="topright")
        if self.guesses == 0 and self.words_solved == 0:
            txt, icon = "Guess the hidden word", "help"
        elif self.streak >= 2:
            txt, icon = f"Streak x{self.streak}", "bolt"
        else:
            txt, icon = f"Word {self.words_solved + 1}", "star"
        w = measure(txt, 14, 1.1) + 58
        rect = pygame.Rect(0, 0, w, 30)
        rect.center = (WIDTH // 2, 106)
        hot = self.streak >= 2
        hud.tile(surf, rect)
        icons.draw_icon(surf, icon, (rect.x + 20, rect.centery), 16, theme.ACCENT if hot else theme.TEXT_DIM)
        draw_vtext(surf, txt, (rect.x + 36, rect.centery), 14, theme.TEXT, anchor="midleft", weight=1.1)
