<div align="center">

# Arcadium

**A collection of original arcade, action, puzzle, classic and 3D games in one polished launcher.**
Written in Python with pygame-ce. Runs on Windows, macOS and Linux, and in the browser.

![Arcadium launcher](docs/media/launcher.png)

</div>

## Play

**In the browser:** <https://ibra-kdbra.github.io/pygame-collection/>. This is the classic version,
frozen at commit bcb1a42. Arcadium is moving to its own OpenGL engine for Windows and Linux
desktops; see [docs/ENGINE.md](docs/ENGINE.md) for the roadmap.

**On your computer** (Python 3.10 or newer):

```bash
git clone https://github.com/ibra-kdbra/pygame-collection.git
cd pygame-collection
pip install -e .            # installs pygame-ce, numpy and moderngl
arcadium                    # or: python -m arcadium   /   python main.py
```

On a computer with OpenGL 4.3 or newer (any graphics card or integrated GPU from
roughly 2013 on), Arcadium opens in its own engine: the new launcher at your
screen's full resolution, with every game running inside it. Without OpenGL 4.3
it falls back to the classic 1280x720 window, and `--classic` (or
`ARCADIUM_ENGINE=0`) chooses that window on purpose.

Games are being remade for the engine one at a time. **Neon Highway** is the
first: a 3D night drive through four stages (Sunset Strip, Neon Downtown,
Harbour Fog and Dawn Run), with wet roads that mirror the city, rain, real
lights and traffic, a new HUD and a continuous engine sound. Try it with
`arcadium --game neon_highway`. How it was made, phase by phase:
[docs/remakes/neon-highway.md](docs/remakes/neon-highway.md).

**Hyperdrive** is the second: a ship racing down an endless glowing grid
through five worlds (Neon Dusk, Emerald Void, Solar Flare, Ice Storm and
Violet Abyss), with hazards drawn as dark glass outlined in light, a jump
between worlds every thirty seconds, a drive note that climbs with speed and a
new HUD. Try it with `arcadium --game hyperdrive`. How it was made:
[docs/remakes/hyperdrive.md](docs/remakes/hyperdrive.md).

**Dune Runner** is the third: a fox running across the dunes through a moving
day, from dawn to a moonlit night. It has a posed low-poly fox, sinkholes cut into
the sand, wind and crickets that follow the hour, and a course checked to always
leave a way through. Try it with `arcadium --game dune_runner`. How it was made:
[docs/remakes/dune-runner.md](docs/remakes/dune-runner.md).

**Spectre Hunter** is the fourth: a lantern blaster against a haunted town, over
six places from a rainy street to a moonlit roof, with two bosses and an endless
night. It has a posed hunter and spectres, sound for each place, a stage menu with
the places alive behind it, and maps checked to have nothing out of reach. Try it
with `arcadium --game spectre_hunter`. How it was made:
[docs/remakes/spectre-hunter.md](docs/remakes/spectre-hunter.md).

**Word Rescue** is the fifth: a pop-up storybook, a wooden explorer on six balloons, and
a typewriter for a keyboard. Each word has a page of the book in one of six places, each
with its own sound. It has 1,431 words, in an order from easy to hard that was measured.
Try it with `arcadium --game word_rescue`. How it was made:
[docs/remakes/word-rescue.md](docs/remakes/word-rescue.md).

**Lantern Maze** is the sixth: vaults, cellars and flooded cisterns, all lit by the brass
lantern in your hand. A map inks itself as you explore, the portal can be found by its hum,
and the oil burns faster the deeper you go, at a pace that was measured. Try it with
`arcadium --game lantern_maze`. How it was made:
[docs/remakes/lantern-maze.md](docs/remakes/lantern-maze.md).

**Marble Garden** is the seventh: five formal gardens hanging above the clouds, with a glass marble
to roll through them and holes you can see right through. You hear what the marble rolls
on, and each garden has an air of its own. A brass stopwatch shows how long your stars are
still within reach, at a mark that was measured for each course. Try it with
`arcadium --game marble_tilt`. How it was made:
[docs/remakes/marble-garden.md](docs/remakes/marble-garden.md).

**Skyline Stack** is the eighth: a tower of glass with lit rooms behind every window, built from a
wet city square up through the clouds to the edge of space. Every height has a sound of its
own, and you hear the slab go by just when it is time to let go. When a run is over, the
finished tower shows how it went, floor by floor. Try it with
`arcadium --game skyline_stack`. How it was made:
[docs/remakes/skyline-stack.md](docs/remakes/skyline-stack.md).

