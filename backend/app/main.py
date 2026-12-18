"""FastAPI uygulama giriş noktası."""

from fastapi import FastAPI

from app.api.errors import register_exception_handlers
from app.api.v1.router import router as v1_router
from app.core.config import get_settings


def create_app() -> FastAPI:
    """FastAPI uygulama örneğini oluşturur ve yapılandırır."""
    settings = get_settings()

    application = FastAPI(
        title=settings.app_name,
        description=settings.app_tagline,
        version=settings.app_version,
    )
    register_exception_handlers(application)

    @application.get("/", include_in_schema=False)
    def root_status() -> dict[str, str]:
        """Bulut platformlarının kök sağlık kontrolleri için hafif durum yanıtı."""
        return {
            "status": "ok",
            "app_name": settings.app_name,
            "version": settings.app_version,
            "health": f"{settings.api_v1_prefix}/health",
        }

    application.include_router(v1_router, prefix=settings.api_v1_prefix)
    return application


app = create_app()
