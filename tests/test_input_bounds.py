import pytest
from _clock import utc_today

PAGE_VALUES = [
    "%2B-5",
    "-+5",
    "+5",
    " 7 ",
    "1" * 5000,
    "-" + "1" * 5000,
    "%D9%A5",
    "1e3",
    "0x10",
    "",
    "nan",
    "%EF%BC%95",
]


@pytest.mark.parametrize("page", PAGE_VALUES)
@pytest.mark.parametrize("path", ["/social/feed", "/leaderboards", "/learnings", "/health"])
def test_page_param_never_crashes(client, auth_headers, path, page):
    response = client.get(f"{path}?page={page}", headers=auth_headers)
    assert response.status_code < 500, response.text


def test_oversized_page_is_rejected(client, auth_headers):
    for page in ("10001", "+10001", "0000010001", "9" * 5000):
        response = client.get(f"/social/feed?page={page}", headers=auth_headers)
        assert response.status_code == 422, page
    assert client.get("/social/feed?page=00010000", headers=auth_headers).status_code == 200


def raw_post(client, path, body, headers):
    return client.post(path, content=body, headers={**headers, "Content-Type": "application/json"})


@pytest.mark.parametrize("value", ["Infinity", "-Infinity", "NaN", "1e300", "1.7e308", "0"])
def test_take_habit_rejects_unbounded_targets(client, auth_headers, habit, value):
    body = f'{{"template_id": "{habit}", "target_value": {value}}}'
    assert raw_post(client, "/habits", body, auth_headers).status_code == 422
    assert client.get("/habits/me", headers=auth_headers).status_code == 200


@pytest.mark.parametrize("value", ["Infinity", "NaN", "1e300", "-1e300"])
@pytest.mark.parametrize("mode", ["SET", "INCREMENT"])
def test_habit_log_rejects_unbounded_values(client, auth_headers, habit, value, mode):
    body = (
        f'{{"template_id": "{habit}", "value": {value}, "date": "{utc_today().isoformat()}", '
        f'"mode": "{mode}"}}'
    )
    assert raw_post(client, "/habits/logs", body, auth_headers).status_code == 422


def test_repeated_max_increments_do_not_overflow(client, auth_headers, habit):
    for _ in range(3):
        response = client.post(
            "/habits/logs",
            json={
                "template_id": habit,
                "value": 1e9,
                "date": utc_today().isoformat(),
                "mode": "INCREMENT",
            },
            headers=auth_headers,
        )
        assert response.status_code < 300, response.text
    assert client.get("/habits/me", headers=auth_headers).status_code == 200
    assert client.get("/habits/me/stats/overview", headers=auth_headers).status_code == 200


def make_tracker(client, headers):
    response = client.post(
        "/progress-trackers", json={"title": "Savings", "target_value": 100}, headers=headers
    )
    assert response.status_code == 201, response.text
    return response.json()["id"]


@pytest.mark.parametrize("value", ["Infinity", "NaN", "1e300", "1.7e308", "-1e13"])
def test_tracker_inputs_are_bounded(client, auth_headers, value):
    tracker = make_tracker(client, auth_headers)
    base = f"/progress-trackers/{tracker}"
    assert (
        raw_post(client, f"{base}/entries", f'{{"amount": {value}}}', auth_headers).status_code
        == 422
    )
    put = client.put(
        f"{base}/value",
        content=f'{{"value": {value}}}',
        headers={**auth_headers, "Content-Type": "application/json"},
    )
    assert put.status_code == 422
    create = raw_post(
        client, "/progress-trackers", f'{{"title": "x", "target_value": {value}}}', auth_headers
    )
    assert create.status_code == 422
    create = raw_post(
        client,
        "/progress-trackers",
        f'{{"title": "x", "target_value": 5, "step": {value}}}',
        auth_headers,
    )
    assert create.status_code == 422
    assert client.get("/progress-trackers", headers=auth_headers).status_code == 200


def test_tracker_max_entries_stay_finite(client, auth_headers):
    tracker = make_tracker(client, auth_headers)
    for _ in range(3):
        response = client.post(
            f"/progress-trackers/{tracker}/entries", json={"amount": 1e12}, headers=auth_headers
        )
        assert response.status_code == 200, response.text
    listed = client.get("/progress-trackers", headers=auth_headers)
    assert listed.status_code == 200
    assert listed.json()[0]["current_value"] == 3e12


@pytest.mark.parametrize(
    "query",
    [
        "to_date=9999-12-31",
        "from_date=0001-01-01",
        "from_date=9999-12-31&to_date=9999-12-31",
        "from_date=0001-01-01&to_date=9999-12-31",
    ],
)
def test_focus_date_extremes_do_not_crash(client, auth_headers, query):
    assert client.get(f"/focus/sessions?{query}", headers=auth_headers).status_code < 500
    assert client.get(f"/focus/stats?{query}", headers=auth_headers).status_code < 500
