from sqlalchemy.orm import Session
from uuid import UUID
from app.models.categories import Category
from app.models.user_interests import UserInterest


def get_user_categories(db: Session, user_id: UUID):
    categories = (
        db.query(Category)
        .join(UserInterest, UserInterest.category_id == Category.id)
        .filter(UserInterest.user_id == user_id)
    ).all()
    return categories
