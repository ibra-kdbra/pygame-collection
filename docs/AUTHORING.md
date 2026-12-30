# Writing a game for Arcadium

Every game is a self-contained package under `arcadium/games/<game_id>/`. The
launcher discovers it automatically; no registry file needs editing.

```
arcadium/games/orbit_dash/
    __init__.py   # INFO metadata + thumbnail(surface, t) — imported at startup, keep it light
    game.py       # the GameScene subclass — imported only when the game is launched
    (more modules if the game is large: levels.py, ai.py, ...)
```

`arcadium/games/orbit_dash` is the reference implementation. Read it first.

## 1. Metadata (`__init__.py`)

```python
from ...gfx import draw, theme
from ..base import GameInfo

def thumbnail(surf, t):
    """Draw an animated preview into `surf` (any size!). `t` is seconds."""
    w, h = surf.get_size()
    ...   # scale everything from w/h; must be cheap (it runs every frame in the launcher)

INFO = GameInfo(
    id="orbit_dash",                 # == folder name, snake_case
    title="Orbit Dash",               # original name — never a trademark
    tagline="Aim, time the gap, dash through the rings.",   # <= 50 chars
    description="2-4 sentences: goal, twist, what makes it fun.",
    category="arcade",                # arcade | action | puzzle | classic | 3d
    entry="game:OrbitDash",           # module:Class inside the package
    controls=[("Space / Click / Tap", "Dash along the aim line"), ("Esc / P", "Pause")],
    color=theme.PINK,                 # the game's accent colour
    thumbnail=thumbnail,
    modes=["Normal", "Hard"],         # optional; each mode keeps its own best score
    old_modes={},                     # renamed modes {"old name": "new name"} so saved bests move over
    post_fx={"bloom": 0.95},          # GPU effects over the category's look, see docs/GPU.md
    score_label="Score",              # e.g. "Time", "Moves", "Wave"
    higher_is_better=True,            # False for times / move counts
    format_score=None,                # e.g. lambda v: f"{v:.1f}s"
    reverse_score_modes=(),           # modes ranked the other way, e.g. ("Time Attack",) in a points game
    format_mode_score=None,           # f(value, mode) -> str when modes show scores differently
    counts_up=True,                   # the results count up to the score; False when it stands for
                                      #   something that is no amount, like a match won 7-2
    music="arcade",                   # menu | arcade | calm | action | retro | space | None
    order=10,                         # sort order inside the category
    replaces="Arc Dash",              # legacy title it replaces (docs only), or None
    year_style="One-tap timing game", # short genre note shown in the launcher
    short_title="",                   # optional shorter name if the title is too long for a card
    daily=True,                       # daily challenge: False = not in the rotation,
                                      #   True = default mode, "Endless" = that mode
    achievements=[                    # 3-5 trophies, see "Trophies" below
        Achievement("first_contact", "First contact", "Collect a target."),
        Achievement("in_rhythm", "In rhythm", "Collect 10 targets in a row."),
        Achievement("hard_nerves", "Hard orbit", "Score 60 in Hard."),
        Achievement("needle", "Eye of the needle", "Bank a +3 thread bonus on one dash.", secret=True),
    ],
)
```

`Achievement` comes from `..base` too.

### GPU effects

When a player turns on GPU effects, every frame goes through bloom, colour
grading and a vignette, with the look set by `post_fx` (see
[GPU.md](GPU.md)). Call `self.shockwave(x, y, strength)` at big moments
(explosions, a boss falling). It is safe to call whether or not the effects
are on. Screen shake becomes a chromatic jolt on its own.

With GPU effects on, scenes drawn with `gfx/three.py` render on the GPU. Keep
using layers and `depth_bias` as usual. Sprites from `add_sprite` are drawn
over the 3D scene, so use them for glows and labels rather than for things
that should hide behind geometry. Build meshes once, not every frame.

### Trophies

Award one from the scene with `self.unlock("first_contact")`. It is safe to call
every frame (only the first call counts), the toast and sound are handled for
you, and `self.unlocked(id)` tells you whether the player already has it.

- Mix them: one a new player earns in the first minute, one or two that need
  skill, one that rewards mastery or an unusual way to play. `secret=True`
  hides the description until it is earned.
- Title: sentence case, no full stop, at most 26 characters. Description: one
  sentence ending in a full stop, at most 72 characters, saying exactly what
  to do ("Clear 10 lines in one run.", not "Get good.").
