"""Word lists for Word Rescue: common lower-case English words, 4-10 letters, grouped by category.

Every word is an everyday common noun (no names, brands or places). Difficulty is not
about length: ``hardness`` rates how awkward a word is to guess, and ``Deal`` walks up that
scale as a run goes on.
"""

from __future__ import annotations

import math
import random
from functools import lru_cache
from itertools import pairwise


def _words(text: str) -> list[str]:
    return text.split()


ANIMALS = _words("""
aardvark alpaca antelope armadillo badger beaver bison buffalo camel caribou cheetah chipmunk cougar coyote deer dingo
dolphin donkey elephant ferret gazelle gerbil giraffe goat gopher gorilla hamster hedgehog hippo horse hyena jackal
jaguar kangaroo koala lemur leopard lion llama lynx manatee meerkat mongoose monkey moose mouse narwhal ocelot opossum
orangutan otter panda panther platypus pony porcupine rabbit raccoon reindeer rhino seal sheep skunk sloth squirrel
stoat tapir tiger walrus warthog weasel whale wolf wolverine wombat zebra albatross blackbird bluejay budgie canary
cardinal chicken cockatoo condor crane crow cuckoo dove duck eagle falcon finch flamingo goose hawk heron ibis kestrel
kingfisher kiwi lark magpie mallard osprey ostrich parakeet parrot partridge peacock pelican penguin pheasant pigeon
puffin quail raven robin rooster seagull sparrow starling stork swallow swan thrush toucan turkey vulture woodpecker
wren alligator chameleon cobra crocodile gecko iguana lizard python salamander tortoise toad turtle viper frog newt
anchovy barracuda carp catfish clam clownfish crab goldfish haddock herring jellyfish lobster mackerel minnow octopus
oyster perch piranha prawn salmon sardine seahorse shark shrimp snapper squid starfish stingray swordfish trout urchin
beetle butterfly cricket dragonfly firefly flea hornet ladybug locust mantis mosquito moth scorpion snail spider
termite wasp worm centipede cicada bumblebee cockroach weevil gnat bear boar bull coral lamb mule fawn foal kitten
puppy piglet tadpole calf hound baboon bird chimpanzee chinchilla dinosaur duckling fish gosling hare macaw mammoth
mole tuna
""")

SPACE = _words("""
airlock asteroid astronaut aurora booster capsule cluster cockpit comet corona cosmos countdown crater crescent debris
dwarf eclipse equinox exoplanet flare galaxy gamma gravity helium helmet horizon hydrogen impact lander launch liftoff
magnet meteor meteorite mission module moon moonlight nebula neutron nova orbit oxygen parsec payload phase photon
pilot planet plasma probe pulsar quasar radar radiation radio reactor rocket rover satellite shuttle signal solstice
spacecraft spacewalk spectrum starlight station stardust sunspot supernova telescope thruster transit universe vacuum
vortex zenith zodiac antenna apogee array atmosphere axis beacon cargo cabin console crew dock engine fuel hull optics
panel perigee reentry scanner sensor shield sphere sunlight sunrise sunset tether thrust tracking trajectory twilight
velocity visor wavelength wormhole alien altitude antimatter astronomer blastoff centrifuge chamber commander
controller core cosmonaut craft crewmate cyborg darkness descent discovery dish distance dome drone energy equator
exhaust explorer explosion eyepiece fireball flyby force frontier fusion gantry gyroscope habitat halo hatch ignition
infinity invader jetpack joystick landing laser lens light mass matter meteoroid monitor moonbeam moonrise moonwalk
mothership navigator night nucleus observer orbiter outpost particle pressure propulsion robot rotation science
scientist simulator spaceport spaceship spacesuit speed spin spiral splashdown star stargazer starship suit sunshine
surface system tail takeoff tank theory touchdown tracker turbine void warp wave weight world aerospace atom beam belt
burst collision computer daylight density detector drift element emptiness experiment formula freefall future giant
hazard keypad layer magnetism message molecule motion origin phenomenon physics portal power research ring sample
silence siren spark stage technology time vector zone
""")

