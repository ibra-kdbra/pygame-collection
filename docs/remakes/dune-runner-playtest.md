# Dune Runner playtest report

Made by `python tools/dune_runner_playtest.py --runs 16` (see the tool for how each part measures). The findings are in [dune-runner.md](dune-runner.md#phase-5-playtest).

## Is every run passable?

Every state the fox could be in, followed frame by frame along whole generated runs. A run is passable while at least one state is left.

| Runs | Seconds each | Obstacles met | Impossible situations |
|---|---|---|---|
| 12 | 150 | 1,368 | 0 |
| 4 with Turbo | 150 | 468 | 0 |

## How long you have to jump

The safe take-off window of one held jump, in milliseconds, for each obstacle on its own (the blue drone is ducked: hold Down any time before it). The narrowest and the widest sinkhole of that moment.

| Into the run | Speed | spire_s | spire_t | spire_2 | spire_3 | cactus_s | cactus_a | drone_low | pit | pit_wide |
|---|---|---|---|---|---|---|---|---|---|---|
| 0 s | 15 km/h | 398 | 290 | 295 | 238 | 358 | 282 | 398 | 312 | 275 |
| 30 s | 22 km/h | 438 | 330 | 365 | 338 | 402 | 332 | 442 | 388 | 282 |
| 60 s | 26 km/h | 455 | 348 | 390 | 375 | 418 | 350 | 462 | 380 | 292 |
| 120 s | 31 km/h | 465 | 360 | 412 | 405 | 430 | 365 | 480 | 362 | 235 |
| 320 s | 41 km/h | 480 | 375 | 438 | 440 | 448 | 380 | 500 | 292 | 152 |
| Turbo, 320 s | 55 km/h | 495 | 388 | 462 | 470 | 460 | 395 | 520 | 290 | 155 |

## How far they get

16 runs per player; a run stops after 330 s.

| Player | Time, s (median, range) | Distance (median, best) | Ended at (median run) | Reached 3,000 | Ran the whole time |
|---|---|---|---|---|---|
| expert | 330 (330–330) | 8,785 (8,785) | Dawn, day 4 | 16 of 16 | 16 of 16 |
| average | 330 (176–330) | 8,785 (8,785) | Dawn, day 4 | 16 of 16 | 10 of 16 |
| novice | 41 (16–165) | 646 (3,662) | Dusk, day 1 | 2 of 16 | 0 of 16 |

## What ends the runs

Crashes per hundred of each obstacle met.

| Player | spire_s | spire_t | spire_2 | spire_3 | cactus_s | cactus_a | drone_mid | drone_low | pit |
|---|---|---|---|---|---|---|---|---|---|
| expert | 0.0 (0 of 880) | 0.0 (0 of 531) | 0.0 (0 of 283) | 0.0 (0 of 120) | 0.0 (0 of 625) | 0.0 (0 of 746) | 0.0 (0 of 722) | 0.0 (0 of 738) | 0.0 (0 of 433) |
| average | 0.0 (0 of 795) | 0.0 (0 of 553) | 0.0 (0 of 261) | 0.0 (0 of 129) | 0.0 (0 of 548) | 0.3 (2 of 703) | 0.0 (0 of 608) | 0.0 (0 of 608) | 1.2 (4 of 342) |
| novice | 0.0 (0 of 123) | 3.3 (3 of 92) | 6.8 (4 of 59) | 4.3 (1 of 23) | 1.7 (2 of 119) | 3.3 (4 of 121) | 0.0 (0 of 62) | 1.3 (1 of 77) | 5.9 (1 of 17) |

## Fairness of each crash

Unavoidable: no choice from the moment the obstacle came on screen would have escaped it. Time to react: how long after it came on screen the last escape still existed.

| Player | Crashes | Unavoidable | Time to react, s (median, shortest) | Shortest by obstacle |
|---|---|---|---|---|
| expert | 0 | 0 | 0.00 (0.00) |  |
| average | 6 | 0 | 0.78 (0.70) | cactus_a 0.70, pit 0.77 |
| novice | 16 | 0 | 1.30 (0.85) | spire_2 0.85, spire_t 1.05, cactus_a 1.10, pit 1.13, drone_low 1.25, cactus_s 1.28, spire_3 1.48 |

## Is a daily challenge the same for everyone?

16 dailies of 150 s, each against an expert who starts at once at 60 frames a second:

| Player | Waits first | Frames a second | Dailies the same throughout | Obstacles the same |
|---|---|---|---|---|
| novice | 7 s | 60 | 16 of 16 | 1,827 of 1,827 |
| average | 2 s | 144 | 16 of 16 | 1,827 of 1,827 |
| average | 0 s | 30 | 16 of 16 | 1,827 of 1,827 |

## Do hits look like hits?

The visible fox (without its tail and the scarf's ends) against each visible obstacle, at every distance and height. Gap: the widest space showing between them at a hit (a rock between the fox's legs counts as touching). Hits in the air: how many of all hit positions show a gap. Overlap: how far they can visibly overlap without a hit.

| Obstacle | Widest gap at a hit | Hits in the air | Deepest overlap without a hit |
|---|---|---|---|
| spire_s | 4 cm ('jump', -0.26, 0.48) | 1 % | 21 cm ('run', -0.35, 0.0) |
| spire_t | 6 cm ('jump', -0.26, 0.81) | 1 % | 29 cm ('run', -0.35, 0.0) |
| spire_2 | 4 cm ('jump', 0.46, 0.42) | 1 % | 32 cm ('run', -0.53, 0.0) |
| spire_3 | 4 cm ('jump', -0.68, 0.39) | 0 % | 24 cm ('run', -0.74, 0.0) |
| cactus_s | 7 cm ('jump', -0.29, 0.6) | 4 % | 12 cm ('run', 0.31, 0.0) |
| cactus_a | 12 cm ('jump', -0.44, 0.57) | 5 % | 18 cm ('duck', 0.4, 0.0) |
| drone_mid | 14 cm ('jump', -0.53, 0.69) | 9 % | 19 cm ('jump', 0.55, 0.0) |
| drone_low | 12 cm ('jump', -0.53, 0.27) | 12 % | 17 cm ('run', -0.56, 0.0) |

## Can you see it?

Colour difference (CIE76) between each obstacle and what is behind it, by the sky's phase. 10 is plain at a glance; under 5 is hard to see.

| Phase | spire_s | spire_t | spire_2 | spire_3 | cactus_s | cactus_a | drone_mid | drone_low | pit |
|---|---|---|---|---|---|---|---|---|---|
| 0.000 (Dawn) | 33 | 35 | 34 | 38 | 43 | 47 | 37 | 35 | 25 |
| 0.125 (Midday) | 24 | 24 | 21 | 20 | 50 | 49 | 53 | 19 | 42 |
| 0.250 (Midday) | 29 | 29 | 25 | 24 | 49 | 49 | 52 | 21 | 50 |
| 0.375 (Dusk) | 26 | 26 | 22 | 23 | 46 | 45 | 59 | 15 | 52 |
| 0.500 (Dusk) | 38 | 32 | 38 | 33 | 34 | 32 | 51 | 33 | 29 |
| 0.625 (Night) | 31 | 31 | 30 | 31 | 38 | 38 | 36 | 70 | 24 |
| 0.750 (Night) | 42 | 43 | 42 | 43 | 50 | 49 | 23 | 93 | 41 |
| 0.875 (Dawn) | 31 | 32 | 31 | 31 | 38 | 37 | 29 | 70 | 29 |
