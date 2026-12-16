# Neon Highway remake

**All five phases are done.** Phases 1 to 4 (Direction, Rebuild, Feel,
Interface) are approved; phase 5 (Playtest) is ready for final review (see
[Playtest](#phase-5-playtest) at the end). See [ENGINE.md](../ENGINE.md) for how
every remake runs.

![Target frame: Neon Downtown, rendered by the engine](media/neon-highway-target.jpg)

The target frame above is not a painting: the engine renders it from code. The
same scene runs in a window with `python tools/demos/neon_highway_target.py`
(`--look sunset|harbour|dawn` for the other stage moods). The mood board below
collects the stage moods, palettes, materials and today's version for comparison
(`tools/demos/neon_highway_moodboard.py` builds it).

![Mood board](media/neon-highway-moodboard.jpg)

## The pitch

A night run along an elevated highway through a neon city, against the clock.
Real 3D at the screen's full resolution: wet asphalt mirrors the neon, streetlights
sweep past, traffic glows red ahead. It stays an arcade racer: three lanes, a clock,
checkpoints and close passes.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Speed you can feel | Low chase camera, field of view that widens with speed, streetlights and lane dashes streaming past, close passes that whoosh and shake. |
| A city that glows | Every light is a real light source or an emissive surface that blooms: streetlights, neon barrier trim, office windows, tail lights, the car's underglow. Wet roads double all of it. |
| Readable racing | The lane is always framed: pink neon on the left barrier, cyan on the right. Traffic is lit from behind, bends get warnings and road signs, and checkpoints are lit gantries you drive under. |
| Arcade, not simulation | Same handling model as today (speed, steering authority, bends you lift for). No gears, no damage model, no rubber-banding. |

## What carries over unchanged

- **Rules:**
  - the checkpoint clock and its pace per stage;
  - stages that tighten the clock;
  - crash costs;
  - bends that need you to lift off;
  - auto-throttle (C);
  - traffic with lane changes;
  - close passes and chain multipliers;
  - off-road slowdown.
- **Modes:** Arcade and Endless, with Endless still the daily challenge mode.
- **Progress:** best scores, the five trophies and save data.
- **Controls:** keyboard, gamepad, mouse and touch.

The track generator stays too. Today it feeds a pseudo-3D projector; in the remake
the same curves and hills become a 3D road mesh.

## Stages

Each stage has its own sky, haze, lighting and grade. Endless cycles through them.

| Stage | Mood | Light |
|---|---|---|
| 1 · Sunset Strip | Golden haze, the sun low on the road ahead | Low sun, long shadows, neon just switching on |
| 2 · Neon Downtown | Rain-soaked night, a city that glows (the target frame) | Moon, streetlights, windows, neon; wet road everywhere |
| 3 · Harbour Fog | Low visibility over the water | Lights loom out of teal haze; traffic appears late, so the clock is kinder |
| 4 · Dawn Run | Pale morning, the city waking up | Low cool sun, streetlights going out, light traffic |

## World

- **Road:** three lanes, 3.6 m each, with shoulders.
  - Concrete barriers carry neon trim.
  - Streetlights stand every 32 m on both sides.
  - Lane dashes and edge lines are lit paint.
  - Asphalt is mirror-wet with drier patches: in the city stages its reflections come from the scene itself (planar reflections), and on dry stretches it is rougher.
- **Checkpoints:** lit gantries across the road, showing the distance to the next one, with a burst of light as you pass under them.
- **City:** towers generated per stage from a set of shapes and facades:
  - office glass, blue glass, the neon district and concrete;
  - whole floors lit;
  - neon edges and rooftop beacons;
  - billboards with stage names;
  - a hazy skyline far away.
- **Traffic:** sedans and box trucks with lit tail lights, side markers and headlights. The two light sources behind each car light the road.
- **Player's car:** a lofted sports body with glossy paint, a light-bar tail, headlights that throw a real spotlight down the road, and a pink underglow.

## Camera and post

- **Camera:** a chase camera about 6.5 m behind and 2 m above the car. The field of view widens with speed (about 62° to 78°), the camera rolls slightly into bends, and crashes shake it.
- **Post-processing:**
  - bloom from light brighter than white;
  - filmic tone mapping with a grade per stage;
  - vignette;
  - planned for the Feel phase: speed streaks at top speed and rain on Downtown.

## Interface

The HUD uses the launcher's style and is drawn at full resolution:

- **top left:** a stage card with checkpoint progress;
- **top centre:** a large clock, with the bonus time shown when you pass a checkpoint;
- **top right:** the score with its chain pill;
- **bottom right:** a segmented speed arc.

Bend warnings show as on-road chevrons plus an arrow at the screen edge. Pause,
results and help already use the engine screens.

## Assets

Everything shown is made in code: road, towers, facades, signs, cars and skies. No
asset needs a licence. If a free CC0 texture or sky (for example from Poly Haven)
ever looks clearly better, it will be credited in `arcadium/assets/CREDITS.md`.

## Engine work

- **Done for this phase:**
  - planar reflections for wet roads;
  - night skies with crisp stars and a moon;
  - lofted meshes for car bodies.
- **Needed in Rebuild:**
  - a road mesh built from the track generator (curves and hills) and streamed in chunks;
  - generating each stage's city;
  - car and traffic models;
  - the HUD wired to the game state.
- **Needed in Feel:**
  - speed streaks;
  - rain (particles plus wet-road ripples);
  - camera motion;
  - engine and whoosh sounds tied to speed and close passes.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, and at
the screen's resolution on anything faster. Settings will scale the reflection
resolution, shadow quality and ambient occlusion.

## What the Rebuild phase must deliver

- **Playable:** both modes end to end on the engine: start, checkpoints, crashes, results, trophies, saves.
- **Matches the target:** all four stages look like their mood-board frames.
- **Fast enough:** 60 fps in the local tests (`docs/LOCAL_TESTING.md`) on the test machine.
- **Same balance:** the current game's balance tests still pass against the new game logic.

## Phase 2: Rebuild

![The four stages, played in the engine window](media/neon-highway-rebuild.jpg)

The game now runs on the engine in the engine window: a 3D road built from the
track generator, the city around it, real lights and the new HUD. The classic
window (`arcadium --classic`) keeps the pseudo-3D version. Both windows run the
same game logic, so the clock, checkpoints, bends, crashes, scoring, trophies
and saves are shared.

### How the track becomes a road

The track generator is unchanged: each stage is still a list of segments with a
curve and a height. `arcadium/games/neon_highway/world3d.py` turns that list
into a centre line in metres:

| Game value | In the 3D world |
|---|---|
| One segment (200 units) | 1.44 m of road, so top speed is 86 m/s, the 310 km/h on the speedometer |
| Curve | A turn of 0.0024 rad per unit per segment: the sharpest bends have a 100 m radius |
| Height | 1.5 mm per unit: the steepest climbs are about 15 % |
| Sideways position (road units) | 6 m per unit on the road (lanes 3.96 m wide); 3.6 m per unit beyond the edge lines, so the barriers stay close |

Each stage starts where the last one ended, so the road runs on without a seam.
The road surface is meshed in 138 m pieces as the car nears them, and
everything along it (streetlights, palms, cones, billboards, chevron signs,
gantries, towers, the far skyline) is laid out once per stage and drawn as
instances. The next stage is prepared a little each frame after the final
checkpoint.

### What changed in the game logic

- **Crashes match the models.** In the engine window two cars touch when their
  3D bodies do. The classic sprites had a much shorter contact zone along the
  road, which in 3D let you drive halfway into a car's boot. A sedan now counts
  from 4.2 m between centres and a truck from 8.4 m. The classic window keeps
  its numbers, so its balance is exactly as before.
- **Traffic keeps its distance.** A car that catches up with a slower one in
  its lane now slows down behind it instead of driving through it. This is in
  both windows.
- **Restart replaces the run.** Restarting used to leave the old run underneath
  the new one (an app bug, for every game). It is now replaced and its memory
  freed.

The balance tests (`tests/test_rework_neon_highway.py`) pass unchanged.

### Stages

| Stage | Look |
|---|---|
| 1 · Sunset Strip | Low sun straight down the road at the start, haze, dry road, sun shadows |
| 2 · Neon Downtown | Night, streetlights, lit towers, the road mirror-wet |
| 3 · Harbour Fog | Thick teal fog, wet road; traffic appears late |
| 4 · Dawn Run | Pale low sun, damp road, streetlights nearly out |

Stage 5 starts the cycle again. The classic window keeps its five palettes.

### Interface

Drawn at the screen's resolution in the launcher's style:

- stage card with the stage's name and checkpoint progress;
- the clock (Arcade), or the score with three hearts (Endless);
- distance, the chain pill and the best score;
- the speed arc, with an amber mark at the speed the next bend can be taken at;
- banners for checkpoints and stages;
- the bend hint, plus chevrons at the screen's edge when you are too fast;
- prompts for starting, braking and pointer steering.

Floating text, sparks and flashes from the game logic are drawn natively.

### Performance

- **CPU work:** on the development machine, one frame of the game costs at most
  about 8 ms of Python, not counting the GPU's own time. That figure comes from
  a profiler, which slows Python down, so the real cost is lower. It leaves room
  for 60 fps on a desktop GPU.
- **Draws:** about 60 to 80 per frame. Traffic, props and the city are
  instanced, and the renderer now skips material changes between items that
  share one.
- **Not yet measured on real hardware.** The development machine has no GPU,
  and its software renderer takes 180-300 ms a frame at 1280x720, so the
  60 fps target still has to be checked on a real GPU. LOCAL_TESTING.md has the
  steps.

### Left for later phases

- **Feel:** speed streaks, rain on Downtown, crash sparks in 3D, camera motion
  polish, engine and whoosh sound tied to speed.
- **Interface:** layout and motion of the HUD, and pause entries for camera
  options.
- **Playtest:** frame rate on real GPUs, the Harbour Fog clock (the direction
  suggested a kinder clock there; it is unchanged for now), and the
  lengths and widths used for contact.

### How to review

```bash
arcadium --game neon_highway
```

```bash
python tools/neon_highway_shots.py
```

The second command drives all four stages in the engine window and saves a
screenshot of each (1920x1080 by default) plus the sheet at the top of this
section.

## Phase 3: Feel

![Rain and speed lines, hard braking, a crash, and the sparks after it](media/neon-highway-feel.jpg)

### Sound

- **Engine:** a continuous note. Six engine layers, made in code as seamless
  loops, are crossfaded by speed; the engine is louder on the throttle and
  softer when coasting. It replaces the short repeated blips.
- **Wind** rises with speed.
- **Tyres** squeal when you brake hard from speed or take a bend near the
  limit of the steering.
- **Rain** sounds on the wet stages.
- **Passes:** the whoosh is louder the closer the pass and higher the faster
  you are closing.
- **Both windows:** the classic window gets the new sound too.
- **Pausing:** the continuous sounds stop by themselves when the game is paused
  or closed.

### Camera

- **Speed:** it hangs back as you accelerate and closes in as you brake.
- **Kicks:** it widens for a moment on close passes, checkpoints and new
  stages. On a crash it tightens and tilts.
- **Top speed:** a fine shiver.
- **Reduced motion:** with it on, the kicks are milder and the shiver and the
  speed lines are off.

### The car

- **Springs:** the body squats under the throttle, dives under the brakes and
  leans out of bends, settling with one small rebound.
- **Front wheels:** they turn with the steering.
- **Brake light:** it glows brighter while braking.

### Traffic

- **Indicators:** cars show them for 0.8 s before they change lanes, so a lane
  change never comes out of nowhere. This is a rule change and applies in both
  windows.
- **Brake lights:** they come on when a car slows behind a slower one.
- **Fixed:** a pass in the moment after time ran out (or after the third crash)
  could still add half a second and extend the chain. It no longer does. This
  also made one balance test fail at random.

### Effects in the 3D world

| Moment | Effect |
|---|---|
| Crash | Sparks that bounce off the road, a flash of light, smoke |
| Close pass | A few sparks off the side nearest the other car |
| Checkpoint | Light rains down from the gantry |
| Hard braking, or a bend at the limit | Tyre smoke |
| Off road | Dust |
| Wet road at speed | Spray behind the wheels |
| Neon Downtown, Harbour Fog | Rain (heavy downtown, a drizzle at the harbour) with splashes on the road |
| Near top speed, and at a new stage | Lines of light streaming past |

Each effect is a fixed pool of particles drawn as one instanced mesh. The 2D
sparks of the classic window are switched off in the engine window.

### Gamepad rumble

- **Crash:** a strong rumble.
- **Off road:** a steady low rumble.
- **Close pass and checkpoint:** a light tap.

### Fairness

The classic and engine windows draw exactly the same random numbers, so a
daily challenge plays the same in both. A test checks this.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested
  for seams and for stopping when paused, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check.

## Phase 4: Interface

![The HUD: start, a chain of close passes, a checkpoint, a new stage, Endless after a crash, and time up](media/neon-highway-interface.jpg)

The HUD now lives in `arcadium/games/neon_highway/hud3d.py`. Every part of it
moves rather than switching on and off.

| Part | What it shows and how it moves |
|---|---|
| Stage card (top left) | Stage number and name, and a bar per section, sized to its length. The bar fills smoothly as you near the checkpoint; a completed section flashes white. |
| Track map (under the card) | The whole stage drawn small: the road done so far in pink, checkpoints (amber for the finish, filled once passed) and the car as a glowing dot. |
| Clock (top centre, Arcade) | Pops and turns cyan when time arrives, with a "+18 s" chip that rises into it. Shakes and turns red with a "−4 s" chip on a crash. Below 10 s it pulses red and bumps on every second. |
| Score and hearts (top centre, Endless) | The score counts up. A lost heart bursts before it goes hollow. |
| Distance, best and chain (top right) | The chain pill bounces as the chain grows, and a line inside it drains as the chain's time runs out. Close passes and auto-throttle appear as notes that slide in below it and fade. |
| Speed (bottom right) | The arc fills smoothly, the top segments flare near top speed, and the amber mark shows the speed the next bend holds. |
| Banners | Checkpoint banners slide in. A new stage gets its own banner with the stage's name, large. |
| Bend hint | Fades in and out instead of popping, with chevrons at the screen's edge when too fast. |
| Start | A panel with the mode (and "Daily challenge"), the stage, the goal in one line and the controls, above a pulsing "Hold Up or W to drive". It fades as you set off. |
| End | "Time up" or "Wrecked" settles into place with a line under it, before the results. |

### Around the HUD

- **Pause:** a second entry, Camera near or far, beside Auto-throttle. Far is
  further back and higher, and the choice is remembered. It is only in the
  engine window.
- **Trophy notices** rise in the bottom-left corner over this game, so they
  never cover the car.
- **Results** name the stage reached ("3 · Harbour Fog").
- **Launcher:** the card, the backdrop and the live preview show cover art
  rendered by the engine from the game itself, drifting slowly with lines of
  light streaming past, instead of the old drawing.
  `python tools/neon_highway_shots.py --cover` remakes it, and it is credited
  in `arcadium/assets/CREDITS.md`. The classic window's launcher uses it too.
- **Fix:** the headlight was placed at the back of the car and shone through
  it, which put a bright spot on the rear window. It is now at the front.

### Not verified here

- How the HUD reads at your screen's size and in fullscreen.
- How the motion feels at full frame rate.

## Phase 5: Playtest

### How it was measured

`tools/neon_highway_playtest.py` runs the real game logic with bot drivers at
three levels of skill:

| Driver | Sees | Reacts in | Bends |
|---|---|---|---|
| Expert | 220 m | 0.12 s | Slows exactly to each bend's safe speed |
| Average | 120 m | 0.3 s | Brakes a little late |
| Novice | 70 m | 0.55 s | Often keeps the throttle down |

Each driver plays Arcade and Endless many times, under the classic window's
rules for contact and under the engine window's. The full tables are in
[neon-highway-playtest.md](neon-highway-playtest.md); everything below comes
from them. The bots are not people, so the numbers compare versions and rule
sets, not exact difficulty.

### What it found, and what changed

1. **Traffic cut into the player's car.** Most crashes in the first runs (19
   of 27) were traffic changing into the player's lane. Before changing lanes,
   cars checked other traffic but not the player.
   - **Change (both windows):** a car no longer starts a lane change into the
     player's lane while the player is alongside, or close enough behind to
     arrive before the move is over (2.3 s, counting the indicator).
   - **Result:** crashes fell from 0.30 to 0.12 per km.
2. **The engine window was harder.** Real-size cars fill more of the road than
   the classic sprites, so the bots cleared about one stage under the engine
   rules against three under the classic rules, and drove 13 % slower on
   average.
   - **Change (engine window only):**
     - traffic is spaced 1.3 times further apart;
     - contact forgives 0.8 m of overlap along the road and 0.12 m sideways
       (about 30 cm of bumper at each end, which is hard to see at speed).
   - **Result:** the two windows now play alike. In Endless, the expert and
     average bots drive within 5 % of the same distance in both, and Arcade
     clear rates are within one stage. The novice still does a little worse in
     the engine window.
3. **Harbour Fog's clock.** The direction suggested a kinder clock because the
   fog hides traffic until late.
   - **Measured:** with sight cut to what the fog shows (70 m against 120 m),
     the average bot drove 16 % less far with barely more crashes (0.11
     against 0.10 per km). Bend warnings do not depend on the fog.
   - **Decision:** the clock is unchanged. Stage 3 is also where the clock
     starts to tighten, and the margins there are still healthy: a median of
     17 s to spare at checkpoints for the average bot.
4. **Arcade is a real challenge.** The average bot usually runs out of time on
   stage 2 or 3, the expert on stage 3 or 4. This is the balance the game
   already had, so it is kept. Human playtesting can still adjust it.

### Fixed in the final review

An independent review of the new code found these, now fixed and covered by
tests:
- **Cars jumped at a stage change.** Every car ahead of the player moved
  forward at the moment the stage changed. This was in both windows: cars that
  had already wrapped onto the old stage's start were shifted by the old
  stage's length. They now keep their place.
- **A half-built stage could be lost.** If a run ended while the next stage
  was being prepared, its meshes, textures and sky were never freed.
- **The 3D effects' texture and mesh** were not freed at the end of a run.
- **The previous stage's road** now goes as soon as it is out of sight,
  instead of at the next stage change.
- **Rain splashes** froze in place when a wet stage gave way to a dry one.
- **A missing next stage** at a stage change is now built on the spot instead
  of being skipped silently.

### Frame cost

On the development machine, without a profiler:

| Work per frame | Time |
|---|---|
| Road, roadside and city | 2–3 ms |
| Cars | 1–2 ms |
| Effects | 1–2 ms |
| HUD | 1.5 ms |
| Game logic | 0.15 ms |
| The renderer's own Python (estimated from a profile) | 3–5 ms |

That is about 10 ms of CPU a frame, which leaves room for 60 fps on a desktop
GPU.
- **Culling:** the renderer now tests every object against the view in one
  NumPy operation per pass instead of one call per object. That saved about
  4 ms (profiled) on Dawn Run.
- **Track map:** it is drawn with 64 strokes.

The development machine has no GPU. Its software renderer takes 40–140 ms a
frame, so the 60 fps target still has to be confirmed on real hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Both modes playable end to end on the engine: start, checkpoints, crashes, results, trophies, saves | Done; covered by tests |
| All four stages look like their mood-board frames | Done; see the Rebuild sheet |
| Same balance: the old balance tests pass | Done; they pass unchanged |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, sections 4.3b and D4 |
