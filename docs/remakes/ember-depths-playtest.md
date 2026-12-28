# Ember Depths playtest measurements

Written by `tools/ember_depths_playtest.py`. The players are made up: see the file for what each one sees, thinks of and forgets.

Three numbers in a cell are one in ten / the middle one / nine in ten.

## How far they get

| Player | Runs | Deepest floor | Out alive | Turns | Score | of it for depth | for bosses | for gold | for kills | for imps | Still going |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 100 | 10 / 10 / 10 | 72% | 2,786 / 3,125 / 3,403 | 16,963 / 19,269 / 20,238 | 57% | 9% | 11% | 24% | 0% | 0% |
| average | 100 | 6 / 10 / 10 | 46% | 1,430 / 2,770 / 3,159 | 9,789 / 17,806 / 20,149 | 58% | 8% | 11% | 23% | 0% | 0% |
| novice | 100 | 4 / 7 / 10 | 8% | 763 / 1,516 / 2,491 | 5,722 / 10,749 / 17,718 | 63% | 6% | 10% | 21% | 0% | 0% |

### Who reaches which floor

| Player | 1 | 2 | 3 | 4 | 5 | 6 | 7 | 8 | 9 | 10 | Out |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | 100% | 100% | 100% | 100% | 100% | 99% | 98% | 97% | 96% | 95% | 72% |
| average | 100% | 100% | 100% | 99% | 97% | 92% | 88% | 82% | 80% | 70% | 46% |
| novice | 100% | 100% | 100% | 98% | 87% | 69% | 53% | 44% | 34% | 24% | 8% |

### What ends their runs, and what their health goes to

| Player | Share of | Glim Mage | Imp | Mimic | Pale Wraith | The dark | Powder Keg | Moss Brute | Scuttler | Gloomling | Lantern Eater | Warden | Hollow Priest | Poison |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | ends | 4% | 11% | 4% | 18% | 61% | 0% | 0% | 0% | 0% | 4% | 0% | 0% | 0% |
| expert | health | 21% | 18% | 19% | 9% | 9% | 1% | 3% | 5% | 4% | 6% | 2% | 2% | 2% |
| average | ends | 17% | 9% | 4% | 20% | 22% | 2% | 6% | 4% | 0% | 11% | 2% | 2% | 2% |
| average | health | 19% | 17% | 15% | 7% | 6% | 8% | 6% | 5% | 5% | 4% | 3% | 2% | 2% |
| novice | ends | 16% | 15% | 10% | 9% | 18% | 2% | 7% | 1% | 2% | 3% | 12% | 2% | 2% |
| novice | health | 15% | 13% | 13% | 6% | 7% | 13% | 11% | 6% | 7% | 1% | 5% | 2% | 1% |

### Floor by floor: expert

| Floor | Came there | Health | Oil | Weapon | Armour | Turns walked | fought | rested | without light | Flasks taken | Health lost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 100 | 100 % | 100 | 0.0 | 0.0 | 270 | 17 | 10 | 0 | 4.0 | 7 |
| 2 | 100 | 100 % | 85 | 1.2 | 0.6 | 255 | 16 | 8 | 0 | 4.0 | 5 |
| 3 | 100 | 99 % | 80 | 1.7 | 1.1 | 249 | 25 | 11 | 3 | 3.9 | 13 |
| 4 | 100 | 99 % | 77 | 2.3 | 1.8 | 262 | 32 | 13 | 6 | 4.0 | 22 |
| 5 | 100 | 98 % | 70 | 2.7 | 2.3 | 232 | 60 | 13 | 7 | 3.5 | 31 |
| 6 | 99 | 90 % | 49 | 3.3 | 3.2 | 235 | 62 | 12 | 14 | 4.3 | 30 |
| 7 | 98 | 91 % | 56 | 3.6 | 3.4 | 246 | 78 | 12 | 17 | 4.3 | 33 |
| 8 | 97 | 92 % | 53 | 4.1 | 3.8 | 238 | 69 | 21 | 12 | 4.2 | 42 |
| 9 | 96 | 92 % | 49 | 4.4 | 4.1 | 268 | 86 | 21 | 34 | 4.2 | 44 |
| 10 | 95 | 91 % | 38 | 4.7 | 4.3 | 197 | 102 | 15 | 46 | 3.7 | 79 |

