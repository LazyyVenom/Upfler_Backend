import uuid
from datetime import date, timedelta

import pytest
from test_add_visible_habit import take, username_of
from test_template_management import approve, new_template, register

from app.models.near import City, NearProfile
from app.models.users import User
from app.services.near import adult_on
from app.utils.dates import utc_today

ADULT = "1998-04-12"
PUNE, MUMBAI, DHAKA = 900001, 900002, 900003


def person_id(db, client, headers):
    return db.query(User.id).filter(User.username == username_of(client, headers)).scalar()


@pytest.fixture(autouse=True)
def cities(db):
    db.query(NearProfile).delete()
    for city_id, name, country, population, names in (
        (PUNE, "Pune", "IN", 3_000_000, "|pune|poona|"),
        (MUMBAI, "Mumbai", "IN", 12_000_000, "|mumbai|bombay|"),
        (DHAKA, "Dhaka", "BD", 10_000_000, "|dhaka|"),
    ):
        db.merge(
            City(
                id=city_id,
                name=name,
                region=None,
                country_code=country,
                population=population,
                search_names=names,
            )
        )
    db.commit()


@pytest.fixture()
def run(client, db, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures, "Near Run")
    approve(db, template_id)
    assert take(client, auth_headers, template_id).status_code == 201
    return template_id


def join(client, headers, city_id=PUNE, birth_date=ADULT):
    return client.put(
        "/near/me", json={"city_id": city_id, "birth_date": birth_date}, headers=headers
    )


def neighbour(client, template_id, city_id=PUNE, publishing_type="PUBLIC"):
    headers = register(client)
    assert take(client, headers, template_id, publishing_type).status_code == 201
    assert join(client, headers, city_id).status_code == 200
    return headers


def people(client, headers, query=""):
    response = client.get(f"/near/people{query}", headers=headers)
    assert response.status_code == 200, response.text
    return {
        section["kind"]: [person["username"] for person in section["people"]]
        for section in response.json()["sections"]
    }


def test_starts_off_and_needs_turning_on(client, auth_headers, run):
    assert client.get("/near/me", headers=auth_headers).json() == {
        "enabled": False,
        "adult_confirmed": False,
        "eligible_on": None,
        "city": None,
    }
    assert client.get("/near/people", headers=auth_headers).status_code == 403
    count = client.get(f"/near/habits/{run}", headers=auth_headers).json()
    assert count == {"enabled": False, "count": 0}
    assert client.get("/near/people").status_code == 401


def test_turning_on_does_not_keep_the_birth_date(client, db, auth_headers):
    body = join(client, auth_headers).json()
    assert body["enabled"] is True
    assert body["city"]["name"] == "Pune"
    profile = db.get(NearProfile, person_id(db, client, auth_headers))
    assert profile.adult_confirmed_at is not None
    assert profile.eligible_on is None


def test_birth_date_and_city_are_checked(client, auth_headers):
    missing = client.put("/near/me", json={"city_id": PUNE}, headers=auth_headers)
    assert missing.status_code == 422
    future = (utc_today() + timedelta(days=3)).isoformat()
    assert join(client, auth_headers, birth_date=future).status_code == 422
    assert join(client, auth_headers, birth_date="1850-01-01").status_code == 422
    assert join(client, auth_headers, city_id=1).status_code == 404


def test_under_18_cannot_retry_with_another_date(client, auth_headers):
    young = date(utc_today().year - 15, 1, 1).isoformat()
    assert join(client, auth_headers, birth_date=young).status_code == 403
    assert join(client, auth_headers).status_code == 403
    settings = client.get("/near/me", headers=auth_headers).json()
    assert settings["enabled"] is False
    assert settings["eligible_on"] is not None


def test_eighteenth_birthday():
    assert adult_on(date(2008, 12, 29)) == date(2026, 12, 29)
    assert adult_on(date(2008, 2, 29)) == date(2026, 3, 1)


def test_same_habit_in_my_city_is_listed(client, auth_headers, run):
    other = neighbour(client, run)
    join(client, auth_headers)
    body = client.get("/near/people", headers=auth_headers).json()
    assert body["city"]["name"] == "Pune"
    assert body["habits"] == [{"id": run, "name": "Near Run"}]
    person = body["sections"][0]["people"][0]
    assert person["username"] == username_of(client, other)
    assert person["habits"] == [{"id": run, "name": "Near Run"}]
    assert person["logged_today"] is False
    assert not {"city", "birth_date", "email"} & set(person)
    count = client.get(f"/near/habits/{run}", headers=auth_headers).json()
    assert count == {"enabled": True, "count": 1}


def test_logging_today_shows(client, auth_headers, run):
    other = neighbour(client, run)
    join(client, auth_headers)
    logged = client.post(
        "/habits/logs",
        json={"template_id": run, "value": 3.0, "date": utc_today().isoformat()},
        headers=other,
    )
    assert logged.status_code < 300, logged.text
    body = client.get("/near/people", headers=auth_headers).json()
    person = body["sections"][0]["people"][0]
    assert person["logged_today"] is True
    assert person["streak"] == 1


