"""FastAPI bağımlılıkları."""

from __future__ import annotations

from functools import lru_cache

from app.core.config import get_settings
from app.ocr import OcrBackendProtocol, PaddleOcrEngine


@lru_cache
def get_ocr_backend() -> OcrBackendProtocol:
    """OCR motorunu ilk ihtiyaçta tek örnek olarak oluşturur.

    Testlerde sahte bir OCR motoru enjekte etmek için
    ``app.dependency_overrides[get_ocr_backend]`` kullanılabilir.
    """
    settings = get_settings()
    return PaddleOcrEngine(
        lang="tr",
        enable_mkldnn=settings.ocr_enable_mkldnn,
        enable_hpi=settings.ocr_enable_hpi,
        cpu_threads=settings.ocr_cpu_threads,
        text_recognition_batch_size=settings.ocr_rec_batch_size,
        text_det_thresh=settings.ocr_det_thresh,
        text_det_box_thresh=settings.ocr_det_box_thresh,
    )
