import pytest

GET_ROUTES_REQUIRING_AUTH = [
    "/users/me",
    "/users",
    "/users/interests/me",
    "/users/me/followers",
    "/users/me/following",
    "/xp/me",
    "/tasks/me",
    "/goals/me",
    "/categories",
    "/habits/me",
    "/habits/templates",
    "/habits/templates/me",
]


def collect_get_paths(app):
    paths = []
    for route in app.routes:
        methods = getattr(route, "methods", set())
        path = getattr(route, "path", "")
        if "GET" in methods and "{" not in path:
            paths.append(path)
    return paths


def test_public_routes_respond(client):
    assert client.get("/").status_code == 200
    assert client.get("/health").status_code == 200


@pytest.mark.parametrize("path", GET_ROUTES_REQUIRING_AUTH)
def test_authenticated_get_routes_do_not_error(client, auth_headers, path):
    response = client.get(path, headers=auth_headers)
    assert response.status_code < 500, f"{path} returned {response.status_code}"
    assert response.status_code != 404, f"{path} is not registered"


@pytest.mark.parametrize("path", GET_ROUTES_REQUIRING_AUTH)
def test_authenticated_get_routes_reject_anonymous(client, path):
    assert client.get(path).status_code == 401


def test_no_parameterless_get_route_returns_500(client, auth_headers, app):
    failures = []
    for path in collect_get_paths(app):
        if client.get(path, headers=auth_headers).status_code >= 500:
            failures.append(path)
    assert not failures, f"routes returned 5xx: {failures}"
