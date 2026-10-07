from sqlalchemy import inspect
from sqlalchemy.engine import Row
from sqlalchemy.orm.query import RowReturningQuery

from app.schemas.common_enums import PublishingType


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
