# Word Rescue playtest measurements

Written by `tools/word_rescue_playtest.py`. The players are made up: see the file for what each one knows.

## How hard the words are

Every word, many times over, with fresh players and no hints. Wrong letters a word, and the share saved with six, five and four balloons, over the game's own order of difficulty.

| Player | Words | Wrong letters | Saved with 6 | with 5 | with 4 |
| --- | --- | --- | --- | --- | --- |
| expert | easiest fifth | 1.4 | 98% | 96% | 91% |
|  | second | 2.2 | 95% | 90% | 79% |
|  | middle | 2.9 | 89% | 80% | 66% |
|  | fourth | 3.5 | 79% | 68% | 55% |
|  | hardest fifth | 5.0 | 61% | 49% | 37% |
| average | easiest fifth | 2.9 | 89% | 80% | 66% |
|  | second | 3.9 | 75% | 63% | 48% |
|  | middle | 4.6 | 66% | 53% | 39% |
|  | fourth | 5.6 | 53% | 40% | 29% |
|  | hardest fifth | 7.4 | 35% | 26% | 18% |
| novice | easiest fifth | 5.4 | 55% | 41% | 29% |
|  | second | 6.6 | 39% | 28% | 18% |
|  | middle | 7.4 | 31% | 22% | 14% |
|  | fourth | 8.7 | 21% | 15% | 9% |
|  | hardest fifth | 10.6 | 13% | 8% | 5% |

How well the game's order agrees with what each player found hard (1 is perfectly): expert 0.68, average 0.80, novice 0.88.

Dealt too early: luggage, moonbeam, science, chinchilla, piano, chauffeur, apple, traffic, soil, laptop, ripple, photograph, headboard, sausage, milkshake, mammoth.

Dealt too late: breeze, zebra, explorer, ferry, tweezers, freezer, berry, letterbox, reef, pretzel, creek, razor, sweet, trek, rover, stew.

## Runs

| Player | Subject | Words saved | from-to | Minutes | Score | Over within 60 min | Time waiting | Hints a word |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | Mixed | 35 | 18-52 | 6.0 | 10,796 | 100% | 17% | 0.40 |
| expert | Animals | 35 | 19-45 | 6.5 | 10,456 | 100% | 18% | 0.42 |
| expert | Space | 36 | 30-49 | 6.7 | 12,658 | 100% | 17% | 0.41 |
| expert | Food | 36 | 19-52 | 6.2 | 11,342 | 100% | 18% | 0.40 |
| expert | Nature | 37 | 31-49 | 6.4 | 11,472 | 100% | 18% | 0.40 |
| expert | Home | 42 | 25-64 | 7.0 | 12,518 | 100% | 18% | 0.40 |
| expert | Travel | 39 | 31-52 | 7.1 | 11,924 | 100% | 17% | 0.39 |
| average | Mixed | 17 | 9-27 | 6.5 | 4,299 | 100% | 9% | 0.36 |
| average | Animals | 18 | 11-33 | 6.6 | 4,214 | 100% | 9% | 0.38 |
| average | Space | 22 | 12-31 | 8.2 | 6,049 | 100% | 9% | 0.37 |
| average | Food | 20 | 9-39 | 7.4 | 4,677 | 100% | 9% | 0.37 |
| average | Nature | 16 | 6-24 | 6.1 | 4,043 | 100% | 9% | 0.38 |
| average | Home | 22 | 9-36 | 8.2 | 5,854 | 100% | 9% | 0.38 |
| average | Travel | 20 | 14-33 | 7.7 | 5,406 | 100% | 9% | 0.38 |
| novice | Mixed | 6 | 1-17 | 5.3 | 1,460 | 100% | 6% | 0.17 |
| novice | Animals | 4 | 1-10 | 4.0 | 754 | 100% | 6% | 0.24 |
| novice | Space | 6 | 1-11 | 5.1 | 1,204 | 100% | 6% | 0.13 |
| novice | Food | 5 | 2-15 | 4.5 | 1,078 | 100% | 6% | 0.23 |
| novice | Nature | 6 | 1-12 | 4.8 | 1,108 | 100% | 6% | 0.20 |
| novice | Home | 7 | 1-14 | 5.3 | 1,236 | 100% | 6% | 0.18 |
| novice | Travel | 7 | 1-15 | 5.8 | 1,452 | 100% | 6% | 0.16 |

Share of words saved, by how many were saved before it in the run (all subjects):

| Player | 0-2 | 3-5 | 6-11 | 12-20 | 21-29 | 30-39 | 40+ |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 100% | 99% | 99% | 92% | 87% | 71% | 64% |
| average | 97% | 94% | 90% | 75% | 68% | 54% | - |
| novice | 72% | 62% | 62% | 43% | - | - | - |

Lost most often: guidebook (9), peacock (8), goldfish (8), dolphin (7), fossil (7), platypus (7), chili (7), oasis (7), mayonnaise (7), duckling (6), lightbulb (6), budgie (6), bagel (6), tulip (6), pigeon (6), pilot (6), cosmos (6), seafood (6), redwood (6), sleigh (6).

## Hints

| Player | Asks for hints | Words saved | Score | Points a word | Over within 60 min |
| --- | --- | --- | --- | --- | --- |
| expert | when stuck | 38 | 11,945 | 314 | 100% |
| expert | never | 31 | 9,894 | 318 | 100% |
| expert | both at once, every word | 36 | 11,220 | 314 | 100% |
| average | when stuck | 18 | 4,744 | 257 | 100% |
| average | never | 14 | 3,738 | 262 | 100% |
| average | both at once, every word | 17 | 4,372 | 255 | 100% |
| novice | when stuck | 6 | 1,201 | 196 | 100% |
| novice | never | 5 | 1,021 | 190 | 100% |
| novice | both at once, every word | 5 | 1,131 | 202 | 100% |

## How soon words come back

| Player | Subject | Met in the last five runs | Runs until a word returns (median) |
| --- | --- | --- | --- |
| expert | Mixed | 0% | 13 |
| expert | Animals | 63% | 5 |
| expert | Space | 69% | 4 |
| expert | Food | 69% | 4 |
| expert | Nature | 63% | 5 |
| expert | Home | 69% | 4 |
| expert | Travel | 76% | 4 |
| average | Mixed | 0% | none did |
| average | Animals | 8% | 6 |
| average | Space | 4% | 7 |
| average | Food | 6% | 7 |
| average | Nature | 6% | 7 |
| average | Home | 4% | 7 |
| average | Travel | 6% | 6 |
| novice | Mixed | 0% | none did |
| novice | Animals | 6% | 8 |
| novice | Space | 3% | 9 |
| novice | Food | 6% | 8 |
| novice | Nature | 7% | 9 |
| novice | Home | 4% | 9 |
| novice | Travel | 9% | 8 |

## Daily challenges

Each daily played by 3 different players: the same word came after the same number saved in 174 of 174 places.
