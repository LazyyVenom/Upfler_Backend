from dataclasses import dataclass


@dataclass(frozen=True)
class PetSpeciesSeed:
    id: str
    name: str
    title: str
    description: str
    perk: str
    starter_available: bool
    sort_order: int

    @property
    def unlock_card_id(self) -> str | None:
        return None if self.starter_available else f"pet_{self.id}"


PET_SPECIES: list[PetSpeciesSeed] = [
    PetSpeciesSeed(
        "fox",
        "Kitsune Fox",
        "The Focus Spark",
        "A nimble flame-tailed fox that thrives on task momentum and deep concentration.",
        "+15% XP from tasks",
        True,
        0,
    ),
    PetSpeciesSeed(
        "kitty",
        "Cyber Kitty",
        "The Streak Sentinel",
        "A sharp, cybernetic feline obsessed with daily routine and habit completion.",
        "+1 treat per habit completed",
        True,
        1,
    ),
    PetSpeciesSeed(
        "shiba",
        "Pixel Shiba",
        "The Loyal Guardian",
        "A cheerful, resolute pup whose loyalty protects your streaks and spirits.",
        "+1 bond on every feed, pat and visit",
        True,
        2,
    ),
    PetSpeciesSeed(
        "tabby",
        "Tabby Cat",
        "The Cozy Hunter",
        "A warm orange tabby who curls up beside you while you focus and pounces on every finished session.",
        "+1 treat per focus session",
        True,
        3,
    ),
    PetSpeciesSeed(
        "owl",
        "Astral Owl",
        "The Cosmic Scholar",
        "A wise nocturnal companion that loves daily reflections and deep learning.",
        "+25% XP from learnings, double pet XP from learnings",
        False,
        4,
    ),
    PetSpeciesSeed(
        "dragon",
        "Ember Dragon",
        "The Steadfast Flame",
        "A patient ember-scaled dragon kindled by steady discipline, whose flame grows brighter with every task, habit and focus session.",
        "+10% XP from tasks, habits and focus",
        False,
        5,
    ),
]
