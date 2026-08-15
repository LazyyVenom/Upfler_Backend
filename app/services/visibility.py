
from sqlalchemy.orm.query import RowReturningQuery

from app.schemas.common_enums import PublishingType


def get_publishing_status_wise_data(
    query: RowReturningQuery, mine: bool = False, friends: bool = False
) -> dict[PublishingType, list]:
    if mine:
        allowed = {
            PublishingType.PRIVATE,
            PublishingType.FRIENDS,
            PublishingType.PUBLIC,
        }
    elif friends:
        allowed = {PublishingType.FRIENDS, PublishingType.PUBLIC}
    else:
        allowed = {PublishingType.PUBLIC}

    rows = query.all()
    result: dict[PublishingType, list] = {pt: [] for pt in PublishingType}
    for row in rows:
        pt = row.publishing_type
        if isinstance(pt, str):
            pt = PublishingType(pt)
        if pt in allowed:
            if hasattr(row, "_mapping"):
                result[pt].append(dict(row._mapping))
            else:
                result[pt].append(
                    {k: v for k, v in vars(row).items() if not k.startswith("_")}
                )
    return result
