# Hyperdrive remake: direction

**Phase 1 of 5 (Direction), for approval.** The next phase (Rebuild) starts once
this direction is approved. See [ENGINE.md](../ENGINE.md) for how every remake
runs, and [neon-highway.md](neon-highway.md) for the first remake done this way.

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
