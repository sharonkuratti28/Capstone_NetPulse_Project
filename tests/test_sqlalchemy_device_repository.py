from collections.abc import Iterator
from pathlib import Path
from uuid import UUID

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

from app.db import database
from app.db.database import Base
from app.db.models import AlertRow, DeviceRow
from app.models import AlertResponse, DeviceResponse, DeviceStatus, DeviceType
from app.repositories.dependencies import get_device_repository
from app.repositories.sqlalchemy_device_repository import SQLAlchemyDeviceRepository
from app.routes.devices import get_device_service
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def session_factory(tmp_path: Path) -> Iterator[sessionmaker[Session]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'netpulse-test.db'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    try:
        yield factory
    finally:
        engine.dispose()


@pytest.fixture
def repository_and_session(
    session_factory: sessionmaker[Session],
) -> Iterator[tuple[SQLAlchemyDeviceRepository, Session]]:
    with session_factory() as session:
        yield SQLAlchemyDeviceRepository(session), session
        session.rollback()


def test_sqlalchemy_repository_implements_device_and_alert_contract(
    repository_and_session: tuple[SQLAlchemyDeviceRepository, Session],
) -> None:
    repository, session = repository_and_session
    device = DeviceResponse(
        name="core-router",
        device_type=DeviceType.ROUTER,
        ip_address="192.0.2.1",
        status=DeviceStatus.ONLINE,
    )

    assert repository.add_device(device) == device
    assert session.in_transaction()
    assert repository.get_device(device.device_id) == device
    assert repository.list_devices() == [device]

    updated = repository.update_status(device.device_id, DeviceStatus.OFFLINE)
    assert updated is not None
    assert updated.status == DeviceStatus.OFFLINE
    assert repository.update_status(
        UUID("00000000-0000-0000-0000-000000000001"), DeviceStatus.OFFLINE
    ) is None

    alert = AlertResponse(device_id=device.device_id, message="Device went offline")
    assert repository.save_alert(alert) == alert
    assert repository.list_alerts() == [alert]
    assert session.in_transaction()


def test_service_repository_is_built_from_the_request_session(
    session_factory: sessionmaker[Session],
) -> None:
    with session_factory() as session:
        repository = get_device_repository(session)
        service = get_device_service(repository)

        assert isinstance(repository, SQLAlchemyDeviceRepository)
        assert repository._session is session
        assert service._repository is repository


def test_sqlalchemy_service_crud_errors_summary_alert_and_persistence(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(database, "SessionLocal", session_factory)
    unit_of_work = database.get_session()
    try:
        request_session = next(unit_of_work)
        repository = get_device_repository(request_session)
        service = get_device_service(repository)
        empty_summary = service.get_device_summary()

        assert empty_summary.total_devices == 0
        assert empty_summary.online_count == 0
        assert empty_summary.offline_count == 0
        assert empty_summary.device_types == []

        router = DeviceResponse(
            name="core-router",
            device_type=DeviceType.ROUTER,
            ip_address="192.0.2.1",
            status=DeviceStatus.ONLINE,
        )
        switch = DeviceResponse(
            name="edge-switch",
            device_type=DeviceType.SWITCH,
            ip_address="192.0.2.2",
            status=DeviceStatus.ONLINE,
        )
        assert service.register(router) == router
        assert service.register(switch) == switch
        assert service.get_device(router.device_id) == router
        assert {device.device_id for device in service.list()} == {
            router.device_id,
            switch.device_id,
        }

        with pytest.raises(DeviceAlreadyExistsError):
            service.register(switch)
        with pytest.raises(DeviceNotFoundError):
            service.get_device(UUID("00000000-0000-0000-0000-000000000001"))

        offline_switch = service.update_status(
            switch.device_id, DeviceStatus.OFFLINE
        )
        assert offline_switch.status == DeviceStatus.OFFLINE
        service.update_status(switch.device_id, DeviceStatus.OFFLINE)

        summary = service.get_device_summary()
        assert summary.total_devices == 2
        assert summary.online_count == 1
        assert summary.offline_count == 1
        assert summary.device_types == ["router", "switch"]

        alerts = repository.list_alerts()
        assert len(alerts) == 1
        assert alerts[0].device_id == switch.device_id
        assert alerts[0].message == "Device went offline"
        assert request_session.in_transaction()

        with pytest.raises(StopIteration):
            next(unit_of_work)
    finally:
        unit_of_work.close()

    with session_factory() as verification_session:
        verification_repository = SQLAlchemyDeviceRepository(verification_session)
        assert len(verification_repository.list_devices()) == 2
        persisted_switch = verification_repository.get_device(switch.device_id)
        assert persisted_switch is not None
        assert persisted_switch.status == DeviceStatus.OFFLINE
        persisted_alerts = verification_repository.list_alerts()
        assert len(persisted_alerts) == 1
        assert persisted_alerts[0].device_id == switch.device_id


def test_offline_status_and_alert_roll_back_together(
    session_factory: sessionmaker[Session],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    device = DeviceResponse(
        name="rollback-router",
        device_type=DeviceType.ROUTER,
        ip_address="192.0.2.30",
        status=DeviceStatus.ONLINE,
    )

    with session_factory() as setup_session:
        SQLAlchemyDeviceRepository(setup_session).add_device(device)
        setup_session.commit()

    monkeypatch.setattr(database, "SessionLocal", session_factory)
    unit_of_work = database.get_session()
    try:
        request_session = next(unit_of_work)
        repository = SQLAlchemyDeviceRepository(request_session)
        service = DeviceService(repository)

        updated = service.update_status(device.device_id, DeviceStatus.OFFLINE)

        assert updated.status == DeviceStatus.OFFLINE
        assert request_session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device.device_id)
        ).status == DeviceStatus.OFFLINE.value
        assert len(request_session.scalars(select(AlertRow)).all()) == 1

        with pytest.raises(RuntimeError, match="fail before commit"):
            unit_of_work.throw(RuntimeError("fail before commit"))
    finally:
        unit_of_work.close()

    with session_factory() as verification_session:
        persisted_device = verification_session.scalar(
            select(DeviceRow).where(DeviceRow.device_id == device.device_id)
        )
        persisted_alerts = verification_session.scalars(select(AlertRow)).all()

        assert persisted_device is not None
        assert persisted_device.status == DeviceStatus.ONLINE.value
        assert persisted_alerts == []