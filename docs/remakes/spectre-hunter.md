# Spectre Hunter remake

**All five phases (Direction, Rebuild, Feel, Interface, Playtest) are approved**
(see [Playtest](#phase-5-playtest) at the end). This is the fourth remake on the
Arcadium engine, after [Neon Highway](neon-highway.md), [Hyperdrive](hyperdrive.md)
and [Dune Runner](dune-runner.md). See [ENGINE.md](../ENGINE.md) for how every
remake runs.

![Target frame: Lamplit streets, rendered by the engine](media/spectre-hunter-target.jpg)

The target frame is rendered by the engine from code, on the real map of stage 1.
It runs in a window with `python tools/demos/spectre_hunter_target.py`:

- Left and Right walk the street, and H hides the HUD.
- `--look graveyard`, `manor`, `roofs`, `vaults` or `finale` shows the other five
  stages, each on its own map.
- `--look cast` lines up the hunter's poses and the four spectres at their sizes
  in the game.
- `--look bosses` shows both bosses beside the hunter.

The mood board below collects the six stages and their palettes, the bosses, the
cast, the materials and today's version for comparison
(`tools/demos/spectre_hunter_moodboard.py` builds it).

![Mood board](media/spectre-hunter-moodboard.jpg)

## The pitch

One night, six places. A hunter in a long blue coat runs through a haunted town
with a lantern blaster in both hands, and light is the only thing the dead are
afraid of. Lamps pool on wet cobbles, gas globes glow in the manor, iron lanterns burn
teal in the vaults, and the moon grows larger until the Pale Regent stands
beneath it.

Today's Spectre Hunter is a run-and-gun platformer drawn in flat layers. The
remake keeps the side view and the stages exactly as they play. The places become
solid: streets with depth, windows with light behind them, floors that mirror the
lamps, and spectres you can see through.

## Pillars

| Pillar | What it means in the game |
|---|---|
| Light is your weapon | Every bolt, beam, lamp and lit lantern is a real light that falls on the street, the walls and whoever stands near. The blaster's glass chamber glows brighter as a shot charges. |
| Every threat reads | Spectres have an edge of light in their own colour, so their shape shows against any wall. A shade's eyes say what comes next: orange, walking; yellow, about to charge; red, charging. |
| Six places, one night | Each stage has its own architecture, materials, light and grade, not a recoloured background. |
| Same hunt, real world | The rules, hit boxes, timing and stages are unchanged. Only the picture moves to 3D. |

## What carries over unchanged

- **Rules:**
  - run, jump, climb and drop through platforms;
  - tap to fire, hold to charge a piercing beam, aim with the mouse or straight
    ahead;
  - five hearts, motes, lantern oil and checkpoint lanterns;
  - crumbling floors, spikes and pits;
  - the four spectres' behaviour and the two boss fights.
- **Modes:** Story (six stages, with bosses after the third and the sixth), Endless,
  and the daily challenge.
- **Progress:** scores, best times, unlocked stages, the five trophies and saves.
- **Controls:** keyboard, mouse, gamepad and touch.

### Map faults mended

Drawing the maps in 3D showed mistakes that had been there since the original
game. They are fixed for both windows:

| Where | Fault | Now |
|---|---|---|
| Hollow manor | One rung missing from the ladder to the upper balcony | A whole ladder |
| Moonlit reckoning | Two ladders whose rungs stood in two or three different columns | Two straight ladders |
| Moonlit reckoning, twice, and one Endless section | Spikes hanging a tile above the floor | Spikes standing on the floor |

A test now checks every stage and every Endless section for both faults.

## Scale and camera

- **Scale:** one tile is one metre: 40 of the classic window's pixels.
- **The hunter:**
  - the hit box is 0.55 x 1.0 m, as today;
  - the figure is 1.75 m to the top of the hat when standing, about the height of
    today's sprite, so the hat and shoulders stand proud of the box;
  - shots leave from 0.85 m along the aim, the same point as today.
- **Camera:**
  - level, 28 m from the play line, which keeps the side view nearly flat while
    streets and rooms still show their depth;
  - it always shows at least the classic 32 x 18 m of stage, so nobody sees less
    on any screen shape;
  - it follows exactly as the classic camera does.
- **Depth:** the play line is z = 0. Ground reaches 1 m in front of it and 2.2 m
  behind; set dressing stands behind the hunter, and buildings begin after that.
- **Post:** filmic tone mapping, a soft bloom on lamps and shots, a vignette and a
  grade for each stage.

## The six stages

| Stage | Place | Light | Ground |
|---|---|---|---|
| Lamplit streets | Timbered houses with lit windows and slate roofs, the town hall's clock tower behind | Violet night, a full moon, amber street lamps | Wet cobbles that mirror the lamps, on a stone embankment with barred cellar arches |
| Whispering graves | Plain headstones, iron railings, the gravedigger's cottage, bare trees, pines, and the manor on its hill | Green moonlight and mist | Grass over earth, cut away to show roots and coffins |
| Hollow manor | Damask walls, gilt portraits, marble columns, red curtains, suits of armour | Gas chandeliers and oil lamps, with moonlight falling through tall windows | A polished floor and a long red carpet; wine casks below |
| Clockwork roofs | Chimneys and rooftops around a great clock whose hands turn as you play | Deep blue moonlight, the clock face glowing | Slate, over attics with round windows |
| The deep vaults | Arches on heavy pillars, shelves of skulls, strongboxes and crystals | Teal wall lanterns | Wet flagstones; skulls in niches below |
| Moonlit reckoning | Marble ruins and stone knights on a terrace, the Regent's castle and its long bridge, floating stones | A huge silver moon | Pale marble that shines |

- **The ground is the map.** The terrain is built from each stage's tiles: one
  front face for each solid tile, and nothing where there is no tile.
- **What you cannot enter stays quiet.** Solid stone fades to black away from the
  open air, so the way through is always the brightest part of the picture.
- **Pits** show their walls falling away into the dark.
- **Crumbling floors** are loose slabs with ragged undersides, clearly different
  from solid ground.
- **Moonlight** casts real shadows from everything solid; spectres cast none.

## The hunter

- **Model:** made in code from lofted parts:
  - a wide-brimmed hat with an amber band, and a long pleated blue coat with a
    short cape;
  - an amber scarf with two loose ends that stream with speed;
  - boots and gloves in brown leather;
  - the lantern blaster in brass and walnut, with a glass chamber that glows.
- **Poses:** idle, run, jump, the top of a jump, fall, climb, hurt and down.
  - The legs and arms are placed by a small joint solver, so feet stay on the
    ground and both hands stay on the blaster at any aim.
  - The blaster always points exactly where the shot will go.
- **The belt lamp** shows how much oil is left.

## The spectres

| Spectre | Look | What to read |
|---|---|---|
| Wisp | A blue flame with a face, licking backwards as it drifts | Its glow, visible from far away |
| Shade | A violet hooded robe, open at the front on darkness, with bone hands | Eye colour and stance: arms up before a charge, then flat along the ground |
| Poltergeist | A lilac bedsheet ghost | It raises an arm with a book, a bottle or a brass kettle before it throws |
| Bat | A magenta body with ribbed wings | Pink wings against the sky |
| The Mourning Duchess | Mulberry silk, a ruff, a porcelain mask, and a wide hat with plumes and glowing pins | Arms thrown wide as a spell gathers |
| The Pale Regent | A blue robe under a white mantle, a long beard, a crown of ice and a sceptre with a shard of it | The same, in cold blue |

- **You can see through them.** Robes and sheets fade out towards the hem, and an
  edge of light closes their outline.
- **Sizes:** each figure reaches every side of its hit box, so a shot that looks
  like a hit is one.

## Interface

The target frame shows a first HUD in the launcher's style:

- **top left:** five hearts and the lantern charge;
- **top centre:** the score, over a line with the stage's checkpoint lanterns,
  which light up as you reach them;
- **top right:** motes and time;
- **bottom, in a boss fight:** the boss's name and health, marked where the fight
  changes.

It is a sketch for the [Interface phase](#phase-4-interface), which designs the HUD,
the stage menu, the start and end panels and the launcher cover.

## Assets

Everything is made in code:

- the hunter, the spectres, the bosses and everything they throw;
- six backdrops, fourteen kinds of set dressing, lamps, lanterns, gates and what
  shows in the cut ground;
- twelve seamless surfaces (stone, cobbles, planks, slate, plaster, grass, flags,
  marble, damask, earth, bark and cloth), and the moon, mist and light shafts.

No asset needs a licence.

## Engine work

- **Done for this phase:**
  - an edge glow for materials (`Material.rim`), which also makes a see-through
    body solid towards its outline;
  - see-through bodies drawn as one surface (`Material.single_layer`), so their own
    folds and far side never show through;
  - light that only adds (`alpha_mode="add"`), for halos, shafts and beams;
  - materials that cast no shadow (`Material.casts_shadow`);
  - shade baked into a mesh (`MeshData.shaded`), for walls that fade into the dark;
  - fog that starts at a distance (`Fog.start`), so the play line stays clear;
  - `mesh.ring` and `mesh.tube`, moved out of Dune Runner's art for every game to
    use.
  - The three finished games render exactly as before: their target scenes were
    compared pixel by pixel.
- **Needed in Rebuild:**
  - the game's camera, actors and effects driving the scene;
  - the boss arena's seal, which has no model yet;
  - Endless, whose map grows as you run: terrain built a piece at a time without a
    pause;
  - the stages loaded ahead of time, so entering one never stalls.

## Performance target

60 frames per second at 1080p on a mid-range GPU from the last five years, as for
the first three remakes. The heaviest view in the six maps takes 63 draws and 12
point lights (the manor), with two shadow cascades and one mirrored floor. The
engine's limit is 64 lights. No real GPU has run it yet.

## What the Rebuild phase must deliver

- **Playable:** Story and Endless end to end on the engine, with daily challenges,
  trophies and saves.
- **Matches the target:** the six stages look like their mood-board frames.
- **Fair hits:** shots, spikes, orbs and touches connect when they visibly do, and
  not otherwise.
- **Same balance:** the rules and numbers are unchanged. The tests that play every
  game still pass, and new tests pin positions and sizes.
- **No stalls:** stages load ahead, and Endless grows without a hitch.
- **Fast enough:** 60 fps in the local tests.

## Phase 2: Rebuild

![The stage select, the six stages, both bosses and an Endless run, played in the engine window](media/spectre-hunter-rebuild.jpg)

The game now runs on the engine in the engine window, from the stage select to the
last frame of a run:

- the six stages from the Direction phase, on their real maps;
- the hunter, the four spectres and both bosses, posed by what they are doing;
- every shot, beam, orb and lantern as a light that falls on what is near it;
- Endless, on ground that is built as you run;
- a first version of the HUD, the stage select and the touch buttons.

The classic window (`arcadium --classic`) keeps the flat layers. Both windows run
the same game logic, so stages, scores, best times, trophies, saves and daily
challenges are shared.

### How the game becomes a 3D scene

The game works in the pixels of its tile map, 40 to a tile.
`arcadium/games/spectre_hunter/view3d.py` reads them as metres, one tile to the
metre, with everything the rules test on the play line z = 0.

| Game value | In the 3D world |
|---|---|
| The camera's corner | The same 32 x 18 m of the stage, to a hundredth of a pixel. Wider and taller screens see more, never less |
| The hunter's pose, aim, charge and oil | The figure in that pose, the blaster on the aim line, its glass and the belt lamp as bright as they are full |
| A spectre's hit box | The figure, centred on it and filling it to within 3 px at every moment of its animation |
| A bolt or a beam | Drawn just in front of the blaster's barrel, exactly over its place on the play line |
| An orb | A ball of the size that hurts |
| A crumbling floor | Loose slabs that shake and sink before they go, then fade back in just before they hold you again |

One figure changed from the Direction pictures. The bat is an eighth bigger, turned a
little more towards you, and has feet: with its wings folded it was up to 6 px smaller
than the box that hurts, so it could hit you without touching you.

### What warns you

- **A shade about to charge** raises its arms under a mark, and dashes run along the
  ground as far as the charge will reach, stopping at a wall or a ledge.
- **A poltergeist** holds up what it will throw, in a glow of its own.
- **The Pale Regent's pillars** show first as threads from above with a footprint that
  fills. The pillar is then as wide as it hurts for as long as it hurts, and thins
  away after.
- **A boss about to dash** lights what it will cross, the floor or a balcony, with arrows
  pointing the way.
- **A sealed arena** hangs a curtain of light in the boss's colour on every tile that
  blocks the way.

### Loading

- **Stages are made ahead of time**, on a background thread:
  - the open stages while the stage select is up, the one under the cursor first;
  - the next stage behind the results.
- **They go to the graphics card a little at a time**, about 4 ms a frame, so the menu
  stays smooth.
- **If you are quicker**, the stage's name shows on the dark for a moment, and nothing
  moves until the stage is there.
- **On the development machine**, all six stages were ready 4 seconds after the select
  opened, and starting one straight away took 2 seconds. The textures now paint in
  about half the time they did.
- **Endless** builds its ground twelve metres at a time, well past the edge of the
  screen, and lets go of what is behind. A piece takes about 4 ms (9 at worst), one a
  frame at most.

### What changed in the game logic

No rule or number changed. In `game.py`, these depend on the window:

- **Pointer:** aiming, the stage cards and the on-screen buttons read the engine
  window's own coordinates.
- **Waiting:** nothing moves while a stage is still being made.

One thing changed in both windows:

- **The poltergeist's throw:** it now chooses what to throw when it picks it up, not
  when it lets go. Before, it always held up a bottle, whatever it then threw.

New tests:

- **`tests/test_spectre_hunter_3d.py`:**
  - the classic frame mapped onto the play line, and aiming back through it, on four
    screen shapes;
  - everyone drawn over their hit box through their whole animation, orbs at the size that hurts, and pillars as
    wide as they hurt for as long as they hurt;
  - loose slabs and the arena's seal on the tiles they belong to;
  - the ground of a long Endless run, built a piece at a time from a sliding map,
    matching the same course built in one go;
  - a stage select and buttons that work with the mouse and touch;
  - nothing moving until the stage is ready;
  - the same seed and keys playing the same game in both windows, and the same daily
    challenge.
- **`tests/test_engine_3d.py`:** the new engine features below.

### Engine work

- **`engine/ahead.py`:** things made ahead of time on a background thread, and taken
  when they are needed.
- **Late uploads:** a `Mesh`, and a texture made with `textures.Later`, goes to the
  graphics card when it is first drawn, so both can be made on another thread.
- **Fading solid things:** a tint's alpha dissolves an opaque body, and its shadow with
  it. The hunter's blink after a hit, the slabs and the bosses' vanishing use it.
- **`Renderer3D.shadow_near`:** shadows can start at a distance, so a side view doesn't
  spend a shadow map on the empty space in front of it.
- **Less work a frame:** uniforms, textures and culling are only sent when they change.
  This helps every engine game.
- **Faster shapes and noise** in `mesh.py` and `procedural.py`, with the same results.

### Performance

- **CPU work:** the busiest moment tried, the Duchess with seven more spectres and
  sixteen shots, takes 10 to 12 ms of Python a frame on the development machine, HUD
  included. It was 14 to 16 ms before this phase's changes to the engine. A walk down
  the street takes a little less.
- **Draws:** up to about 180 things in view, drawn again into the shadow map and the
  mirrored floor.
- **Not yet measured on real hardware.** The development machine has no GPU, so the
  60 fps target still has to be checked on a real one; LOCAL_TESTING.md has the steps.
  Python takes more of each frame here than in the first three remakes, so the
  Playtest phase will look at it again.

### Left for later phases

- **Feel** (done, see [below](#phase-3-feel)): effects in 3D, spectres that are seen
  out as they die, sound for each place, the blaster and the spectres, camera kicks
  and gamepad rumble.
- **Interface** (done, see [below](#phase-4-interface)): the full HUD with motion, the
  stage menu with pictures of the places, start and end panels, results and the
  launcher's cover.
- **Playtest** (done, see [below](#phase-5-playtest)):
  - bots measuring how each stage plays;
  - Endless, which reached full difficulty in about a minute, and kills that scored
    nothing;
  - the ladders of the built maps, whose every rung counted as a ladder's top.

## Phase 3: Feel

![Twelve moments: a landing, the charged beam, three spectres banished, a shade's charge, a book, a bottle and a brass kettle smashed, a slab caving in, a lantern lit, the hunter fallen, pillars of light landing, a boss losing a third of itself, a boss banished, and the gate](media/spectre-hunter-feel.jpg)

### Sound

Both windows get the new sound, made in code (`games/spectre_hunter/sound.py`).

- **Six places, six airs:**

  | Place | All the time | Now and then, far off |
  |---|---|---|
  | Lamplit streets | Night air between houses, gas lamps humming | A dog howling |
  | Graveyard | Damp wind in long grass, two crickets | An owl |
  | Manor | A big closed room and the clock in its hall | A creaking board |
  | Rooftops | High wind, whistling round the chimneys in the gusts | A crow |
  | Vaults | Water running somewhere in the dark | A drip |
  | The last stage | Low strings, a long way away | Thunder behind the hills |

- **The blaster** hums as it charges, from low to bright, and a chime says it is full.
  A bolt that meets a wall pings off it.
- **Spectres are heard where they are.** The nearest wisp flutters and the nearest
  poltergeist moans, each to its own side and louder as it nears. A shade growls
  before it charges, a bat flaps and squeaks before it dives. Those off the screen are
  faint, and those far off are silent.
- **Each spectre goes out with a sound of its own:** a wisp is snuffed, a shade
  groans, a poltergeist wails, a bat squeaks. What a poltergeist throws breaks as
  what it is: paper, glass or brass.
- **Bosses:** the Duchess laments and the Regent rings like ice, louder as they lose
  their strength. An iron gate slams when the arena is sealed and when they fall, their
  spells gather with a rising note, and the pillars land with a thud.
- **Footfalls** keep time with the stride, one foot then the other, on stone, grass,
  carpet or slate, on wood along a platform, and a creak a rung up a ladder.
- **A hitstop** no longer leaves a hole: the continuous sounds hold through it.

### The hunter

- **Turning round** takes a tenth of a second, by way of facing you.
- **Poses blend** into one another over a tenth of a second.
- **Squash and stretch:** a stretch on the way up, a squash on landing, deeper for a
  harder one.
- **The blaster** comes up as a shot charges and goes down again afterwards. A shot
  never waits for any of this: it points where you aim on the frame it is fired.
- **Falling:** the hunter goes down over a third of a second instead of at once. In
  Endless, where the rules stop with the last heart, the figure still falls to the
  ground.
- **A cleared stage:** the hunter walks into the gate's light and is gone.

### How spectres go

They used to vanish on the frame they were hit. Now each is seen out for a third to
four fifths of a second, and can neither hurt nor be hurt while it goes:

- a **wisp** is drawn up into nothing and its fire scatters;
- a **shade's** robe sinks empty to the floor as the dark pours out of it;
- a **poltergeist** is wrung out, spinning;
- a **bat** tumbles to the ground.

A spectre that is hit but not banished flinches away from the shot.

### Camera

- **Knocks:** a charged beam, a hard landing, a hit and a boss's rush each knock it
  the way they push, and it springs back within a third of a second.
- **Endings:** it eases in a little (7.5% of its distance) on a fallen hunter, a
  dying boss and a cleared stage. Hearts, words and aiming follow it.
- **Reduced motion:** no knocks and no easing in, and the rooftops' leaves drift
  slowly.

### Effects in the 3D world

`games/spectre_hunter/effects3d.py`. Every flash is a real light that falls on the
walls and whoever stands near.

| Moment | Effect |
|---|---|
| Footfalls, leaps and landings | Dust in the colour of the place, more for a harder landing; blades of grass in the graveyard, drops of water in the vaults |
| Turning at a run | Dust skids off the heel |
| A bolt | A flare, sparks and a curl of lamp smoke; embers trail behind it, and sparks fly back off a wall |
| Charging | Specks of light drawn into the blaster, amber to ice blue, and a ring when it is full |
| The beam | A flare and a ring, light left hanging along its whole path, sparks and smoke where it ends |
| A spectre banished | A ring and a flash in its own colour, with embers, dark smoke or scraps of wing |
| A shade's charge | Dust off its hem and the dark streaming behind it; chips off the wall it hits |
| What a poltergeist throws | A book's pages flutter down, a bottle bursts into glass, a kettle throws sparks and steam |
| A loose slab | Grit falls from under it, then it goes down in pieces |
| A lantern, a heart, a full lantern of oil | Light catches and rises |
| The hunter hurt, fallen and back again | Sparks the way it is knocked; the last light of the lantern scatters; light gathers from the ground |
| A boss's spells | Light drawn in as each gathers, a ring as orbs leave, dust and chips under each pillar, smoke as it vanishes and rushes |
| A boss losing a third of itself, and banished | Rings that follow it, embers and a great flash; at the end three rings, sparks and a rain of light |

- **What drifts in the air:** moths round the street lamps, fireflies over the graves,
  dust in the manor's moonlight, leaves over the roofs, drips that ripple in the
  vaults, and pale ash rising at the last. It is worked out from the time alone, in
  one or two draws.
- **The Particles setting** thins all of this. Rings and flashes, which tell you
  something happened, stay.
- **Engine window only:** the classic window's 2D bursts are switched off there.

### Gamepad rumble

- **Your own shots:** a tick for a bolt, a tap when the charge is full, a kick for the
  beam.
- **Your body:** landings, by how hard; a hit; a long one for a fall.
- **The world:** a slab giving way, a lantern catching, a boss's rush and pillars, and
  the longest of all when a boss is banished.

### Fairness

No rule, number or hit box changed. Sound, rumble, camera and effects use their own
random numbers, so a daily challenge still plays the same in both windows. A new test
plays a boss fight in both, with everything on, and compares every frame.

### Performance

- **CPU work:** the busiest scene tried is the Duchess with seven more spectres, sixteen
  shots, a spectre banished ten times a second and a beam five times a second, so
  about 400 specks, puffs and chips are in the air. It takes 11 ms of Python a frame
  on the development machine (14 ms for one frame in twenty). The same scene without
  the effects takes 9.4 ms.
- **Draws:** each kind of particle is one draw, so all the effects add at most eight or
  nine.

### Not verified here

- **Sound:** the development machine has no audio device. The loops are tested for
  seams, level and offset, but nobody has listened to them yet.
- **Rumble:** not tried on a real gamepad.
- **Frame rate:** not yet measured on a real GPU.

LOCAL_TESTING.md lists what to check. `python tools/spectre_hunter_shots.py --feel`
stages the moments above and saves the sheet at the top of this section.

## Phase 4: Interface

![Fourteen moments: the stage menu, a locked stage, the start panel for keyboard and for gamepad, a hint, the last heart, a lantern lit, a boss rising and wounded, the hunter down, the points adding up, the results, a radiant Endless run and its end](media/spectre-hunter-interface.jpg)

### The stage menu

`games/spectre_hunter/menu3d.py`:

- **Six cards**, each a picture of its place that the engine rendered from the stage
  itself, with the hunter and the spectres you meet there.
- **The chosen place is live behind the cards.** The view wanders through the real
  stage while you decide. Its picture stands in until the stage is ready, and stays,
  darkened, for a stage that is still locked.
- **The panel below** has the chosen stage's name and what to expect, your best score
  and fastest time, the boss who waits there, and a **Play** button.
- **A map of the whole stage** shows its walls, platforms, ladders and spikes, with
  where you start, every checkpoint lantern, the boss and the gate marked on it.
- **Six lanterns at the top right** light up as you clear the stages, next to the total
  of your best scores.
- **A locked stage** says what opens it, and shakes its head if you ask for it. A stage
  you can play but have not cleared is marked "New".

### The HUD moves

`games/spectre_hunter/hud3d.py`:

- **Hearts:** a lost heart flares and falls away in two halves, a won one pops back in,
  and the last one beats while the edges of the screen glow red.
- **Motes** fly from where you took them to where they count: the tally in Story, the
  lantern in Endless.
- **The lantern bar** fills on a spring and shimmers when it is nearly full. While you
  are radiant it turns gold and runs down with the time left.
- **Score:** it counts up and pops. In Endless it flashes at every hundred metres and
  turns gold past your best.
- **The line to the gate:** a lantern lights on it as you light it in the stage, and
  the gate at its end is a diamond, dull until it opens.
- **Bosses:** a banner names the boss as it rises and says the gate is shut. Its bar
  fills, then loses health in two steps, so you see how much a beam took. When the
  boss is gone, "The gate opens".
- **Hints:** each new thing is explained when you first meet it, twice at most in all:
  shooting, ladders, lanterns, the beam, motes, shades and cracked slabs. A hint shows
  the key for the device in use, and slides down out of a banner's way.
- **On-screen buttons:** the fire button shows the charge as an arc around it, and taps
  ripple where they land.

Words that the HUD now says ("Radiant", "The gate opens", the bosses' names) no longer
float in the engine window. The classic window keeps them.

### Start and end

- **Start panel:** the stage's number, name and what to expect, the controls for the
  device in use, and a breathing prompt. "Daily challenge" is added on a daily.
- **The hunter down:** the title is what did it, with one line on how to avoid it. In
  Story it adds "Back to the last lantern"; in Endless, how far you came.

| What did it | Title | Tip |
|---|---|---|
| A wisp | Snuffed out | Wisps drift towards you. Shoot them before they get close. |
| A bat | Caught by a bat | A bat dives at where you were. Keep moving, or shoot it first. |
| A shade | Run down | A shade stops and winds up before it charges. Jump over it. |
| A poltergeist | Haunted | A poltergeist can't be hurt inside a wall. Wait for it to come out. |
| Something thrown | Struck down | Poltergeists throw at where you stand. Keep moving, or break it with a beam. |
| An orb | Lost to an orb | Your shots break the orbs. |
| A boss's rush | Swept away | A boss that vanishes comes back at the edge and rushes. Jump as it comes. |
| A pillar of light | Struck by moonlight | The light marks the ground before it falls. Step out of it. |
| Spikes | On the spikes | Hold jump for a longer leap. |
| A pit | Lost in the dark | Hold jump for a longer leap. |

- **At the gate:** the points add up one by one (motes, spectres, time, untouched, aim,
  cleared) to the stage's score, with "Your best yet" when it is.

### Results

- **Endless**, in both windows, takes its title and its tip from what ended the run.
- **Story**, in both windows, names the stage, its points and whether they are your best
  yet. The large number is now labelled "All stages", because it is the total of your
  best scores and not this stage's.
- **A press skips ahead** to the results after about a second, in the engine window.
- **The pause menu** has "Choose a stage", so leaving a stage no longer goes through
  the launcher.

### Launcher

The launcher's card, backdrop and preview show cover art the engine rendered from the
game: the hunter firing across the Clockwork roofs at a wisp, a bat and a shade
(`arcadium/assets/covers/spectre_hunter.jpg`, credited in `assets/CREDITS.md`). The
cover drifts slowly; without the file, the old drawing comes back.

### Reduced motion

The hearts, hints and panels appear without sliding, motes do not fly, the score and
the points show at once, and the view behind the menu stands still.

### Fairness

The rules are unchanged, apart from how long an ending stays on screen before the
results (2.6 seconds in Endless and 4.2 at the gate, in the engine window). The HUD and
the menu never use the game's random numbers, and the test that plays a boss fight in
both windows and compares every frame still passes.

### Performance

Python's share of a frame on the development machine:

| Scene | A frame |
|---|---|
| The stage menu, with a place live behind it | 6 ms |
| The HUD alone, in a stage | 0.5 ms |
| The busiest boss fight, with every effect (see [Feel](#performance-1)) | 12 ms |

Moving from card to card never waits for a stage to be made: its picture stays up until
then. The first frame of a place takes up to 26 ms. The slowest frame is the menu's very
first, 136 ms, when it reads the six pictures.

### Not verified here

- **Touch:** the buttons, ripples and cards have not been tried on a touch screen.
- **Frame rate:** not yet measured on a real GPU, the live menu included.

LOCAL_TESTING.md lists what to check. `python tools/spectre_hunter_shots.py --interface`
stages each moment above and saves the sheet at the top of this section; `--places` and
`--cover` render the menu's pictures and the cover again.

## Phase 5: Playtest

![The same jump over both bosses' dash, before and after, with the boxes that hurt drawn on](media/spectre-hunter-playtest.jpg)

### How it was measured

`tools/spectre_hunter_playtest.py` runs the real game logic, on every core, in about
seven minutes. The full tables are in
[spectre-hunter-playtest.md](spectre-hunter-playtest.md).

- **Can everything be reached?** Found from the game's own rules of movement, not by a
  bot: every place the hunter can stand on a map, and every way between them. That
  shows any balcony or mote that is out of reach, and any place with no way on.
- **How do the stages, the bosses and Endless play?** Three bots, each with a reaction
  time and errors of its own:

  | Player | Reacts in | Timing error | Misjudges a place by | Shots a second |
  |---|---|---|---|---|
  | Expert | 0.18 s | 15 ms | 5 px | 5 |
  | Average | 0.28 s | 35 ms | 12 px | 4 |
  | Novice | 0.42 s | 70 ms | 24 px | 2.8 |

  They know the way and never tire, so they measure timing, not exploring or attention.
- **How long is there to jump?** Over every width of spikes and pit, a shade's charge
  and the bosses' dash.
- **Do hits look like hits?** The drawn hunter against each drawn spectre, at every
  distance and height, beside the hit boxes.
- **Is a daily the same for everyone?** Dailies met by different bots, at 30, 60 and 144
  frames a second.

### What it found, and what changed

Everything here changed in both windows.

1. **The bosses' dash could not be jumped.** They crossed the floor standing, taller than
   the hunter can jump: there were 17 ms to jump it in the second phase and none in the
   third. It took nearly every heart lost to a boss.
   - **Change:** they fly flat out, face first, low over the floor. If the hunter is on a
     balcony, they come along the balcony. A boss shot into its next phase in the middle
     of a dash reels out of it, and hurts nobody while it can't be hurt itself.
   - **Result:** 317 ms to jump it in every phase, after 600 to 720 ms of warning.
   - **Between attacks** they drift at a limited speed, so they no longer sweep over the
     hunter. The Regent's pillars of light always leave room to stand between two.
2. **Some spikes were wider than a jump.** Five tiles can't be crossed in one leap, and
   four leave 68 ms.
   - **Change:** no spikes are wider than three tiles, which leaves 205 ms.
3. **Seventeen balconies and three motes were out of reach**, in stages 3 to 6.
   - **Change:** lower balconies, and a ladder where one was missing. Stages 5 and 6 each
     have three motes more.
   - **Result:** everything can be reached, and there is no dead end.
4. **Every rung of a ladder counted as its top.** The hunter could stand on any rung, and
   a jump beside a ladder caught it.
   - **Change:** only the top can be stood on. On a ladder, Up climbs; the jump key, or Up
     with a direction, jumps off. Running past a ladder, a jump goes past it. In the air, a
     held Up still catches one, for those who jump at a ladder on purpose.
5. **One fall in Endless could cost every heart.** After a fall the hunter goes back to the
   last safe ground. In Endless the view only goes forward, so that ground could be out of
   it, and the edge of the view then pushed the hunter along: often over the pit again,
   every half second, until the lantern went out.
   - **Change:** the hunter comes back on the first safe ground still in view.
   - **Result:** a fall costs one heart. A test plays the case that used to cost all five.
6. **Endless was at its hardest after about 75 seconds, then stayed there.** Three of the
   four expert runs were still going after ten minutes, and banished spectres scored
   nothing.
   - **Change:** the difficulty climbs to its old top at 1,200 m, more than three minutes
     in, and goes on climbing slowly. Harder ground turns up later, and hearts and lanterns
     come further apart. Past 1,200 m a lantern gives one heart, not two. A spectre is
     worth 5 points.
   - **Result:** 23 of 24 runs ended by themselves within ten minutes: a novice's after
     nearly four minutes on average, an expert's after seven and a half.
7. **Daily challenges did not have the same spectres for everyone.** The ground was the
   same, but the difficulty when a spectre was placed, and how it started out, depended on
   how the player had played so far.
   - **Change:** what lives on a stretch of ground depends only on where it is, and each
     spectre has its own random numbers.
   - **Result:** every daily tried is identical for every bot, at every frame rate.
8. **A charging shade hit where there was only air.** Its box stood upright while the
   figure ran bent low.
   - **Change:** in a charge the box is low and ahead, like the figure. The hunter's own box
     now reaches its shoulders instead of its waist, and shots at a boss's face count.
   - **Result:** hits with air showing fell from 16 % to 4 %, and the widest gap from 59 cm
     to 35 cm.

### Difficulty

Before and after, out of four runs a stage and eight fights a boss:

| | Expert | Average | Novice |
|---|---|---|---|
| Stage 2 | 4 → 4 | 4 → 4 | 0 → 4 |
| Stage 3 | 4 → 4 | 4 → 4 | 3 → 4 |
| Stage 5 | 4 → 4 | 1 → 4 | 0 → 4 |
| Stage 6 | 4 → 4 | 4 → 4 | 2 → 4 |
| The Mourning Duchess | 8 → 8 | 6 → 8 | 0 → 8 |
| The Pale Regent | 4 → 8 | 0 → 8 | 0 → 5 |

Every bot cleared stages 1 and 4 both before and after. The bots themselves got better at
ladders and at loose slabs between the two, so part of the change in the stages is theirs.
The spikes in stages 2 and 5 and the bosses' dash were the game's.

- **The last boss is the hardest thing in Story**, as it should be: it beat a novice three
  times in eight, mostly with its falling light.
- **Endless:** the median run is 2,776 m for the expert, 2,168 m for the average player and
  1,238 m for the novice. Thrown objects, falls and poltergeists cost the most hearts.
- **Not modelled:** exploring for motes, and attention. Human playtesting has to judge
  those.

### Found in review

An independent review of the code found two faults, both fixed:

- a boss shot into its next phase during a dash stood up at once, and could hit someone
  who had just jumped it;
- standing on the very edge of a balcony was safe from the dash.

It found nothing else that changes the game.

### Frame cost

On the development machine, Python's share of a frame:

| Scene | A frame (one in twenty takes longer than) |
|---|---|
| The busiest boss fight, with every effect | 9.6 ms (13 ms) |
| Endless | 6.2 ms (8.8 ms) |
| Game logic alone, in Endless | 0.1 ms |

The boss fight cost the same before this phase, measured on the same machine. At 60 fps a
frame has 16.7 ms. The development machine has no GPU, so 60 fps still has to be confirmed
on real hardware.

### Status against the Rebuild criteria

| Criterion | Status |
|---|---|
| Story and Endless playable end to end on the engine, with daily challenges, trophies and saves | Done; covered by tests, and played through by the bots |
| The six stages look like their mood-board frames | Done |
| Fair hits: shots, spikes, orbs and touches connect when they visibly do | Done; measured above |
| Same balance, with tests pinning positions and sizes | Done, with measured changes in both windows: the list above |
| No stalls: stages load ahead, and Endless grows without a hitch | Done on the development machine |
| 60 fps in the local tests | **Not yet confirmed:** needs a real GPU. Use LOCAL_TESTING.md, D16 and D19 |
