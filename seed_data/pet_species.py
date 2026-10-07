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
        "+15% Active Task XP & momentum boosts",
        True,
        0,
    ),
    PetSpeciesSeed(
        "kitty",
        "Cyber Kitty",
        "The Streak Sentinel",
        "A sharp, cybernetic feline obsessed with daily routine and habit completion.",
        "+20% Habit Streak defense & bonus treats",
        True,
        1,
    ),
    PetSpeciesSeed(
        "shiba",
        "Pixel Shiba",
        "The Loyal Guardian",
        "A cheerful, resolute pup whose loyalty protects your streaks and spirits.",
        "+10% Bond gains & daily check-in gifts",
        True,
        2,
    ),
    PetSpeciesSeed(
        "owl",
        "Astral Owl",
        "The Cosmic Scholar",
        "A wise nocturnal companion that loves daily reflections and deep learning.",
        "+25% Learnings XP & night focus bonus",
        False,
        3,
    ),
    PetSpeciesSeed(
        "dragon",
        "Shenron Dragon",
        "The Divine Wish Dragon",
        "An ancient serpentine dragon summoned through unwavering discipline, granting immense momentum and soaring vitality.",
        "+30% All XP & 7 Dragon Balls celestial aura",
        False,
        4,
    ),
]
