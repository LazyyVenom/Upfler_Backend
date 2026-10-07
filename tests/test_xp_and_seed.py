import pytest

from app.db.seed import run as run_seed
from app.services.xp import get_xp_status


@pytest.fixture(scope="module", autouse=True)
def seeded(app):
    run_seed()


def test_seed_is_idempotent(db):
    from app.models.categories import Category
    from app.models.levels import Level

    levels_before = db.query(Level).count()
    categories_before = db.query(Category).count()

    run_seed()

    assert db.query(Level).count() == levels_before
    assert db.query(Category).count() == categories_before


def test_seed_populates_levels(db):
    from app.models.levels import Level

    assert db.query(Level).count() >= 30


def test_zero_xp_resolves_to_first_level(db):
    status = get_xp_status(db, 0)
    assert status["level"] == 1
    assert status["level_name"] != "404"
    assert status["required_xp"] > 0


def test_mid_xp_resolves_to_correct_level(db):
    status = get_xp_status(db, 750)
    assert status["level"] > 1
    assert status["xp"] == 750
    assert status["required_xp"] > 750


def test_xp_beyond_final_level_is_stable(db):
    status = get_xp_status(db, 10_000_000)
    assert status["required_xp"] == 10_000_000
    assert status["level_name"]


def test_xp_endpoint_never_returns_404_placeholder(client, auth_headers):
    body = client.get("/xp/me", headers=auth_headers).json()
    assert body["level_name"] != "404"
    assert body["tier"]


def test_seed_provides_habit_units(client, auth_headers):
    from seed_data.habit_units import HABIT_UNITS

    names = {unit["name"] for unit in client.get("/habits/units", headers=auth_headers).json()}
    assert set(HABIT_UNITS) <= names
