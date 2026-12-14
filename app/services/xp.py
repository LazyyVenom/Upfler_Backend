from datetime import UTC, datetime, timedelta

from sqlalchemy import func
from sqlalchemy.orm import Session

from app.models.levels import Level, LevelCategory
from app.models.rewards import RewardEvent
from app.models.users import User
from app.schemas.rewards import XpHistoryPoint
from app.utils.dates import resolve_zone

UNRANKED_LEVEL_NAME = "Unranked"


def get_xp_status(db: Session, cur_xp: int | None) -> dict:
    cur_xp = cur_xp or 0
    level = (
        db.query(Level)
        .filter(Level.required_xp <= cur_xp)
        .order_by(Level.required_xp.desc())
        .first()
    )

    next_level = (
        db.query(Level).filter(Level.required_xp > cur_xp).order_by(Level.required_xp.asc()).first()
    )

    current_level_xp = level.required_xp if level else 0
    next_level_xp = next_level.required_xp if next_level else None
    progress = {
        "current_level_xp": current_level_xp,
        "next_level_xp": next_level_xp,
        "xp_into_level": cur_xp - current_level_xp,
        "xp_for_next_level": (
            next_level_xp - current_level_xp if next_level_xp is not None else None
        ),
        "is_max_level": next_level is None,
    }

    if level:
        return {
            "xp": cur_xp,
            "level": level.level_number,
            "required_xp": next_level.required_xp if next_level else cur_xp,
            "level_name": level.name,
            "tier": level.level_category.value.title(),
            **progress,
        }

    return {
        "xp": cur_xp,
        "level": 0,
        "required_xp": next_level.required_xp if next_level else cur_xp,
        "level_name": UNRANKED_LEVEL_NAME,
        "tier": LevelCategory.STRAY.value.title(),
        **progress,
    }


def xp_history(db: Session, user: User, days: int) -> list[XpHistoryPoint]:
    zone = resolve_zone(user.timezone).key
    start = datetime.now(UTC) - timedelta(days=days)
    local_day = func.date(func.timezone(zone, RewardEvent.created_at))
    rows = (
        db.query(local_day.label("day"), func.sum(RewardEvent.xp))
        .filter(
            RewardEvent.user_id == user.id,
            RewardEvent.created_at >= start,
            RewardEvent.revoked_at.is_(None),
        )
        .group_by(local_day)
        .order_by(local_day)
        .all()
    )
    return [XpHistoryPoint(date=day, xp=int(total or 0)) for day, total in rows]
