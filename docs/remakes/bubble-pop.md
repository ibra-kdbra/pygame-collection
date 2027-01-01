# Bubble Pop remake

**Phase 1, Direction, is ready for review.** The game itself still looks as before. See [ENGINE.md](../ENGINE.md) for how every remake
runs.

![Target frame: a rose is about to go up, rendered by the engine](media/bubble-pop-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own rules, and
`python tools/demos/bubble_pop_target.py` lets you play it:

- It plays by itself at first. Point and click, and the pipe is yours. **H** gives it back.
- The arrows and **Space** work too, and **X** swaps the bubble for the next one. **1** to **3** change the hour, **R** starts again and
  **F1** hides the HUD.
- `--look evening`, `night`, `burst`, `close` or `hall` opens on another scene.

![Mood board](media/bubble-pop-moodboard.jpg)

## The pitch

The hot room of an old Damascene bathhouse, in the hour before anybody comes. Its dome is set with round eyes of coloured glass, and the
sun comes through them into the steam. Between two dark columns hang soap bubbles, and every one has something of the bath in it: a rose,
a cornflower, a slice of lemon, laurel, lavender, orange blossom. A brass pipe blows the next one.

Today's Bubble Pop is coloured balls in a dark box. It plays well, and its rules stay. They are the rules of soap as well: bubbles cling
together under a ceiling, whole groups of them go at once, and what has lost its hold sinks.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Soap, not glass | The film is as thin as real soap. It mirrors the windows upright and upside down, its colours run down it, and it tears from the top when it bursts. |
| Every colour carries something | Six flowers and fruits with six outlines. Nobody has to go by colour alone, and there are no signs printed on anything. A test compares the outlines. |
| Light you can see | The sun is in the air before it is on the stone, in the colours of the glass it came through. |
| Calm behind the bubbles | The hall is out of focus. None of its round windows is ever seen between the bubbles, because it would look like one. A test checks it in every shape of window. |

## What carries over unchanged

- **Rules:** three or more of a kind, what hangs loose falls, shots off the walls, chains, and the ceiling that comes down.
- **Modes:** Puzzle with its 15 boards and Arcade, and the daily challenge.
- **Special ones:** the bomb is a live coal in its bubble, the wild one is clear soap with nothing in it, and the stone is pumice.
- **Progress:** saves and the five trophies.
- **Controls:** mouse, touch, keys and gamepad. The target scene has mouse and keys; the rest comes with Rebuild.

**What changes on purpose:** today's six signs (a ring, a diamond, a triangle and so on) become what the bubble carries.

## Three hours of one room

| Hour | Where | What you notice |
|---|---|---|
| Morning | Arcade | Clear sun through the coloured glass, the strongest beams |
| Evening | Puzzle | Low, red light, and the lamps are lit |
| Night | Arcade, from level 5 | Two lamps, and the moon in the steam |

That night falls while you play is a proposal; Rebuild can try it.

## Clear at a glance

- **The six** are told apart in all three hours: a test measures their colours, high up and low down in the field.
- **Where it will go:** a row of tiny bubbles, and a clear one where it would come to hang.
- **How low they may hang:** a thin brass rod between the columns.
- **What comes next:** it waits in its dish beside the pipe.
- **The whole field** is in the picture in every window, from 32:9 to an upright 9:16.

## Sound

No sound was made for this phase. The plan: no instruments, as in the last games. Single sounds with silence between them: a breath
through the pipe, the small wet tick of a bubble that goes, a drop that falls into the pool and its echo under the dome, the marble that
comes down. **No running water and no steady hiss of steam**, because a noise that never stops is heard as a stream. Samples to choose
from come with Feel.

## What is new in the engine

- **Soap film** (`engine/bubbles.py`, `Bubbles`): each pixel follows its ray into a ball and out again, and the film throws back the
  scene's surroundings in the colours its thickness gives. Bubbles can have a body of their own colour, burst, stretch, and leave their
  depth behind, so that the soft background leaves them sharp. All of them are drawn in one go.

## Speed

Measured on 2 January on an RTX 2060 laptop with other programs running:

| Window | Graphics card | Processor |
|---|---|---|
| 1920x1080 | 7 ms | 6 to 8 ms |
| 3840x2160 | 20 to 21 ms | 6 to 8 ms |

60 frames per second leave 16.7 ms. At 4K the light in the steam and the mirror in the wet floor are too dear as they are: Rebuild has to
make them cheaper.

## Not done yet

- The game itself still draws the old picture.
- The words on the screen are only there to show where they could stand. In a square window they lie over the bubbles.
- The flowers are hard to make out at night when the window is small.

## Assets

Everything is made in code. Marble, tiles and plaster come from [Blockfall](blockfall.md). No asset needs a licence.
