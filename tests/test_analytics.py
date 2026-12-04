from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session, sessionmaker

from app.db.database import Base, get_session
from app.db.models import AlertRow, DeviceRow, UserRow
from app.main import create_app, initialize_database
from app.models import AlertResponse, DeviceResponse
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.security import create_access_token


@pytest.fixture
def analytics_context(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> Iterator[tuple[TestClient, sessionmaker[Session], object]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'analytics-test.db'}",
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
        with TestClient(app) as client:
            with sessions.begin() as session:
                session.add(UserRow(
                    username="analytics-viewer",
                    hashed_password="unused-by-auth-tests",
                    role="viewer",
                ))
            client.headers["Authorization"] = f"Bearer {create_access_token('analytics-viewer')}"
            yield client, sessions, engine
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def seed_analytics_data(sessions: sessionmaker[Session]) -> list[UUID]:
    device_ids = [UUID(int=value) for value in range(1, 5)]
    devices = [
        DeviceResponse(
            device_id=device_ids[0],
            name="core-router",
            device_type="router",
            ip_address="192.0.2.1",
            status="online",
        ),
        DeviceResponse(
            device_id=device_ids[1],
            name="edge-switch",
            device_type="switch",
            ip_address="192.0.2.2",
            status="offline",
        ),
        DeviceResponse(
            device_id=device_ids[2],
            name="app-server",
            device_type="server",
            ip_address="192.0.2.3",
            status="online",
        ),
        DeviceResponse(
            device_id=device_ids[3],
            name="backup-server",
            device_type="server",
            ip_address="192.0.2.4",
            status="online",
        ),
    ]
    timestamps = [
        datetime(2026, 1, 1, hour, tzinfo=timezone.utc)
        for hour in range(1, 5)
    ]
    with sessions.begin() as session:
        repository = SQLAlchemyDeviceRepository(session)
        for device in devices:
            repository.add_device(device)
        for device_id, message, timestamp in [
            (device_ids[0], "First router alert", timestamps[0]),
            (device_ids[0], "Latest router alert", timestamps[1]),
            (device_ids[1], "Switch alert", timestamps[2]),
            (device_ids[2], "Server alert", timestamps[3]),
        ]:
            repository.save_alert(
                AlertResponse(device_id=device_id, message=message, timestamp=timestamp)
            )
    return device_ids


def test_analytics_endpoint_returns_grouped_counts_joins_and_latest_alerts(
    analytics_context: tuple[TestClient, sessionmaker[Session], object],
) -> None:
    client, sessions, _ = analytics_context
    device_ids = seed_analytics_data(sessions)

    response = client.get(
        "/analytics/devices", headers={"X-Request-ID": "analytics-check"}
    )

    assert response.status_code == 200
    assert response.headers["X-Request-ID"] == "analytics-check"
    data = response.json()
    assert data["total_devices"] == 4
    assert data["online_devices"] == 3
    assert data["offline_devices"] == 1
    assert data["counts_by_device_type"] == [
        {"value": "router", "count": 1},
        {"value": "server", "count": 2},
        {"value": "switch", "count": 1},
    ]
    assert data["counts_by_status"] == [
        {"value": "offline", "count": 1},
        {"value": "online", "count": 3},
    ]
    assert data["total_alerts"] == 4
    assert data["alert_counts_per_device"] == [
        {"device_id": str(device_ids[0]), "device_name": "core-router", "alert_count": 2},
        {"device_id": str(device_ids[1]), "device_name": "edge-switch", "alert_count": 1},
        {"device_id": str(device_ids[2]), "device_name": "app-server", "alert_count": 1},
        {"device_id": str(device_ids[3]), "device_name": "backup-server", "alert_count": 0},
    ]
    assert data["repeated_alert_devices"] == [
        {"device_id": str(device_ids[0]), "device_name": "core-router", "alert_count": 2},
    ]
    assert [alert["message"] for alert in data["latest_alerts"]] == [
        "Server alert", "Switch alert", "Latest router alert",
    ]
    assert [alert["device_id"] for alert in data["latest_alerts"]] == [
        str(device_ids[2]), str(device_ids[1]), str(device_ids[0]),
    ]
    with sessions() as session:
        devices_after = session.scalars(
            select(DeviceRow).order_by(DeviceRow.device_id)
        ).all()
        alerts_after = session.scalars(
            select(AlertRow).order_by(AlertRow.alert_id)
        ).all()
        assert [(device.device_id, device.name, device.status) for device in devices_after] == [
            (device_ids[0], "core-router", "online"),
            (device_ids[1], "edge-switch", "offline"),
            (device_ids[2], "app-server", "online"),
            (device_ids[3], "backup-server", "online"),
        ]
        assert [(alert.alert_id, alert.device_id, alert.message) for alert in alerts_after] == [
            (1, device_ids[0], "First router alert"),
            (2, device_ids[0], "Latest router alert"),
            (3, device_ids[1], "Switch alert"),
            (4, device_ids[2], "Server alert"),
        ]


def test_analytics_endpoint_handles_empty_database(
    analytics_context: tuple[TestClient, sessionmaker[Session], object],
) -> None:
    client, _, _ = analytics_context

    response = client.get("/analytics/devices")

    assert response.status_code == 200
    assert response.json() == {
        "total_devices": 0,
        "online_devices": 0,
        "offline_devices": 0,
        "counts_by_device_type": [],
        "counts_by_status": [],
        "total_alerts": 0,
        "alert_counts_per_device": [],
        "repeated_alert_devices": [],
        "latest_alerts": [],
    }


def test_startup_adds_alert_index_to_an_existing_schema(
    tmp_path: Path,
) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'existing-schema.db'}")
    try:
        Base.metadata.create_all(bind=engine)
        with engine.begin() as connection:
            connection.execute(text("DROP INDEX ix_alerts_device_timestamp_id"))

        initialize_database(engine)

        indexes = inspect(engine).get_indexes("alerts")
        assert any(index["name"] == "ix_alerts_device_timestamp_id" for index in indexes)
        with engine.connect() as connection:
            plan = connection.execute(
                text(
                    "EXPLAIN QUERY PLAN SELECT alert_id FROM alerts "
                    "WHERE device_id = :device_id "
                    "ORDER BY timestamp DESC, alert_id DESC LIMIT 1"
                ),
                {"device_id": str(UUID(int=1))},
            ).all()
        assert any("ix_alerts_device_timestamp_id" in row[3] for row in plan)
    finally:
        engine.dispose()