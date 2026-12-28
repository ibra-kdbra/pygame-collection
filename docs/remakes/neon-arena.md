# Neon Arena remake

**Phases 1 (Direction), [2 (Rebuild)](#phase-2-rebuild), [3 (Feel)](#phase-3-feel) and
[4 (Interface)](#phase-4-interface) are approved, and [phase 5 (Playtest)](#phase-5-playtest),
the last one, is ready for review.** This is the tenth
remake on the Arcadium engine and the first of a game that was flat until now. The nine 3D games came before it:
[Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md),
[Spectre Hunter](spectre-hunter.md), [Word Rescue](word-rescue.md),
[Lantern Maze](lantern-maze.md), [Marble Garden](marble-garden.md),
[Skyline Stack](skyline-stack.md) and [Tumble Block](tumble-block.md). See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: level 4 in The Motel, rendered by the engine](media/neon-arena-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/neon_arena_target.py` lets you play it:

- W A S D move the ship, the mouse aims and fires, and Space or a right click sets off a smart
  bomb.
- H lets the ship fly itself, and takes it back.
- N goes on to the next level, and 1 to 4 show another of the four yards.
- R starts the scene again, and F1 hides the HUD.
- `--look motel`, `diner`, `lanes`, `lucky`, `bomb` or `wells` opens on another scene.
- `--look cast` lines up your ship and everything that is after it.

The mood board below collects the four yards and their palettes, the line-up, the materials
and today's version for comparison (`tools/demos/neon_arena_moodboard.py` builds it).

![Mood board](media/neon-arena-moodboard.jpg)

## The pitch

Behind the last street of the city lies the yard where neon signs go when their places close.
It has rained, and the letters lean against each other in the dark. Then the glass that is
left begins to move: diamonds, pinwheels and snakes of light, over a net of glowing wire that
somebody hung across the yard. You fly a small white ship made of the same glass. For every
wave you clear, one more letter of the old sign behind the yard catches and stays lit.

Today's Neon Arena is thin lines on a dark blue ground, drawn at 1280 x 720. It plays well and
its rules stay as they are. The remake makes the neon real: glass with gas in it, which lights
whatever is near.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Everything that moves is neon | Enemies, ship, shots and gems glow. The yard does not: it is wet, rusty and dark, and only shows what light falls on it. |
| The net feels every blow | It is wire in a steel frame. A gravity well pulls a funnel in it, a blast runs through it as a wave, and your ship leaves a small dent. |
| Nothing hides an enemy | An enemy is always the brightest thing where it is, in every yard. Its mirror image in a puddle is never half as bright, and tests measure both. |
| Same rules, same scores | Sizes, speeds, waves, points and trophies are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** the five kinds of enemy, how they move and what they take, the smart bomb,
  gems and the multiplier, extra ships and bombs.
- **Modes:** Survival and the 20 scripted waves, and the daily challenge.
- **Sizes:** what looks as big as today also hits as it does today. Tests compare every shape
  with the classic one.
- **Progress:** saves, high scores and the five trophies.
- **Controls:** keyboard, mouse, gamepad and two thumbs on a touch screen.

Nothing in the rules (`game.py`) or the waves (`waves.py`) changed for this phase. The target
scene plays by them.

## Scale and camera

- **Scale:** 40 of the game's pixels are one metre, so the field is 30 m wide and 15 m deep.
- **Camera:** it looks down from 57 m, tilted by 21 degrees, through a long lens. That is
  enough to see that things have sides, and little enough to play by: the far edge is only 8%
  shorter than the near one, and a circle stays nearly round.
- **The whole field is always in the picture,** on every shape of screen from 32:9 to an
  upright 9:16. It never scrolls.
- **Aiming is exact.** The pointer hits the place it points at, to a twentieth of a pixel,
  even while the camera shakes.
- **Post:** filmic tone mapping, a bloom on the glass, and a light vignette.

## The four yards

Today every level looks alike. Now there are four yards, with a sign of five letters each. In
Waves one letter lights up for every wave you clear, and the 20 waves are exactly the 20
letters. In Survival it is one for every level, and after the fourth yard the first one comes
round again.

| Yard | Levels | On the ground | Light |
|---|---|---|---|
| The Motel | 1 to 5 | A faded sunset and palms | A red sign, a blue rail, and a violet sky |
| The Diner | 6 to 10 | A cup of coffee as wide as a bus | An amber sign and a teal rail |
| The Lanes | 11 to 15 | A bowling ball on its way into the pins | An ice-blue sign and a violet rail |
| Lucky | 16 to 20 | A horseshoe, a clover and two dice | A green sign and a red rail |

## What things are made of

- **Glass tubes** are bent from one piece, with a bright thread of gas inside and a tinted
  glow round it. Dead ones are grey glass.
- **Enemies** keep their shapes and colours, a little deeper so that they stay apart when they
  glow: a blue diamond, a violet pinwheel, a green square, an orange snake and a pink well.
- **Bulbs count hits.** A splitter and a snake's head wear three, and a gravity well a ring of
  14. Every hit puts one out.
- **The snake's head** burns and its body is dull steel, because only the head can be hurt.
- **A spawn** is dead glass inside a closing ring. It flickers like a tube that is about to
  catch, and burns when it can hurt you.
- **The net** is wire tied to a steel frame, one line every metre. It is bright where it was
  hit, and it hangs still again after about four seconds.
- **The ground** is old asphalt with an advertisement painted on it, chipped by the years, and
  puddles that mirror whatever flies over them.
- **All of it is lit by the game.** Every enemy, shot, gem and letter throws its light on the
  ground below: a gem a faint one, your ship a bright one.

## Interface

The target frame shows a first HUD in the launcher's style:

- **top left:** the score, and the multiplier with ten marks that fill up towards the next one;
- **top middle:** nothing but the sign, which shows how far you are;
- **top right:** the yard, the level or wave, smart bombs and ships;
- **on the field:** points, small and stacked beside each other.

This was a sketch. The final interface is in [phase 4](#phase-4-interface).

## Found in today's game

To be put right as the remake goes on:

- Points cover the fight and each other when several enemies die in one place, and so do
  "Bonus bomb", "Extra ship" and the new multiplier.
- The multiplier decides the score, and it is one of the smallest things on the screen.
- Round a gravity well the lines of the grid cross each other in a tangle.
- After losing a ship you have two smart bombs, however many you had saved. (Since the
  [Playtest phase](#phase-5-playtest) you keep the ones you saved.)

## Assets

Everything is made in code:

- the glass, bulbs, steel, gems and shards;
- 25 letters of the old signs, bent along the lines of the game's own typeface;
- the frame, the net and the scaffolding;
- asphalt, puddles, tar, rust and the four painted advertisements.

No asset needs a licence.

## Engine work

Done for this phase:

- **Light on the ground from any number of lamps** (`engine/groundlight.py`,
  `Material.ground_light`). The renderer shades up to 64 lamps one by one, and this game has
  hundreds. They are drawn into one picture of the floor, all in a single draw, and the floor
  takes its light from it. Where the floor mirrors things, it shows them once: the first
  version added a highlight on top, and tests caught it because a splitter's image was as
  bright as the splitter.
- **Nets of wire** (`engine/wires.py`): lines through a grid of knots that a game can move
  about. They never get thinner than a pixel, only dimmer, so they do not shimmer.
- **Things that draw themselves** can join a scene, mirrors included
  (`Renderer3D.draw_extra`).
- **The centre lines of letters** (`typeface.skeleton`), for lettering bent from something.

Needed in Rebuild (all there now, see [below](#phase-2-rebuild)):

- the game's own state driving the scene in the engine window: spawns, hits, blasts, bombs,
  dying and coming back, and a new yard after every fifth level;
- the next yard made on a background thread. Making the first one, with everything else, takes
  about four seconds here;
- sparks, gas and shards for every kind of blast.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
nine remakes. Four scenes, played by the target's autopilot for 15 to 25 seconds each, took at
most:

- 108 draws, and 56 into the moon's shadow maps;
- about 205,000 triangles;
- 590 lights on the ground at once, just after a smart bomb;
- about 3 ms of processor time a frame for the rules, the net and the sparks.

The puddles also draw what they mirror a second time, at half the resolution. No real GPU has
run any of it yet.

## What the Rebuild phase must deliver

- **Playable:** Survival, Waves and the daily challenge end to end on the engine, with scores,
  trophies and saves, by keyboard and mouse, gamepad and touch.
- **Matches the target:** the four yards look like their mood-board frames.
- **Same game:** rules, sizes and waves are unchanged, and the tests that play the game still
  pass.
- **Clear at a glance:** enemies, shots and gems can be told apart in every yard, with 70
  enemies on the field.
- **No stalls:** a new yard never freezes the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![Before the first move; the four yards with their enemies; seventy enemies at once; a gravity well breaking, a smart bomb, a ship lost; a wave done with, the lights going out, and the next yard; two thumbs on a touch screen; the last wave and the results, played in the engine window](media/neon-arena-rebuild.jpg)

The game now runs on the engine in the engine window, from the first move to the results:

- Survival, the 20 waves and the daily challenge, in the four yards from the Direction phase;
- ship, enemies, shots and gems exactly where the rules have them;
- sparks, gas and splinters of glass for everything that breaks;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game
logic, so scores, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| Something is coming | A dead tube where it will be. It flickers, closes in and catches |
| A hit | Sparks fly back along the shot. A snake's links only make it glance off |
| A kill | The tube bursts in its own colour: sparks, a puff of gas, splinters that fall on the ground, and light on the wet asphalt. A snake goes link by link |
| A gravity well | It pulls a funnel into the net. When it breaks, a wave runs through the wires and takes what was near it along |
| A smart bomb | Two rings of light run out, and everything they pass goes up |
| Your ship is lost | It breaks in white and blue. The next one arrives in a ring that closes as its protection runs out |
| A wave is done with, or a level | The next letter of the sign comes on |
| Every fifth one | The whole sign burns, the yard's lights go out, and the next yard comes on |

- **In the dark** between two yards, which lasts about a second, everything that moves still
  shines by itself. The game never stops for it.
- **Points** made in one place are added together and never cover each other. A new ship, a
  bonus bomb or a higher multiplier shows where it is counted, not on the field.
- **Reduced motion:** the view doesn't shake, nothing flashes white, and nothing in the
  interface pops or slides.

### Clear at a glance

A test puts 70 enemies on the field, about as many as Survival ever sends, and looks at the
finished picture in each of the four yards. Every one of them is far brighter than the yard
behind it, and the five kinds keep their own colours. Another test looks at the moment in which
the yard is dark.

### Loading

- **The first game** after the launcher opens took about 5 seconds to begin on the development
  machine. Meanwhile the letters of the sign come on one after another, and no time runs.
- **The other yards** are made while you play the first one, and were done 2 seconds after
  that. The longest frame meanwhile took 66 ms. You need five waves or levels to reach the
  second yard.
- **If a yard were late,** the game would go on in the old one until it is there.
- **Every remade game loads faster:** cut-out pictures need their edges filled in, which took
  2.3 seconds for one painted sign and now takes 0.4, with the same result.

### What changed in the game logic

No rule, size, speed or wave changed. In both windows:

- **The daily challenge is the same for everybody.** Where things came used to depend on how
  often you had fired. Now the same day sends the same groups to the same places. In Survival
  that holds as long as you keep up with them, because a full field holds the next group back.
  (Since the [Playtest phase](#phase-5-playtest) it holds on slow and fast computers alike, and
  however many smart bombs you use.)
- **A group's places are settled when it is sent.** Only if your ship is in the way does
  something come elsewhere.

In `game.py`, these depend on the window:

- **The mouse** always aims in the engine window, and pointing alone doesn't start the game.
  The classic window, which also runs on phones, takes a mouse for a finger until you press a
  key.
- **Thumbs:** the sticks come down wherever you touch, in the window's own coordinates.
- **Waiting:** nothing moves while the first yard is being made.

New tests, in `tests/test_neon_arena_3d.py`:

- the same hand in both windows, giving the same game to the last decimal, in Survival and
  Waves, across a change of yard;
- the daily challenge, played well and badly, in both windows;
- mouse, keys, gamepad and two thumbs, each from the first move on. The shots go to the place
  under the pointer to within a fiftieth of a radian, at the far edge as well as at the near one;
- all 20 waves to the end, letter by letter and yard by yard;
- loading, a yard that is late, and the next game finding nothing left of the last one;
- 70 enemies told apart, and the dark, as above;
- everything the HUD says, from 4:3 to 21:9 and in tall windows, with nothing cut off or on
  top of anything else;
- effects that end, and never touch the game's chance;
- reduced motion.

### Performance

- **CPU work:** about 9 ms a frame with 70 enemies on the development machine, of the 16.7 ms
  that 60 fps allow: 4.6 for the game, most of that the net, about 3 for the scene and 0.8 for
  the HUD. With 12 enemies the game takes 2.4 ms.
- **Drawing:** at most 67 draws with 70 enemies, 85 while a smart bomb goes off, and 47 into the
  moon's shadow maps. More enemies don't take more draws.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real
  GPU; LOCAL_TESTING.md has the steps.

### Against the list from the Direction phase

| Asked for | Where it stands |
|---|---|
| Playable, with every device | Done. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done: the target frame and the same moment in the game were compared side by side |
| Same game | Done, tested |
| Clear at a glance | Done, tested with 70 enemies in every yard |
| No stalls | Done here. To be confirmed on a real GPU |
| Fast enough | The processor's part is. The graphics card's part has not been measured |

`python tools/neon_arena_shots.py` stages the eighteen moments the picture is made from.

### Left for later phases

- **Feel:** done since, see [below](#phase-3-feel).
- **Interface:** done since, see [below](#phase-4-interface).
- **Playtest:** done since, see [below](#phase-5-playtest).

## Phase 3: Feel

![Fifteen moments: the ship turns hard and its flame points the other way, a shot leaves its nose, a splitter rocks under a hit, broken glass on the ground, a letter of the sign strikes, a smart bomb dims the yard, the next yard's lamps come on, a drop in a puddle, a dead letter that tries once more, the light of a train, a cat, steam and a tin, a ball in the pins, a coin, and a hand of cards. Most of them are seen from closer](media/neon-arena-feel.jpg)

### Sound

Both windows get the new sound. Its recipes are in `games/neon_arena/sound.py`, tuned to C minor,
the key of the game's music. Most of them are played as recordings, put together by
`tools/audio` from the recordings the other games already use.

- **Four yards, four airs.** Each one hums, because the whole yard hangs on one old
  transformer:

  | Yard | All the time | Now and then |
  |---|---|---|
  | The Motel | Gutters that still run, a car a street away | A drop, a dead letter that buzzes, a train |
  | The Diner | An extractor fan with a loose cover | Steam, a tin rolling, a cat |
  | The Lanes | The machine that sets up the pins, still plugged in | A ball and ten pins, a drop, a buzz |
  | Lucky | Wind in loose sheet steel, slot machines | A coin, cards in the wind, a buzz |

- **You hear what is after you.** The more tubes are near your ship and the nearer they are, the
  louder they hum, and from their side. A gravity well has a note that keeps falling and never
  gets anywhere.
- **Tubes** strike before they catch, so you hear an enemy coming about a second before it can
  hurt you, from where it will be. Each kind has its own pitch when its glass breaks.
- **Shots** are heard up to twelve times a second. They are short and quiet, and no two in a row
  need to be alike.
- **Gems** climb a scale while you pick them up one after another.
- **The sign:** its letters climb a scale of their own, and the fifth is followed by the whole
  chord.

### The ship

`games/neon_arena/motion3d.py`. The rules still decide where everything is. What is added is
only for the eye:

- **It banks** into a turn, swings a little past, and comes back.
- **Its flame** points away from where the stick pushes it, not from where it aims. It leaves a
  short trail of embers.
- **Every shot** flashes at the nose and knocks the ship back by up to 3.5 cm, where the ship is
  about a metre long.

### Glass and current

- **A hit rocks** the tube it doesn't break. A splitter or a snake's head that holds just one
  more hit flickers, and so does a gravity well for its last four. None of them ever goes dark.
- **For a moment the gas keeps the shape** of a tube that has just gone.
- **Broken glass stays** on the ground for up to five and a half seconds and is dimmer there, so
  that nobody takes it for a gem.
- **A letter tries twice** before it burns, and sparks fly off it.
- **A smart bomb takes the current** from the sign, the lamps and the frame for 0.6 seconds, and
  a lost ship for almost a second. Enemies, shots and your ship keep their light.
- **Between two yards** a switch falls and the lights go. When it is thrown again, the work
  lamps come on one after another from left to right, and the frame last. You hear a relay for
  each of them.

### The yards are alive

`games/neon_arena/life3d.py`. Whoever you hear, you also see, on the side you hear them from:

- a drop sends rings through a puddle, and a dead letter of an old sign flickers;
- only the light of the train's windows gets into the yard, and sweeps over the ground;
- steam comes up from under the kitchen, and a tin rolls and stays where it stops;
- a cat walks along behind the net, stops and looks at you. It runs when something big breaks;
- a ball rolls into ten pins, and a few seconds later somebody sets them up again;
- a coin spins until it lies flat, and the wind takes somebody's cards.

Nobody is ever in the way. A drop's rings lie faintly on the ground under the net, and everybody
else keeps to the strip behind its far edge. Moths fly round the two lamps beside the sign, and
in The Motel and The Lanes the last of the rain still falls. The Particles setting thins out
moths, rain, steam and cards.

### Reduced motion

Nothing flickers, rocks or recoils. Letters and lamps simply fade in and out, the lights don't
dim for a bomb, and nobody comes by. All the sounds stay.

### Gamepad rumble

- **Small:** a tick for a higher multiplier, a tap for an empty bomb.
- **Middle:** a splitter, a snake's head, a letter of the sign, a new ship or bomb, and the
  switch between two yards.
- **Big:** a gravity well breaking, a smart bomb, and a lost ship, which is the longest.
- **All the time:** a soft pull while you are close to a gravity well.

A small one never cuts a bigger one short. Shots don't shake the gamepad: twelve a second would
drown out everything else.

### Fairness

No rule or number changed. The same made-up hand played three games of Survival and two of Waves,
four minutes each, on the version approved last time and on this one. Both gave the same score,
the same enemies in the same places, and the same chance to come. Sounds that vary now draw from
a chance of their own.

### Performance

- **CPU work,** with 70 enemies on the development machine: the game takes 5.4 ms a frame, the
  enemies' models 2.0 and the HUD 0.9, the same as before.
- **The whole picture** took about 1 ms longer than before (28.9 ms against 27.7). The
  development machine draws it without a graphics card, so only the difference means anything.
- **Drawing:** 71 to 79 draws with 70 enemies, and at most 94 while a smart bomb goes off.
- **Loops of sound:** the yard's air, the ship's flame, the enemies' hum and the well's pull, so four at
  most, and five while one yard gives way to the next.

### Not verified here

- **Sound:** the development machine has no audio device. The sounds are tested for seams,
  level and clean ends, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** whether flicker, recoil and dimming feel right over a long game needs a person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/neon_arena_shots.py --feel` stages the
moments above and saves the sheet at the top of this section. The tests are in
`tests/test_neon_arena_feel.py`.

## Phase 4: Interface

![Twelve moments: the first game with its three drawings, a later game with a gamepad, a touch screen, the multiplier going up, a new smart bomb on its way to the others, a snake that is new, a hint in a tight spot, a lost ship and what it cost, the last ship near a new best, a new best, and the end of two runs](media/neon-arena-interface.jpg)

The signs are the yard's own kind: dark glass with a neon tube bent round its edge, in the colour
of the field's frame (`games/neon_arena/hud3d.py`). They hang in the two far corners, and the
field stays free.

### While you play

- **On the left:** the multiplier, large, in a ring of ten tubes. Each gem lights one, and when
  all ten burn, the number goes up. Beside it are the score, how far it is to your best, and three
  short bars: two to a smart bomb, and the third to a bomb and a ship.
- **On the right:** the level or wave in a ring that fills up, the name of the yard, the time or how
  many enemies are left, and your ships and smart bombs. A new one flies over from the bar that
  brought it. With no ship in reserve it says Last ship.
- **On the field:** only points, small and added together. A lost ship, a new wave, a new yard and
  a new best are written under the old sign for about two seconds. As soon as your ship or an
  enemy is under the words, they fade to a fifth.
- **When a ship is lost,** the old multiplier falls off its ring, and the words say what it cost:
  Multiplier ×22 to ×11.
- **A new best** is marked the moment you pass your old one, with a sound of its own and a push on
  the gamepad. From a tenth below it, the sign counts what is missing.

### Before the first move

- **Three small moving drawings** show all there is to know: you fly one way and fire another, ten
  gems raise what every hit is worth, and a smart bomb clears the field round you. They are there
  for the first three games of each mode.
- **After that,** one line says what there is to beat.
- **What to press** is named for the device in use, and so are the three controls.

### Who is new, and hints

The first time a kind of enemy comes, a small sign on a line goes with it for three seconds:

| Kind | What it says |
|---|---|
| Diamond | Comes straight for you |
| Pinwheel | Drifts about, and never follows you |
| Splitter | Three hits, and three small ones come out |
| Snake | Only the head can be hurt |
| Gravity well | 14 hits. It pulls in all that comes near |

Four things are said when they matter:

- five enemies are close and you have never used a smart bomb: which button it is;
- your shots keep bouncing off a snake: aim for its head;
- most gems go out before you get there: ten of them raise the multiplier;
- you have not moved for five seconds: keep moving.

Each of these signs and hints comes in two games at most, and then never again.

### When a run is over

One panel tells how it went:

- **The four old signs,** with the letters this run lit.
- **How the multiplier climbed,** second by second, with a mark for every smart bomb and every lost
  ship. The one that cost most is named.
- **The gems** you picked up, out of all there were.
- **What you shot down,** by kind.
- **A title and a tip:**

| How it went | Title | Tip |
|---|---|---|
| Higher than ever | Brighter than ever | 12,400 above your best so far. |
| As high as your best | Level with your best | One more diamond would have beaten it. |
| Up to a tenth below it | So close | 9,451 more to reach your best. |
| All 20 waves | Arena cleared | All 20 waves, with 2 ships lost. |
| Any other run | Lights out at The Motel, The Diner, The Lanes or Lucky | The first of the tips below that fits |

1. Moving and firing are apart: do both at once. (Nothing was shot down.)
2. You still had 2 smart bombs. Every new ship has at least 2. (None was ever used.)
3. Snakes took 2 of your 3 ships. Only the head can be hurt.
4. You still had 3 smart bombs when the last ship was lost.
5. 90 of 100 gems went out before you got there.
6. 8 s short of level 3.
7. A lost ship took your multiplier from x22 to x11.
8. Ten gems raise the multiplier, and it counts for every hit.

- **The daily challenge** measures you by today's best instead.
- **Going on:** any key, click, tap or button goes on after 1.6 seconds, and it goes on by itself
  after nine. R (View on a gamepad) starts again at once, without the results.

### Every window

Nothing overlaps from 3:4 to 32:9. In a narrow window the signs get smaller and the end panel is
as tall as a page. On a touch screen the start panel stays clear of both thumbs.

### What changed in the game logic

No rule or number changed. The same made-up hand played three games of Survival and two of Waves
on the version approved last time and on this one, and both came out the same, shot for shot.

One old mistake is fixed: once in a while, an enemy that came while a smart bomb was still going off
could not be hurt by it. Now the bomb takes everybody it reaches.

In both windows:

- **The results** have the titles and tips above.
- **A new best** is marked as it happens.
- **LB and RB** set off a smart bomb as well as A, so both thumbs can stay on the sticks.

Only in the engine window: the look at how the run went, the ways to skip it, and a pause button on
touch screens. The classic window keeps its pace and its own look.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game: The
Motel with its whole sign burning, and a gravity well that pulls the net down
(`arcadium/assets/covers/neon_arena.jpg`, credited in `assets/CREDITS.md`). Without the file, the
old drawing comes back.

### Reduced motion

Nothing flies, falls, rolls or swells: numbers change, new ships and bombs are simply there, and
the drawings stand still at their most telling moment.

### Performance

- **While you play,** drawing the interface takes 1.0 ms of a frame with 70 enemies on the
  development machine, where it was 0.5 before. A frame has 16.7 ms at 60 fps.
- **The 3D scene** costs what it did, with the same number of draws.

New tests are in `tests/test_neon_arena_interface.py`.

### Not verified here

- **Touch and gamepad:** tested with made-up touches and button presses, not with real ones.
- **The new sound** for a best has been measured, but nobody has listened to it yet.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/neon_arena_shots.py --interface` makes the
pictures above.

## Phase 5: Playtest

![How long a run of Survival lasts before and after, by how good the player is: before, the best three went on for 9 minutes, 19 minutes and without end, now they end after about 7, 8 and 9 minutes, and for beginners nothing changes. By pictures drawn a second: an average player lasted 3:38 at 20 and 7:20 at 144, now 5:35 and 5:54. Below, an extra ship that says the next one comes at 525,000, a new ship with four smart bombs, and a new ship whose ring is still lit because a diamond is on top of it](media/neon-arena-playtest.jpg)

### How it was measured

`tools/neon_arena_playtest.py` lets made-up players fly in the game itself, without its picture
and sound, on every core, in about eight minutes. Both versions were measured with the same
players. The full tables are in [neon-arena-playtest.md](neon-arena-playtest.md).

The players look at the field a few times a second, think a little way ahead for the things they
keep an eye on, and do what they decided a moment later:

| Player | From seeing to doing | Looks | Keeps an eye on | Thinks ahead | Aim is off by about |
|---|---|---|---|---|---|
| Expert | 0.19 s | 11 times a second | 12 things | 0.85 s | 3 degrees |
| Average | 0.28 s | 6 times a second | 6 things | 0.6 s | 6 degrees |
| Beginner | 0.38 s | 5 times a second | 4 things | 0.4 s | 9 degrees |

How good a real player is on this scale is an assumption, so the tables also go through the whole
range from beginner to expert, and beyond. What counts is one version against the other.

### What it found, and what changed

Everything here changed in both windows.

1. **Survival had no end for good players.** An extra ship came every 75,000 points, and with the
   multiplier at its highest that is a few seconds' work. All 25 of the expert's runs were still
   going after 15 minutes. The best score then measured patience.
   - **Change:** each extra ship takes twice the points of the last. They come at 75,000, 225,000,
     525,000, 1,125,000 and so on, with two smart bombs evenly in between. The three bars
     fill more slowly, and the words say when the next one comes.
   - **Result:** the expert's run in the middle ends after 9 minutes, at level 13. Somebody a good
     deal better lasts 11 to 12 minutes. Better still, and half the runs outlast 20 minutes,
     but we assume that nobody is that quick.
2. **Saving smart bombs was punished.** A new ship had two, however many were left. An average
   player had more than two in two of three cases, and lost them with the ship.
   - **Change:** a new ship keeps what you had, and has at least two. The two fresh ones are fair
     and stay: beginners hardly ever have more.
3. **Then a smart bomb was worth little.** With fewer of them, an average player who used them
   early lasted 5:45, against 5:07 for one who never did.
   - **Change:** in Survival nobody else is sent out for three seconds after a bomb.
   - **Result:** an average player who never sets one off lasts 5:00, one who does so when there
     is no way out 5:47, and one who does it as soon as it gets crowded 6:17.
4. **How good you were depended on your computer.** The ship fired 8.6 times a second at 60
   pictures a second and 9.6 times at 144. At 20, enemies moved in leaps and fast shots could jump
   over them. An average player lasted 3:38 on the slowest and 7:20 on the fastest.
   - **Change:** long frames are worked out in parts of a fiftieth of a second, and the ship fires
     just as often on every computer.
   - **Result:** 5:35 and 5:54.
5. **New ships were lost the moment their protection ended,** because something was already on top
   of them. Of 533 new ships of the average player 18 went in the first tenth of a second, and 73
   within 0.7 seconds.
   - **Change:** the protection goes on while something is on top of the ship, for a second at
     most, and its ring stays lit as long.
   - **Result:** 3 of 251 in the first tenth of a second, and 24 within 0.7 seconds. In all, 10 of
     100 go that early instead of 14.
6. **The daily challenge was not quite the same for everybody.** Which group came next depended a
   little on how fast the computer was and on how you had played.
   - **Change:** only the time a group was due decides who comes. As long as you keep up, everybody
     meets the same groups in the same order.
7. **Shots that were still flying scored after the last ship was gone.** They could even bring a
   ship, or clear the last wave of a lost run.
   - **Change:** the links of a snake that is already bursting count at once, and after that
     nothing does.

### What got harder

Waves always ended, so it needed no change, but the same rules hold there: its extra ships cost
more too. For beginners and experts that makes hardly any difference. In between, fewer runs clear
all 20 waves:

| How good, from beginner (0) to expert (1) | 0 | 0.2 | 0.4 | 0.6 and up |
|---|---|---|---|---|
| Before | 0% | 57% | 90% | 100% |
| After | 0% | 17% | 47% | 100% |

(The average player of the tables is between 0.4 and 0.6.) We left it like this: before, somebody
only a little better than a beginner cleared the whole mode more often than not. If it feels too
hard, `gift_at` in `game.py` is the place to change it.

### As it should be

- **The opening of Survival.** A faster one only took ships from beginners.
- **What takes ships.** Diamonds take about two of three, and everything else has its share,
  down to 1 of 100 for gravity wells.
- **The pieces of a splitter.** Letting them do harm a little later made no difference.
- **The clearing around a new ship, and its 2.6 seconds.** A larger one and a longer time hardly
  helped.
- **Trophies.** A beginner gets the first within seconds, and an average player has seen nearly all
  of them after a run of each mode.
- **Arrow keys.** Aiming in eight directions costs an average player about a sixth of the run. The
  mouse and the right stick are there for whoever minds.

### How far players get

The run in the middle, before and after:

| | Expert | Average | Beginner |
|---|---|---|---|
| Survival, minutes | no end → 9:09 | 6:38 → 5:50 | 1:53 → 1:56 |
| Survival, score | no end → 3.6 million | 1.1 million → 890,000 | 18,000 → 21,000 |
| Extra ships in Survival | no end → 3.7 | 8.7 → 3.0 | 0.1 → 0.1 |
| Waves lit | 20 → 20 | 20 → 20 | 8 → 8 |
| Runs that clear all 20 waves | 100% → 100% | 96% → 84% | 0% → 0% |

- **Best scores you have stay,** also those that would be hard to reach today.
- **Not modelled:** getting tired, panic, and learning from one run to the next.

### Found in review

An independent review of the code found these, all fixed:

- on a slow computer the net was bent two or three times as far as it should be;
- a smart bomb changed which groups a daily challenge sent next;
- shots after the last ship still counted (number 7 above);
- in the measurements, new ships that were still flying at the end of a run were left out, which
  made new ships look more at risk than they are. Both versions were measured again.

### Frame cost

Nothing changed at 60 pictures a second: with 70 enemies the game takes 3.4 ms of a frame on the
development machine, and the interface 1.1, with the same number of draws as before. At 30 pictures a
second, where a frame is worked out in two parts, the game takes 6.4 ms instead of 5.5, of 33. The
development machine has no GPU, so 60 fps still has to be confirmed on real hardware.

New tests are in `tests/test_neon_arena_playtest.py`.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Playable, with every device | Done; covered by tests, and played through by the made-up players. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done |
| Same game | Done, with measured changes in both windows: the list above |
| Clear at a glance | Done; measured in the [Rebuild phase](#phase-2-rebuild) |
| No stalls | Done here. To be confirmed on a real GPU |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D46 to D50 |
