# Word Rescue remake

Phases 1 to 4 (Direction, Rebuild, Feel, Interface) are approved; **phase 5 (Playtest) is
ready for final review** (see [Playtest](#phase-5-playtest) at the end). This is the fifth
remake on the Arcadium engine, after [Neon Highway](neon-highway.md),
[Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md) and
[Spectre Hunter](spectre-hunter.md). See [ENGINE.md](../ENGINE.md) for how every
remake runs.

![Target frame: an Animals word, rendered by the engine](media/word-rescue-target.jpg)

The target frame is rendered by the engine from code. It runs in a window with
`python tools/demos/word_rescue_target.py`, and you can already play with it:

- Type a letter, or click its key, to guess it. Backspace starts the word again.
- Left and Right turn to another place, 1 to 5 change the explorer's mood, and
  Tab hides the HUD.
- `--look space`, `food`, `nature`, `home` or `travel` opens at another place.
- `--look cast` lines up the explorer's five moods, the balloons, and every state
  of a tile and a key.

The mood board below collects the six places and their palettes, the typewriter,
the cast, the materials and today's version for comparison
(`tools/demos/word_rescue_moodboard.py` builds it).

![Mood board](media/word-rescue-moodboard.jpg)

## The pitch

It is dusk in a quiet study. A pop-up book stands open under a brass lamp, and
out of its page hangs a little wooden explorer, held up by six balloons. Beside
the book is an old green typewriter, and it wants a word. Every right letter turns
a wooden tile round on the carriage. Every wrong one pops a balloon.

Today's Word Rescue is a flat panel with the explorer beside an on-screen
keyboard. The remake keeps the puzzle exactly and turns the whole screen into
things on a desk: the picture is a book, the keyboard is a machine, and the word
is made of wood.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A page for every word | The word's subject opens its own pop-up page, so the picture is part of the clue: a savannah for Animals, a harbour for Travel. |
| Toys you could touch | Everything is made of something: cut card, painted wood, rubber, ivory, enamel, brass. One warm lamp lights it all and gives it real shadows. |
| The keyboard is the desk | The typewriter is the interface. Its keys sit where you click them, and the letters you have tried show on the keys themselves. |
| Same puzzle, real world | The words, rules, scoring and difficulty are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

This was the plan for phases 1 to 4. The [Playtest](#phase-5-playtest) then changed the
words, how a run gets harder, and the hints, in both windows.

- **Words:** all 1,032 in six subjects, four to ten letters long, and the way they
  get harder as you go.
- **Rules:**
  - six wrong guesses for each word at first, then five, then four;
  - three lives, one lost with each word you fail; a word without a miss wins one
    back;
  - two hints for each word, 40 points each.
- **Scoring:** balloons kept, the word's length, the level, a clean word and the
  streak all count as they do now.
- **Modes:** Mixed, one for each subject, and the daily challenge.
- **Progress:** scores, the four trophies and saves.
- **Controls:** keyboard, mouse, gamepad and touch.

## Scale and camera

- **Scale:** one unit is 100 pixels of the classic window at the explorer's depth,
  so the two layouts can be compared directly.
- **Camera:** level, 14 units away, and 4.5 above the middle of the picture, with
  its lens shifted down.
  - You look down onto the desk and the keys, but everything upright stays upright,
    like a photograph of a building taken with a shift lens.
  - The explorer's plane maps straight onto the screen.
- **Screen shapes:** the whole layout always fits. A wider screen sees more of the
  study on both sides, and a taller one sees more above and below. The demo was
  checked at 4:3, 16:9, 21:9 and 32:9.
- **Post:** filmic tone mapping, a soft bloom on lamps and glowing paper, a
  vignette, and a small grade for each page.

## The six places

Each is a page of the book: a printed back page, a printed floor, and four to six
sheets of card standing between them.

| Subject | Place | What stands on the page |
|---|---|---|
| Animals | The savannah | A giraffe, an elephant and her calf, acacias and dunes against a low sun |
| Space | The moon | A rocket, a lander and a flag on lilac craters, with the Earth and a ringed planet above |
| Food | The picnic | A three-tier cake, an ice cream, cupcakes, strawberries and watermelon on a checked cloth |
| Nature | The mountain wood | Pines, peaks and a waterfall, a fox and toadstools |
| Home | The fireside | An armchair, a lit grate, a sleeping cat, and a moonlit window |
| Travel | The harbour | A tall ship, a lighthouse, waves, a suitcase and a coil of rope on the quay |

- **Real cut paper.** Every shape is a sheet of card with thickness and a white cut
  edge, glued up in layers, so it throws a small shadow on the one behind it.
- **Each page has its own light.** The lamp changes colour and strength a little,
  and the fire, the lighthouse and the lander's windows give light of their own.
- **The middle stays clear.** Nothing on any page stands where the explorer hangs or
  where the net is. A test measures it.
- **The page never says more than today's game does.** The subject is already shown
  as text for every word.

## The explorer, the balloons and the net

- **The explorer** is a painted wooden toy: a wide straw hat with a gold badge, a
  red scarf, a teal shirt, crossed straps, a rucksack with a bedroll, and brown
  boots.
  - It hangs by both hands, from two ropes that meet at the balloons' knot.
  - Five moods, as today: neutral, worried, scared, happy and dizzy. Each has its
    own eyes, brows and mouth, and the legs kick when it is scared.
- **The balloons** keep their six colours and places. They are glossy, so the lamp
  and the window show in them. They never touch each other, which a test checks.
- **Height is the tension.** With each balloon lost the explorer hangs lower, until
  the boots reach the net with one balloon left.
- **The net** is woven from string between four striped posts. It can sag as deep as
  a landing needs without touching the floor.

## The typewriter

| Part | What it does |
|---|---|
| Keys | 26 round ivory keys in chrome rings, in three rows, laid out as the classic keyboard is |
| A right letter | The key turns green and gains a tick |
| A wrong letter | The key stays down, goes dark and gets a red strike |
| Hint key | A wide amber key with a light bulb and two lamps, one for each hint left; dark when both are spent |
| Carriage | The word stands on it in wooden tiles |
| A hidden letter | A walnut back with a gilt star |
| A found letter | The tile turns round: a maple face with a dark letter and a green bar |
| Paper | The subject and the number of letters, typed at the top |

- **Never colour alone.** Right, wrong and unused keys differ in shape and height as
  well as colour, and so do hidden and found tiles.
- **Clicks land where you see them.** Each key's click area is worked out from its
  place in 3D through the camera. Every key's area holds the whole key, and none
  overlap. The smallest is 61 x 66 of the classic window's pixels, a little larger
  than today's 58 x 62.
- **Long words fit.** Ten tiles stand on the carriage with room to turn, and the
  widest letters are drawn slightly smaller so they stay on their tile.

## Interface

The target frame shows a first HUD in the launcher's style, on the dark strip above
the book:

- **left:** lives, words found and the streak;
- **middle:** the score;
- **right:** the level, and what this word is worth as it stands.

Everything else is on the desk: the balloons left, the letters tried, the hints left
and the subject. This was a sketch: [phase 4](#phase-4-interface) designed the HUD, the
start and end panels and the launcher's cover.

## Assets

Everything is made in code:

- six pages: their outlines, printed papers with nine kinds of pattern, back pages
  and floors;
- the explorer, balloons, net, typewriter, tiles, lamp and desk;
- the letters on the keys, tiles and paper, painted from the project's own typeface;
- the study behind the desk, painted out of focus, and the light it casts.

No asset needs a licence.

## Engine work

- **Done for this phase:**
  - a lens shift for cameras (`Camera.shift`);
  - flat shapes cut from an outline, with thickness and a soft edge
    (`mesh.triangulate`, `mesh.extrude`);
  - round rods bent along a path, open or closed (`mesh.sweep`);
  - text painted into a picture without a window (`FontData.paint`);
  - posable figures (`engine/figure.py`), moved out of Spectre Hunter for every game
    to use.
- **Needed in Rebuild:**
  - the game's state driving the scene: guesses, hints, wins, falls and the next
    word;
  - pages that fold flat and stand up as they turn. The layers can already fold;
  - pages cut ahead of time on a background thread. One takes 0.3 to 0.7 seconds here,
    which would be a visible pause;
  - confetti, popped balloons and score marks in 3D.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for
the first four remakes. The heaviest of the six places takes about 155 draws, 120
more into one shadow map, and at most three point lights. Most of the draws are the
letters on the keys and tiles, which can be joined into a few if they turn out to
matter. No real GPU has run it yet.

## What the Rebuild phase must deliver

- **Playable:** every mode end to end on the engine, with daily challenges, trophies
  and saves.
- **Matches the target:** the six places look like their mood-board frames.
- **Every key answers:** keyboard, mouse, touch and gamepad all reach every key and
  the hint, at any window size.
- **Same balance:** the rules and numbers are unchanged. The tests that play the game
  still pass, and new tests pin the click areas.
- **No stalls:** turning to a new page never pauses the game.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The six places at different moments, a page turning and standing up, a key chosen with the arrows, and the results, played in the engine window](media/word-rescue-rebuild.jpg)

The game now runs on the engine in the engine window, from the first word to the
results:

- the six pages from the Direction phase, one for each word's subject;
- the explorer, whose height, mood and balloons follow the word;
- the typewriter as the real keyboard, for clicks, taps, typing, arrows and gamepad;
- the leaf that turns between words;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps the flat panel. Both windows run the
same game logic, so words, scores, trophies, saves and daily challenges are shared.

### From one word to the next

| Moment | What you see |
|---|---|
| A right letter | Its key turns green with a tick, and each of its tiles turns round |
| A wrong letter | Its key stays down with a strike. A balloon swells and bursts into scraps, and the explorer drops a step |
| A hint | The amber key goes down, one of its lamps goes out, and the tile turns in a little shower of light |
| The word found | Confetti over the desk and the points on the paper. The explorer flies up and out of the picture |
| A life lost | The explorer lands in the net, which sags and springs, and sits there dizzy. The letters you missed turn round in red, then new balloons lift it away |
| The next word | The page folds flat, a leaf swings over, and the next place stands up a layer at a time. The tiles are shuffled face down |

- **You never wait for a page.** The next word can be typed as soon as it is dealt,
  about 1.2 seconds before its page is standing. If a page isn't ready, only the leaf
  waits.
- **The tiles never give anything away.** The old word is face down before the new
  letters are put on.
- **Reduced motion:** the next place is simply there. No leaf, no flight, no tilt.

### Clicks land where you see them

- **One layout:** the keys' click areas are worked out from the typewriter in 3D, and
  the pointer is taken back through the same camera. A test checks every key and the
  hint on 4:3, 16:9, 21:9 and 32:9 windows.
- **Arrows and gamepad** put a bright ring round the chosen key. The pointer puts a
  softer one round the key it is over. Touch leaves no ring behind.

### Loading

- **The desk and the first page** are made on a background thread behind a short
  "Opening the book" picture. That took 2 seconds on the development machine. The first
  word starts when they are there.
- **The other pages** follow in the background, in about 10 seconds. They go to the
  graphics card while the picture is still, when a longer frame doesn't show.
- **The study behind the desk** now paints in about half the time, and looks the same.

### What changed in the game logic

No rule or number changed. One fault was mended in both windows:

- **Daily challenges now deal everyone the same words.** The confetti after a word
  drew on the same chance as the next word, so two players could get different words
  from the second one on. Each word, and each hint, now comes from its own number.

In `game.py`, these depend on the window:

- **Pointer and keys:** the engine window uses the typewriter's areas.
- **Waiting:** nothing moves while the desk is still being laid.

New tests, in `tests/test_word_rescue_3d.py`:

- the click areas on four window shapes, and a real click, tap, key press and hint;
- the arrows reaching every key and the hint;
- the page turn: the explorer out of the way first, the next word playable meanwhile,
  and a page that isn't ready;
- the tiles showing the word, and only what was found;
- the explorer lower with each balloon, never through the floor, and the net never
  touching it;
- the same words from the same seed, however the words before were played;
- effects that never touch the game's chance, reduced motion, loading on a thread, and
  a run played to its results.

### Engine work

- **`engine/fx3d.py`** gained `tumble` (many small things, each turned its own way) and
  `hoop` (a soft flat ring), moved out of Spectre Hunter for every game to use.

### Performance

- **CPU work:** about 3 ms of Python a frame on the development machine, HUD included,
  and under 9 ms at worst. Turning a page costs no more than that. In the first ten
  seconds, while the rest of the book is being cut on the other thread, the longest
  frame took 25 ms.
- **Draws:** up to about 160 things in view.
- **Not yet measured on real hardware.** The development machine has no GPU, so the
  60 fps target still has to be checked on a real one; LOCAL_TESTING.md has the steps.

### Left for later phases

- **Playtest:** how hard the words are, how long a run lasts, and how soon they repeat.

## Phase 3: Feel

![Eight moments: a letter struck, one flying off to burst a balloon, the burst, a hint on its way to its tile, the last balloon, the hat thrown up by the net, a word solved, and the leaf and the paper changing](media/word-rescue-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/word_rescue/sound.py`). It is
tuned to the key of the game's music.

- **Six places, six airs.** Each fades into the next as the page turns:

  | Place | All the time | Now and then, far off |
  |---|---|---|
  | Animals | Warm wind over dry grass, insects in it | An elephant, a hoopoe |
  | Space | A low hum, and light that nearly rings | Mission control, a falling star |
  | Food | A summer afternoon and a bee going round | Two glasses, a bottle opened |
  | Nature | Water over stones, leaves above it | A cuckoo, a woodpecker |
  | Home | A fire, and the clock on the mantel | The cat's purr, the clock striking |
  | Travel | Small waves on a quay, a ship on her ropes | A gull, a ship's horn |

- **The typewriter:** every key strikes, no two quite alike, and one that isn't in the
  word lands with a dull clunk. A tile knocks as it comes round, a note higher for each
  letter found. A solved word runs up the keys and rings the typewriter's bell, and the
  carriage runs back for the next one.
- **Paper:** the scenery folds flat card by card, the leaf goes over and slaps down,
  and the next place springs open.
- **Balloons:** they squeak just before they burst, and the ropes creak as they take
  the weight. With one left, a heart beats until the word is over.
- **The fall:** a slide whistle, a thump and a twang from the net, the hat landing, and
  three notes for the life.

### The explorer

- **It watches.** Its head turns to the tile that comes round, the balloon that bursts,
  and the key you are about to press. It blinks.
- **It reacts:** a smile at a letter found, eyes shut and legs pulled up at a bang,
  beads of sweat on the last balloon.
- **A word solved:** it twirls, then takes a hand off its rope and waves.
- **The fall:** its hat stays behind in the air. The net squashes it, throws the hat up,
  and the hat comes down where it belongs.

### The balloons, the typewriter and the pages

- **A burst** jerks the explorer, blows the other balloons aside, and leaves a string to
  fall. Each balloon lost still lowers the explorer, the last ones most.
- **Type bars** swing up from the basket and strike the paper. The carriage steps along
  with each letter and runs back for the next word.
- **The paper** changes with every word: the old sheet is whisked away and the next one
  rolls in.
- **Tiles** swing a little past their letter and back. They rattle at a wrong letter,
  and a solved word jumps, one letter after another.
- **The pages are alive:** trees and reeds sway, the ship rides at her moorings, the cat
  breathes, the fire flickers, the lighthouse turns. A butterfly, a bee or two gulls fly
  over four of the pages, and a star falls in space. A burst or a fall makes the whole
  page quiver.

### Camera

- **Endings:** it leans in by 3% on a rescue and 4% on a fall.
- **Knocks:** the net and the leaf coming down knock it; a burst only nudges it.
- **Never while you type:** it is back, to within a few pixels, before a letter counts
  again, so a click lands where it is aimed. A test holds it to that.
- **Reduced motion:** no knocks and no leaning in. The explorer, the balloons, the pages
  and the paper hold still too. Tiles still turn over, and sparks still fly.

### Effects in the 3D world

`games/word_rescue/effects3d.py` and `life3d.py`.

| Moment | Effect |
|---|---|
| A letter found | A green spark flies from its key to each of its tiles, which glint as they come round |
| A letter that isn't there | A red spark flies from its key to the balloon it bursts, and the key puffs |
| A balloon bursting | Scraps of its rubber, a ring and a flash in its colour |
| A hint | The bulb lights, and a golden spark carries the letter to its tile |
| The last balloon | Beads of sweat |
| The net | Dust, and a little more where the hat lands |
| A word solved | Confetti over the book and the typewriter and a golden light; without a wrong letter, two rings and a shower of sparks as well |
| A life won back | A pink spark flies up to the hearts |
| The leaf lying down | Dust from its edges |
| The air of each page | Seeds, stars, crumbs, pollen and spray, embers, the sun on the waves |

The Particles setting thins all of this. The sparks that fly from the keys, the rings
and the flashes stay, because they tell you what happened.

### Gamepad rumble

- **Typing:** a tick for a letter found, a duller one for a wrong one, a faint one for a
  key already used.
- **The world:** a bang for a balloon, a thud for the net, a long soft one for a word
  solved, a short one for a hint, and taps for the leaf and the hat landing.

### Two faults mended

- **The explorer had a bald patch** between its hair and its fringe. The hat always hid
  it until now.
- **Loops no longer hold the game up.** All seven take about a second to make on the
  development machine. They are now made on a background thread, the first place first,
  and each stays silent until it is ready.

### Fairness

No rule or number changed. Sound, rumble, camera and effects use their own random
numbers, so a daily challenge deals the same words in both windows. Tests check it.

### Performance

- **CPU work:** about half a millisecond more a frame than the Rebuild, on the
  development machine.
- **Draws:** up to about 170 things in view.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested for seams,
  level and offset, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/word_rescue_shots.py --feel` stages
the moments above and saves the sheet at the top of this section.

## Phase 4: Interface

![Fourteen moments: the start panel for keyboard, gamepad and touch, what a mistake costs, a hint about the hints, a life lost and one won back, a word's points adding up and flying to the score, a new level, two thumbs typing at once, a new best, the end of a run and the results](media/word-rescue-interface.jpg)

### The HUD moves

`games/word_rescue/hud3d.py`:

- **Hearts:** a lost heart breaks in two and falls away. One won back pops in as the
  pink spark from the book reaches it. The last one beats.
- **The streak** has a flame from two words on. When it breaks, the number falls.
- **A word's points add up on the paper** above its letters: the word, the balloons
  left, no misses, the streak, the level, and what hints cost. The total then flies to
  the score, which counts up to it.
- **The score** shows how far your best is with a thin bar, and turns gold with "New
  best" as you pass it.
- **What this word is worth** falls as you make mistakes, with the cost in red under it.
- **The level** has a line of six parts that fills as you go. A new level is announced
  on its first page, with what changes: "Steady. Five balloons a word from here on".
- **Hints:** four things are explained when they matter, twice at most in all: the hint
  key, the vowels, winning back a life, and typing with both thumbs (since the Playtest
  also how to get a hint back). A hint shows the
  key for the device in use.
- **The hint key** says why it won't help: "No hints left: save a word without one", or that the
  last letter is yours to find. Its lamps now go out with the key.

### Two thumbs

- **Every finger types.** Until now only the first finger on a touch screen counted, so
  a second thumb was ignored while the first was down. This works in both windows.
- **A ring** shows round each finger, because the finger hides the key.
- **A pause button** appears at the top right on a touch screen, which has no Esc key.

### Start and end

- **Start panel:** the subject, what to do, and the controls for the device in use, at
  the foot of the page; the prompt is under the keys. It goes with the first letter.
- **A word lost:** the title is how near it was, with one line on how to do better, and
  the lives left.
- **The end of a run** adds the words you saved, the latest first, with a gold star on
  each one saved without a wrong letter.

| How it ended | Title |
|---|---|
| One letter still hidden | One letter short |
| Two | So close |
| More, with a life left | Out of balloons |
| More, on the last life | Out of lives |

| What would have helped | Tip |
|---|---|
| Hints left unused | You still had two hints. |
| A vowel still hidden | Try the vowels first. |
| A rare letter still hidden | It hid a rare letter: Z. |
| One common letter hidden | Picture the whole word before the last letter. |
| Anything else | Start with E, A, R, I, O and T. |

### Results

In both windows:

- The title and the tip come from how the last word was lost, with the word itself.
- The numbers are words, perfect words, best streak and the longest word, now the word
  and not just its length.

In the engine window a press goes on to the results after about a second.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the
game: the explorer over the Animals page with a giraffe beside it, and GIRA★★E on the
paper (`arcadium/assets/covers/word_rescue.jpg`, credited in `assets/CREDITS.md`).
Without the file, the old drawing comes back.

### Reduced motion

The panels appear without sliding, the points do not fly, the score shows at once, and
the last heart does not beat.

### Fairness

The rules and the points are unchanged: a test checks that the parts shown always add
up to what the word pays. The end of a run stays on screen 0.8 seconds longer before
the results, in the engine window. The HUD never uses the game's random numbers.

### Performance

The HUD's share of a frame on the development machine, in Python:

| Moment | A frame |
|---|---|
| Playing | 0.5 ms |
| Points adding up | 0.7 ms |
| The start panel | 0.9 ms |
| The end of a run, with its words | 1.0 ms |

### Not verified here

- **Touch:** two fingers at once are tested with made-up touches, not on a touch screen.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/word_rescue_shots.py --interface`
stages each moment above and saves the sheet at the top of this section; `--cover`
renders the cover again.

## Phase 5: Playtest

![How often a word is saved as a run goes on, before and after, and three moments: a first word with its first letter given, a lost word, and the tip about getting a hint back](media/word-rescue-playtest.jpg)

### How it was measured

`tools/word_rescue_playtest.py` plays the real game on every core, in about four minutes.
The full tables are in [word-rescue-playtest.md](word-rescue-playtest.md).

Three made-up players guess as people do: they think of words that fit the letters
showing, and until one comes to mind they try letters that often stand beside them.

| Player | Thinks of a word when this much of it shows | Knows a less common word | Thinks for |
|---|---|---|---|
| Expert | 38 % | 97 times in 100 | 1.2 s |
| Average | 52 % | 80 | 2.2 s |
| Novice | 68 % | 50 | 3.5 s |

They answered five questions:

- **How hard is each word**, and does the game's own order agree?
- **How long is a run**, and where does it get hard? 168 runs for each player.
- **What are hints worth?** Never asked for, asked for when stuck, or always at once.
- **How soon do words come back?** Run after run by the same player.
- **Is a daily the same for everyone?** Three players a daily, one of them with earlier
  runs behind it.

### What it found, and what changed

Everything here changed in both windows.

1. **Two hints for every word could be used up every time, for nothing.** An expert who did
   saved 342 words in a run and scored ten times as much, and four runs in ten were still
   going after an hour.
   - **Change:** you carry two hints for the whole run. A word saved without one brings one
     back, and its lamp lights up again.
   - **Result:** asking for every hint is worth no more than asking when stuck, and every run
     ends.
2. **The first words were too hard for a new player**, who saved about half of them.
   - **Change:** the first two words show their first letter, and so does the word after a
     lost one. The easiest words come first.
   - **Result:** 72 % of the first words saved, and about twice as many words in a run.
3. **A run stopped getting harder after 17 words.** An expert went on saving nine words in
   ten for ever.
   - **Change:** it now gets harder all the way to the 60th word. Five balloons come with
     "Steady", after 12 words, and four with "Hard", after 30. They used to come after 5 and
     10, on top of the harder words.
   - **Result:** see the picture above.
4. **The game's idea of a hard word was off.** It counted rare letters, so ZEBRA came late,
   though its Z gives it away, and URCHIN and TRAILHEAD came early.
   - **Change:** a word is harder if its letters tell you little, if it is short, and if it
     is one of 146 that come to mind less easily.
   - **Result:** the order agrees better with what the players found hard: 0.53 → 0.68 for
     the expert, 0.62 → 0.80 for the average player and 0.68 → 0.88 for the novice, where 1
     would be perfect.
5. **Words came back too soon.** An average player on one subject had met four words in ten
   in the last five runs.
   - **Change:** 1,431 words instead of 1,032, at least 228 in each subject. The game
     remembers the last 500 you met and deals the others first.
   - **Result:** fewer than one in ten for the average player and the novice, and none in
     Mixed. An expert still sees most of a subject again within five runs, because five long
     runs go through all of it.
6. **Dailies drifted apart again.** Losing a word moved every later word along: the players
   had the same word in only half of the places.
   - **Change:** each word belongs to its place in the run. A lost word gets a stand-in from
     words kept apart, a little easier, and the next one waits its turn. What you met before
     doesn't count in a daily.
   - **Result:** the same word in all 174 places compared.

### Difficulty

Before and after, over every subject:

| | Expert | Average | Novice |
|---|---|---|---|
| Words saved in a run (the middle one) | 58 → 37 | 12 → 19 | 3 → 5.5 |
| The best run | 400 → 64 | 22 → 39 | 7 → 17 |
| Length of a run | 9 → 7 min | 5 → 7 min | 4 → 5 min |
| Score (the middle one) | 16,250 → 11,580 | 2,750 → 4,920 | 530 → 1,120 |
| Runs without a single word | none | none | 11 → 0 of 168 |

- **Old best scores stay.** One made by asking for every hint can be out of reach now.
- **What the players share with the game:** which words are less common is one list, used by
  the players and by the game's order. It was checked against how often words appear in
  print, but part of the agreement in point 4 comes from it.
- **Not modelled:** the picture as a clue, tiredness, and the fun of it. People have to
  judge those.

### Found in review

An independent review of the code found two faults, both fixed:

- in a daily, the stand-in for a lost word could differ, depending on earlier losses. Now it
  is the same for everyone who hasn't already had that word;
- after more than 200 words of one subject in a run, a word could come twice in a row. Now
  those dealt longest ago come back first.

It also found that the tool gave its players too little time on a word that starts with a
letter showing. The tables were measured again after all three fixes.

### Frame cost

On the development machine, Python's share of a frame:

| | A frame (one in twenty takes longer than) |
|---|---|
| Playing | 4.0 ms (5.1 ms) |
| A word solved and the page turning | 4.0 ms (5.5 ms) |
| Game logic alone | 0.02 ms |
| Choosing a word | 0.2 ms, once a word |

It is the same as before this phase, measured on the same machine. At 60 fps a frame has
16.7 ms. The development machine has no GPU, so 60 fps still has to be confirmed on real
hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Every mode playable end to end on the engine, with daily challenges, trophies and saves | Done; covered by tests, and the rules played through by the made-up players |
| The six places look like their mood-board frames | Done |
| Keyboard, mouse, touch and gamepad reach every key and the hint, at any window size | Done; touch and gamepad are tested with made-up input only |
| Same balance, with tests pinning the click areas | Done, with measured changes in both windows: the list above |
| Turning to a new page never pauses the game | Done on the development machine |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D20 to D24 |
