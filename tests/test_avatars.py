def test_avatar_manifest_unauthenticated(client):
    response = client.get("/avatars/manifest")
    assert response.status_code == 401


def test_avatar_manifest_authenticated(client, auth_headers):
    response = client.get("/avatars/manifest", headers=auth_headers)
    assert response.status_code == 200
    data = response.json()
    assert "items_by_slot" in data
    slots = data["items_by_slot"]

    # Verify key slots exist
    assert "hairStyle" in slots
    assert "headwear" in slots
    assert "glasses" in slots
    assert "facialHair" in slots
    assert "skinTone" in slots

    # Verify free items are unlocked
    trainer_hair = next((item for item in slots["hairStyle"] if item["slug"] == "trainer"), None)
    assert trainer_hair is not None
    assert trainer_hair["is_unlocked"] is True


def test_user_avatar_lifecycle(client, auth_headers):
    # 1. Initial GET /avatars/me should return empty defaults
    res_get_initial = client.get("/avatars/me", headers=auth_headers)
    assert res_get_initial.status_code == 200
    assert res_get_initial.json()["version"] == 1

    # 2. PUT /avatars/me saves the active loadout + SVG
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

    # 3. GET /avatars/me returns the saved loadout
    res_get_updated = client.get("/avatars/me", headers=auth_headers)
    assert res_get_updated.status_code == 200
    assert res_get_updated.json()["loadout"]["hairStyle"] == "trainer"

    # 4. Fetch user details to get username
    res_user = client.get("/users/me", headers=auth_headers)
    assert res_user.status_code == 200
    username = res_user.json()["username"]
    assert res_user.json()["avatar_url"] == payload["svg_data"]

    # 5. Public SVG route returns raw SVG with immutable caching
    res_svg = client.get(f"/avatars/{username}.svg")
    assert res_svg.status_code == 200
    assert res_svg.headers["content-type"].startswith("image/svg+xml")
    assert "max-age=31536000" in res_svg.headers.get("cache-control", "")
    assert "<svg" in res_svg.text

    # 6. Profile endpoint for other users returns their pixel avatar
    res_profile = client.get(f"/users/profile/{username}", headers=auth_headers)
    assert res_profile.status_code == 200
    assert res_profile.json()["avatar_url"] == payload["svg_data"]


def test_saving_locked_item_is_rejected(client, auth_headers, db):
    from app.db.seed import seed_avatar_assets_table

    seed_avatar_assets_table(db)
    response = client.put(
        "/avatars/me",
        json={"loadout": {"skinTone": "deepBronze"}, "svg_data": "data:image/svg+xml,<svg/>"},
        headers=auth_headers,
    )
    assert response.status_code == 403
