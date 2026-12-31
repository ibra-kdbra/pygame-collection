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
| Marble Garden | 21 | 4 | 2 | 4 | 4 | 4 | 3 | Rebalanced |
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

## Reworks

Each rework came with its own tests (`tests/test_rework_<game>.py`) and was
measured with the same kind of bots before and after. The bot figures are
from those runs.

### Flip Lane

The game stopped getting harder after about 100 seconds, and a miss cost
nothing but the combo. A bot reacting within 0.1-0.4 s survived five
minutes on both modes without breaking a combo.

- Speed, gaps and bar length keep tightening past 100 s, and quick chains of
  two or three swaps appear from 35 s (20 s on Hard).
- The tether has three links (two on Hard). A missed column cracks one, a
  20-square streak mends one, and losing the last ends the run.
- The first run teaches the colour rule with captions pinned to the first
  three columns.
- That bot now lasts 158-176 s on Easy and 111-144 s on Hard. A bot
  reacting within 0.1 s still survives five minutes, so the late patterns
  stay fair.

### Flutter

The score mixed gates, sparks and near misses into one number, and the gap
stopped narrowing around gate 30: a simple tracking bot was still alive at
five minutes with 223 gates in four of five runs.

- Gates score 10 and the bonuses are labelled: sparks +1 (+2 at night),
  near misses +5.
- New Normal and Hard modes. Gaps and speed keep tightening after gate 30.
- Bobbing gates (marked with arrows), wind gusts with a one-second warning,
  and a night phase where only the lit lips of each gap stay visible.
- The tracking bot now dies at 70-83 s with 48-58 gates. A look-ahead
  planner still survives five minutes on Normal.

### Dune Runner

Jumps pressed just before landing were lost, the drone rule ("slide under")
did not match the hitboxes, and the game had nothing new after a minute.

- A jump pressed up to 0.12 s before landing fires on touchdown, with 0.08 s
  of coyote time.
- High blue drones are ducked and low amber skimmers are jumped, with their
  own sprites, arrow markers and first-time captions.
- From about 60 s: steady speed creep, tighter spacing, drone pairs, double
  and triple hops, and from 100 s sinkholes that need a held jump.
- A rule bot with 0.04 s timing noise used to never die after the first
  minute; now 3 of 12 runs end between 140 and 230 s. With perfect timing
  it still survives 400 s.

### Lantern Maze