- Unlock at the moment it happens, not on the results screen, and never for
  something the player cannot see. Every id used in code must be declared in
  `INFO` (a test checks this).

### Daily challenge

Games with `daily` set join the daily rotation: once a day every player gets
the same game, mode and seed. The framework seeds the global `random` module
before your scene is built, so a daily run is reproducible as long as the
game's randomness comes from `random`:

- Use `random.random()`, `random.choice(...)` and friends, or a private
  generator made with `random.Random(random.getrandbits(32))`.
- Never `random.Random()` with no argument, `time.time()` or `id(...)` as a
  seed; those ignore the daily seed (a test fails on `random.Random()`).
- Join only if a run is a fair, self-contained contest: endless, scored, and
  over in a few minutes. Level-based games, versus modes and pure two-player
  games stay out.

## 2. The scene (`game.py`)

```python
from ..base import GameScene

class OrbitDash(GameScene):
    def __init__(self, app, info, mode=None):
        super().__init__(app, info, mode)       # sets up particles, floaters, shake, flash, score
        ...

    def update(self, dt):
        super().update(dt)                      # ALWAYS first: advances fx, results, hitstop
        if self.frozen or self.over:            # skip simulation during hitstop / after death
            return
        ...

    def draw(self, surf):
        ox, oy = self.shake.offset              # apply to world drawing, not to the HUD
        ...
        self.draw_fx(surf)                      # particles + floating text + flash
        self.draw_score(surf)                   # HUD last
```

Provided by `GameScene` (see `arcadium/games/base.py`):

| Member | Purpose |
|---|---|
| `self.app`, `self.input`, `self.audio` | app services |
| `self.mode` | selected mode string or `None` |
| `self.score` | current score (int or float) |
| `self.time` | seconds since the scene started |
| `self.particles` | `emit(...)`, `burst(x, y, color, count, power)`, `sparks(...)`, `trail(...)` |
| `self.floaters.add(x, y, "+10", color, size)` | rising score pop-ups |
| `self.shake.add(0.0..1.0)` / `self.shake.offset` | trauma screen shake (respects settings) |
| `self.flash.trigger(color, strength)` | full-screen flash |
| `self.hitstop(0.05)` / `self.frozen` | freeze-frame on big impacts |
| `self.game_over(score=None, won=False, title=None, subtitle="", stats=[(label, value)], next_action=None, next_label="Next")` | ends the run, saves the best score, shows the results screen. Use `next_action` for "Next level". |
| `self.best` | best score for this mode (or `None`) |
| `self.unlock(id)` / `self.unlocked(id)` | award one of this game's trophies / check whether it is earned |
| `self.daily` | the `DailyChallenge` this run plays, or `None` |
| `self.data` | per-game JSON dict persisted automatically (unlocked levels, options). Call `self.save()` after changing it. JSON types only. |
| `self.restart()` / `self.quit_to_menu()` | flow |
| `pause_actions(self)` | override to add up to two pause-menu entries: `[("Level select", "grid", fn)]` |
| `self.reduced_motion` | honour it: no shake, fewer particles, calmer animation |
| `self.draw_score(surf, value=None, center=(640, 54), size=44, label=None)` | standard score readout |
| `self.draw_best(surf, pos, anchor)` | "BEST 1,234" |
| `self.draw_prompt(surf, "Press Space to start", y)` | pulsing start pill |
| `self.draw_side_panels(surf, field_rect, stats=[(label, value)])` | for portrait games: title + controls left, stats right |

Pause (Esc / P / Start / window focus loss), the pause menu, the how-to-play
screen, restart, results and returning to the launcher are all handled by the
framework. **Do not** implement your own pause menu, game-over screen or quit.
A game that ends simply calls `self.game_over(...)`.

## 3. Input (`self.input`)

