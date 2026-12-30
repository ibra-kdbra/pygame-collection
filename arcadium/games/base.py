"""Game metadata, discovery and the ``GameScene`` base class.

Adding a game
-------------
Create ``arcadium/games/<game_id>/__init__.py`` that defines ``INFO`` (a
:class:`GameInfo`) and put the scene in ``game.py``. The launcher finds it
automatically. See ``docs/AUTHORING.md`` for the full guide.
"""

from __future__ import annotations

import importlib
import pkgutil
from collections.abc import Callable
from dataclasses import dataclass, field

import pygame

from ..config import HEIGHT, WIDTH
from ..core.scene import Scene
from ..gfx import draw, theme
from ..gfx.fx import Flash, Shake
from ..gfx.particles import FloatingText, Particles
from ..gfx.text import draw_paragraph, draw_text, draw_vtext, fit_vtext


@dataclass(frozen=True)
class Achievement:
    """A trophy a game can award with ``self.unlock(id)``.

    Titles are short and sentence case; the description says exactly what to do.
    ``secret`` trophies show as "Hidden" until earned.
    """

    id: str
    title: str
    description: str
    secret: bool = False


@dataclass
class GameInfo:
    id: str
    title: str
    tagline: str
    description: str
    category: str                       # arcade | action | puzzle | classic | 3d
    entry: str                          # "module:Class" relative to the game package, e.g. "game:OrbitDash"
    controls: list = field(default_factory=list)   # [("Space / Click", "Dash"), ...]
    color: tuple = theme.CYAN
    thumbnail: Callable | None = None   # f(surface, time) draws an animated preview
    modes: list = field(default_factory=list)      # e.g. ["Easy", "Normal", "Hard"]
    default_mode: int = 0
    score_label: str = "Score"
    higher_is_better: bool = True
    reverse_score_modes: tuple = ()      # modes ranked the other way round, e.g. a time trial in a points game
    format_score: Callable | None = None  # f(value) -> str
    format_mode_score: Callable | None = None  # f(value, mode) -> str; used instead of format_score when set
    counts_up: bool = True               # the results count up to the score; not to one that stands for something else, like 7-2
    music: str | None = "arcade"
    order: int = 100
    replaces: str | None = None          # legacy game this title replaces (docs only)
    year_style: str = ""                 # genre/era note shown in the launcher
    short_title: str = ""                # optional shorter name for small launcher cards
    achievements: list = field(default_factory=list)   # [Achievement(...), ...]
    daily: bool | str = False            # daily challenge: False = not in the rotation, True = default mode,
                                         # or the mode name to play
    old_modes: dict = field(default_factory=dict)  # renamed modes {"old name": "new name"}: saved bests move over
    post_fx: dict = field(default_factory=dict)    # GPU effect settings over the category's, see gfx/gpu.py
    package: str = ""

    @property
    def card_title(self) -> str:
        return self.short_title or self.title

    def load_scene(self):
        mod_name, _, cls_name = self.entry.partition(":")
        module = importlib.import_module(f"{self.package}.{mod_name}")
        return getattr(module, cls_name)

    def achievement(self, ach_id: str) -> Achievement | None:
        for a in self.achievements:
            if a.id == ach_id:
                return a
        return None

    @property
    def daily_mode(self) -> str | None:
        """The mode the daily challenge plays (None for a game without modes)."""
        if isinstance(self.daily, str):
            return self.daily
        return self.modes[self.default_mode] if self.modes else None

    def ranks_higher(self, mode: str | None = None) -> bool:
        """Whether a bigger score is better in ``mode``."""
        return self.higher_is_better != (mode in self.reverse_score_modes)

    def fmt(self, value, mode: str | None = None) -> str:
        if value is None:
            return "—"
        if self.format_mode_score:
            return self.format_mode_score(value, mode)
        if self.format_score:
            return self.format_score(value)
        if isinstance(value, float) and not value.is_integer():
            return f"{value:,.1f}"
        return f"{int(value):,}"


_REGISTRY: list[GameInfo] | None = None


def discover() -> list[GameInfo]:
    """Import every game package's metadata (cheap: gameplay code loads lazily)."""
    global _REGISTRY
    if _REGISTRY is not None:
        return _REGISTRY
    from .. import games as pkg

    found: list[GameInfo] = []
    for mod in pkgutil.iter_modules(pkg.__path__):
        if not mod.ispkg or mod.name.startswith("_"):
            continue
        try:
            module = importlib.import_module(f"{pkg.__name__}.{mod.name}")
        except Exception as exc:  # a broken game must never take down the launcher
            print(f"[arcadium] skipped game '{mod.name}': {exc!r}")
            continue
        info = getattr(module, "INFO", None)
        if isinstance(info, GameInfo):
            info.package = module.__name__
            found.append(info)
    order = {c: i for i, c in enumerate(theme.CATEGORY_ORDER)}
    found.sort(key=lambda g: (order.get(g.category, 99), g.order, g.title))
    _REGISTRY = found
    return found


