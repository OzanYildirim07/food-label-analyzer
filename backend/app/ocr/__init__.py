"""PaddleOCR tabanlı metin çıkarım ve hata yönetimi paketi."""

from app.ocr.engine import (
    OcrBackendProtocol,
    PaddleOcrEngine,
    ensure_ascii_paddlex_cache,
)
from app.ocr.models import (
    OcrEngineError,
    OcrExtractionResult,
    OcrLine,
    OcrReadStatus,
    OcrUnreadableError,
)
from app.ocr.layout import layout_lines_to_text
from app.ocr.service import (
    OcrEvaluationThresholds,
    extract_label_text_from_bytes,
    extract_label_text_from_image,
)

__all__ = [
    "OcrBackendProtocol",
    "OcrEngineError",
    "OcrEvaluationThresholds",
    "OcrExtractionResult",
    "OcrLine",
    "OcrReadStatus",
    "OcrUnreadableError",
    "PaddleOcrEngine",
    "ensure_ascii_paddlex_cache",
    "extract_label_text_from_bytes",
    "extract_label_text_from_image",
    "layout_lines_to_text",
]
