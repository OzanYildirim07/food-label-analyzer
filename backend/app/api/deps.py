"""FastAPI bağımlılıkları."""

from __future__ import annotations

from functools import lru_cache

from app.ocr import OcrBackendProtocol, PaddleOcrEngine


@lru_cache
def get_ocr_backend() -> OcrBackendProtocol:
    """OCR motorunu ilk ihtiyaçta tek örnek olarak oluşturur.

    Testlerde sahte bir OCR motoru enjekte etmek için
    ``app.dependency_overrides[get_ocr_backend]`` kullanılabilir.
    """
    return PaddleOcrEngine(lang="tr")
