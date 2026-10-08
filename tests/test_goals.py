import uuid

from tests.test_auth_users_hardening import headers_for, register


def create_goal(client, headers, **overrides):
    body = {"title": "Run", "publishing_type": "PRIVATE", **overrides}
    response = client.post("/goals", json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_patch_goal_updates_only_given_fields(client):
    owner, _ = register(client)
    headers = headers_for(owner)
    goal = create_goal(client, headers, description="d", quote="q")
    response = client.patch(
        f"/goals/{goal['id']}",
        json={"title": "Run more", "publishing_type": "PUBLIC"},
        headers=headers,
    )
    assert response.status_code == 200
    body = response.json()
    assert body["title"] == "Run more"
    assert body["publishing_type"] == "PUBLIC"
    assert body["description"] == "d"
    assert body["quote"] == "q"
    assert body["id"] == goal["id"]


def test_patch_goal_can_clear_description_and_quote(client):
    owner, _ = register(client)
    headers = headers_for(owner)
    goal = create_goal(client, headers, description="d", quote="q")
    response = client.patch(
        f"/goals/{goal['id']}", json={"description": None, "quote": None}, headers=headers
    )
    assert response.status_code == 200
    assert response.json()["description"] is None
    assert response.json()["quote"] is None


def test_patch_goal_validation(client):
    owner, _ = register(client)
    headers = headers_for(owner)
    goal = create_goal(client, headers)
    url = f"/goals/{goal['id']}"
    assert client.patch(url, json={"title": ""}, headers=headers).status_code == 422
    assert client.patch(url, json={"title": "x" * 201}, headers=headers).status_code == 422
    assert client.patch(url, json={"description": "x" * 2001}, headers=headers).status_code == 422
    assert client.patch(url, json={"quote": "x" * 501}, headers=headers).status_code == 422
    assert client.patch(url, json={"publishing_type": "NOPE"}, headers=headers).status_code == 422


def test_patch_and_delete_goal_are_owner_only(client):
    owner, _ = register(client)
    other, _ = register(client)
    goal = create_goal(client, headers_for(owner))
    url = f"/goals/{goal['id']}"
    assert client.patch(url, json={"title": "x"}, headers=headers_for(other)).status_code == 404
    assert client.delete(url, headers=headers_for(other)).status_code == 404
    mine = client.get("/goals/me", headers=headers_for(owner)).json()["items"]
    assert [g["title"] for g in mine] == ["Run"]


def test_delete_goal(client):
    owner, _ = register(client)
    headers = headers_for(owner)
    goal = create_goal(client, headers)
    assert client.delete(f"/goals/{goal['id']}", headers=headers).status_code == 204
    assert client.get("/goals/me", headers=headers).json()["items"] == []
    assert client.delete(f"/goals/{goal['id']}", headers=headers).status_code == 404


def test_unknown_goal_is_404(client):
    owner, _ = register(client)
    headers = headers_for(owner)
    url = f"/goals/{uuid.uuid4()}"
    assert client.patch(url, json={"title": "x"}, headers=headers).status_code == 404
    assert client.delete(url, headers=headers).status_code == 404


def test_goals_require_auth(client):
    url = f"/goals/{uuid.uuid4()}"
    assert client.patch(url, json={"title": "x"}).status_code in (401, 403)
    assert client.delete(url).status_code in (401, 403)