**Tumble Block** is the ninth, and the last of the 3D games: a block of amber in a golden case,
rolled along the tops of old pillars that stand in four lakes. Floors give under its weight, and
fish, frogs and swallows live round the pillars. Every move is a stone on the way to three
stars, and the panel at the end shows where you left the shortest way. The 24 levels come in an
order that was measured. Try it with `arcadium --game block_roll`. How it was made:
[docs/remakes/tumble-block.md](docs/remakes/tumble-block.md).

**Neon Arena** is the tenth, and the first of the flat games to become 3D: enemies made of real
neon tubes, over a net of glowing wire in a yard full of old signs. Every wave you clear lights
another letter, and every fifth one leads on to another part of the yard. When a run is over, a
panel shows how your multiplier climbed and what each lost ship cost. How hard it gets was
measured with made-up players. Try it with `arcadium --game neon_arena`. How it was made:
[docs/remakes/neon-arena.md](docs/remakes/neon-arena.md).

**Ember Depths** is the eleventh: a dungeon of ten floors in four realms, seen from above by the
light of the one lantern you carry. The light reaches as far as your oil lasts, and you never see
what you have not found. Every realm sounds of its own stone and water, and the lantern swings as
you walk. When a run is over, a panel shows the way you went and what took your health. How hard
it is was measured with made-up players. Try it with `arcadium --game depths`. How it was made:
[docs/remakes/ember-depths.md](docs/remakes/ember-depths.md).

**Hex Pulse** is the twelfth: rings close in on the beat and you fall through five places, from a
lacquer hall to a marble floor above the clouds. There is no music: the places themselves keep time.
How hard it gets was measured with made-up players. Try it with `arcadium --game hex_pulse`. How it was made:
[docs/remakes/hex-pulse.md](docs/remakes/hex-pulse.md).

**Astro Drift** is the thirteenth: real rocks with crystals inside, broken open in one hard sun, far
above worlds with rings, ice, fire and storms, which the graphics card works out for every pixel.
Fire has a body, and a blow bends the picture. The next rocks rise out of the dark, and after every
third wave you fly on to another world. Your old radio picks up what goes on down there, and you
can see it too: an ore train, ice that cracks, rays that sing. Nothing lies over the field, a dial
shows how risky a jump is, and when a run is over you see the way you flew. How hard it is was
measured with made-up players. Try it with `arcadium --game astro_drift`. How it was made:
[docs/remakes/astro-drift.md](docs/remakes/astro-drift.md).

**Paddle Duel**: tables of lacquer and brass in a grand hotel, a ball of glass
that lights them, and a clockwork gentleman across from you. Every opponent has a room and a table of
their own, and a lost ball drops into the trough and is thrown back. The ball rings a step higher
with every hit and sends light through the inlays, the hotel around you is awake, and its cat watches
the match. In a long rally the lamps go down, and the last ball of a match falls in slow motion. At
the end you get a photograph and the match point by point, and how high you win counts. A good shot
is worth it: how hard your opponents are was measured with made-up players. Two people can have a
gamepad each. Try it with `arcadium --game paddle_duel`. How it was made:
[docs/remakes/paddle-duel.md](docs/remakes/paddle-duel.md).

**Gem Cascade** has been remade too: real cut stones on a *salsabil*, the leaning fountain wall of an
old Damascus courtyard. Water carries the stones down, and two glass columns fill and empty with your
level and your time. You hear water and stone, no song, and at the end every swap of your run is told
as a bar. The daily challenge gives everybody the same stones. Try it with
`arcadium --game gem_cascade`. How it was made:
[docs/remakes/gem-cascade.md](docs/remakes/gem-cascade.md).

**Blockfall** is another: cut gems that you set into a tall dark window, and the light of dawn,
noon, dusk and the stars that shines through them into the hall. A full row lets its light go, and
every thirty lines that light brings the next hour with it. Every hall has its own sounds and somebody
who comes by now and then. With the mouse or a finger you can drag a piece, turn it with a tap and drop
it with a flick, and at the end you see your run row by row. Made-up players measured it, and the game
learns how long you hold a key. Try it with `arcadium --game blockfall`. How it was made:
[docs/remakes/blockfall.md](docs/remakes/blockfall.md).

**Four Up** has been remade too: glazed discs dropped into a wooden frame on a potter's bench, with the
sun coming through its holes. At the end every round of the match is shown again, with one thing to learn
from it. Try it with `arcadium --game four_up`. How it was made:
[docs/remakes/four-up.md](docs/remakes/four-up.md).

**Bubble Pop** is being remade now: soap bubbles with flowers in them, hanging in the hot room of an old
bathhouse while the sun comes through the coloured glass in its dome. The game itself still looks as before.
Try the new picture, with the real game in it, with `python tools/demos/bubble_pop_target.py`. The plan:
[docs/remakes/bubble-pop.md](docs/remakes/bubble-pop.md).

