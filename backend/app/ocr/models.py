"""OCR sonuçları ve okunamayan metin hata yönetimi için veri modelleri."""

from dataclasses import dataclass, field
from typing import Literal

OcrReadStatus = Literal["ok", "needs_review", "unreadable"]


class OcrEngineError(RuntimeError):
    """OCR motoru başlatma veya çalıştırma sırasında oluşan teknik hata."""


class OcrUnreadableError(ValueError):
    """Görselden kullanılabilir düzeyde metin okunamadığında fırlatılır."""


@dataclass(slots=True)
class OcrLine:
    """Etiket üzerinden okunan tek bir metin satırı."""

    text: str
    confidence: float
    box: list[int] | None = None
    poly: list[list[int]] | None = None
    is_uncertain: bool = False


@dataclass(slots=True)
class OcrExtractionResult:
    """Ön işleme ve OCR sonrası üretilen tam metin çıkarım raporu."""

    status: OcrReadStatus
    raw_text: str
    lines: list[OcrLine]
    uncertain_lines: list[OcrLine]
    mean_confidence: float
    requires_retake: bool
    requires_user_review: bool
    selected_variant: str
    applied_preprocessing_steps: list[str] = field(default_factory=list)
    quality_warnings: list[str] = field(default_factory=list)
    ocr_warnings: list[str] = field(default_factory=list)
    discarded_low_confidence_count: int = 0
    annotated_image_base64: str | None = None
