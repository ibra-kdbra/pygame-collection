# Dune Runner remake

**Phases 1 to 4 (Direction, Rebuild, Feel, Interface) are approved; phase 5
(Playtest) is ready for review** (see [Playtest](#phase-5-playtest) at the end). This is the third remake on the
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
| Same run, real world | The 2D rules, hit boxes, timing and speeds are unchanged; only the picture moves to 3D. (The [playtest](#phase-5-playtest) then changed a few, in both windows.) |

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
  - its hit box is 0.44 x 0.68 m standing and 0.54 x 0.32 m ducking (0.64 before the playtest);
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
| Midday | A painted sky, deep blue overhead and pale at the horizon (a physical sky in the Direction frames); the sun high; crisp short shadows | Pale gold |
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

## Phase 2: Rebuild

![Start, dawn, midday, dusk, night, a drone ducked, a sinkhole and a crash, played in the engine window](media/dune-runner-rebuild.jpg)

The game now runs on the engine in the engine window:

- the desert in 3D;
- a day that moves through its four skies, with the sun and moon crossing them;
- the fox, spires, cacti, drones and sinkholes from the Direction phase;
- a new HUD.

The classic window (`arcadium --classic`) keeps the flat layers. Both windows run
the same game logic, so the obstacles, speeds, jumps, crashes, scoring, trophies,
secret words, saves and daily challenges are shared.

### How the game becomes a 3D scene

The game works in its 1280 x 720 frame. `arcadium/games/dune_runner/view3d.py`
reads that frame at 100 pixels to the metre:

- the fox at x = 0;
- the sand at y = 0;
- the run line at z = 0.

| Game value | In the 3D world |
|---|---|
| The fox's feet (`fy`) and its state (running, ducking, in the air) | The fox at that height, in the matching pose. Its stride follows the game's run clock; in the air it tilts with its vertical speed, as the classic sprite does |
| A spire or cactus sprite | The model of that sprite's size, centred where the sprite is |
| A drone's hit box, with its 4 px bob | The hull, exactly the size of the hit box, centred on it |
| A sinkhole's left edge and width | A hole cut into the run strip, as wide as the sinkhole |
| The sky's phase (with Nightfall's offset) | The two skies either side of it, blended; the sun or moon lighting the scene from its place in the day |

The ground stays put in the world and the camera travels with the fox:

- the sand's texture, the dunes, the pebbles and the buttes stay put;
- the buttes creep by with real parallax, 400 m away;
- a sinkhole has a fixed place in the world. The strip is rebuilt with a hole
  there when it comes, and again when it goes or the run nears the end of the
  140 m built, a few quads each time.

### The day

- **Skies:** all four are painted by the same gradient shader. Midday's is now
  painted too; in the Direction frames it was the physical sky. Two gradient
  skies blend exactly into the sky between them.
- **Blending:** a new engine feature, `EnvironmentBlend`, cross-fades two
  environments every frame: their skies, their reflections, their diffuse light
  and their stars. Only the four skies are ever built, once per window, and kept
  between runs.
- **Light:**
  - the sun rises just before dawn, climbs to 60° at midday and sets just after
    dusk;
  - the moon takes over for the night;
  - both cross from left to right on the camera's side, so whatever faces you is
    lit and shadows fall away across the sand;
  - the sun warms as it sinks.
- **Sun and moon on screen:**
  - they cross the screen as in the classic window, rising from behind the far
    dunes on the left and sinking behind them on the right;
  - at their highest they pass under the distance;
  - the sun glows deep orange at the horizon and pale gold up high.
- **Night extras:** stars fade in, and the fox's scarf glows and lights it
  softly.

### What changed in the game logic

No rule or number changed. Two things in `game.py` now depend on the window, and
one is new in both:

- **Pointer:** the mouse and touch zones (tap above the line to jump, hold below
  to duck) read the engine window's UI pixels.
- **Effects:** dust, sparks and floating numbers are placed with the engine's
  camera. The classic frame maps onto the run line exactly, at every screen
  shape.
- **Speed in km/h (both windows):** the speed now shows in real km/h at 100 px to
  the metre, from 13 to 41 km/h, a fox's sprint. Until now the game showed the
  pixel speed divided by 8, so a top speed read 142 km/h.

New tests:

- **`tests/test_dune_runner_3d.py`:**
  - the frame mapped onto the run line;
  - obstacles placed where the game tests them, and each drone's hull on its hit
    box;
  - the fox's pose;
  - a sinkhole cut into the strip, which stays put while it slides by;
  - the day's skies and light;
  - the pointer zones;
  - falling into a sinkhole, a crash through to the results, and a restart;
  - the same random numbers in both windows, so a daily challenge plays the same
    in each.
- **`tests/test_engine_3d.py`:** the environment blend.

### Camera

| | Classic window | Engine window |
|---|---|---|
| View | Flat layers, 1280 x 720 | Side on, level, 11.6 m from the run line and 2 m up |
| Run across the screen | 12.8 m (1280 px) | 12.8 m at every screen shape |
| Depth | Two parallax layers | Dunes to 120 m, buttes at 400 m, the sky beyond |

The screen shakes on a crash, as in the classic window.

### Interface

Drawn at the screen's resolution in the launcher's style, as in the target
frame:

- **top left:** a card with the speed in km/h and a bar, and the time of day: the
  sun or moon on its arc, and the time left until night (or until dawn, by
  night);
- **under the card:** the secret words that are on, and a note when a run won't
  be saved;
- **top centre:** the distance and the best;
- **over each drone:** chevrons, up for a skimmer to jump and down for a drone to
  duck, as in the classic window;
- **moments:**
  - the first-run hints for drones and sinkholes;
  - the dashed line between the mouse and touch zones;
  - the start prompt with the controls for the device in use;
  - Immortal's ring round the fox;
  - shooting stars at night.

Trophy notices appear in the bottom-left corner.

### Performance

- **CPU work:** the 3D view takes about 3 ms of Python a frame on the development
  machine, before the HUD. The scene is about 50 draws, with about 45 more into
  the shadow map, plus the HUD.
- **Not yet measured on real hardware.** The development machine has no GPU, and
  its software renderer takes about 360 ms a frame at 1920x1080. The 60 fps
  target has to be checked on a real GPU; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Feel:**
  - dust kicked up in 3D (the classic 2D puffs for now) and speed streaks;
  - the crash in 3D: the fox tumbles, or slides into the sinkhole (it stops where
    it hit, for now);
  - sound for the run, the wind and the day;
  - camera kicks and gamepad rumble.
- **Interface:**
  - motion in the HUD;
  - a start panel;
  - results that name the time of day;
  - the launcher's cover art.
- **Playtest:**
  - bots measuring how well the visible fox and obstacles match their hit boxes
    (a tapering spire is narrower near its tip than its rectangle, as in the
    classic sprite);
  - how readable obstacles are at night;
  - the frame rate on real GPUs.

### How to review

```bash
arcadium --game dune_runner
```

```bash
python tools/dune_runner_shots.py
```

The second command runs the game in the engine window with its own autopilot (the
Autopilot secret word). It saves the start, dawn, midday, dusk and night, a drone
ducked, a sinkhole cleared, a crash, and the sheet at the top of this section
(1920x1080 by default).

## Phase 3: Feel

![Dust at speed, a take-off, a landing, a slide under a drone, a skimmer's wash, a sinkhole, a tumble and the fox knocked out](media/dune-runner-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/dune_runner/sound.py`).

- **Wind** rushes past in three layers, a low breath to a bright hiss,
  crossfaded by speed. It idles on the start screen and dies away after a crash.
- **The desert's air:** a soft breeze that swells and eases by day, giving way
  to crickets at night (three of them, chirping at their own pace).
- **Drones:** the blue drone buzzes and the amber skimmer growls. Each grows
  louder as it nears and pans across as it passes.
- **Footfalls:** soft thuds in the sand, two to a stride, one paw then the
  other; a quicker, lighter patter when ducking.
- **Moments:**
  - **landing:** a thump, heavier for a harder landing;
  - **ducking:** a slide of sand as the duck begins;
  - **clearing something in the air:** a whoosh as it rushes by underneath;
  - **falling into a sinkhole:** sand pouring after the fox.
- **The crash's freeze-frame:** the continuous sounds hold through it rather
  than cutting out; they stop by themselves when the game is paused or closed.

### The fox

- **Blends between poses** over a tenth of a second: running into a duck and
  back, and landing out of a jump.
- **Squash and stretch:** it stretches as it springs and squashes as it lands,
  settling with a small bounce.
- **Crash:** it is knocked flying back over its tail, bounces twice on the sand
  and comes to rest feet up. The ground coasts on, carrying it back.
- **Sinkhole:** it drops nose first into the dark throat, below the classic
  window's slump.
- **Results:** in the engine window they wait 1.8 seconds instead of 0.9, so the
  tumble plays out first.

### Camera

- **Jumps:** it rises a little with the fox (a sixth of its height), easing in
  and out.
- **Hard landings:** a dip that springs back.
- **Crash:** it moves in on the fox wherever it was knocked to, and looks down
  into a sinkhole.
- **Reduced motion:** no rise, no move in, milder dips, and no wind streaks.

### Effects in the 3D world

`games/dune_runner/effects3d.py`:

| Moment | Effect |
|---|---|
| Every footfall | A puff of sand behind the paw and a few grains flicked back, more at speed |
| Take-off | Sand sprays back from the hind paws |
| Landing | Dust rolls out to both sides and sand is thrown up |
| Ducking | A burst of sand as it drops, then a low trail behind its belly |
| A skimmer passing | Its rotor blasts the sand under it into a swirl |
| Over a sinkhole | Its rim crumbles: grains pour over the edge into the dark |
| Near top speed | Wind streaks race past, faster than the ground |
| Crash | A burst of sand, with chips of rock or bits of cactus, or a drone's sparks and a flash of light |

- **Dust:** soft cards of the sand's colour, a little paler (dust in the air
  catches the light), lit by the sun or moon like everything else. They are
  see-through, so they cast no shadows.
- **Carried back:** whatever is thrown into the world is carried back as the
  ground slides past.
- **Engine window only:** the classic window's 2D dust is switched off there.

### Gamepad rumble

- **Crash:** a strong rumble; falling into a sinkhole, a long low one.
- **Landing:** a thud, stronger for a harder landing.
- **Take-off, a duck and each hundred metres:** a light tap.

### Fairness

No rule or number changed. Sound, rumble and effects use their own random
numbers, so a daily challenge still plays the same in both windows; the test for
that now runs with all of them on.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested
  for seams, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/dune_runner_shots.py --feel`
stages each moment above and saves the sheet at the top of this section.

## Phase 4: Interface

![The start panel for keyboard and for touch, a hint with its key, a new best, dusk arriving, a secret word, the end title and the results](media/dune-runner-interface.jpg)

### The HUD moves

`games/dune_runner/hud3d.py`:

- **Distance:** it pops at every hundred, flashing amber; the classic window's
  floating "100" stays in that window. Once the run passes your best, it turns
  gold and "New best" replaces the best below it.
- **Speed:** the number eases up and down instead of jumping, and the bar
  shimmers while Turbo is on.
- **Time of day:**
  - the card shows the day's number and counts down to night (or to dawn, by
    night), pulsing in the last five seconds;
  - the sun or moon glows on its arc;
  - as each time of day arrives, its name slides in below the distance: "Dawn"
    with the day's number, "Midday", "Dusk", "Night".
- **Secret words:** turning one on or off brings a banner with its name and what
  it does, and its chip slides in under the card. The classic window keeps its
  floating text.
- **Hints:** the first-run hints for drones and sinkholes show the key to press
  for the device in use (↓, Space, Hold Space; A and Down on a gamepad; tap
  above or hold below on touch). They slide down out of the way of a banner.
- **Drones:** the chevrons over them bob the way to go.
- **Mouse and touch:** the line between jumping and ducking is labelled at its
  end ("Tap above · Jump", "Hold below · Duck"). Every tap ripples where it
  lands: amber above the line, teal below.

### Start and end

- **Start panel:**
  - the time of day the run starts in and the day ("Dawn · Day 1"), with "Daily
    challenge" on a daily;
  - what to do;
  - the controls for the device in use;
  - a breathing prompt that invites the start.

  It fades as the run begins.
- **End title:** after a crash, a title settles over the scene before the
  results:
  - "Wiped out" (a spire or a cactus);
  - "Zapped" (a drone);
  - "Swallowed" (a sinkhole);

  with the time of day, the day and the distance under it.

### Results

In both windows the results now:

- take their title from what ended the run;
- say when the run ended, as the time of day and the day ("Dusk, day 2").

The four stats shown are the time, when the run ended, the top speed and how
many obstacles were dodged.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered
from the game: the fox in mid-leap over a saguaro at dusk, with a drone
coming (`arcadium/assets/covers/dune_runner.jpg`, credited in
`assets/CREDITS.md`). The cover drifts slowly; without the file, the old drawing
comes back. `python tools/dune_runner_shots.py --cover` renders it again.

### Not verified here

- **Touch:** the tap ripples and the zone labels have not been tried on a touch
  screen.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/dune_runner_shots.py
--interface` stages each moment above and saves the sheet at the top of this
section.

## Phase 5: Playtest

![The obstacles at dusk and at night, before and after](media/dune-runner-playtest.jpg)

### How it was measured

`tools/dune_runner_playtest.py` runs the real game logic, on every core, in about
a minute. The full tables are in [dune-runner-playtest.md](dune-runner-playtest.md).

- **Is every run passable?** Checked exactly, not by a bot. Along whole generated
  runs, the tool follows every state the fox could be in, frame by frame:
  standing, ducking, and every height and speed of every jump. If none is left,
  the game made an impossible situation.
- **How far do players get?** Three bots, each with a reaction time and a timing
  error:

  | Player | Reacts in | Timing error |
  |---|---|---|
  | Expert | 0.18 s | 20 ms |
  | Average | 0.28 s | 45 ms |
  | Novice | 0.42 s | 80 ms |

  They know what each obstacle needs and never tire, so they measure timing, not
  attention.
- **Do hits look like hits?** The visible fox against every visible obstacle, at
  every distance and height, beside the hit boxes.
- **Can you see it?** Each obstacle's colour against what is behind it, at eight
  times of day.
- **Is a daily challenge the same for everyone?** Sixteen dailies, run by
  different bots at 30, 60 and 144 frames a second.

### What it found, and what changed

Everything here except the colours changed in both windows.

1. **Every run is passable, and every crash was avoidable.** In 40 minutes of
   generated runs (1,836 obstacles, a quarter of the runs with Turbo) there was no
   impossible situation. None of the bots' 22 crashes was unavoidable: the last
   way out was still open at least 0.7 s after the obstacle came on screen.
2. **Daily challenges were not the same for everyone.** The course shared its
   random numbers with the jump sound's pitch, the shooting stars and the dust, so
   each jump changed what came next. Two players on the same daily parted ways
   after 39 obstacles.
   - **Change:** the course has its own random numbers and its own clock, which
     runs in fixed steps whatever the frame rate.
   - **Result:** all 16 dailies are identical for every bot, at every frame rate.
3. **Rocks hit where there was only air.** One box covered a whole group of
   spires, with the air between and above the shorter points.
   - **Change:** each point of rock has its own boxes, and so do the cactus's
     trunk and arms. They all lie inside the old box, so nothing got harder.
   - **Result:** for the groups, the widest gap at a hit fell from 20 cm to 4 cm,
     and hits with air showing from 1 in 10 to 1 in 100.
   - **Ducking** no longer reaches further back than standing. Dropping into a
     duck just past a rock could hit the rock behind you.
4. **Obstacles faded into the sand at dusk and at night.** The rocks were blue on
   blue at night (a colour difference of 7 to 12, where 10 is plain at a glance),
   and the amber skimmer matched the dusk sand (5).
   - **Change:** at night the rocks are pale and warm, with a faint glow of the
     day's heat, and the drones' hulls carry a little of their own light. The
     small rocks that are only scenery take the sand's colour.
   - **Result:** the lowest score is now 15, and 23 at night.
5. **The first seconds asked for the hardest timing.** The slower the fox, the
   longer it is over a rock, so the safe moment to jump was shortest at the start:
   252 ms for a cactus with arms, against 380 ms at top speed.
   - **Change:** the run starts a little faster (420 px/s instead of 360), and the
     tall rocks and the groups come about six seconds later. The top speed is the
     same.
   - **Result, over 100 novice runs:** crashes in the first 15 seconds fell from
     20 to 7, and runs that reached night rose from 25 to 38.
6. **Mashing jump crossed any sinkhole.** Landing on nothing gave the same grace
   as running off the edge, so the fox could bounce across a hole 20 m wide.
   - **Change:** a fox that comes down over a sinkhole falls in. The grace at the
     edge is unchanged.

### Difficulty

- **Novice:** 41 s (median), into the first dusk. 2 of 16 runs pass 3,000.
- **Average:** all 16 runs pass 3,000 (about two minutes), and 10 are still going
  after 330 s. Late sinkholes end most of the others: the widest leaves 152 ms to
  jump.
- **Expert:** all 16 runs are still going after 330 s.

Late in a run the timing gets easier for rocks and harder for sinkholes. What
usually ends a long human run is attention, which the bots don't model, so the
late game is left as it was for human playtesting to judge.

### Found in review

An independent review of the code found that a daily could still differ between
frame rates, in about 1 comparison in 40, when an obstacle came due right at a
change of difficulty. The course's own clock (item 2) is the fix. It found nothing
else.

### Frame cost

On the development machine, near top speed, the Python work of one frame:

| Work per frame | Time |
|---|---|
| Ground, sinkholes and pebbles | 0.9 ms |
| Mesas, sun and moon | 0.2 ms |
| Obstacles and drones | up to 0.3 ms |
| Fox | 1.4 ms |
| Effects and motion | 0.3–0.4 ms |
| HUD | 1.2 ms |
| Game logic | 0.1 ms |
| The renderer's own Python (about 50 draws) | about 1–3 ms (estimated from Neon Highway) |

That is about 5 to 7 ms of a frame's 16.7 ms at 60 fps. The development machine
has no GPU, so 60 fps still has to be confirmed on real hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Playable end to end on the engine, with daily challenges, trophies, secret words and saves | Done; covered by tests |
| The four times of day look like their mood-board frames, with the light moving smoothly | Done; at night the rocks are now paler than the mood board's, so they can be seen |
| Fair hits: a crash when the fox visibly touches, a sinkhole only when it is visibly over the hole | Done; measured above |
| Same balance, with tests pinning sizes, heights and timing | Done, with measured changes in both windows: smaller hit boxes, a gentler opening, and no bouncing over sinkholes |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D11 and D14 |
