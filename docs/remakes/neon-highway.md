# Neon Highway remake: direction

**Phase 1 of 5 (Direction), for approval.** The next phase (Rebuild) starts once
this direction is approved. See [ENGINE.md](../ENGINE.md) for how every remake
runs.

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
