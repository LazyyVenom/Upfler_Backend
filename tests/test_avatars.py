import pytest


def test_avatar_manifest_unauthenticated(client):
    response = client.get("/avatars/manifest")
    assert response.status_code == 401


def test_avatar_manifest_authenticated(client, auth_headers):
    response = client.get("/avatars/manifest", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "items_by_slot" in data
    slots = data["items_by_slot"]

    assert "hairStyle" in slots
    assert "headwear" in slots
    assert "glasses" in slots
    assert "facialHair" in slots
    assert "skinTone" in slots

    trainer_hair = next((item for item in slots["hairStyle"] if item["slug"] == "trainer"), None)
    assert trainer_hair == {
        "slug": "trainer",
        "slot": "hairStyle",
        "name": "Classic Trainer",
        "color_channel": None,
    }


def test_user_avatar_lifecycle(client, auth_headers):
    res_get_initial = client.get("/avatars/me", headers=auth_headers)
    assert res_get_initial.status_code == 200
    assert res_get_initial.json()["version"] == 1

    payload = {
        "loadout": {
            "hairStyle": "trainer",
            "headwear": "none",
            "glasses": "none",
            "facialHair": "none",
            "skinTone": "peach",
            "hairColor": "brown",
        },
        "svg_data": "data:image/svg+xml;utf8,<svg viewBox='0 0 32 32'><rect width='32' height='32' fill='#234e40'/></svg>",
    }
    res_save = client.put("/avatars/me", json=payload, headers=auth_headers)
    assert res_save.status_code == 200
    save_data = res_save.json()
    assert save_data["loadout"]["hairStyle"] == "trainer"
    assert save_data["loadout"]["headwear"] == "none"
    assert save_data["version"] >= 1

    res_get_updated = client.get("/avatars/me", headers=auth_headers)
    assert res_get_updated.status_code == 200
    assert res_get_updated.json()["loadout"]["hairStyle"] == "trainer"

    res_user = client.get("/users/me", headers=auth_headers)
    assert res_user.status_code == 200
    username = res_user.json()["username"]
    assert res_user.json()["avatar_url"] == payload["svg_data"]

    res_svg = client.get(f"/avatars/{username}.svg")
    assert res_svg.status_code == 200
    assert res_svg.headers["content-type"].startswith("image/svg+xml")
    assert "must-revalidate" in res_svg.headers.get("cache-control", "")
    assert "<svg" in res_svg.text

    res_profile = client.get(f"/users/profile/{username}", headers=auth_headers)
    assert res_profile.status_code == 200
    assert res_profile.json()["avatar_url"] == payload["svg_data"]


def test_formerly_gated_items_are_open(client, auth_headers, db):
    from app.db.seed import seed_avatar_assets_table

    seed_avatar_assets_table(db)
    loadout = {
        "headwear": "headphones",
        "headwearColor": "gold",
        "glasses": "vrVisor",
        "aura": "sparkles",
    }
    response = client.put(
        "/avatars/me",
        json={"loadout": loadout, "svg_data": "data:image/svg+xml,<svg/>"},
        headers=auth_headers,
    )
    assert response.status_code == 200


SAFE_SVG = (
    "data:image/svg+xml;utf8,"
    "%3Csvg%20xmlns%3D%22http%3A%2F%2Fwww.w3.org%2F2000%2Fsvg%22%20viewBox%3D%220%200%2032%2032%22"
    "%20style%3D%22image-rendering%3Apixelated%3B%22%3E%3Crect%20width%3D%2232%22%20height%3D%2232%22"
    "%20fill%3D%22%23234e40%22%2F%3E%3C%2Fsvg%3E"
)


def save(client, headers, loadout=None, svg_data=SAFE_SVG):
    return client.put(
        "/avatars/me",
        json={
            "loadout": loadout if loadout is not None else {"hairStyle": "trainer"},
            "svg_data": svg_data,
        },
        headers=headers,
    )


def test_url_encoded_svg_is_accepted_and_served_decoded(client, auth_headers):
    assert save(client, auth_headers).status_code == 200
    username = client.get("/users/me", headers=auth_headers).json()["username"]
    res = client.get(f"/avatars/{username}.svg")
    assert res.status_code == 200
    assert res.text.startswith("<svg")
    assert "default-src 'none'" in res.headers["content-security-policy"]
    assert res.headers["x-content-type-options"] == "nosniff"
    assert "immutable" not in res.headers["cache-control"]
    assert res.headers["etag"]


@pytest.mark.parametrize(
    "svg",
    [
        "data:image/svg+xml,<svg><script>alert(1)</script></svg>",
        "data:image/svg+xml,<svg onload='alert(1)'/>",
        "data:image/svg+xml,<svg><foreignObject><div/></foreignObject></svg>",
        "data:image/svg+xml,<svg><image href='https://evil.example/x.png'/></svg>",
        "data:image/svg+xml,<svg><use xlink:href='#a' xmlns:xlink='http://www.w3.org/1999/xlink'/></svg>",
        "data:image/svg+xml,<svg><rect fill='url(https://evil.example/x)'/></svg>",
        "data:image/svg+xml,<svg><rect style='background:url(https://evil.example/x)'/></svg>",
        "data:image/svg+xml,<!DOCTYPE svg [<!ENTITY a 'b'>]><svg>&a;</svg>",
        "data:image/svg+xml,<html/>",
        "data:image/svg+xml,<svg>",
        "data:text/html,<svg/>",
        "<svg/>",
        "data:image/svg+xml,%3Csvg%3E%3Cscript%3Ealert(1)%3C%2Fscript%3E%3C%2Fsvg%3E",
        "data:image/svg+xml,<svg>" + "<rect/>" * 20000 + "</svg>",
        "data:image/svg+xml,<?xml-stylesheet type='text/xsl' href='http://evil/x.xsl'?><svg/>",
        "data:image/svg+xml,<svg><?xml-stylesheet href='http://evil/x.css'?></svg>",
        "data:image/svg+xml,%3C%3Fxml-stylesheet href='x'%3F%3E<svg/>",
    ],
)
def test_unsafe_svg_is_rejected(client, auth_headers, svg):
    assert save(client, auth_headers, svg_data=svg).status_code == 422


@pytest.mark.parametrize(
    "loadout",
    [
        {"glassesColor": ["neon"]},
        {"glassesColor": {"slug": "neon"}},
        {"glassesColor": 3},
        {"headwear": "doesNotExist"},
    ],
)
def test_malformed_or_unknown_loadout_is_rejected(client, auth_headers, loadout):
    assert save(client, auth_headers, loadout=loadout).status_code == 422


def test_inactive_asset_is_rejected(client, auth_headers, db):
    from app.models.avatars import AvatarAsset

    asset = db.query(AvatarAsset).filter_by(slot="mouth", slug="grin").one()
    asset.is_active = False
    db.commit()
    try:
        assert save(client, auth_headers, loadout={"mouth": "grin"}).status_code == 422
    finally:
        asset.is_active = True
        db.commit()


def test_non_catalog_keys_and_frontend_slugs_are_accepted(client, auth_headers):
    loadout = {
        "hairStyle": "trainer",
        "headwearColor": "black",
        "glassesColor": "silver",
        "facialHair": "stubble",
        "bgColor": "#234e40",
        "shirtColor": "navy",
        "displayMode": "framed",
    }
    assert save(client, auth_headers, loadout=loadout).status_code == 200


def test_resave_increments_version(client, auth_headers):
    first = save(client, auth_headers).json()["version"]
    assert save(client, auth_headers).json()["version"] == first + 1


def test_suspended_users_avatar_is_not_served(client, auth_headers, db):
    from app.models.users import AccountStatus, User

    save(client, auth_headers)
    username = client.get("/users/me", headers=auth_headers).json()["username"]
    user = db.query(User).filter_by(username=username).one()
    user.account_status = AccountStatus.SUSPENDED
    db.commit()
    assert client.get(f"/avatars/{username}.svg").status_code == 404


def test_previously_gated_items_can_be_saved(client, auth_headers, db):
    from app.db.seed import seed_avatar_assets_table

    seed_avatar_assets_table(db)
    response = client.put(
        "/avatars/me",
        json={
            "loadout": {"skinTone": "deepBronze", "glassesColor": "neon", "hairStyle": "spiky"},
            "svg_data": "data:image/svg+xml,<svg/>",
        },
        headers=auth_headers,
    )
    assert response.status_code == 200


def _padded_svg(length):
    head = "data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'>"
    tail = "</svg>"
    rect = "<rect x='1' y='1' width='1' height='1' fill='#123456'/>"
    body = rect * ((length - len(head) - len(tail)) // len(rect))
    markup = head + body + tail
    return markup + " " * (length - len(markup))


def test_avatar_size_bound_fits_real_avatars_but_rejects_bloat(client, auth_headers):
    from app.schemas.avatars import SVG_DATA_MAX_LENGTH

    assert SVG_DATA_MAX_LENGTH == 40_000
    assert save(client, auth_headers, svg_data=_padded_svg(20_000)).status_code == 200
    assert save(client, auth_headers, svg_data=_padded_svg(SVG_DATA_MAX_LENGTH)).status_code == 200
    too_big = save(client, auth_headers, svg_data=_padded_svg(SVG_DATA_MAX_LENGTH + 1))
    assert too_big.status_code == 422
