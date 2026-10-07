from sqlalchemy import and_, inspect
from sqlalchemy.engine import Row
from sqlalchemy.orm.query import RowReturningQuery

from app.models.enums import PublishingType
from app.models.users import AccountStatus, User


def active_user_clause(user=User):
    return and_(user.account_status == AccountStatus.ACTIVE, user.deleted_at.is_(None))


def is_active_user(user: User) -> bool:
    return user.account_status == AccountStatus.ACTIVE and user.deleted_at is None


def allowed_publishing_types(mine: bool, friends: bool) -> set[PublishingType]:
    if mine:
        return {PublishingType.PRIVATE, PublishingType.FRIENDS, PublishingType.PUBLIC}
    if friends:
        return {PublishingType.FRIENDS, PublishingType.PUBLIC}
    return {PublishingType.PUBLIC}


def _as_dict(row) -> dict:
    if isinstance(row, Row):
        return dict(row._mapping)
    return {attr.key: getattr(row, attr.key) for attr in inspect(row).mapper.column_attrs}


def get_publishing_status_wise_data(
    query: RowReturningQuery,
    column,
    limit: int,
    mine: bool = False,
    friends: bool = False,
) -> dict[PublishingType, list]:
    allowed = allowed_publishing_types(mine, friends)
    rows = query.filter(column.in_(allowed)).limit(limit).all()
    result: dict[PublishingType, list] = {pt: [] for pt in PublishingType}
    for row in rows:
        result[PublishingType(row.publishing_type)].append(_as_dict(row))
    return result
