# Gem Cascade remake

**Phase 5, Playtest, is ready for review**, the last one. [Phase 5](#phase-5-playtest) says what it found and changed,
[phase 4](#phase-4-interface) what the interface says, [phase 3](#phase-3-feel) how it sounds, [phase 2](#phase-2-rebuild)
how it came to run on the wall, and what comes before them is phase 1, Direction, as it was approved. See [ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: two powers going off on the fountain wall, rendered by the engine](media/gem-cascade-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own rules, and
`python tools/demos/gem_cascade_target.py` lets you play it:

- The wall plays itself at first. Drag a gem, or click one and then its neighbour, and it is yours. **H** gives it back.
- **1** to **3** change the hour, **S** puts a stone with each power on the wall, **R** starts again and **F1** hides the HUD.
- `--look afternoon`, `morning`, `night`, `powers` or `stones` opens on another scene. Afternoon plays Timed, morning Moves and
  night Zen; the number keys change only the light.

![Mood board](media/gem-cascade-moodboard.jpg)

## The pitch

In the courtyards of old Damascus a *salsabil* is a carved wall that leans back a little, so that water runs down it in a thin
sheet. This one is black basalt framed in marble, and the water brings cut stones with it. Take three away, and the water
carries the next ones down.

The game is called Gem Cascade, and until now nothing in it said why. Today it is a grid of drawings on black, between two
panels. It plays well, and its rules stay.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Water carries them | New stones come out of the gold lip at the top and slide down. A row or a column that goes off is water let go all at once. |
| Light goes through | The stones are cut, and the light is followed through them from facet to facet. They glitter because they are gems, not because sparkles are drawn on them. |
| Black stone, white marble | The wall is dark, wet and calm, so that the six colours are the brightest things in the picture. |
| Same rules, same scores | The board, the points, the levels and the trophies are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** eight by eight, six kinds, what makes a power and what it does, cascades, levels, and the hint.
- **Modes:** Timed, Moves and Zen.
- **Progress:** saves, high scores and the five trophies.
- **Controls:** drag, click and click, keyboard and gamepad. The target scene has the mouse only; the rest comes with Rebuild.

## Six stones

| Stone | Cut | Seen from the front |
|---|---|---|
| Ruby | Brilliant | Round |
| Topaz | Lozenge | A diamond on its point |
| Citrine | Trilliant | A triangle |
| Emerald | Step cut | An upright block with its corners off |
| Amethyst | Hexagon | Wide, with a point at each side |
| Sunstone | Pear | A drop |

Today's orange stone is a star. Light can only be followed through a body without hollows, so it became a drop. A test compares
the six outlines with each other, so that they can be told apart without their colours.

**Powers** wear gold: a bar with arrowheads along the row or the column it will clear, a ring with eight points round one that
bursts, and a turning diamond for the prism.

## Three hours

| Hour | Mode | What you notice |
|---|---|---|
| Morning | Moves | Clear light, the marble at its whitest |
| Afternoon | Timed | A low sun that comes in from the side and warms the stone |
| Night | Zen | Two lamps, dark water, and stones that keep a little light of their own |

## Clear at a glance

- **Two glass columns** stand beside the wall. On the left, water rises towards the next level. On the right, amber runs out with
  your time or your swaps. Zen has nothing to run out of, and its column is empty.
- **The numbers** are in the corners, outside the board.
- **The whole wall** and both columns are in the picture in every window, from 32:9 to an upright 9:16.

## Sound

No sound was made for this phase. The plan is no instruments, as in Hex Pulse and Flutter: running water, stone set against
stone, a clear knock of glass that rises with a cascade. Samples to choose from come with Feel.

## What is new in the engine

- `engine/cutstone.py`: cut stones. `cut` turns a list of flat faces into a body, and `Gems` follows light through it: Fresnel
  reflection, light thrown back inside, colour by how far it travelled, and colours that part on the way out.
- `Renderer3D.draw_solid(thing)`: something solid that draws itself, and again in the mirror.

## What it costs

Measured on 30 December on an RTX 2060 laptop with other work running, a phone emulator on the same graphics card among it. The
graphics card's time for one picture 1440 lines high, which is what a 4K window gets on the highest setting:

| Part | Time |
|---|---|
| Everything but the stones | 9 ms |
| 64 stones, 3 rays for each pixel | 5 ms |

60 frames per second leave 16.7 ms. This is close to the limit, so Rebuild has to bring the scene down, and lower graphics
settings will follow fewer rays. The target scene ignores those settings and is slower in a 4K window (about 35 ms) than the game
will be.

## Not solved yet

- The water on the wall is thin threads. It reads as water when it moves, and less so in a still picture.
- Setting up takes about 7 seconds. Rebuild has to do that in the background. (Done, see [phase 2](#phase-2-rebuild).)

## Assets

Everything is made in code: stones, wall, water, lamps and trees. The stone, marble and leaves use shapes and surfaces that
[Tumble Block](tumble-block.md) and [Paddle Duel](paddle-duel.md) already had. No asset needs a licence.

## Phase 2: Rebuild

![Moments of the rebuilt game](media/gem-cascade-rebuild.jpg)

The real game now runs on the wall in the engine window, in all three modes. The rules, scores, trophies, saves and controls are
the same: a test plays the same dice and the same swaps in both windows and compares every stone and every point. The classic
window stays as it was.

### What was built

- `view3d.py` turns the state of the rules into a picture. Swapped stones pass in front of each other, stones that merge are drawn
  into the one they make, a refused swap shakes, a picked-up stone lifts, and a new stone comes out of the spout.
- The powers: a row or a column lets its water go at once, a bomb sends out a ring, and a prism sends light to every stone it takes.
- The glass columns are live. The left one is the way to the next level; the right one is the time or the swaps left, and it
  pulses when they run out. In Zen it is empty.
- `hud3d.py`: numbers in the corners, buttons for a hint, for finishing a Zen run and, with touch, for a pause. The words that
  invite you to start name the device in your hand. Windows narrower than 3:2 get their buttons under the wall.
- Mouse, touch, keys and gamepad all work. The pointer is followed back through the camera onto the leaning wall.
- At night the ruby is pinker and the sunstone more yellow. Under the warm lamps they were nearly one colour (a difference of 8.6
  in CIE Lab; now 26).
- With reduced motion the camera and the stones keep still, and a hint is shown by rings and light only.

### Speed

Measured on 30 December on an RTX 2060 laptop, in real windows, played with mouse drags for about 11 seconds. Flutter was run in
between on the same evening for comparison, because the machine was not idle:

| Window | Game | Middle frame | 95 of 100 within | 99 of 100 within | Longest |
|---|---|---|---|---|---|
| 1920x1080 | Gem Cascade | 16.4 ms | 21.8 ms | 27.2 ms | 39 ms |
| 1920x1080 | Flutter | 16.5 ms | 22.1 ms | 25.3 ms | 30 ms |
| 3840x2160 | Gem Cascade | 16.6 ms | 23.6 ms | 27.7 ms | 49 ms |
| 3840x2160 | Flutter | 16.7 ms | 22.6 ms | 26.8 ms | 30 ms |

That is 60 frames per second in both, with single late frames that are somewhat longer than Flutter's. The first version ran at 48
in a 4K window. What brought it down:

- 2 rays for each pixel and 4 bounces instead of 3 and 5, and a smaller mirror. The picture changes by 0.6 of 255 on average.
- All stones are placed at once instead of one by one: the processor's part of a frame went from 8.9 to 5.4 ms.

The wall is made in the background, behind a loading screen, the first time the game is opened: 3 to 4 seconds. The game waits
for it. Every later run begins at once, except that an hour not seen yet has its sky painted first.

### Not solved yet

- Sound is still the old one. Feel brings samples to choose from. (Done, see [phase 3](#phase-3-feel).)
- Late frames, see above. Playtest measures them again on a quiet machine.
- In a square window, "Next at" lies partly over the marble ledge.
- Nobody but its maker has played it yet.

## Phase 3: Feel

Three sets of samples were made for the same half minute of play: a stream, glass, and a courtyard. The choice was **the stream's
water with the courtyard's stones**. There are no instruments and no song.

### What you hear

- **Water** runs all the time. It grows with every step of a cascade and after a new level, and falls back when a run ends.
- **The air of the hour** lies under it: leaves in the afternoon, birds in the morning, crickets at night.
- **Stones** are heavy and stand in a stone courtyard. A swap is one stone drawn past another, a refused swap two dull knocks. A
  match is a stone set down with a low thump, and every step of a cascade is higher. Landings are heavier the further they fell.
- **Powers:** water let go at once for a row or a column, a low burst with crumbs of stone for a bomb, a run of quick drops for a
  prism, and a touch of metal when a stone gets its gold.
- Sounds come from the side of the wall where they happen. Moving the cursor and asking for a hint are silent.

`tools/audio/more_effects.py` makes all of it from recordings that were already in the credits. `sound.py` says when it is heard.

### What you see and feel

- A dragged stone follows the finger, and its neighbour makes room. Let go too early and it slides back.
- A stone that lands knocks against its seat and throws up a little water, more after a long fall.
- The ring of a bomb shoves the stones it passes.
- A gamepad shakes for matches, refusals, powers, new levels and the end. The bomb is the strongest, and nothing lighter cuts it short.
- With reduced motion the knock and the shove are left out.

### Measured

The real game was played for 32 seconds with mouse drags and its sound mixed as the game asks for it. How far each sound stands
out from what was heard just before it: matches 15 dB, swaps 10, powers 16 to 23, landings 2. At first landings were 1 dB below
it and could not be heard, and a trophy won at the end hid the sound of the end; both are put right.

Frames in real windows on the same laptop: 16.7 ms in the middle and 33 at the longest at 1920x1080, 17.6 and 31 at 3840x2160.

### Also put right

After "play again", Hex Pulse and Flutter went back to the shared sounds that are played on instruments, because the finished run
took the new run's sounds away as it left. `GameScene.instead` now sets them when a run comes up.

### Not solved yet

- The sound was judged by measurements and by the choice of samples, not by ear in the finished game.
- The shaking was tested in code, not with a gamepad in the hand.
- Late frames and the square window, as in phase 2.

## Phase 4: Interface

![Six moments: before the first swap, touch, a gold stone explained, the last seconds, the end of a run and a new best](media/gem-cascade-interface.jpg)

**Before the first swap** the corner says the mode and its one rule, and the foot says how to swap on the device in your hands. The
daily challenge says that its stones are the same for everybody.

**While playing**

- A gold stone is explained when it is made: what it will clear and how to set it off, with a ring round it. Each sort is
  explained twice, then never again. The lesson goes as soon as a power is set off.
- In a square or upright window the wall stands a little lower, so that no number lies on the marble.
- "Swaps" and "cascade" are the only words for those two things.

**After the last swap** a panel over the wall tells the run:

- the score, a title, how far it was from your best, and one thing to try next, chosen from what happened: no gold stones made,
  many left unused, or only short cascades;
- **every swap as a bar**, as high as its points and in the colours of the stones it took. The best one carries its points, and
  a new level is written under the swap that reached it;
- how many stones of each kind were cleared.

Space (A on a gamepad) plays again, Enter (Start) opens the results, which come by themselves after 14 seconds. Mouse and touch get
two buttons. Nothing is taken for the first 0.9 seconds, because you may still be swapping when the time runs out.

**In the launcher** the wall stands at dusk beside its lamp, with the prism lifted out of its seat. It is made of the game's own
shapes: run `python tools/gem_cascade_shapes.py OUT` first, then `tools/launcher_art.py`.

**Speed:** the interface takes 1.4 ms of processor time while playing, 2 with a lesson, and under 4 at the end of a run of 400 swaps.

**The game's own rules** did not change. The save now remembers which gold stones were explained (`taught`).

`python tools/gem_cascade_shots.py` takes these pictures.

## Phase 5: Playtest

![What a run is worth, one dot a run. Timed: a beginner's is worth about 1,600 points and the best player's 6,600. Moves: about 3,300 and 8,700](media/gem-cascade-playtest.jpg)

`tools/gem_cascade_playtest.py` plays the game's own rules ([report](gem-cascade-playtest.md)). Four made-up players look over the
wall, notice one possible swap after another, and take the best they have seen by what they know of the game. How fast they are and
what they know is an assumption; nobody real has been measured yet.

### What it found, and what changed

1. **The daily challenge was not the same for everybody.** The hint, the sparks of a prism and the celebration of a new level threw
   the same dice as the stones. One hint, and every stone after it was another one.
   - **Change:** the stones have dice of their own, and every column has its own store. Whoever swaps differently still gets the same
     stones in the same order in each column.
2. **The wall did not listen while stones moved**, which is a third of the time for an average player in Timed and half of it for the
   best. A press that came a moment early was lost, on the pause button too.
   - **Change:** a swap can be begun on any stone that lies still. It happens as soon as the others have landed, and never if
     another stone lies there by then. The cursor moves and the buttons answer at any time.
3. **"+6 sec" was a promise not kept** when the new level came with the last stones, after the time had run out: the run ended.
   - **Change:** those seconds are played.

Points, levels and trophies did not change, so scores can still be compared with older ones.

### Tried and left out

- **Gold stones that are left at the end go off by themselves.** It gives everybody 5 to 15% more points and changes nothing about
  who is better.
- **More points for gold stones.** Two to three times as much changes who wins by 1 run in 100.

### As it should be

- **Playing well pays.** The better of two neighbouring players has more points in 79 to 84 runs of 100 in Timed, and in 64 to 85 in
  Moves, where luck counts for more.
- **Cascades are the heart of it:** more than half of all points come from what falls into place after the swap.
- **Nobody is stuck.** There are 10 swaps to choose from on average, and 1 to 6 runs in 100 need a shuffle. A beginner is shown a hint
  about 4 times in Timed and 8 times in Moves.
- **Trophies:** a six-step cascade comes in 4 to 31 runs of 100. 10,000 points in Timed is for the best: 11 of their 100 runs.
- **Speed:** 60 frames per second in a real window at 1920x1080, though other programs kept the laptop busy. 1 frame in 100 takes longer
  than 26 ms and the slowest took 32. No single part of the game is behind those: the whole frame is slower then.

### Still open

- Whether it is fun, whether the water tires the ear, and how the four players compare with real ones: only people can tell.
- A real gamepad, a real touch screen, other graphics cards.
