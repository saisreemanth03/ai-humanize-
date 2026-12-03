from fastapi.testclient import TestClient
from app.main import app


def test_signup_login_me_and_logout_persists_to_db(tmp_path, monkeypatch):
    db_file = tmp_path / "test_users.db"
    monkeypatch.setenv("AUTH_DB_PATH", str(db_file))
    client = TestClient(app)

    # 1. Sign up new user
    signup_res = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Sai Sri",
            "email": "saisri@example.com",
            "username": "saisri_dev",
            "password": "securepassword123",
            "remember_me": True,
        },
    )
    assert signup_res.status_code == 200
    data = signup_res.json()
    assert data["token"]
    assert data["user"]["email"] == "saisri@example.com"
    assert data["user"]["username"] == "saisri_dev"
    assert data["user"]["full_name"] == "Sai Sri"
    assert data["user"]["avatar_letter"] == "S"
    assert db_file.exists()

    # 2. Duplicate email is rejected with 409
    dup_res = client.post(
        "/api/auth/signup",
        json={
            "full_name": "Other User",
            "email": "saisri@example.com",
            "password": "securepassword123",
        },
    )
    assert dup_res.status_code == 409

    # 3. Verify token via /api/auth/me
    me_res = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert me_res.status_code == 200
    assert me_res.json()["avatar_letter"] == "S"

    # 4. Logout invalidates the session token
    logout_res = client.post(
        "/api/auth/logout",
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert logout_res.status_code == 200
    me_after = client.get(
        "/api/auth/me",
        headers={"Authorization": f"Bearer {data['token']}"},
    )
    assert me_after.status_code == 401

    # 5. Sign in with email and then with username
    login_email = client.post(
        "/api/auth/login",
        json={"identifier": "saisri@example.com", "password": "securepassword123", "remember_me": False},
    )
    assert login_email.status_code == 200
    assert login_email.json()["user"]["avatar_letter"] == "S"

    login_username = client.post(
        "/api/auth/login",
        json={"identifier": "saisri_dev", "password": "securepassword123", "remember_me": True},
    )
    assert login_username.status_code == 200
    assert login_username.json()["user"]["email"] == "saisri@example.com"


def test_invalid_login_rejected(tmp_path, monkeypatch):
    db_file = tmp_path / "test_invalid.db"
    monkeypatch.setenv("AUTH_DB_PATH", str(db_file))
    client = TestClient(app)

    client.post(
        "/api/auth/signup",
        json={
            "full_name": "Alex Morgan",
            "email": "alex@example.com",
            "password": "correctpassword",
        },
    )

    bad_res = client.post(
        "/api/auth/login",
        json={"identifier": "alex@example.com", "password": "wrongpassword"},
    )
    assert bad_res.status_code == 401


def test_oauth_providers_and_callback_flow(tmp_path, monkeypatch):
    db_file = tmp_path / "test_oauth.db"
    monkeypatch.setenv("AUTH_DB_PATH", str(db_file))
    client = TestClient(app)

    # Providers endpoint lists Google, Facebook, GitHub, Microsoft
    prov_res = client.get("/api/auth/oauth/providers")
    assert prov_res.status_code == 200
    ids = {p["id"]: p for p in prov_res.json()["providers"]}
    assert {"google", "facebook", "github", "microsoft"}.issubset(ids.keys())

    # Unconfigured provider returns 503 with setup instructions
    monkeypatch.delenv("GOOGLE_CLIENT_ID", raising=False)
    monkeypatch.delenv("GOOGLE_CLIENT_SECRET", raising=False)
    unconfigured = client.get("/api/auth/oauth/google/start")
    assert unconfigured.status_code == 503

    # Configured provider redirects to Google OAuth and callback persists user + avatar_letter
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "fake-client-id")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "fake-client-secret")
    start_res = client.get("/api/auth/oauth/google/start", follow_redirects=False)
    assert start_res.status_code == 302
    loc = start_res.headers["location"]
    assert "accounts.google.com/o/oauth2/v2/auth" in loc

    from urllib.parse import urlparse, parse_qs
    state = parse_qs(urlparse(loc).query)["state"][0]

    async def fake_exchange(provider, code, callback_url=None):
        assert provider == "google"
        assert code == "test-auth-code"
        return {
            "provider_user_id": "google-uid-123",
            "email": "priya@example.com",
            "full_name": "Priya Nair",
        }

    monkeypatch.setattr("app.main.exchange_code_and_fetch_profile", fake_exchange)
    cb_res = client.get(
        f"/api/auth/oauth/google/callback?code=test-auth-code&state={state}",
        follow_redirects=False,
    )
    assert cb_res.status_code == 302
    cb_loc = cb_res.headers["location"]
    assert "/oauth/callback#token=" in cb_loc

    token = parse_qs(urlparse(cb_loc).fragment)["token"][0]
    me_res = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_res.status_code == 200
    assert me_res.json()["email"] == "priya@example.com"
    assert me_res.json()["avatar_letter"] == "P"
    assert me_res.json()["has_password"] is False

    # OAuth-only account explains Google sign-in if password login attempted before setting password
    oauth_pw_attempt = client.post(
        "/api/auth/login",
        json={"identifier": "priya@example.com", "password": "somepassword"},
    )
    assert oauth_pw_attempt.status_code == 401
    assert "Google sign-in" in oauth_pw_attempt.json()["detail"]

    # Set password from active OAuth session (no current_password required)
    set_pw_res = client.post(
        "/api/auth/set-password",
        json={"new_password": "newsecretpassword"},
        headers={"Authorization": f"Bearer {token}"},
    )
    assert set_pw_res.status_code == 200
    assert set_pw_res.json()["has_password"] is True

    # Now password login succeeds
    pw_login = client.post(
        "/api/auth/login",
        json={"identifier": "priya@example.com", "password": "newsecretpassword"},
    )
    assert pw_login.status_code == 200

    # Delete / reset account removes user and invalidates session
    del_res = client.delete(
        "/api/auth/account",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert del_res.status_code == 200
    me_after_del = client.get("/api/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert me_after_del.status_code == 401


def test_postgres_url_normalization(monkeypatch):
    from app.services.auth_db import _get_postgres_url, is_postgres_enabled

    monkeypatch.delenv("AUTH_DB_PATH", raising=False)
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@host:5432/mydb")
    assert _get_postgres_url() == "postgresql://user:pass@host:5432/mydb"
    assert is_postgres_enabled() is True

    monkeypatch.delenv("DATABASE_URL", raising=False)
    assert _get_postgres_url() is None
    assert is_postgres_enabled() is False
