from collections.abc import Iterator
from datetime import datetime, timezone
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import create_engine, inspect, select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from app.db.database import Base
from app.db.models import AlertRow, DeviceRow
from examples.seed_demo_alerts import (
    DEMO_MESSAGES,
    cleanup_demo_alerts,
    seed_demo_alerts,
)


@pytest.fixture
def seed_engine(tmp_path: Path) -> Iterator[Engine]:
    engine = create_engine(f"sqlite:///{tmp_path / 'demo-seed.db'}")
    Base.metadata.create_all(bind=engine)
    router_id = UUID(int=1)
    switch_id = UUID(int=2)
    with Session(engine) as session, session.begin():
        session.add_all([
            DeviceRow(
                device_id=router_id,
                name="existing-router",
                device_type="router",
                ip_address="192.0.2.1",
                status="online",
            ),
            DeviceRow(
                device_id=switch_id,
                name="existing-switch",
                device_type="switch",
                ip_address="192.0.2.2",
                status="offline",
            ),
            AlertRow(
                device_id=router_id,
                message="Existing non-demo alert",
                timestamp=datetime(2026, 1, 1, tzinfo=timezone.utc),
            ),
        ])
    try:
        yield engine
    finally:
        engine.dispose()


def test_seed_is_idempotent_and_uses_existing_devices(seed_engine: Engine) -> None:
    with Session(seed_engine) as session:
        original_devices = session.scalars(
            select(DeviceRow).order_by(DeviceRow.device_id)
        ).all()
        original_device_rows = [
            (row.device_id, row.name, row.device_type, row.ip_address, row.status)
            for row in original_devices
        ]

    first_ids = seed_demo_alerts(seed_engine)
    second_ids = seed_demo_alerts(seed_engine)

    assert len(first_ids) == 3
    assert second_ids == first_ids
    with Session(seed_engine) as session:
        devices_after = session.scalars(
            select(DeviceRow).order_by(DeviceRow.device_id)
        ).all()
        demo_alerts = session.scalars(
            select(AlertRow)
            .where(AlertRow.message.in_(DEMO_MESSAGES))
            .order_by(AlertRow.message)
        ).all()
        all_alerts = session.scalars(select(AlertRow)).all()
        assert [
            (row.device_id, row.name, row.device_type, row.ip_address, row.status)
            for row in devices_after
        ] == original_device_rows
        assert len(all_alerts) == 4
        assert all(alert.device_id in {row.device_id for row in devices_after} for alert in demo_alerts)
        counts_by_device: dict[UUID, int] = {}
        for alert in all_alerts:
            counts_by_device[alert.device_id] = counts_by_device.get(alert.device_id, 0) + 1
        assert max(counts_by_device.values()) == 3
        assert {alert.alert_id for alert in demo_alerts} == set(first_ids)


def test_cleanup_removes_only_marked_demo_alerts(seed_engine: Engine) -> None:
    seed_demo_alerts(seed_engine)

    removed_count = cleanup_demo_alerts(seed_engine)
    second_cleanup_count = cleanup_demo_alerts(seed_engine)

    assert removed_count == 3
    assert second_cleanup_count == 0
    with Session(seed_engine) as session:
        alerts = session.scalars(select(AlertRow)).all()
        devices = session.scalars(select(DeviceRow)).all()
        assert [(alert.message, alert.device_id) for alert in alerts] == [
            ("Existing non-demo alert", UUID(int=1)),
        ]
        assert len(devices) == 2


def test_seed_refuses_database_without_alert_table(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'missing-alerts.db'}")
    try:
        Base.metadata.create_all(
            bind=engine,
            tables=[DeviceRow.__table__],
        )

        with pytest.raises(RuntimeError, match="alerts table does not exist"):
            seed_demo_alerts(engine)

        assert not inspect(engine).has_table("alerts")
    finally:
        engine.dispose()