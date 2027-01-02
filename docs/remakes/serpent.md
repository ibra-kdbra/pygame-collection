# Serpent remake

**Phases 1 to 4, Direction, [Rebuild](#phase-2-rebuild), [Feel](#phase-3-feel) and
[Interface](#phase-4-interface), are approved. [Phase 5, Playtest](#phase-5-playtest), is ready for
review:** made-up players measured the game, and it now waits a moment before something deadly,
understands quick hands, and slows everything when it says so. This is the fifteenth remake on the
Arcadium engine.
Before it came [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md), [Lantern Maze](lantern-maze.md),
[Marble Garden](marble-garden.md), [Skyline Stack](skyline-stack.md),
[Tumble Block](tumble-block.md), [Neon Arena](neon-arena.md),
[Ember Depths](ember-depths.md), [Astro Drift](astro-drift.md),
[Paddle Duel](paddle-duel.md) and [Blockfall](blockfall.md). See [ENGINE.md](../ENGINE.md) for how
every remake runs.

![Target frame: a green serpent with golden diamonds on its way to a mandarin, on the tiled floor of the Palm House, rendered by the engine](media/serpent-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/serpent_target.py` lets you play it:

- The arrows steer.
- 1 to 3 change the house, and with it the mode: Classic, Wrap and Maze.
- H lets the serpent find its own way, and takes it back.
- R starts again, and F1 hides the interface.
- `--look lily`, `night`, `shift` or `long` opens on another scene: the other two houses, new pots
  that come up out of the floor, and an old serpent.
- `--look close`, `closenight` and `swim` show the serpent from nearby. `--look fruit` lines up all
  that it eats, and `--look coats` all three serpents.

The mood board below collects the three houses and their palettes, the serpents, the fruit and
today's version for comparison (`tools/demos/serpent_moodboard.py` builds it).

![Mood board](media/serpent-moodboard.jpg)

## The pitch

A botanical garden has a great house of glass, and somebody lives in it whom no visitor has ever
seen. When the doors are shut and it is quiet, the serpent comes out from under the leaves and looks
for what has fallen down.

Today's Serpent is a green tube on a dark field. It plays well: the tube glides, turns are kept for
the next cell, and the maze gives you fair warning. All of that stays. The remake gives it a body
that is alive, and three places that are worth looking at.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A serpent that is alive | It winds as it goes, flicks its tongue, looks about, and is thicker where it has just swallowed something. |
| A house for every mode | Each mode has its own light, its own floor and its own serpent. What ends a run there, or doesn't, is part of the place. |
| Clear at a glance | A tile is a cell. The floor is calm and the edge is plain, and nothing that grows there hides a cell. |
| Same rules, same scores | Steps, speeds, points and streaks are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** the field of 28 by 18 cells, the speed that rises with every fruit, and two turns kept
  ahead.
- **Modes:** Classic, where the edge is deadly; Wrap, where there is none; and Maze, whose walls
  change every five fruits.
- **Points:** ten for a fruit times the streak, more for a golden one the sooner you get it, and 25
  for the one that slows everything down.
- **Progress:** saves, high scores, the daily run and the trophies.
- **Controls:** arrows and WASD, gamepad, tapping and swiping.

Nothing in the rules (`game.py`, `layouts.py`) changed for this phase. The target scene plays by them.

## Scale and camera

- **Scale:** a tile is 25 cm wide, and the floor 7 by 4.5 m. A young serpent is 70 cm long, and an
  old one can be 18 m.
- **Camera:** it looks down at 58 degrees from the horizontal, through a long lens. So the rows stay
  level, and the near ones are only a little bigger than the far ones.
- **It may sway a little,** and then what stands on the floor moves against it. The floor itself stays
  where it is, to less than half a percent of the picture. Tests measure that.
- **The whole floor is always in the picture,** with its edge, on every shape of screen from 32:9 to
  an upright 9:16. Other shapes see more of what grows around it.
- **What it costs:** a cell is 50 to 57 pixels wide at 1080p, from the back to the front. Today it is
  48 everywhere.

## The three houses

Today all three modes have the same dark board. Now each has a place of its own.

| House | Mode | Light | Floor | Edge | Around it |
|---|---|---|---|---|---|
| The Palm House | Classic | Late afternoon, with the shadow of the roof and of palms | Cement tiles with a leaf in each | A kerb of mossy stone: whoever touches it is dead | Monstera, bananas, ferns and red flowers |
| The Lily House | Wrap | Dusk, and lamps under the water | Glass mosaic under a hand's breadth of water | A rope with red and white floats: the serpent dives under it | Giant floating leaves, papyrus and blue flower spikes |
| The Night House | Maze | Moonlight, and the light of the plants | Slate | A kerb, as deadly as the first | Leaves, toadstools and flowers that shine |

- **In the Lily House you see how Wrap works.** What goes under the rope on one side is on its way up
  on the other. No line has to explain that.
- **In the Night House a pot is a wall.** Each stands on one cell, with a brass rim, and its plant
  throws light on the floor around it. New ones come up out of the floor during the two seconds of
  warning, so you see where they will be.

## What things are made of

- **The serpent's skin** is made of scales that lie over each other like roof tiles. Every one has a
  single colour, and the diamonds on its back are made of whole ones. They shimmer: which colour they
  throw back changes with the angle, as on a beetle.
- **Its body** is one smooth shape, made anew in every frame. It follows the head and never slides
  sideways over the floor. The head is always exactly where the rules have it, and the corners get
  rounder with the distance behind it.
- **Four fruits** that are worth the same: a mandarin, a strawberry, a plum and a dragon fruit.
- **The golden one** is a star fruit. Seen from the end it is the star that it is in today's game,
  and a ring around it shows how long it will stay.
- **The slow-motion pickup** is a snail.
- **The plants** are leaves with their pictures cut out. Light comes through them, and they move a
  little in the air.

## Can you see it at a glance?

Measured in all three houses, for the serpent on 48 cells and for each thing it eats in six places, in
sun and in shadow. The number is how different it looks from the bare floor, on a scale (OKLab) where an
eye just notices 2:

| | Least, all colours | Least, colour-blind eyes | On average |
|---|---|---|---|
| The serpent | 10 | 8 | 26 to 35 |
| Fruit | 14 | 13 | 18 to 50 |

- The serpent's least is near the tip of its tail.
- **No two things it eats have the same outline,** also as black shapes. Tests keep it that way.
- Whether that holds at full speed is for the Playtest to measure.

## Interface

The target frame shows a first interface, made like the enamel labels that stand beside the plants in a
botanical garden:

- **on the left:** the house, the mode and the hour;
- **in the middle:** the score, and below it the streak with the time that is left for it;
- **on the right:** length, fruit and speed.

This was a sketch. The labels are gone: see [phase 4](#phase-4-interface).

## Found in today's game

To be put right in the engine window by Rebuild:

- All three modes look alike. Only the colour of a thin line tells you whether the edge kills you.
- In their last 2.5 seconds the golden fruit and the slow-motion pickup blink, and half of the time
  you can't see them at all.

For the Interface phase:

- "Speed up" is announced after every fourth fruit for as long as a run lasts, and the number goes up
  with it. But from the 28th fruit on nothing gets faster any more.

For the Playtest to measure:

- how long runs last in each mode, and what ends them;
- how often a run ends because a turn came a moment too late, and whether the game should forgive that;
- whether the golden fruit can always be reached in time;
- who gets which trophy.

[Phase 5](#phase-5-playtest) has the answers.

## Assets

Everything is made in code:

- three serpents, four fruits, a star fruit and a snail;
- nine kinds of plants, among them bananas, papyrus, giant floating leaves and toadstools;
- cement tiles, glass mosaic, slate, mossy stone, soil, water and glazed pots.

No asset needs a licence.

## Engine work

Done for this phase:

- **Shimmer** (`Material.shimmer`, `film`): thin layers one over the other, whose colour changes with the
  angle. For scales, beetles, a pigeon's neck, oil on water.
- **Meshes that move** (`mesh.Moving`): a shape that is another one in every frame, with as many points as
  it needs. For snakes, ropes and flags.

Needed in Rebuild:

- the game's own state driving the scene in the engine window, in all three modes;
- fruit that is seen to be snapped up, a serpent that is seen to hit something, and pots that sink into
  the floor when the maze changes;
- fingers and the mouse read on the floor, which is now seen at a slant;
- fewer shadows from plants that are far away: most of what the sun's shadow map draws is never seen.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first fourteen
remakes. The most that any of the scenes of the target took in one frame at 16:9:

- 53 draws, and 58 into the sun's shadow map;
- about 300,000 triangles that are seen, and 650,000 for shadows;
- 20 lamps at once, none of them with shadows. In the Night House up to 170 more light the floor, all
  drawn in one go.

Working out the serpent's body takes 0.6 ms for ten cells, 1.2 ms for forty and 2.9 ms for a hundred and
twenty on the development machine. No real GPU has run any of it yet.

## What the Rebuild phase must deliver

- **Playable:** all three modes end to end on the engine, with scores, trophies, saves and the daily run,
  by keyboard, gamepad, mouse and touch.
- **Matches the target:** the three houses look like their mood-board frames.
- **Same game:** steps, speeds and points are unchanged, and the tests that play the game still pass.
- **Clear at a glance:** the serpent, the fruit and every wall stand out in every house.
- **No jumps:** the body moves smoothly at every speed, around every corner and under the rope.
- **Fast enough:** 60 fps in the local tests, with a serpent of a hundred cells as well.

## Phase 2: Rebuild

![Before the first step; on the way to a fruit; a bite; a golden fruit; an old serpent; a blow against the edge; the leaves it turns into; the results; swimming in the Lily House; across the open edge; a snail has been eaten; a long one in the water; the Night House; new pots on their way up; the new maze; a blow against a pot, played in the engine window](media/serpent-rebuild.jpg)

The game now runs on the engine in the engine window, from the first step to the results:

- all three modes, each in its own house: Classic in the Palm House, Wrap in the Lily House, Maze in
  the Night House;
- the serpent exactly where the rules have it, or on its way there;
- keyboard, gamepad, mouse and fingers;
- a first version of the interface.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game logic,
so scores, trophies, saves and the daily run are shared.

### What you see

| Moment | What you see |
|---|---|
| Before the first step | The serpent lies there and looks at the fruit. It turns round where it stands if you send it the other way |
| A fruit | It falls down, bounces once and lies still. In the Lily House it floats |
| A bite | The fruit is pulled into its mouth, juice splashes, and a lump travels through the body to the tail |
| Something ahead | Its head waits before a wall, a pot or its own body, for as long as the rules still let it turn |
| Golden fruit and snail | A ring runs down around them. In their last seconds they get restless, but they never vanish |
| Everything is slow | The picture turns cooler and paler, and the plants sway more slowly |
| The open edge | It goes under the rope on one side and comes up on the other |
| The maze changes | The old pots sink, and frames show where new ones will stand. When the time is over they rise. (Until [phase 5](#phase-5-playtest) the old ones stood until then) |
| A blow | It hits what is in its way, recoils, and turns into leaves from its head to its tail |

- **Reduced motion:** the camera, the plants and the water stand still, and nothing falls, bounces or
  shakes.

### Clear at a glance

- **Every cell can be seen.** Two big leaves at the front used to hide a few cells of the last row. A
  plant that would hang in front of the floor now steps aside, and a test looks at every cell of the
  edge in every house. A fruit right behind a pot is seen as well, in every maze.
- **Every fruit stands out.** Measured in the running game against the floor right around it (2 is just
  noticeable): at least 8 in the Palm House, 17 in the Lily House and 12 in the Night House. For three
  kinds of colour blindness it is at least 5.
- **Trophies are told beside the score.** They used to stand over the lower edge of the floor.

### Steering

- **A tap or a click** beside the head turns it that way. Because the floor is seen at a slant, the game
  works out which place on the floor you touched, instead of comparing points on the screen.
- **A swipe** works anywhere, and counts as soon as it is long enough. A finger that stays down can turn
  one corner after another.
- **Two thumbs** don't get in each other's way: the next one may come down before the last one is up.
- **The first tap or swipe** says where the serpent goes first. Before, a tap always sent it to the
  right.

### Loading

- **The first run in a house** could begin about 3 seconds after it was chosen, on the development
  machine. Until then you read the house's name, and no time runs.
- **Playing again begins at once.** The last two houses stay ready.

### What changed in the game logic

No speed, point or rule changed. Four things are better in both windows:

- **No leap when slowness ends.** The serpent used to skip up to a third of a cell at that moment. Now it
  goes on from where it is, only faster.
- **The daily run is the same for everybody.** Which cell a fruit falls on used to depend on how long you
  took for the ones before. Now the tenth fruit has dice of its own. If your serpent lies on that cell,
  it falls somewhere else.
- **The time in the results** begins with your first step, not while you still look around.
- **Fingers and mouse**, as described above.

### Speed

The most that one frame took, with a serpent of a hundred cells, a full maze and the next one coming up:

- about 360,000 triangles seen in 58 draws, and 490,000 in 57 for shadows. In the Direction phase it was
  650,000: plants far away and leaves on the water don't throw shadows any more;
- about 7 ms on the development machine to lay everything out, serpent included. In the other two houses
  it was 4 to 6 ms.

No real GPU has run it yet, so 60 frames per second still have to be confirmed.

### Tests

`tests/test_serpent_3d.py` plays it:

- both windows play the same run with the same keys, frame by frame, in all three modes;
- whole runs with frames of different lengths, in which neither head nor tail ever moves further than its
  speed allows, also when it starts, turns, goes under the rope or runs into something;
- what can be eaten is never out of sight, and no leaf hangs before the floor;
- pots never stand higher than a warning before they are walls;
- keys, taps, swipes, two thumbs, and a finger that was down before a pause;
- a serpent of two hundred cells.

`python tools/serpent_shots.py` stages the sixteen moments in the picture above.

### Left for later

- **Feel:** the houses, the serpent and the fruit had no sounds of their own, a gamepad didn't shake, and
  nobody else lived in the glasshouse. [Phase 3](#phase-3-feel) did all three.
- **Interface:** the final HUD, how a run opens and ends, and the "Speed up" that went on being counted
  when nothing got faster any more. [Phase 4](#phase-4-interface) did all of it.
- **Playtest:** how long runs last, what ends them, and whether the game should forgive a turn that comes
  a moment too late. [Phase 5](#phase-5-playtest) measured it.

## Phase 3: Feel

![A mouth that opens before a fruit; a golden fruit on its way down, with light running along the scales; a hiss, because that was close; juice on the tiles; the shadow of a bird; the gecko on the edge; a fruit falling into the water; a fish coming up; a dragonfly; new pots; fireflies; a blow against the edge](media/serpent-feel.jpg)

The glasshouse is quiet, and somebody is in it who ought not to be there. Everything that happens is heard
once, and in between it is silent.

### What you hear

There is no song any more, there are no instruments, and nothing runs on underneath, as in the other new
remakes. What was learnt there holds here as well: a steady noise is heard as running water. The song that
Serpent had is gone from both windows.

| What | What you hear |
|---|---|
| A turn | Scales over cement, through water or over slate, as soft as anything gets |
| A fruit comes down | A thud on the tiles and a smaller one, or a plop in the water, when you see it land |
| A bite | Teeth through a skin, juice, and a gulp. Every one in a row is a little higher |
| The golden fruit | Two bites, and its seeds on the floor |
| The snail | Drops that fall slower and slower. While everything is slow, everything sounds deeper too |
| Slowness ends | Drops that fall faster and faster |
| It gets faster | The end of its tail rattles, for as long as it really gets any faster |
| A turn at the last moment | It hisses |
| New pots | Stone grinds under the floor for as long as the warning lasts, and then clay is set down |
| The end | A blow against stone, clay or itself, then leaves, then a door. All of it before the results open |

Now and then one thing of the house is heard by itself: a bird, drops from the roof, iron that cools, a
leaf and the gecko in the Palm House; fish, drops, a frog and a dragonfly in the Lily House; crickets, an
owl, a moth and a frog in the Night House. Each comes from where it is in the picture.

`tools/audio/more_effects.py` makes all 33 sounds, out of recordings that are in the repository already
and a few that are worked out. `sound.py` says when each is heard.

### What you see

- **Its head has jaws.** The mouth opens on the last step before a fruit, the head darts out for it and
  snaps shut, and it chews once more and swallows. It blinks, tastes the air more often when a fruit is
  near, and shuts its eyes when it is hurt.
- **Light runs along its scales** after a bite, from its head to its tail, in the fruit's colour. It is
  brighter the more you eat in a row.
- **Juice** stays on the tiles for a few seconds and dries. In the water there are rings instead, and a
  wake behind its head.
- **A blow** takes the colours out of the picture for a moment.
- **Who else is there:** a gecko that runs along the edge, butterflies, fish in the dark water, frogs, a
  dragonfly, moths and fireflies. Something loud drives them off.
- **Nobody is ever in front of the floor.** A test follows everybody for minutes and looks from where you
  look. Only the shadow of a bird or an owl crosses the floor.

### What you feel

A gamepad shakes for turns, bites, the golden fruit, the snail, new pots, a close call and the blow, each
as strong as it matters. Nothing small cuts short what matters more.

- **Reduced motion:** the mouth stays shut, nothing runs along the scales or flies about, and visitors
  hold still. Every sound stays.

### What changed in the game logic

No speed, point or rule changed. The results open up to 0.7 seconds later after a short run, so that you
see and hear how it ended.

### Also put right

- **Dust was never seen.** Since the Rebuild, what should have risen from the floor was turned away from
  the camera.

### Measured

- The real game was played for 40 seconds in every house, and its sound mixed as the game asks for it. It
  is silent for 68 to 78% of the time. Bites stand at about -27 dB, a fruit that lands at -33, a turn at -38
  and the house at -35 to -41. Nobody who made it could hear it, so please listen.
- Working out a frame takes 2 to 9 ms on the development machine, up to 2 ms more than in the Rebuild. The
  most was a serpent of a hundred cells in a full maze with everything happening at once: 79 draws, and 72
  for shadows.

### Tests

`tests/test_serpent_feel.py`: what is heard at every moment and what is not, in which order and from which
side; that the houses are silent most of the time; that a mouth opens for a fruit and for nothing else, and
never reaches into a wall; where the visitors are; and what the gamepad is told.

`python tools/serpent_shots.py --feel` stages the twelve moments in the picture above.

### Left for later

- **Interface:** the final HUD, how a run opens and ends, and the "Speed up" that went on being counted.
  [Phase 4](#phase-4-interface) did all of it.
- **Playtest:** how long runs last, what ends them, and whether the game should forgive a turn that comes
  a moment too late. The hiss already knew when that was. [Phase 5](#phase-5-playtest) measured it.

## Phase 4: Interface

![The serpent comes out from under the leaves; before the first step at night; what the ring round the next fruit is about; a golden fruit; new pots; top speed and a new best; a run that hit the edge; one that had shut itself in; a new best](media/serpent-interface.jpg)

**Words lie on the picture, and none of them on the floor.** The labels from the first sketch are gone. In
every shape of window a test measures where each word is: none covers the floor, a button or another word.

**Before the first step** the serpent comes out from under the leaves, over the stone edge, or through under
the rope in the Lily House. You never wait for it: press a key and it is there. The corner says the mode and
your best, and the foot how to begin on the device in your hands and what ends a run in this house.

**While you play**

- **On the left** the points, with the multiplier beside them. They turn golden when this is your best run.
- **On the right** how long it is, and its speed as eight scales that light up one by one.
- **A ring round the next fruit** shows how long your streak still holds. The golden fruit and the snail had
  one already, for how long they stay. So every ring says the same: get there before it closes.
- **In the middle** something is said only when there is something to say: new pots, or how long everything is
  still slow.
- **Four things are explained when they are first there:** the ring, the golden fruit, the snail and new pots.
  Each is explained twice, then never again. A trophy in the same place goes first, and the lesson waits.

**When it is over** a panel tells the run:

- **How it ended**, as a plan of the floor: the serpent as it lay, the pots, the fruit, and a ring where it
  ran into something.
- **Your streak, bite by bite:** a bar for each, in the colour of its fruit and as high as the multiplier
  was. They stand on a serpent's back, and golden fruit lies on top.
- **One thing to take with you.** The floor is looked at as it was. Was there still a way out? Then an arrow
  shows it. Had it shut itself in? Then it says so. Otherwise it is about what cost the most: golden fruit that
  faded, a streak that never grew, or pots that came up where you were. A test checks this advice on hundreds
  of endings: whoever follows the arrow really lives.
- What was eaten, as small pictures of the game's own fruit.

Space (A on a gamepad) plays again, Enter (Start) opens the results, which come by themselves after 14 seconds.
Mouse and touch get two buttons, and touch a pause button while playing. Nothing is taken for the first 0.9
seconds, because you may still be steering.

### In the launcher

The serpent has come over the stone edge and found a strawberry, in the last sun. Switching the light on lets
the sun in. The picture is made of the game's own shapes and skins: run `python tools/serpent_shapes.py OUT`
first, then `tools/launcher_art.py` and `tools/launcher_pack.py`. The small fruit pictures come from
`python tools/serpent_fruit.py`.

### Also put right

- **Speed was counted for ever.** Nothing gets faster after the 28th fruit, but "Speed up" went on being told,
  up to speed 15 and beyond. Now there are eight speeds, and the last is called top speed, in both windows.
- **A new best is heard once**, when the panel tells it, and not again with the results.

No speed, point or rule changed. The save now remembers what was explained (`taught`).

### Measured

The interface takes 0.2 ms of processor time while playing, 0.4 with a lesson, and 0.8 at the end of a run of
260 bites with a serpent of 200 cells.

### Tests

`tests/test_serpent_interface.py`. `python tools/serpent_shots.py --interface` stages the nine moments in the
picture above.

### Left for later

- **Playtest:** how long runs last, what ends them, and whether the game should forgive a turn that comes a
  moment too late. [Phase 5](#phase-5-playtest) measured it.

## Phase 5: Playtest

![Fruits in the middle run in Classic, before and after. With the keys, and everything together: expert 37 to 49, average 24 to 32, novice 10 to 17, first time 5 to 8. With the mouse, now that a click counts at once: 32 to 34, 16 to 22, 8 to 13, 3 to 7. With taps, now that they count after 50 ms: 28 to 36, 14 to 18, 7 to 10, 3 to 6. Beside it, the serpent waiting after a pause, and old pots that have sunk while squares show where the new ones will stand](media/serpent-playtest.jpg)

### How it was measured

`tools/serpent_playtest.py` lets made-up players play the game itself, frame by frame, without its picture
and sound: some 25,000 runs in seven minutes on four cores. 28 runs were played again through the whole
program with the events of a real keyboard, and all of them came out the same, to the last point. The full
tables are in [serpent-playtest.md](serpent-playtest.md).

Everybody looks for a way to the next fruit, and some look whether there is a way out behind it. Then they
press for each corner at the moment they think is right, and miss it by a little. Sometimes it is the wrong
key, and some notice that in time.

| Player | Sees something new after | Misses the right moment by | A key every | Presses the wrong key at |
|---|---|---|---|---|
| Expert | 0.21 s | 0.020 s | 0.06 s | 2 of 1,000 corners |
| Average | 0.27 s | 0.032 s | 0.09 s | 6 of 1,000 |
| Novice | 0.35 s | 0.046 s | 0.12 s | 14 of 1,000 |
| First time | 0.47 s | 0.066 s | 0.17 s | 30 of 1,000 |

How good a real player is on this scale is an assumption. What counts is one version of the game against
the other.

### What it found, and what changed

The first six changed in both windows.

1. **Most runs ended although there was a way out.** That was so for 71 of an expert's 100 runs in Classic,
   and for 98 of 100 first runs. At top speed a cell takes 72 ms, and the turn came a moment too late.
   - **Change:** before something deadly the serpent waits for up to 0.08 seconds, and a turn in that time
     still saves it. On an open floor it never waits, so its rhythm stays.
   - **Result:** this does the most of all. The middle run has 48 fruits instead of 38 for an expert, and 17
     instead of 9 for a novice. Waiting for 0.12 seconds would hardly add anything.
2. **A click or a tap counted only when the button or finger came up again.** That is about
   0.08 seconds late, and more than a whole cell at top speed.
   - **Change:** a click counts as soon as the button is down. A finger counts as a tap once it has rested for
     0.05 seconds, because until then it could be the beginning of a swipe. If it becomes one after all, the
     swipe counts.
   - **Result:** with taps the middle run has 36 fruits instead of 28 for an expert, and 10 instead of 7 for a
     novice.
3. **The snail cost you your streak.** The serpent was slow, but the four seconds for the next bite were not.
   Of 100 snails that an average player ate, 62 ended with a broken streak.
   - **Change:** the streak, the golden fruit and the snail run out more slowly as well.
   - **Result:** 24 of 100.
4. **The maze had a wall at twenty fruits.** For two seconds the old pots and the squares for the new ones were
   both in the way, and the fifth set of pots had narrow hooks.
   - **Change:** the old pots sink as soon as the new squares light up. The fifth set has no hooks any more,
     and its passage is wider.
   - **Result:** of 100 fruits there, 7.3 end an average player's run instead of 10.5.
5. **A pause was dangerous.** The serpent went on the moment the menu closed, and one average run in eight was
   over within two seconds.
   - **Change:** it waits until you steer, press something, or tap. Nothing runs out meanwhile.
   - **Result:** one run in fifty.
6. **Two keys in one picture came in the wrong order.** Two fingers that roll over two keys turn the serpent
   round. On a computer that draws 30 pictures a second, 19 of 100 such turns lost a key.
   - **Change:** the game takes the keys in the order you pressed them. And a wrong key that hasn't counted yet
     can be taken back: up and then down is down.
   - **Result:** all 100 are heard. Taking a key back hardly shows in the numbers, and it harms nobody.
7. **A long serpent in the water cost too much.** It is seen on several sides at once there, and all of it was
   worked out anew for each of them, up to 45 ms for a single frame with a serpent of 78 cells.
   - **Change:** it is worked out once, and each side gets only the part that can be seen there.
   - **Result:** 8.5 ms instead of 22 for an ordinary frame, and 16 at most. That is the processor's part on
     the development machine, without drawing. In the other two houses it is 11 ms at most.

### Tried, and left out

- **A turn that still counts after the corner.** The serpent would go back one cell and turn there. Beginners
  gained a little. But good players press early for the next corner, and the game took that for a late turn:
  with 0.03 seconds an expert got 37 fruits instead of 48.
- **Shorter swipes.** A swipe counts after 36 pixels. 24 or 16 made no clear difference.

### How far players get

The middle run, and what it was before:

| | Expert | Average | Novice | First time |
|---|---|---|---|---|
| Fruits in Classic | 49 (37) | 32 (24) | 17 (10) | 8 (5) |
| Fruits in Wrap | 62 (51) | 34 (28) | 20 (18) | 11 (11) |
| Fruits in Maze | 37 (28) | 24 (16) | 12 (6) | 5 (2) |
| Seconds in Classic | 100 | 72 | 47 | 25 |
| Wins *Long and strong* | 89% (74%) | 56% (25%) | 7% (1%) | never |
| Wins *Maze runner* | 93% (89%) | 83% (57%) | 36% (6%) | 3% (0%) |

**Scores are higher than before:** by a quarter to a half for an expert, and in Classic nearly twice as high for a
novice. A best from an earlier version is easier to beat now.

### As it should be

- **It gets harder evenly.** In Classic and Wrap there is no speed at which runs suddenly end.
- **Most good runs end as they should:** of an expert's 100 runs in Classic, 88 end because the serpent was in
  its own way, and 12 at the edge. Before it was 62 and 38.
- **Golden fruit can always be reached.** Hardly one fades for somebody who goes for it. It brings more than
  half of all points, which is a lot, but it is what the game tells you to do.
- **Swipes are as good as the keys** for an expert, and for the others not far behind. Taps and the mouse are
  harder, because you have to aim.
- **The frame rate makes no difference,** except for experts: 41 fruits at 30 pictures a second, 48 at 60 and 57
  at 144.
- **Every floor is fair.** No set of pots shuts a cell in, none has a dead end, and all of them are the same
  from both sides.
- **The first three trophies** come early: everybody gets *First bite* at once, and more than half of first runs
  win *Golden touch* and *Hot streak*.

### Tests

`tests/test_serpent_playtest.py`: the wait before something deadly and how long it is, hands of every kind, the
snail, the pots, the pause, a long serpent in the water of which no part is missing, and made-up players who get
further than with the old rules. `python tools/serpent_shots.py --playtest` stages the moments in the picture.

After changing a speed, a time or a set of pots, run `python tools/serpent_playtest.py` again.

### Still to be checked by people

No hand, touch screen, gamepad or real GPU was part of this. Whether the wait before the edge is felt as
kindness or as a hitch, only somebody who plays can tell.
