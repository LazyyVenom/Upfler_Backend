from sqlalchemy.orm import Session

from app.models.levels import Level, LevelCategory
from app.schemas.xp import XPStatus

UNRANKED_LEVEL_NAME = "Unranked"


def get_xp_status(db: Session, cur_xp: int) -> XPStatus:
    level = (
        db.query(Level)
        .filter(Level.required_xp <= cur_xp)
        .order_by(Level.required_xp.desc())
        .first()
    )

    next_level = (
        db.query(Level)
        .filter(Level.required_xp > cur_xp)
        .order_by(Level.required_xp.asc())
        .first()
    )

    if level:
        return {
            "xp": cur_xp,
            "level": level.level_number,
            "required_xp": next_level.required_xp if next_level else cur_xp,
            "level_name": level.name,
            "tier": level.level_category.value.title(),
        }

    return {
        "xp": cur_xp,
        "level": 0,
        "required_xp": next_level.required_xp if next_level else cur_xp,
        "level_name": UNRANKED_LEVEL_NAME,
        "tier": LevelCategory.STRAY.value.title(),
    }
