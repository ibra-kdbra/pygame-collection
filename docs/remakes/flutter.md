# Flutter remake

**Phase 5, Playtest, is ready for review**, the last one. [Phase 2](#phase-2-rebuild), [phase 3](#phase-3-feel),
[phase 4](#phase-4-interface) and [phase 5](#phase-5-playtest) say what was built. See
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

This was the plan; [phase 3](#phase-3-feel) says what was made of it.

No instruments, in keeping with Hex Pulse: only the place and what happens in it. Water against stone, reeds, night
insects, the wind under the beam before a gust, and wings of silk. A lamp hums a little as you pass it. No sound was
made for this phase; samples to choose from come with Feel.

## What is new in the engine

- `Material.sunlit`: how much a surface throws back of the sun itself. Water that already mirrors the sun or the moon needs
  almost none, or the reflection burns out.

## Assets

Everything is made in code: columns, arcade, moth, sky, moon, trees and water. The stone, ivy, reeds and lilies come from the
shapes that [Tumble Block](tumble-block.md) already had. No asset needs a licence.

## Phase 2: Rebuild

![A run in the engine window: the four hours, a gust, and the fall](media/flutter-rebuild.jpg)

`arcadium --game flutter` opens the new game. The classic window (`arcadium --classic`) keeps the old picture. Both run the same
`game.py`.

### What was built

| Part | How it works |
|---|---|
| The day | Dawn, midday, dusk and night turn into each other while you fly. The sun crosses the sky, sets, and the moon rises. Night in the picture is night in the rules: sparks count double |
| The start | The day and the gates wait until your first press, and you see the way ahead |
| Wind | The reeds stir during the second of warning. The gust bends them, roughens the water and draws streaks: drops going up, petals coming down. The word and an arrow on the beam say the same |
| Hitting stone | Chips and scales fly, and the moth tumbles past the front of the column, never through it |
| Falling into the water | A splash, ripples, and its light goes out. The results follow |
| Input | Space, Up, Enter, a click, the gamepad's A or a finger. With two thumbs each one counts, also while the other is down |

### Gates further ahead, and just as hard

The old field was 460 pixels wide and laid a gate just past its edge. The engine window lays them up to 21 metres ahead. A gate used
to be as tight as the number of gates behind you when it was laid, so laying them early would have made them wider. Now every gate
works out how many will be behind you when it comes into the old field. A test compares 70 gates in both windows, in both modes.

Two more things changed in the rules module, for both windows:

- **Gates and gusts have dice of their own.** Before, each wing beat drew from the same dice, so two people with the same daily
  challenge got different gates.
- **Scenery and columns move as one** in the engine window, and stop together.

### Night

The Direction left one question open: whether far columns should fade into the dark, as they do in the classic window. They
don't. The stone stays dark but visible, because with four or five gates in view the fade hid more than it added. Playtest can
bring it back if nights turn out too easy.

### Performance

Measured on 29 December in the real window, flown with key presses, on an RTX 2060 laptop with some other work running:

| Window | Usual frame | Slowest 1 in 100 | Slowest while flying |
|---|---|---|---|
| 1920x1080 | 16.7 ms | 25 ms | 76 ms |
| 3840x2160 | 16.7 ms | 26 ms | 65 ms |

That is 60 frames per second in both. The graphics card itself needs about 5 ms at 1080p and 8 ms at 4K. On the highest graphics
setting, every 3D game here draws its picture 1440 lines high and scales it up; words are drawn at full size.

The first version stood still three times for about 0.3 s just after the start, while the other hours' skies were sent to the
graphics card. They are now worked out on a background thread and sent in strips. Opening the game takes 1 to 4 seconds the first
time, depending on how busy the machine is.

### Tests

`tests/test_flutter_3d.py`: the same gates in both windows, daily runs that do not depend on timing or wing beats, a day without
jumps, night when the rules say so, every kind of input, a whole run with a restart, the fall past the column, gusts that can be
seen, and a picture at every hour on an upright, a square and a very wide screen.

## Phase 3: Feel

Three samples of one flight were made: silk and water, lamps, and a hall of stone. The choice was the first two together. There
are no instruments and there is no song: the old one is gone, and only the place is heard (`sound.py`).

| Moment | Heard | Seen and felt |
|---|---|---|
| Wing beat | Silk, eight takes | Scales come off the wings |
| Gate | Air giving way, water at the foot of the column, a flame leaning over | Its lamps leap up behind you, a ripple |
| Gate that moves | The same, brighter, with a touch of bronze | The same, in blue |
| Close call | Air cut close, silk on marble, bronze | A cloud of scales, a short shiver, a buzz in the pad |
| Spark | A drop of water, higher with each one in a row; twice at night, when it is worth double | A light tick in the pad |
| Gust | Reeds a second ahead; then wind that climbs when it lifts and falls when it presses | The camera is carried along, the pad trembles |
| Crash | A thud on stone with bronze in it, wings beating, then water and a flame going out | A strong shake of the pad |

Every hour has its own air over the same water: birds, leaves, wind, crickets. One gives way to the other as the light does.

- One gate is one sound, however it was passed.
- A wing beat is what the player does, so it is never dropped when other things sound. At first the mixer dropped a third of them.
- With reduced motion the camera stays still.

## Phase 4: Interface

![Ten moments: the first start, a gamepad, touch, the daily challenge, the furthest gate ahead, a new best by night, a short flight, one close to the best, a new best, the results](media/flutter-interface.jpg)

**Before the first press** the top says the mode, your best and your furthest gate. The foot says how to start on the device in
your hands. The daily challenge says that its gates are the same for everybody.

**While flying**

- "Your furthest" hangs at the foot of the last gate you ever passed in that mode, so it can be seen coming.
- Touch gets a pause button. Pressing it does not beat the wings.
- After a pause time stands still for a third of a second and is up to speed after 1.2.

**After the end** the moth lies on the water, and a panel tells the flight:

- the score, a title, and what brought it down: the water, too high, too low, a gate that moved, or the wind;
- **the flight itself**: its line through the gates, over the skies it passed. Gold dots are close calls, a gold line is the
  furthest gate before;
- gates, sparks, the longest row of them, close calls.

What beats the wings flies again, half a second after the panel is there, so a late wing beat skips nothing. Enter (Start on
a gamepad) opens the results, which come by themselves after nine seconds. Mouse and touch get two buttons.

**In the launcher** the moth flies through a blue night between the lamps. It is made of the game's own shapes: run
`python tools/flutter_shapes.py OUT` first, then `tools/launcher_art.py`.

**Speed:** the flight is hundreds of lines. Drawn again every frame, the panel took 16 ms of processor time after 119 gates;
recorded once and uncovered, it takes 1.6.

**The game's own rules** did not change. The save now remembers the furthest gate of each mode (`far`), not in the daily.

`python tools/flutter_shots.py` takes these pictures, with a simple pilot at the wings.

## Phase 5: Playtest

![How many gates a flight in Normal gets through, one dot a flight, before and after. A beginner's first flight: 2 before, 7 after. An average player: 13 before, 21 after](media/flutter-playtest.jpg)

`tools/flutter_playtest.py` flies the game's own rules ([report](flutter-playtest.md)). Four made-up players see the next gate a
moment after the last one, judge its height a little wrong, beat the wings too soon or too late and forget a beat now and then.
How well they do that is an assumption; nobody real has been measured yet.

### What it found, and what changed

Everything here changed in both windows, both modes and the daily challenge, except where it says so.

1. **Deep drops were luck.** The best player fell at about 1 gate in 1,000, but at 7 to 10 in 100 where the next gate was much
   lower than the last. Whoever had just beaten the wings on the way out could not fall fast enough.
   - **Change:** no drop is deeper than the moth can fall in the time there is, even after a beat on the way out (`_deepest`).
     How strict that is (`EASE`) was chosen from four values: this one is as fair as the strictest and keeps more real drops.
   - **Result:** much lower gates ended 79% of the best player's flights in Normal, now 7%.
2. **The first flight was over at once.** A beginner's got through 2 gates.
   - **Change:** the first gates are wider, for 12 gates in Normal and 8 in Hard (`welcome`).
   - **Result:** 7 gates in Normal. In Hard still 3: that is what it is for.
3. **Most would never have seen the night.** It begins after a minute, and an average flight took about 20 seconds.
   - **Change:** the day goes on where the last flight ended. The daily challenge always begins at dawn.
   - **Result:** an average player sees the night on the second flight. Its double sparks can help a flight that begins there.
4. **The daily was not quite the same for everybody.** Moving gates swung by a clock that also ran at the start and in pauses.
   - **Change:** they go by the time flown.
5. **With fairer drops the best would have flown on for ever.**
   - **Change:** gaps go on closing slowly for longer (`gap_min`).
   - **Result:** the flight in the middle of the best player's ends after 120 gates, two and a half minutes.

### As it should be

- **The wide view does not make it easier:** 21 gates seeing as far as the engine's window, 23 as far as the old field.
- **Nights are fair.** In real pictures the dark stone stands out less than by day, but the lamps at the gap stand out more than
  at any other hour. The stone stays visible in the engine's window.
- **Every gate can be passed:** 2,848 gates worked out exactly, for somebody who beats the wings at most seven times a second.
- **A slow computer costs nothing:** at 30 pictures a second the numbers are the same.
- **It gets harder evenly:** of a hundred average players fewer than 1 falls at each of the first five gates, 7 around the
  twentieth, 14 around the fortieth.
- **Speed:** at 1920x1080 a frame costs 5 to 7 ms on an RTX 2060.

### Still open

- Whether it is fun, whether the wings tire the ear, and how the four players compare with real ones: only people can tell.
- A real gamepad, a real touch screen, other graphics cards.
