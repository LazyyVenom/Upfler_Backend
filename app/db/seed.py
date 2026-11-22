from sqlalchemy import tuple_
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.configs.logger_config import logger
from app.db.database import SessionLocal
from app.models.avatars import AvatarAsset
from app.models.categories import Category
from app.models.icons import Icon
from app.models.levels import Level
from app.models.pets import PetSpecies
from app.models.quotes import Quote
from app.models.trackers import TrackerUnit
from app.models.treasure import CollectibleCard
from app.models.units import Unit
from seed_data.avatar_assets import seed_avatar_assets
from seed_data.categories import seed_categories
from seed_data.collectible_cards import PET_CARDS, USER_SKIN_CARDS
from seed_data.habit_units import HABIT_UNITS
from seed_data.levels import seed_levels
from seed_data.pet_species import PET_SPECIES
from seed_data.quotes import QUOTES
from seed_data.tracker_units import default_tracker_units

DEFAULT_ICON_NAME = "default"
DEFAULT_ICON_URL = "/favicon-64.png"


def seed_default_icon(db: Session) -> Icon:
    icon = db.query(Icon).filter(Icon.name == DEFAULT_ICON_NAME).first()
    if icon:
        return icon

    icon = Icon(name=DEFAULT_ICON_NAME, url=DEFAULT_ICON_URL)
    db.add(icon)
    db.commit()
    db.refresh(icon)
    return icon


def seed_levels_table(db: Session) -> int:
    existing = {row.level_number for row in db.query(Level.level_number).all()}
    added = 0

    for level in seed_levels:
        if level.level_number in existing:
            continue
        db.add(
            Level(
                level_number=level.level_number,
                name=level.name,
                required_xp=level.required_xp,
                level_category=level.level_category,
            )
        )
        added += 1

    db.commit()
    return added


def seed_categories_table(db: Session, icon: Icon) -> int:
    existing = {row.name for row in db.query(Category.name).all()}
    added = 0

    for name, description in seed_categories:
        if name in existing:
            continue
        db.add(Category(name=name, description=description, icon_id=icon.id))
        added += 1

    db.commit()
    return added


def seed_avatar_assets_table(db: Session) -> int:
    existing = {(row.slot, row.slug) for row in db.query(AvatarAsset.slot, AvatarAsset.slug).all()}
    added = 0

    for item in seed_avatar_assets:
        if (item.slot, item.slug) in existing:
            continue
        db.add(
            AvatarAsset(
                slot=item.slot,
                slug=item.slug,
                name=item.name,
                tier=item.tier,
                required_value=item.required_value,
                color_channel=item.color_channel,
                is_active=True,
            )
        )
        added += 1

    db.commit()
    return added


def seed_collectible_cards(db: Session) -> int:
    existing = {row.id for row in db.query(CollectibleCard.id).all()}
    added = 0

    for card in [*PET_CARDS, *USER_SKIN_CARDS]:
        if card.id in existing:
            continue
        db.add(
            CollectibleCard(
                id=card.id,
                name=card.name,
                category=card.category,
                slot=card.slot,
                target_value=card.target_value,
            )
        )
        added += 1

    db.flush()
    db.query(AvatarAsset).filter(
        tuple_(AvatarAsset.slot, AvatarAsset.slug).in_(
            [(card.slot, card.target_value) for card in USER_SKIN_CARDS]
        )
    ).update({"tier": "CARD", "required_value": 4}, synchronize_session=False)
    db.commit()
    return added


def seed_pet_species(db: Session) -> int:
    existing = {row.id for row in db.query(PetSpecies.id).all()}
    added = 0

    for species in PET_SPECIES:
        if species.id in existing:
            continue
        db.add(
            PetSpecies(
                id=species.id,
                name=species.name,
                title=species.title,
                description=species.description,
                perk=species.perk,
                starter_available=species.starter_available,
                unlock_card_id=species.unlock_card_id,
                sort_order=species.sort_order,
            )
        )
        added += 1

    db.commit()
    return added


def seed_quotes(db: Session) -> int:
    if not QUOTES:
        return 0
    existing = {row.text for row in db.query(Quote.text).all()}
    statement = insert(Quote).values(
        [{"text": q.text, "author": q.author, "category": q.category} for q in QUOTES]
    )
    db.execute(
        statement.on_conflict_do_update(
            index_elements=[Quote.text],
            set_={"author": statement.excluded.author, "category": statement.excluded.category},
        )
    )
    db.query(Quote).filter(Quote.text.notin_([q.text for q in QUOTES])).update(
        {"is_active": False}, synchronize_session=False
    )
    db.commit()
    return sum(q.text not in existing for q in QUOTES)


def seed_habit_units(db: Session) -> int:
    existing = {row.name for row in db.query(Unit.name).all()}
    added = 0

    for name, (abbreviation, low, high, step) in HABIT_UNITS.items():
        if name in existing:
            continue
        db.add(
            Unit(
                name=name,
                abbreviation=abbreviation,
                min_value=low,
                max_value=high,
                step_size=step,
            )
        )
        added += 1

    db.commit()
    return added


def seed_tracker_units(db: Session) -> int:
    existing = {
        row.label
        for row in db.query(TrackerUnit.label).filter(TrackerUnit.is_system.is_(True)).all()
    }
    added = 0

    for item in default_tracker_units:
        if item["label"] in existing:
            continue
        db.add(TrackerUnit(is_system=True, user_id=None, **item))
        added += 1

    db.commit()
    return added


def run() -> None:
    db = SessionLocal()
    try:
        icon = seed_default_icon(db)
        levels_added = seed_levels_table(db)
        categories_added = seed_categories_table(db, icon)
        avatar_assets_added = seed_avatar_assets_table(db)
        seed_collectible_cards(db)
        seed_pet_species(db)
        seed_quotes(db)
        seed_tracker_units(db)
        seed_habit_units(db)
        logger.info(
            "Seed complete: %s levels, %s categories, %s avatar assets added",
            levels_added,
            categories_added,
            avatar_assets_added,
        )
    finally:
        db.close()


if __name__ == "__main__":
    run()
