from fastapi import APIRouter

from app.models import DeviceAnalytics
from app.repositories.dependencies import AnalyticsRepositoryDependency

router = APIRouter(prefix="/analytics", tags=["analytics"])


@router.get("/devices", response_model=DeviceAnalytics)
def get_device_analytics(
    repository: AnalyticsRepositoryDependency,
) -> DeviceAnalytics:
    return repository.get_device_analytics()