### Floor by floor: average

| Floor | Came there | Health | Oil | Weapon | Armour | Turns walked | fought | rested | without light | Flasks taken | Health lost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 100 | 100 % | 100 | 0.0 | 0.0 | 253 | 15 | 8 | 0 | 3.9 | 6 |
| 2 | 100 | 100 % | 89 | 1.2 | 0.6 | 228 | 16 | 6 | 0 | 3.5 | 7 |
| 3 | 100 | 99 % | 82 | 1.6 | 1.0 | 230 | 21 | 9 | 4 | 3.5 | 17 |
| 4 | 99 | 95 % | 78 | 2.3 | 1.7 | 242 | 26 | 14 | 6 | 3.4 | 26 |
| 5 | 97 | 95 % | 60 | 2.6 | 2.2 | 225 | 45 | 10 | 11 | 3.1 | 40 |
| 6 | 92 | 84 % | 44 | 3.3 | 3.1 | 220 | 46 | 10 | 16 | 3.7 | 36 |
| 7 | 88 | 85 % | 49 | 3.6 | 3.3 | 235 | 51 | 9 | 19 | 4.1 | 39 |
| 8 | 82 | 88 % | 61 | 4.2 | 3.8 | 250 | 57 | 14 | 13 | 4.4 | 48 |
| 9 | 80 | 87 % | 65 | 4.5 | 4.1 | 231 | 68 | 21 | 12 | 4.1 | 53 |
| 10 | 70 | 91 % | 58 | 4.7 | 4.5 | 215 | 73 | 8 | 22 | 3.8 | 76 |

### Floor by floor: novice

| Floor | Came there | Health | Oil | Weapon | Armour | Turns walked | fought | rested | without light | Flasks taken | Health lost |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | 100 | 100 % | 100 | 0.0 | 0.0 | 214 | 13 | 7 | 0 | 3.5 | 6 |
| 2 | 100 | 99 % | 87 | 1.0 | 0.6 | 185 | 13 | 5 | 1 | 2.8 | 8 |
| 3 | 100 | 98 % | 76 | 1.6 | 0.9 | 193 | 18 | 5 | 6 | 2.9 | 17 |
| 4 | 98 | 91 % | 73 | 2.1 | 1.4 | 189 | 24 | 4 | 10 | 2.8 | 28 |
| 5 | 87 | 84 % | 65 | 2.5 | 1.9 | 207 | 43 | 7 | 14 | 2.7 | 47 |
| 6 | 69 | 73 % | 45 | 3.3 | 3.0 | 196 | 44 | 6 | 17 | 3.4 | 40 |
| 7 | 53 | 82 % | 49 | 3.7 | 3.3 | 223 | 38 | 5 | 21 | 3.4 | 39 |
| 8 | 44 | 84 % | 50 | 4.3 | 3.9 | 190 | 49 | 8 | 15 | 3.5 | 50 |
| 9 | 34 | 75 % | 54 | 4.6 | 4.1 | 190 | 48 | 7 | 12 | 3.6 | 44 |
| 10 | 24 | 83 % | 52 | 4.8 | 4.6 | 135 | 45 | 6 | 22 | 2.3 | 60 |

### Bolts

| Player | Bolts a run | from somebody not to be seen |
| --- | --- | --- |
| expert | 17.3 | 0% |
| average | 15.1 | 0% |
| novice | 7.7 | 0% |

### Trophies

How many runs win each, and after how many turns in the middle.