```python
inp.tap()                 # click/tap, Space, Enter, Up, pad A — the one-button action
inp.pressed("left")       # this frame. Actions: up down left right confirm back pause
                          #   action (Space/Z/J/pad A)  action2 (X/K/Shift/pad X)  action3 (C/L/pad Y)  restart (R)
inp.held("right")         # while held
inp.nav("down")           # pressed + auto-repeat (menus, grid cursors)
inp.axis()                # (x, y) from WASD/arrows/d-pad/left stick, length <= 1
inp.right_axis()          # right stick (twin-stick aiming)
inp.mouse_pos, inp.clicked(1), inp.mouse_down(1), inp.mouse_up(1), inp.wheel
inp.key_pressed(pygame.K_h), inp.key_held(...)   # raw keys when really needed
inp.last_device           # "keyboard" | "mouse" | "touch" | "gamepad" — adapt hints
inp.touches               # {finger_id: (x, y)} every finger held now (multi-touch)
inp.touches_started, inp.touches_ended   # fingers that went down / up this frame
inp.touch_in(rect), inp.touch_started_in(rect)   # finger id inside rect, or None
inp.seated(1)             # the second player's own gamepad (0: the first one's), or None: .axes and .held
inp.rumble(0.4, 0.2, 90)  # every gamepad; with seat=1 only the second player's
```

The mouse fields follow only the first finger. Use `touches` for twin sticks or
on-screen buttons that must work while another finger is down.

Every game must be playable with **keyboard alone** and with **mouse/touch
alone**. Gamepad works automatically through the actions above.

With several gamepads, everything above hears all of them, which is what a game for one player needs. In a
game for two at once, ask for each player's with `seated`. A seat goes to whoever touches a gamepad first, so
one that only lies there is nobody's. It stays theirs until somebody comes from the menu again, even if the
gamepad is unplugged for a while, and the app pauses the game when that happens to one in use.

## 4. Audio (`self.audio`)

```python
self.audio.play("coin", volume=1.0, pitch=1.0, pan=0.0, cooldown=0.0)
self.audio.note(midi, duration=0.5, wave="pluck")     # musical notes (60 = middle C)
self.audio.define("my_laser", wave="saw", freq=1400, freq_end=200, duration=0.15, volume=0.2)
```

`note()` instruments: `pluck bell marimba keys triangle square saw`.
`define()` takes an `Sfx` spec (`arcadium.core.soundspec`): the renderer turns it into
a finished sound (band-limited oscillators, a warm filter, natural envelopes, a little
room, loudness matched to the library), and pre-renders it in the background so the
first play never hitches. Every sound has a few slightly different takes that play in
turn; `pitch` resamples them.

Music (`music=` in `GameInfo`) is composed in `arcadium/core/music.py`: chord charts,
drum and bass patterns and melodies, rendered a bar at a time while it plays. To add a
song, add a `Song` to `SONGS` and listen with `python tools/audio_report.py OUT --music --wav`.

**Recorded themes and effects.** Every game has a theme of its own, named after it (`music="<game id>"`), and most effects
are built from CC0 recordings. Both are made by the scripts in `tools/audio` and ship in `arcadium/assets/audio`:

- a theme: add a `theme("<game id>", ...)` to `tools/audio/themes.py`, then `python tools/audio/songs.py <game id>`;
- an effect: add it to `tools/audio/more_effects.py`, then `python tools/audio/effects.py <name>`. A recording replaces the
  synthesized sound of the same name at the same loudness, unless a game has defined one of the shared names itself.
  A sound with nothing older to match needs its loudness in `LOUD` (`tools/audio/effects.py`).

A theme has a second layer, which stays low until the scene sets `self.audio.intensity` (0 to 1) for a reason: Neon Highway does
as the speed climbs.

**What is heard when several things sound at once** is decided in `arcadium/core/mix.py`. Every effect has a role: `alarm`,
`reward`, `action`, `routine` or `place`. The role sets how loud it is, how many of its kind may sound together and who
gives way. At most three effects are heard at once, a sound never plays over its own last copy, and sounds that start within
0.05 s of each other count as one moment, of which only the most important is heard. A name that is not listed is an `action`.

To give a game its sounds:

1. List what can happen, and give each event *one* sound. Don't layer several `play()` calls for more weight: make one better sound.
2. Make the set together, from the same few materials, with every pitched sound in the key of the game's theme.
3. Give each name a role in `mix.py`, and a preset in `STAND_IN` if the web version has nothing for it.
4. Menus, panels, settings and level pickers are silent: only the music plays there, and trophies and results are heard. The presets below are for prototypes: a finished game has its own.

The recordings themselves are not in the repository. Unpack VSCO 2 CE to `~/.cache/arcadium-audio-src/vsco`, the FreePats piano and
percussion to `piano` and `synthperc` beside it, and the field recordings listed in `assets/CREDITS.md` to `field`.

