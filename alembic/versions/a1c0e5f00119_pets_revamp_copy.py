"""pets_revamp_copy

Revision ID: a1c0e5f00119
Revises: a1c0e5f00118
Create Date: 2026-11-22 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "a1c0e5f00119"
down_revision: str | Sequence[str] | None = "a1c0e5f00118"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

NEW = {
    "fox": (
        "Kitsune Fox",
        "The Focus Spark",
        "A nimble flame-tailed fox that thrives on task momentum and deep concentration.",
        "+15% XP from tasks",
    ),
    "kitty": (
        "Cyber Kitty",
        "The Streak Sentinel",
        "A sharp, cybernetic feline obsessed with daily routine and habit completion.",
        "+1 treat per habit completed",
    ),
    "shiba": (
        "Pixel Shiba",
        "The Loyal Guardian",
        "A cheerful, resolute pup whose loyalty protects your streaks and spirits.",
        "+1 bond on every feed, pat and visit",
    ),
    "owl": (
        "Astral Owl",
        "The Cosmic Scholar",
        "A wise nocturnal companion that loves daily reflections and deep learning.",
        "+25% XP from learnings, double pet XP from learnings",
    ),
    "dragon": (
        "Ember Dragon",
        "The Steadfast Flame",
        "A patient ember-scaled dragon kindled by steady discipline, whose flame grows brighter "
        "with every task, habit and focus session.",
        "+10% XP from tasks, habits and focus",
    ),
}

OLD = {
    "fox": (
        "Kitsune Fox",
        "The Focus Spark",
        "A nimble flame-tailed fox that thrives on task momentum and deep concentration.",
        "+15% Active Task XP & momentum boosts",
    ),
    "kitty": (
        "Cyber Kitty",
        "The Streak Sentinel",
        "A sharp, cybernetic feline obsessed with daily routine and habit completion.",
        "+20% Habit Streak defense & bonus treats",
    ),
    "shiba": (
        "Pixel Shiba",
        "The Loyal Guardian",
        "A cheerful, resolute pup whose loyalty protects your streaks and spirits.",
        "+10% Bond gains & daily check-in gifts",
    ),
    "owl": (
        "Astral Owl",
        "The Cosmic Scholar",
        "A wise nocturnal companion that loves daily reflections and deep learning.",
        "+25% Learnings XP & night focus bonus",
    ),
    "dragon": (
        "Shenron Dragon",
        "The Divine Wish Dragon",
        "An ancient serpentine dragon summoned through unwavering discipline, granting immense "
        "momentum and soaring vitality.",
        "+30% All XP & 7 Dragon Balls celestial aura",
    ),
}


def _apply(values: dict[str, tuple[str, str, str, str]], dragon_card: str) -> None:
    bind = op.get_bind()
    for species_id, (name, title, description, perk) in values.items():
        bind.execute(
            sa.text(
                "UPDATE pet_species SET name = :name, title = :title, "
                "description = :description, perk = :perk WHERE id = :id"
            ),
            {
                "id": species_id,
                "name": name,
                "title": title,
                "description": description,
                "perk": perk,
            },
        )
    bind.execute(
        sa.text("UPDATE collectible_cards SET name = :name WHERE id = 'pet_dragon'"),
        {"name": dragon_card},
    )


def upgrade() -> None:
    _apply(NEW, "Ember Dragon Card")


def downgrade() -> None:
    _apply(OLD, "Shenron Dragon Card")
