# Hex Pulse remake

**First version, not approved.** The player who reviewed it found the experience too thin and the sound bad, and the
gameplay has only been tested by bots. It goes back to Direction. See
[ENGINE.md](../ENGINE.md) for how every remake runs.

![Before the first key, six levels and an end](media/hex-pulse-rebuild.jpg)

`python tools/hex_pulse_shots.py` makes these pictures again. Play it with `arcadium --game hex_pulse`.

## Direction

A shaft of black lacquer seen from straight above. Rings of light fall into it towards a glowing core, and a small white
craft circles the core and must be in the gap when each ring arrives.

| Pillar | What it means in the game |
|---|---|
| The gap is the picture | Everything is black but the walls. The next wall is the brightest, and the sides of its gap are lines of white light. |
| One light | Each level has one colour, and it lights the walls, the core and the floor. A new level spreads out from the core, over the old one. |
| On the beat | The core, the floor and the camera breathe with the song that is really playing. |
| Every end teaches | The camera goes to the crash, the gap that was open lights up, and a line says which way it was. |

## What carries over unchanged

The patterns, speeds, turning, hit sizes, levels, modes, trophies and saved scores. The classic window keeps its own look.

Two things under the rules changed:

- The walls and the turning each draw on chance of their own, so a daily challenge gives everyone the same patterns.
- The beat ran at 124 a minute while the song runs at 140. It now follows the song.

## Rebuild

- `art3d.py`: the shaft, a floor pattern for each level, the materials and the lights they mirror.
- `view3d.py`: the camera and the walls. Walls stand exactly where the game tests them (`wall_pieces`).
- The camera sees at least as far out as the classic window in every window shape, so no wall is seen later.

## Feel

- Sounds made from recordings, in the key of the song: a low note as a wall goes down the shaft, a brush of metal for a
  close call, a rise for a new level and one heavy sound for the end. More of the band plays as the levels go up.
- The controller shakes for a close call, a new level and the end.
- Sparks fly from the wall's edge on a close call. Reduced motion holds the camera still and stops the beat's swell.

## Interface

- Time and level on the left, the best time to beat and close calls on the right. The core's rim fills over a level's ten seconds.
- The first prompt names the keys, buttons or sides of the screen for what is in the player's hands.
- After an end, R goes straight into the next try. The results repeat the line about the way out.

## Playtest

Bots of three skills and an exact check of every wall: [hex-pulse-playtest.md](hex-pulse-playtest.md), made by
`python tools/hex_pulse_playtest.py`. No wall in 27 minutes of flying was impossible. Half of the novice's runs in Hard and Hyper end
within five seconds; the rules were left as they are.

On an RTX 2060 in Hyper, half of the frames take under 5.4 ms at 1920x1080 and 7.3 ms at 3840x2160, and none of 400 took
more than 16.7 ms.

Tests: `tests/test_hex_pulse_3d.py`.
