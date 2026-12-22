# Hyperdrive playtest report

Made by `python tools/hyperdrive_playtest.py --runs 16`: bot pilots flying the real game logic (see the tool for what each can see and how fast it reacts). 16 runs per row; seeds from 1. Runs stop after 330 s. The findings are in [hyperdrive.md](hyperdrive.md#phase-5-playtest).

## How far they get

| Mode | Pilot | Sector reached (median, range) | Distance, km (median) | Score (median) | Near misses (median) | Best chain (median) | Orbs (median) | Flew the whole time |
|---|---|---|---|---|---|---|---|---|
| Normal | expert | 11.5 (3–12) | 16.4 | 28,253 | 233.5 | 58.5 | 208.5 | 8 of 16 |
| Normal | average | 12 (5–12) | 16.3 | 18,492 | 145 | 19 | 173 | 9 of 16 |
| Normal | novice | 4 (3–5) | 3.6 | 3,064 | 10.5 | 3 | 53.5 | 0 of 16 |
| Insane | expert | 3 (1–6) | 3.5 | 6,900 | 60.5 | 32 | 75.5 | 0 of 16 |
| Insane | average | 3 (1–4) | 4.0 | 5,145 | 45 | 13.5 | 57.5 | 0 of 16 |
| Insane | novice | 2 (2–3) | 1.8 | 1,561 | 7 | 2 | 33.5 | 0 of 16 |

## What ends the runs

Crashes by the pattern the hazard belonged to, and per hundred of that pattern flown through.

| Mode | Pilot | Crashes by pattern | Per 100 flown through | Head-on / side |
|---|---|---|---|---|
| Normal | expert | zigzag 5, gate 2, corridor 1 | zigzag 0.5, gate 0.5, corridor 0.1 | 8 / 0 |
| Normal | average | gate 4, slalom 2, zigzag 1 | gate 1.0, slalom 0.2, zigzag 0.1 | 4 / 3 |
| Normal | novice | zigzag 9, slalom 4, corridor 3 | zigzag 3.3, slalom 4.1, corridor 0.9 | 16 / 0 |
| Insane | expert | gate 6, zigzag 5, corridor 4, slalom 1 | gate 6.7, zigzag 1.1, corridor 1.4, slalom 0.2 | 15 / 1 |
| Insane | average | zigzag 7, slalom 6, corridor 2, gate 1 | zigzag 1.6, slalom 1.6, corridor 0.7, gate 1.7 | 15 / 1 |
| Insane | novice | zigzag 8, slalom 7, corridor 1 | zigzag 2.4, slalom 7.3, corridor 0.5 | 16 / 0 |

## Fairness

For every crash, every way of steering was tried from the moment the fatal hazard rose into sight. Unavoidable: no way out existed (the game's fault). Time to react: how long after sighting it the last escape still existed (the pilot's margin for error).

| Mode | Pilot | Crashes | Unavoidable | Time to react, s (median, shortest) | Shortest by pattern |
|---|---|---|---|---|---|
| Normal | expert | 8 | 0 | 1.78 (1.43) | zigzag 1.43, gate 1.45, corridor 1.67 |
| Normal | average | 7 | 0 | 1.58 (1.47) | gate 1.47, zigzag 1.50, slalom 1.60 |
| Normal | novice | 16 | 0 | 1.52 (1.23) | zigzag 1.23, slalom 1.47, corridor 1.67 |
| Insane | expert | 16 | 0 | 1.33 (0.95) | corridor 0.95, gate 1.00, slalom 1.33, zigzag 1.55 |
| Insane | average | 16 | 0 | 1.28 (0.73) | slalom 0.73, gate 0.80, zigzag 0.93, corridor 1.38 |
| Insane | novice | 16 | 0 | 1.61 (1.27) | slalom 1.27, corridor 1.28, zigzag 1.35 |

## How the ship meets the blocks

At a crash: how many frames the hull's outline was already inside the block before the crash registered (a slim nose runs past the hit box), and how often the crash came before the hull visibly touched. On a near miss: how far past the block's face the wing tips reached (they reach 1.44 m from the centre).

| Mode | Pilot | Crashes | Frames inside before the crash (median, most) | Crashes before visible contact (widest gap) | Near misses | Wing tip inside the block (median, most) |
|---|---|---|---|---|---|---|
| Normal | expert | 8 | 0 (0) | 1 (0.09 m) | 2832 | 0.73 m (0.86 m) |
| Normal | average | 7 | 0 (0) | 1 (0.12 m) | 1901 | 0.50 m (0.86 m) |
| Normal | novice | 16 | 0 (1) | 5 (0.18 m) | 204 | 0.36 m (0.84 m) |
| Insane | expert | 16 | 0 (1) | 9 (0.14 m) | 1030 | 0.73 m (0.86 m) |
| Insane | average | 16 | 0 (0) | 3 (0.16 m) | 649 | 0.54 m (0.86 m) |
| Insane | novice | 16 | 0 (1) | 4 (0.10 m) | 144 | 0.47 m (0.86 m) |

## Moving gates, before and after

Normal mode, the rule before the playtest (gates narrowed and quickened with the run's clock, so the first ones came at their hardest) against the rule now (they start at their easiest when the first one comes). The average pilot leads a gate 70 % of the way; the reacting pilot is the same pilot steering for where the gap is now.

| Gate rule | Pilot | Sector reached (median) | Distance, km (median) | Runs ended at a gate | Gate crashes per 100 flown through |
|---|---|---|---|---|---|
| before | average | 9 | 12.0 | 2 of 16 | 0.5 |
| before | reacting | 5 | 4.9 | 15 of 16 | 50.0 |
| now | average | 12 | 16.3 | 4 of 16 | 1.0 |
| now | reacting | 5 | 6.0 | 14 of 16 | 13.6 |
