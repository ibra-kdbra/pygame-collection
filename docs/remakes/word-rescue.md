# Word Rescue remake

**Phase 1 (Direction) is ready for review.** This is the fifth remake on the
Arcadium engine, after [Neon Highway](neon-highway.md),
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
and the subject. This is a sketch for the Interface phase, which designs the HUD, the
start and end panels and the launcher cover.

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
