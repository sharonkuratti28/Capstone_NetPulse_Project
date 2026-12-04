from fastapi import APIRouter, Depends

from app.auth import get_current_user
from app.models import DeviceAnalytics
from app.repositories.dependencies import AnalyticsRepositoryDependency

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/devices", response_model=DeviceAnalytics, dependencies=[Depends(get_current_user)])
def get_device_analytics(
    repository: AnalyticsRepositoryDependency,
) -> DeviceAnalytics:
    return repository.get_device_analytics()