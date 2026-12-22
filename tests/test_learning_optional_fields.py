from test_seo import json_ld, meta, render, root, shell  # noqa: F401
from test_social_posts import register


def create(client, headers, **body):
    return client.post("/learnings", json={"title": "Title", **body}, headers=headers)


def categories(client, headers):
    response = client.get("/learnings/me/categories", headers=headers)
    assert response.status_code == 200, response.text
    return response.json()["items"]


def test_create_with_title_only(client):
    _, owner = register(client)
    response = create(client, owner)
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["takeaway"] is None
    assert body["category"] is None
    listed = client.get("/learnings", headers=owner).json()["items"][0]
    assert listed["takeaway"] is None
    assert listed["category"] is None


def test_create_normalizes_blank_and_padded_values(client):
    _, owner = register(client)
    response = create(client, owner, title="  Spaced  ", takeaway="   ", category="  ")
    assert response.status_code == 201, response.text
    body = response.json()
    assert body["title"] == "Spaced"
    assert body["takeaway"] is None
    assert body["category"] is None

    padded = create(client, owner, takeaway=" Keep going ", category="  Mindset ").json()
    assert padded["takeaway"] == "Keep going"
    assert padded["category"] == "Mindset"


def test_create_rejects_blank_title_and_long_category(client):
    _, owner = register(client)
    assert create(client, owner, title="   ").status_code == 422
    assert client.post("/learnings", json={}, headers=owner).status_code == 422
    assert create(client, owner, category="c" * 101).status_code == 422
    assert create(client, owner, category=f"  {'c' * 100}  ").status_code == 201


def test_update_can_clear_and_keep_optional_fields(client):
    _, owner = register(client)
    learning = create(client, owner, takeaway="Body", category="Focus").json()
    url = f"/learnings/{learning['id']}"

    kept = client.patch(url, json={"title": "Renamed"}, headers=owner).json()
    assert (kept["title"], kept["takeaway"], kept["category"]) == ("Renamed", "Body", "Focus")

    cleared = client.patch(url, json={"takeaway": " ", "category": None}, headers=owner).json()
    assert cleared["takeaway"] is None
    assert cleared["category"] is None

    restored = client.patch(url, json={"takeaway": "New", "category": " Work "}, headers=owner)
    assert restored.json()["takeaway"] == "New"
    assert restored.json()["category"] == "Work"
    assert client.patch(url, json={"title": "  "}, headers=owner).status_code == 422


def test_categories_are_own_distinct_and_recent_first(client):
    _, owner = register(client)
    _, other = register(client)
    assert categories(client, owner) == []

    create(client, owner, category="Focus")
    create(client, owner, category="Health")
    create(client, owner)
    create(client, owner, category="focus")
    deleted = create(client, owner, category="Gone").json()
    assert client.delete(f"/learnings/{deleted['id']}", headers=owner).status_code == 204
    create(client, other, category="Other")

    assert categories(client, owner) == ["focus", "Health"]
    assert categories(client, other) == ["Other"]
    assert client.get("/learnings/me/categories").status_code == 401


def test_categories_follow_edits(client):
    _, owner = register(client)
    first = create(client, owner, category="Alpha").json()
    create(client, owner, category="Beta")
    client.patch(f"/learnings/{first['id']}", json={"category": "Gamma"}, headers=owner)
    assert categories(client, owner) == ["Gamma", "Beta"]


def test_post_attachment_with_title_only_learning(client):
    _, owner = register(client)
    response = client.post(
        "/social/posts",
        json={
            "content": "x",
            "publishing_type": "PUBLIC",
            "attachments": [
                {
                    "attachment_type": "LEARNING",
                    "new_learning": {"title": "Only title", "takeaway": "", "category": " "},
                }
            ],
        },
        headers=owner,
    )
    assert response.status_code == 201, response.text
    attachment = response.json()["attachments"][0]
    assert attachment["snapshot_data"] == {
        "title": "Only title",
        "takeaway": None,
        "category": None,
    }
    detail = client.get(f"/learnings/{attachment['learning_id']}").json()
    assert detail["takeaway"] is None
    assert detail["category"] is None

    existing = create(client, owner, publishing_type="PUBLIC").json()
    second = client.post(
        "/social/posts",
        json={
            "content": "y",
            "attachments": [{"attachment_type": "LEARNING", "learning_id": existing["id"]}],
        },
        headers=owner,
    )
    assert second.status_code == 201, second.text
    assert second.json()["attachments"][0]["snapshot_data"]["takeaway"] is None


def test_seo_learning_page_without_takeaway(client, shell):  # noqa: F811
    name, owner = register(client)
    learning = create(client, owner, title="Bare idea", publishing_type="PUBLIC").json()
    response = render(client, f"l/{learning['id']}")
    assert response.status_code == 200
    html = response.text
    assert "None" not in root(html)
    assert root(html).count("<p>") == 1
    assert meta(html, "name", "description") == "A learning shared by Post on UpFler."
    data = json_ld(html)
    assert data["headline"] == "Bare idea"
    assert data["articleBody"] == "Bare idea"
