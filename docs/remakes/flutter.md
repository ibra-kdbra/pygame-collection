# Flutter remake

**Phase 1, Direction, is ready for review.** The game itself still looks as it did: Rebuild comes next. See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Target frame: a night with gates that move, rendered by the engine](media/flutter-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own rules, and
`python tools/demos/flutter_target.py` lets you play it:

- The moth flies itself at first. **H** hands it to you, and takes it back.
- **Space**, **Up** or a click beats the wings.
- **1** to **4** change the hour, **N** opens gates that move, **R** starts again and **F1** hides the HUD.
- `--look dawn`, `day`, `dusk`, `night` or `moth` opens on another scene.

![Mood board](media/flutter-moodboard.jpg)

## The pitch

A colonnade stands in still water, and every column has lost its middle. Lamps burn in the broken ends. A silk moth
with a lantern for a body flies through, and its light slides over the marble as it passes. It is a quiet place, and you are
the only thing in it that hurries.

Today's Flutter is a strip 460 pixels wide in the middle of the screen, with blue pipes. It plays well, and its rules stay.

## Pillars

| Pillar | What it means in the game |
|---|---|
| You carry the light | The moth is the warmest thing in the picture, and the stone near it is lit by it. You never lose sight of yourself. |
| Stone, bronze, silk | Everything is a material you could touch. Nothing is a flat colour with an outline round it. |
| One day, four hours | The day and night the game always had become four places in one: dawn, midday, dusk and night. |
| Same rules, same scores | Gaps, speeds, wings, wind, points and trophies are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** the size of the gaps and how they tighten, the speed, gates that bob, gusts with their warning, sparks (double at
  night) and close calls.
- **Modes:** Normal, Hard and the daily challenge.
- **Sizes:** a column is as wide as what you hit, and the water is where the ground was. Tests compare them.
- **Progress:** saves, high scores and the five trophies.
- **Controls:** one button, on keyboard, mouse, gamepad and touch.

Nothing in `game.py` changed for this phase.

## Scale and camera

- 100 of the game's pixels are one metre. The moth is as large as a dove, so that you can see it.
- The camera is level and its lens is slid upwards, so columns stand upright from edge to edge.
- The whole height of the field is always in the picture, from 32:9 to an upright 9:16.
- **You see further ahead than today.** On a 16:9 screen four or five gates are in view, where today it is one or two. An upright
  phone shows what today's window does. That makes the game easier to read on a wide screen; how much easier is
  measured in Playtest, not guessed here.

## The four hours

| Hour | Light | What you notice |
|---|---|---|
| Dawn | A low, pale sun behind mist | Rose and grey, the hills only just there |
| Midday | High sun from behind you | White marble, teal water, ivy in its real green |
| Dusk | The sun behind the arches | Plum and copper, long shadows towards you |
| Night | A moon and its road on the water | The lamps and your own light do the work |

At night today's stone fades with distance and only the lit lips stay. The target keeps the stone dark but visible, and the lamps
bright. Rebuild has to decide with the game in hand whether to keep more of the fade.

## Clear at a glance

- **A gate** is two lamps facing each other. The light is on the edge that you must not touch.
- **A gate that moves** glows blue and carries chevrons that point into the gap, so it can be told without seeing colour.
- **Sparks** are small and round. Nothing else in the picture is.
- **The score** lies on the beam overhead. Nothing covers the way ahead.

## Sound

No instruments, in keeping with Hex Pulse: only the place and what happens in it. Water against stone, reeds, night
insects, the wind under the beam before a gust, and wings of silk. A lamp hums a little as you pass it. No sound was
made for this phase; samples to choose from come with Feel.

## What is new in the engine

- `Material.sunlit`: how much a surface throws back of the sun itself. Water that already mirrors the sun or the moon needs
  almost none, or the reflection burns out.

## Assets

Everything is made in code: columns, arcade, moth, sky, moon, trees and water. The stone, ivy, reeds and lilies come from the
shapes that [Tumble Block](tumble-block.md) already had. No asset needs a licence.

## Performance

The target is 60 frames per second at 1080p, as for every remake. The night scene, flown by itself for four seconds on an RTX 2060
while the machine was busy with other work, took 16 ms a frame at 1080p and 23 ms at 3840x2160 (medians). So 1080p is about there and
4K is not yet: Rebuild has to bring it down, and measure again on a quiet machine.

## What the Rebuild phase must deliver

- **Playable** end to end in the engine window: Normal, Hard and the daily challenge, on every kind of input.
- **The day moves** from one hour to the next while you fly. In the target it stands still.
- **Wind you can see**, in the reeds, the ivy and the water. The target leaves gusts out.
- **Hitting stone and falling into the water** have a picture of their own. The target only starts again.
- **Gates are set up further ahead** than the old field needed, without changing how hard they are.
- **60 frames per second** at 1080p, and at 4K on the machine above.
