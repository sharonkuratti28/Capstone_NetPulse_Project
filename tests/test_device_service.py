from uuid import UUID

import pytest

from app import events
from app.models import DeviceResponse, DeviceStatus, DeviceType
from app.repositories.device_repository import InMemoryDeviceRepository
from app.services.device_service import (
    DeviceAlreadyExistsError,
    DeviceNotFoundError,
    DeviceService,
)


@pytest.fixture
def repository() -> InMemoryDeviceRepository:
    return InMemoryDeviceRepository()


@pytest.fixture
def service(repository: InMemoryDeviceRepository) -> DeviceService:
    return DeviceService(repository)


@pytest.fixture
def offline_alert_calls(monkeypatch: pytest.MonkeyPatch) -> list[tuple[object, UUID]]:
    calls: list[tuple[object, UUID]] = []
    monkeypatch.setattr(
        events,
        "create_offline_alert",
        lambda repository, device_id: calls.append((repository, device_id)),
    )
    return calls


def make_device(status: DeviceStatus = DeviceStatus.ONLINE) -> DeviceResponse:
    return DeviceResponse(
        name="core-router",
        device_type=DeviceType.ROUTER,
        ip_address="192.0.2.1",
        status=status,
    )


def test_register_list_and_get(service: DeviceService) -> None:
    device = service.register(make_device())

    assert service.get(device.device_id) == device
    assert service.list() == [device]


def test_get_device_summary_with_no_devices(service: DeviceService) -> None:
    summary = service.get_device_summary()

    assert summary.total_devices == 0
    assert summary.online_count == 0
    assert summary.offline_count == 0
    assert summary.device_types == []


def test_get_device_summary_counts_and_sorts_devices(
    service: DeviceService,
) -> None:
    service.register(make_device(DeviceStatus.OFFLINE))
    service.register(
        DeviceResponse(
            name="edge-switch",
            device_type=DeviceType.SWITCH,
            ip_address="192.0.2.2",
            status=DeviceStatus.ONLINE,
        )
    )
    service.register(
        DeviceResponse(
            name="backup-router",
            device_type=DeviceType.ROUTER,
            ip_address="192.0.2.3",
            status=DeviceStatus.ONLINE,
        )
    )

    summary = service.get_device_summary()

    assert summary.total_devices == 3
    assert summary.online_count == 2
    assert summary.offline_count == 1
    assert summary.device_types == ["router", "switch"]


def test_register_rejects_duplicate_device_ids(service: DeviceService) -> None:
    device = make_device()
    service.register(device)

    with pytest.raises(DeviceAlreadyExistsError):
        service.register(device)


def test_missing_device_raises_not_found(service: DeviceService) -> None:
    with pytest.raises(DeviceNotFoundError):
        service.get_device(UUID("00000000-0000-0000-0000-000000000001"))


def test_initial_offline_registration_does_not_create_alert(
    service: DeviceService,
    offline_alert_calls: list[tuple[object, UUID]],
) -> None:
    service.register(make_device(DeviceStatus.OFFLINE))

    assert offline_alert_calls == []


def test_online_to_offline_creates_one_alert(
    service: DeviceService,
    repository: InMemoryDeviceRepository,
    offline_alert_calls: list[tuple[object, UUID]],
) -> None:
    device = service.register(make_device())

    updated = service.update_status(device.device_id, DeviceStatus.OFFLINE)

    assert updated.status == DeviceStatus.OFFLINE
    assert offline_alert_calls == [(repository, device.device_id)]


def test_repeated_offline_update_does_not_create_another_alert(
    service: DeviceService,
    repository: InMemoryDeviceRepository,
    offline_alert_calls: list[tuple[object, UUID]],
) -> None:
    device = service.register(make_device())
    service.update_status(device.device_id, DeviceStatus.OFFLINE)

    service.update_status(device.device_id, DeviceStatus.OFFLINE)

    assert offline_alert_calls == [(repository, device.device_id)]


def test_repeated_offline_update_stores_only_one_alert(
    service: DeviceService,
    repository: InMemoryDeviceRepository,
) -> None:
    device = service.register(make_device())

    service.update_status(device.device_id, DeviceStatus.OFFLINE)
    service.update_status(device.device_id, DeviceStatus.OFFLINE)

    alerts = repository.list_alerts()
    assert len(alerts) == 1
    assert alerts[0].device_id == device.device_id