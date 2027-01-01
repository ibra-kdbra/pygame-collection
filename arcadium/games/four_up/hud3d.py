"""Four Up's interface in the engine window, in UI pixels (1080 tall). Each player stands beside the frame with their own disc, a seat
for every round that has to be won, and a word when it is their turn. The foot is empty while discs are dropped; it only speaks before
the first one and between rounds. After the last round a panel shows how every one of them ended."""

from __future__ import annotations

from ...engine.canvas import Strokes
from ...shell import kit
from ...shell.brand import FONT
from . import art3d
from . import game as rules
from . import logic as L

WHITE, GOLD = (255, 252, 246), (255, 214, 150)
COLOURS = ((206, 44, 40), (172, 214, 190))
BRASS = (255, 206, 110)
CARD = 264.0                                        # how wide a player's name, disc and seats are
UNDER = 108.0                                       # below the panel at the end: its buttons or keys
ROUNDS_SHOWN = 7                                    # as many rounds fit side by side; a match with more draws shows its last ones
RULES = {"Vs CPU": "This CPU makes mistakes, like a person", "Vs CPU Hard": "This CPU looks many moves ahead", "2 Players": "Take turns on this screen"}
SHAPES = {(1, 0): "in a row", (0, 1): "in a column", (1, 1): "on a diagonal", (1, -1): "on a diagonal"}


def shade(a: float = 1.0) -> dict:
    return dict(shadow=(0, 2, 12, (20, 14, 10, int(220 * a))))


def ease(k: float) -> float:
    return 1.0 - (1.0 - min(1.0, max(0.0, k))) ** 3


def many(n: int, what: str) -> str:
    return f"{n} {what}{'' if n == 1 else 's'}"


def shape(lines: list) -> str:
    """How a winning four lies."""
    if len(lines) > 1:
        return "in two directions" if len({shape([line]) for line in lines}) > 1 else "and more"
    (c0, r0), (c1, r1) = lines[0][:2]
    return SHAPES[(c1 - c0, r1 - r0)]


def invitation(device: str) -> tuple[str, list]:
    """How the device in use drops a disc, and its keys."""
    if device == "gamepad":
        return "Line up four to win a round", [("D-pad", "Choose"), ("A", "Drop")]
    if device == "keyboard":
        return "Line up four to win a round", [("Arrows", "Choose"), ("Space", "Drop"), ("1 - 7", "Straight in")]
    return "Touch a column and let go" if device == "touch" else "Click a column to drop your disc", []


def opening(g) -> str:
    """What is at stake in the round that begins."""
    near = [p for p in (0, 1) if g.wins[p] == rules.TO_WIN - 1]
    if len(near) == 2:
        return "The next round decides it"
    if near:
        return f"{g.names[near[0]]} need{'' if g.names[near[0]] == 'You' else 's'} one more round"
    return f"{g.names[g.board.first]} begin{'' if g.names[g.board.first] == 'You' else 's'}"


def heading(g) -> str:
    """How the match is headed."""
    a, b = g.wins
    if g.two_player:
        return f"{g.names[0 if a > b else 1]} wins the match"
    return ("Clean sweep" if b == 0 else "Match won") if a > b else ("So close" if a == rules.TO_WIN - 1 else "Match lost")


def lesson(g) -> tuple[str, int | None, tuple | None]:
    """One true thing to take from the match against the CPU: the words, which round they are about, and the hole they point at."""
    if g.two_player:
        return "", None, None
    found = {}
    for i, r in enumerate(g.told_rounds):
        if r.winner == 1:
            kind, cell = L.turning(r.first, r.columns)
            found[kind] = i, cell                   # (the latest of each kind)
    for kind, words in (("win", "column {c} would have won it for you."), ("block", "a disc in column {c} would have stopped the CPU."),
                        ("opened", "your last disc let the CPU in on top of it."), ("double", "nothing could stop the CPU in the end. Break up its threes early.")):
        if kind in found:
            i, cell = found[kind]
            return f"In round {i + 1} " + words.format(c=cell[0] + 1 if cell else ""), i, cell
    return f"Your quickest round took {many(g.fastest, 'disc')}." if g.fastest else "", None, None