FOOD = _words("""
almond apple apricot avocado bacon bagel banana barley basil beet berry biscuit blueberry bread broccoli brownie
burger butter cabbage cake candy caramel carrot cashew celery cereal cheese cherry chestnut chili chocolate cinnamon
clove cocoa coconut coffee cookie corn cracker cream crepe croissant cucumber cupcake curry custard dates dessert
donut dumpling eggplant flour fries fudge garlic ginger grape grapefruit gravy guava honey hummus jelly juice kale
ketchup lasagna lemon lentil lettuce lime lollipop macaroni mango maple meatball melon milk millet mint muffin
mushroom mustard noodle nutmeg oatmeal olive onion orange oregano pancake papaya parsley pasta pastry peach peanut
pear peas pecan pepper pickle pineapple pistachio pizza plum popcorn potato pretzel pudding pumpkin quinoa radish
raisin raspberry rice risotto salad salsa sandwich sauce sausage sesame sherbet smoothie soup spaghetti spinach
strawberry sugar sundae sushi syrup taco tangerine thyme toast tofu tomato tortilla truffle turnip vanilla vinegar
waffle walnut watermelon wheat yogurt zucchini bean bowl broth brunch buffet burrito casserole cheddar chowder cobbler
dinner dough feast filling frosting grill hazelnut icing lunch meal menu nugget oats omelette platter porridge ravioli
recipe roast skillet snack stew stuffing sweet toffee topping wrap beef breakfast cheesecake chutney crumble crust
drink fruit garnish gumdrop hamburger hotdog jellybean kebab leek lemonade loaf marinade marmalade mayonnaise meat
milkshake nachos nectarine paprika relish rhubarb saffron salt scone seafood seed shallot shortcake soda sorbet spice
sprinkles sprout squash steak tart trifle vegetable wafer yolk
""")

NATURE = _words("""
avalanche bamboo beach birch blizzard blossom boulder branch breeze brook bush cactus canyon cave cavern cedar cliff
cloud clover coast cove creek crystal current dawn delta desert dune dusk earthquake estuary fern field fjord flood
forest fossil frost gale geyser glacier glade grass gravel grove gust harbor harvest hail hill hurricane iceberg
island jungle lagoon lake landscape lava leaf lichen lightning lily marsh meadow mesa mist monsoon moss mountain oasis
ocean orchard pebble petal pine plain plateau pond prairie puddle quarry rain rainbow rainforest rapids reef ridge
river rock root sand savanna seashell season shadow shore shower slope snow snowflake soil spring spruce steam storm
stream summit swamp thicket thunder tide timber tornado trail tundra valley vine volcano waterfall wetland whirlwind
wildflower willow wind winter woodland acorn bark blade bloom bough brush burrow canopy cascade cliffside cottonwood
dell drizzle dust ember fire firewood flint flower foliage fountain gorge hedge hollow icicle inlet knoll limestone
lotus mound moor nest orchid outcrop palm peak pinecone plant pollen pool poppy rapid redwood ripple sapling sandbar
seaweed sequoia shade shrub sleet slush snowdrift springtime stone sunbeam thistle thorn treetop trunk twig vale vapor
vista weed wildfire windstorm zephyr autumn cloudburst daisy dandelion dewdrop driftwood drought earth ecosystem
evergreen foothill grassland heather hillside lakeside landslide lavender magnolia mudslide pasture peninsula raindrop
riverbank riverbed rose rosebud sandstorm stalk stem stump sunflower tree tulip violet whirlpool wilderness woods
""")

HOME = _words("""
apron armchair attic balcony basket bathtub bedroom blanket blender bookcase bottle broom bucket cabinet candle carpet
ceiling chair chimney closet clock comb cotton couch cupboard curtain cushion desk doorbell drawer dresser faucet
fence fireplace floor fork frame freezer furniture garage garden gloves hallway hammer hanger heater hinge jacket
jeans kettle kitchen knife ladder lamp laundry lawn mattress mirror napkin needle nightstand oven pantry pencil pillow
pitcher plate porch quilt radiator razor roof scarf scissors shelf shirt shovel sink skirt slippers sofa spoon stairs
stool stove sweater table teapot thermos towel toaster toolbox umbrella vase wallet wardrobe washer wrench alarm album
bakery basement bench blinds boots bookshelf button calendar camera carton chalk charger cleaner coaster collar cooler
crayon cutlery dishwasher doorknob doormat dustpan eraser filter flashlight folder footstool glasses glue handle hook
hose iron jewelry keychain lantern lighter locker marker mailbox microwave notebook outlet paintbrush paper pliers
pocket poster printer puzzle rake ribbon ruler sandpaper saucer screw sheet shoes shutter sponge staple stapler stitch
switch tablet tape thread toothbrush tray trophy tweezers wire yarn zipper armrest bath bathrobe beanbag bedspread
bell bookend bookmark bulb cellar chandelier chest coat cooker corkscrew cradle crib detergent dishcloth door doorstep
duster duvet envelope flowerpot fridge gutter hairbrush hairdryer hamper headboard house kennel keyhole lampshade
laptop latch letterbox lightbulb lock magazine mitten nail newspaper nursery padlock paint patio phone photograph
piano picture pipe playroom plug remote robe shampoo shed soap socket spatula speaker stairway stepladder stereo
string teacup teaspoon telephone television thimble tissue toilet tool toothpaste torch wallpaper whisk window
workbench workshop
""")

