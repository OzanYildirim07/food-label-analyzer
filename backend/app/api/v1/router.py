"""API v1 temel yönlendiricisi."""

from fastapi import APIRouter, Depends

from app.core.config import Settings, get_settings
from app.schemas.common import ApiInfoResponse, HealthResponse

router = APIRouter()


@router.get("/health", response_model=HealthResponse, tags=["Sistem"])
def health_check(settings: Settings = Depends(get_settings)) -> HealthResponse:
    """Servisin ayakta olduğunu doğrular."""
    return HealthResponse(
        status="ok",
        app_name=settings.app_name,
        version=settings.app_version,
        environment=settings.app_environment,
    )


@router.get("/info", response_model=ApiInfoResponse, tags=["Sistem"])
def api_info(settings: Settings = Depends(get_settings)) -> ApiInfoResponse:
    """Servis meta bilgilerini ve planlanan endpoint yollarını döndürür."""
    return ApiInfoResponse(
        app_name=settings.app_name,
        tagline=settings.app_tagline,
        version=settings.app_version,
        api_prefix=settings.api_v1_prefix,
        implemented_stage="Aşama 1 - Proje mimarisi ve başlangıç yapısı",
        planned_endpoints=[
            f"{settings.api_v1_prefix}/ocr/extract",
            f"{settings.api_v1_prefix}/analyze",
            f"{settings.api_v1_prefix}/analyze/from-images",
            f"{settings.api_v1_prefix}/categories",
        ],
    )