def by_id(game_id: str) -> GameInfo | None:
    for g in discover():
        if g.id == game_id:
            return g
    return None


class GameScene(Scene):
    """Base class for every game.

    Provides particles, floating text, screen shake, flash, score saving and
    the standard results / pause flow. Subclasses must call
    ``super().update(dt)`` so those systems advance.
    """

    pausable = True
    instead: dict = {}               # shared sound -> what this game plays in its place, None for nothing

    def __init__(self, app, info: GameInfo, mode: str | None = None):
        super().__init__(app)
        self.info = info
        self.mode = mode
        self.music = info.music
        self.particles = Particles(density=app.settings["particles"])
        self.floaters = FloatingText()
        self.shake = Shake(strength=app.settings.shake)
        self.flash = Flash()
        self.score = 0
        self.over = False
        self._results: dict | None = None
        self._results_delay = 0.0
        self.play_time = 0.0
        self._freeze = 0.0
        self.daily = getattr(app, "starting_daily", None)      # the DailyChallenge when this run is today's challenge

    # Not in ``__init__``: a run that is started again is made before the finished one leaves.
    def enter(self) -> None:
        super().enter()
        self.app.audio.instead = self.instead

    def exit(self) -> None:
        super().exit()
        self.app.audio.instead = {}

    # ------------------------------------------------------------------ persistence
    @property
    def data(self) -> dict:
        """Per-game save dict (unlocked levels, options...). JSON values only."""
        return self.app.storage.game_data(self.info.id)

    def save(self) -> None:
        self.app.storage.mark_dirty()

    def unlock(self, ach_id: str) -> bool:
        """Award one of this game's trophies. Safe to call every frame; returns True the first time."""
        return self.app.progress.unlock(self.info, ach_id)

    def unlocked(self, ach_id: str) -> bool:
        return self.app.progress.has(self.info.id, ach_id)

    @property
    def best(self):
        return self.app.storage.best(self.info.id, self.mode)

    @property
    def reduced_motion(self) -> bool:
        return bool(self.app.settings["reduced_motion"])

    def shockwave(self, x: float, y: float, strength: float = 1.0) -> None:
        """A ripple through the picture from (x, y), when GPU effects are on (otherwise nothing)."""
        gpu = getattr(self.app, "gpu", None)
        if gpu is not None and not self.reduced_motion:
            ox, oy = self.shake.offset
            gpu.shockwave(x + ox, y + oy, strength)

    # ------------------------------------------------------------------ flow
    def game_over(self, score=None, *, won: bool = False, title: str | None = None, subtitle: str = "",
                  stats: list | None = None, delay: float = 0.9, next_action: Callable | None = None,
                  next_label: str = "Next", submit: bool = True) -> None:
        """End the run and show the results screen after ``delay`` seconds."""
        if self.over:
            return
        self.over = True
        score = self.score if score is None else score
        new_best = False
        if submit:
            new_best = self.app.storage.submit(self.info.id, score, self.mode, self.info.ranks_higher(self.mode))
        self.app.progress.run_finished(self, score, new_best, submitted=submit)
        self._results = dict(score=score, won=won, title=title or ("Victory" if won else "Game over"),
                             subtitle=subtitle, stats=stats or [], new_best=new_best,
                             best=self.app.storage.best(self.info.id, self.mode), next_action=next_action,
                             next_label=next_label)
        self._results_delay = delay

    def restart(self) -> None:
        self.app.launch(self.info, self.mode, replace=True, daily=self.daily)

    def quit_to_menu(self) -> None:
        self.app.back_to_hub()

    def pause_actions(self) -> list:
        """Extra pause-menu entries as ``(label, icon_name, callback)``; at most two are shown."""
        return []

    # ------------------------------------------------------------------ game feel
    def hitstop(self, seconds: float = 0.05) -> None:
        """Freeze gameplay for a few frames on a big impact (sells the hit)."""
        if not self.reduced_motion:
            self._freeze = max(self._freeze, seconds)

    @property
    def frozen(self) -> bool:
        """True during a hitstop: subclasses should skip simulation this frame."""
        return self._freeze > 0

    # ------------------------------------------------------------------ frame
    def update(self, dt: float) -> None:
        if self._freeze > 0:
            self._freeze -= dt
        super().update(dt)
        if not self.over:
            self.play_time += dt
        self.particles.update(dt)
        self.floaters.update(dt)
        self.shake.update(dt)
        self.flash.update(dt)
        if self._results is not None:
            self._results_delay -= dt
            if self._results_delay <= 0:
                from ..hub.routes import results_screen

                results, self._results = self._results, None
                self.app.push(results_screen(self.app, self, **results))

    def draw_fx(self, surf: pygame.Surface, offset=(0, 0)) -> None:
        """Particles, floating text and flash. Call at the end of ``draw``."""
        self.particles.draw(surf, offset)
        self.floaters.draw(surf, offset)
        self.flash.draw(surf)

    # ------------------------------------------------------------------ HUD helpers
    def draw_score(self, surf, value=None, center=(WIDTH // 2, 54), size=44, label: str | None = None,
                   color=theme.TEXT, glow=None) -> None:
        """Big centred score. ``glow`` is accepted for older call sites and ignored."""
        value = self.score if value is None else value
        draw_vtext(surf, self.info.fmt(value, self.mode), center, size, color, anchor="center", weight=1.2,
                   shadow=True)
        if label:
            draw_vtext(surf, label.upper(), (center[0], center[1] + size * 0.62 + 12), 10, theme.TEXT_DIM,
                       anchor="center", weight=1.05)

    def draw_best(self, surf, pos=(WIDTH - 28, 28), anchor="topright") -> None:
        best = self.best
        if best is not None:
            draw_vtext(surf, f"Best  {self.info.fmt(best, self.mode)}", pos, 14, theme.TEXT_DIM, anchor=anchor,
                       weight=1.05)

    def draw_prompt(self, surf, txt="Press Space or click to start", y=HEIGHT - 110, color=theme.TEXT) -> None:
        """Gently pulsing "press to start" pill."""
        import math

        from ..gfx.text import measure

        a = 0.72 + 0.28 * (0.5 + 0.5 * math.sin(self.time * 3.2))
        w = measure(txt, 14, 1.05) + 44
        rect = pygame.Rect(0, 0, w, 42)
        rect.center = (WIDTH // 2, y)
        draw.round_rect(surf, rect, (*theme.SURFACE_2, int(235 * a)), 21)
        draw_vtext(surf, txt, rect.center, 14, color, anchor="center", weight=1.05, alpha=int(255 * a))

    def side_slot(self, field: pygame.Rect, index: int) -> pygame.Rect:
        """Rect of the ``index``-th stat box in the right-hand panel (see :meth:`draw_side_panels`)."""
        right = pygame.Rect(field.right, 0, WIDTH - field.right, HEIGHT)
        box = pygame.Rect(0, 0, right.w - 70, 74)
        box.midtop = (right.centerx, 70 + 86 * index)
        return box

    def draw_stat_box(self, surf, box: pygame.Rect, label: str, value=None, color=theme.TEXT, size: float = 24
                      ) -> None:
        """One stat tile: a small caps label over a value. Leave ``value`` out to draw your own content."""
        from ..ui.hud import stat

        stat(surf, box, label, value, color, size)

    def draw_side_panels(self, surf, field: pygame.Rect, stats: list | None = None) -> None:
        """For portrait games: title, tagline and controls on the left, stats on the right."""
        left = pygame.Rect(0, 0, field.x, HEIGHT)
        if left.w < 160:
            return
        x = left.x + 32
        inner = left.w - 64
        title, tsize = fit_vtext(self.info.title, 22, inner, min_size=14, weight=1.2)
        draw_vtext(surf, title, (x, 58), tsize, theme.TEXT, weight=1.2)
        used = draw_paragraph(surf, self.info.tagline, (x, 92, inner, 64), 14, theme.TEXT_DIM, line_height=1.4,
                              max_lines=3)
        y = 92 + used + 26
        controls = self.info.controls[:7]
        if controls:
            draw_vtext(surf, "CONTROLS", (x, y), 10, theme.TEXT_FAINT, weight=1.05)
            y += 24
        for i, (key, action) in enumerate(controls):
            if i:
                pygame.draw.line(surf, theme.LINE, (x, y - 7), (x + inner, y - 7))
            draw_text(surf, action, (x, y), 13, theme.TEXT_DIM, max_width=inner)
            ktxt, ksize = fit_vtext(key, 11, inner - 16, min_size=9, weight=1.05)
            kw = measure_key(ktxt, ksize)
            chip = pygame.Rect(x, y + 21, kw, 20)
            draw.round_rect(surf, chip, theme.SURFACE_2, 5)
            draw_vtext(surf, ktxt, chip.center, ksize, theme.TEXT, anchor="center", weight=1.05)
            y += 56
        rows = [(self.info.score_label, self.info.fmt(self.score, self.mode))]
        if self.best is not None:
            rows.append(("Best", self.info.fmt(self.best, self.mode)))
        rows += stats or []
        for i, (label, value) in enumerate(rows):
            self.draw_stat_box(surf, self.side_slot(field, i), label, value)


def measure_key(text: str, size: float) -> int:
    from ..gfx.text import measure

    return measure(text, size, 1.05) + 14
