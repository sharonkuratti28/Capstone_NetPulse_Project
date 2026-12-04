import json
import logging
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from uuid import UUID

import pytest
import structlog
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import Base, get_session
from app.db.models import AlertRow, DeviceRow, UserRow
from app.main import create_app
from app.models import AlertResponse, DeviceResponse
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.security import create_access_token
from app.services.device_service import DEFAULT_PAGE_SIZE


@pytest.fixture
def client_and_sessions(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, sessionmaker[Session]]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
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
    app_logger = logging.getLogger("app")
    original_level = app_logger.level
    try:
        with TestClient(app, raise_server_exceptions=False) as client:
            with sessions.begin() as session:
                session.add(UserRow(
                    username="test-admin",
                    hashed_password="unused-by-auth-tests",
                    role="admin",
                ))
            client.headers["Authorization"] = f"Bearer {create_access_token('test-admin')}"
            yield client, sessions
    finally:
        app.dependency_overrides.clear()
        app_logger.setLevel(original_level)
        engine.dispose()


@contextmanager
def capture_rendered_logs() -> Iterator[None]:
    root_logger = logging.getLogger()
    handler = logging.StreamHandler()
    root_logger.addHandler(handler)
    try:
        yield
    finally:
        root_logger.removeHandler(handler)
        handler.close()


def read_events(capfd: pytest.CaptureFixture[str]) -> list[dict]:
    return [json.loads(line) for line in capfd.readouterr().err.splitlines()]


def test_device_list_filters_and_pagination(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]],
    caplog: pytest.LogCaptureFixture,
) -> None:
    client, sessions = client_and_sessions
    with sessions.begin() as session:
        repository = SQLAlchemyDeviceRepository(session)
        for number in reversed(range(1, DEFAULT_PAGE_SIZE + 6)):
            repository.add_device(DeviceResponse(
                device_id=UUID(int=number),
                name=f"Device-{number}",
                device_type=("router", "switch", "server")[number % 3],
                ip_address=f"192.0.2.{number}",
                status="online" if number % 2 else "offline",
            ))

    response = client.get("/devices", headers={"X-Request-ID": "list-request"})
    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "list-request"
    completed = [
        json.loads(record.getMessage()) for record in caplog.records
        if record.name == "app.main" and '"event": "request_completed"' in record.getMessage()
    ]
    assert any(event["request_id"] == "list-request" and event["path"] == "/devices"
               for event in completed)
    devices = response.json()
    assert isinstance(devices, list)
    assert [device["device_id"] for device in devices] == [
        str(UUID(int=number)) for number in range(1, DEFAULT_PAGE_SIZE + 6)
    ]
    for expected_status in ("online", "offline"):
        filtered_by_status = client.get("/devices", params={"status": expected_status})
        assert filtered_by_status.json() == [
            device for device in devices if device["status"] == expected_status
        ]
    for expected_type in ("router", "switch", "server"):
        filtered_by_type = client.get("/devices", params={"device_type": expected_type})
        assert filtered_by_type.json() == [
            device for device in devices if device["device_type"] == expected_type
        ]
    assert client.get("/devices", params={"offset": 2}).json() == devices[2:2 + DEFAULT_PAGE_SIZE]
    assert client.get("/devices", params={"limit": 3, "offset": 2}).json() == devices[2:5]
    assert client.get("/devices", params={"limit": 3}).json() == devices[:3]
    filtered = client.get("/devices", params={
        "status": "online", "device_type": "router", "search": "dEVice-1",
    })
    assert filtered.status_code == 200
    assert filtered.json() == [
        device for device in devices
        if device["status"] == "online" and device["device_type"] == "router"
        and "device-1" in device["name"].lower()
    ]
    assert client.get("/devices", params={
        "status": "online", "device_type": "router", "search": "dEVice-1",
        "limit": 1, "offset": 1,
    }).json() == filtered.json()[1:2]
    assert client.get("/devices", params={"search": "192.0.2.25"}).json() == devices[24:25]
    assert client.get("/devices", params={"search": "not-found"}).json() == []


@pytest.mark.parametrize("params", [
    {"limit": 0}, {"limit": 101}, {"offset": -1},
    {"status": "unknown"}, {"device_type": "unknown"},
])
def test_device_list_rejects_invalid_pagination(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]], params: dict[str, int | str]
) -> None:
    client, _ = client_and_sessions
    response = client.get("/devices", params=params, headers={"X-Request-ID": "invalid-page"})
    assert response.status_code == 422
    assert response.headers["X-Request-ID"] == "invalid-page"


@pytest.mark.parametrize("body", [
    {"name": "   ", "device_type": "router", "ip_address": "192.0.2.1"},
    {"name": "router", "device_type": "gateway", "ip_address": "192.0.2.1"},
    {"name": "router", "device_type": "router", "ip_address": "not-an-ip"},
    {"name": "router", "device_type": "router", "ip_address": "2001:db8::1"},
])
def test_device_registration_rejects_invalid_fields(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]], body: dict[str, str]
) -> None:
    client, sessions = client_and_sessions

    response = client.post("/devices", json=body)

    assert response.status_code == 422
    with sessions() as session:
        assert session.scalars(select(DeviceRow)).all() == []


