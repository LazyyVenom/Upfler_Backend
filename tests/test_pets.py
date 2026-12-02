import pytest
from sqlalchemy import text


@pytest.fixture()
def species(db):
    from app.db.seed import seed_pet_species

    seed_pet_species(db)


def me(client, headers):
    return client.get("/pets/me", headers=headers).json()


def give_treats(db, amount):
    from app.models.rewards import UserWallet
    from app.models.users import User
    from app.services.rewards import get_wallet

    user = db.query(User).order_by(User.created_at.desc()).first()
    get_wallet(db, user.id)
    db.query(UserWallet).filter(UserWallet.user_id == user.id).update({"treats": amount})
    db.commit()


def test_new_user_gets_starter_pet_once(client, auth_headers, species):
    first = me(client, auth_headers)
    second = me(client, auth_headers)
    assert len(first["pets"]) == 1
    assert first["pets"][0]["is_primary"] is True
    assert first["pets"][0]["species_id"] == "fox"
    assert len(second["pets"]) == 1


def test_feed_consumes_treat_and_levels(client, auth_headers, species, db):
    pet_id = me(client, auth_headers)["pets"][0]["id"]
    give_treats(db, 3)
    client.patch(f"/pets/{pet_id}", json={"nickname": "K"}, headers=auth_headers)
    db.execute(text("UPDATE user_pets SET vitality = 10"))
    db.commit()
    fed = client.post(f"/pets/{pet_id}/feed", headers=auth_headers)
    assert fed.status_code == 200
    assert fed.json()["treats"] == 2
    assert fed.json()["pet"]["xp"] == 50


def test_feed_without_treats_is_409_and_no_change(client, auth_headers, species, db):
    pet = me(client, auth_headers)["pets"][0]
    give_treats(db, 0)
    db.execute(text("UPDATE user_pets SET vitality = 10"))
    db.commit()
    assert client.post(f"/pets/{pet['id']}/feed", headers=auth_headers).status_code == 409
    assert me(client, auth_headers)["pets"][0]["xp"] == pet["xp"]


def test_feed_at_full_vitality_is_409(client, auth_headers, species, db):
    pet_id = me(client, auth_headers)["pets"][0]["id"]
    give_treats(db, 3)
    db.execute(text("UPDATE user_pets SET vitality = 100"))
    db.commit()
    assert client.post(f"/pets/{pet_id}/feed", headers=auth_headers).status_code == 409
    assert me(client, auth_headers)["treats"] == 3


def test_adopt_with_treats_and_duplicate_is_409(client, auth_headers, species, db):
    me(client, auth_headers)
    give_treats(db, 10)
    adopted = client.post("/pets", json={"species_id": "kitty"}, headers=auth_headers)
    assert adopted.status_code == 201
    assert me(client, auth_headers)["treats"] == 7
    dup = client.post("/pets", json={"species_id": "kitty"}, headers=auth_headers)
    assert dup.status_code == 409


def test_adopt_tabby_for_three_treats(client, auth_headers, species, db):
    me(client, auth_headers)
    give_treats(db, 3)
    adopted = client.post("/pets", json={"species_id": "tabby"}, headers=auth_headers)
    assert adopted.status_code == 201
    assert me(client, auth_headers)["treats"] == 0


def test_tabby_species_listing(client, auth_headers, species):
    listed = client.get("/pets/species", headers=auth_headers).json()
    assert [s["id"] for s in listed] == ["fox", "kitty", "shiba", "tabby", "owl", "dragon"]
    tabby = listed[3]
    assert tabby["name"] == "Tabby Cat"
    assert tabby["title"] == "The Cozy Hunter"
    assert tabby["description"] == (
        "A warm orange tabby who curls up beside you while you focus "
        "and pounces on every finished session."
    )
    assert tabby["starter_available"] is True


def test_adopt_without_treats_is_409(client, auth_headers, species, db):
    me(client, auth_headers)
    give_treats(db, 2)
    response = client.post("/pets", json={"species_id": "kitty"}, headers=auth_headers)
    assert response.status_code == 409
    assert len(me(client, auth_headers)["pets"]) == 1


def set_xp(db, xp):
    from app.models.users import User

    user = db.query(User).order_by(User.created_at.desc()).first()
    user.xp_points = xp
    db.commit()


def test_species_unlock_levels(client, auth_headers, species):
    listed = {s["id"]: s for s in client.get("/pets/species", headers=auth_headers).json()}
    assert {k: v["unlock_level"] for k, v in listed.items()} == {
        "fox": None,
        "kitty": None,
        "shiba": None,
        "tabby": None,
        "owl": 5,
        "dragon": 10,
    }
    assert listed["owl"]["is_unlocked"] is False
    assert listed["dragon"]["is_unlocked"] is False
    assert listed["fox"]["is_unlocked"] is True


