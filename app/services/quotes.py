import hashlib
from datetime import date, timedelta
from uuid import UUID

from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.models.pets import UserPet
from app.models.quotes import Quote, QuoteCategory, UserDailyQuote
from app.models.users import User
from app.utils.dates import utc_today


def _primary_pet(db: Session, user_id) -> UserPet | None:
    return (
        db.query(UserPet).filter(UserPet.user_id == user_id, UserPet.is_primary.is_(True)).first()
    )


def quote_category(pet: UserPet | None) -> QuoteCategory:
    if pet is None or pet.wisdom_points == pet.spirit_points:
        return QuoteCategory.GENERAL
    if pet.wisdom_points > pet.spirit_points:
        return QuoteCategory.WISDOM
    return QuoteCategory.SPIRIT


def _daily_quote_id(db: Session, user_id, quote_date: date) -> UUID | None:
    return (
        db.query(UserDailyQuote.quote_id)
        .filter(UserDailyQuote.user_id == user_id, UserDailyQuote.quote_date == quote_date)
        .scalar()
    )


def _candidate_ids(db: Session, category: QuoteCategory) -> list[UUID]:
    active = db.query(Quote.id).filter(Quote.is_active.is_(True))
    ids = [row.id for row in active.filter(Quote.category == category).order_by(Quote.id)]
    return ids or [row.id for row in active.order_by(Quote.id)]


def _pick(user_id, today: date, ids: list[UUID], yesterday_id: UUID | None) -> UUID:
    seed = hashlib.sha256(f"{user_id}:{today.isoformat()}".encode()).hexdigest()
    index = int(seed, 16) % len(ids)
    if ids[index] == yesterday_id and len(ids) > 1:
        index = (index + 1) % len(ids)
    return ids[index]


def get_daily_quote(db: Session, user: User) -> Quote | None:
    today = utc_today()
    quote_id = _daily_quote_id(db, user.id, today)
    if quote_id is None:
        ids = _candidate_ids(db, quote_category(_primary_pet(db, user.id)))
        if not ids:
            return None
        yesterday_id = _daily_quote_id(db, user.id, today - timedelta(days=1))
        db.execute(
            insert(UserDailyQuote)
            .values(
                user_id=user.id,
                quote_date=today,
                quote_id=_pick(user.id, today, ids, yesterday_id),
            )
            .on_conflict_do_nothing(index_elements=["user_id", "quote_date"])
        )
        quote_id = _daily_quote_id(db, user.id, today)
    return db.get(Quote, quote_id)
