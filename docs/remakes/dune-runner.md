# Dune Runner remake

**Phase 1 (Direction) is ready for review.** This is the third remake on the
Arcadium engine, after [Neon Highway](neon-highway.md) and
[Hyperdrive](hyperdrive.md). See [ENGINE.md](../ENGINE.md) for how every remake
runs.

![Target frame: dusk, rendered by the engine](media/dune-runner-target.jpg)

The target frame is rendered by the engine from code. It runs in a window with
`python tools/demos/dune_runner_target.py`:

- Space jumps, Down ducks, Left and Right change the speed, and H hides the HUD.
- `--look dawn`, `day` or `night` shows the other times of day.
- `--look cast` lines up the fox's three poses and every obstacle at its size in
  the game, with a sinkhole.

The mood board below collects the four times of day and their palettes, the cast,
the materials and today's version for comparison
(`tools/demos/dune_runner_moodboard.py` builds it).

![Mood board](media/dune-runner-moodboard.jpg)

## The pitch

A fox in a teal scarf sprints across an endless desert while the day turns
around it. Dawn warms to a white-gold midday, dusk throws long shadows across
the ripples, and night silvers the dunes under the moon. All the while it leaps
spires and cacti, ducks drones and clears sinkholes.

Today's Dune Runner is a side-on runner drawn in flat layers. The remake keeps it
side-on and keeps the run exactly as it plays. It becomes a real place: dunes
that recede into haze, buttes on the horizon, a sun and moon that cross the sky,
and shadows that move with them.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A fox with personality | A low-poly fox animated in code: a bounding run, a tucked leap that tilts with the jump, a flat scurry when ducking. Its scarf streams out further the faster it runs and glows at night. |
| Read every hazard | Every obstacle stands against open sand with its own colour and shape. A sinkhole is a dark throat whose far wall catches the light, so you see it coming. A drone's glowing eye says what to do: red, duck; amber, jump. |
| A day you can feel | One day every 110 seconds, as today: four distinct times of day, each with its own sky, light, shadows, haze and grade, blending smoothly from one to the next. |
| Same run, real world | The 2D rules, hit boxes, timing and speeds are unchanged; only the picture moves to 3D. |

## What carries over unchanged

- **Rules:**
  - jump, a held jump to clear sinkholes and duck;
  - the jump buffer and coyote time;
  - the speed ramp and the obstacle plans;
  - the score (distance) and the hints;
  - the day cycle and the secret words (Immortal, Nightfall, Autopilot, Turbo).
- **Modes:** the endless run and the daily challenge.
- **Progress:** best distance, the five trophies and save data.
- **Controls:** keyboard, gamepad, and the mouse and touch zones with swipes.

## Scale and camera

The run stays a side view, and the 3D world is laid out on the classic window:

- **Scale:** one metre is 100 of the classic window's pixels.
- **The fox:**
  - its hit box is 0.44 x 0.68 m standing and 0.64 x 0.32 m ducking;
  - a jump rises about 1.4 m;
  - the run goes from 3.6 to 11.4 m/s (13 to 41 km/h), a real fox's sprint.
- **Camera:**
  - level, 11.6 m from the run line and 1.95 m above the sand;
  - it always shows 12.8 m of run across the screen, as the classic window does,
    so reaction times are the same on every screen shape;
  - the fox sits a fifth of the way across, as today, with the sand line low on
    the screen.
- **Post:** filmic tone mapping, a light bloom (the scarf, the drones' eyes, the
  moon), a vignette and a grade for each time of day.

## The four times of day

| Time | Sky and light | Sand |
|---|---|---|
| Dawn | A painted violet-to-peach sky; a low sun behind the camera's left shoulder; soft, warm light | Dusty rose, with purple shadows |
| Midday | The physical sky, pale blue; the sun high; crisp short shadows | Pale gold |
| Dusk | A painted indigo-to-amber sky; the sun low over the camera's right shoulder; shadows 8 m long across the ripples | Rose and copper |
| Night | Stars and a full moon; cool moonlight that still casts shadows; the fox's scarf glows | Silver-blue |

The times follow today's keyframes, which fall at quarter-days of the 110-second
day. The light always comes from the camera's side, so whatever faces you is lit
and every obstacle reads against the sand.

