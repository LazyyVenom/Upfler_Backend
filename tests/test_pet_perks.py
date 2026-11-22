import pytest
from _clock import utc_today
from sqlalchemy import text


@pytest.fixture()
def species(db):
    from app.db.seed import seed_collectible_cards, seed_pet_species

    seed_collectible_cards(db)
    seed_pet_species(db)


def current_user(db):
    from app.models.users import User

    return db.query(User).order_by(User.created_at.desc()).first()


def add_pet(db, species_id, primary=True):
    from app.models.pets import UserPet

    user = current_user(db)
    pet = UserPet(user_id=user.id, species_id=species_id, nickname=species_id, is_primary=primary)
    db.add(pet)
    db.commit()
    db.refresh(pet)
    return pet


def reload(db, pet):
    db.expire_all()
    return db.get(type(pet), pet.id)


def xp(client, headers):
    return client.get("/xp/me", headers=headers).json()["xp"]


def complete_task(client, headers):
    task_id = client.post("/tasks", json={"title": "t"}, headers=headers).json()["id"]
    response = client.patch(f"/tasks/{task_id}", json={"completed": True}, headers=headers)
    return task_id, response.json()["rewards"]


def test_fox_boosts_task_xp(client, auth_headers, species, db):
    add_pet(db, "fox")
    _, rewards = complete_task(client, auth_headers)
    assert rewards["xp"] == 34
    assert xp(client, auth_headers) == 34


def test_kitty_extra_treat_on_habit(client, auth_headers, species, db, habit):
    add_pet(db, "kitty")
    done = client.post(
        "/habits/logs",
        json={"template_id": habit, "date": utc_today().isoformat(), "value": 5.0},
        headers=auth_headers,
    )
    assert done.json()["rewards"]["treats"] == 3
    assert done.json()["rewards"]["xp"] == 50


def test_owl_learning_xp_and_pet_xp(client, auth_headers, species, db):
    owl = add_pet(db, "owl")
    created = client.post("/learnings", json={"title": "x", "takeaway": "y"}, headers=auth_headers)
    assert created.status_code == 201, created.text
    assert created.json()["rewards"]["xp"] == 50
    assert created.json()["rewards"]["pet_xp"] == 10
    owl = reload(db, owl)
    assert owl.wisdom_points == 1
    assert owl.xp == 10


def test_dragon_boosts_focus_xp(client, auth_headers, species, db):
    from app.models.rewards import RewardSource
    from app.services.rewards import award

    add_pet(db, "dragon")
    summary = award(db, current_user(db), RewardSource.FOCUS_SESSION, "focus-1")
    db.commit()
    assert summary.xp == 22


def test_tabby_extra_treat_on_focus_session(client, auth_headers, species, db):
    from app.models.rewards import RewardSource
    from app.services.pet_perks import apply_perk
    from app.services.reward_rules import REWARD_RULES
    from app.services.rewards import award

    base = REWARD_RULES[RewardSource.FOCUS_SESSION]
    add_pet(db, "tabby")
    summary = award(db, current_user(db), RewardSource.FOCUS_SESSION, "focus-tabby")
    db.commit()
    assert summary.treats == base.treats + 1
    assert summary.xp == base.xp
    assert apply_perk("tabby", RewardSource.FOCUS_SESSION, base).treats == base.treats + 1


def test_shiba_bond_bonus_on_feed_non_primary(client, auth_headers, species, db):
    from app.models.rewards import UserWallet
    from app.services.rewards import get_wallet

    add_pet(db, "fox")
    shiba = add_pet(db, "shiba", primary=False)
    user = current_user(db)
    get_wallet(db, user.id)
    db.query(UserWallet).filter(UserWallet.user_id == user.id).update({"treats": 3})
    db.execute(text("UPDATE user_pets SET vitality = 10"))
    db.commit()
    before = shiba.bond_points
    fed = client.post(f"/pets/{shiba.id}/feed", headers=auth_headers)
    assert fed.status_code == 200
    assert fed.json()["pet"]["bond_points"] == before + 3