Presets: `hover click back toggle tick open error coin pickup score jump flap land
shoot laser hit hurt explode boom powerup lose win whoosh pop blip swap match clear
drop rotate step bounce zap charge heartbeat slice splash engine horn bell`.
Use `pitch` to vary repeated sounds (combo counters rising in pitch feel great).
Use `cooldown` for sounds that could fire every frame, or the `routine` role.

## 5. Drawing toolkit

```python
from ...gfx import draw, icons, theme
from ...gfx.text import draw_vtext, draw_text, draw_paragraph, vtext, measure, fit_vtext
from ...gfx.fx import Backdrop, Starfield
from ...ui import hud                               # keycaps, tile, stat, banner, bar
from ...config import WIDTH, HEIGHT, CENTER        # logical canvas is 1280x720
```

* `draw.round_rect(surf, rect, color, radius, border=0, border_color=None)` — cached AA rounded rect
* `draw.shadow(surf, rect, radius, blur, offset, alpha)` — soft drop shadow
* `draw.glow(surf, pos, radius, color, strength)` — additive radial glow (cheap, cached)
* `draw.circle(surf, color, center, r, width=0)` — anti-aliased; RGBA colours allowed
* `draw.line / polyline / polygon / arc / regular_polygon / star_points`
* `draw.vgradient(size, top, bottom)` / `hgradient` / `radial_gradient` / `gradient_round_rect` — cached surfaces
* `draw.circle_surface(r, color)` — cached disc for many blits
* `draw.vignette(size)`, `draw.dim(surf, alpha)`, `draw.blurred(surf)`
* `draw.cached(key, factory)` — cache your own pre-rendered sprites
* `draw_vtext(surf, text, pos, size, color, anchor="topleft", weight=0.9, shadow=False, alpha=None)` —
  display text in Arcadium Sans, aligned on the cap height (`size` = cap height in px). Text is drawn
  as given (upper and lower case); all-caps strings get a little letter spacing automatically.
  `weight` picks the cut: < 0.85 regular, < 1.02 medium, < 1.13 semibold, else bold.
* `draw_text(surf, text, pos, size, color, anchor, bold, max_width)` — running text (`size` = font px).
* `hud.stat(surf, rect, label, value)`, `hud.tile(surf, rect)`, `hud.banner(surf, text, center, sub=...)`,
  `hud.bar(surf, rect, frac)`, `hud.keycaps(surf, [(key, action), ...], pos)` — standard in-game chrome.
  In side-panel games use `self.side_slot(field, i)` and `self.draw_stat_box(surf, box, label, value)`
  so extra tiles line up with the shared ones.
* `icons.draw_icon(surf, name, center, size, color)` — `play pause back forward close restart home heart
  heart_outline star settings trophy volume mute music fullscreen info help check lock search chevron_* up
  down left right plus minus grid list keyboard gamepad mouse touch timer flag bomb eye sparkle bolt user
  undo bulb shuffle cube puzzle joystick sword dice power`
* `Backdrop(colors=..., grid=True)` animated menu-style background; `Starfield()` for space games.
* `theme`: `BG BG_2 SURFACE SURFACE_2 SURFACE_3 BORDER TEXT TEXT_DIM TEXT_FAINT TEXT_DARK`,
  `LINE` (hairlines), interface `ACCENT` and `FOCUS`, game colours
  `CYAN BLUE VIOLET PINK RED ORANGE AMBER LIME GREEN TEAL WHITE`, `VIBRANT` list,
  `shade(color, f)`, `mix(c1, c2, t)`, radii `RADIUS_S/M/L`.

## 6. Design rules (non-negotiable)

**Look**
- Everything is drawn in code. **No image or font files.** Sound may be synthesized, or recorded:
  see `tools/audio` and `arcadium/core/recorded.py`. Build sprites procedurally
  (shapes, gradients, glows), pre-render them once into cached surfaces.
- Dark backgrounds from the theme, one accent colour per game plus 2-3 supporting colours.
  Never use colour alone to convey state: pair it with shape, icon or text.
- Spacing on a 4 px scale (8, 12, 16, 24, 32, 48). Keep a 32 px safe margin for HUD.
- Text: `draw_vtext` for titles, numbers and labels, `draw_text` for sentences (>= 13 px).
  HUD in consistent places: score top-centre (or side panel), best/level top corners.

