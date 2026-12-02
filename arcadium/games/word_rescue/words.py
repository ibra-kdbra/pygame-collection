"""Word lists for Word Rescue: common lower-case English words, 4-10 letters."""


def _words(text: str) -> list[str]:
    return text.split()


ANIMALS = _words("""
antelope badger bison buffalo camel cheetah chicken cobra cougar coyote crab crocodile dingo dolphin donkey eagle
falcon ferret flamingo frog gazelle gecko giraffe goat goose gorilla hamster hedgehog heron hippo hornet horse
hyena iguana jaguar kangaroo koala lemur leopard lizard llama lobster meerkat monkey moose narwhal newt ocelot
octopus otter oyster panda panther parrot peacock pelican penguin pigeon rabbit raccoon reindeer rhino salmon
seahorse shark sheep sloth snail spider squirrel stork swan tiger toucan turkey turtle walrus weasel whale wombat
zebra
""")

SPACE = _words("""
airlock asteroid aurora astronaut binary booster capsule cluster cockpit comet corona cosmic cosmos crater crescent
dwarf eclipse ecliptic equinox galaxy gamma gravity helmet horizon launch liftoff lunar magnet meteor mission
module moon nebula nova orbit oxygen payload starship phase photon planet plasma probe pulsar quasar radiation
rocket rover satellite shuttle solar solstice starlight station stellar stardust sunspot supernova telescope
thruster universe vacuum vortex weightless zenith countdown landing
""")

FOOD = _words("""
almond apple avocado bacon banana beans berry biscuit bread broccoli brownie burger butter cabbage caramel carrot
cashew celery cereal cheese cherry chocolate cinnamon coconut cookie cracker cream cucumber cupcake donut garlic
ginger grape honey lemon lentil lettuce mango melon muffin mushroom noodle olive omelet onion orange pancake papaya
pasta peach peanut pepper pizza popcorn potato pretzel pumpkin radish salad sandwich sausage spinach steak sugar
taco tomato turnip vanilla waffle walnut yogurt pistachio
""")

NATURE = _words("""
avalanche blizzard breeze canyon cavern cliff cloud coral creek desert dune fjord forest geyser glacier harvest
island jungle lagoon lake lightning meadow mist mountain ocean oasis pebble prairie rainbow reef river savanna
shadow snowflake spring storm sunrise sunset swamp thunder tide tornado tundra valley volcano waterfall willow
wind blossom thicket orchard marsh moss summit harbor
""")

CATEGORIES = {"Animals": ANIMALS, "Space": SPACE, "Food": FOOD, "Nature": NATURE}
LABELS = {"Animals": "Animal", "Space": "Space", "Food": "Food", "Nature": "Nature"}


def pool(mode: str) -> list[tuple[str, str]]:
    """(word, category) pairs for a mode; Mixed uses every list."""
    names = list(CATEGORIES) if mode == "Mixed" else [mode]
    seen = set()
    out = []
    for name in names:
        for w in CATEGORIES[name]:
            if w not in seen:
                seen.add(w)
                out.append((w, name))
    return out