TRAVEL = _words("""
airport airplane anchor backpack baggage bicycle boat border bridge campsite canoe captain carriage compass cruise
customs driver ferry flight galleon helicopter highway hotel journey kayak landmark luggage metro motorbike museum
passport platform postcard railway rickshaw sailboat scooter seatbelt sidewalk skyscraper submarine subway suitcase
taxi terminal ticket tourist tractor traffic trailer train tram trolley truck tunnel vacation voyage wagon yacht
adventure airline aisle arrival ballast biplane boarding boardwalk breakwater bunk caravan checkpoint coach commuter
crossing deck departure dockyard exit expedition fare freeway gangway gate glider guide hangar hiking hostel
hovercraft itinerary jetty junction lane lifeboat lighthouse lobby locomotive monorail motel overpass parachute
parking pier pavilion porthole railcar resort runway saddle sailor schedule seaport signpost skiff souvenir steamer
stopover streetcar suburb sunroof tailwind tandem tollbooth trailhead tramway travel trek turnpike underpass vessel
viaduct wharf windshield wingspan airfield airliner airship alley ambulance atlas avenue barge binoculars boulevard
brochure buggy bypass cart catamaran chauffeur city clipper conductor convoy corridor country cyclist detour dinghy
driveway embassy engineer escalator footpath foghorn gondola guidebook headlight hiker hitchhiker holiday layover
limousine liner lodge mast milestone minibus minivan moped motorist paddle passage passenger path pathway pedal
pedestrian pickup pilgrim plane porter propeller raft railroad ramp rental road roadside roundabout route rowboat
rudder sail sedan ship shipyard shortcut sign sled sleeper sleigh snowmobile speedboat stagecoach steering street
taxicab tent toll tour tourism town transfer transport tugboat unicycle vehicle village visa visitor walkway waterway
wheel wheelchair
""")

# Words that fewer people have ready: they may know them, but would not think of them soon.
LESS_KNOWN = frozenset(_words("""
aardvark antimatter apogee array ballast barracuda biplane bough breakwater broth caribou carp cascade catamaran
centrifuge chowder chutney cicada clipper clove coaster cobbler cockatoo condor convoy corona cottonwood crepe cutlery
dell dinghy dingo dockyard ember equinox estuary exoplanet fjord flint footstool gale galleon gamma gangway gantry
geyser glade gnat gorge gosling guava gyroscope haddock hangar heather hinge ibis inlet itinerary jackal jetty kestrel
kingfisher knoll lagoon lichen macaw mallard manatee marinade mesa millet minnow monsoon moor narwhal nucleus ocelot
opossum optics osprey outcrop papaya paprika parsec pavilion payload pecan peninsula perch perigee photon plateau
platter pliers porthole propulsion puffin pulsar quarry quasar quinoa railcar rhubarb rickshaw risotto rudder saffron
sandbar sapling saucer savanna sequoia shallot sherbet skiff skillet solstice starling stoat stopover sundae tailwind
tandem tapir tether thermos thicket thimble thrush thruster thyme trailhead tramway trifle tundra turnip turnpike
urchin vale viaduct weevil wharf wren zenith zephyr
"""))

CATEGORIES = {"Animals": ANIMALS, "Space": SPACE, "Food": FOOD, "Nature": NATURE, "Home": HOME, "Travel": TRAVEL}
LABELS = {"Animals": "Animal", "Space": "Space", "Food": "Food", "Nature": "Nature", "Home": "Home", "Travel": "Travel"}

MODES = ["Mixed", "Animals", "Space", "Food", "Nature", "Home", "Travel"]
MIN_LEN, MAX_LEN = 4, 10



@lru_cache(maxsize=1)
def _surprise() -> dict[str, float]:
    """How little each letter is to be expected: from the share of all the game's words that hold it. (Counting letters
    in running text instead makes T and H look far more useful than they are in single nouns.)"""
    every = [w for ws in CATEGORIES.values() for w in ws]
    return {c: -math.log((sum(c in w for w in every) + 1) / (len(every) + 1)) for c in "abcdefghijklmnopqrstuvwxyz"}


def hardness(word: str) -> float:
    """How awkward a word is to guess: about the wrong letters it takes. Fitted to the playtest's players
    (``tools/word_rescue_playtest.py``): uncommon letters and words that do not come to mind make it harder, and length
    makes it easier, as more of it falls out of each right guess."""
    letters = set(word)
    odd = sum(_surprise().get(c, 7.0) for c in letters) / len(letters)
    return 6.0 * odd - 0.23 * len(word) - 0.19 * len(letters) + 1.6 * (word in LESS_KNOWN) - 0.4


def pool(mode: str) -> list[tuple[str, str]]:
    """(word, category) pairs for a mode; Mixed uses every list. Words keep to 4-10 plain letters."""
    names = list(CATEGORIES) if mode == "Mixed" else [mode]
    seen: set[str] = set()
    out = []
    for name in names:
        for w in CATEGORIES[name]:
            if w not in seen and MIN_LEN <= len(w) <= MAX_LEN and w.isascii() and w.isalpha():
                seen.add(w)
                out.append((w, name))
    return out