def test_level_gated_species_is_403_below_level(client, auth_headers, species, db):
    me(client, auth_headers)
    set_xp(db, 200)
    give_treats(db, 10)
    response = client.post("/pets", json={"species_id": "owl"}, headers=auth_headers)
    assert response.status_code == 403
    assert response.json()["detail"] == "Reach level 5 to adopt"
    assert me(client, auth_headers)["treats"] == 10


def test_level_gated_species_adopted_with_treats_at_level(client, auth_headers, species, db):
    me(client, auth_headers)
    set_xp(db, 300)
    give_treats(db, 10)
    response = client.post("/pets", json={"species_id": "owl"}, headers=auth_headers)
    assert response.status_code == 201
    assert me(client, auth_headers)["treats"] == 7
    unlocked = {
        s["id"]: s["is_unlocked"] for s in client.get("/pets/species", headers=auth_headers).json()
    }
    assert unlocked["owl"] is True
    assert unlocked["dragon"] is False
    dragon = client.post("/pets", json={"species_id": "dragon"}, headers=auth_headers)
    assert dragon.status_code == 403
    assert dragon.json()["detail"] == "Reach level 10 to adopt"


def test_adopt_ignores_legacy_method_field(client, auth_headers, species, db):
    me(client, auth_headers)
    give_treats(db, 3)
    response = client.post(
        "/pets", json={"species_id": "kitty", "method": "CARDS"}, headers=auth_headers
    )
    assert response.status_code == 201
    assert me(client, auth_headers)["treats"] == 0


def test_task_completion_feeds_primary_pet(client, auth_headers, species):
    me(client, auth_headers)
    task = client.post("/tasks", json={"title": "t"}, headers=auth_headers).json()
    client.patch(f"/tasks/{task['id']}", json={"completed": True}, headers=auth_headers)
    pet = me(client, auth_headers)["pets"][0]
    assert pet["xp"] == 15
    assert pet["wisdom_points"] == 1


def test_daily_visit_once(client, auth_headers, species):
    me(client, auth_headers)
    assert client.post("/pets/daily-visit", headers=auth_headers).json()["rewarded"] is True
    assert client.post("/pets/daily-visit", headers=auth_headers).json()["rewarded"] is False
    assert me(client, auth_headers)["visited_today"] is True


def test_interact_cooldown(client, auth_headers, species):
    pet_id = me(client, auth_headers)["pets"][0]["id"]
    assert client.post(f"/pets/{pet_id}/interact", headers=auth_headers).json()["rewarded"] is True
    assert client.post(f"/pets/{pet_id}/interact", headers=auth_headers).json()["rewarded"] is False


def test_set_primary_keeps_single_primary(client, auth_headers, species, db):
    me(client, auth_headers)
    give_treats(db, 3)
    new_id = client.post("/pets", json={"species_id": "kitty"}, headers=auth_headers).json()["id"]
    client.post(f"/pets/{new_id}/primary", headers=auth_headers)
    pets = me(client, auth_headers)["pets"]
    assert [p["id"] for p in pets if p["is_primary"]] == [new_id]


def test_apply_pet_xp_multi_level_and_negative():
    from app.models.pets import UserPet
    from app.services.reward_effects import apply_pet_xp, pet_level_threshold

    assert pet_level_threshold(1) == 100
    assert pet_level_threshold(3) == 220
    pet = UserPet(level=1, xp=0)
    assert apply_pet_xp(pet, 270) is True
    assert (pet.level, pet.xp) == (3, 10)
    assert apply_pet_xp(pet, -500) is False
    assert (pet.level, pet.xp) == (1, 0)


def test_other_users_pet_is_404(client, auth_headers, species):
    import uuid

    pet_id = me(client, auth_headers)["pets"][0]["id"]
    suffix = uuid.uuid4().hex[:8]
    registered = client.post(
        "/auth/register",
        json={
            "email": f"{suffix}@example.com",
            "username": f"u{suffix}",
            "first_name": "Other",
            "last_name": "User",
            "password": "password123",
        },
    )
    other = {"Authorization": f"Bearer {registered.json()['access_token']}"}
    assert client.patch(f"/pets/{pet_id}", json={"nickname": "x"}, headers=other).status_code == 404
    assert client.post(f"/pets/{pet_id}/primary", headers=other).status_code == 404
    assert client.post(f"/pets/{pet_id}/feed", headers=other).status_code == 404
    assert client.post(f"/pets/{pet_id}/interact", headers=other).status_code == 404


def test_set_primary_back_and_forth(client, auth_headers, species, db):
    first_id = me(client, auth_headers)["pets"][0]["id"]
    give_treats(db, 3)
    second_id = client.post("/pets", json={"species_id": "kitty"}, headers=auth_headers).json()[
        "id"
    ]
    for target in (second_id, first_id, second_id):
        assert client.post(f"/pets/{target}/primary", headers=auth_headers).status_code == 200
        pets = me(client, auth_headers)["pets"]
        assert [p["id"] for p in pets if p["is_primary"]] == [target]


