# Hyperdrive remake

**All five phases are done.** Phases 1 to 4 (Direction, Rebuild, Feel,
Interface) are approved; phase 5 (Playtest) is ready for final review (see
[Playtest](#phase-5-playtest) at the end). See
[ENGINE.md](../ENGINE.md) for how every remake runs, and
[neon-highway.md](neon-highway.md) for the first remake done this way.

![Target frame: Neon Dusk, rendered by the engine](media/hyperdrive-target.jpg)

The target frame is rendered by the engine from code. It runs in a window with
`python tools/demos/hyperdrive_target.py`, and `--look emerald`, `solar`, `ice`
or `abyss` shows the other sectors. The mood board below collects the five
sectors, their palettes, the materials and today's version for comparison
(`tools/demos/hyperdrive_moodboard.py` builds it).

![Mood board](media/hyperdrive-moodboard.jpg)

## The pitch

A low-flying ship racing down an endless glowing grid, threading gaps in walls of
light. Every thirty seconds the run crosses into a new world:

- a synthwave dusk;
- a green data void;
- the surface of a star;
- a crystal plain under an aurora;
- a violet nebula.

Neon Highway is a night drive through a city. Hyperdrive is pure arcade
abstraction: no roads, no traffic, only you, the grid and the hazards.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Speed and flow | The grid streams under the ship, the field of view widens with speed, orbs pull you along a line through each pattern, and a boost surges the whole frame. |
| Hazards you can read | Every obstacle is dark glass outlined in light, so it stands out against any sky. Gaps are marked by pylons of light, and the ship's reflection and glow on the floor show exactly where it is. |
| Reward the edge | Near misses throw sparks, whoosh past and grow a chain; orbs bloom and boost. Scraping past is the way to score. |
| Every sector a new world | Each sector has its own sky, floor, scenery, light and grade, not only a new colour. |

## What carries over unchanged

- **Rules:** the patterns (scatter, corridors, zig-zag walls, slalom, moving
  gates), the speed ramp, orbs and boost, near misses and their chain, and a
  sector every 30 seconds that introduces a new pattern.
- **Modes:** Normal and Insane, and the daily challenge.
- **Progress:** best scores, the five trophies and save data.
- **Controls:** keyboard, mouse, touch and gamepad steering.

## The five sectors

| Sector | World | Light and scenery |
|---|---|---|
| 1 · Neon Dusk | Synthwave sunset | A striped retro sun on the horizon and grid mountains. A glossy floor with pink lines. |
| 2 · Emerald Void | A data void | Black monoliths outlined in green, standing out of a green haze. |
| 3 · Solar Flare | Skimming a star | A molten plasma floor, a huge sun ahead and flare arcs on the horizon. |
| 4 · Ice Storm | A frozen plain | Glassy crystal spires, a mirror-like ice floor and aurora curtains in the sky. |
| 5 · Violet Abyss | Hyperspace | A violet nebula with rings of light hanging in it. |

After sector 5 the worlds repeat, and the patterns keep getting harder as they
do today.

## World

- **Floor:** a glossy black plane with glowing grid lines every 4 m. It reflects
  the ship, orbs and hazards (except on the star's plasma floor). The lines stay
  fixed in the world, so the grid streams past.
- **Hazards:**
  - cubes, pyramids, pillars and walls are dark glass blocks with outlines of
    light in the sector's three colours;
  - the walls of corridors, zig-zags, slaloms and gates are long low barriers;
  - each gap is marked by two pylons of light, which cast light on the floor.
- **Orbs:** spheres of light in the sector's orb colour, each lighting the floor
  around it.
- **Ship:** a lofted arrowhead hull with swept wings, a glass canopy, a lit spine,
  wing-tip lights and twin engines. The engines light the floor under the ship.
- **Sky props:** the sun and mountains ignore the fog, so they stay crisp on the
  horizon. Everything else fades into each sector's haze, which hides hazards
  until they are about 100 m away, as today.

## Camera and post

- **Camera:** a chase camera about 6 m behind and 2.2 m above the ship. It rolls
  slightly as the ship banks and widens its field of view with speed and boost.
- **Post:** bloom from everything that glows, filmic tone mapping with a grade
  per sector, and a vignette.
- **For the Feel phase:** speed lines, a boost surge, crash shards in 3D, sparks
  on near misses, and a whoosh and engine note tied to speed.

## Interface

The HUD uses the launcher's style, as in Neon Highway:

- **top left:** a sector card with the sector's world, its pattern and the time
  to the next sector;
- **top centre:** the score;
- **top right:** near misses, with a chain pill;
- **bottom right:** the speed and a boost meter.

Pause, results and help already use the engine screens.

## Assets

Everything is made in code:

- the grid, outline and plasma textures, the striped sun and the aurora
  curtains;
- the ship, pyramids, crystals and mountains;
- the skies.

No asset needs a licence.

## Engine work

- **Done for this phase:** materials can ignore the fog (`Material.fog`), for the
  sun, mountains, rings and auroras on the horizon.
- **Needed in Rebuild:**
  - the game's patterns placed as 3D hazards with matching sizes;
  - the floor and scenery streaming with distance;
  - moving gates;
  - each sector's look cross-fading at a sector change;
  - the HUD wired to the game state.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for
Neon Highway. Hyperdrive's scenes are simpler (no city, few lights), so there is
more headroom.

## What the Rebuild phase must deliver

- **Playable:** both modes end to end on the engine, with daily challenges,
  trophies and saves.
- **Matches the target:** all five sectors look like their mood-board frames,
  with a smooth change between them.
- **Fair hits:** a crash happens when the ship visibly touches a hazard, and a
  near miss when it visibly scrapes past.
- **Same balance:** the rules and numbers are unchanged. The tests that play
  every game still pass, and new tests pin the pattern sizes, speeds and
  scoring.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The five sectors and a crash, played in the engine window](media/hyperdrive-rebuild.jpg)

The game now runs on the engine in the engine window: the five sector worlds, the
new ship, hazards drawn as dark glass outlined in light, and the new HUD. The
classic window (`arcadium --classic`) keeps the software 3D version. Both windows
run the same game logic, so the patterns, speeds, crashes, near misses, scoring,
trophies, saves and daily challenges are shared.

### How the game becomes a 3D scene

The game already works in metres: every hazard has a position across the track,
a distance along the run, and a size. `arcadium/games/hyperdrive/view3d.py`
draws each one from those numbers, every frame:

| Game value | In the 3D world |
|---|---|
| A hazard's position, half-widths and height | A block of exactly that size, at its distance ahead of the ship |
| The ship's hit box: 0.58 m either side, 0.8 m front and back | The hull: 0.58 m either side and 0.85 m to the tail. Only the slim nose runs further ahead |
| The near-miss zone, 0.9 m beyond the hull | The wing tips, 1.44 m from the centre: a wing over a block is a near miss |
| Moving gates | The walls slide with the game's gate positions |
| Gaps in walls | Slim columns of light at the corners of each wall's inner end, and lights low in the gap that light its floor |
| The classic window's fog line, 100 m ahead | Hazards and orbs rise out of the grid between 105 m and 89 m ahead, so nothing pops in |

The floor follows the ship, snapped to its 4 m grid, so the lines stay fixed in
the world and stream past. Faint lines on the floor mark the edges of the lane,
as the rails do in the classic window. Monoliths and crystals stream past at the
ship's speed. The sun, mountains, rings and flares hang in the sky.

### Sector changes

The game blends each sector's colours over 2.5 seconds. In the engine window:

- the grid, fog, grade and hazard colours follow that blend;
- the sky and the scenery swap halfway through, under a bright flash: the jump
  to the next world;
- the next sector's sky is prepared 10 seconds before it is needed, so the swap
  never waits for it.

### What changed in the game logic

No rule or number changed. Three things in `game.py` now depend on the window:

- **Effects:** floating text and the 2D sparks are placed with the engine's
  camera, so they land on the ship and the orbs.
- **Pointer:** mouse and touch steering read the engine window's width.
- **Scenery:** the classic scenery is not built in the engine window.

New tests (`tests/test_hyperdrive_3d.py`) pin:

- the speed ramp and the spacing between rows, in both modes;
- the size of every pattern, and the moving gates' gap;
- the scoring: near misses and their chain, orbs and boost, and the sector bonus;
- the ship's model against its hit box;
- the same random numbers in both windows, so a daily challenge plays the same
  in each.

### Camera

The camera follows the approved direction rather than the classic one:

| | Classic window | Engine window |
|---|---|---|
| Behind the ship | 7.2 m | 6 m |
| Above the floor | 2.75 m | 2.25 m |
| Field of view (vertical) | 64° widening to 82° | 56° widening to about 70° |

Both look slightly towards the middle of the lane, roll a little with the ship
(not with Reduced motion), widen with speed and boost, and shake on a crash.

### Interface

Drawn at the screen's resolution in the launcher's style, as in the target
frame:

- **Top left:** a sector card with the world's name, its pattern and the time to
  the next sector.
- **Top centre:** the score and the best score.
- **Top right:** near misses, the chain pill while a chain lasts, and orbs.
- **Bottom right:** the speed in km/h and the boost meter.
- **Moments:** the new sector's banner, the start prompt below the ship and the
  first tip.

Trophy notices appear in the bottom-left corner. Floating text and sparks from
the game logic are drawn natively.

### Performance

- **CPU work:** the view and the HUD take about 2 ms of Python a frame on the
  development machine. The scene is about 20 draws, with at most a few hundred
  instances.
- **Not yet measured on real hardware.** The development machine has no GPU, and
  its software renderer takes about 200 ms a frame at 1920x1080. The 60 fps
  target has to be checked on a real GPU; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Feel:**
  - speed lines and a boost surge;
  - sparks on near misses in 3D;
  - the crash in 3D (the shards are glowing pieces for now);
  - an engine note and whooshes tied to speed;
  - camera kicks and gamepad rumble.
- **Interface:**
  - motion in the HUD;
  - a start panel;
  - input hints for each device;
  - the launcher's cover art.
- **Playtest:**
  - bots in both windows (the autopilot in the screenshot tool is a start);
  - the slim nose, which runs 0.65 m past the hit box: two or three frames
    inside a block at launch speed, one at cruise speed;
  - the frame rate on real GPUs.

### How to review

```bash
arcadium --game hyperdrive
```

```bash
python tools/hyperdrive_shots.py
```

The second command flies all five sectors in the engine window with an autopilot
and saves a screenshot of each, a crash and the sheet at the top of this section
(1920x1080 by default).

## Phase 3: Feel

![A near miss, a boost, top speed, a sector jump, a gap and a crash](media/hyperdrive-feel.jpg)

### Sound

Both windows get the new sound.

- **The drive:** a continuous synth note in six layers, made in code as seamless
  loops and crossfaded by speed, so the note climbs as the run gets faster. It
  idles on the start screen and dies away with the wreck. It replaces silence:
  until now the ship made no sound of its own.
- **Air** rushes past louder towards top speed.
- **Boost:** a shimmering chord with a rush of air for as long as it lasts.
- **Walls:** a whoosh through every gap, louder and higher the faster you go.
- **Near misses:** louder and higher the closer the scrape.
- **Sector jump:** a swell that peaks as the worlds swap.
- **Pausing:** the continuous sounds stop by themselves when the game is paused
  or closed.

### Camera

- **Sideways:** it trails the ship a little, so steering is felt.
- **Boost:** it drops back and down, and the field of view widens.
- **Kicks:** it widens for a moment at the launch, on near misses (more for a
  closer one), through walls and when a boost starts, and swells through each
  sector jump.
- **Top speed:** a fine shiver.
- **Crash:** it stops where the ship crashed and lifts a little, while the
  wreck flies on. It used to carry on into the block.
- **Reduced motion:** the kicks are milder, and the roll, the shiver and the
  warp lines are off.

### The ship

- **Flinch:** it rolls away from a block it scrapes past, settling with one
  small rebound.
- **Boost:** it lifts its nose and its exhaust stretches.
- **Top speed:** it trembles.

### Effects in the 3D world

| Moment | Effect |
|---|---|
| Near miss | Sparks flick off the wing tip and are swept back with the block, with a flash of light |
| Through a wall | The pylons at the gap flare as the ship passes |
| Orb | A burst of its light |
| A boost starts | A ring of light spreads across the grid from under the ship |
| Near top speed, under boost, and in a sector jump | Lines of light stream past at the sides and overhead |
| Crash | Sparks bounce along the grid, and the shock ring stays where it happened |

Sparks belong to the world: once thrown, they are carried back as the world
streams past. The 2D sparks of the classic window are switched off in the engine
window; floating text stays until the Interface phase.

### Gamepad rumble

- **Crash:** a strong rumble.
- **A boost starts, and a sector jump:** a medium one.
- **Near miss:** a light tap, stronger the closer the scrape.
- **Orb and launch:** a light tap.

### Shared with other games

- `core/loopsynth.py` builds seamless loops (engines, wind, hums) and
  crossfades their layers by speed.
- `engine/fx3d.py` holds the 3D particle pool and the matrices to draw it
  instanced.

Both were in Neon Highway; Neon Highway now uses the shared copies.

### Fairness

No rule or number changed. Sound, rumble and effects use their own random
numbers, so a daily challenge still plays the same in both windows. A test
checks this, with near misses and their effects along the way.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested
  for seams and for stopping when paused, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/hyperdrive_shots.py --feel`
stages each moment above and saves the sheet at the top of this section.

## Phase 4: Interface

![The HUD: the start panel with keyboard and gamepad hints, a knife-edge chain, the last seconds of a sector, a new sector and the crash](media/hyperdrive-interface.jpg)

The HUD now lives in `arcadium/games/hyperdrive/hud3d.py`. Every part of it
moves rather than switching on and off.

| Part | What it shows and how it moves |
|---|---|
| Sector card (top left) | The sector, its world and its pattern, with a bar that fills over the sector's thirty seconds. In the last five seconds it names the next world. When the sector is done, the bar flashes full and starts again, and the new world's name slides in. |
| Score (top centre) | Counts up. Points arrive as chips that slide in beside it ("+20" in the block's colour, "+10" for an orb, "+150" for a sector), and it pops as each lands. Once you beat your best it turns gold and says so. (The chips were below the score until the playtest found they could sit under the sector banner.) |
| Near misses (top right) | The count pops on each one. The chain pill bounces as the chain grows, and a line inside it drains as the chain's 2.5 seconds run out. From five in a row it turns gold and reads "Knife edge", like the trophy. |
| Notes (under the chain) | "Boost", "Knife edge" and "New best" slide in and fade. The orbs taken sit below them. |
| Speed (bottom right) | An arc that fills with speed; its last segments are only reached under boost and flare while it lasts. The boost meter under the speed drains as the boost runs out. |
| Sector banner | Slides in with the sector's number, the world's name, large, and the pattern it brings ("New: corridors"). |
| Start | A panel with the mode (and "Daily challenge"), the first world, the goal in one line and the controls for the device in use (keys, gamepad, mouse or touch), above a pulsing prompt to launch. It fades as you launch. |
| End | "Wrecked" settles into place over the wreck, with the sector, the world and the distance, before the results. |

### Around the HUD

- **Floating text:** in the engine window, the points that used to float up
  from the ship ("Close +20", "+10", "+150") now arrive at the score, so
  nothing rises across the track ahead. The classic window keeps its floating
  text.
- **Mouse:** a ring on the grid ahead of the ship shows where the mouse is
  steering it.
- **Touch:** arrows show the side being held.
- **Results:** "Wrecked", the sector and world reached ("3 · Solar Flare") and
  the best near-miss chain, in both windows.
- **Launcher:** the card, the backdrop and the live preview show cover art
  rendered by the engine from the game itself, drifting slowly with lines of
  light streaming past, instead of the old drawing.
  `python tools/hyperdrive_shots.py --cover` remakes it, and it is credited in
  `arcadium/assets/CREDITS.md`. The classic window's launcher uses it too.
- **Shared:** loading and drifting a cover moved into `gfx/covers.py`, which
  Neon Highway now uses too.
- **No pause entries:** Hyperdrive has no settings of its own to offer there.

### Not verified here

- How the HUD reads at your screen's size, in fullscreen, at 21:9 and at 4:3.
- How the motion feels at full frame rate.

`python tools/hyperdrive_shots.py --interface` stages each moment above and saves
the sheet at the top of this section.

## Phase 5: Playtest

### How it was measured

`tools/hyperdrive_playtest.py` flies the real game logic with bot pilots at
three levels of skill:

| Pilot | Reacts in | Plans ahead | Moving gates | Aims within | Keeps from blocks |
|---|---|---|---|---|---|
| Expert | 0.15 s | 100 m, every row | Leads them exactly | 8 cm | 15 cm (scrapes for near misses) |
| Average | 0.3 s | 60 m, two rows | Leads them 70 % of the way | 25 cm | 35 cm, prefers the middle |
| Novice | 0.5 s | 50 m, two rows | Steers for where the gap is now | 45 cm | 60 cm, keeps to the middle |

They steer like a keyboard player: left, right or nothing. Each plays Normal and
Insane 16 times, up to 330 s a run. The rules are the same in both windows, so
one set of runs covers both. The full tables are in
[hyperdrive-playtest.md](hyperdrive-playtest.md).

**Fairness is checked exactly, not by a bot.** After every crash the tool tries
every way of steering, from the moment the fatal hazard rose into sight, with the
game's own sideways physics and collision test. If no way out existed, the game
made an impossible situation. Tests check that this search refuses a wall with no
gap, a block too close to dodge and a gap too far to reach, and allows the same
cases with room.

### What it found, and what changed

1. **Every crash was avoidable.** None of the 79 crashes was unavoidable. From
   the moment a hazard rose into sight, a player had at least 1.2 s on Normal and
   0.7 s on Insane before the last way out closed. Most had 1.3 to 1.8 s.
   Pattern placement needs no change.
2. **Moving gates came at their hardest.** A gate's gap narrowed and sped up with
   the run's clock from its start. On Normal the first gates come two minutes in,
   so they arrived already at their narrowest and fastest; on Insane they arrived
   half-way there.
   - **Measured:** a pilot who steers for where the gap is now, rather than where
     it will be, crashed at 50 of every 100 gates. Every other pattern was under 1
     in 100. 15 of 16 such runs ended at a gate.
   - **Change (both windows):** gates now narrow and speed up over two minutes
     from the first gate, so they arrive at their widest (5.4 m) and slowest.
   - **Result:** that pilot's gate crashes fell from 50 to 14 in 100, and it flies
     6.0 km instead of 4.9. Pilots who lead the gates stayed at about 1 crash in
     100 gates or fewer. Slowing the first gates even more barely helped: leading
     a gate is the skill it tests, so its speeds are kept.
3. **How the ship meets the blocks.**
   - **Crashes match what you see.** A crash registers at most one frame after the
     hull visibly enters a block. When it comes first, it is at most 18 cm early,
     less than one frame of travel at that speed. The slim nose that runs past the
     hit box makes no visible difference. Collision is unchanged.
   - **The wings pass into blocks on near misses.** On a typical near miss the
     wing tip is 0.4 to 0.7 m inside the block for about three frames (at most
     0.86 m). The wings keep their length, because they mark the near-miss line.
     The near-miss sparks used to come from the wing tip, inside the block,
     flying further in, so they were hidden. They now fly off the block's face
     where the wing meets it, away from the block, with a flash that lights that
     face. That reads as the wing scraping the block.
4. **Difficulty.**
   - **Normal:** the novice reaches sector 4. The expert and average pilots reach
     sector 11 or 12, and half their runs were still flying when the 330 s ran out.
     Normal stops getting harder about two minutes in (top cruise speed at 117 s,
     the tightest spacing at 95 s), so a steady player can fly on. This is the
     balance the game already had, so it is kept; human playtesting can decide
     whether it needs a later ramp.
   - **Insane:** runs end in sector 2 or 3 (median) for every pilot; the expert
     usually reaches sector 3, the "Past the limit" trophy.

### Fixed in the final review

An independent review of the new code found these, now fixed and covered by
tests:
- **The score dipped for a frame at each sector change.** The 150-point sector
  bonus reached the score only on the next frame. A crash in that same frame
  would have recorded a score 150 too low, in both windows.
- **The drive could restart with a click after a crash.** The crash's
  freeze-frame stopped refreshing the continuous sounds, which then faded and
  started again. They are kept through it.
- **Points could hide under the sector banner.** The chips now slide into the
  score from beside it, clear of the banner.
- **The pointer's first frame** used the classic window's width.

The review found no problem with random numbers (a daily challenge plays the
same in both windows), with freeing GPU resources, with sector wrap-around, or
with the modules shared with Neon Highway.

### Frame cost

On the development machine, without a profiler, the CPU work of one frame:

| Work per frame | Time |
|---|---|
| Hazards, orbs, streaks and wreck | 0.5–0.8 ms |
| Scenery (most in Ice Storm, with 70 crystals) | 0.1–1.0 ms |
| Ship, effects and camera | 0.4–0.6 ms |
| HUD | 0.7–1.0 ms |
| Game logic | 0.1 ms |
| The renderer's own Python (about 25 draws) | about 1–2 ms (estimated from Neon Highway's ~70 draws) |

That is about 3 to 5 ms of CPU a frame, which leaves plenty of room for 60 fps
on a desktop GPU. The development machine has no GPU: its software renderer
needs about 200 ms a frame at 1920x1080, so the 60 fps target still has to be
confirmed on real hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Both modes playable end to end on the engine: start, sectors, crashes, results, daily challenges, trophies, saves | Done; covered by tests |
| All five sectors look like their mood-board frames, with a smooth change | Done; see the Rebuild sheet |
| Fair hits: a crash when the ship visibly touches, a near miss when it scrapes past | Done; measured above |
| Same balance: rules unchanged, with tests pinning pattern sizes, speeds and scoring | Done, with one measured change: moving gates now start easy whenever they first come |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, section 4.3c and D8 |
