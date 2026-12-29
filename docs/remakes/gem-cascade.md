# Gem Cascade remake

**Phase 2, Rebuild, is ready for review**: the game itself now runs on the wall. [Phase 2](#phase-2-rebuild) says what was built;
what comes before it is phase 1, Direction, as it was approved. See [ENGINE.md](../ENGINE.md) for how every remake runs.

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

- `engine/gems.py`: cut stones. `cut` turns a list of flat faces into a body, and `Gems` follows light through it: Fresnel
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

- Sound is still the old one. Feel brings samples to choose from.
- Late frames, see above. Playtest measures them again on a quiet machine.
- In a square window, "Next at" lies partly over the marble ledge.
- Nobody but its maker has played it yet.