@lru_cache(maxsize=16)
def ranked(mode: str) -> tuple[tuple[str, str], ...]:
    """The mode's pool ordered from easiest to hardest (ties broken alphabetically so it is stable)."""
    return tuple(sorted(pool(mode), key=lambda wc: (hardness(wc[0]), wc[0])))


# How a run gets harder: words saved so far, and where on the easy-to-hard scale the next one sits. Measured, so that
# a new player saves about five words and nobody goes on for ever (docs/remakes/word-rescue-playtest.md).
CURVE = ((0, 0.0), (10, 0.3), (40, 0.85), (60, 1.0))


def target_level(solved: int) -> float:
    """Where on the easy-to-hard scale (0..1) the next word should sit, given words solved this run."""
    for (a, x), (b, y) in pairwise(CURVE):
        if solved <= b:
            return x + (y - x) * (solved - a) / (b - a)
    return CURVE[-1][1]


class Deal:
    """The words of one run, from its seed.

    A word belongs to its place: the n-th to save is the same for everybody with the same seed, however many words,
    balloons or hints it took them to get there. A word that is lost gets a stand-in, a little easier, from words kept
    apart for that. ``met`` is what the player has seen lately, oldest first: those words come back last.
    """

    SPARE = 8                           # one word in this many is kept apart
    LATELY = 0.5                        # a word counts as met lately until this share of the subject's words has come since
    WIDEST = 2.0                        # how much wider the band of difficulty may get to find others

    def __init__(self, mode: str, seed: int, met=()):
        self.seed = seed
        self.words = ranked(mode)
        self.age: dict[str, int] = {}                               # 0: the last one met
        for i, w in enumerate(reversed(met)):
            self.age.setdefault(w, i)
        rng = random.Random(f"{seed} spare")
        self.spare = {i + rng.randrange(self.SPARE) for i in range(0, len(self.words), self.SPARE)}
        self.line: list = []
        self.used: tuple[dict, dict] = ({}, {})                     # of the line, and of the stand-ins, oldest first

    def word(self, solved: int, lost: int = 0) -> tuple[str, str]:
        """The word that comes after ``solved`` have been saved and ``lost`` lost since the last of them."""
        if lost:
            return self._choose(solved, lost)
        while len(self.line) <= solved:
            self.line.append(self._choose(len(self.line), 0))
        return self.line[solved]

    def _choose(self, place: int, lost: int) -> tuple[str, str]:
        n = len(self.words)
        used = self.used[bool(lost)]
        centre = max(0.0, target_level(place) - 0.08 * lost) * (n - 1)
        half = first = max(12.0, 0.1 * n)           # a band wide enough that runs differ
        never = 10 ** 9
        while True:
            here = range(max(0, math.ceil(centre - half)), min(n, int(centre + half) + 1))
            since = {i: self.age.get(self.words[i][0], never) for i in here if (i in self.spare) == bool(lost) and (lost or i not in used)}
            pick = [i for i, ago in since.items() if ago >= self.LATELY * n]
            if len(pick) < 4 and since and half >= self.WIDEST * first:         # nearly all met lately: those longest ago
                pick = sorted(since, key=lambda i: (-since[i], i))[:max(4, len(since) // 3)]
            if len(pick) >= 4 or half >= self.WIDEST * first:
                # In the order the seed gives, so a stand-in is the same for everybody too, unless they have had it.
                random.Random(f"{self.seed} {place} {lost}").shuffle(pick)
                i = next((i for i in pick if i not in used), None)
                if i is not None:
                    used[i] = None
                    return self.words[i]
            half *= 1.25
            if half > 2 * n:                        # every word there is: those dealt longest ago may come again
                for i in list(used)[:len(used) // 2 + 1]:
                    del used[i]
                half = first


LEVELS = ("Warm-up", "Easy", "Steady", "Tricky", "Hard", "Expert")


def level(solved: int) -> int:
    """Which difficulty band the next word comes from (an index into ``LEVELS``)."""
    return min(len(LEVELS) - 1, int(target_level(solved) * len(LEVELS)))


def level_label(solved: int) -> str:
    """Name of the difficulty band the next word comes from."""
    return LEVELS[level(solved)]


@lru_cache(maxsize=1)
def level_starts() -> tuple[int, ...]:
    """How many words have been solved when each level begins."""
    return tuple(next(n for n in range(100) if level(n) >= i) for i in range(len(LEVELS)))


def balloons_for(solved: int) -> int:
    """Wrong guesses allowed per word: six at first, five from Steady on, four from Hard on."""
    n = level(solved)
    return 6 - (n >= LEVELS.index("Steady")) - (n >= LEVELS.index("Hard"))
