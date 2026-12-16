"""Aşama 1 temel sağlık ve yapılandırma testleri."""

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.main import app


def test_health_endpoint_returns_ok() -> None:
    """Sağlık kontrol endpoint'i HTTP 200 ve merkezi uygulama adını döndürmelidir."""
    client = TestClient(app)
    settings = get_settings()

    response = client.get(f"{settings.api_v1_prefix}/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["app_name"] == settings.app_name
    assert payload["version"] == settings.app_version


def test_info_endpoint_returns_planned_endpoints() -> None:
    """Bilgi endpoint'i planlanan v1 uç noktalarını döndürmelidir."""
    client = TestClient(app)
    settings = get_settings()

    response = client.get(f"{settings.api_v1_prefix}/info")

    assert response.status_code == 200
    payload = response.json()
    assert payload["app_name"] == settings.app_name
    assert len(payload["planned_endpoints"]) > 0
