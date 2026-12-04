from collections.abc import Iterator
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import UUID

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.config import JWT_ALGORITHM, JWT_SECRET_KEY
from app.db.database import Base, get_session
from app.db.models import UserRow
from app.main import create_app
from app.schemas import LoginRequest, UserResponse
from app.security import create_access_token, hash_password, verify_password


TEST_PASSWORD = "test-password-only"


@pytest.fixture
def auth_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'auth-test.db'}",
        connect_args={"check_same_thread": False},
    )
    sessions = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = create_app()
    monkeypatch.setattr("app.main.engine", engine)

    def override_get_session() -> Iterator[Session]:
        session = sessions()
        try:
            yield session
            session.commit()
        except BaseException:
            session.rollback()
            raise
        finally:
            session.close()

    app.dependency_overrides[get_session] = override_get_session
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            password_hash = hash_password(TEST_PASSWORD)
            with sessions.begin() as session:
                session.add_all([
                    UserRow(username="test-admin", hashed_password=password_hash, role="admin"),
                    UserRow(username="test-viewer", hashed_password=password_hash, role="viewer"),
                ])
            yield client, sessions
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def bearer(client: TestClient, username: str) -> dict[str, str]:
    response = client.post("/auth/login", json={"username": username, "password": TEST_PASSWORD})
    assert response.status_code == 200
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


def test_health_docs_and_login_are_public(auth_context) -> None:
    client, _ = auth_context
    assert client.get("/health").status_code == 200
    assert client.get("/docs").status_code == 200
    assert client.post("/auth/login", json={
        "username": "test-viewer",
        "password": TEST_PASSWORD,
    }).status_code == 200


def test_login_returns_expiring_token_and_safe_profile(auth_context) -> None:
    client, _ = auth_context
    response = client.post("/auth/login", json={
        "username": "test-admin",
        "password": TEST_PASSWORD,
    })

    assert response.status_code == 200
    assert response.json()["token_type"] == "bearer"
    assert response.json()["expires_in"] == 1800
    claims = jwt.decode(
        response.json()["access_token"], JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM]
    )
    assert claims["sub"] == "test-admin"
    assert claims["exp"] - claims["iat"] == 1800

    profile = client.get(
        "/auth/me", headers={"Authorization": f"Bearer {response.json()['access_token']}"}
    )
    assert profile.status_code == 200
    assert set(profile.json()) == {"user_id", "username", "role", "is_active", "created_at"}
    assert profile.json()["role"] == "admin"
    assert "hashed_password" not in profile.json()
    assert TEST_PASSWORD not in profile.text


def test_invalid_login_uses_same_generic_401(auth_context) -> None:
    client, _ = auth_context
    invalid_user = client.post("/auth/login", json={
        "username": "does-not-exist",
        "password": TEST_PASSWORD,
    })
    invalid_password = client.post("/auth/login", json={
        "username": "test-admin",
        "password": "wrong-test-password",
    })

    assert invalid_user.status_code == invalid_password.status_code == 401
    assert invalid_user.json() == invalid_password.json() == {
        "detail": "Invalid username or password"
    }
    assert invalid_user.headers["WWW-Authenticate"] == "Bearer"
    assert invalid_password.headers["WWW-Authenticate"] == "Bearer"
    assert TEST_PASSWORD not in invalid_password.text


@pytest.mark.parametrize("payload", [
    {"username": "   ", "password": TEST_PASSWORD},
    {"username": "test-admin", "password": ""},
    {"username": "u" * 81, "password": TEST_PASSWORD},
])
def test_login_rejects_invalid_fields(auth_context, payload: dict[str, str]) -> None:
    client, _ = auth_context
    assert client.post("/auth/login", json=payload).status_code == 422


def test_login_schema_redacts_password_and_profile_schema_has_no_hash() -> None:
    login = LoginRequest(username="learner", password=TEST_PASSWORD)
    assert TEST_PASSWORD not in repr(login)
    assert TEST_PASSWORD not in login.model_dump_json()
    assert "hashed_password" not in UserResponse.model_fields


