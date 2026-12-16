# Neon Highway playtest report

Made by `python tools/neon_highway_playtest.py --runs 24`: bot drivers playing the real game logic
(see the tool for what each driver can see and how fast it reacts). 24 runs per row; seeds from 1.
The findings are in [neon-highway.md](neon-highway.md#phase-5-playtest).

## Arcade

| Rules | Driver | Stages cleared (median, range) | km (median) | Crashes per km | Seconds to spare at checkpoints, stage 1 / 2 / 3 / 4 | Out of time on stage |
|---|---|---|---|---|---|---|
| classic | expert | 3 (0–4) | 16.8 | 0.11 | 12 / 18 / 14 / 6 | 1×3, 2×3, 3×2, 4×15, 5×1 |
| classic | average | 2 (0–3) | 10.4 | 0.17 | 10 / 11 / 9 / 13 | 1×5, 2×7, 3×6, 4×6 |
| classic | novice | 1 (0–3) | 5.9 | 0.20 | 8 / 17 / 10 / 2 | 1×11, 2×7, 3×2, 4×4 |
| engine | expert | 2 (0–4) | 14.3 | 0.15 | 12 / 16 / 15 / 11 | 1×1, 2×9, 3×3, 4×9, 5×2 |
| engine | average | 1 (0–3) | 8.3 | 0.12 | 10 / 12 / 17 / 6 | 1×4, 2×12, 3×5, 4×3 |
| engine | novice | 1 (0–3) | 6.1 | 0.26 | 10 / 13 / 5 / 2 | 1×9, 2×7, 3×6, 4×2 |

## Endless

| Rules | Driver | km (median, range) | Score (median) | Best chain (median) | Crash causes |
|---|---|---|---|---|---|
| classic | expert | 15.2 (1.3–28.7) | 1,664 | 1 | car changing lanes 34, rear of a car ahead 22, side of a car 13 |
| classic | average | 20.8 (4.7–28.8) | 2,213 | 1 | rear of a car ahead 24, car changing lanes 20, side of a car 19, roadside 1 |
| classic | novice | 16.0 (4.0–23.3) | 1,676 | 1 | rear of a car ahead 34, side of a car 17, car changing lanes 15, roadside 5 |
| engine | expert | 14.9 (5.5–26.6) | 1,524 | 1 | rear of a car ahead 24, car changing lanes 22, side of a car 21 |
| engine | average | 19.6 (8.2–30.2) | 2,035 | 1 | car changing lanes 22, side of a car 15, rear of a car ahead 12, roadside 4 |
| engine | novice | 10.5 (4.1–28.6) | 1,089 | 1 | rear of a car ahead 28, car changing lanes 27, side of a car 11, roadside 1 |

## Sight

The average driver in Endless (engine rules), seeing 120 m (a clear night) or 70 m (Harbour Fog).

| Sight | km (median) | Crashes per km |
|---|---|---|
| 120 m | 21.7 | 0.10 |
| 70 m | 18.3 | 0.11 |
