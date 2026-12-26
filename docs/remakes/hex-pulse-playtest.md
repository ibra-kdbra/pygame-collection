# Hex Pulse playtest report

Made by `python tools/hex_pulse_playtest.py --runs 16`: bots flying the game's own rules.

| Mode | Pilot | Time, s (median, range) | Level (median) | Close calls (median) | Still flying at the end |
|---|---|---|---|---|---|
| Normal | expert | 90.0 (90.0–90.0) | 10 | 5 | 16 of 16 |
| Normal | average | 67.7 (56.2–76.4) | 7 | 6 | 0 of 16 |
| Normal | novice | 25.3 (14.3–38.7) | 3 | 5 | 0 of 16 |
| Hard | expert | 90.0 (56.9–90.0) | 10 | 22 | 12 of 16 |
| Hard | average | 38.1 (31.9–49.9) | 4 | 7.5 | 0 of 16 |
| Hard | novice | 4.9 (3.1–10.1) | 1 | 0 | 0 of 16 |
| Hyper | expert | 58.3 (43.4–90.0) | 6.5 | 18 | 1 of 16 |
| Hyper | average | 18.6 (13.6–24.9) | 2 | 7.5 | 0 of 16 |
| Hyper | novice | 3.0 (2.1–8.8) | 1 | 0 | 0 of 16 |

| Mode | Runs checked | Walls nobody could pass | Least of the circle ever left to a perfect player |
|---|---|---|---|
| Normal | 6 of 90 s | 0 | 14.2%, 3 s in |
| Hard | 6 of 90 s | 0 | 14.2%, 3 s in |
| Hyper | 6 of 90 s | 0 | 14.2%, 2 s in |
