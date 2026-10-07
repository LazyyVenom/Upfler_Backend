from uuid import UUID

from fastapi import HTTPException, status
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Query, Session

from app.models.categories import Category
from app.models.icons import Icon
from app.models.user_interests import UserInterest


def list_categories(db: Session) -> Query:
    return (
        db.query(Category.id, Category.name, Category.description, Icon.url.label("icon_url"))
        .join(Icon, Category.icon_id == Icon.id)
        .order_by(Category.name)
    )


def get_user_categories(db: Session, user_id: UUID) -> list:
    return (
        db.query(Category.id, Category.name, Icon.url.label("icon_url"))
        .join(UserInterest, UserInterest.category_id == Category.id)
        .join(Icon, Icon.id == Category.icon_id)
        .filter(UserInterest.user_id == user_id)
        .all()
    )


def list_user_interests(db: Session, user_id: UUID) -> Query:
    return (
        db.query(Category.id, Category.name, Category.description, Icon.url.label("icon_url"))
        .join(UserInterest, UserInterest.category_id == Category.id)
        .join(Icon, Icon.id == Category.icon_id)
        .filter(UserInterest.user_id == user_id)
        .order_by(Category.name)
    )


def add_user_interest(db: Session, user_id: UUID, category_id: UUID):
    if not db.query(Category.id).filter(Category.id == category_id).first():
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Category not found")

    inserted = db.execute(
        insert(UserInterest)
        .values(category_id=category_id, user_id=user_id)
        .on_conflict_do_nothing(index_elements=["user_id", "category_id"])
        .returning(UserInterest.category_id)
    ).first()
    db.commit()
    if inserted is None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Interest already exists")

    return (
        db.query(Category.id, Category.name, Category.description, Icon.url.label("icon_url"))
        .join(Icon, Icon.id == Category.icon_id)
        .filter(Category.id == category_id)
        .first()
    )


def remove_user_interest(db: Session, user_id: UUID, category_id: UUID) -> None:
    existing = (
        db.query(UserInterest)
        .filter(
            UserInterest.user_id == user_id,
            UserInterest.category_id == category_id,
        )
        .first()
    )
    if not existing:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Interest not found for the user")

    db.delete(existing)
    db.commit()
