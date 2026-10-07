import random

import pytest


@pytest.fixture()
def cards(db):
    from app.db.seed import seed_collectible_cards

    seed_collectible_cards(db)


def test_new_user_gets_starter_chests_once(client, auth_headers, cards):
    first = client.get("/treasure/me", headers=auth_headers).json()
    second = client.get("/treasure/me", headers=auth_headers).json()
    assert first["chest_counts"] == {"WOODEN": 3, "IRON": 2, "GOLD": 1}
    assert second["chest_counts"] == first["chest_counts"]


def test_open_chest_consumes_one_and_drops_cards(client, auth_headers, cards):
    client.get("/treasure/me", headers=auth_headers)
    opened = client.post("/treasure/chests/GOLD/open", headers=auth_headers)
    assert opened.status_code == 200
    assert len(opened.json()["drops"]) == 6
    me = client.get("/treasure/me", headers=auth_headers).json()
    assert me["chest_counts"]["GOLD"] == 0
    assert sum(me["card_counts"].values()) == 6


def test_open_without_chest_is_409(client, auth_headers, cards):
    client.get("/treasure/me", headers=auth_headers)
    client.post("/treasure/chests/GOLD/open", headers=auth_headers)
    again = client.post("/treasure/chests/GOLD/open", headers=auth_headers)
    assert again.status_code == 409
    assert client.get("/treasure/me", headers=auth_headers).json()["chest_counts"]["GOLD"] == 0


def test_unknown_tier_is_422(client, auth_headers, cards):
    assert client.post("/treasure/chests/DIAMOND/open", headers=auth_headers).status_code == 422


def test_daily_claim_once_per_local_day(client, auth_headers, cards):
    assert client.post("/treasure/daily-claim", headers=auth_headers).status_code == 200
    assert client.post("/treasure/daily-claim", headers=auth_headers).status_code == 409


def test_four_copies_unlocks_card(db, cards, client, auth_headers):
    from app.models.users import User
    from app.services import treasure

    user = db.query(User).order_by(User.created_at.desc()).first()
    treasure.grant_chest(db, user.id, "WOODEN", 40)
    db.commit()
    rng = random.Random(7)
    for _ in range(40):
        treasure.open_chest(db, user, treasure.ChestTier.WOODEN, rng)
    db.commit()
    progress = client.get("/treasure/me", headers=auth_headers).json()
    assert any(count >= 4 for count in progress["card_counts"].values())
    assert progress["unlocked_card_ids"]


def test_level_up_grants_chest(client, auth_headers, cards, db):
    from app.db.seed import seed_levels_table

    seed_levels_table(db)
    client.get("/treasure/me", headers=auth_headers)
    for index in range(4):
        task = client.post("/tasks", json={"title": f"t{index}"}, headers=auth_headers).json()
        client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=auth_headers)
    me = client.get("/treasure/me", headers=auth_headers).json()
    assert sum(me["chest_counts"].values()) > 6


def test_card_ids_match_avatar_assets(db, cards):
    from app.models.avatars import AvatarAsset
    from app.models.treasure import CollectibleCard

    assets = {f"{a.slot}:{a.slug}" for a in db.query(AvatarAsset).all()}
    skins = db.query(CollectibleCard).filter(CollectibleCard.category == "SKIN").all()
    assert skins and all(":" in card.id for card in skins)
    pets = {c.id for c in db.query(CollectibleCard).filter(CollectibleCard.category == "PET")}
    assert pets == {"pet_owl", "pet_dragon"}
    assert "aura:sparkles" in assets and "aura:sparkles" in {c.id for c in skins}


def test_first_chest_open_grants_starter_pack(client, auth_headers, cards):
    assert client.post("/treasure/chests/WOODEN/open", headers=auth_headers).status_code == 200
    assert client.get("/treasure/me", headers=auth_headers).json()["chest_counts"]["WOODEN"] == 2


def test_daily_claim_before_treasure_me_keeps_starter_pack(client, auth_headers, cards):
    assert client.post("/treasure/daily-claim", headers=auth_headers).status_code == 200
    counts = client.get("/treasure/me", headers=auth_headers).json()["chest_counts"]
    assert sum(counts.values()) == 7


def test_starter_species_cards_do_not_drop(client, auth_headers, cards):
    catalog = client.get("/treasure/catalog", headers=auth_headers).json()
    pet_ids = {card["id"] for card in catalog["cards"] if card["category"] == "PET"}
    assert pet_ids == {"pet_dragon", "pet_owl"}


def test_daily_claim_cannot_repeat_by_changing_timezone(client, auth_headers, cards):
    client.patch("/users/me", json={"timezone": "Pacific/Kiritimati"}, headers=auth_headers)
    assert client.post("/treasure/daily-claim", headers=auth_headers).status_code == 200
    client.patch("/users/me", json={"timezone": "Pacific/Pago_Pago"}, headers=auth_headers)
    assert client.post("/treasure/daily-claim", headers=auth_headers).status_code == 409