def test_sections_and_habit_filter(client, db, auth_headers, run, habit_fixtures):
    walk = new_template(client, auth_headers, habit_fixtures, "Near Walk")
    approve(db, walk)
    similar = username_of(client, neighbour(client, walk))
    same_country = username_of(client, neighbour(client, run, MUMBAI))
    neighbour(client, run, DHAKA)
    same_city = username_of(client, neighbour(client, run))
    join(client, auth_headers)
    assert people(client, auth_headers) == {
        "same_city": [same_city],
        "similar_city": [similar],
        "same_country": [same_country],
    }
    take(client, auth_headers, walk)
    assert people(client, auth_headers, f"?habit_id={walk}")["same_city"] == [similar]
    assert people(client, auth_headers, f"?habit_id={uuid.uuid4()}") == {}


@pytest.mark.parametrize("publishing_type", ["FRIENDS", "PRIVATE"])
def test_hidden_habits_never_match(client, auth_headers, run, publishing_type):
    other = neighbour(client, run, publishing_type=publishing_type)
    join(client, auth_headers)
    me, them = username_of(client, auth_headers), username_of(client, other)
    client.put(f"/users/me/following/{them}", headers=auth_headers)
    client.put(f"/users/me/following/{me}", headers=other)
    assert people(client, auth_headers) == {}
    assert client.get(f"/near/habits/{run}", headers=auth_headers).json()["count"] == 0


def test_my_private_habit_does_not_match_me(client, db, auth_headers, habit_fixtures):
    template_id = new_template(client, auth_headers, habit_fixtures)
    approve(db, template_id)
    take(client, auth_headers, template_id, "PRIVATE")
    neighbour(client, template_id)
    join(client, auth_headers)
    assert people(client, auth_headers) == {}


def test_turning_off_and_blocking_remove_people(client, auth_headers, run):
    leaving, blocked = neighbour(client, run), neighbour(client, run)
    join(client, auth_headers)
    assert len(people(client, auth_headers)["same_city"]) == 2
    assert client.delete("/near/me", headers=leaving).status_code == 204
    name = username_of(client, blocked)
    assert people(client, auth_headers) == {"same_city": [name]}
    me = username_of(client, auth_headers)
    assert client.post(f"/users/{me}/block", headers=blocked).status_code < 300
    assert people(client, auth_headers) == {}
    assert client.get(f"/near/habits/{run}", headers=auth_headers).json()["count"] == 0


def test_turning_on_again_skips_the_birth_date(client, auth_headers):
    join(client, auth_headers)
    client.delete("/near/me", headers=auth_headers)
    again = client.put("/near/me", json={"city_id": PUNE}, headers=auth_headers)
    assert again.status_code == 200
    assert again.json()["enabled"] is True


def test_inactive_and_reported_people_are_left_out(client, db, auth_headers, run, monkeypatch):
    from app.models.moderation import Report, ReportReason, ReportTargetType
    from app.services import near

    other = neighbour(client, run)
    join(client, auth_headers)
    other_id = person_id(db, client, other)
    profile = db.get(NearProfile, other_id)
    joined = profile.enabled_at
    profile.enabled_at = joined - timedelta(days=31)
    db.commit()
    assert people(client, auth_headers) == {}
    profile.enabled_at = joined
    db.commit()
    assert "same_city" in people(client, auth_headers)

    monkeypatch.setattr(near.settings, "AUTO_HIDE_REPORT_THRESHOLD", 1)
    client.post(
        "/habits/logs",
        json={"template_id": run, "value": 1.0, "date": utc_today().isoformat()},
        headers=auth_headers,
    )
    me = db.get(User, person_id(db, client, auth_headers))
    me.created_at = me.created_at - timedelta(days=5)
    db.add(
        Report(
            reporter_id=me.id,
            target_type=ReportTargetType.USER,
            target_id=other_id,
            reason=ReportReason.HARASSMENT,
        )
    )
    db.commit()
    assert people(client, auth_headers) == {}


def test_following_shows_on_the_row(client, auth_headers, run):
    other = neighbour(client, run)
    join(client, auth_headers)
    client.put(f"/users/me/following/{username_of(client, other)}", headers=auth_headers)
    body = client.get("/near/people", headers=auth_headers).json()
    person = body["sections"][0]["people"][0]
    assert (person["you_follow"], person["follows_you"]) == (True, False)


def test_city_search(client, db, auth_headers):
    def names(query):
        found = client.get("/near/cities", params={"query": query}, headers=auth_headers)
        return [city["name"] for city in found.json() if city["id"] in (PUNE, MUMBAI, DHAKA)]

    assert names("poo") == ["Pune"]
    assert names("Bombay") == ["Mumbai"]
    assert names("%") == names("_") == names(" ") == []


def test_city_can_change_twice_a_month(client, auth_headers, monkeypatch):
    from app.core.rate_limit import limiter

    monkeypatch.setattr(limiter, "enabled", True)
    assert join(client, auth_headers, PUNE).status_code == 200
    assert join(client, auth_headers, PUNE).status_code == 200
    assert join(client, auth_headers, MUMBAI).status_code == 200
    assert join(client, auth_headers, DHAKA).status_code == 200
    assert join(client, auth_headers, PUNE).status_code == 429


def test_deleting_the_account_removes_everything(client, db, auth_headers):
    join(client, auth_headers)
    user_id = person_id(db, client, auth_headers)
    db.query(User).filter(User.id == user_id).delete()
    db.commit()
    assert db.query(NearProfile).filter(NearProfile.user_id == user_id).count() == 0


def test_city_file_loads(db):
    from app.db.seed import seed_cities

    assert seed_cities(db) > 30_000
    assert db.query(City).filter(City.search_names.like("%|bangalore|%")).count() == 1
