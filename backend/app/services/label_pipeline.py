"""Etiket görsellerinden OCR, ayrıştırma ve analiz üreten servis katmanı."""

from __future__ import annotations

import numpy as np

from app.analyzer import analyze_label, infer_category
from app.ocr import (
    OcrBackendProtocol,
    OcrExtractionResult,
    OcrLine,
    extract_label_text_from_image,
)
from app.parser import parse_label_texts, refine_parsed_label_with_llm
from app.schemas.analysis import ProductAnalysisResult, UserProfileInput
from app.schemas.api import OcrExtractResponse, OcrLineSchema, OcrStageReport
from app.schemas.label import ParsedLabelData


def _line_to_schema(line: OcrLine) -> OcrLineSchema:
    return OcrLineSchema(
        text=line.text,
        confidence=line.confidence,
        box=line.box,
        is_uncertain=line.is_uncertain,
    )


def to_ocr_stage_report(result: OcrExtractionResult) -> OcrStageReport:
    """OCR servisi çıktısını API yanıt modeline dönüştürür."""
    return OcrStageReport(
        status=result.status,
        raw_text=result.raw_text,
        mean_confidence=result.mean_confidence,
        requires_retake=result.requires_retake,
        requires_user_review=result.requires_user_review,
        selected_variant=result.selected_variant,
        applied_preprocessing_steps=list(result.applied_preprocessing_steps),
        quality_warnings=list(result.quality_warnings),
        ocr_warnings=list(result.ocr_warnings),
        uncertain_lines=[_line_to_schema(line) for line in result.uncertain_lines],
        lines=[_line_to_schema(line) for line in result.lines],
        discarded_low_confidence_count=result.discarded_low_confidence_count,
        annotated_image_base64=result.annotated_image_base64,
    )


def _merge_stage_reports(reports: list[OcrStageReport]) -> OcrStageReport | None:
    """Tek veya birden fazla OCR aşama raporunu birleşik bir özete dönüştürür."""
    if not reports:
        return None
    if len(reports) == 1:
        return reports[0]

    statuses = {report.status for report in reports}
    if "unreadable" in statuses:
        status = "unreadable"
    elif "needs_review" in statuses:
        status = "needs_review"
    else:
        status = "ok"

    total_lines = sum(len(report.lines) for report in reports)
    if total_lines > 0:
        mean_confidence = round(
            sum(report.mean_confidence * len(report.lines) for report in reports)
            / total_lines,
            4,
        )
    else:
        mean_confidence = 0.0

    return OcrStageReport(
        status=status,
        raw_text="\n".join(report.raw_text for report in reports if report.raw_text),
        mean_confidence=mean_confidence,
        requires_retake=any(report.requires_retake for report in reports),
        requires_user_review=any(report.requires_user_review for report in reports),
        selected_variant="+".join(
            dict.fromkeys(report.selected_variant for report in reports)
        ),
        applied_preprocessing_steps=list(
            dict.fromkeys(
                step
                for report in reports
                for step in report.applied_preprocessing_steps
            )
        ),
        quality_warnings=list(
            dict.fromkeys(
                warning
                for report in reports
                for warning in report.quality_warnings
            )
        ),
        ocr_warnings=list(
            dict.fromkeys(
                warning for report in reports for warning in report.ocr_warnings
            )
        ),
        uncertain_lines=[
            line for report in reports for line in report.uncertain_lines
        ],
        lines=[line for report in reports for line in report.lines],
        discarded_low_confidence_count=sum(
            report.discarded_low_confidence_count for report in reports
        ),
        annotated_image_base64=next(
            (r.annotated_image_base64 for r in reports if r.annotated_image_base64),
            None,
        ),
    )


def extract_label_from_images(
    *,
    ingredients_image: np.ndarray | None,
    nutrition_image: np.ndarray | None,
    ocr_backend: OcrBackendProtocol,
) -> OcrExtractResponse:
    """Bir veya iki etiket görselinden OCR, ayrıştırma ve doğrulama taslağı üretir."""
    if ingredients_image is None and nutrition_image is None:
        raise ValueError("En az bir etiket görseli sağlanmalıdır.")

    ingredients_report: OcrStageReport | None = None
    nutrition_report: OcrStageReport | None = None

    if ingredients_image is not None:
        ingredients_result = extract_label_text_from_image(
            ingredients_image, ocr_backend=ocr_backend
        )
        ingredients_report = to_ocr_stage_report(ingredients_result)

    if nutrition_image is not None:
        nutrition_result = extract_label_text_from_image(
            nutrition_image, ocr_backend=ocr_backend
        )
        nutrition_report = to_ocr_stage_report(nutrition_result)

    if ingredients_report is not None and nutrition_report is not None:
        parsed = parse_label_texts(
            ingredients_text=ingredients_report.raw_text,
            nutrition_text=nutrition_report.raw_text,
        )
        llm_source_report = ingredients_report
    elif ingredients_report is not None:
        parsed = parse_label_texts(combined_text=ingredients_report.raw_text)
        llm_source_report = ingredients_report
    else:
        assert nutrition_report is not None
        parsed = parse_label_texts(combined_text=nutrition_report.raw_text)
        llm_source_report = nutrition_report

    parsed = refine_parsed_label_with_llm(
        raw_text=llm_source_report.raw_text,
        rule_based=parsed,
        uncertain_ocr_lines=[line.text for line in llm_source_report.uncertain_lines],
    )

    stages = [
        report
        for report in (ingredients_report, nutrition_report)
        if report is not None
    ]
    combined_report = _merge_stage_reports(stages)

    stage_warnings: list[str] = []
    for report in stages:
        stage_warnings.extend(report.quality_warnings)
        stage_warnings.extend(report.ocr_warnings)

    suggested_cat_id, suggested_cat_name = infer_category(parsed)

    return OcrExtractResponse(
        ingredients_ocr=ingredients_report,
        nutrition_ocr=nutrition_report,
        combined_ocr=combined_report,
        parsed=parsed,
        suggested_category_id=suggested_cat_id,
        suggested_category_name_tr=suggested_cat_name,
        requires_retake=any(report.requires_retake for report in stages),
        requires_user_review=(
            parsed.requires_user_review
            or any(report.requires_user_review for report in stages)
        ),
        warnings=list(dict.fromkeys(stage_warnings + parsed.warnings)),
    )


def analyze_from_ocr(
    ocr_response: OcrExtractResponse,
    category_id: str | None = None,
    user_profile: UserProfileInput | None = None,
) -> ProductAnalysisResult | None:
    """OCR taslağından analiz üretir; hiç okunabilir metin yoksa puan üretmez."""
    combined = ocr_response.combined_ocr
    if combined is None or not combined.raw_text.strip():
        return None
    return analyze_label(
        ocr_response.parsed,
        category_id=category_id,
        user_profile=user_profile,
    )
