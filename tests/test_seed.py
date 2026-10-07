import uuid

from app.core.security import hash_password
from app.db.seed import run as seed_base
from app.models.follows import Follow
from app.models.users import User
from seed_data.seed_social import SOCIAL_USERNAMES, seed_social_data


def _real_user(db) -> User:
    suffix = uuid.uuid4().hex[:8]
    user = User(
        username=f"real{suffix}",
        email=f"real{suffix}@example.com",
        first_name="Real",
        last_name="User",
        password_hash=hash_password("unused-password"),
    )
    db.add(user)
    db.commit()
    return user


def test_base_seed_creates_no_users_or_follows(db):
    users_before = db.query(User).count()
    follows_before = db.query(Follow).count()
    seed_base()
    db.expire_all()
    assert db.query(User).count() == users_before
    assert db.query(Follow).count() == follows_before


def test_social_seed_never_touches_real_users(db):
    real = _real_user(db)
    seed_social_data()
    db.expire_all()

    assert db.query(User).filter(User.username.in_(SOCIAL_USERNAMES)).count() == len(
        SOCIAL_USERNAMES
    )
    touching_real = (
        db.query(Follow)
        .filter((Follow.follower_id == real.id) | (Follow.following_id == real.id))
        .count()
    )
    assert touching_real == 0
