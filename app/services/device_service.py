from uuid import UUID

import structlog

from app import events
from app.models import DeviceResponse, DeviceStatus, DeviceSummary, DeviceType
from app.repositories.contracts import DeviceRepository


logger = structlog.get_logger(__name__)
DEFAULT_PAGE_SIZE = 20


class DeviceAlreadyExistsError(Exception):
    pass


class DeviceNotFoundError(Exception):
    pass


class DeviceService:
    def __init__(self, repository: DeviceRepository) -> None:
        self._repository = repository

    def register(self, device: DeviceResponse) -> DeviceResponse:
        if self._repository.get_device(device.device_id) is not None:
            raise DeviceAlreadyExistsError(device.device_id)
        registered = self._repository.add_device(device)
        logger.info("device_registered", device_id=str(registered.device_id))
        return registered

    def list(
        self,
        status: DeviceStatus | None = None,
        device_type: DeviceType | None = None,
        search: str | None = None,
        limit: int | None = None,
        offset: int | None = None,
    ) -> list[DeviceResponse]:
        devices = self._repository.list_devices()
        if status is not None:
            devices = [device for device in devices if device.status == status]
        if device_type is not None:
            devices = [device for device in devices if device.device_type == device_type]
        if search is not None:
            term = search.casefold()
            devices = [
                device for device in devices
                if term in device.name.casefold() or term in str(device.ip_address)
            ]
        devices.sort(key=lambda device: device.device_id)
        if limit is None and offset is None:
            return devices
        start = offset or 0
        return devices[start:start + (limit if limit is not None else DEFAULT_PAGE_SIZE)]

    def get_device_summary(self) -> DeviceSummary:
        devices = self._repository.list_devices()
        status_counts = {
            status: sum(device.status == status for device in devices)
            for status in (DeviceStatus.ONLINE, DeviceStatus.OFFLINE)
        }
        device_types = sorted({device.device_type.value for device in devices})
        return DeviceSummary(
            total_devices=len(devices),
            online_count=status_counts[DeviceStatus.ONLINE],
            offline_count=status_counts[DeviceStatus.OFFLINE],
            device_types=device_types,
        )

    def get_device(self, device_id: UUID) -> DeviceResponse:
        device = self._repository.get_device(device_id)
        if device is None:
            raise DeviceNotFoundError(device_id)
        return device

    def get(self, device_id: UUID) -> DeviceResponse:
        return self.get_device(device_id)

    def update_status(
        self, device_id: UUID, status: DeviceStatus
    ) -> DeviceResponse:
        current = self.get(device_id)
        updated = self._repository.update_status(device_id, status)
        if updated is None:
            raise DeviceNotFoundError(device_id)
        if current.status != updated.status:
            logger.info("device_status_changed", device_id=str(device_id))
        if current.status == DeviceStatus.ONLINE and updated.status == DeviceStatus.OFFLINE:
            events.create_offline_alert(self._repository, device_id)
            logger.info("offline_alert_created", device_id=str(device_id))
        return updated