@pytest.mark.parametrize("path", [
    "/auth/me", "/devices", "/devices/summary", "/alerts", "/analytics/devices",
])
def test_protected_reads_require_bearer(path: str, auth_context) -> None:
    client, _ = auth_context
    response = client.get(path)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_invalid_expired_tampered_and_incomplete_tokens_are_rejected(auth_context) -> None:
    client, _ = auth_context
    valid_token = create_access_token("test-admin")
    parts = valid_token.split(".")
    tampered_token = ".".join([parts[0], parts[1], ("A" if parts[2][0] != "A" else "B") + parts[2][1:]])
    now = datetime.now(timezone.utc)
    expired_token = jwt.encode(
        {"sub": "test-admin", "iat": now - timedelta(minutes=2), "exp": now - timedelta(minutes=1)},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    incomplete_token = jwt.encode(
        {"iat": now, "exp": now + timedelta(minutes=1)},
        JWT_SECRET_KEY,
        algorithm=JWT_ALGORITHM,
    )
    wrong_algorithm_token = jwt.encode(
        {"sub": "test-admin", "iat": now, "exp": now + timedelta(minutes=1)},
        JWT_SECRET_KEY,
        algorithm="HS512",
    )

    for token in ("not-a-token", tampered_token, expired_token, incomplete_token, wrong_algorithm_token):
        response = client.get("/auth/me", headers={"Authorization": f"Bearer {token}"})
        assert response.status_code == 401
        assert response.headers["WWW-Authenticate"] == "Bearer"


@pytest.mark.parametrize("action", ["deactivate", "delete"])
def test_inactive_or_deleted_user_token_is_rejected(auth_context, action: str) -> None:
    client, sessions = auth_context
    headers = bearer(client, "test-viewer")
    with sessions.begin() as session:
        user = session.scalar(select(UserRow).where(UserRow.username == "test-viewer"))
        assert user is not None
        if action == "deactivate":
            user.is_active = False
        else:
            session.delete(user)

    response = client.get("/auth/me", headers=headers)
    assert response.status_code == 401
    assert response.headers["WWW-Authenticate"] == "Bearer"


def test_viewer_can_read_but_cannot_write(auth_context) -> None:
    client, _ = auth_context
    headers = bearer(client, "test-viewer")
    assert client.get("/devices", headers=headers).status_code == 200
    assert client.get("/alerts", headers=headers).status_code == 200
    assert client.get("/analytics/devices", headers=headers).status_code == 200
    create_response = client.post("/devices", headers=headers, json={
        "name": "blocked-device",
        "device_type": "router",
        "ip_address": "192.0.2.44",
    })
    assert create_response.status_code == 403
    assert client.patch(
        f"/devices/{UUID(int=1)}/status",
        headers=headers,
        json={"status": "offline"},
    ).status_code == 403


def test_admin_can_create_and_update_device(auth_context) -> None:
    client, _ = auth_context
    headers = bearer(client, "test-admin")
    created = client.post("/devices", headers=headers, json={
        "name": "admin-created-device",
        "device_type": "router",
        "ip_address": "192.0.2.45",
    })
    assert created.status_code == 201
    updated = client.patch(
        f"/devices/{created.json()['device_id']}/status",
        headers=headers,
        json={"status": "offline"},
    )
    assert updated.status_code == 200
    assert updated.json()["status"] == "offline"


def test_role_is_loaded_from_database_not_token(auth_context) -> None:
    client, sessions = auth_context
    headers = bearer(client, "test-admin")
    with sessions.begin() as session:
        user = session.scalar(select(UserRow).where(UserRow.username == "test-admin"))
        assert user is not None
        user.role = "viewer"

    response = client.post("/devices", headers=headers, json={
        "name": "role-reloaded-device",
        "device_type": "router",
        "ip_address": "192.0.2.46",
    })
    assert response.status_code == 403


def test_malformed_stored_password_hash_fails_closed() -> None:
    assert verify_password("any-test-password", "not-an-argon2-hash") is False


def test_cors_is_restricted_and_security_headers_are_present(auth_context) -> None:
    client, _ = auth_context
    allowed = client.options("/devices", headers={
        "Origin": "http://localhost:5173",
        "Access-Control-Request-Method": "GET",
        "Access-Control-Request-Headers": "authorization,x-request-id",
    })
    assert allowed.status_code == 200
    assert allowed.headers["Access-Control-Allow-Origin"] == "http://localhost:5173"

    denied = client.options("/devices", headers={
        "Origin": "https://untrusted.invalid",
        "Access-Control-Request-Method": "GET",
    })
    assert "Access-Control-Allow-Origin" not in denied.headers

    response = client.get("/health")
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"
    assert response.headers["Referrer-Policy"] == "strict-origin-when-cross-origin"