**Serpent** is being remade now: the glasshouse of a botanical garden after the
last visitor has gone, and a serpent with shimmering scales that comes out from under the leaves to look
for fruit. Every mode has a house and a serpent of its own, and all three already run on the engine. Its
own sounds and the final interface are still to come. Try it with `arcadium --game serpent`. The plan:
[docs/remakes/serpent.md](docs/remakes/serpent.md).

Jump straight into a game with `arcadium --game orbit_dash`, list all games with
`arcadium --list`, start muted with `--no-audio`. F11 switches fullscreen and
F12 saves a screenshot at full resolution.

Checking a build on real hardware: [docs/LOCAL_TESTING.md](docs/LOCAL_TESTING.md)
has the test plan, the engine demos (`tools/demos/`) and an automatic tour of
every game (`tools/engine_tour.py`).

## What's inside

![Every game in the collection](docs/media/games.jpg)

<!-- games:start -->
| Game | Category | What it is |
|---|---|---|
| **Orbit Dash** | Arcade | Aim, time the gap, dash through the rings. |
| **Flip Lane** | Arcade | Swap two tethered orbs between lanes. |
| **Rush Hour** | Arcade | Weave through traffic. Honk to clear. |
| **Wall Weaver** | Arcade | Weave through sliding walls. |
| **Pulse Runner** | Arcade | Every obstacle lands on the beat. |
| **Ring Drift** | Arcade | Ride the ring, match the shapes. |
| **Spin Cycle** | Arcade | Steer the spinning tip through the lines. |
| **Key Rush** | Arcade | Tap the tiles, play the tune. |
| **Tile Rush** | Arcade | Hop, grab, never look back. |
| **Astro Drift** | Arcade | Glide, turn and shoot rocks that split apart. |
| **Neon Arena** | Arcade | Twin-stick shooter on a grid that bends. |
| **Flutter** | Arcade | Flap through the lit gates. |
| **Dune Runner** | Arcade | Sprint a fox across the endless dunes. |
| **Grove Quest** | Action | Mend a sick forest, one room at a time. |
| **Jungle Leap** | Action | Vault gaps, swing up vines and find the hidden gems. |
| **Sky Ace** | Action | Shoot down waves and bosses. |
| **Ember Depths** | Action | Ten floors down, one failing flame. |
| **Rebound** | Action | Roll, bounce and spring through ring-gated levels. |
| **Spectre Hunter** | Action | Run, jump and light up a haunted night. |
| **Blockfall** | Puzzle | Stack glossy gems and clear the lines. |
| **Pair Up** | Puzzle | Flip, remember and match every pair. |
| **Gem Cascade** | Puzzle | Swap gems, chain cascades, forge special jewels. |
| **Tile Slide** | Puzzle | Slide the tiles to restore the picture. |
| **Word Rescue** | Puzzle | Guess the word before the balloons pop. |
| **Bubble Pop** | Puzzle | Bank shots and pop the hanging clusters. |
| **Noughts & Crosses** | Classic | Best of five on a classic grid, or go ultimate. |
| **Dots & Boxes** | Classic | Close boxes, keep the turn, outscore your rival. |
| **Paddle Duel** | Classic | Rally, spin and race to seven. |
| **Hand Duel** | Classic | First to five. The CPU learns how you play. |
| **Patience** | Classic | The classic card game, dealt fair. |
| **Four Up** | Classic | Drop discs, line up four, win the match. |
| **Lantern Maze** | 3D | Walk the dark halls before your lantern dies. |
| **Skyline Stack** | 3D | Stack the slabs. Slice what overhangs. |
| **Hex Pulse** | 3D | Five places, one beat. Be in the gap. |
| **Hyperdrive** | 3D | Race a neon grid and weave through the fog. |
| **Neon Highway** | 3D | Race the clock through a synthwave sunset. |
| **Tumble Block** | 3D | Tip the block home across floating tiles. |
| **Marble Garden** | 3D | Tilt the garden, roll the marble home. |
<!-- games:end -->

The full catalogue with modes and controls is in [docs/GAMES.md](docs/GAMES.md).

## Highlights

- **One launcher for everything.** Every game has its own picture and its own light, which comes on when you choose it, with search, favourites,
  per-mode best scores, play time and a consistent pause / results / how-to-play flow.
- **A daily challenge.** One game, one mode and one seed a day, the same for every
  player, with today's best, a streak and a 14-day history. Press F5 in the launcher.