A and D turned instead of strafing, turning was slow, and the maze stopped
growing at floor 12 while the oil drain kept rising, so bot runs almost
always ended within one floor of each other. (The numbers below changed again in the
remake's [Playtest phase](remakes/lantern-maze.md#phase-5-playtest).)

- A/D strafe, the arrows or Q/E turn faster, and Space turns around. Mouse
  and touch walk on hold, steer by dragging and turn at the screen edges.
- Floor 1 always shows a crystal and teaches crystals and the portal's hum,
  which is panned toward the portal and rises as you get closer.
- Mazes keep growing; later floors add loops, pillared halls and dark
  floors. Oil drain stops rising at floor 16.
- In the bot model, a depth-first sweep now reaches floor 11 in Explorer
  (was 7) and runs end anywhere across four or five floors instead of one.
  The floor trophies moved up to match (10 in Explorer, 6 in Hardcore).

### Neon Highway

Crashes did not cost time, and the checkpoint clock was so loose that a
crude bot crashing about ten times was still alive at five minutes with
47-72 s to spare.

- Each crash costs 3 s, rising to 5 s, and the clock tightens every stage.
- Bends show a warning with the speed to hold, worked out from the car's
  physics, and the first stage opens with a sharp bend to teach it.
- Optional auto-throttle (C), and Endless scores points with a multiplier
  for chains of close passes.
- A checkpoint reached after the clock ran out no longer adds time.
- The same bots now run out of time on stages 4-5 (244-335 s).

### Orbit Dash

The first dash was a coin flip: rings stayed frozen until the first tap, and
43 of 100 runs died within about 1.5 s of it. Every level-up reshuffled the
rings while the rider was still flying, which caused most deaths even for a
careful bot.

- An aim line sweeps round the hub and a tap dashes along it. Targets sit in
  three lanes worth 1, 2 and 3 points, and farther lanes are harder to reach.
- Rings move from the first frame, so you can wait for a gap. A level-up
  keeps the ring positions and slides new hazards in before arming them.
- Each level adds one new thing: more hazards, reversing rings, gates, an
  outer-ring hazard. Grazing a hazard earns a thread bonus, paid once you
  land safely.
- A target that runs out is a miss (three allowed on Normal, two on Hard),
  so idling ends the run.
- On Normal, a first dash that ignores the hazards is now lethal 7.5% of
  the time (was 43%). A careful bot is never killed by a hazard.

### Spin Cycle

The whole arm cut lines, so never tapping was the best way to score: an
idle player reached the top multiplier in under 30 seconds.

- Only the tip cuts. Most new lines start off the path the arm is already
  sweeping, so you score by tapping to reverse onto them.
- Dotted guides show where the tip will go, with and without a tap.
- Reversing costs two multiplier steps instead of resetting it. Cuts in a
  row build a chain, and gold and orbiting lines add variety.
- Incoming balls get a longer warning, never spawn beside the tip, and
  arrive later in the run.
- Idle play now scores about a fifth of what a cut-seeking bot does and
  dies first. Bots that dodge well survive about 100 s, the length of the
  test.

### Ring Drift

Grabbing the wrong shape cost nothing but the combo, so the colour rule
could be ignored: a bot that only dodged scored as much as a colour-aware
one and lasted twice as long. Nothing changed after 150 seconds.

- A wrong shape lights a hazard arc on that spot after a short warning.
- A large "Grab" tile shows the shape cycle. Wanted dots are bigger and
  glow, and the shape you need is always on the ring.
- Dots start drifting at 30 s, a fourth shape joins at 55 s (40 s on Hard),
  and wider and twin sweepers follow. Speeds ramp until 240 s.
- The dodge-only bot now scores 29 to the colour-aware bot's 42.

### Dots & Boxes

The CPU never declined boxes or played for chain parity, and a simple
endgame bot beat it 32-3. Keyboard play needed two presses per line, and
nothing warned you before you handed over a box.

- A new Smart CPU plays for chain parity, declines the last two boxes when
  that keeps control, and solves the endgame exactly. The old CPU stays as
  Easy, giving four CPU modes plus two players.
- Smart beat the old CPU 37-0 (three draws) and the endgame bot 34-5. Its
  search is spread across frames, so a move never takes more than a few
  milliseconds of any one frame.
- Arrow keys move line to line and Tab jumps to the next free line.
- A line that would give away a box is tinted red with "Gives N".
- Forced captures play out quickly, so a long chain takes about 2 s, not 6.
- Saved bests from the old mode names carry over to the Easy CPU modes.

### Paddle Duel

Easy lost to anyone who followed the ball. Hard against a good player
stalled: the ball hit its speed cap and rallies ran past 150 hits, so many
matches never finished. Each point also cost 3.5 s of waiting.

- Easy, standard and Hard CPUs that differ in reaction time, aim and
  paddle speed. The CPU's aim gets shakier as a rally runs long.
- From the sixth hit of a rally, both paddles shrink, down to 45% by hit 18.
- Swiping the paddle as you hit now curves the ball's flight.
- The wait between points is about 2 s instead of 3.5 s.
- A strong bot against Hard now always finishes, winning 7-1 on average in
  about four minutes, with its longest rally down from 178 to 43.

### Word Rescue

The ramp ran backwards: words got longer, and longer words are easier to
guess. One lost word ended the run, yet a careful player almost never lost
one, so runs were endless. The list had only 275 words.

- Words are ranked by how hard they are to guess, and the run moves up that
  ranking. Balloons per word drop from six to five, then four.
- Three lives: a lost word costs one and a perfect word wins one back.
- About 1,030 words in six categories: Animals, Space, Food, Nature, Home and
  Travel, each playable on its own or mixed.
- The score rewards balloons kept, clean words, difficulty and streaks
  rather than word length.
- A bot that always picks the best letter used to clear 200 words without a
  loss; its runs now end after a median of about 28 words.

### Ember Depths

Running out of lantern oil did nothing except shrink the light. The floor-5
boss killed about half the bots, and the log cut messages short and repeated
"Can't walk there".

- At zero oil, the dark takes one health every five turns and stops health
  regenerating. A countdown warns you first, oil is a little more plentiful,
  and flasks you have seen stay on the map.
- The stairs above a boss warn you once and the floor before holds a
  healing flask. You can retreat upstairs from a boss, which then recovers
  half its lost health.
- Bosses raise their weapon a turn before they strike, so you can step out
  of reach, and a boss health bar shows during the fight.
- The log shows five wrapped lines, bumping a wall no longer floods it, and
  hits show bigger damage numbers. The results screen breaks the score down.
- With a typical kit, the dodging bot's wins against the Warden rose from 21
  to 51 of 60 fights.

## Notes for later

Findings not acted on yet, kept so they are not lost:

- **Wall Weaver:** the ramp saturates around wall 100; walls are worth +1 while orbs are worth up to 10.
- **Key Rush:** speed caps at tile 93 in Classic; only five songs and lanes ignore the melody.
- **Pair Up:** no pressure (no move limit), and the score ignores moves.
- **Gem Cascade:** levels only add time; a random-swap bot matches a greedy one.
- **Pulse Runner:** level 1's timing window is tight for a first level, and the game opens on a level list.
- **Hex Pulse:** the player triangle is hard to find on the dim start screen.
- **Rush Hour:** holding a lane key repeats and can sweep several lanes.
- **Tile Slide:** peeking is free.
- **Twofold:** undo re-rolls the spawn, a small exploit.
- **Noughts & Crosses:** one fixed CPU strength; draws score nothing.
- **Serpent:** speed plateaus after about 27 fruit; the Maze layouts are light.
- **Patience:** free undo and hints; Draw 3 often falls back to an unverified deal.
- **Tumble Block:** puzzles are small and the hint is free. (Since the remake's [Playtest phase](remakes/tumble-block.md#phase-5-playtest) a hint costs the third star.)
- **Sky Ace:** the first 20 s are harmless; two boss designs.
- **Crate Courier:** most levels have three or four crates; there is no dead-position warning.
- **Four Up:** no step between the standard and hard CPU; the score saturates at 3.
- **Skyline Stack:** the 2.5 s pause before the result slows retries. (In the engine window any key goes on after a second, and R starts again at once, since the remake's [Interface phase](remakes/skyline-stack.md#phase-4-interface).)
- **Hyperdrive:** orbs are almost worthless; the ramp ends around two minutes.
- **Neon Arena:** dying refills smart bombs; the multiplier readout is small. (Since the remake the multiplier is one of the largest things on the screen, and saved bombs are kept: see its [Playtest phase](remakes/neon-arena.md#phase-5-playtest).)
- **Jungle Leap and Rebound:** the launcher best is one level's score, not campaign progress.
- **Grove Quest:** score is only recorded on a win; Hard only changes numbers.
- **Spectre Hunter:** Endless reached full difficulty in about a minute, and kills scored nothing. Both were fixed in the remake's [Playtest phase](remakes/spectre-hunter.md#phase-5-playtest).
- **Blockfall:** inputs during the line-clear delay are dropped (no initial rotation or hold buffering). (Since the remake they are kept for the next piece: see its [Feel phase](remakes/blockfall.md#phase-3-feel).)
- **Astro Drift:** waves vary little after wave 6. (Since the remake each place has three kinds of wave: see its [Playtest phase](remakes/astro-drift.md#phase-5-playtest).)
- **Circuit Siege:** early waves are trivial.
- **Ember Depths:** the Glim Mage's bolt ignores armour and is the top killer on floors 4-9. (Since the remake it has to stand in your light to aim: see its [Playtest phase](remakes/ember-depths.md#phase-5-playtest).)
- **Word Rescue:** Space has the smallest list (123 words), so it repeats soonest.
- **Spin Cycle:** a player who only taps to dodge still scores about 85% of a cut-seeker; the gap could be wider.
