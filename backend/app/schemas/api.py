"""FastAPI endpoint istek, yanıt ve standart hata modelleri."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.ocr.models import OcrReadStatus
from app.schemas.analysis import (
    CategoryInfo,
    ProductAnalysisResult,
    UserProfileInput,
)
from app.schemas.label import ParsedLabelData


class ApiErrorResponse(BaseModel):
    """Tüm hata durumlarında dönen standart JSON hata gövdesi."""

    error_code: str
    message: str
    detail: str | None = None


class OcrLineSchema(BaseModel):
    """API yanıtında yer alan tek bir OCR satırı."""

    text: str
    confidence: float
    box: list[int] | None = None
    is_uncertain: bool = False


class OcrStageReport(BaseModel):
    """Tek bir fotoğraf için OpenCV ön işleme ve PaddleOCR çıktı özeti."""

    status: OcrReadStatus
    raw_text: str
    mean_confidence: float
    requires_retake: bool
    requires_user_review: bool
    selected_variant: str
    applied_preprocessing_steps: list[str] = Field(default_factory=list)
    quality_warnings: list[str] = Field(default_factory=list)
    ocr_warnings: list[str] = Field(default_factory=list)
    uncertain_lines: list[OcrLineSchema] = Field(default_factory=list)
    lines: list[OcrLineSchema] = Field(default_factory=list)
    discarded_low_confidence_count: int = 0
    annotated_image_base64: str | None = None


class OcrExtractResponse(BaseModel):
    """Görsellerden OCR ve ayrıştırma sonrası dönen doğrulama taslağı."""

    ingredients_ocr: OcrStageReport | None = None
    nutrition_ocr: OcrStageReport | None = None
    combined_ocr: OcrStageReport | None = None
    parsed: ParsedLabelData
    suggested_category_id: str | None = None
    suggested_category_name_tr: str | None = None
    requires_retake: bool
    requires_user_review: bool
    warnings: list[str] = Field(default_factory=list)


class AnalyzeRequest(BaseModel):
    """Kullanıcının doğruladığı/düzenlediği etiket verisi için analiz isteği."""

    parsed_label: ParsedLabelData
    category_id: str | None = Field(
        default=None,
        description="Opsiyonel ürün kategorisi kimliği (ör. chocolate_wafer, yogurt_ayran)",
    )
    user_profile: UserProfileInput | None = Field(
        default=None,
        description="Opsiyonel kullanıcı sağlık, hedef, besin tercihi ve alerji profili",
    )


class AnalyzeResponse(BaseModel):
    """Ayrıştırılmış veri üzerinden üretilen analiz yanıtı."""

    parsed: ParsedLabelData
    analysis: ProductAnalysisResult


class AnalyzeFromImagesResponse(BaseModel):
    """Görsellerden tek adımda OCR + ayrıştırma + analiz yanıtı."""

    ocr_summary: OcrExtractResponse
    analysis: ProductAnalysisResult | None = None


class CategoryListResponse(BaseModel):
    """Desteklenen ürün kategorileri listesi."""

    categories: list[CategoryInfo]
