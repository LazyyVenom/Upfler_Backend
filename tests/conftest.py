import datetime
import os
import uuid

import pytest
import sqlalchemy as sa
from _db import ADMIN_URL, drop_database
from fastapi.testclient import TestClient

TEST_DB_NAME = f"upfler_test_{uuid.uuid4().hex[:8]}"
os.environ["DATABASE_URL"] = ADMIN_URL.rsplit("/", 1)[0] + f"/{TEST_DB_NAME}"
os.environ["EMAIL_SIGNUP_ENABLED"] = "true"
os.environ["ENVIRONMENT"] = "test"
os.environ.setdefault("SECRET_KEY", "test-secret-key-that-is-long-enough-for-hs256-signing")
os.environ.setdefault("SESSION_SECRET_KEY", "test-session-key-that-is-long-enough-for-cookie-signing")
os.environ.setdefault("GOOGLE_OAUTH_CLIENT_ID", "test")
os.environ.setdefault("GOOGLE_OAUTH_CLIENT_SECRET", "test")
os.environ.setdefault("APPLE_CLIENT_IDS", "com.upfler.app")
os.environ.setdefault("GOOGLE_REDIRECT_URL", "http://localhost:8000/auth/google/callback")


@pytest.fixture(scope="session")
def app():
    admin = sa.create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        conn.execute(sa.text(f'CREATE DATABASE "{TEST_DB_NAME}"'))

    import app.models  # noqa: F401
    from app.db.database import Base, engine

    Base.metadata.create_all(engine)

    from app.db.database import SessionLocal
    from app.db.seed import seed_avatar_assets_table, seed_levels_table

    with SessionLocal() as session:
        seed_avatar_assets_table(session)
        seed_levels_table(session)

    import main

    yield main.app

    from app.core.rate_limit import limiter

    limiter.dispose()
    engine.dispose()
    drop_database(admin, TEST_DB_NAME)
    admin.dispose()


@pytest.fixture(autouse=True)
def frozen_now(monkeypatch):
    import app.utils.dates as dates

    instant = datetime.datetime.now(datetime.UTC)

    class FrozenDatetime(datetime.datetime):
        @classmethod
        def now(cls, tz=None):
            return instant.astimezone(tz) if tz else instant.replace(tzinfo=None)

    monkeypatch.setattr(dates, "datetime", FrozenDatetime)
    return instant


@pytest.fixture()
def client(app):
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def db(app):
    from app.db.database import SessionLocal

    session = SessionLocal()
    yield session
    session.close()


@pytest.fixture()
def auth_headers(client):
    suffix = uuid.uuid4().hex[:8]
    response = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Test",
            "last_name": "User",
            "password": "password123",
        },
    )
    assert response.status_code == 201, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture()
def habit_fixtures(db):
    from app.models.categories import Category
    from app.models.icons import Icon
    from app.models.units import Unit

    icon = Icon(name="icon", url="http://example.com/icon.png")
    db.add(icon)
    db.commit()
    db.refresh(icon)

    category = Category(name=f"Cat{uuid.uuid4().hex[:6]}", icon_id=icon.id)
    unit = Unit(name="Kilometers", max_value=100, min_value=0, step_size=0.5, abbreviation="km")
    db.add_all([category, unit])
    db.commit()
    db.refresh(category)
    db.refresh(unit)

    return {"icon": icon, "category": category, "unit": unit}


@pytest.fixture()
def habit(client, auth_headers, habit_fixtures):
    response = client.post(
        "/habits/templates",
        json={
            "category_id": str(habit_fixtures["category"].id),
            "name": "Run",
            "icon_id": str(habit_fixtures["icon"].id),
            "habit_type": "POSITIVE",
            "unit_id": str(habit_fixtures["unit"].id),
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    template_id = response.json()["id"]

    taken = client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 5.0,
            "target_type": "DAILY",
            "publishing_type": "PUBLIC",
        },
        headers=auth_headers,
    )
    assert taken.status_code == 201, taken.text
    return template_id


@pytest.fixture()
def minutes_habit(client, auth_headers, habit_fixtures, db):
    from app.models.units import Unit

    unit = Unit(name="Minutes", max_value=600, min_value=0, step_size=1, abbreviation="min")
    db.add(unit)
    db.commit()
    db.refresh(unit)

    response = client.post(
        "/habits/templates",
        json={
            "category_id": str(habit_fixtures["category"].id),
            "name": "Study",
            "icon_id": str(habit_fixtures["icon"].id),
            "habit_type": "POSITIVE",
            "unit_id": str(unit.id),
        },
        headers=auth_headers,
    )
    assert response.status_code == 201, response.text
    template_id = response.json()["id"]

    taken = client.post(
        "/habits",
        json={
            "template_id": template_id,
            "target_value": 60.0,
            "target_type": "DAILY",
            "publishing_type": "PUBLIC",
        },
        headers=auth_headers,
    )
    assert taken.status_code == 201, taken.text
    return template_id


@pytest.fixture(autouse=True)
def fresh_sitemaps(app):
    from app.services.seo import clear_sitemap_cache

    clear_sitemap_cache()


@pytest.fixture(autouse=True)
def rate_limits_off(app, monkeypatch):
    from app.core.rate_limit import limiter

    limiter.reset()
    monkeypatch.setattr(limiter, "enabled", False)
