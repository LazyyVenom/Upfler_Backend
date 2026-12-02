from dataclasses import dataclass


@dataclass(frozen=True)
class PetSpeciesSeed:
    id: str
    name: str
    title: str
    description: str
    perk: str
    adopt_cost: int
    sort_order: int


PET_SPECIES: list[PetSpeciesSeed] = [
    PetSpeciesSeed(
        "fox",
        "Kitsune Fox",
        "The Focus Spark",
        "A nimble flame-tailed fox that thrives on task momentum and deep concentration.",
        "+15% XP from tasks",
        3,
        0,
    ),
    PetSpeciesSeed(
        "kitty",
        "Cyber Kitty",
        "The Streak Sentinel",
        "A sharp, cybernetic feline obsessed with daily routine and habit completion.",
        "+1 treat per habit completed",
        3,
        1,
    ),
    PetSpeciesSeed(
        "shiba",
        "Pixel Shiba",
        "The Loyal Guardian",
        "A cheerful, resolute pup whose loyalty protects your streaks and spirits.",
        "+1 bond on every feed, pat and visit",
        3,
        2,
    ),
    PetSpeciesSeed(
        "tabby",
        "Tabby Cat",
        "The Cozy Hunter",
        "A warm orange tabby who curls up beside you while you focus and pounces on every finished session.",
        "+1 treat per focus session",
        3,
        3,
    ),
    PetSpeciesSeed(
        "owl",
        "Astral Owl",
        "The Cosmic Scholar",
        "A wise nocturnal companion that loves daily reflections and deep learning.",
        "+25% XP from learnings, double pet XP from learnings",
        5,
        4,
    ),
    PetSpeciesSeed(
        "dragon",
        "Ember Dragon",
        "The Steadfast Flame",
        "A patient ember-scaled dragon kindled by steady discipline, whose flame grows brighter with every task, habit and focus session.",
        "+10% XP from tasks, habits and focus",
        10,
        5,
    ),
]
