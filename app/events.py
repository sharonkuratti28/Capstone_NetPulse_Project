from uuid import UUID

from app.models import AlertResponse
from app.repositories.contracts import DeviceRepository


def create_offline_alert(
    repository: DeviceRepository, device_id: UUID
) -> None:
    repository.save_alert(
        AlertResponse(device_id=device_id, message="Device went offline")
    )