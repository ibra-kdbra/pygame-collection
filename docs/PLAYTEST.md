# Playtest audit

December 2026. Every game was played through its code, its screenshots and
scripted headless players, then scored and given a list of problems. The
weakest games were reworked and the bugs fixed; this page records both.

## Method

Each game was read end to end, captured with `tools/qa_shots.py`, and run
against simple bots driving the real game logic: idle, button-mashing,
random, greedy or look-ahead players, some with a human-like reaction delay.
Bots are crude, so their numbers show where a game is unfair, too easy or
stalls, not how a skilled person scores.

Each game gets 1-5 on six criteria (30 points in all):

| Criterion | Asks |
|---|---|
| Controls | Responsive, buffered where it matters, standard keys, every device works. |
| Difficulty | A curve that keeps asking more and never kills unfairly. |
| Feedback | Hits, misses and progress are felt and seen. |
| Clarity | The rules can be read from the screen; the HUD never overlaps. |
| First minute | A new player understands it and wants another go. |
| Depth | Real decisions, and a reason to come back. |

## Scores

Scores are from the audit, before any change. Games at 20 or below were
reworked; confirmed bugs in the others were fixed (see the notes below).

| Game | Total | Ctrl | Diff | Fdbk | Clar | First | Depth | Outcome |
|---|---:|---:|---:|---:|---:|---:|---:|---|
| Orbit Dash | 16 | 3 | 2 | 3 | 4 | 2 | 2 | Reworked |
| Spin Cycle | 17 | 3 | 3 | 3 | 3 | 3 | 2 | Reworked |
| Flip Lane | 18 | 4 | 2 | 4 | 3 | 3 | 2 | Reworked |
| Ring Drift | 18 | 3 | 3 | 3 | 3 | 3 | 3 | Reworked |
| Dots & Boxes | 19 | 3 | 2 | 4 | 4 | 3 | 3 | Reworked |
| Lantern Maze | 19 | 3 | 3 | 4 | 3 | 3 | 3 | Reworked |
| Dune Runner | 19 | 3 | 3 | 3 | 4 | 4 | 2 | Reworked |
| Paddle Duel | 20 | 4 | 2 | 4 | 4 | 4 | 2 | Reworked |
| Neon Highway | 20 | 3 | 2 | 4 | 4 | 4 | 3 | Reworked |
| Word Rescue | 20 | 4 | 2 | 4 | 4 | 4 | 2 | Reworked |
| Flutter | 20 | 4 | 3 | 4 | 3 | 4 | 2 | Reworked |
| Ember Depths | 20 | 4 | 3 | 3 | 3 | 3 | 4 | Reworked |
| Wall Weaver | 21 | 4 | 3 | 3 | 4 | 4 | 3 | |
| Key Rush | 21 | 4 | 3 | 4 | 4 | 4 | 2 | |
| Pair Up | 21 | 4 | 3 | 4 | 4 | 4 | 2 | |
| Gem Cascade | 21 | 4 | 2 | 4 | 4 | 4 | 3 | |
| Hand Duel | 21 | 4 | 3 | 4 | 4 | 4 | 2 | Bug fixed |
| Marble Garden | 21 | 4 | 2 | 4 | 4 | 4 | 3 | |
| Astro Drift | 21 | 4 | 3 | 4 | 4 | 3 | 3 | Clarified |
| Circuit Siege | 21 | 4 | 2 | 4 | 4 | 4 | 3 | Rebalanced |
| Pulse Runner | 22 | 4 | 4 | 4 | 4 | 3 | 3 | |
| Hex Pulse | 22 | 4 | 4 | 4 | 3 | 4 | 3 | |
| Tile Rush | 22 | 4 | 3 | 4 | 4 | 4 | 3 | Bug fixed |
| Rush Hour | 22 | 4 | 3 | 4 | 4 | 4 | 3 | |
| Tile Slide | 22 | 4 | 3 | 4 | 4 | 4 | 3 | Clarified |
| Twofold | 22 | 4 | 3 | 4 | 4 | 4 | 3 | |
| Minefield | 22 | 4 | 4 | 4 | 4 | 3 | 3 | Bug fixed |
| Bubble Pop | 22 | 4 | 2 | 4 | 4 | 4 | 4 | Bug fixed |
| Noughts & Crosses | 22 | 4 | 3 | 4 | 4 | 4 | 3 | |
| Serpent | 22 | 4 | 3 | 4 | 4 | 4 | 3 | |
| Patience | 22 | 4 | 3 | 4 | 4 | 4 | 3 | Clarified |
| Tumble Block | 22 | 4 | 3 | 4 | 4 | 4 | 3 | |
| Sky Ace | 22 | 4 | 3 | 4 | 4 | 4 | 3 | |
| Brickstorm | 23 | 4 | 3 | 4 | 4 | 4 | 4 | Bug fixed |
| Crate Courier | 23 | 5 | 3 | 4 | 4 | 4 | 3 | |
| Four Up | 23 | 4 | 4 | 4 | 4 | 4 | 3 | |
| Skyline Stack | 23 | 4 | 4 | 4 | 4 | 4 | 3 | |
| Hyperdrive | 23 | 4 | 4 | 4 | 4 | 4 | 3 | |
| Neon Arena | 23 | 4 | 4 | 4 | 3 | 4 | 4 | Bug fixed |
| Rebound | 23 | 4 | 4 | 4 | 3 | 4 | 4 | Bug fixed |
| Blockfall | 24 | 4 | 4 | 4 | 5 | 4 | 3 | Bug fixed |
| Grove Quest | 24 | 4 | 4 | 4 | 4 | 4 | 4 | Input buffered |
| Jungle Leap | 24 | 4 | 4 | 4 | 4 | 4 | 4 | |
| Spectre Hunter | 24 | 4 | 4 | 4 | 4 | 4 | 4 | |