- **Trophies and a profile.** Every game has its own trophies, plus collection-wide ones
  for exploring, streaks and personal bests. Press F4 for the trophies, and open the menu
  (Esc) for play time, most-played games and recent bests.
- **Every input works everywhere.** Keyboard, mouse, touch and gamepads (Xbox,
  PlayStation, Switch layouts) are mapped to the same actions; the on-screen hints follow
  the device you are using.
- **Original, or public domain.** The graphics are drawn in code. The music and most sound
  effects were made for Arcadium from CC0 recordings, every one of them credited in
  [arcadium/assets/CREDITS.md](arcadium/assets/CREDITS.md). They are most of the download:
  about 80 of the project's 140 MB.
- **Its own typeface.** Arcadium Sans is a rounded sans (capitals, lowercase, figures and
  punctuation, with kerning) drawn as curves in code and compiled to TrueType at start-up.
- **A quiet interface.** Graphite surfaces, light text, one warm accent and white focus
  rings; colour is left to the games.
- **A theme for every game.** Each has its own recorded music, which gets fuller when a lot is
  going on; only Pulse Runner and Key Rush compose theirs in code, to keep to the beat. 271
  effects are built from recordings, and a small DSP engine (band-limited oscillators,
  envelopes, filters, FM, modal mallets, plucked strings and convolution reverb) makes the
  rest, all of it loudness-matched so nothing is shrill.
- **Fits your graphics card.** "3D graphics" in the settings goes from Low to High. Auto picks
  for you: Low for graphics built into the processor, High for a card of its own.
- **Low-poly 3D and pseudo-3D** games built on a small flat-shaded renderer, a raycaster
  and a classic road projector, all in plain Python.
- **Level editor.** Platformers ship with an in-game editor: paint tiles, place objects,
  undo/redo, play-test instantly and keep up to three levels per game. Share a level as a
  short text code and paste a friend's code to play theirs.
- **Accessible by default.** Reduced motion, screen-shake and particle settings, colour
  never used as the only cue, scalable fullscreen and readable text sizes.
- **Fast.** Cached rendering keeps every screen within a few milliseconds per frame on a
  desktop, leaving headroom for the slower WebAssembly build.

## Controls at a glance

| | Keyboard | Mouse / touch | Gamepad |
|---|---|---|---|
| Move / browse | Arrows or WASD | Click, drag, tap | D-pad / left stick |
| Main action | Space / Enter | Click / tap | A |
| Pause | Esc / P | Pause on focus loss | Start |
| Restart | R | Results screen | Back |
| Daily challenge / trophies | F5 / F4 | Launcher signs | Back (View) / left stick |
| Find a game | Type its name | — | LB / RB: next shelf |
| Fullscreen / FPS / screenshot | F11 / F3 / F12 | Settings | — |

Each game lists its own controls on its card and in its pause menu.

## Project layout

```
arcadium/
  core/      app services: scenes, input, audio (recorded, dsp, sfx, music), storage, tile maps, tweens
  gfx/       drawing toolkit, typeface (Arcadium Sans), icons, particles, effects, 3D renderer
  ui/        widgets, HUD helpers and the tile level editor
  hub/       launcher, overlays (pause, results, help, settings), splash
  games/     one package per game, discovered automatically
tests/       headless tests: engine, launcher, editor and every game with fuzzed input
  assets/    recorded music and effects, covers and level pictures, with their credits
tools/       screenshot QA, web build, docs generator, sprite sheet slicer, audio studio
docs/        authoring guide, web notes, catalogue, audits
```

## Development

```bash
pip install -e ".[dev]"
python -m pytest                          # runs every game in every mode with fuzzed input
ruff check arcadium tests tools
python tools/qa_shots.py out/ orbit_dash  # screenshots of a game: start, play, end, pause, help
python tools/build_web.py --serve         # browser build on http://localhost:8000
```

New games are a single package under `arcadium/games/`; see
[docs/AUTHORING.md](docs/AUTHORING.md) for the API, design rules and performance budget.
The browser build is described in [docs/WEB.md](docs/WEB.md).
How every game was playtested and scored, and what was reworked as a result, is in
[docs/PLAYTEST.md](docs/PLAYTEST.md).
GPU effects (bloom, colour grading, shockwaves, CRT and GPU-drawn 3D through OpenGL and WebGL)
are described in [docs/GPU.md](docs/GPU.md); turn them on in Settings.

## License

[MIT](LICENSE) © ibra-kdbra. Everything in this repository (code, generated art, sounds,
music, levels and word lists) is original to the project, but for the free recordings and the
interface's typeface credited in [CREDITS.md](arcadium/assets/CREDITS.md).
