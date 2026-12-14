import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

STRONG = "k" * 48
SESSION_STRONG = "s" * 48


def production_settings(**overrides):
    from app.configs.config import Settings

    values = {
        "ENVIRONMENT": "production",
        "DATABASE_URL": "postgresql://user:pass@localhost:5432/db",
        "SECRET_KEY": STRONG,
        "SESSION_SECRET_KEY": SESSION_STRONG,
        "GOOGLE_OAUTH_CLIENT_ID": "id",
        "GOOGLE_OAUTH_CLIENT_SECRET": "secret",
        "GOOGLE_REDIRECT_URL": "https://api.upfler.com/auth/google/callback",
        "CORS_ORIGINS": "https://upfler.com",
        "TRUSTED_HOSTS": "api.upfler.com",
        "APPLE_CLIENT_IDS": "com.upfler.app",
    }
    values.update(overrides)
    return Settings(_env_file=None, **values)


@pytest.fixture()
def production_client(app):
    from main import create_app

    return TestClient(
        create_app(production_settings()),
        base_url="https://api.upfler.com",
        raise_server_exceptions=False,
    )


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_production_hides_api_docs(production_client, path):
    assert production_client.get(path).status_code == 404


def test_development_keeps_api_docs(client):
    assert client.get("/openapi.json").status_code == 200


def test_short_secret_key_refused_in_production():
    with pytest.raises(ValidationError, match="SECRET_KEY"):
        production_settings(SECRET_KEY="short-secret")


def test_short_session_key_refused_in_production():
    with pytest.raises(ValidationError, match="SESSION_SECRET_KEY"):
        production_settings(SESSION_SECRET_KEY="short-secret")


def test_wildcard_trusted_hosts_refused_in_production():
    with pytest.raises(ValidationError, match="TRUSTED_HOSTS"):
        production_settings(TRUSTED_HOSTS="*")


def test_debug_refused_in_production():
    with pytest.raises(ValidationError, match="DEBUG"):
        production_settings(DEBUG=True)


def test_short_secret_key_allowed_outside_production():
    assert production_settings(ENVIRONMENT="development", SECRET_KEY="short").SECRET_KEY


def test_settings_split_lists():
    settings = production_settings(
        CORS_ORIGINS="https://upfler.com, https://www.upfler.com",
        TRUSTED_HOSTS="api.upfler.com,localhost",
    )
    assert settings.CORS_ORIGINS == ["https://upfler.com", "https://www.upfler.com"]
    assert settings.TRUSTED_HOSTS == ["api.upfler.com", "localhost"]


def test_google_redirect_defaults():
    settings = production_settings()
    assert settings.WEB_GOOGLE_REDIRECT == "https://upfler.com/google-callback"
    assert settings.MOBILE_GOOGLE_REDIRECT == "upfler://auth"


def test_unknown_host_rejected(production_client):
    response = production_client.get("/health", headers={"host": "evil.example.com"})
    assert response.status_code == 400


def test_known_host_served_with_security_headers(production_client):
    response = production_client.get("/health")
    assert response.status_code == 200
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert response.headers["x-frame-options"] == "DENY"


def test_security_headers_on_errors(client):
    response = client.get("/users/me")
    assert response.status_code == 401
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"


def test_cors_only_allows_configured_origins(production_client):
    allowed = production_client.options(
        "/health",
        headers={"origin": "https://upfler.com", "access-control-request-method": "GET"},
    )
    assert allowed.headers.get("access-control-allow-origin") == "https://upfler.com"
    denied = production_client.options(
        "/health",
        headers={"origin": "https://evil.example.com", "access-control-request-method": "GET"},
    )
    assert "access-control-allow-origin" not in denied.headers


def test_body_over_limit_rejected_with_413(client, auth_headers):
    payload = b'{"bio": "' + b"a" * (256 * 1024) + b'"}'
    response = client.patch(
        "/users/me",
        content=payload,
        headers={**auth_headers, "content-type": "application/json"},
    )
    assert response.status_code == 413
    assert response.json() == {"detail": "Request body too large"}


def test_streamed_body_over_limit_rejected_with_413(client, auth_headers):
    def chunks():
        yield b'{"bio": "'
        for _ in range(40):
            yield b"a" * 8192
        yield b'"}'

    response = client.patch(
        "/users/me",
        content=chunks(),
        headers={**auth_headers, "content-type": "application/json"},
    )
    assert response.status_code == 413


def test_body_under_limit_accepted(client, auth_headers):
    response = client.patch("/users/me", json={"bio": "a" * 400}, headers=auth_headers)
    assert response.status_code == 200


def test_apple_client_ids_required_in_production():
    with pytest.raises(ValidationError, match="APPLE_CLIENT_IDS"):
        production_settings(APPLE_CLIENT_IDS="")


def test_apple_client_ids_are_split():
    assert production_settings(APPLE_CLIENT_IDS="a.b, c.d").APPLE_CLIENT_IDS == ["a.b", "c.d"]


def test_partial_apple_revocation_keys_refused():
    with pytest.raises(ValidationError, match="APPLE_TEAM_ID"):
        production_settings(APPLE_TEAM_ID="TEAM123456")


@pytest.mark.parametrize(
    "field,value",
    [
        ("SECRET_KEY", "<generate: openssl rand -hex 32>" + "x" * 32),
        ("SESSION_SECRET_KEY", "please-GENERATE-a-real-session-key-for-production"),
        ("GOOGLE_OAUTH_CLIENT_SECRET", "<your google secret>"),
    ],
)
def test_placeholder_secrets_refused_in_production(field, value):
    with pytest.raises(ValidationError, match=field):
        production_settings(**{field: value})


def test_shared_signing_keys_refused_in_production():
    with pytest.raises(ValidationError, match="must be different"):
        production_settings(SESSION_SECRET_KEY=STRONG)


@pytest.mark.parametrize("origins", ["*", "https://upfler.com,*"])
def test_wildcard_cors_refused_in_production(origins):
    with pytest.raises(ValidationError, match="CORS_ORIGINS"):
        production_settings(CORS_ORIGINS=origins)


def test_placeholders_allowed_outside_production():
    from app.configs.config import Settings

    settings = Settings(
        _env_file=None,
        ENVIRONMENT="development",
        DATABASE_URL="postgresql://user:pass@localhost:5432/db",
        SECRET_KEY="<generate: openssl rand -hex 32>",
        SESSION_SECRET_KEY="<generate: openssl rand -hex 32>",
        GOOGLE_OAUTH_CLIENT_ID="id",
        GOOGLE_OAUTH_CLIENT_SECRET="secret",
        GOOGLE_REDIRECT_URL="http://localhost:8000/auth/google/callback",
        CORS_ORIGINS="*",
    )
    assert settings.CORS_ORIGINS == ["*"]
