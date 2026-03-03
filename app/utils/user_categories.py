from sqlalchemy.orm import Session
from uuid import UUID
from app.models.categories import Category
from app.models.user_interests import UserInterest
from app.models.icons import Icon


def get_user_categories(db: Session, user_id: UUID):
    categories = (
        db.query(Category.id, Category.name, Icon.url.label("icon_url"))
        .join(UserInterest, UserInterest.category_id == Category.id)
        .join(Icon, Icon.id == Category.icon_id)
        .filter(UserInterest.user_id == user_id)
    ).all()
    return categories
