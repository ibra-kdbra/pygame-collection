# Paddle Duel remake

**All five phases are done:** Phase 1, Direction, [phase 2, Rebuild](#phase-2-rebuild),
[phase 3, Feel](#phase-3-feel), [phase 4, Interface](#phase-4-interface), and
[phase 5, Playtest](#phase-5-playtest). **Since then the picture and the feel were taken further, in
[phase 6, Lacquer and light](#phase-6-lacquer-and-light), which is ready for review.**
This is the thirteenth remake on the Arcadium engine. Before it came
[Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md), [Dune Runner](dune-runner.md),
[Spectre Hunter](spectre-hunter.md), [Word Rescue](word-rescue.md),
[Lantern Maze](lantern-maze.md), [Marble Garden](marble-garden.md),
[Skyline Stack](skyline-stack.md), [Tumble Block](tumble-block.md), [Neon Arena](neon-arena.md),
[Ember Depths](ember-depths.md) and [Astro Drift](astro-drift.md). See [ENGINE.md](../ENGINE.md)
for how every remake runs.

![Target frame: the ninth hit of a rally in the Salon, rendered by the engine](media/paddle-duel-target.jpg)

The target frame is rendered by the engine from code. The real game runs in it, with its own
rules and its own opponents, and `python tools/demos/paddle_duel_target.py` lets you play it:

- W and S, or the up and down arrows, move your paddle. Or use the mouse: it goes where you point.
- 1 to 4 change the room, and with it who you play. 4 is for two people: W and S against up and down.
- H lets your paddle play by itself, and takes it back.
- R starts again, and F1 hides the HUD.
- `--look garden`, `midnight`, `terrace`, `serve`, `long` or `goal` opens on another scene.
- `--look bellboy`, `croupier`, `maestro`, `cat`, `ball` or `tower` shows one of them from close by.
- `--look cast` puts all of them side by side.

The mood board below collects the four rooms and their palettes, the opponents, the materials
and today's version for comparison (`tools/demos/paddle_duel_moodboard.py` builds it).

![Mood board](media/paddle-duel-moodboard.jpg)

## The pitch

A grand hotel by the sea in the 1930s. In its rooms stand game tables that somebody built with
more love than sense: walnut and lacquer, inlaid with brass, with a ball of glass that has a light
in it. The hotel's clockwork staff will play against anyone who sits down. The better they are,
the later the hour and the higher the floor.

Today's Paddle Duel is two bars and a dot on a dark field. It plays well: the ball curves, the
opponents think, and rallies end before they get dull. All of that stays. The remake gives it a
table you would like to run your hand over, and somebody to beat.

## Pillars

| Pillar | What it means in the game |
|---|---|
| A table you want to touch | Everything is a real thing made of a real material: burl under clear lacquer, brass let into it, cream leather where a paddle meets the ball. The score, the serve and the shrinking paddles are parts of the table too. |
| The ball is the lamp | It lights the table as it goes, and its colour says how fast it is: amber, gold, white, and blue at the very end. It is the brightest thing on the table, always. |
| Somebody sits across | Your opponent has a face, a hand on the rod and eyes on the ball. You play against a person, not against the right edge of the screen. |
| Same rules, same scores | Sizes, speeds, spin, opponents, points and trophies are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:** first to seven, the serve, how the ball leaves a paddle, spin from a moving paddle,
  the ball getting faster with every hit, and paddles that shrink in a long rally.
- **Modes:** Vs CPU Easy, Vs CPU, Vs CPU Hard and 2 Players.
- **Opponents:** how fast each one reads a shot, how well it aims, and how it tires. (The
  [playtest](#phase-5-playtest) changed that later.)
- **Sizes:** what looks as big as the rules say also hits like that. Tests compare the court, the
  ball and both paddles with them, however far the paddles have shrunk.
- **Progress:** saves, high scores and the five trophies.
- **Controls:** keyboard, mouse, gamepad and touch.

Nothing in the rules (`game.py`, `cpu.py`) changed for this phase. The target scene plays by them.

## Scale and camera

- **Scale:** 400 of the game's pixels are one metre. That makes the court 2.8 by 1.35 m, about the
  size of a table for table tennis, and the ball 5 cm across.
- **Camera:** it looks down on the table at 47 degrees from a chair on the near side. The far
  edge of the court is 18% shorter than the near one. The [playtest](#phase-5-playtest) looked at
  what a steeper view would be worth.
- **The whole table is always in the picture,** with both troughs, on every shape of screen from
  32:9 to an upright 9:16. It never scrolls.
- **Your opponent has room at the right** on wide screens. In a 4:3 window you see part of
  them, and in an upright one hardly more than their hands. The table comes first.
- **Aiming is exact.** Your paddle goes to the height you point at, to a twentieth of a pixel.
  When the picture shakes, your aim doesn't.
- **What it costs:** seen at an angle, the court takes up less of the screen than today. At 1080p
  the ball is about 23 pixels wide instead of 30, and from the far rail to the near one it is 465
  pixels instead of 810. The ball's light and its trail make up for that. Whether they do so
  entirely is one of the first things the Playtest has to measure, and Rebuild makes the angle
  easy to change.

## The four rooms

Today every mode looks alike. Now each has a table of its own in a room of its own, so you know
at a glance what you are in for.

| Room | Mode | The table | Who sits there |
|---|---|---|---|
| The Winter Garden | Vs CPU Easy | Green lacquer in scales, a light wooden frame, a flower in the middle | The bellboy: red coat, brass face, a little slow |
| The Salon | Vs CPU | Walnut burl with a sunburst of brass | The croupier: green visor, sleeves held up with garters |
| The Midnight Room | Vs CPU Hard | Midnight-blue lacquer with towers of chrome | The maestro: tails, top hat and a white porcelain face |
| The Terrace | 2 Players | Sea-blue lacquer with waves, and a compass | Nobody. It is for the two of you |

- **The hour goes with the difficulty:** morning sun through a glass roof, an evening by the
  fire, and midnight over the lights of the city. The Terrace has the last of the sun on the bay.
- **A wider screen sees more of the room.** In the Salon there is a gramophone in the corner. Even
  at 32:9 the room does not end in the picture.
- **The hotel's cat** has found the best chair in every room. It follows the ball with its head.

## What things are made of

- **The tops** are painted with numbers: burl, scales, lacquer and waves, with every line let
  into them as metal. They are polished, so the ball and the room are mirrored in them.
- **The ball** is blown glass with a filament and a hoop of brass inside, so you can see it roll
  and spin. Its light is a real lamp: it moves over the table, the rails and whoever leans over
  them.
- **The paddles** are enamel, teal for you and coral for the other side, with cream leather
  where they meet the ball. Each sits in a brass collar on a rod that runs out through the end of
  the table.
- **They shrink as such a thing would:** in a long rally both ends slide into the collar. At the
  shortest hardly anything still looks out. Today only a line of small grey letters says so.
- **The opponents** are clockwork. One white glove holds the knob of the rod, wherever the paddle
  goes, and the other rests on the table. They turn their heads after the ball, and a key turns
  slowly in their backs.
- **A tower of brass** behind the far rail shows both scores, and seven lamps on either side of
  it light up from the middle outwards. The nearer the end, the fewer are dark.
- **Arrows in the lacquer** light up before a serve and say who it goes to.
- **A point** is a real event: the ball runs off the court and drops into the trough behind the
  paddle.
- **Nothing outshines the ball.** Tests put it at its slowest, when it burns lowest, all over
  every table, on inlays and in the sun as well, and measure that it is the brightest thing there.
  They do the same for both paddles, at full length and at their shortest, and check that neither
  can be taken for the other.

## Interface

The target frame shows a first HUD in the style of the tables: plates of dark lacquer with a thin
line of metal round them.

- **top left:** you, your points, and seven marks;
- **top right:** the same for the other side, with the name of whoever sits there;
- **at the bottom:** the rally, from the third hit on, and a bar that is as long as the paddles are.

This was a sketch. The final interface is [phase 4](#phase-4-interface).

## Found in today's game

Put right in the engine window by Rebuild:

- Every mode has the same field and the same colours. Easy and Hard cannot be told apart in a
  picture.
- The paddles shrink from the seventh hit of a rally on, down to less than half. A line of
  11-pixel grey letters is all that says so.
- When a point is lost, the ball is cut off at the edge of the field.

For the Interface phase:

- "Best" is the most points you ever made in a match. Whoever has won once has a best of 7, and it
  can never change again.
- "Match point" is 12 pixels high, above the field, at the moment that matters most.

For the Playtest to measure:

- With two players, any gamepad moves the left paddle only. Two people with a gamepad each cannot
  play against each other.
- How long matches and rallies take against each opponent, how often each of them can be beaten,
  and who ever gets to 20 hits.
- Whether the tilted court makes the far half harder to play than the near one.

## Assets

Everything is made in code:

- four tables with their tops, two paddles, the ball, the tower and its numbers;
- three opponents and a cat;
- four rooms with their furniture: club chairs, a fireplace, lamps, a gramophone, a grand piano,
  wicker, palms, a balustrade, a city at night and a bay with boats.

No asset needs a licence.

## Engine work

Done for this phase:

- **Boxes with rounded edges** (`mesh.rounded_box`): for furniture, frames and everything else
  whose edges should catch the light.
- **Glows without fire** (`Blaze(ctx, None)`): a game that only wants halos and trails need not
  make a block of noise for them.

Done in Rebuild:

- **Lamps over a table** (`PointLight.above`): a lamp lights nothing below that height. Without it,
  the light of a hit shone through the table onto the floor.
- **Everything that stands still is one piece** for each material (`table3d.together`), and casts its
  shadows as one. See [Performance target](#performance-target).
- **The camera's angle** is set in one place (`art3d.UP`). The pointer and the interface follow it.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for the first
twelve remakes. The most that any scene takes in one frame:

| | In the Direction phase | Now |
|---|---|---|
| Draws | 121 | 102 |
| Into the sun's shadow map | 110 | 57 |
| Into a lamp's shadow maps | 251 | 88 |

- **Triangles:** 97,000 to 167,000, and most of them once more for what is mirrored in the table.
- **Lamps:** 7 at once, and up to four more for a moment after a hit. One of them casts shadows.

The Direction phase wanted to keep a lamp's shadow map from one frame to the next. That would not
have helped: the lamp that casts the shadows is the ball, and it moves in every frame. So the room
and the table are now joined into one piece for each material instead, with one more piece that
nobody sees and that casts all their shadows. The pictures are the same as before.

No real GPU has run any of it yet.

## What the Rebuild phase had to deliver

- **Playable:** all four modes end to end on the engine, with scores, trophies and saves, by
  keyboard, mouse, gamepad and touch.
- **Matches the target:** the four rooms look like their mood-board frames.
- **Same game:** rules, sizes and opponents are unchanged, and the tests that play the game
  still pass.
- **Clear at a glance:** the ball and both paddles stand out in every room, at every speed and
  every length.
- **No stalls:** a room is ready before the first serve.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![Before the first move; a rally in each of the four rooms; the count before a serve; a hit; a rally of 31 with hardly any paddle left; a point; the ball in the trough and on its way back; match point for both; the end of a match; two people at one touch screen; the results, played in the engine window](media/paddle-duel-rebuild.jpg)

The game now runs on the engine in the engine window, from the first move to the results:

- all four modes, each at its own table in its own room;
- the ball and both paddles exactly where the rules have them, at the size that counts;
- the three opponents with a hand on the rod and their eyes on the ball;
- a first version of the HUD.

The classic window (`arcadium --classic`) keeps its old look. Both windows run the same game
logic, so scores, trophies and saves are shared.

### What you see

| Moment | What you see |
|---|---|
| Before a serve | The ball lies in the middle and turns slowly. Arrows in the lacquer show who it goes to |
| A hit | The paddle lights up, sparks fly off the leather, and the light falls on the table |
| Off a rail | A few pale sparks |
| A long rally | The ball turns from amber to white and blue, and both paddles slide into their collars |
| A point | A burst at the edge in the colour of whoever made it. The ball runs on and drops into the trough |
| The next serve | It is thrown back to the middle in a high arc, and lies there long before it is served |
| Match point | The plate of whoever could win says so |
| The end | Who has won, over the court, and then the results |

- **Reduced motion:** the view doesn't shake, the cat and the key in your opponent's back stand
  still, and nothing in the interface pops or slides.

### Clear at a glance

- **The court stays free** while the ball is in play. The plates are in the far corners and below
  the table. A test checks that in six shapes of window, from 32:9 to an upright one.
- **Words come between two points:** whose point it was, and the count for the next serve.
- **The rally** is counted from the third hit on. The bar below it is as long as the paddles still
  are, and turns amber when they shrink.

### Pointer and touch

- **Your paddle goes to the place on the court that is under the pointer.** The court is seen at
  an angle, so that is not the same as the height in the window.
- **Two people at one touch screen:** each finger holds the paddle on whose half it came down.

### Loading

- **The first match in a room** could be played 0.8 to 2.2 seconds after it was chosen, on the
  development machine. Until then you read the room's name, and no time runs.
- **A rematch begins at once.** The last two rooms stay ready, so going back and forth between two
  opponents never waits either.
- **The longest frame** meanwhile took 0.09 to 0.18 seconds here, when nothing moves but the
  words. That is a program doing a graphics card's work, so a real one should be faster.

### What changed in the game logic

No size, speed, opponent or point changed. In both windows, these are put right:

- **A paddle stops where you point.** With a mouse or a finger it used to shoot past, by up to 125
  pixels, which is more than its own length. Then it swung to and fro for up to a second. Now it
  brakes in time and stands still there after 0.3 seconds for a way of 200 pixels.
- **Only a press starts a match.** Moving the mouse across the window used to be enough. It still
  moves your paddle.
- **A finger keeps its paddle.** With two people at one screen, a finger that crossed the middle
  used to take hold of the other one's paddle.
- **A finger lifted during a pause** no longer holds on to its paddle.
- **The cross of a gamepad** moves your paddle, as the stick does.
- **Keys and a stick together** no longer move it faster than either.

### Tests

`tests/test_paddle_duel_3d.py` plays it:

- both windows play the same match, to the last bit, in every mode;
- a match in every mode from the first key to the results, by keyboard, and the pointer and two
  fingers on the tilted court;
- a lost ball never leaves the trough and is always back in time, however fast it went;
- the camera's angle can be changed, and everything follows.

`python tools/paddle_duel_shots.py` stages the fifteen moments in the picture above.

### Left for later

- **Interface:** the final HUD, how a match opens and ends, and a record that can change after your
  first win. (All of it came with [phase 4](#phase-4-interface).)

## Phase 3: Feel

![Eighteen moments: a ball met by the brass end of a paddle, a swipe, embers behind a ball that has been played for long, a serve; the bellboy rings the bell on his cap, the croupier throws chips, the maestro gives the beat, the croupier has lost a point; paper from the ceiling for you, and a maestro who has run down; a bird, the sprinkler, a clockwork mouse, a log that settles, an airship, a piano that plays by itself, a gull and the evening boat](media/paddle-duel-feel.jpg)

### Sound

You sit close to a table of wood, lacquer and brass, in a hotel that is never quite quiet. Both
windows get the new sound. Its recipes are in `games/paddle_duel/sound.py`, tuned to G major, the
key of the game's music. Most of them are played as recordings, put together by `tools/audio` from
the recordings the other games already use.

- **Four rooms, four airs:**

  | Room | All the time | Now and then | Pleased with himself |
  |---|---|---|---|
  | The Winter Garden | Leaves, a fountain, birds | A bird close by, a bee, the sprinkler on the lawn | The bellboy rings the bell on his cap |
  | The Salon | A fire, a clock, people at dinner next door | A log that settles, a clockwork mouse, the clock strikes | The croupier throws a few chips |
  | The Midnight Room | Wind along the glass, the city as one long breath | An airship, a piano that plays by itself, the last train | The maestro taps his baton |
  | The Terrace | The sea, crickets | A gull, a bell buoy, the evening boat | (Nobody sits there) |

  In every room the cat purrs now and then.
- **The ball rings one step higher with every hit** of a rally, so you hear how long it is without
  looking. After eleven steps it stays up there.
- **It rolls** over the lacquer, and sings when it is fast. You hear it from where it is.
- **The very end of a paddle is brass,** and sounds like it. A swipe hisses, the more so the more
  the ball spins.
- **When the paddles get shorter,** they do it click by click, and spring back after the point.
- **A point** goes over the edge, down into the trough, is thrown back, hops twice and lies still.
- **Whoever sits across is clockwork.** He is wound up when the match begins, whirrs when he has to
  hurry, and sighs when he loses a point. When he has lost the match he runs down.
- **A long rally is left alone:** the room holds its breath, nobody comes by, and more and more of
  the band plays. After twelve hits even the cat has something to say.

### The ball and the paddles

`games/paddle_duel/motion3d.py` and `effects3d.py`. The rules still decide where everything is.
What is added is only for the eye:

- **A hit knocks a paddle back** along its rod by up to 12 mm. If it meets the ball near an end, it
  turns a little as well.
- **Brass and spin** throw sparks of their own.
- **A serve** sends a ring of light over the lacquer, in the colour of the side it goes to.
- **A ball that has been played for long** leaves embers behind.
- **Match point:** the lamps of whoever could win begin to breathe. When they have won, their seven
  lamps run outwards, and paper in their colour comes down on the table.

### Who sits across

- **His body follows his paddle** a moment late, and he leans in as the ball comes to him.
- **He changes hands** when his paddle goes to the other half of the table, as one does.
- **The key in his back** turns faster when he has to hurry. His lamps blink.
- **When he makes a point** he shows it, each in his own way (see the table above). When the maestro
  wins the match he takes his hat off to himself.
- **When he loses a point** he sinks into himself for a second. When he has lost the match he runs
  down, his lamps go out, and only then come the results.

### The cat

- **It follows the ball** with its head, a little late, and gets wide eyes in a long rally.
- **It looks at whoever comes by,** unless the rally is long.
- **It starts at a point,** says something after a long rally, and falls asleep when nothing happens
  for a while.

### The rooms are alive

`games/paddle_duel/life3d.py`. Whatever you hear now and then, you can also see, on the side you
hear it from. The bird opens its beak when it sings, and the piano presses the keys you hear.

Some things never stop: the fire and the lanterns flicker, tea steams, palms move a little, cars go
by down in the street, and boats sail on the bay. The clock over the fire keeps time, and a record
turns.

All of it is behind the table, never on it.

### The camera

- **It never moves while the ball is in play.** You aim with the pointer on the table, so the table
  has to stay where it is.
- **Between points** it leans up to 11 cm after a lost ball, and comes back before the serve. At the
  beginning it takes 1.5 seconds to come to the table, and at the end it leans to whoever has won.
- **The whole table stays in the picture,** in every shape of window, and your paddle still goes to
  where you point.
- **Windows wider than 16:9** now show as much of the room above the table as a 16:9 one. Before, the
  top was cut off, and with it the bird, the gull and the evening boat.

### Reduced motion

Nobody leans, nods, waves or blinks, nobody comes by, the camera never moves, and no paper falls.
Eyes still follow the ball. All the sounds stay.

### Gamepad rumble

- **Small:** a click as the paddles get shorter, and a serve.
- **Middle:** your own hits, harder for a faster ball and sharper at the very end of the paddle, and
  the moment when somebody needs only one more point.
- **Big:** a point, a lost point, and the end of a match, which is the longest.

A small one never cuts a bigger one short. The other side's hits don't shake the gamepad: it is the
first player's.

### Fairness

No rule or number changed. The same made-up hands played three matches in each of the four modes,
118,233 steps in all, on the version approved last time and on this one. Both gave the same ball,
paddles, spin and score at every step. What sounds and comes by draws from a chance of its own.

### Performance

- **CPU work:** preparing the scene takes about 2.1 ms on the development machine, 0.9 ms longer than
  before, and 1.5 ms on the Terrace. The rules and the sound take 0.05 ms.
- **Drawing:** at most 106 draws, 58 more into the sun's shadow map and 76 into a lamp's, with
  everybody who can come by in the room at once. In play it is one at a time.
- **Loops of sound:** five at most. The mixer has room for six.

### Not verified here

- **Sound:** the development machine has no audio device. The sounds are tested for seams, level and
  clean ends, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Comfort:** whether the camera's leaning between points feels right over a long match needs a
  person.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/paddle_duel_shots.py --feel` stages the moments
above and saves the sheet at the top of this section. The tests are in
`tests/test_paddle_duel_feel.py`.

## Phase 4: Interface

![Ten moments: a first match with the bellboy and its three drawings, a later one with the maestro, two people at a touch screen, a point that curved past the paddle, the longest rally yet, a hint, match point for both, a finest win with the croupier's photograph, a loss closer than ever, and an evening for two with the cat's](media/paddle-duel-interface.jpg)

**While the ball is in play, nothing lies over the court.** What there is to say stands on plates of
dark lacquer round the table, in the metal of the room you are in (`games/paddle_duel/hud3d.py`).

### While you play

- **Two cards** in the upper corners: your points, seven marks that fill up, and who sits across. A new
  number rolls in from below as the old one leaves upwards, like the counter on the table.
- **Match point** comes out from under a card on a small tab.
- **The rally** stands under the table from the third hit on, with a bar as long as the paddles still
  are, and your longest rally in this room beside it. When you pass that, it says so, with a sound and
  a push on the gamepad.
- **Between two points,** a plate over the court says whose the last one was, and how it was made:
  straight from the serve, curved past the paddle, off its end, or after how many hits.

### Before the first move

- **Three small moving drawings** show all there is to know: where the ball meets your paddle decides
  where it goes, a paddle that moves curves it, and long rallies are faster and shrink both paddles.
  They are there for your first three matches.
- **After that,** one line says what there is to beat: your best result and your longest rally.
- **Who sits across** has a card over his head: how he plays, and how you have done against him.
- **What to press** is named for the device in use.

### Hints

Four things are said when they matter, under the table, after a point:

- a rally went to nine hits or more: both paddles shrink from the seventh on;
- you lost a ball that was far out of reach: go back to the middle after every hit;
- eight hits of yours, and not one of them curved: move as you hit;
- eight hits of yours, and hardly one off the end of the paddle: what the ends do.

Each comes in two matches at most, and then never again.

### When a match is over

He runs down, or takes his hat off to himself. Then one panel tells how it went:

- **A photograph** of whoever sat across from you, as the match left him. After a match between two
  people it is the cat's.
- **Point by point:** a column for each, up for yours and down for theirs, as long as its rally was,
  with a small sign for how it was made.
- **Three facts:** the longest rally, the top speed with the colour the ball burned in, and how many
  matches you have won here. For two people, the points that curved.
- **A title and a tip:**

| How it went | Title | Tip |
|---|---|---|
| They got no point | Seven to nothing | Who to try next. |
| Won after being three or more behind | Back from 0–4 | The first of the tips for a win that fits |
| Won by more than ever | Your finest win yet | It was 7–4 until now. |
| Won 7–6 | By a single point | The first that fits |
| Any other win | The match is yours | The first that fits |
| Lost, but closer than ever | Closer than ever | 3–7 was your best until now. Then the first of the tips for a loss that fits. |
| Lost 6–7 | One point short | The first that fits |
| Lost after leading by three or more | It slipped away | You led 4–0. Then the first that fits. |
| Any other loss | The Maestro wins | The first that fits |

For a win: that it was your first; how many you have won in a row, from three on; how many of your points
curved or came off the end; that a moving paddle curves the ball, if you never did it; that fewer points
left to them count for more; how many you have won in all; or your longest rally.

For a loss: balls you never touched, long rallies, a paddle that never moved as it hit, ends that you
never used, balls far out of reach, balls missed by a hair, or what troubles whoever sat across.

None of them comes again until two matches later.

- **Going on:** any key, click, tap or button goes on after 2.8 seconds, so that nobody who is still
  playing does it by accident, and it goes on by itself after eleven. R (View on a gamepad) starts
  again at once.

### A record that can change

Until now the best result was your points, so after your first win it was seven for ever. Now **how high
you won counts:** 7–2 is better than 7–5, and 5–7 better than 3–7. A win from an older save is shown as
Won. It still counts as a win, and your next one replaces it with a real result.

The game also remembers, for each opponent, how many matches you won and lost, how many in a row, and
your longest rally. Two people have no record. They have an evening: how it stands between them since
the game was opened.

### Every window

Nothing overlaps or leaves the window from 3:4 to 32:9. In narrow windows the panel at the end is
upright, and the drawings stand over their words. Touch screens get a pause button between the cards.
Trophies come up where nothing else is said, and a hint waits until they are gone. Only one thing does
not fit: several trophies at once at the end of a match, in a window about as narrow as it is high. All
but the lowest lie over the lower part of the panel for the few seconds they stay.

### What changed in the game logic

No rule or number changed. The same made-up hands played three matches in each of the four modes,
118,233 steps in all, on the version approved last time and on this one, and every step was the same.

Also in both windows:

- **The results** have the titles, tips and results above.
- **The longest rally** is announced as it happens.
- **The help** names the keys for every device.

Only in the engine window: the panel at the end, the ways to skip it, and the pause button. The classic
window keeps its pace and its own look.

### For every game

- **The results screen** cut a long tip off after one line. It has room for two now, in both windows.
- **It counts up to a score.** For a result like 7–2 that is nonsense, so a game can turn it off
  (`counts_up`).
- **The panel about a finished game** was meant to leave as the results come. In Astro Drift, Neon
  Arena, Ember Depths and Skyline Stack it stayed, blurred, behind them. It leaves now.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the game: a rally in
the Winter Garden, with a white-hot ball on its way to the bellboy
(`arcadium/assets/covers/paddle_duel.jpg`, credited in `assets/CREDITS.md`). Without the file, the old
drawing comes back.

### Reduced motion

Nothing rolls, slides or swells: numbers change, panels are simply there, and the drawings stand still
at their most telling moment.

### Performance

- **Processor:** drawing the interface takes 0.5 ms a frame in a rally on the development machine, and
  1.5 to 1.7 ms before and after a match.
- **The photograph** takes half a second to a second here, where a program does a graphics card's work.
  It is taken once, while nothing moves but whoever is running down.

### Not verified here

- **Sound:** nobody has listened to the longest rally's sound yet.
- **Reading at a distance:** whether the smallest words are large enough on a TV needs a person.
- **A real touch screen and gamepad** have not been tried.
- **The photograph** may cost a frame or two on a real graphics card. Nobody has looked yet.

LOCAL_TESTING.md lists what to check. `python tools/paddle_duel_shots.py --interface` stages the ten
moments above, and `--cover` makes the cover. The tests are in `tests/test_paddle_duel_interface.py`.

## Phase 5: Playtest

![Of 100 hits of a kind, how many win the point there and then, before and after. Easy: plain 36 to 30, off the end of the paddle 30 to 35, curved 36 to 45. Vs CPU: 11 to 8, 9 to 16, 12 to 29. Hard: 4 to 3, 3 to 7, 4 to 19. Of 100 matches against the Maestro, how many are won by how good the player is: an expert 26 before and 53 now, somebody better still 47 and 88, the best 62 and 92, and anybody weaker hardly any, before and now. Below, a curve that got past the Croupier, the Maestro who has just curved the ball himself, and the start of a match with two gamepads](media/paddle-duel-playtest.jpg)

### How it was measured

`tools/paddle_duel_playtest.py` lets made-up players play the game itself, without its picture and
sound, on every core, in about six minutes. Both versions were measured with the same players, thousands of
matches each. The full tables are in [paddle-duel-playtest.md](paddle-duel-playtest.md).

The players look at the ball a few times a second and make out where it will arrive, less exactly the
further off it is and the more rails it touches. What they decide happens a moment later. A hand on a
mouse doesn't stop quite where it was meant to, a key can't be tapped for less than a moment, and a
curve needs the right one.

| Player | From seeing to doing | Looks | Sees the ball off by about | Aims with the ends | Curves on purpose |
|---|---|---|---|---|---|
| Expert | 0.20 s | 12 times a second | 3 pixels | 85 hits in 100 | 35 in 100 |
| Average | 0.27 s | 7 times a second | 6 pixels | 50 in 100 | 12 in 100 |
| Novice | 0.36 s | 5 times a second | 11 pixels | never | never |

How good a real player is on this scale is an assumption, so the tables also go through the whole
range from novice to expert, and beyond. What counts is one version against the other.

### What it found, and what changed

Everything here changed in both windows. The Bellboy is the opponent in Easy, the Croupier in Vs CPU,
and the Maestro in Hard.

1. **A good shot was worth no more than a plain one.** Against the Croupier, a curved ball won the
   point 12 times in 100, one off the end of the paddle 9 times, and a plain one 11 times. Whoever
   always curved lost: an average player won 20 of 100 matches that way, and 62 by playing as usual.
   - **Why:** he made the same mistakes whatever you did. And a ball sent off at an angle has further to
     go, so it gave him more time.
   - **Change:** his mistakes come from what you make him do now. A ball off a rail is harder for him
     to read, and a curved one much harder. Long runs tire him for the rest of the rally. And a ball
     off the end of a paddle flies up to half as fast again, for that one shot.
   - **Result:** 29 for a curve, 16 for the end, 8 for a plain ball. Whoever always curves wins 73 of
     100 matches now.
2. **The Maestro was a wall.** Experts won one match in four against him, and one with the mouse took
   five minutes.
   - **Change:** a curve gets past him four times as often, and running tires him the most. He has
     learned something too: three times in ten he swings his paddle and curves the ball himself. Nobody
     else does.
   - **Result:** experts win half of their matches, in three and a half minutes. He is still too good for
     an average player, who wins 4 in 100.
3. **The Bellboy gave points away.** More than a third of the balls served to him went past untouched, so the
   usual rally had two hits, and it was over before anything had begun.
   - **Change:** serves are slower at his table, and he gets to nearly nine in ten of them.
   - **Result:** four hits in the usual rally, and three for novices, who still win about 80 of 100
     matches. A match takes about 25 seconds longer.
4. **Matches against the Croupier dragged on:** three and a half minutes for good players. Now it is two
   and a half to three. He is still the one for average players, who win about half.
5. **The same words after every match.** In an evening of twelve matches, the tip at the end was the
   one from the match before 94 times in 100 for an average player against the Maestro, and 48 times
   for a novice against the Bellboy.
   - **Change:** a tip is never one of the last two. There are more of them, and your first win against
     each opponent is a moment of its own.
   - **Result:** never. The novice reads eight different ones in an evening instead of five.
6. **A trophy hardly anybody could win.** *Clean sheet* asked for 7–0 against the Maestro, which an
   expert does once in a hundred matches.
   - **Change:** 7–0 against the Croupier counts too. An expert does that in one match of ten or so.
7. **After a point he had lost, he read the next serve at once,** without the moment he needs for any
   other ball. He needs it now.
8. **Two people had one gamepad between them.** With two, both moved the first player's paddle.
   - **Change:** each player can have their own. Whoever touches one first is Player 1, and one that only
     lies there is nobody's. Each shakes for its own player, and the start of a match names both.
   - **For every game:** a gamepad that is unplugged lets go of whatever was held on it. Until now, a
     stick stayed pushed for ever. And the game pauses if somebody was playing with it.

### As it should be

- **Serves.** The ball is served to whoever lost the last point, and that is worth nothing, for either
  side. Nobody runs away with a match because of it.
- **Two people.** Both seats are worth the same: of 780 matches between equal players, 49 in 100 were
  won at the left. A match takes a minute and a half between novices, and three and a quarter between
  experts. One in four gets to six all.
- **Slower and faster computers.** Between 30 and 144 pictures a second we found no difference that
  we could tell from luck. At 20, an expert wins a little less often. The Maestro's own curves are the
  same on all of them.
- **Hiding.** Not moving wins nothing, and following the ball up and down wins
  against the Bellboy at most, and not often.
- **Trophies.** The first comes with the first point against the Croupier or the Bellboy. The one for a
  long rally takes an average player about a dozen matches against the Croupier.

### What we left

- **Always returning the ball with the middle of the paddle** still beats everybody, if you never miss: an
  expert who does nothing else wins every match against the Maestro. He makes twice as many points
  against that as before. It is a dull way to win, and a real one. For an average player it is worth
  less than it was, 68 wins against the Croupier in 100 instead of 84.
- **Keys.** With them an expert wins 30 of 100 matches against the Maestro, with a stick 55, with the
  mouse 76. We tried a faster paddle, and one that gets going more quickly. The first made it worse and
  the second made no difference we could tell from luck. For everybody else the devices are close.
- **The classic window is easier.** There the court is 810 pixels high on a 1080p screen, and at the
  table 465, so you see the ball less exactly. Our average player beats the Croupier 99 times in 100
  there, and 54 times here. How much of that is true for real eyes, only people can tell. We tried a
  steeper look at the table, from 53 degrees instead of 47. The court gets 9% higher that way, but the
  bird, the airship and the sailing boats are no longer in the picture. The chair stays where it is.

### How matches go

Matches won in 100, and the minutes of the one in the middle, before and after:

| | Expert, mouse | Expert, keys | Average, mouse | Average, keys | Novice, mouse | Novice, keys |
|---|---|---|---|---|---|---|
| Easy, won | 100 → 100 | 100 → 100 | 100 → 100 | 99 → 100 | 88 → 74 | 79 → 82 |
| Easy, minutes | 1:09 → 1:29 | 1:21 → 1:33 | 1:12 → 1:38 | 1:13 → 1:42 | 1:27 → 1:53 | 1:29 → 1:55 |
| Vs CPU, won | 95 → 100 | 74 → 96 | 68 → 54 | 46 → 45 | 0 → 2 | 0 → 1 |
| Vs CPU, minutes | 3:13 → 2:31 | 3:33 → 2:36 | 3:34 → 2:59 | 3:17 → 2:45 | 1:52 → 1:37 | 1:41 → 1:38 |
| Hard, won | 46 → 76 | 5 → 30 | 0 → 4 | 0 → 4 | 0 → 0 | 0 → 0 |
| Hard, minutes | 4:58 → 3:34 | 3:51 → 3:32 | 3:06 → 2:50 | 2:47 → 2:35 | 1:40 → 1:31 | 1:32 → 1:27 |

- **Luck:** with 80 matches in each of these, a number can be off by five or so.
- **Your results stay,** all of them, also those from when an opponent was easier or harder.
- **Not modelled:** getting tired, nerves at six all, and learning from one match to the next.

### Found in review

An independent review of the code found these, all fixed:

- the last two tips could still come again when only one fitted, and always after a 7–0;
- a second gamepad that only lay there took the first player's place;
- after a match was started again, two gamepads could change sides if one had been unplugged;
- the Croupier's card said that he reads every straight ball but none that curves. The second was never
  true, nor the first once he is tired;
- after a point he had lost, he read the next serve at once (number 7 above);
- in the measurements, how often somebody came back from three points behind counted only you, and what
  was said at the end depended on which matches the same computer core had played before. Both
  versions were measured again.

### Frame cost

Nothing changed: the rules take 0.01 ms of a frame on the development machine. That machine has no GPU,
so 60 fps still has to be confirmed on real hardware.

New tests are in `tests/test_paddle_duel_playtest.py`.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Playable, with every device | Done; covered by tests, and played through by the made-up players. Real gamepads and a real touch screen have not been tried |
| Matches the target | Done |
| Same game | Done, with measured changes in both windows: the list above |
| Clear at a glance | Done; measured in the [Rebuild phase](#phase-2-rebuild) |
| No stalls | Done here. To be confirmed on a real GPU |
| Fast enough: 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D62 to D67 |

## Phase 6: Lacquer and light

![Before on the left, now on the right: the four rooms, a hard hit late in a rally, and the end of a match](media/paddle-duel-lacquer.jpg)

The five phases made a good match of it, but from close by the hotel still looked like a model of
one: flat wood, plain cushions, a cat of clay. This phase is about what things are made of, how
they catch the light, and what a hit feels like. **No rule, size, speed or score changed.**

### What things are made of now

![From close by: the tables, the chairs and the cat](media/paddle-duel-lacquer-close.jpg)

- **Lacquer:** everything polished has a layer of clear varnish over it. The wood and the inlays keep
  their own shine underneath, so they glint in the depth of it, and the varnish mirrors the room.
- **The tables** are painted anew, each in three pictures: the colour, what is metal and how smooth
  it is, and how it stands up. The Winter Garden has fish scales edged with gold dust and a flower of
  mother-of-pearl. The Salon has sunbursts of veneer, with a rose. The Midnight Room has two skylines with
  lit windows under a sky of silver. The Terrace has waves with foam on them, and a compass.
- **Rails** are made of real mouldings, and the grain runs along them.
- **Turned brass** has the fine lines of the lathe on it, and draws a light out into a streak across them.
- **Chairs** have cushions held down by buttons, with piping round the seams, folds where somebody
  has sat, and nails of brass. Velvet is light where it turns away from you.
- **The cat has fur.** So have the carpets, the hedges and the lawn.
- **The opponents** wear cloth that has creased at the elbows.
- **The rooms** have a ceiling now, which only the varnish shows: glass, coffers and chandeliers. The floors
  mirror the table and whoever sits at it. In the Winter Garden and on the Terrace you can see the
  sun in the air, with the shadow of the bars or the palms in it.

### What a hit feels like

- **The table answers.** A circle of light runs out from every hit through all the metal that is let into
  the lacquer, further the harder you hit and the longer the rally has gone on. The skyline lights up
  as it goes by. A point lights half the table and more, and a new longest rally all of it. It counts
  to the serve too, and before the first move it breathes.
- **Hard hits** go through the table: you hear and feel a thud, the ball flares up, and its light is
  drawn out to either side.
- **By a hair:** if a ball misses the end of a paddle by little more than its own width, you hear it go
  by, the end of the paddle catches the light, and the cat's tail twitches.
- **A long rally** takes the light from the room, until there is little left but the ball and what it
  lights. It all comes back with the point.
- **The ball that decides the match** goes over the edge in slow motion, with a low falling note. It
  begins only once nobody can reach the ball any more, so it never helps or hurts anyone. Then the
  lamps come up for whoever has won.
- **A lost ball** bends the picture round itself for a moment.
- **Paddles lean** into the way they are pushed, by less than two pixels at their ends. The ball still
  meets them where the rules say.

### Clear at a glance

The measurements of the earlier phases still hold, with the bar where it was: nothing outshines the
ball, and neither paddle can be taken for the other. They found two faults on the way. The compass of the
Terrace was nearly as bright as the ball, so it is made of darker metal now. And the flash of a hit was so strong at first that the
ball was lost in it.

### Reduced motion and settings

- **Reduced motion:** no slow motion, no light running through the inlays, no bent picture, no
  streaks. The lamps still go down in a long rally, and come up for whoever has won: that is slow,
  and nothing moves.
- **Graphics on Low** has a third of the layers of fur and no mirror in the floor.

### In both windows

Slow motion, its rumble, and the sounds of a near miss, a hard hit and the last ball belong to the match,
so the classic window has them too. Everything else is in the engine window.

### Loading

- **The first match in a room** can be played 1.3 to 1.7 seconds after it was chosen, on the development
  machine. The version before took 0.8 to 1.4, measured the same way. At first it was over a second more, so
  the painters learned to work out one fan of a carpet and lay it out side by side, and to leave alone
  what an inlay doesn't touch. The pictures are the same.
- **While a room is made** the longest wait for a frame is what it was: 0.07 to 0.09 seconds.

### Performance

- **A frame costs 1.4 to 1.7 times as much as before:** 0.7 to 1.0 seconds at 1280 x 720 on High, and 0.4 to
  0.6 for the version before. Both were drawn by the processor, as the development machine has no
  graphics card, so only the comparison counts. Most of it goes to the fur and the mirror in the floor.
- **Triangles:** 330,000 to 376,000 in a frame, shadows and mirrors included. That is little for a graphics card.
- **Not yet measured on real hardware.** The 60 fps target still has to be checked on a real GPU. If High is too
  much, Medium draws fewer layers of fur, and Low leaves out the mirror in the floor too.

### Engine work

The new parts belong to the engine, for any game that wants them. See
[ENGINE.md](../ENGINE.md).

- **`Material`:** `coat` (varnish), `sheen` (velvet, felt, wool), `brushed` (turned and brushed metal),
  `fur` (fur, grass, the pile of a carpet), and `pulse` (metal that light can run through).
- **`Renderer3D`:** `pulses`, `beams` (the sun in the air) and `floor_plane` (a second mirror).

All of it is off unless a game asks for it. The target scenes of the other twelve remakes were drawn with
the engine before and after: at most 4 pixels in 10,000 changed, by a shade, along edges.

`python tools/paddle_duel_shots.py --feel` stages the new moments as well: `through`, `hair` and
`slowly`. LOCAL_TESTING.md, D67, lists what to look at. New tests are in
`tests/test_paddle_duel_rich.py` and `tests/test_engine_3d.py`.

The comparison also showed that the target scene of Neon Arena could not be opened any more: its
stand-in for the controls did not know what rumble is. It can again, and a test watches over it.