**Interface style** (the chrome around the game; the game world can be as colourful as it likes)
- Text is flat: no glows behind letters. Light text (`TEXT`, `TEXT_DIM`, `TEXT_FAINT`) on dark tiles.
- Sentence case for messages, titles and buttons ("Stage clear", "Wave 3", "Play again").
  Capitals only for tiny labels above values ("SCORE", "LIVES"), at 10-11 px cap height.
- HUD tiles: `hud.tile` / `hud.stat` (`SURFACE` at ~90% opacity, `RADIUS_M`, no outline).
  Messages over gameplay go on `hud.banner`. `ACCENT` marks small highlights only.
- Effects support the game, they never fog it: few glows (and small), particle bursts sized to the
  event, flashes soft and short, screen shake for real impacts only.
- Do not draw your own list of controls on screen: the How to play panel has them (and
  `draw_side_panels` lists them quietly in portrait games). At most one quiet hint row
  (`hud.keycaps`) near the start prompt.
- Portrait-style games (vertical scrollers, tall boards) use a centred play field and
  `draw_side_panels` so the 16:9 window is never mostly empty.

**Feel**
- Every action gets feedback within 100 ms: sound + particles/flash/scale pop.
- Start state: show the scene alive with `draw_prompt(...)` until the first input; never a blank wait.
- Entrances ease-out, exits faster than entrances. Hover/press 100-150 ms, panels 200-300 ms.
- Juice in moderation: shake 0.1-0.4 for normal hits, up to 0.8 for death; hitstop 0.03-0.1 s;
  celebrations short. Respect `self.reduced_motion` and the settings automatically used by `shake`.
- Difficulty ramps smoothly; first 10 seconds must be easy and teach the mechanic.
- Provide meaningful end stats (`stats=[...]`, max 4).

**Code**
- Frame-rate independent: every speed is per second and multiplied by `dt`.
- No per-frame allocation of big surfaces; no `pygame.font.Font(...)` in loops; cache shapes.
- Use `random` (see "Daily challenge"), never anything time-seeded. No threads, no files, no network.
- Keep code original. The legacy folders may be read **only to understand the game concept**;
  never copy code, names, text or assets from them.
- Short docstrings and comments in plain English. Comments explain *why*, not *what*.
- `ruff check arcadium` must pass.

## 7. Performance budget

A frame is 16.6 ms and the browser build is ~2-3x slower than desktop. Aim for
**< 5 ms update + draw on desktop**. Typical costs: a 1280x720 blit ≈ 0.3 ms,
an additive glow blit ≈ 0.05-0.2 ms, a cached rounded rect ≈ 0.02 ms,
`pygame.draw.circle` ≈ 0.01 ms. Avoid per-pixel Python loops at runtime.

## 8. Test & review

```bash
python -m pytest tests/test_games.py -k <game_id> -q      # launches every mode with fuzzed input
python tools/qa_shots.py <out_dir> <game_id>               # start / mid / end / pause / help screenshots
ruff check arcadium/games/<game_id>
```

Open the screenshots and review them like a player would: readable, centred,
nothing overlapping, attractive at first glance.

## 9. 3D games (`arcadium/gfx/three.py`)

A small flat-shaded renderer: meshes are lit and projected in Python, sorted
back to front and filled as 2D polygons. It runs unchanged in the browser.
Coordinates: x right, y up, z forward; angles in radians (yaw turns right,
pitch tilts up).

```python
from ...gfx import three as T

cube   = T.box(1, 1, 1, theme.CYAN, top=theme.WHITE)      # build meshes once (in __init__)
ball   = T.sphere(0.5, theme.PINK, detail=1)               # 80 faces; detail=0 -> 20
ground = T.grid_plane(40, 40, 8, 8, c1, c2)                # tiled so sorting works
# also: pyramid, cone, prism/cylinder, plane, extrude(outline_xz, height), merge(...), mesh.transformed(...)

self.r3d = T.Renderer(fog=(theme.BG, 15, 60))              # fog colour, start, end (= far plane)
cam = T.Camera((0, 4, -9), fov=65); cam.look_at((0, 0, 0))

self.r3d.begin(cam)
T.sky(surf, self.r3d, top, horizon, ground=floor_colour, glow=band_colour)
self.r3d.add(ground, layer=0)                              # layer 0 = floor, drawn first
self.r3d.add_shadow((x, 0.01, z), 0.6)                      # blob shadow on the floor
self.r3d.add(cube, pos=(x, y, z), rot=(yaw, pitch, roll), size=1.0, color=None, emissive=False)
self.r3d.add(crate, pos=p, solid=True, depth_bias=0.0)      # sort the whole object by its centre
self.r3d.add_line(a, b, colour, width)
self.r3d.add_sprite(pos, lambda s, x, y, ppu, depth: ...)  # glows/particles sorted with geometry
self.r3d.flush(surf, offset=self.shake.offset)
sx, sy, depth = self.r3d.project(world_point)               # for HUD markers (None if behind)
```