| Player | Going down | Deeper still | Warden felled | Out of the dark | Too good to be true |
| --- | --- | --- | --- | --- | --- |
| expert | 100% (296) | 100% (1,166) | 98% (1,334) | 72% (3,130) | 100% (781) |
| average | 100% (282) | 97% (1,076) | 87% (1,211) | 46% (2,973) | 97% (719) |
| novice | 100% (244) | 87% (840) | 64% (1,048) | 8% (2,537) | 89% (670) |

## From a novice (0) to an expert (1)

| Skill | Deepest floor | Out alive | Turns | Score |
| --- | --- | --- | --- | --- |
| 0.0 | 7.1 | 8% | 1,516 | 5,722 / 10,749 / 17,718 |
| 0.25 | 8.4 | 30% | 2,323 | 7,512 / 15,853 / 19,963 |
| 0.5 | 9.5 | 58% | 2,836 | 11,576 / 18,498 / 20,052 |
| 0.75 | 9.6 | 63% | 2,968 | 12,938 / 18,622 / 20,418 |
| 1.0 | 9.8 | 72% | 3,125 | 16,963 / 19,269 / 20,238 |

## Ways to play

| Player | Way | Deepest floor | Out alive | Turns | without light | Score | for imps |
| --- | --- | --- | --- | --- | --- | --- | --- |
| expert | as they do | 9.8 | 72% | 3,160 | 135 | 17,092 / 19,326 / 20,213 | 0% |
| expert | dives | 8.9 | 47% | 1,635 | 118 | 7,015 / 15,610 / 17,927 | 0% |
| expert | never rests | 9.7 | 67% | 3,038 | 118 | 15,599 / 18,968 / 20,350 | 0% |
| expert | rests until well | 9.4 | 58% | 3,254 | 373 | 11,397 / 17,782 / 19,557 | 0% |
| expert | tries no potion | 8.9 | 32% | 2,838 | 123 | 9,607 / 16,526 / 19,841 | 0% |
| expert | tries every potion | 9.8 | 70% | 3,160 | 139 | 17,104 / 19,094 / 20,164 | 0% |
| expert | leaves the priest to its imps | 9.7 | 70% | 3,224 | 310 | 16,277 / 18,638 / 20,161 | 0% |
| novice | as they do | 7.4 | 8% | 1,597 | 69 | 6,308 / 11,789 / 17,774 | 0% |
| novice | dives | 6.5 | 0% | 798 | 29 | 5,003 / 8,323 / 14,965 | 0% |
| novice | never rests | 7.4 | 8% | 1,618 | 63 | 6,308 / 12,145 / 17,758 | 0% |
| novice | rests until well | 6.5 | 8% | 1,554 | 236 | 5,290 / 9,426 / 16,407 | 0% |
| novice | tries no potion | 6.1 | 5% | 1,246 | 53 | 5,333 / 7,547 / 14,646 | 0% |
| novice | tries every potion | 8.9 | 30% | 2,163 | 82 | 9,541 / 16,218 / 19,798 | 0% |
| novice | leaves the priest to its imps | 7.5 | 7% | 1,978 | 180 | 6,308 / 12,741 / 17,150 | 0% |

## The bosses

Of those who woke them.

