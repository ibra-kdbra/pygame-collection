# Hex Pulse playtest report

Made by `python tools/hex_pulse_playtest.py --runs 12`: bots flying the game's own rules.

| Mode | Pilot | Time, s (median, range) | Places seen (median) | Close calls (median) | Still flying at the end |
|---|---|---|---|---|---|
| Normal | expert | 120.0 (100.0–120.0) | 8 | 20 | 11 of 12 |
| Normal | average | 88.2 (83.2–90.1) | 6 | 0 | 0 of 12 |
| Normal | novice | 72.3 (71.4–88.2) | 5 | 1 | 0 of 12 |
| Hard | expert | 120.0 (56.4–120.0) | 9 | 24 | 9 of 12 |
| Hard | average | 61.4 (50.9–69.0) | 5 | 0 | 0 of 12 |
| Hard | novice | 42.7 (40.9–61.8) | 3 | 0.5 | 0 of 12 |
| Hyper | expert | 120.0 (47.0–120.0) | 10 | 35 | 10 of 12 |
| Hyper | average | 33.1 (29.5–39.0) | 3 | 0 | 0 of 12 |
| Hyper | novice | 26.6 (21.2–33.1) | 2 | 2.5 | 0 of 12 |

How long an average pilot lasts when a run begins in each place, in seconds (median):

| Mode | Lacquer Hall | Clockwork | Under the Ice | Foundry | Above the Clouds |
|---|---|---|---|---|---|
| Normal | 88.2 | 88.6 | 88.0 | 89.6 | 91.0 |
| Hard | 61.4 | 61.4 | 61.4 | 63.6 | 59.9 |
| Hyper | 33.1 | 42.8 | 42.8 | 42.8 | 45.3 |

| Mode | Runs checked | Walls nobody could pass | Least of the circle ever left to a perfect player |
|---|---|---|---|
| Normal | 10 of 120 s | 0 | 14.2%, 2 s in |
| Hard | 10 of 120 s | 0 | 14.2%, 1 s in |
| Hyper | 10 of 120 s | 0 | 14.2%, 1 s in |