@pytest.mark.parametrize("client_id", [None, "request-123", "bad request id"])
def test_request_id_and_rendered_json(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]],
    capfd: pytest.CaptureFixture[str],
    client_id: str | None,
) -> None:
    client, _ = client_and_sessions
    headers = {} if client_id is None else {"X-Request-ID": client_id}
    with capture_rendered_logs():
        response = client.get("/health?token=DEMO-DO-NOT-USE", headers=headers)

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}
    request_id = response.headers["X-Request-ID"]
    if client_id == "request-123":
        assert request_id == client_id
    else:
        assert len(request_id) == 32
        assert UUID(hex=request_id).version == 4

    events = read_events(capfd)
    assert len(events) == 1
    event = events[0]
    assert event["event"] == "request_completed"
    assert event["level"] == "info"
    assert event["request_id"] == request_id
    assert datetime.fromisoformat(event["timestamp"]).utcoffset() is not None
    assert event["path"] == "/health"
    assert "DEMO-DO-NOT-USE" not in json.dumps(event)
    if client_id == "bad request id":
        assert client_id not in json.dumps(event)


def test_rendered_json_redacts_fake_token(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]],
    capfd: pytest.CaptureFixture[str],
) -> None:
    with capture_rendered_logs():
        structlog.get_logger("app.test").info(
            "redaction_test", token="DEMO-DO-NOT-USE", device_id="RTR-TEST"
        )
    events = read_events(capfd)
    assert len(events) == 1
    assert events[0]["token"] == "***"
    assert events[0]["device_id"] == "RTR-TEST"
    assert "DEMO-DO-NOT-USE" not in json.dumps(events[0])


def test_device_transition_persists_exactly_one_alert(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]],
    capfd: pytest.CaptureFixture[str],
) -> None:
    client, sessions = client_and_sessions
    with capture_rendered_logs():
        response = client.post(
            "/devices",
            json={"name": "router", "device_type": "router", "ip_address": "192.0.2.1"},
            headers={"X-Request-ID": "register-request"},
        )
        assert response.status_code == 201
        device = response.json()
        assert set(device) == {"device_id", "name", "device_type", "ip_address", "status"}
        assert device["status"] == "online"

        path = f"/devices/{device['device_id']}/status"
        for _ in range(2):
            updated = client.patch(
                path, json={"status": "offline"}, headers={"X-Request-ID": "status-request"}
            )
            assert updated.status_code == 200
            assert updated.json()["status"] == "offline"

    events = read_events(capfd)
    business_events = [event for event in events if event["event"] != "request_completed"]
    assert [event["event"] for event in business_events] == [
        "device_registration_requested", "device_registered",
        "device_status_changed", "offline_alert_created",
    ]
    assert [event["request_id"] for event in business_events] == [
        "register-request", "register-request", "status-request", "status-request",
    ]
    for event in business_events:
        assert event["device_id"] == device["device_id"]
        assert event["level"] == "info"
        assert datetime.fromisoformat(event["timestamp"]).utcoffset() is not None

    alerts = client.get("/alerts")
    assert alerts.status_code == 200
    assert len(alerts.json()) == 1
    assert alerts.json()[0]["device_id"] == device["device_id"]
    assert alerts.json()[0]["message"] == "Device went offline"
    with sessions() as session:
        persisted_device = session.get(DeviceRow, UUID(device["device_id"]))
        persisted_alerts = session.scalars(select(AlertRow)).all()
        assert persisted_device is not None
        assert persisted_device.status == "offline"
        assert len(persisted_alerts) == 1
        assert persisted_alerts[0].device_id == UUID(device["device_id"])


def test_domain_error_responses_with_real_session(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    client, _ = client_and_sessions
    device_id = UUID("00000000-0000-0000-0000-000000000001")
    missing = client.get(f"/devices/{device_id}")
    assert missing.status_code == 404
    assert missing.json() == {"detail": "Device not found"}

    monkeypatch.setattr(
        "app.routes.devices.DeviceResponse",
        lambda **fields: DeviceResponse(device_id=device_id, **fields),
    )
    body = {"name": "router", "device_type": "router", "ip_address": "192.0.2.1"}
    assert client.post("/devices", json=body).status_code == 201
    duplicate = client.post("/devices", json=body)
    assert duplicate.status_code == 409
    assert duplicate.json() == {"detail": "Device already exists"}


@pytest.mark.parametrize("client_id", [None, "failed-request", "invalid request id"])
def test_failed_alert_creation_rolls_back_request_session(
    client_and_sessions: tuple[TestClient, sessionmaker[Session]],
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    client_id: str | None,
) -> None:
    client, sessions = client_and_sessions
    created = client.post(
        "/devices",
        json={"name": "router", "device_type": "router", "ip_address": "192.0.2.1"},
    )
    device_id = UUID(created.json()["device_id"])

    save_alert = SQLAlchemyDeviceRepository.save_alert

    def fail_alert(repository: SQLAlchemyDeviceRepository, alert: AlertResponse) -> AlertResponse:
        save_alert(repository, alert)
        raise RuntimeError("simulated failure")

    monkeypatch.setattr(SQLAlchemyDeviceRepository, "save_alert", fail_alert)
    response = client.patch(
        f"/devices/{device_id}/status",
        json={"status": "offline"},
        headers={} if client_id is None else {"X-Request-ID": client_id},
    )
    assert response.status_code == 500
    assert response.text == "Internal Server Error"
    request_id = response.headers["X-Request-ID"]
    if client_id == "failed-request":
        assert request_id == client_id
    else:
        assert len(request_id) == 32
        assert UUID(hex=request_id).version == 4
    failure_events = [
        json.loads(record.getMessage())
        for record in caplog.records
        if record.name == "app.main" and record.levelno == logging.ERROR
    ]
    assert len(failure_events) == 1
    assert failure_events[0]["event"] == "request_failed"
    assert failure_events[0]["request_id"] == request_id
    with sessions() as session:
        device = session.get(DeviceRow, device_id)
        assert device is not None
        assert device.status == "online"
        assert session.scalars(select(AlertRow)).all() == []