class Hud:
    def __init__(self, view):
        self.view, self.game = view, view.game
        self.waited = self.end_age = 0.0
        self.turn = [0.0, 0.0]                      # how far each player has stepped forward
        self.title, self.tip, self.tip_round, self.tip_cell = "", "", None, None
        self.boards = None, None                    # the rounds as small boards, and where they were laid down

    # ------------------------------------------------------------------ where things are
    def finish(self) -> tuple[str, str]:
        self.title = heading(self.game)
        self.tip, self.tip_round, self.tip_cell = lesson(self.game)
        return self.title, self.tip

    @property
    def ended(self) -> bool:
        return self.game.state == "match_end"

    def cards(self) -> tuple[float, float, float]:
        """Where the two players stand: the left edge of the first, the right edge of the second, and how large they are. They keep
        to the frame in a wide window, and out of the way of the waiting disc in a square one."""
        w, _h = self.view.ui_size
        project = self.view.project
        left = project((-art3d.HALF_W - 0.04, art3d.TOP, 0.0))[0]
        x, y = project((art3d.spot(0, 0)[0] - art3d.DISC, self.view.waiting, 0.0))
        room = (x if y < 190 else w / 2) - 36 - 14
        k = min(1.2, room / CARD)
        at = max(36.0, left - 44 - CARD * k)
        return at, w - at, k

    def panel(self) -> tuple[float, float, float, float]:
        """The panel at the end: x, y, width and height."""
        w, h = self.view.ui_size
        wide, high = min(1280.0, w - 48), 530.0 if w < 1000 else 318.0
        return w / 2 - wide / 2, h - UNDER - high, wide, high

    @property
    def above(self) -> float:
        """How far up trophy notices are at the end, where the panel may be in their way."""
        return 40.0 if self.panel()[0] >= 310 else self.view.ui_size[1] - self.panel()[1] + 20

    def buttons(self) -> dict:
        """What can be clicked or tapped: x, y, width and height."""
        w, h = self.view.ui_size
        device = self.game.input.last_device
        if self.ended:
            return {"again": (w / 2 - 222, h - UNDER + 24, 236.0, 60.0), "results": (w / 2 + 32, h - UNDER + 24, 190.0, 60.0)} if device in ("mouse", "touch") else {}
        return {"pause": (w - 92, h - 92, 64.0, 64.0)} if device == "touch" else {}

    def at(self, pos) -> str | None:
        return next((k for k, (x, y, w, h) in self.buttons().items() if x <= pos[0] <= x + w and y <= pos[1] <= y + h), None)

    # ------------------------------------------------------------------ frame
    def loading(self, gfx, dt: float) -> None:
        self.waited += dt
        a = min(1.0, max(0.0, (self.waited - 0.25) / 0.4))
        w, h = self.view.ui_size
        c = gfx.begin_ui(FONT)
        c.rect(0, 0, w, h, (14, 11, 9))
        c.text(self.game.info.title, w / 2, h * 0.46, 60, kit.alpha(WHITE, a), weight="bold", align="center")
        c.text("Setting out the bench", w / 2, h * 0.46 + 50, 26, kit.alpha((232, 176, 128), 0.85 * a), weight="semibold", align="center")
        c.end()

    def draw(self, gfx, dt: float) -> None:
        g = self.game
        w, h = gfx.ui_size
        for p in (0, 1):
            on = float(self._whose() == p)
            self.turn[p] = on if g.reduced_motion else kit.damp(self.turn[p], on, 14, dt)
        self.end_age = self.end_age + dt if self.ended else 0.0
        c = gfx.begin_ui(FONT)
        if not self.ended:
            c.gradient(0, 0, w, 210, (24, 17, 12, 165), (24, 17, 12, 0))
            self._players(c)
            self._foot(c, w, h)
        elif g.app.top is g:                        # (the results tell it in their own words)
            self._end(c, w, h)
        self._buttons(c)
        c.end()

    def _whose(self) -> int | None:
        """Who stands forward: whose turn it is, whose disc is falling, or who has won the round."""
        g = self.game
        return {"turn": g.board.to_move, "drop": g.board.last_player, "round_end": g.results[-1] if g.results else None}.get(g.state)

    # ------------------------------------------------------------------ who is playing
    def _players(self, c) -> None:
        g = self.game
        left, right, k = self.cards()
        for p in (0, 1):
            on, way = self.turn[p], 1 if p == 0 else -1
            edge, align = (left, "left") if p == 0 else (right, "right")
            a = 0.72 + 0.28 * on
            r = (30 + 4 * on) * k
            x, y = edge + way * 34 * k, 36 + 40 * k
            if on > 0.01:
                c.ring(x, y, r + 5, 3, (*BRASS, int(255 * on)))
            tint = int(150 + 105 * on)
            c.image(self.view.kit.place.token[p], x - r, y - r, 2 * r, 2 * r, color=(tint, tint, tint))
            tx = edge + way * 84 * k
            c.text(g.names[p], tx, 36 + 38 * k, 40 * k, (*WHITE, int(255 * a)), weight="bold", align=align, **shade())
            for i in range(rules.TO_WIN):
                sx, sy, full = tx + way * (10 + 28 * i) * k, 36 + 62 * k, i < self._won(p)
                c.circle(sx, sy, 9.5 * k, (*COLOURS[p], 255) if full else (16, 12, 10, 150), border=1.6, border_color=(255, 244, 226, 235 if full else 130))
                if full:
                    c.circle(sx - 3 * k, sy - 3.4 * k, 2.4 * k, (255, 255, 255, 190))
            said = self._turn_words(p)
            if said and on > 0.05:
                c.text(said, tx, 36 + 103 * k, 25 * max(k, 0.84), (*GOLD, int(255 * on)), weight="bold", align=align, **shade(on))

    def _won(self, p: int) -> int:
        """Rounds won, as far as the beads have come down to the rail."""
        g = self.game
        falling = g.state == "round_end" and g.line and g.results[-1] == p and g.line_t < rules.BEAD
        return g.wins[p] - bool(falling)

    def _turn_words(self, p: int) -> str:
        g = self.game
        if g.state != "turn":
            return ""
        return "Thinking" if not g.two_player and p == 1 else "Your turn"

    # ------------------------------------------------------------------ what is said at the foot
    def _foot(self, c, w: float, h: float) -> None:
        g = self.game
        device = g.input.last_device
        if g.state == "round_end" and g.state_t > (0.0 if g.results[-1] is None else 0.35):
            a = 1.0 if g.reduced_motion else ease((g.state_t - 0.35) / 0.3)
            who = g.results[-1]
            title = "Nobody wins this one" if who is None else "You win the round" if g.names[who] == "You" else f"{g.names[who]} wins the round"
            last = g.told_rounds[-1]
            sub = "The frame is full" if who is None else f"Four {shape(last.lines)}, with {many(last.discs, 'disc')}"
            next_ = "See the match" if g._match_over() else "Next round"
            key = {"gamepad": "A", "keyboard": "Space"}.get(device)
            self._say(c, w, h, title, sub, a, [(key, next_)] if key else [], "" if key else f"{'Tap' if device == 'touch' else 'Click'} to go on", g.state_t > 0.9)
        elif g.round == 1 and not g.started:
            words, keys = invitation(device)
            self._say(c, w, h, words, f"{RULES[g.mode]}. First to {rules.TO_WIN} rounds", 1.0, keys)
        elif g.round > 1 and (g.state == "serve" or (g.state == "turn" and not g.discs and g.state_t < 1.2)):
            a = 1.0 if g.reduced_motion or g.state == "serve" else min(1.0, (1.2 - g.state_t) * 4)
            self._say(c, w, h, f"Round {g.round}", opening(g), a)

    def _say(self, c, w: float, h: float, words: str, sub: str, a: float, keys: list = (), last: str = "", ready: bool = True) -> None:
        """A line, what there is to add, and below them keys or a last word. ``ready``: those can be used already."""
        more = bool(keys or last)
        y = h - (118 if more else 70)
        c.gradient(0, h - 270, w, 270, (20, 14, 10, 0), (20, 14, 10, int(205 * a)))
        room = w - (230 if self.buttons() else 48)                              # (the pause button has the corner)
        c.text(words, w / 2, y, kit.fit_text(c, words, room, 40, "bold", 20), (*WHITE, int(255 * a)), weight="bold", align="center", **shade(a))
        c.text(sub, w / 2, y + 37, kit.fit_text(c, sub, room, 26, "semibold", 16), (*GOLD, int(255 * a)), weight="semibold", align="center", **shade(a))
        if more and ready and a > 0.5:
            if keys:
                self._keys(c, w / 2, y + 58, keys)
            else:
                c.text(last, w / 2, y + 78, 22, (*WHITE, int(225 * a)), weight="semibold", align="center", **shade(a))

    @staticmethod
    def _keys(c, middle: float, y: float, keys: list) -> None:
        wide = [max(c.measure(k, 18, "semibold") + 18, 32) + 34 + c.measure(label, 20) for k, label in keys]
        x = middle - sum(wide) / 2 + 12
        for (k, label), more in zip(keys, wide, strict=True):
            kit.keycap(c, x, y, k, label, size=20, words=kit.TEXT)
            x += more

    def _buttons(self, c) -> None:
        g, icons = self.game, self.view.kit.icons
        a = (self.end_age - 0.6) * 4 if self.ended else 1.0
        if a < 1.0 or (self.ended and g.app.top is not g):
            return
        on = self.at(g.input.mouse_pos) if g.input.last_device == "mouse" else None
        for name, (x, y, w, h) in self.buttons().items():
            c.rect(x, y, w, h, (20, 14, 10, 150), radius=h / 2)
            words, icon = {"again": ("Play again", "restart"), "results": ("Results", "trophy")}.get(name, ("", name))
            kit.pill(c, icons, x, y, w, h, words, icon=icon, primary=name == "again", hover=float(on == name), size=24)

    # ------------------------------------------------------------------ the end
    def _end(self, c, W: float, H: float) -> None:
        """The match, told over the table: how it ended, and every round of it as a small board with its four."""
        g, still = self.game, self.game.reduced_motion
        k = ease((self.end_age - 0.15) / 0.4)
        if k <= 0.0:
            return
        x, y, w, h = self.panel()
        narrow = W < 1000
        c.rect(0, 0, W, H, (14, 10, 8, int(70 * k)))
        c.gradient(0, y - 160, W, H - y + 160, (14, 10, 8, 0), (14, 10, 8, int(205 * k)))
        with c.transform((0, 0 if still else 36 * (1 - k))):
            kit.glass(c, x, y, w, h, radius=26, fill=(24, 18, 14, int(236 * k)), border=(255, 236, 205, int(46 * k)))
            if k < 0.6:
                return
            pad = 28.0 if narrow else 40.0
            left = w - 2 * pad if narrow else 310.0
            c.text(self.title, x + pad, y + 58, kit.fit_text(c, self.title, left, 38, "bold", 22), WHITE, weight="bold")
            self._tally(c, x + pad, y + 138)
            c.text(f"Against the {'hard ' if 'Hard' in g.mode else ''}CPU" if not g.two_player else "First to three rounds", x + pad, y + 182, 22, (*WHITE, 205), weight="semibold")
            if narrow:
                self._rounds(c, x + pad, y + 218, left)
                at = y + h - 72
            else:
                self._rounds(c, x + pad + left + 40, y + 44, w - 2 * pad - left - 40)
                at = y + 224
            for i, line in enumerate(kit.wrap(c, self.tip, left, 22, "medium", 3)):
                c.text(line, x + pad, at + 29 * i, 22, (*GOLD, 240), weight="medium")
        if self.end_age > 0.9 and not self.buttons():
            pad_ = g.input.last_device == "gamepad"
            self._keys(c, W / 2, H - UNDER + 36, [("A", "Play again"), ("Start", "Results")] if pad_ else [("Space", "Play again"), ("Enter", "Results")])

    def _tally(self, c, x: float, y: float) -> None:
        """The rounds of each, beside their discs."""
        place = self.view.kit.place
        for p in (0, 1):
            c.image(place.token[p], x, y - 48, 52, 52)
            x += 66 + c.text(str(self.game.wins[p]), x + 66, y, 72, WHITE if self.game.wins[p] == max(self.game.wins) else (*WHITE, 150), weight="bold")[2] + 34

    def _rounds(self, c, x: float, y: float, w: float) -> None:
        g, still = self.game, self.game.reduced_motion
        every = list(enumerate(g.told_rounds))[-ROUNDS_SHOWN:]
        step = min(210.0, w / max(len(every), 3))
        cell = min(25.0, (step - 20) / L.W)
        if self.boards[1] != (at := (x, y, step, c.scale)):
            self.boards = [Strokes() for _ in every], at
            for n, (i, r) in enumerate(every):
                with c.record(self.boards[0][n]):
                    self._board(c, x + n * step, y, cell, r, self.tip_cell if i == self.tip_round else None)
        for n, (i, r) in enumerate(every):
            k = 1.0 if still else ease((self.end_age - 0.45 - 0.13 * n) / 0.3)
            if k <= 0.0:
                continue
            at, foot = x + n * step, y + L.H * cell + 8
            with c.transform((0, 14 * (1 - k))):
                c.replay(self.boards[0][n])
                who = "Draw" if r.winner is None else g.names[r.winner]
                big = kit.fit_text(c, who, step - 14, 24, "bold", 16)
                c.text(f"Round {i + 1}", at, foot + 26, 19, (*WHITE, int(175 * k)), weight="semibold")
                c.text(who, at, foot + 54, big, (*WHITE, int(255 * k)), weight="bold")
                c.text(many(r.discs, "disc"), at, foot + 80, 19, (*WHITE, int(175 * k)), weight="semibold")

    @staticmethod
    def _board(c, x: float, y: float, cell: float, r, ring) -> None:
        """How one round ended. ``ring``: a hole that is pointed at."""
        def mid(col, row):
            return x + (col + 0.5) * cell, y + (L.H - row - 0.5) * cell
        c.rect(x - 4, y - 4, L.W * cell + 8, L.H * cell + 8, (8, 6, 5, 235), radius=7)
        for col in range(L.W):
            for row in range(L.H):
                p = r.cells[col][row]
                back = r.lines and not any((col, row) in line for line in r.lines)
                c.circle(*mid(col, row), cell * (0.30 if p is None else 0.41), (255, 244, 226, 26) if p is None else (*COLOURS[p], 120 if back else 255))
        for line in r.lines:
            c.line(*mid(*line[0]), *mid(*line[-1]), max(2.0, cell * 0.16), (*BRASS, 255))
        if ring:
            c.ring(*mid(*ring), cell * 0.46, max(1.8, cell * 0.12), (255, 255, 255, 255))
