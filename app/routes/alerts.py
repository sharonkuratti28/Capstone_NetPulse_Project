from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.models import AlertResponse
from app.repositories.dependencies import DeviceRepositoryDependency

router = APIRouter(prefix="/alerts", tags=["alerts"])


@router.get("", response_model=list[AlertResponse], dependencies=[Depends(get_current_user)])
def list_alerts(repository: DeviceRepositoryDependency) -> list[AlertResponse]:
    return repository.list_alerts()