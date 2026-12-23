"""Word lists for Word Rescue: common lower-case English words, 4-10 letters, grouped by category.

Every word is an everyday common noun (no names, brands or places). Difficulty is not
about length: ``hardness`` rates how awkward a word is to guess from letter frequency, and
``pick`` walks up that scale as a run goes on.
"""

from __future__ import annotations

from functools import lru_cache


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
puppy piglet tadpole calf hound
""")

SPACE = _words("""
airlock asteroid astronaut aurora binary booster capsule celestial cluster cockpit comet corona cosmic cosmos
countdown crater crescent debris dwarf eclipse equinox exoplanet flare galaxy gamma gravity helium helmet horizon
hydrogen impact lander launch liftoff lunar magnet meteor meteorite mission module moon moonlight nebula neutron nova
orbit orbital oxygen parsec payload phase photon pilot planet plasma probe pulsar quasar radar radiation radio reactor
rocket rover satellite shuttle signal solar solstice spacecraft spacewalk spectrum starlight station stellar stardust
sunspot supernova telescope thruster transit universe vacuum vortex weightless zenith zodiac antenna apogee array
atmosphere axis beacon cargo cabin console crew dock engine fuel hull infrared optics panel
perigee reentry scanner sensor shield sphere sunlight sunrise sunset tether thrust tracking trajectory
twilight velocity visor wavelength window wormhole
""")

FOOD = _words("""
almond apple apricot avocado bacon bagel banana barley basil  beet berry biscuit blueberry bread broccoli brownie
burger butter cabbage cake candy caramel carrot cashew celery cereal cheese cherry chestnut chili chocolate cinnamon
clove cocoa coconut coffee cookie corn cracker cream crepe croissant cucumber cupcake curry custard dates dessert
donut dumpling eggplant flour fries fudge garlic ginger grape grapefruit gravy guava honey hummus jelly juice kale
ketchup lasagna lemon lentil lettuce lime lollipop macaroni mango maple meatball melon milk millet mint muffin
mushroom mustard noodle nutmeg oatmeal olive  onion orange oregano pancake papaya parsley pasta pastry peach
peanut pear peas pecan pepper pickle pineapple pistachio pizza plum popcorn potato pretzel pudding pumpkin quinoa
radish raisin raspberry rice risotto salad salsa sandwich sauce sausage sesame sherbet smoothie soup spaghetti spinach
strawberry sugar sundae sushi syrup taco tangerine thyme toast tofu tomato tortilla truffle turnip vanilla vinegar
waffle walnut watermelon wheat yogurt zucchini bean bowl broth brunch buffet burrito casserole cheddar chowder cobbler
dinner dough feast filling frosting grill hazelnut icing lunch mashed meal menu nugget oats omelette platter porridge
ravioli recipe roast  skillet snack stew stuffing sweet toffee topping wrap
""")

NATURE = _words("""
avalanche bamboo beach birch blizzard blossom boulder branch breeze brook bush cactus canyon cave cavern cedar cliff
cloud clover coast cove creek crystal current dawn delta desert dune dusk earthquake estuary fern field fjord flood
forest fossil frost gale geyser glacier glade grass gravel grove gust harbor harvest hail hill hurricane iceberg
island jungle lagoon lake landscape lava leaf lichen lightning lily marsh meadow mesa mist monsoon moss mountain oasis
ocean orchard pebble petal pine plain plateau pond prairie puddle quarry rain rainbow rainforest rapids reef ridge
river rock root sand savanna seashell season shadow shore shower slope snow snowflake soil spring spruce steam storm
stream summit swamp thicket thunder tide timber tornado trail tundra valley vine volcano waterfall wetland whirlwind
wildflower willow wind winter woodland acorn alpine bark blade bloom bough brush burrow canopy cascade cliffside
cottonwood dell drizzle dust ember fire firewood flint flower foliage fountain  gorge hedge hollow icicle
inlet knoll limestone lotus mound moor moonlit nest orchid outcrop palm peak pinecone plant pollen pool poppy rapid
redwood ripple sapling sandbar seaweed sequoia shade shrub sleet slush snowdrift springtime stone sunbeam thistle
thorn tidal treetop trunk twig vale vapor vista weed wildfire windstorm zephyr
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
switch tablet tape thread toothbrush tray trophy tweezers wire yarn zipper
""")

TRAVEL = _words("""
airport airplane anchor backpack baggage bicycle boat border bridge campsite canoe captain carriage compass cruise
customs driver ferry flight galleon helicopter highway hotel journey kayak landmark luggage metro motorbike museum
passport platform postcard railway rickshaw sailboat scooter seatbelt sidewalk skyscraper submarine subway suitcase
taxi terminal ticket tourist tractor traffic trailer train tram trolley truck tunnel vacation voyage wagon yacht
adventure airline aisle arrival ballast biplane boarding boardwalk breakwater bunk caravan checkpoint coach commuter
crossing deck departure dockyard exit expedition fare freeway gangway gate glider guide hangar hiking hostel
hovercraft itinerary jetty junction lane lifeboat lighthouse lobby locomotive monorail motel overpass parachute
parking pier pavilion porthole railcar resort runway saddle sailor scenic schedule seaport signpost skiff souvenir
steamer stopover streetcar suburb sunroof tailwind tandem  tollbooth trailhead tramway travel trek turnpike
underpass vessel viaduct wharf windshield wingspan
""")

CATEGORIES = {"Animals": ANIMALS, "Space": SPACE, "Food": FOOD, "Nature": NATURE, "Home": HOME, "Travel": TRAVEL}
LABELS = {"Animals": "Animal", "Space": "Space", "Food": "Food", "Nature": "Nature", "Home": "Home", "Travel": "Travel"}

MODES = ["Mixed", "Animals", "Space", "Food", "Nature", "Home", "Travel"]
MIN_LEN, MAX_LEN = 4, 10

# Typical English letter frequency in percent; the rarer a letter, the harder it is to find by guessing.
_FREQ = dict(zip("etaoinshrdlcumwfgypbvkjxqz",
                 (12.7, 9.1, 8.2, 7.5, 7.0, 6.7, 6.3, 6.1, 6.0, 4.3, 4.0, 2.8, 2.8, 2.4, 2.4, 2.2, 2.0, 2.0, 1.9,
                  1.5, 1.0, 0.8, 0.15, 0.15, 0.1, 0.07), strict=True))


def hardness(word: str) -> float:
    """How awkward a word is to guess. Fitted to simulated guessers: rare letters and few distinct letters make a
    word harder, and a longer word is easier (more of it falls out of each right guess)."""
    letters = set(word)
    rarity = sum(max(0.0, 5.5 - _FREQ[c]) for c in letters)
    rare_count = sum(1 for c in letters if _FREQ[c] < 2.5)
    thin = 1.0 if sum(1 for c in letters if c in "aeiou") <= 1 else 0.0   # the usual first guesses give little
    return 0.41 * rarity + 0.64 * rare_count + 0.3 * thin - 0.55 * len(letters) - 0.44 * len(word) + 0.12 * (
        len(word) - len(letters))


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


def target_level(solved: int) -> float:
    """Where on the easy-to-hard scale (0..1) the next word should sit, given words solved this run."""
    return min(0.95, 0.1 + 0.05 * solved)


def pick(mode: str, solved: int, used: set[str], rng) -> tuple[str, str]:
    """Choose the next word near the run's difficulty level, never repeating one until the band runs dry."""
    order = ranked(mode)
    n = len(order)
    centre = target_level(solved) * (n - 1)
    half = max(12.0, 0.12 * n)                  # a band wide enough that runs differ and repeats stay rare
    lo, hi = int(max(0, centre - half)), int(min(n, centre + half + 1))
    if solved < 3:
        # the first words also teach the game: long, friendly words only
        band = [wc for wc in order[lo:hi] if len(wc[0]) >= 5]
    else:
        band = list(order[lo:hi])
    options = [wc for wc in band if wc[0] not in used]
    if not options:
        options = [wc for wc in order if wc[0] not in used and abs(order.index(wc) - centre) <= 3 * half]
    if not options:
        used.clear()
        options = band or list(order)
    word, cat = rng.choice(options)
    used.add(word)
    return word, cat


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
    """Wrong guesses allowed per word: six at first, fewer once the player has found their feet."""
    return 6 - min(2, solved // 5)