Budget: roughly 150-300 visible faces per frame keeps a scene under ~4 ms.
Prefer few large faces, cull distant objects with fog, build static scenery
with `merge(...)` once, and keep the ground tiled (8x8 to 12x12).
Sorting is per face by default; pass `solid=True` for convex objects that touch
or stack (tower floors, crates, blocks) so each one sorts as a unit, and use
`depth_bias` to settle any remaining ties.

## 10. Tile maps and the level editor

`arcadium/core/tilemap.py` gives platformers and top-down games a shared base:

```python
from ...core.tilemap import TileMap, Body, Camera2D, SOLID, PLATFORM, HAZARD, LADDER, WATER, DECOR

LEVEL = """
..............
.P......C.....
....=====.....
#####..^^..###
"""
m = TileMap.from_ascii(LEVEL, legend={"#": 1, "=": 2, "^": 3}, entities={"P": "start", "C": "coin"},
                       tile=32, kinds={2: PLATFORM, 3: HAZARD})      # unlisted ids are SOLID, 0 is empty
m.set_drawer(draw_tile)              # draw_tile(surf, tile_id, rect, c, r, m) -> chunks are pre-rendered
m.prewarm()                          # render every chunk now (or pass a world rect) so scrolling never hitches
b = Body(x, y, w, h)                 # your physics: set b.vx / b.vy, then
m.move(b, b.vx * dt, b.vy * dt)      # resolves walls/floors/one-way platforms; sets b.on_ground, b.hit_left...
m.touches(b.rect, HAZARD); m.query(rect, kind); m.line_of_sight(a, b); m.find("coin")
cam = Camera2D((WIDTH, HEIGHT), (m.width, m.height)); cam.follow(px, py, dt, lead_x=facing * 80)
m.draw(surf, cam.offset)             # visible chunks only
```

Handcrafted levels are ASCII art in a `levels.py` module. Saved levels are
JSON (`m.to_dict()` / `TileMap.from_dict(data, kinds=..., allowed_tiles=..., allowed_entities=...)`),
which validates everything and raises `LevelError`. Never trust stored data.

**Editor-enabled games** offer modes such as `["Campaign", "Create", "My Levels"]`:

```python
from ...ui.tile_editor import TileEditor, PaletteItem, SlotPicker, minimap

store = self.data.setdefault("levels", {})            # {"slot1": map_dict, ...} saved with self.save()
self.picker = SlotPicker(self.app, store, load_fn, self.open_slot, title="Create", action="Edit",
                         accent=INFO.color, colors={1: (90, 160, 90)}, entity_colors={"coin": theme.AMBER})
self.editor = TileEditor(self.app, tilemap, palette, title="Slot 1", accent=INFO.color,
                         on_test=self.start_test, on_change=self.autosave,
                         draw_entity=draw_entity, validate=lambda m: None if m.find("start") else "Place a start")
```

* `palette` is a list of `PaletteItem(label, tile=id)` or `PaletteItem(label, entity="coin", unique=False)`.
  The sidebar shows twelve items; for more, page them like `JungleEditor` in `jungle_leap/game.py`.
* Call `picker.update/draw` or `editor.update/draw` from the scene's own `update/draw`.
* While play-testing, Esc should return to the editor: override
  `on_pause_request(self) -> bool` on the scene and return True after switching back.
  In normal play return False so the standard pause menu opens.
* Test runs never submit scores (`game_over(..., submit=False)` or just return to the editor).
* Pass `share_id=INFO.id, share_title=INFO.title` to `SlotPicker` to let players share
  levels: C copies the selected slot as a code like `ARC1-rebound-eNrt...` (zlib,
  base64url and a CRC-32, see `arcadium/core/sharecode.py`) and V pastes one into a free
  slot. A pasted code is only data: it goes through the same `load_fn` as a saved level,
  so keep that function strict.