def test_vitality_decays_after_feeding_so_feeding_works_again(client, auth_headers, species, db):
    pet_id = me(client, auth_headers)["pets"][0]["id"]
    give_treats(db, 5)
    first = client.post(f"/pets/{pet_id}/feed", headers=auth_headers)
    assert first.status_code == 200
    assert first.json()["pet"]["vitality"] == 100
    assert client.post(f"/pets/{pet_id}/feed", headers=auth_headers).status_code == 409
    db.execute(
        text("UPDATE user_pets SET last_fed_at = now() - interval '20 hours' WHERE id = :id"),
        {"id": pet_id},
    )
    db.commit()
    assert me(client, auth_headers)["pets"][0]["vitality"] == 60
    again = client.post(f"/pets/{pet_id}/feed", headers=auth_headers)
    assert again.status_code == 200
    assert again.json()["pet"]["vitality"] == 95


def test_daily_visit_is_once_per_day_across_timezone_change(client, auth_headers, species):
    client.patch("/users/me", json={"timezone": "Pacific/Kiritimati"}, headers=auth_headers)
    assert client.post("/pets/daily-visit", headers=auth_headers).json()["rewarded"] is True
    client.patch("/users/me", json={"timezone": "Pacific/Pago_Pago"}, headers=auth_headers)
    assert client.post("/pets/daily-visit", headers=auth_headers).json()["rewarded"] is False
    assert me(client, auth_headers)["visited_today"] is True


@pytest.mark.parametrize("nickname", ["", "   ", "\t\n"])
def test_blank_nickname_rejected_on_rename_and_adopt(client, auth_headers, species, db, nickname):
    pet_id = me(client, auth_headers)["pets"][0]["id"]
    renamed = client.patch(f"/pets/{pet_id}", json={"nickname": nickname}, headers=auth_headers)
    assert renamed.status_code == 422
    give_treats(db, 10)
    adopted = client.post(
        "/pets",
        json={"species_id": "kitty", "nickname": nickname},
        headers=auth_headers,
    )
    assert adopted.status_code == 422


def test_nickname_is_stripped(client, auth_headers, species):
    pet_id = me(client, auth_headers)["pets"][0]["id"]
    renamed = client.patch(f"/pets/{pet_id}", json={"nickname": "  Mochi  "}, headers=auth_headers)
    assert renamed.status_code == 200
    assert renamed.json()["nickname"] == "Mochi"


def test_species_copy_has_no_third_party_names(client, auth_headers, species):
    body = {s["id"]: s for s in client.get("/pets/species", headers=auth_headers).json()}
    assert body["dragon"]["name"] == "Ember Dragon"
    assert body["dragon"]["title"] == "The Steadfast Flame"
    blob = " ".join(str(v) for s in body.values() for v in s.values()).lower()
    assert "shenron" not in blob
    assert "dragon ball" not in blob
    assert {k: v["perk"] for k, v in body.items()} == {
        "fox": "+15% XP from tasks",
        "kitty": "+1 treat per habit completed",
        "shiba": "+1 bond on every feed, pat and visit",
        "tabby": "+1 treat per focus session",
        "owl": "+25% XP from learnings, double pet XP from learnings",
        "dragon": "+10% XP from tasks, habits and focus",
    }


def test_repo_text_has_no_third_party_names():
    import pathlib

    root = pathlib.Path(__file__).resolve().parent.parent
    offenders = [
        str(path.relative_to(root))
        for folder in ("alembic", "app", "seed_data")
        for path in (root / folder).rglob("*.py")
        if "__pycache__" not in path.parts
        and any(term in path.read_text().lower() for term in ("shenron", "dragon ball"))
    ]
    assert offenders == []


def test_owned_species_is_unlocked_below_level(client, auth_headers, species, db):
    from app.models.pets import UserPet
    from app.models.users import User

    me(client, auth_headers)
    user = db.query(User).order_by(User.created_at.desc()).first()
    db.add(UserPet(user_id=user.id, species_id="owl", nickname="Hoot", vitality=70))
    db.commit()
    unlocked = {
        s["id"]: s["is_unlocked"] for s in client.get("/pets/species", headers=auth_headers).json()
    }
    assert unlocked["owl"] is True
    assert unlocked["dragon"] is False


def test_concurrent_first_visits_create_one_starter_pet(client, auth_headers, species, db):
    from concurrent.futures import ThreadPoolExecutor

    from app.models.pets import UserPet
    from app.models.users import User

    with ThreadPoolExecutor(max_workers=4) as pool:
        codes = list(
            pool.map(lambda _: client.get("/pets/me", headers=auth_headers).status_code, range(4))
        )
    assert codes == [200] * 4
    user = db.query(User).order_by(User.created_at.desc()).first()
    assert db.query(UserPet).filter(UserPet.user_id == user.id).count() == 1