## World

- **The run strip:**
  - a flat band of sand 7.5 m deep, with a trail packed down the middle where the
    ripples are flattened;
  - its texture follows the ground, so it never swims;
  - skirts under its seams with the dunes stop any crack from showing the sky.
- **Dunes:** behind the run they swell with distance into crests up to about
  7.5 m. In front they are low and gentle. They repeat every 100 m, out of sight.
- **Horizon:** sandstone buttes stand far off in the haze and drift slowly by.
- **Spires** (four sizes, as today): weathered points of layered sandstone,
  faceted, with ledges and rubble at the foot. Each is exactly as tall as its
  sprite and no wider.
- **Cacti:** ribbed saguaros, one with arms, each with a pink flower.
- **Drones:**
  - the hull is light on top and dark beneath, as in today's sprites;
  - a glowing lens bulges from the nose, with a spinning rotor, a tail fin and a
    thruster glow;
  - the blue drone flies at head height and is ducked; the amber skimmer, with
    teeth along its belly, skims the sand and is jumped;
  - both hulls are exactly their 0.62 x 0.22 m hit boxes.
- **Sinkholes:**
  - a ragged oval opening across the trail, never wider than its hit box,
    reaching across most of the strip;
  - from the side camera you look into it: sand slopes into a dark throat, and
    the sunlit far wall faces you;
  - the strip is cut around it, and a collar of the same sand fills the cut.

## The fox

- **Model:** low-poly parts lofted in code, with flat-shaded facets:
  - a torso and cream belly, a head with a cream jaw, ears with dark tips, eyes
    and a nose;
  - a bushy tail with a cream tip;
  - two-joint legs with dark socks;
  - the teal scarf.
- **Size:** 0.86 m to the ear tips (0.42 m ducking), about the height of
  today's sprite (0.90 and 0.43 m).
  - Like the sprite, it stands proud of its hit box.
  - Its body reaches the front and the top of the box all through the stride,
    so a hit always looks like a hit.
- **Poses:**
  - the run uses today's leg swing;
  - the jump tucks the legs and tilts with the vertical speed, as today's sprite
    does;
  - the duck flattens the body and keeps the paws on the sand with a little leg
    solver.
- **Scarf:** two tails stream from the knot, lifting and fluttering more with
  speed. At night the scarf glows, lighting the fox softly.

## Interface

The target frame shows a first HUD in the launcher's style:

- **top left:** speed with a bar, and the time of day as a sun travelling its arc
  towards night;
- **top centre:** distance and best;
- **top right:** the active secret words.

It is a sketch for the Interface phase, which designs the HUD, the start and end
panels and the launcher cover.

## Assets

Everything is made in code:

- the fox, spires, cacti, drones, sinkholes, dunes and buttes;
- the sand ripples (a seamless tile), the trail, the sandstone strata, the
  sinkhole walls, the drones' two-tone hulls and the moon;
- the skies.

No asset needs a licence.

## Engine work

- **Done for this phase:** nothing new. The painted dawn and dusk skies use the
  night sky with its stars off. The moon is a far sphere that ignores the fog
  (`Material.fog`).
- **Needed in Rebuild:**
  - a sky that moves smoothly through the day: either an environment that blends
    two skies, or a sky re-rendered in steps as the sun moves (each step is one
    compute pass);
  - the run strip rebuilt with a hole when a sinkhole spawns (a few quads);
  - the obstacles and the day cycle driven by the game, and the HUD wired to the
    game state.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for
the first two remakes. The scene is light: about 60 draws, two shadow cascades
and at most two point lights.

## What the Rebuild phase must deliver

- **Playable:** the run end to end on the engine, with daily challenges,
  trophies, secret words and saves.
- **Matches the target:** the four times of day look like their mood-board
  frames, with the light moving smoothly between them.
- **Fair hits:** a crash happens when the fox visibly touches an obstacle, and a
  sinkhole swallows it only when it is visibly over the hole.
- **Same balance:** the rules and numbers are unchanged. The tests that play
  every game still pass, and new tests pin the sizes, heights and timing.
- **Fast enough:** 60 fps in the local tests.
