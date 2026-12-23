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

    error_code: str
    message: str
    detail: str | None = None


class OcrLineSchema(BaseModel):

    text: str
    confidence: float
    box: list[int] | None = None
    is_uncertain: bool = False


class OcrStageReport(BaseModel):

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

    parsed: ParsedLabelData
    analysis: ProductAnalysisResult


class AnalyzeFromImagesResponse(BaseModel):

    ocr_summary: OcrExtractResponse
    analysis: ProductAnalysisResult | None = None


class CategoryListResponse(BaseModel):

    categories: list[CategoryInfo]