def test_shiba_bond_bonus_on_interact(client, auth_headers, species, db):
    from app.services.pets import INTERACT_BOND

    add_pet(db, "fox")
    shiba = add_pet(db, "shiba", primary=False)
    db.execute(text("UPDATE user_pets SET last_interacted_at = NULL"))
    db.commit()
    before = shiba.bond_points
    response = client.post(f"/pets/{shiba.id}/interact", headers=auth_headers).json()
    assert response["rewarded"] is True
    assert response["pet"]["bond_points"] == before + INTERACT_BOND + 1


def test_shiba_bond_bonus_on_daily_visit(client, auth_headers, species, db):
    from app.services.pets import VISIT_BOND

    shiba = add_pet(db, "shiba")
    before = shiba.bond_points
    response = client.post("/pets/daily-visit", headers=auth_headers).json()
    assert response["rewarded"] is True
    assert response["pet"]["species_id"] == "shiba"
    assert response["pet"]["bond_points"] == before + VISIT_BOND + 1


@pytest.mark.parametrize(
    ("species_id", "source"),
    [
        ("fox", "LEARNING_CREATE"),
        ("fox", "HABIT_COMPLETE"),
        ("kitty", "TASK_COMPLETE"),
        ("tabby", "TASK_COMPLETE"),
        ("tabby", "HABIT_COMPLETE"),
        ("tabby", "LEARNING_CREATE"),
        ("owl", "TASK_COMPLETE"),
        ("dragon", "LEARNING_CREATE"),
        ("shiba", "TASK_COMPLETE"),
        (None, "TASK_COMPLETE"),
        (None, "LEARNING_CREATE"),
    ],
)
def test_apply_perk_leaves_other_sources_unchanged(species_id, source):
    from app.models.rewards import RewardSource
    from app.services.pet_perks import apply_perk
    from app.services.reward_rules import REWARD_RULES

    base = REWARD_RULES[RewardSource(source)]
    assert apply_perk(species_id, RewardSource(source), base) == base


def test_bond_bonus_only_for_shiba():
    from app.services.pet_perks import bond_bonus

    assert bond_bonus("shiba") == 1
    assert [bond_bonus(s) for s in ("fox", "kitty", "tabby", "owl", "dragon")] == [0] * 5


def test_learning_adds_wisdom_for_fox_and_revokes_on_delete(client, auth_headers, species, db):
    fox = add_pet(db, "fox")
    created = client.post(
        "/learnings", json={"title": "x", "takeaway": "y"}, headers=auth_headers
    ).json()
    assert created["rewards"]["xp"] == 40
    assert created["rewards"]["pet_xp"] == 5
    fox = reload(db, fox)
    assert (fox.wisdom_points, fox.xp) == (1, 5)
    client.delete(f"/learnings/{created['id']}", headers=auth_headers)
    fox = reload(db, fox)
    assert (fox.wisdom_points, fox.xp) == (0, 0)
    assert xp(client, auth_headers) == 0


def test_boosted_award_revoke_is_exact(client, auth_headers, species, db):
    add_pet(db, "fox")
    start = xp(client, auth_headers)
    task_id, rewards = complete_task(client, auth_headers)
    assert rewards["xp"] == 34
    client.patch(f"/tasks/{task_id}", json={"completed": False}, headers=auth_headers)
    assert xp(client, auth_headers) == start


def test_perk_respects_daily_cap(client, auth_headers, species, db):
    from app.models.rewards import RewardSource
    from app.services.reward_rules import RewardBundle
    from app.services.rewards import award

    add_pet(db, "fox")
    user = current_user(db)
    award(db, user, RewardSource.TASK_COMPLETE, "seed", RewardBundle(xp=268))
    summary = award(db, user, RewardSource.TASK_COMPLETE, "partial")
    db.commit()
    assert summary.xp == 32
