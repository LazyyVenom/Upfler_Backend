from datetime import timedelta

import pytest


@pytest.fixture()
def quotes(db):
    from app.db.seed import seed_collectible_cards, seed_pet_species, seed_quotes
    from app.models.quotes import Quote

    seed_collectible_cards(db)
    seed_pet_species(db)
    seed_quotes(db)
    db.query(Quote).update({"is_active": True})
    db.commit()


def quote(client, headers):
    response = client.get("/pets/quote", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()


def current_user(db):
    from app.models.users import User

    return db.query(User).order_by(User.created_at.desc()).first()


def set_primary_stats(client, headers, db, wisdom, spirit):
    from app.models.pets import UserPet
    from app.services.pets import ensure_starter_pet

    user = current_user(db)
    ensure_starter_pet(db, user)
    db.query(UserPet).filter(UserPet.user_id == user.id, UserPet.is_primary.is_(True)).update(
        {"wisdom_points": wisdom, "spirit_points": spirit}
    )
    db.commit()
    return user


def test_quote_same_all_day_after_stats_change(client, auth_headers, quotes, db):
    set_primary_stats(client, auth_headers, db, 5, 0)
    first = quote(client, auth_headers)
    set_primary_stats(client, auth_headers, db, 0, 9)
    second = quote(client, auth_headers)
    assert first["quote"] is not None
    assert first["quote"] == second["quote"]


@pytest.mark.parametrize(
    ("wisdom", "spirit", "category"),
    [(5, 1, "WISDOM"), (1, 5, "SPIRIT"), (3, 3, "GENERAL")],
)
def test_quote_category_follows_dominant_stat(
    client, auth_headers, quotes, db, wisdom, spirit, category
):
    set_primary_stats(client, auth_headers, db, wisdom, spirit)
    body = quote(client, auth_headers)
    assert body["quote"]["category"] == category
    assert body["pet"]["species_id"] == "fox"
    assert set(body["pet"]) == {"id", "nickname", "species_id", "level"}


def test_quote_differs_from_yesterday(client, auth_headers, quotes, db):
    from app.models.quotes import UserDailyQuote
    from app.utils.dates import utc_today

    user = set_primary_stats(client, auth_headers, db, 4, 0)
    today_pick = quote(client, auth_headers)["quote"]["id"]
    db.query(UserDailyQuote).filter(UserDailyQuote.user_id == user.id).delete()
    db.add(
        UserDailyQuote(
            user_id=user.id, quote_date=utc_today() - timedelta(days=1), quote_id=today_pick
        )
    )
    db.commit()
    assert quote(client, auth_headers)["quote"]["id"] != today_pick


def test_quote_null_when_no_active_quotes(client, auth_headers, quotes, db):
    from app.models.quotes import Quote

    db.query(Quote).update({"is_active": False})
    db.commit()
    try:
        body = quote(client, auth_headers)
        assert body["quote"] is None
        assert body["pet"] is not None
        assert client.get("/pets/me", headers=auth_headers).json()["quote"] is None
    finally:
        db.query(Quote).update({"is_active": True})
        db.commit()


def test_quote_without_primary_pet_uses_general(client, auth_headers, quotes, db):
    from app.models.pets import UserPet

    user = set_primary_stats(client, auth_headers, db, 9, 0)
    db.query(UserPet).filter(UserPet.user_id == user.id).update({"is_primary": False})
    db.commit()
    body = quote(client, auth_headers)
    assert body["pet"] is None
    assert body["quote"]["category"] == "GENERAL"


def test_pets_me_includes_quote(client, auth_headers, quotes):
    me = client.get("/pets/me", headers=auth_headers).json()
    assert me["quote"] is not None
    assert set(me["quote"]) == {"id", "text", "author", "category"}
    assert me["quote"] == quote(client, auth_headers)["quote"]


def test_quote_requires_auth(client):
    assert client.get("/pets/quote").status_code == 401


def test_seed_quotes_idempotent(db):
    from app.db.seed import seed_quotes
    from app.models.quotes import Quote, QuoteCategory
    from seed_data.quotes import QUOTES

    seed_quotes(db)
    assert seed_quotes(db) == 0
    texts = [item.text for item in QUOTES]
    assert len(texts) == len(set(texts))
    assert db.query(Quote).filter(Quote.text.in_(texts)).count() == len(QUOTES)
    for category in QuoteCategory:
        assert sum(item.category == category for item in QUOTES) >= 30
    assert all(len(item.text) <= 280 for item in QUOTES)
    assert all(item.author is None or len(item.author) <= 100 for item in QUOTES)


def test_seed_quotes_deactivates_retired_quotes(db):
    from app.db.seed import seed_quotes
    from app.models.quotes import Quote

    retired = Quote(text="Retired quote kept only for this test.", author=None, category="GENERAL")
    db.add(retired)
    db.commit()
    try:
        seed_quotes(db)
        db.refresh(retired)
        assert retired.is_active is False
        assert db.query(Quote).filter(Quote.is_active.is_(False)).count() == 1
    finally:
        db.delete(retired)
        db.commit()


def test_seed_quotes_with_empty_list_changes_nothing(db, monkeypatch):
    import app.db.seed as seed
    from app.models.quotes import Quote

    seed.seed_quotes(db)
    active_before = db.query(Quote).filter(Quote.is_active.is_(True)).count()
    monkeypatch.setattr(seed, "QUOTES", [])
    assert seed.seed_quotes(db) == 0
    db.expire_all()
    assert db.query(Quote).filter(Quote.is_active.is_(True)).count() == active_before
