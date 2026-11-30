from fastapi import APIRouter

from app.models import AlertResponse
from app.repositories.dependencies import DeviceRepositoryDependency

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertResponse])
def list_alerts(repository: DeviceRepositoryDependency) -> list[AlertResponse]:
    return repository.list_alerts()