Performance was not a problem. Restarting a game took 1-20 ms wherever it
was timed. In the eleven games where frame cost was measured (the board,
card and 3D games from Dots & Boxes to Marble Garden), update plus draw had
a median of 1.7-3.7 ms, and the worst case, Four Up's hard CPU thinking,
stayed under 10 ms at the 99th percentile.

## Fixes

| Game | Problem | Fix |
|---|---|---|
| Blockfall | Holding into a blocked spawn while pressing left or right crashed. The key that started a run also ran (Space hard dropped the first piece). | Stop after a hold that ends the run; the start key only starts. |
| Bubble Pop | Bombs only appeared while more than six bubbles were left, counting stones, so a board with only ceiling stones could never be cleared. | Stones no longer count, and a stones-only board always gets a bomb. |
| Brickstorm | A dead-centre paddle hit sent the ball straight up; a bot left the last brick standing for over two minutes on six stages. | Paddle bounces always drift sideways; after 12 s without a break they steer toward the nearest brick. Worst case in the same test: 14.6 s. |
| Tile Rush | From level 9 the stand-still timer (3.4 s) ran out before a pit grew back (4.2 s), so a boxed-in player died waiting. | Pits regrow at least 0.6 s before the timer runs out. |
| Rebound | The My Levels mode opened the campaign: the code compared against "My levels". | Fixed, and a test now checks every mode name compared in game code. |
| Ember Depths | The Daily mode label vanished: the game stored its flag in the attribute the launcher uses for the daily challenge. | Renamed to its own attribute. |
| Hand Duel | "CPU read you 100%" after the first round: with no history every gesture tied and the first one counted as a read. | Only rounds where the CPU had a clear favourite count, shown after three. |
| Neon Arena | Pressing Space to start also spent a smart bomb. | The starting key only starts the run. |
| Minefield | A slow mouse click on a cell turned into a flag (the touch long-press applied to the mouse). | Long-press flagging is touch-only. |
| Grove Quest | Attacks pressed during the 0.32 s swing cooldown were dropped. | Buffered for 0.15 s. |
| Circuit Siege | Rail Spike alone won five of six boards without losing a life, and Endless ran past wave 80. | Reach cut from 6-8 to 4.8-6.2 cells; Endless health compounds 6% a wave after wave 20. Rail-only now fails two boards and Endless ends in the thirties. |
| Astro Drift | Hyperspace kills you 12-32% of the time, which nothing said. | The controls now say it can fail. |
| Tile Slide | The score starts high and counts down, so it reads as points already won. | Labelled "Score if solved now". |
| Patience | The Stock and Waste counts ran together into one label. | Split by a divider. |

## Notes for later

Findings not acted on yet, kept so they are not lost:

- **Wall Weaver:** the ramp saturates around wall 100; walls are worth +1 while orbs are worth up to 10.
- **Key Rush:** speed caps at tile 93 in Classic; only five songs and lanes ignore the melody.
- **Pair Up:** no pressure (no move limit), and the score ignores moves.
- **Gem Cascade:** levels only add time; a random-swap bot matches a greedy one.
- **Marble Garden:** time limits are 3-8x what a path-following bot needs, so stars are nearly guaranteed.
- **Pulse Runner:** level 1's timing window is tight for a first level, and the game opens on a level list.
- **Hex Pulse:** the player triangle is hard to find on the dim start screen.
- **Rush Hour:** holding a lane key repeats and can sweep several lanes.
- **Tile Slide:** peeking is free.
- **Twofold:** undo re-rolls the spawn, a small exploit.
- **Noughts & Crosses:** one fixed CPU strength; draws score nothing.
- **Serpent:** speed plateaus after about 27 fruit; the Maze layouts are light.
- **Patience:** free undo and hints; Draw 3 often falls back to an unverified deal.
- **Tumble Block:** puzzles are small and the hint is free.
- **Sky Ace:** the first 20 s are harmless; two boss designs.
- **Crate Courier:** most levels have three or four crates; there is no dead-position warning.
- **Four Up:** no step between the standard and hard CPU; the score saturates at 3.
- **Skyline Stack:** the 2.5 s pause before the result slows retries.
- **Hyperdrive:** orbs are almost worthless; the ramp ends around two minutes.
- **Neon Arena:** dying refills smart bombs; the multiplier readout is small.
- **Jungle Leap and Rebound:** the launcher best is one level's score, not campaign progress.
- **Grove Quest:** score is only recorded on a win; Hard only changes numbers.
- **Spectre Hunter:** Endless reaches full difficulty in about a minute, and kills score nothing.
- **Blockfall:** inputs during the line-clear delay are dropped (no initial rotation or hold buffering).
- **Astro Drift:** waves vary little after wave 6.
- **Circuit Siege:** early waves are trivial.
