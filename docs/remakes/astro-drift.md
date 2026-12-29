# Astro Drift remake

**Phases 1 (Direction), 2 (Rebuild), 3 (Feel) and 4 (Interface) are approved. Phase 5 (Playtest) is
ready for review.** This is the twelfth remake on the Arcadium engine.
Before it came [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md),
[Dune Runner](dune-runner.md), [Spectre Hunter](spectre-hunter.md),
[Word Rescue](word-rescue.md), [Lantern Maze](lantern-maze.md),
[Marble Garden](marble-garden.md), [Skyline Stack](skyline-stack.md),
[Tumble Block](tumble-block.md), [Neon Arena](neon-arena.md) and
[Ember Depths](ember-depths.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: wave 2 over The Rings, rendered by the engine](media/astro-drift-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/astro_drift_target.py` lets you play it:

- A and D turn, W thrusts, S brakes, Space fires and X jumps. Or use the mouse: the ship turns
  to the pointer, the left button thrusts and fires, the right one only fires.
- 1 to 5 show another of the five places, and N goes on to the next wave.
- H lets the ship fly itself, and takes it back.
- R starts the scene again, and F1 hides the HUD.
- `--look thaw`, `forge`, `reef`, `home`, `dawn`, `edge` or `crowd` opens on another scene.
- `--look cast` lines up everything that flies.

The mood board below collects the five places and their palettes, the line-up, the materials
and today's version for comparison (`tools/demos/astro_drift_moodboard.py` builds it).

![Mood board](media/astro-drift-moodboard.jpg)

## The pitch

The cover of a science fiction paperback from the seventies. You fly a small orange tug that
breaks rocks for what is inside them. The rocks are real: pitted and dull, with one side in
the sun and the other in the dark. Hit one, and it splits open on amber, turquoise or fire. Far
below, a world turns that you will never land on, and after three waves there is another one.

Today's Astro Drift is thin outlines on black, drawn at 1280 x 720. It plays well and its rules
stay as they are. The remake gives it weight, light and somewhere to be.

## Pillars

| Pillar | What it means in the game |
|---|---|
| One sun, hard light | Rocks, ships and worlds are lit by the same sun, so everything has a bright side and a dark one. That is what makes a rock round. |
| The sky has no edge | What leaves on one side comes in on the other. You see it coming before it does, and lamps along the edge light up beside it. |
| Every rock has a heart | Large rocks are nearly all crust, medium ones are broken open, small ones are crystal through and through. The smaller it is, the brighter. |
| Same rules, same scores | Sizes, speeds, waves, points and trophies are unchanged. Only the picture moves to 3D. (Until the [playtest](#phase-5-playtest), which changed what its measurements called for, in both windows.) |

## What carries over unchanged

- **Rules:** the three sizes of rock and how they split, both saucers, hyperspace and its risk,
  extra ships, the bonus for a wave without losing one, and Zen's multiplier.
- **Modes:** Classic, Zen and the daily challenge.
- **Sizes:** what looks as big as today also hits as it does today. Tests compare the ship, the
  saucers and all 16 rocks with the rules.
- **Progress:** saves, high scores and the four trophies.
- **Controls:** keyboard, mouse, gamepad and touch.

Nothing in the rules (`game.py`) changed for this phase. The target scene plays by them.

## Scale and camera

- **Scale:** 40 of the game's pixels are one metre, so the field is 32 m wide and 18 m deep. The
  tug is just under a metre long.
- **Camera:** it looks down from 66 m, tilted by 20 degrees, through a long lens. That is enough
  to see that rocks are round, and little enough to play by: the far edge is only 9% shorter
  than the near one.
- **The whole field is always in the picture,** on every shape of screen from 32:9 to an upright
  9:16. It never scrolls.
- **A strip of sky lies all round it.** On a 16:9 screen a rock shows up there about 60 pixels
  before it touches the edge. Whatever is too far out to reach you is darker, so nobody steers
  round something that is not there.
- **Wide and tall screens** are filled with the same endless sky instead of bars.
- **Aiming is exact.** The pointer hits the place it points at, to a twentieth of a pixel, even
  while the camera shakes.
- **The worlds** hang 600 m below the field, so a shake of the camera hardly moves them.

## The five places

Today every wave looks alike. Now there are four places in Classic, three waves in each, and
after the twelfth wave the first one comes round again. Zen has a place of its own.

| Place | Waves | Rocks | Below |
|---|---|---|---|
| The Rings | 1 to 3 | Sandstone with amber | A giant in belts of cloud, and its rings, which throw a shadow on it |
| The Thaw | 4 to 6 | Ice with turquoise | A frozen sea, cracked from side to side |
| The Forge | 7 to 9 | Basalt with fire | A black moon that is coming apart |
| The Reef | 10 to 12 | Dark stone with violet crystals | An emerald storm |
| Home | Zen | Iron with sapphire | Seas, land, weather and the lights of towns |

**Zen is one sunrise.** Its three minutes begin with the sun low and red over the planet's edge
and end with it high and white. You can tell the time by the light.

## What things are made of

- **Rocks** start as a ball of even triangles. Planes cut their sides, craters dent them, and
  noise roughens them. There are 16 of them, and each keeps its shape and its way of tumbling
  for as long as it lives.
- **Hearts** are clusters of crystals grown on the broken faces: dark at the root, bright at the
  tip. They glow a little, so a rock is never lost in the dark.
- **The tug** is cream and orange with a line of chequers across its tail, like a racing car.
  It has a blue canopy and one hot engine.
- **The saucers** are different at a glance. The large one is riveted brass with a green dome,
  and the small one is black and chrome with a red eye.
- **Your shots** are long and pale blue, theirs are round and red.
- **The worlds** are painted with numbers on the ball itself, so they have no seam and no
  pinched poles. They turn slowly.
- **Nothing outshines the rocks.** Worlds throw back only part of the sun's light. Tests put
  every rock, ship and saucer all over the field in every place, at the beginning, middle and
  end of Zen's sunrise as well, and measure that it stands out.

## Interface

The target frame shows a first HUD in the launcher's style, without the tiles of today:

- **top left:** the score, and your ships, or Zen's multiplier;
- **top right:** the place, the wave, and three dots for how long you stay there, or Zen's time;
- **on the field:** points beside what you hit, one above the other where two would cover each
  other;
- **along the edge:** the lamps that light up beside whatever is about to come through.

This is a sketch. The final interface is [phase 4](#phase-4-interface).

## Found in today's game

Put right in the engine window by [Rebuild](#phase-2-rebuild):

- The tiles of the HUD lie over the field, and rocks pass under them unseen.
- What comes round the edge is only seen once it touches the edge.
- When a wave begins, some rocks are suddenly there, just inside the edge: they are put 40
  pixels outside it and come round at once. Now they rise into the field.
- Hyperspace fails one time in eight at first and nearly one in three later on, and nothing on
  the screen tells you.

Put right in both windows by [Playtest](#phase-5-playtest):

- From wave 7 on there are always ten large rocks, and from wave 10 on always three medium ones
  with them. After that only speeds and saucers change. Now each place has three kinds of wave.

## Assets

Everything is made in code:

- 16 rocks and five kinds of crust, with hearts in five colours;
- the tug and its paint, both saucers, shots and flames;
- five worlds, a ring, gas clouds and stars.

No asset needs a licence.

## Engine work

Done for this phase:

- **Balls of even triangles** (`mesh.icosphere`): what to start from for boulders, bubbles and
  anything else that is pushed into shape.
- **Noise in space** (`procedural.noise3`): for anything round, whose skin should have no seams.

Needed in Rebuild:

- the game's own state driving the scene in the engine window: splitting, dying, hyperspace,
  saucers coming and going, and the journey to the next place;
- the next world painted on a background thread while the last wave is still being played.
  Painting one takes 2.5 to 6 seconds here, and nothing in it needs the graphics card;
- Zen's sun moving all the time. In the target it stands still while you play;
- a way for saucers to arrive. The rules put them just outside the field, which today's window
  does not show and the new picture does;
- lamps for hits and shots that work across the edge as well.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
eleven remakes. Seven scenes, each played by the target's autopilot for 40 to 45 seconds, took
at most:

- 52 draws, and 38 into the sun's shadow map;
- about 225,000 triangles;
- 10 lamps at once.

No real GPU has run any of it yet.

## What the Rebuild phase must deliver

- **Playable:** Classic, Zen and the daily challenge end to end on the engine, with scores,
  trophies and saves, by keyboard, mouse, gamepad and touch.
- **Matches the target:** the five places look like their mood-board frames.
- **Same game:** rules, sizes and waves are unchanged, and the tests that play the game still
  pass.
- **Clear at a glance:** rocks, saucers and shots can be told apart in every place, with 30
  rocks on the field.
- **No stalls:** a new place never freezes the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![Before the first move; the five places with their rocks and saucers; thirty rocks at once; a rock and a saucer breaking, a jump, a ship lost and the next one; a wave done with, the way to the next place, and its rocks on their way up; Zen at dawn and later; a touch screen; the results, played in the engine window](media/astro-drift-rebuild.jpg)

The game now runs on the engine in the engine window, from the first move to the results:

- Classic, Zen and the daily challenge, in the five places from the Direction phase;
- ship, rocks, saucers and shots exactly where the rules have them;
- crust, crystals, wreckage and light for everything that breaks, across the edge as well;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game
logic, so scores, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| A rock is hit | It breaks open. Crust and crystals fly off, and a ring in the colour of its heart runs out |
| A small one | Nothing but crystals and light |
| A saucer comes | It streaks in from far away, just outside the field, and leaves the same way |
| A saucer is hit | Plates, sparks and smoke in its own colours |
| Your ship is lost | It breaks up in orange and blue. The next one arrives in a ring that stays while it is protected |
| You jump | A ring closes where you were, and another opens where you are |
| A wave is done with | The next wave's rocks rise out of the dark, each one where it will start |
| Every third one | The stars draw out into lines. One world slides away, the next one comes in |

- **The way to the next place** takes 2.1 seconds and fits into the pause of 2.4 seconds between
  two waves. You can fly all the while.
- **Rising rocks** are dark, small and far below at first. They can't touch you until they are
  up, and that is when the wave starts.
- **At the edge** a rock that breaks is seen, and gives light, on both sides.
- **Zen's sun** moves all the time, by less than you could notice from one second to the next.
- **Reduced motion:** the view doesn't shake, nothing flies past, and nothing in the interface
  pops or slides. One place goes dark and the next one comes out of it.

### Clear at a glance

A test puts 30 rocks on the field in the four places of Classic and looks at the finished
picture. Every rock has a bright side and differs clearly from what is behind it, and so does
your ship. The tests of the Direction phase, which look at every rock, ship and saucer one by
one in all five places, still pass.

### Loading

- **The first game** after the launcher opens could be played 1.9 seconds after it was chosen, on
  the development machine. No time runs until then.
- **The world below** takes longer to paint. The game begins under the stars, and 3.4 seconds
  later the world comes out of the dark.
- **The next place** is made while you play, and was ready 17 seconds after the first game was
  chosen. Nobody clears three waves that fast.
- **If a world were late,** the game would go on without it, and it would come out of the dark
  when it is there. The game never waits for one.
- **The longest frame** meanwhile took 44 ms here, when a world went to the graphics card. That is
  a program doing a graphics card's work, so a real one should be faster.
- **Leaving** stops whatever is still being painted.

### What changed in the game logic

No size, speed, number of rocks or points changed. In both windows, these are put right:

- **A wave no longer starts on top of you.** Rocks were placed just outside the edge, and what is
  outside one edge is inside the opposite one. In 4 to 9 of 100 waves a rock lay on your ship as
  the wave began, depending on the wave, and in 14 to 28 of 100 one was less than 60 pixels away.
  Now every rock starts at least 260 pixels from you, measured across the edge as well.
- **No two rocks start inside each other.**
- **Saucers can't reach across the sides.** They wait outside the field, and could hit a ship at
  the far side from there, or fire out of it. Over the top and the bottom they still can, where
  they are in the field.
- **The daily challenge is the same for everybody.** What came used to depend on how often you had
  fired. Now the same day sends the same rocks and saucers to the same places, and a rock breaks
  the same way whoever hits it. Only a rock that would start too close to you is put elsewhere.
- **The key that starts a game does nothing else.** Starting with the key for a jump used to jump
  at once, and one jump in eight fails.
- **A game starts with 2.8 seconds of protection,** because the rocks drift while you read how
  to play.
- **When a run is over, the score is settled.** Shots still in flight used to add points on the
  screen that were missing from the results.

In `game.py`, these depend on the window:

- **The mouse** steers in the engine window until you turn the ship with a key. The keys for
  thrust, fire and jump can be used with it. Pointing alone doesn't start the game.
- **Touch:** the ship flies to a finger on the field and fires. Two buttons fire and jump.
- **Hyperspace** shows its risk under your ships, and an arc round the ship while it recharges.
- **Waiting:** nothing moves while the first rocks are being made.

New tests, in `tests/test_astro_drift_3d.py`:

- the same hand in both windows, giving the same game to the last decimal, in Classic and Zen,
  with jumps, saucers and several waves;
- the daily challenge, flown carefully and carelessly, in both windows;
- where waves start, saucers at the sides, the first key, and the score at the end, as above;
- mouse, keys, gamepad and touch, each from the first move on;
- 13 waves from place to place, and that no world is in the picture when one takes the other's
  place;
- a world that is late, waiting for the first rocks, and leaving while a world is being painted;
- rocks on their way up, also when your ship is where one would come up;
- everything the HUD says, from 1:1 to 21:9, with nothing cut off or on top of anything else;
- effects that end, are seen on both sides of the edge, and never touch the game's chance;
- 30 rocks told apart, and reduced motion.

### Performance

- **CPU work:** about 5 ms a frame with 30 rocks on the development machine, of the 16.7 ms that
  60 fps allow: 0.1 for the rules, 4.2 for the scene and 0.5 for the HUD. Sending the finished
  scene to the graphics card is not in that number.
- **Drawing:** at most 53 draws, and 36 into the sun's shadow map, in 45 seconds each of waves 3, 9
  and 14. When twelve rocks break at the same moment, it takes 95.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real
  GPU; LOCAL_TESTING.md has the steps.

### Against the list from the Direction phase

| Asked for | Where it stands |
|---|---|
| Playable, with every device | Done. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done: the target frame and the same place in the game were compared side by side |
| Same game | Done, tested. What was put right is listed above |
| Clear at a glance | Done, tested with 30 rocks in every place of Classic |
| No stalls | Done here. To be confirmed on a real GPU |
| Fast enough | The processor's part is. The graphics card's part has not been measured |

`python tools/astro_drift_shots.py` stages the eighteen moments the picture is made from.

### Left for later phases

- **Feel:** the sound of rocks, engine and the five places, how the ship and its shots feel, and
  rumble.
- **Interface:** the final design and motion of the HUD, the start and end panels, and the
  launcher cover. Rocks can still pass under the letters in the corners. (Phase 4 took the letters
  off the field.)
- **Playtest:** how hard the waves are, whether waves differ enough from wave 10 on, and whether
  the risk of a jump is fair now that it is shown. (All three are answered in
  [phase 5](#phase-5-playtest).)

## Phase 3: Feel

![Eighteen moments: the tug turns hard with its engine lit, fires, brakes with gas from its nose, two pieces of a rock still glow, a rock just misses, a saucer's lamps gather, a jump begins and ends, the flight to another place, an ore train over the giant, ice that cracks, a geyser, a comet, a mountain that blows its top off, three rays, lightning in the storm, a rocket on its way up from home, and the station](media/astro-drift-feel.jpg)

### Sound

There is nothing to hear out here. What you hear is the tug's hull, which passes every knock on to
your seat, and its old radio, which turns whatever the worlds give off into something for the ear.
Both windows get the new sound. Its recipes are in `games/astro_drift/sound.py`, tuned to E minor,
the key of the game's music. Most of them are played as recordings, put together by `tools/audio`
from the recordings the other games already use.

- **Five places, five airs.** Rocks sound of what they are made of there:

  | Place | All the time | Now and then | A rock breaks like |
  |---|---|---|---|
  | The Rings | A slow chord from the giant, and a road of gravel | Grains on the hull, an ore train, a whistle from a storm | Stone |
  | The Thaw | Northern lights that hiss and sing | Ice that cracks for miles, a geyser, a comet | Ice |
  | The Forge | A world that mutters and spits | A mountain blowing up, lightning, slag | Basalt |
  | The Reef | A storm heard through a wall | Rays that sing, lightning, spores | Wet moss on rock |
  | Home | A warm chord, and too many stations at once | A satellite, a rocket, somebody talking | Iron |

- **Rocks** are deep when they are large and high when they are small, and you hear each from where
  it is. When the last of a rock goes, its heart rings. Hearts that ring one after another climb a
  scale.
- **Saucers** have a voice each. The large one rocks between two low notes and the small one runs up
  and down a high one, so you know which of them it is, and where, before you look.
- **The field's heartbeat** is faster the emptier it gets.
- **A close shave:** a rock that misses you by less than a metre is heard at the moment it is
  nearest, once each time it comes.
- **Hyperspace** has a way out, a way back, a click when you ask too early, and a note when you can
  jump again.

### The tug

`games/astro_drift/motion3d.py`. The rules still decide where everything is. What is added is only
for the eye:

- **It leans** into a turn, swings a little past, and comes back.
- **Gas turns it:** small jets at its nose and tail blow the way they have to, and two at the front
  slow it down.
- **The engine** takes a moment to light and gulps when it does. Its nozzle stays hot for a while
  after, and embers stay behind.
- **Every shot** flashes at the nose and knocks the tug back by up to 4.5 cm, where it is about a
  metre long.
- **A rock that only just misses** shakes it, and takes a few embers along.
- **A jump** draws the tug out into a streak and puts it back together at the other end.
- **When Zen's three minutes are over** the engine goes out, and the tug glides on.

### Rocks and saucers

- **New pieces** spin from the blow, and their hearts glow and cool down in about two seconds.
- **What breaks off** sinks and gets darker, so that nobody takes it for a rock.
- **A saucer** leans when it changes course and rocks when it fires. Its lamps gather for almost half
  a second before each shot, and only when there will be one.
- **The edge's lamps** beat with the field.

### The places are alive

`games/astro_drift/life3d.py`. Whatever the radio picks up, you can also see, on the side you hear it
from:

- **The Rings:** an ore train on its way along the ring, a stream of grains, and a storm on the giant
  that flashes when it whistles.
- **The Thaw:** a crack runs through the ice from one end to the other, a geyser stands up at the
  world's edge, and a comet passes.
- **The Forge:** a mountain blows its top off, lightning runs through the smoke, and slag drifts by.
- **The Reef:** three great rays that sing to each other, lightning deep in the storm, and glowing
  spores.
- **Home:** a satellite, a rocket on its way up, and the station somebody is talking from.

All of it is far below the field, small and dim, and passes under everything, so nobody ever gets in
the way. Dust in between shows how deep it goes. The Particles setting thins out dust, streams and
plumes.

**The camera** leans up to about half a metre after the tug, and on the way to another place it draws
back by 5 %. The whole field stays in the picture, and you still hit what you point at.

### Reduced motion

Nothing leans, swings, spins or recoils, the camera stands still, and nobody comes by. All the sounds
stay.

### Gamepad rumble

- **Small:** the engine as it lights, a small rock, a close shave, a jump asked for too early, a whole
  step of Zen's multiplier, the first move, and the last beats before the field is empty.
- **Middle:** a rock of middle size, a large one, an extra ship, and a wave cleared.
- **Big:** both ends of a jump, a saucer, the next ship, and a lost ship, which is the longest.
- **All the way:** a murmur while you fly to another place.

A small one never cuts a bigger one short. Your shots don't shake the gamepad, and neither does what a
saucer breaks.

### Fairness

No rule or number changed. The same made-up hand played two games of Classic and one of Zen, 39,500
frames in all, on the version approved last time and on this one. Both gave the same ship, the same
rocks and saucers in the same places, and the same score. What sounds and passes by draws from a
chance of its own. Two things are new, and neither helps nor hurts: close shaves are heard, and the
tug glides on once Zen is over.

### Performance

- **CPU work,** with 30 rocks on the development machine: preparing the scene takes about a third of a
  millisecond longer than before, about 4 ms in all. The rules still take 0.1 ms.
- **Drawing:** at most 52 draws while playing waves 3, 9 and 14, and 96 when twelve rocks break at the
  same moment, one more than before.
- **Slow frames:** in the first 15 seconds of a game two or three frames take longer than they should,
  as they did before this phase. It is when a finished world is handed over and its smaller copies are
  made, which the processor has to do here and a graphics card does itself.
- **Loops of sound:** five at most: the place, the engine, the gas and both saucers. Two places are
  only heard at once on the way from one to the other, when no saucer is about. The mixer has room
  for six.

### Not verified here

- **Sound:** the development machine has no audio device. The sounds are tested for seams, level and
  clean ends, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** whether the leaning of ship and camera feels right over a long game needs a person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/astro_drift_shots.py --feel` stages the moments
above and saves the sheet at the top of this section. The tests are in
`tests/test_astro_drift_feel.py`.

## Phase 4: Interface

![Twelve moments: the first game and the first one in Zen with their three drawings, a later game with a gamepad, a touch screen, a lost ship on the radio, a small saucer that is new, the dial of a jump close up, a jump that failed with its hint, a clean wave that brought another ship, a new best in Zen, and the end of a run in both modes](media/astro-drift-interface.jpg)

**Nothing lies over the field any more.** Past the lamps the sky only repeats itself, and what you see
there is really on the other side. So that is where everything is told: over the field are your score,
your ships, the jump and where you are, and hints and trophies come up under it. No rock can hide
behind a word (`games/astro_drift/hud3d.py`).

### While you play

- **On the left:** the score, with what there is to beat over it. When you are close, it counts down
  to a new best. Then the ships you still have, as little pictures of your tug, and a bar to the next
  one. In Zen, the multiplier.
- **The jump has a dial.** Its red part is how often a jump goes wrong, and grows from wave to wave.
  When you jump, the needle spins, and where it stops is what happened.
- **On the right:** the place, the wave, and one stop for each of the three waves there, which fills
  as you clear it. In Zen, the sun on its way up and the time.
- **The radio** in the middle speaks up when something matters: a lost ship, another ship, a new best.
  It spells its words out, one message after another.
- **On the field** there are only points beside what you hit, and a few large words between two waves.
  They step aside at once when anything is under them.
- **A new best** is marked the moment you pass your old one, with a sound of its own and a push on the
  gamepad.

### Before the first move

- **Three small moving drawings** show all there is to know. In Classic: rocks break twice, the sky has
  no edge, and a jump can go wrong. In Zen: every rock makes the next one count for more, a lost ship
  halves that, and the sun ends it. They are there for the first three games of each mode.
- **After that,** one line says what there is to beat.
- **What to press** is named for the device in use. The panel is always under your ship.

### Who is new, and hints

Each saucer is introduced the first time you see it, beside it, on whichever side nothing is in the
way: what it is worth, and that the large one fires anywhere and the small one aims at you.

Four things are said when they matter, under the field:

- a jump went wrong: how often that happens here;
- three rocks close in on you, and you have never jumped: which button does it;
- you have been fast for three seconds: how to brake;
- all your seven shots are out and most miss: short bursts hit more.

Each introduction and each hint comes in two games at most, and then never again.

### When a run is over

One panel tells how it went:

- **The way you flew,** stop by stop: which waves cost no ship, where you shot down a saucer, and what
  each of your ships was lost to. Your tug flies along it once more.
- **In Zen,** how the multiplier climbed and fell through the three minutes.
- **How well you shot,** what became of your jumps, and how many rocks and saucers of each kind went to
  pieces.
- **A title and a tip:**

| How it went | Title | Tip |
|---|---|---|
| Better than ever | Farther than ever (Zen: The finest sunrise yet) | 1,000 above your best so far. |
| As good as your best | Level with your best | One more rock would have beaten it. |
| Up to a tenth below it | So close | 500 more to reach your best. |
| Any other run | Adrift at the Rings, the Thaw, the Forge or the Reef (Zen: The sun is up) | The first of the tips below that fits |

1. Three quiet minutes, and not a ship lost. (Zen)
2. You can turn and fire without moving: start with that. (Nothing broken at all.)
3. Large rocks took 2 of your 3 ships. They are slow: go round them. (There is one of these for each of
   the six things that can take a ship.)
4. 600 points short of another ship.
5. 20 of 100 shots hit. Only 7 fly at a time: make them count.
6. A lost ship took your multiplier from x3.6 to x1.8. (Zen)
7. You never jumped. Most of the time that takes you out of a tight place.
8. The last one came round the edge. The sky has none.
9. A wave without a lost ship is worth up to 2,000 points more.
10. Break one large rock at a time: what comes out of it is faster. (In Zen: every rock counts for a
    little more than the one before.)

- **The daily challenge** measures you by today's best instead, and calls a better one Today's finest
  flight.
- **Going on:** any key, click, tap or button goes on after 1.6 seconds, and it goes on by itself after
  nine. R (View on a gamepad) starts again at once, without the results.

### Pictures of the real thing

The ships, rocks and saucers in the interface are small photographs of the models themselves, taken in
the light of the place you are in (`portraits3d.py`). The engine takes them one in a frame while the
game loads or a new place begins.

### Every window

Nothing overlaps or leaves the window from 3:4 to 32:9. Narrow windows have two rows over the field.
Ultra-wide ones keep everything near the middle, and have the same strips of sky over and under the
field as a 16:9 screen. Touch screens get a pause button, and hints and trophies keep clear of the two
buttons for your thumb.

### What changed in the game logic

One moment is different, in both windows: **when the bonus for a clean wave takes you past the next
10,000 points, the extra ship comes at once.** It used to come with the next hit. No other rule or
number changed. The same made-up hand played two games of Classic and one of Zen, 39,500 frames in all,
on the version approved last time and on this one, and every frame was the same.

Also in both windows:

- **The results** have the titles and tips above.
- **A new best** is marked as it happens.
- **The help** names the keys for every device.

Only in the engine window: the look at how the run went, the ways to skip it, and the pause button. The
classic window keeps its pace and its own look.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game: the tug
over the Rings, with a rock splitting open in front of it (`arcadium/assets/covers/astro_drift.jpg`,
credited in `assets/CREDITS.md`). Without the file, the old drawing comes back.

A trophy notice with a short name was too narrow for its own heading, in every game. It fits now.

### Reduced motion

Nothing flies, spins, spells or counts: numbers change, panels are simply there, and the drawings stand
still at their most telling moment.

### Performance

- **Processor:** drawing the interface takes about 1.1 ms a frame on the development machine, half a
  millisecond more than before.
- **The small pictures** take 20 to 50 ms each here, where a program does a graphics card's work. The
  first six are taken before the game starts, and three when a new place begins.

### Not verified here

- **Sound:** nobody has listened to the new best yet.
- **Reading at a distance:** whether the smallest words are large enough on a TV needs a person.
- **A real touch screen and gamepad** have not been tried.

LOCAL_TESTING.md lists what to check. `python tools/astro_drift_shots.py --interface` stages the twelve
moments above. The tests are in `tests/test_astro_drift_interface.py`.

## Phase 5: Playtest

![How long the run in the middle lasts in Classic, before and after, by who plays: beginners 2:55 to 2:50, average players 5:43 to 6:09, experts with keys 13:40 to 10:29, experts with the mouse 20:42 to 12:59, and the same who leave a rock and hunt saucers 29:38 to 16:30. Of 100 jumps, how many went well and still cost the ship a moment later, by how many rocks were on the field: before 3, 5, 8, 12 and 13, now 2, 1, 1, 1 and 3. Below, wave 5 where all rocks go the same way, wave 9 where most of them are broken already, and Zen with a multiplier of 7.5](media/astro-drift-playtest.jpg)

### How it was measured

`tools/astro_drift_playtest.py` lets made-up players fly in the game itself, without its picture
and sound, on every core, in about five minutes. Both versions were measured with the same
players. The full tables are in [astro-drift-playtest.md](astro-drift-playtest.md).

The players look at the field a few times a second, think a little way ahead for the things they
keep an eye on, and do what they decided a moment later. The ship fires where it points, so whoever
dodges can't aim: they shoot what comes at them if there is time, else they get out of its way, and
when there is no way out they may jump.

| Player | From seeing to doing | Looks | Keeps an eye on | Thinks ahead | Aim is off by about |
|---|---|---|---|---|---|
| Expert | 0.19 s | 11 times a second | 12 things | 1.5 s | 2 degrees |
| Average | 0.28 s | 6 times a second | 6 things | 1.0 s | 4 degrees |
| Beginner | 0.38 s | 5 times a second | 4 things | 0.65 s | 7 degrees |

How good a real player is on this scale is an assumption, so the tables also go through the whole
range from beginner to expert, and beyond. What counts is one version against the other.

### What it found, and what changed

Everything here changed in both windows.

1. **Good players hardly came to an end.** An extra ship every 10,000 points is less than a minute's
   work for an expert. With the mouse, more than half of the runs were still going after 20 minutes,
   and one in three of those who left the last rock alone and hunted saucers went on for more than 40.
   - **Change:** the first five extra ships still come every 10,000 points, and later ones every
     20,000. The bar beside your ships fills to the next one, however far that is.
   - **Result:** the run in the middle ends after 13 minutes, and the longest of all we measured
     after 26. Hunting saucers no longer pays: it takes longer and brings no more points.
     Beginners notice nothing.
2. **The dial did not tell the whole truth.** A jump went wrong as often as it said. But even one
   that went well could put you in front of a rock: with more than 15 rocks about, one jump in eight
   went well and still cost the ship.
   - **Change:** a jump that goes well comes out where nothing will be for the next second. If
     there is no such place, it takes the best there is. How often jumps go wrong is unchanged.
   - **Result:** 2 in 100. An average player who jumps when there is no way out now gets
     further than one who never does, 6:09 against 5:40. Before, it hardly made a difference.
3. **All waves were alike:** more rocks each time, up to ten large ones, and always from everywhere.
   - **Change:** each place has three kinds of wave now. The first is as it was. In the second, all
     rocks go the same way, a little faster: a stream. In the third, most of the large ones are
     broken already: rubble. From wave 14 on the stream becomes two, against each other. The words at
     the start of a wave say what comes.
   - **Result:** each wave of a place costs a little more than the one before: an average player
     loses 1.3, 1.6 and 1.8 ships a minute, and then the next place begins gently again.
4. **How good you were depended on your computer.** At 20 pictures a second, one shot in four flew
   through a small rock without touching it, and the ship fired less often than at 144. An average player got
   28,000 points on the slowest computer and 50,000 on the fastest, and a beginner 7,000 and 17,000.
   - **Change:** long frames are worked out in parts of a fiftieth of a second, and the ship fires
     just as often on every computer.
   - **Result:** 44,000 and 55,000 for the average player, and about 14,000 on both for the beginner.
5. **Zen's multiplier was at its highest almost at once.** It takes three minutes until the sun is up,
   and everybody had ×5 after 22 to 36 seconds. An expert then flew 86 of 100 seconds with nothing
   left to win.
   - **Change:** it goes up to ×10, and each rock adds half as much as before. A lost ship still
     halves it. The trophy asks for ×10 now, and whoever has it keeps it.
   - **Result:** an expert has it after 94 seconds and an average player after two minutes. One
     beginner in six gets there.

### As it should be

- **The first three waves.** Nearly nobody but beginners loses a ship there.
- **What takes ships.** Mostly small rocks for beginners, and small saucers and failed jumps for
  everybody else. In Classic, large rocks take 4 in 100 at most.
- **How fast it gets harder.** Every place costs more ships a minute than the one before, for everybody.
- **Trophies.** The first comes within seconds. The small saucer takes an average player one run, and
  a wave from the sixth on without a lost ship takes two. Beginners grow into them.
- **The daily challenge.** The days are about equally hard: they differ much less than two runs of the
  same day.
- **Mouse and keys.** The mouse turns the ship nearly twice as fast, and is worth a tenth more points to
  an average player, and nearly a third more to the other two. We left it: a ship that turned faster with keys
  would be hard to aim.
- **New ships.** Of 621 new ships of beginners and average players, 13 were lost in the first tenth of
  a second after their protection ended. We tried letting it go on while something is on top of the
  ship. It saved about one new ship in a hundred, too few for another rule.

### How far players get

The run in the middle, before and after:

| | Expert, mouse | Expert, keys | Average | Beginner |
|---|---|---|---|---|
| Classic, minutes | more than 20 → 12:59 | 13:40 → 10:29 | 5:43 → 6:09 | 2:55 → 2:50 |
| Classic, score | 302,000 or more → 201,000 | 180,000 → 135,000 | 45,000 → 53,000 | 16,000 → 16,000 |
| Classic, wave | 28 or more → 21 | 19 → 16 | 9 → 9 | 5 → 5 |
| Zen, score | 125,000 → 223,000 | 110,000 → 189,000 | 82,000 → 128,000 | 60,000 → 52,000 |

- **Best scores you have stay,** also those in Classic that would be hard to reach today.
- **Beginners get a little less in Zen,** because the multiplier climbs more slowly. More rocks and
  fewer lost ships count for more now.
- **Long runs are still possible:** with the mouse, one or two of ten expert runs last more than 20
  minutes.
- **Not modelled:** getting tired, panic, and learning from one run to the next.

### Found in review

An independent review of the code found no fault in the rules. It found these, all fixed:

- Zen could show ×10.0 a moment before the multiplier was there, and before the trophy came;
- one of the new tests could not fail, so it proved nothing;
- in the measurements, the time after a jump was longer than the report said, and waves without a lost
  ship were counted slightly too high. Both versions were measured again.

### Frame cost

Nothing changed at 60 pictures a second: with 30 rocks the rules take 0.04 ms of a frame on the
development machine. At 20, where a frame is worked out in three parts, they take 0.1 ms instead of
0.05, of 50. Looking for room for a jump takes up to 8 ms on the fullest field we could build, 66 rocks,
once a jump. The development machine has no GPU, so 60 fps still has to be confirmed on real hardware.

New tests are in `tests/test_astro_drift_playtest.py`.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Playable, with every device | Done; covered by tests, and played through by the made-up players. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done |
| Same game | Done, with measured changes in both windows: the list above |
| Clear at a glance | Done; measured in the [Rebuild phase](#phase-2-rebuild) |
| No stalls | Done here. To be confirmed on a real GPU |
| Fast enough: 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D56 to D60 |
