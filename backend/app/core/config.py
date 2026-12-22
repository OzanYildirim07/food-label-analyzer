"""Uygulama yapılandırması.

Uygulama adı ve marka bilgileri ileride kolayca değiştirilebilmesi için
bu modülde merkezileştirilmiştir ve ortam değişkenleriyle (.env) geçersiz kılınabilir.
"""

from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Merkezi backend ayarları."""

    app_name: str = "NeYiyorum"
    app_tagline: str = "Paketli Gıda İçerik ve Besin Değeri Analiz Asistanı"
    app_version: str = "0.1.0"
    app_environment: str = "development"
    api_v1_prefix: str = "/api/v1"
    host: str = "0.0.0.0"
    port: int = 8000
    max_upload_size_mb: int = 10
    ocr_enable_hpi: bool = False
    ocr_enable_mkldnn: bool = False
    ocr_cpu_threads: int | None = None
    ocr_rec_batch_size: int | None = None
    ocr_det_thresh: float = 0.30
    ocr_det_box_thresh: float = 0.50
    llm_cleanup_enabled: bool = False
    llm_api_key: str | None = None
    llm_model: str = "gemini-flash-lite-latest"
    llm_thinking_level: str | None = "minimal"
    llm_timeout_seconds: float = 8.0
    llm_retry_backoff_seconds: float = 0.6
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )


@lru_cache
def get_settings() -> Settings:
    """Ayar nesnesini önbellekli olarak döndürür."""
    return Settings()