| Player | Fights | Boss | Came there | Woke it | Felled | Got past | Ended there | Turns | Health | Out alive | Score |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| expert | when able | Warden | 100 | 98% | 100% | 0% | 0% | 12 | 9 | 72% | 16,963 / 19,269 / 20,238 |
| expert | when able | Lantern Eater | 95 | 89% | 72% | 12% | 16% | 22 | 33 | 72% | 16,963 / 19,269 / 20,238 |
| expert | always | Warden | 100 | 98% | 100% | 0% | 0% | 12 | 9 | 72% | 17,107 / 19,269 / 20,313 |
| expert | always | Lantern Eater | 95 | 89% | 73% | 9% | 18% | 22 | 33 | 72% | 17,107 / 19,269 / 20,313 |
| expert | never | Warden | 100 | 98% | 37% | 63% | 0% | 8 | 12 | 86% | 16,283 / 17,848 / 19,099 |
| expert | never | Lantern Eater | 94 | 91% | 26% | 70% | 5% | 18 | 27 | 86% | 16,283 / 17,848 / 19,099 |
| average | when able | Warden | 97 | 94% | 96% | 1% | 3% | 12 | 13 | 46% | 9,789 / 17,806 / 20,149 |
| average | when able | Lantern Eater | 70 | 90% | 65% | 5% | 30% | 17 | 33 | 46% | 9,789 / 17,806 / 20,149 |
| average | always | Warden | 97 | 95% | 96% | 1% | 3% | 12 | 13 | 47% | 9,789 / 17,815 / 20,149 |
| average | always | Lantern Eater | 71 | 90% | 64% | 6% | 30% | 17 | 31 | 47% | 9,789 / 17,815 / 20,149 |
| average | never | Warden | 97 | 94% | 29% | 70% | 1% | 11 | 14 | 60% | 9,421 / 16,904 / 18,702 |
| average | never | Lantern Eater | 71 | 92% | 15% | 71% | 14% | 14 | 20 | 60% | 9,421 / 16,904 / 18,702 |
| novice | when able | Warden | 87 | 89% | 83% | 0% | 17% | 12 | 17 | 8% | 5,722 / 10,749 / 17,718 |
| novice | when able | Lantern Eater | 24 | 79% | 42% | 0% | 58% | 12 | 26 | 8% | 5,722 / 10,749 / 17,718 |
| novice | always | Warden | 87 | 89% | 83% | 0% | 17% | 12 | 17 | 8% | 5,722 / 10,749 / 17,718 |
| novice | always | Lantern Eater | 24 | 79% | 42% | 0% | 58% | 12 | 26 | 8% | 5,722 / 10,749 / 17,718 |
| novice | never | Warden | 87 | 89% | 25% | 66% | 9% | 11 | 16 | 15% | 5,722 / 10,750 / 16,626 |
| novice | never | Lantern Eater | 27 | 70% | 11% | 68% | 21% | 16 | 22 | 15% | 5,722 / 10,750 / 16,626 |

## What a floor costs in light

Floors with nobody on them. A flask burns for 80 turns.

| Floor | Flasks there | Turns to see it, bright | with half the light | Flasks taken then | worth, in turns |
| --- | --- | --- | --- | --- | --- |
| 1 | 4.0 | 199 / 271 / 342 | 151 / 222 / 340 | 3.8 | 304 |
| 2 | 4.0 | 188 / 250 / 312 | 145 / 197 / 261 | 3.6 | 288 |
| 3 | 4.0 | 234 / 294 / 323 | 191 / 261 / 337 | 3.9 | 310 |
| 4 | 4.0 | 213 / 286 / 333 | 221 / 287 / 421 | 3.8 | 304 |
| 5 | 4.0 | 230 / 291 / 336 | 131 / 191 / 278 | 3.2 | 256 |
| 6 | 5.0 | 196 / 274 / 335 | 172 / 220 / 320 | 4.6 | 365 |
| 7 | 5.0 | 214 / 265 / 350 | 151 / 192 / 246 | 4.2 | 336 |
| 8 | 5.0 | 225 / 272 / 341 | 160 / 259 / 327 | 4.2 | 336 |
| 9 | 5.0 | 175 / 292 / 331 | 193 / 269 / 378 | 4.3 | 342 |
| 10 | 5.0 | 209 / 257 / 313 | 148 / 237 / 288 | 4.6 | 371 |

## Daily challenges

Twelve days, each met by several average players.

| Players a day | Average floor, worst to best day | Between days | Within a day |
| --- | --- | --- | --- |
| 12 | 8.1 to 10.0 | 0.6 | 1.3 |
