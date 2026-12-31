# Ember Depths remake

**Phases 1 (Direction), [2 (Rebuild)](#phase-2-rebuild), [3 (Feel)](#phase-3-feel) and
[4 (Interface)](#phase-4-interface) are approved, and [phase 5 (Playtest)](#phase-5-playtest),
the last one, is ready for review.** This is the eleventh remake on the Arcadium engine. The ten
before it:
[Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md),
[Spectre Hunter](spectre-hunter.md), [Word Rescue](word-rescue.md),
[Lantern Maze](lantern-maze.md), [Marble Garden](marble-garden.md),
[Skyline Stack](skyline-stack.md), [Tumble Block](tumble-block.md) and
[Neon Arena](neon-arena.md). See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: floor 2, in the Undercroft, rendered by the engine](media/ember-depths-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules, and `python tools/demos/ember_depths_target.py` lets you play it:

- W A S D or the arrows walk, and Q E Z C walk on the slant. A click walks there, or strikes.
- Space waits a turn, G picks up, and 1 to 8 use what is in the pack.
- N goes down a floor. O pours oil into the lantern and P lets some out.
- R starts the scene again, and H hides the HUD.
- `--look hollow`, `warden`, `sunken`, `ember`, `eater`, `dark` or `dawn` opens on another scene.
- `--look cast` lines up everyone in the Depths, and `--look loot` everything to be found.

The mood board below collects the four realms and their palettes, the line-ups, the materials,
and the same room in today's version for comparison
(`tools/demos/ember_depths_moodboard.py` builds it).

![Mood board](media/ember-depths-moodboard.jpg)

## The pitch

Ten floors down, one failing flame. You go down through a cellar that masons once took pride
in, through the halls of whoever moved in after them, through what the water took, and into
rock that is still on fire. You carry the only light there is. It shows you a room, and
whatever was already in it. Every turn burns a little oil, and the dark comes a little closer.

Today's Ember Depths is flat tiles with small signs on them, drawn at 1280 x 720. Its rules are
deep and fair, and they stay. The remake builds the place those rules describe.

## Pillars

| Pillar | What it means in the game |
|---|---|
| One lantern is all the light | It is a real lamp in your hand, with real shadows. It reaches as far as the rules say you can see, so the oil gauge is the picture itself. |
| You see what you know | Rooms you have left stay as a cold, dim memory. What you have not found is black: no edge, glow or shadow gives it away. Tests check that. |
| Danger shows before it strikes | Whoever is about to strike hard rears back, and the tiles it will hit burn red on the floor. |
| Same rules, same scores | Ten floors, the same creatures, finds, numbers and trophies. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** turns, fighting, oil and what happens without it, the pack, potions and scrolls,
  both bosses.
- **Floors:** the same seed builds the same ten floors, with the same finds in them.
- **Modes:** Normal and Daily.
- **Progress:** saves, high scores and the five trophies.
- **Controls:** keyboard, mouse, gamepad and touch.

Nothing in `game.py`, `world.py`, `dungeon.py` or `data.py` changed for this phase. The target
scene plays by them.

## Scale and camera

- **Scale:** a tile is 1.5 m, and a wall as high as a tile is wide.
- **Camera:** it looks down at 57 degrees from a little to the south, through a long lens, so
  tiles stay nearly square and creatures still have a face.
- **Cut open:** a wall that would hide a floor you know sinks to knee height. One with a floor
  behind it that you have not found stays up, because sinking would give it away.
- **As much as the lantern shows:** the picture is always as tall as the light reaches. With
  little oil it draws in, from 27 tiles across to 17.
- **Pointing is exact.** A click finds the tile it points at, on every shape of screen from
  32:9 to an upright 9:16. On a square or upright screen, a lantern full to the brim reaches
  past the sides; at least six tiles each way are always in the picture.
- **Post:** filmic tone mapping, a soft bloom on the flame, and a vignette.

## The four realms

Today all ten floors look alike but for their colour. Now they lie in four realms:

| Realm | Floors | Built of | Who left what |
|---|---|---|---|
| The Undercroft | 1 to 3 | Pale stone in large, worn blocks | Urns, empty bottles and cobwebs |
| The Hollow | 4 and 5 | Red-brown brick under soot, laid in a basket pattern | Iron chains, red banners and bones; the Warden's hall |
| The Sunken Halls | 6 to 8 | Green stone under a hand of black water, with a few dry slabs | Reeds, shells and spouts; moss on the walls |
| The Ember Deep | 9 and 10 | Black rock in columns, split, with fire in the cracks | Cinders and needles of glass; the Lantern Eater |

On floor 10, daylight falls through the way out, and it is the only light in the game that you
do not carry.

## What things are made of

- **Stones** are cut one by one, with worn edges, and no two look alike. A lamp held this near
  shows every joint, so they are real blocks and not a picture of them.
- **You** wear a blue hood and carry the lantern on a pole, above the walls. The weapon in your
  hand and the armour you wear are the ones in your pack: six of each, all different.
- **Creatures** can be told apart by shape alone: a green blob, a spider with too many eyes, a
  barrel with a fuse, a walking hat with a glowing wand, a mossy hulk, a sheet of mist, a
  crowned robe with a staff, a red imp. The two bosses are the largest things in the Depths.
- **A sleeper** sags, its eyes are out, and it breathes.
- **A mimic** asleep is the chest, down to the last nail, and a test compares them.
- **Finds** glow faintly, so that you see them at the edge of the light. A bottle shows its
  colour and shape and nothing more until you know what it is.
- **Water** mirrors the lantern and whoever stands in it.

## Interface sketch

The target frame shows a first HUD in the launcher's style:

- **top left:** health and oil as bars, with attack and defence below;
- **top right:** the realm, the floor, the score, and a map that grows as you explore;
- **below:** the pack, with pictures of the real things, and the last messages beside it,
  which fade when nothing happens;
- **in the room:** damage, health bars over whoever is hurt, and a "z" over sleepers;
- **above:** a boss's health while you fight it, and a warning before the lantern goes out.

It is laid out for wide screens only: on an upright one the parts lie over each other. The
Interface phase will give it its final form.

## Found in today's game

To be put right as the remake goes on:

- At the start of a run, the bar with the keys lies over the room you stand in.
- The log is a box over a corner of the dungeon, and it is empty most of the time.
- The picture always shows 32 tiles, however little the lantern lights, so with the oil nearly
  out most of it is black.
- A creature you only feel, through a potion of Clarity, looks the same as one you see.
- Finds and creatures are small signs on a tile, and four of the six weapons are the same blade
  in another colour.

## Assets

Everything is made in code:

- the stones, bricks and rock of the four realms, and the pictures on them;
- 15 kinds of things that stand or hang about;
- you, eight creatures, the imp and the two bosses, with their poses;
- 12 weapons and armours, bottles, scrolls, flasks, coins and chests.

No asset needs a licence.

## Engine work

Done for this phase:

- **Building in cut stone** (`engine/masonry.py`): blocks, slabs, joints and arches. It was
  Lantern Maze's own until now. Its 156 pieces come out exactly as before.
- **Light that reaches round things** (`GroundLight.wrap`): the picture of the light on the
  floor now also lights walls and whoever stands on it.
- **Hiding what is not known** (`GroundLight.veil`): the same picture can say where nothing
  may be seen at all, and no lamp or glow shows there.
- **Cloth on a body** (`figure.drape`), which came over from Spectre Hunter.

All of it is off unless a game asks for it, and the other remakes look as they did.

Needed in Rebuild (all there now, see [below](#phase-2-rebuild)):

- the game's own turns driving the scene in the engine window: steps, blows, spells, stairs
  and falls, each at its own pace while the rules wait for nobody;
- the next floor made on a background thread. One floor takes 50 to 70 ms here once the stones
  of its realm are made, and up to half a second before that;
- a creature you only feel has to look different from one you see. In the target it stands
  black in the dark;
- a Pale Wraith inside a wall has to rise above it;
- the picture of the light and the choice of stones cost more processor time than they need
  to.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
ten remakes. The target's scenes took at most:

- 130 draws, and about 380 into the lantern's shadow maps;
- about 245,000 triangles, in the Hollow, where every brick is a block;
- about 10 ms of processor time a frame before drawing, measured with a profiler running,
  which makes it slower. It is the first thing to bring down.

The Sunken Halls also draw what the water mirrors, at half the resolution. No real GPU has run
any of it yet.

## What the Rebuild phase must deliver

- **Playable:** Normal and Daily from the first floor to the way out on the engine, with
  scores, trophies and saves, by keyboard, mouse, gamepad and touch.
- **Matches the target:** the four realms look like their mood-board frames.
- **Same game:** rules, floors and numbers are unchanged, and the tests that play the game
  still pass.
- **Keeps its secrets:** nothing you have not found can be seen, on any floor.
- **Clear at a glance:** every creature stands out from the floor in every realm, near the
  lantern and at the edge of its light.
- **No stalls:** a new floor never freezes the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The first floor; fights in the four realms; both bosses; the lantern nearly out; whom you only feel through Clarity; a scroll of Fire and a Powder Keg; a new floor, the pack, the map and the touch buttons; a run lost, the way out and the results, played in the engine window](media/ember-depths-rebuild.jpg)

The game now runs on the engine in the engine window, from the first floor to the way out:

- Normal and Daily, on all ten floors in the four realms from the Direction phase;
- you, the creatures, both bosses and everything to be found, exactly where the rules have them;
- blows, bolts, spells, blasts, deaths, chests, stairs and falls;
- a first version of the HUD, with the pack, the map and buttons for mouse and touch.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game
logic, so scores, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| A step | You walk from tile to tile, and turn to where you go or strike. The camera follows |
| Someone comes out of the dark | They fade in at the edge of the light, and out again when you lose them. Nobody is followed into the dark |
| Someone is about to strike hard | They rear back, and the tiles that will be hit burn red |
| A blow | Chips fly in the victim's own colour, and the number stands over its head |
| A bolt | It flies as a streak of light, and lights the floor under it |
| A Powder Keg | It hisses and swells. Then a ring of fire, sparks and smoke take everything beside it |
| Clarity | Whoever you feel but cannot see is a violet outline, unlike anyone in the light |
| A wraith in a wall | It stands out of the top of the wall, where you can see and strike it |
| A new floor | The lantern opens on it from your feet, under the floor's name |
| The oil runs low | The light draws in and flickers, and so does the picture. A label counts the turns left |
| You fall | You go over sideways with the lantern beside you, and the light closes |
| The way out | You climb the steps into the day |

- **A mimic gives nothing away.** Asleep, it has the look, the glow and the description of a
  chest, and it stays on a floor you remember just as a chest does. The classic window forgets
  it there, which tells it from the real thing.
- **What you remember** is dim and still. Finds you have seen stay visible, but creatures don't.
- **Numbers** over one head stack up and never cover each other.
- **Reduced motion:** nothing shakes, flickers, floats, slides or fades in.

### The pack, the map and the hands

- **The pack** shows a picture of each real thing. Open, it says what is known about the one you
  choose. The map grows in the corner, and opens large.
- **Mouse:** a click walks there, strikes, picks up or waits, on the tile under the pointer.
  Pointing at someone says who it is.
- **Touch:** the same with a tap, and buttons for waiting, picking up, the pack, the map and
  pause.
- **Gamepad:** the cross and the stick now walk, in eight directions. A picks up or waits, X
  opens the pack, Y the map, and B closes the pack. This works in both windows.
- **Every shape of window**, from 32:9 to an upright 9:16. On an upright one the parts have
  places of their own. In the Direction phase they lay over each other there.

### Loading

Times are from the development machine, which has no graphics card:

- **The first floor** is there about 2 seconds after the start of the first run. The flame
  burns meanwhile, and no turn passes.
- **The next floor** is made while you play, on a background thread. It was ready at most half a
  second after you arrived on the one before it. A floor takes far longer than that to cross.
- **No stalls:** the longest frame while a floor was being made took 100 ms, once, as the stones
  of the Hollow came in. Most stayed under 25 ms.
- **If a floor were late,** the game would wait for it at the stairs, with the flame burning,
  and lose nothing.

### What changed in the game logic

No rule, number or floor changed. In both windows:

- **The gamepad walks**, as above. Holding a direction walks as fast as holding a key.

In `world.py`, `World.peek` looks at a floor before you get there, for the background thread. A
test compares every floor of several runs with the one you then come to.

In `game.py`, the engine window tells the scene of moments, waits while a floor is being made,
and shows a pause button on a touch screen.

New tests, in `tests/test_ember_depths_3d.py`:

- the same hand in both windows, giving the same run turn by turn, in Normal and Daily;
- all ten floors down and out into the day, with the trophies on the way;
- floors made ahead, a floor that is late, and leaving a boss and coming back;
- keys, mouse, touch and gamepad, with slants, taps and holding;
- nothing on the stage that the run does not know of, on a floor of every realm;
- the mimic, the outlines of Clarity, and the wraith in a wall;
- the whole interface in seven shapes of window with four devices, with nothing cut off or on
  top of anything else;
- effects that end, and never touch the game's chance;
- reduced motion.

### Performance

- **Processor:** 7 to 8 ms a frame on the development machine in three of the realms, of the
  16.7 ms that 60 fps allow, and 11 ms in the Sunken Halls, where the water mirrors. The slowest
  frames there took 14 to 17 ms. The HUD takes 1 ms of it, and a turn of the rules 1 to 3.
- **Walls and light are only worked out again when something has changed**, and the tests compare
  what is kept with what would come out anew.
- **Drawing:** at most 132 draws, and about 390 into the lantern's shadow maps.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real
  GPU; LOCAL_TESTING.md has the steps.

### Against the list from the Direction phase

| Asked for | Where it stands |
|---|---|
| Playable, with every device | Done. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done: the same scenes were compared in the game and in the target |
| Same game | Done, tested |
| Keeps its secrets | Done, tested on a floor of every realm |
| Clear at a glance | Looked at in all four realms. The Playtest phase will measure it |
| No stalls | Done here. To be confirmed on a real GPU |
| Fast enough | The processor's part is, with little to spare in the Sunken Halls. The graphics card's part has not been measured |

`python tools/ember_depths_shots.py` stages the eighteen moments the picture is made from.

## Phase 3: Feel

![Fifteen moments: a step in black water with rings behind you, a wall that sends the lantern swinging, a blade on its way, the blow landing and driving a Gloomling back, the Glass Blade, a Moss Brute's fists, a Glim Mage's bolt in the air, the same bolt landing, the Warden's charge and its trail, a rat along a wall, bats, a pale fish, a tongue of fire between two stones, a moth at the lantern, and the Lantern Eater giving back what it took. All of them are seen from closer](media/ember-depths-feel.jpg)

### When things happen

The rules still settle a whole turn at once. What you see, hear and feel of it now comes in an
order (`games/depths/beats.py`):

- **Your blow** swings for 0.08 seconds and then lands. Whoever is left answers after that, one
  shortly after the other.
- **A shot** leaves, crosses the room and hurts when it gets there, 0.1 to 0.3 seconds later.
- **Nothing is known before it lands.** Until then the health bars stay where they were, whoever
  is already dead by the rules still stands, and the messages, the score and the kills wait too.
- **Nobody waits for it.** The game takes your next key exactly as early as before, and somebody
  who holds a key down plays as fast as ever.

### Sound

Both windows get the new sound. Its recipes are in `games/depths/sound.py`, tuned to C minor, the
key of the game's music. Stone, water, steel, wood, coins and fire are played as recordings, put
together by `tools/audio` from the recordings the other games already use. Voices and spells are
made in code.

- **Four realms, four airs:**

  | Realm | All the time | Now and then |
  |---|---|---|
  | The Undercroft | A draught that has the halls to itself | A drop, a slab that settles, a sigh |
  | The Hollow | Old heat in the brick, a slow drum far off | A chain, a door, a moan |
  | The Sunken Halls | Water that is never quite still | A drop, a drain, a frog |
  | The Ember Deep | The fire under the rock | A crack, the mountain's groan, a hiss |

- **The lantern** burns close by you. It gutters when the oil runs low, and when it is out you
  hear what comes instead.
- **Underfoot:** stone, clay, water and rock each have a step of their own. From the Leather Coat
  on you also hear what you wear.
- **Everybody has a voice and feet of their own.** A blow is made of what you strike with and
  what you strike: shell, wood, cloth, iron or something soft.
- **What is coming is loudest:** a Moss Brute rearing up, the Warden lowering its horns, a keg's
  fuse. They come from the side where they are.
- **The music** steps back for a blast, a scroll of Fire, both bosses and the end of a run. It
  grows while somebody is after you.

### Weight

`games/depths/motion3d.py`. The rules still decide where everybody stands. What is added is only
for the eye:

- **The lantern is a real pendulum.** It hangs back when you set out, swings on when you stop, and
  is knocked about by walls and blows. Its light comes from the flame, so the shadows in the room
  sway with it.
- **You sink into a step** a little, and a wall stops you with a bump that you feel.
- **A blade leaves a sheen** where it went. Whoever it hits is driven back and is at once in their
  place again, a Gloomling further than a Moss Brute. A blow that hits you does the same to you.
- **A charge is run,** tile after tile at 20 tiles a second, and leaves a trail. Before, however far
  the Warden came, it was there in the same blink.
- **Heavy feet and fists** move the ground and the picture.

### The camera

It leans up to half a tile to where you are going, is drawn a little towards a boss that is awake
and takes in a little more of the room. A blow moves it the way the blow went. On a new floor it
begins close to you and draws back as the lantern opens.

With a mouse or a finger it neither leans nor is drawn: the floor has to hold still under the
pointer. The tile you point at always is the one you see there.

### The realms are alive

`games/depths/life3d.py`. Whoever you hear of them, you also see:

- a moth finds your lantern when you stand still, and can't keep up when you walk on;
- a rat runs along the foot of a wall, stops once to listen, and runs on;
- bats come out of the dark over your head and go back into it;
- drops fall into the black water and send out rings, and now and then a pale fish goes by;
- sparks come up through the cracks of the Ember Deep, and sometimes a tongue of fire.

They only come where you see the floor just now, so they never give away what you have not found.
Nobody is in the way, and whoever finds their way blocked is gone. The Particles setting thins
out what drips, trickles and sparks.

### Reduced motion

Nothing swings, gives way or leans, and nobody comes by. All the sounds stay, and so does the
order in which things happen.

### Gamepad rumble

- **Small:** a wall, a step of somebody heavy nearby, something found, your heart when little
  health is left.
- **Middle:** a blow you deal, a chest, a spell, the stairs, and every sign that something is
  coming.
- **Big:** a blow you take, by how much it hurt; a charge, a blast, a scroll of Fire, a boss that
  falls, and the end of a run.

A small one never cuts a bigger one short.

### Fairness

No rule or number changed. The same made-up hand played 24 runs, down to floors 4 to 6, on the
version approved last time and on this one. Every turn was the same: where everybody stood, their
health, the oil, the score and the chance to come. A few more points are tested:

- Feet are only heard of those you see. Somebody who wakes up out of sight is heard to stir, and
  no more: not who it is.
- Sounds, visitors and effects draw from chances of their own.

### Performance

- **Processor:** 7 to 9 ms a frame on the development machine in three of the realms and 12 ms in
  the Sunken Halls, up to 1 ms more than before. The slowest frames there took up to 23 ms, over
  the 16.7 ms that 60 fps allow. The Playtest phase looks into it.
- **Drawing:** at most 132 draws, the same as before.
- **Loops of sound:** at most six at once, which is as many as the game can play. That takes a
  boss and a burning keg in sight just as the oil runs low.

### Not verified here

- **Sound:** the development machine has no audio device. The sounds are tested for seams, level,
  clean ends and how soon a blow is heard, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** whether the lantern's swing and the camera feel right over a long run needs a
  person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/ember_depths_shots.py --feel` stages the
moments above and saves a sheet of them. The tests are in `tests/test_ember_depths_feel.py`.

## Phase 4: Interface

![Twelve moments: the first game with its three drawings, a later game with a mouse, a creature that is new, a hint, finds on their way to the pack, who is near in a fight, what an unknown potion may be, a better weapon, the big plan of a floor, a new best, and the end of two runs](media/ember-depths-interface.jpg)

The lantern is the heart of the interface as well: it hangs in the top left corner with as much oil
in it as yours has, and swings when yours does (`games/depths/hud3d.py`). The middle stays free.

### While you play

- **Top left:** the lantern, your health, and how many turns the light still lasts. What you just
  lost stays on the bar for a moment, pale. Whatever ails or helps you is listed below, with the
  turns that are left of it.
- **Top right:** the realm and the floor, ten marks for the way down, the score, and how far it is
  to your best. Below is a small plan of what you have seen.
- **Who is near:** up to four of those you see, with a picture and their health. Whoever is about
  to strike or burst comes first, and it says so. Whoever sleeps comes last.
- **At the bottom:** what you wield and wear in two places of their own, the eight slots of the
  pack, and what has just happened.
- **What you find** flies from the floor to where it is kept: gold to the score, oil to the
  lantern, everything else to its slot.
- **A new best** is marked the moment you pass your old one, with a sound of its own and a push on
  the gamepad.

### The pack and the big plan

- **An unknown potion** shows what it may still be, and how likely each is, worked out from what
  you already know. It never depends on what this one really is.
- **Weapons and armour** are compared with what you have: Better, Weaker or The same, with a bar
  for each.
- **The big plan** marks where a passage leads on into the dark. Enter (A on a gamepad) takes you
  to the stairs once you have found them, and a click or a tap takes you to any tile you know.

### Before the first step

- **Three small moving drawings** show all there is to know: nothing moves until you do, every turn
  burns oil, and you strike by walking into somebody. They are there for the first three games of
  each mode.
- **After that,** one line says what there is to beat, and how deep you have been.
- **What to press** is named for the device in use.

### Who is new, and hints

Everybody is introduced the first time you see them, with a picture and what helps against them.
For example:

| Creature | What it says |
|---|---|
| Moss Brute | Rears back before every blow. Step away, and it hits nothing. |
| Glim Mage | Its bolts go through armour, but it has to stand in your light to aim. Go straight for it. |
| Powder Keg | Hisses, and bursts a turn later. Step away, or let it burst among others. |

Nine things are said when they matter:

- you are badly hurt and carry a potion of Healing: which button drinks it;
- a Moss Brute has its fists up: step away;
- somebody is asleep: your first blow does more;
- three or more stand beside you: back into a passage;
- the oil runs low and you have passed a flask: in which direction it is;
- half your health is gone and a boss is awake: you can go back up and rest;
- your pack is full;
- you are well and alone, with a potion you don't know: a good time to try it;
- you are hurt and alone: how resting works.

Each introduction and each hint comes in two games at most, and then never again. A chest with
teeth is never given away: not by a hint, not by the list of who is near, and not on the plan.

### When a run is over

One panel tells how it went:

- **The way down:** the plans of all ten floors, as far as you saw them, in the colours of their
  realms.
- **Your health and your light,** turn by turn, in two lines one above the other.
- **What took your health,** by who or what it was.
- **Whom you felled,** by kind.
- **Where the score comes from,** and a title and a tip:

| How it went | Title | Tip |
|---|---|---|
| All ten floors | Out of the dark | Ten floors in 1,701 turns, with 20 health left. |
| Higher than ever | Your best yet | The first of the tips below that fits |
| As high as your best | Level with your best | One more creature would have beaten it. |
| Up to a tenth below it | So close | 451 more to reach your best. |
| Any other run | Lost in the Undercroft, the Hollow, the Sunken Halls or the Ember Deep | The first of the tips below that fits |

1. You still had a potion of Healing.
2. One flask of oil burns for 80 turns. Take every one that you see. (The dark took you.)
3. You still had a scroll of Teleport. It takes you out of any fight.
4. You still had a scroll of Fire. It burns whoever you see.
5. You never tried the 2 potions you carried. Many of them heal.
6. What helps against whoever it was. There are twelve of these.

- **The daily challenge** measures you by today's best instead.
- **Going on:** any key, click, tap or button goes on after two seconds, and it goes on by itself
  after 14. R (View on a gamepad) starts again at once, without the results.

### Every window

Nothing overlaps from 9:16 to 32:9. In an upright window the pack and the end panel are as tall as
a page, and whoever is near stands in a row beside the plan. Touch screens get a pause button.

### What changed in the game logic

No rule or number changed. The same made-up hand played 24 runs on the version approved last time
and on this one, and every turn was the same.

In both windows:

- **The results** have the titles and tips above.
- **A new best** is marked as it happens.
- **From the big map** you can set out for the stairs.
- **The wording** of what has just happened is right for everybody. It used to say "a Imp" and "The
  The Lantern Eater".

Only in the engine window: the look at how the run went, the ways to skip it, and the pause button.
The classic window keeps its pace and its own look.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game: you
hold the lantern up, and four creatures come up behind you
(`arcadium/assets/covers/depths.jpg`, credited in `assets/CREDITS.md`). Without the file, the old
drawing comes back.

### Reduced motion

Nothing flies, swings or grows: numbers change, panels are simply there, and the drawings stand
still at their most telling moment.

### Performance

- **Processor:** 6 to 9 ms a frame on the development machine in three of the realms and 12 ms in
  the Sunken Halls, as before. Drawing the interface takes 1 to 2 ms of it.
- **Drawing:** at most 132 draws in the 3D scene, the same as before.

New tests are in `tests/test_ember_depths_interface.py`.

### Not verified here

- **Touch and gamepad:** tested with made-up touches and button presses, not with real ones.
- **The new sound** for a best has been measured, but nobody has listened to it yet.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/ember_depths_shots.py --interface` makes the
pictures above.

### Left for the last phase

- **Playtest:** how hard the ten floors are, whether the oil lasts, and the frame cost in the
  Sunken Halls.

## Phase 5: Playtest

![How many of a hundred runs get out alive before and after, by how good the player is: before, 12, 35, 45, 44 and 44 from beginner to expert, now 8, 30, 58, 63 and 72. What one blow of a Moss Brute takes from an average player on floors 3 to 10: before, it fell from 4.1 to 2.4, now it stays near 5. Below, a Glim Mage at the edge of the light, a caller with three imps, and the panel at the end with 1,000 points for a boss](media/ember-depths-playtest.jpg)

### How it was measured

`tools/ember_depths_playtest.py` lets made-up players go down by the game's own rules, without its
picture and sound, on every core, in about six minutes. Both versions were measured with the same
players, 100 runs each. The full tables are in
[ember-depths-playtest.md](ember-depths-playtest.md).

The players know what you would know and no more: the tiles they have seen, whoever is in the
light, and what a potion looks like until they have tried it. They differ in how careful they are:

| Player | Turns in a fight without a thought | Takes in a warning | Does something about it below | Thinks of the pack then | Tries unknown potions while well |
|---|---|---|---|---|---|
| Expert | 2 of 100 | 97 of 100 | 40% health | 95 of 100 | 95 of 100 |
| Average | 11 of 100 | 60 of 100 | 33% health | 50 of 100 | 45 of 100 |
| Beginner | 18 of 100 | 35 of 100 | 25% health | 30 of 100 | 30 of 100 |

How good a real player is on this scale is an assumption, so the tables also go through the whole
range from beginner to expert. What counts is one version against the other.

### What it found, and what changed

Everything here changed in both windows.

1. **Getting better did not help.** Of 100 runs, 45 got out alive for a player half way between
   beginner and expert, and 44 for the expert. What killed them could not be played against: the
   Glim Mage's bolts ended 27 to 44 of 100 lost runs, armour does not stop them, and three of ten
   came from somebody out in the dark whom you could not see.
   - **Change:** whoever aims from afar has to stand in your light, and needs a turn after coming
     into it, or after waking. That goes for mages, callers and both bosses. Mages and callers come to you
     now instead of waiting in the dark, and do not back away further than your light reaches.
   - **Result:** 58 of 100 get out half way up the scale, and 72 for the expert. No bolt comes out
     of the dark, and mages end 4 to 17 of 100 lost runs. Of the health that creatures take, 3 to 4% goes to
     somebody you had not seen, instead of 16 to 22%.
2. **Armour outgrew the blows.** A Moss Brute took 4.1 health from an average player on floor 3,
   and 2.4 on floor 10. From floor 5 on, most others took a single point. Only what goes through armour
   still hurt.
   - **Change:** blows that armour can stop now grow by one every two floors instead of four.
   - **Result:** a brute takes about 5 all the way down, and a mimic deep down about 3 instead of 1.3.
3. **The best way to score was not to go on.** A caller brings imps without end, and each was worth
   50 points. An expert who let the caller live scored 26,400 instead of 24,500, and more than 40%
   of it came from imps.
   - **Change:** imps are worth nothing. The game says so when you first meet one.
   - **Result:** letting the caller live brings 18,600 instead of 19,300.
4. **Felling a boss was not worth it.** Whoever walked past both got out more often, 59 instead of
   44 of 100 for the expert, with about the same score.
   - **Change:** a boss is worth 1,000 points, as much as a floor. The panel at the end and the
     results say so.
   - **Result:** walking past them is still the safer way, and now costs points: an expert gets
     out in 86 instead of 72 of 100 runs, and scores 17,800 instead of 19,300. That is a choice
     we like.
5. **Some of the advice was wrong.** The tips for mages, imps and the Lantern Eater, and the
   description of the Powder Keg, now say what helps.

### What got harder

Beginners get out in 8 of 100 runs instead of 12, because blows no longer fade. They still reach
floor 7 in the middle, instead of 8, and nearly nine of ten see the first boss. If it feels too hard, the
line with `bonus` in `world.py` is the place to change it.

### As it should be

- **The oil lasts, but only just.** Seeing all of an empty floor takes 250 to 295 turns, and its
  flasks burn for 256 to 371. Fights and rests take from what is left, and the dark ends 12 to 17
  of 100 runs.
- **Hurrying down does not pay.** An expert who takes the stairs as soon as they are found gets
  out in 47 instead of 72 of 100 runs.
- **Resting costs light.** An expert who always rests until well gets out in 58, and one who never
  rests in 67.
- **Unknown potions are worth trying.** An expert who never does gets out in 32 of 100 runs. A
  beginner who tries every one gets out in 30 instead of 8.
- **The Warden** is felled in 98, 87 and 64 of 100 runs, by expert, average player and beginner.
- **Trophies.** The first comes after about 300 turns, whoever plays. Out of the dark is the hard one.
- **The daily challenge.** Days differ by 0.6 floors, and players on the same day by 1.3: how you
  play counts for more than the day.

### How far players get

The run in the middle, before and after:

| | Expert | Average | Beginner |
|---|---|---|---|
| Runs that get out alive | 44% → 72% | 34% → 46% | 12% → 8% |
| Runs that reach floor 10 | 78% → 95% | 60% → 70% | 28% → 24% |
| Deepest floor | 10 → 10 | 10 → 10 | 8 → 7 |
| Score | 24,000 → 19,300 | 19,000 → 17,800 | 13,100 → 10,700 |

- **Best scores you have stay,** also those that imps helped with and that are harder to reach now.
- **Not modelled:** getting tired, and learning from one run to the next.

### Found in review

An independent review of the code found these, all fixed:

- mages, callers and bosses that were already awake could still aim the moment you saw them;
- the turns were missing from the results after felling a boss. That is on purpose now: there is
  room for four lines, and the boss's points matter more;
- in the measurements, the players knew who stood on tiles they could not see, and missed what
  happened while they had to wait. Both versions were measured again.

Our own tests found one more: in a light of less than three tiles, mages stepped back and forth at
its edge and never aimed.

### Frame cost

What does not change from one frame to the next is now worked out once (`still` and `draw_groups`
in the renderer). The pictures are the same. Milliseconds of a frame on the development
machine's processor, before and after:

| Realm | In the middle | 95 of 100 frames are below |
|---|---|---|
| The Sunken Halls | 12.5 → 10.1 | 18 → 13.3 |
| The Hollow | 9.4 → 7.4 | |
| The Ember Deep | 8.7 → 6.8 | |
| The Undercroft | 7.6 → 6.3 | |

A turn takes 1.1 ms at the most, and there are as many draws as before, 132 at most. The
development machine has no GPU, so 60 fps still has to be confirmed on real hardware.

New tests are in `tests/test_ember_depths_playtest.py`.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Playable, with every device | Done; covered by tests, and played through by the made-up players. A real gamepad and a real touch screen have not been tried |
| Matches the target | Done |
| Same game | Done, with measured changes in both windows: the list above |
| Keeps its secrets | Done; covered by tests |
| Clear at a glance | Done; measured in the [Rebuild phase](#phase-2-rebuild) |
| No stalls | Done here. To be confirmed on a real GPU |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D51 to D55 |
