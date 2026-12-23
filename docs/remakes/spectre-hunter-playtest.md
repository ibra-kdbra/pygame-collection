# Spectre Hunter playtest report

Made by `python tools/spectre_hunter_playtest.py --runs 4` (see the tool for how each part measures). The findings are in [spectre-hunter.md](spectre-hunter.md#phase-5-playtest).

## Can everything be reached?

Every place the hunter can stand on a map, and every way between them, found with the game's own rules of movement. A dead end is a place with no way on to the exit.

| Map | Places to stand | Dead ends | Pickups out of reach | Balconies out of reach |
|---|---|---|---|---|
| Stage 1 | 1,024 | 0 | 0 of 59 | 0 |
| Stage 2 | 1,067 | 0 | 0 of 68 | 0 |
| Stage 3 | 1,433 | 0 | 0 of 34 | 0 |
| Stage 4 | 1,168 | 0 | 0 of 56 | 0 |
| Stage 5 | 1,154 | 0 | 0 of 46 | 0 |
| Stage 6 | 1,324 | 0 | 0 of 41 | 0 |
| Endless, 12 kinds of ground | 2,465 | 0 | 0 of 53 | 0 |

## How long there is to jump

In milliseconds, with one held jump: at full speed over spikes and pits, and standing still for what comes at you.

| | 1 wide | 2 wide | 3 wide | 4 wide | 5 wide | 6 wide |
|---|---|---|---|---|---|---|
| spikes | 479 | 342 | 205 | 68 | 0 | 0 |
| pit | 722 | 584 | 448 | 311 | 173 | 23 |

| Comes at you | To jump it, ms | Warned for, ms |
|---|---|---|
| The Mourning Duchess's dash, phase 2 | 317 | 720 |
| The Mourning Duchess's dash, phase 3 | 317 | 600 |
| The Pale Regent's dash, phase 2 | 317 | 720 |
| The Pale Regent's dash, phase 3 | 317 | 600 |
| A shade's charge from 7.5 m, difficulty 1 | 467 | 700 |
| A shade's charge from 7.5 m, difficulty 5 | 467 | 700 |
| A shade's charge from 7.5 m, difficulty 8 | 467 | 700 |

## How the stages play

Each player from the start to the exit (or to the boss's arena), with five hearts, going back to the last lantern when they run out.

| Stage | Player | Got there | Time, s | Lanterns lost | Hearts lost | To what (per run) | Spectres banished | Shots that hit |
|---|---|---|---|---|---|---|---|---|
| 1 | expert | 4 of 4 | 33 | 0.0 | 0.0 | none | 14 of 14 | 31 % |
| 1 | average | 4 of 4 | 34 | 0.0 | 0.0 | none | 13 of 14 | 32 % |
| 1 | novice | 4 of 4 | 37 | 0.0 | 0.5 | shade 0.2, fall 0.2 | 14 of 14 | 40 % |
| 2 | expert | 4 of 4 | 44 | 0.0 | 0.5 | shade 0.2, bat 0.2 | 23 of 24 | 45 % |
| 2 | average | 4 of 4 | 46 | 0.0 | 1.2 | spikes 0.8, fall 0.5 | 23 of 24 | 46 % |
| 2 | novice | 4 of 4 | 53 | 0.0 | 2.0 | spikes 0.8, poltergeist 0.5, wisp 0.2, shade 0.2, fall 0.2 | 22 of 24 | 55 % |
| 3 | expert | 4 of 4 | 31 | 0.0 | 0.2 | spikes 0.2 | 15 of 16 | 49 % |
| 3 | average | 4 of 4 | 33 | 0.0 | 0.2 | object 0.2 | 15 of 16 | 50 % |
| 3 | novice | 4 of 4 | 37 | 0.0 | 1.2 | spikes 0.5, wisp 0.2, object 0.2, poltergeist 0.2 | 15 of 16 | 58 % |
| 4 | expert | 4 of 4 | 39 | 0.0 | 1.2 | poltergeist 1.0, object 0.2 | 16 of 17 | 44 % |
| 4 | average | 4 of 4 | 39 | 0.0 | 1.0 | poltergeist 0.8, object 0.2 | 15 of 17 | 43 % |
| 4 | novice | 4 of 4 | 41 | 0.0 | 2.2 | poltergeist 1.0, object 0.5, fall 0.5, shade 0.2 | 16 of 17 | 53 % |
| 5 | expert | 4 of 4 | 43 | 0.0 | 1.5 | spikes 1.2, fall 0.2 | 17 of 17 | 48 % |
| 5 | average | 4 of 4 | 44 | 0.0 | 0.5 | spikes 0.2, fall 0.2 | 17 of 17 | 51 % |
| 5 | novice | 4 of 4 | 57 | 0.0 | 3.0 | spikes 2.2, object 0.5, fall 0.2 | 17 of 17 | 59 % |
| 6 | expert | 4 of 4 | 35 | 0.0 | 0.5 | object 0.2, spikes 0.2 | 21 of 21 | 44 % |
| 6 | average | 4 of 4 | 39 | 0.0 | 0.2 | spikes 0.2 | 21 of 21 | 46 % |
| 6 | novice | 4 of 4 | 43 | 0.0 | 2.8 | spikes 1.5, object 0.5, fall 0.5, shade 0.2 | 20 of 21 | 55 % |

## The bosses

One fight each, from the lantern before the arena with all five hearts.

| Boss | Player | Won | Time, s | Hearts lost | To what (per fight) | Boss's strength left when lost |
|---|---|---|---|---|---|---|
| The Mourning Duchess | expert | 8 of 8 | 25 | 0.8 | wisp 0.4, orb 0.4 |  |
| The Mourning Duchess | average | 8 of 8 | 29 | 1.0 | wisp 0.4, orb 0.4, boss 0.2 |  |
| The Mourning Duchess | novice | 8 of 8 | 45 | 1.6 | orb 0.9, boss 0.6, wisp 0.1 |  |
| The Pale Regent | expert | 8 of 8 | 31 | 0.2 | boss 0.1, orb 0.1 |  |
| The Pale Regent | average | 8 of 8 | 37 | 1.0 | orb 0.5, strike 0.4, boss 0.1 |  |
| The Pale Regent | novice | 5 of 8 | 43 | 3.8 | strike 2.0, boss 0.9, orb 0.9 | 38 % |

## Endless

8 runs each. A run stops after 600 s.

| Player | Distance, m (median, range) | Time, s | Spectres | Score | Ended by |
|---|---|---|---|---|---|
| expert | 2776 (2231–3697) | 457 | 194 | 5031 | object 3, fall 2, shade 1, still running 1, bat 1 |
| average | 2168 (1642–2897) | 367 | 150 | 3900 | object 4, poltergeist 2, fall 1, bat 1 |
| novice | 1238 (877–1694) | 221 | 78 | 2098 | object 3, spikes 3, poltergeist 1, wisp 1 |

The difficulty along the way (1 at the start, 8 at the most), for the average player:

| Seconds in | 0 | 30 | 60 | 90 | 120 | 180 | 240 | 300 |
|---|---|---|---|---|---|---|---|---|
| Difficulty | 1.0 | 2.0 | 2.7 | 3.3 | 3.8 | 4.9 | 5.4 | 5.8 |

## Hits against what you see

The drawn hunter against each drawn spectre at every distance and height. Air: hits while nothing you see is touching, and the widest such gap. Spared: how deep the two can overlap without a hit.

| Spectre | Hits in the air | Widest gap, cm | Deepest overlap spared, cm |
|---|---|---|---|
| wisp | 1 % | 17 | 87 |
| shade (walk) | 1 % | 20 | 99 |
| shade (charge) | 4 % | 35 | 103 |
| poltergeist | 2 % | 24 | 80 |
| bat | 1 % | 12 | 79 |
| duchess (idle) | 2 % | 19 | 117 |
| duchess (dash) | 6 % | 37 | 160 |
| regent (idle) | 2 % | 31 | 116 |
| regent (dash) | 2 % | 33 | 130 |

## Is a daily challenge the same for everyone?

12 dailies, 60 s each, against an average player who starts at once at 60 frames a second:

| Player | Waits first | Frames a second | Same course | Same spectres, starting the same way |
|---|---|---|---|---|
| expert | 0.0 s | 144 | 4 of 4 | 4 of 4 |
| novice | 2.0 s | 30 | 4 of 4 | 4 of 4 |
| average | 0.7 s | 60 | 4 of 4 | 4 of 4 |
