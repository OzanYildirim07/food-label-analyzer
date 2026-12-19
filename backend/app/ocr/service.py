"""Ön işleme ve OCR çıktısını birleştiren, belirsizlik/hata yönetimi yapan servis."""

from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.ocr.engine import OcrBackendProtocol, PaddleOcrEngine
from app.ocr.layout import layout_lines_to_text
from app.ocr.models import OcrExtractionResult, OcrLine, OcrReadStatus
from app.vision import (
    PreprocessingConfig,
    PreprocessingResult,
    decode_image_bytes,
    preprocess_label_image,
)


@dataclass(slots=True)
class OcrEvaluationThresholds:
    """Okunan metnin güvenilirliğini sınıflandırmak için eşik değerler."""

    uncertain_line_threshold: float = 0.72
    min_accept_line_threshold: float = 0.35
    retake_mean_confidence_threshold: float = 0.55
    review_mean_confidence_threshold: float = 0.80
    secondary_try_min_chars: int = 15
    rotation_retry_confidence_threshold: float = 0.78
    min_meaningful_chars: int = 10


def _score_candidate(lines: list[OcrLine], min_accept: float) -> tuple[int, float]:
    """Aday görüntünün okunabilirliğini anlamlı karakter sayısı ve güvene göre puanlar."""
    accepted = [line for line in lines if line.confidence >= min_accept]
    if not accepted:
        return (0, 0.0)
    char_count = sum(len(line.text) for line in accepted)
    mean_conf = sum(line.confidence for line in accepted) / len(accepted)
    return (char_count, mean_conf)


def _looks_vertically_oriented(lines: list[OcrLine], min_accept: float) -> bool:
    """Metin kutularının çoğu dikey şeritse fotoğrafın 90° yan çekildiğini gösterir."""
    boxed = [
        line.box
        for line in lines
        if line.confidence >= min_accept and line.box and len(line.box) >= 4
    ]
    if len(boxed) < 3:
        return False
    tall_count = sum(
        1 for x1, y1, x2, y2 in boxed if (y2 - y1) > max(1, (x2 - x1)) * 1.25
    )
    return tall_count >= len(boxed) * 0.6


def _filter_and_evaluate(
    lines: list[OcrLine],
    thresholds: OcrEvaluationThresholds,
    preprocessing: PreprocessingResult,
    selected_variant: str,
) -> OcrExtractionResult:
    """Çok düşük güvenli gürültüyü ayıklar; eksik/belirsiz alanları açıkça raporlar."""
    accepted: list[OcrLine] = []
    discarded_count = 0

    for line in lines:
        if line.confidence < thresholds.min_accept_line_threshold:
            discarded_count += 1
            continue
        accepted.append(line)

    uncertain_lines = [line for line in accepted if line.is_uncertain]
    ocr_warnings: list[str] = []

    if not accepted:
        ocr_warnings.append(
            "Fotoğraftan okunabilir düzeyde metin elde edilemedi. "
            "Lütfen etikete daha yakından, düz açıyla ve yeterli ışıkta yeniden fotoğraf çekin."
        )
        return OcrExtractionResult(
            status="unreadable",
            raw_text="",
            lines=[],
            uncertain_lines=[],
            mean_confidence=0.0,
            requires_retake=True,
            requires_user_review=True,
            selected_variant=selected_variant,
            applied_preprocessing_steps=preprocessing.applied_steps,
            quality_warnings=preprocessing.quality.warnings,
            ocr_warnings=ocr_warnings,
            discarded_low_confidence_count=discarded_count,
        )

    mean_conf = round(
        sum(line.confidence for line in accepted) / len(accepted), 4
    )
    raw_text = layout_lines_to_text(accepted)
    meaningful_chars = sum(len(line.text.strip()) for line in accepted)

    if discarded_count > 0:
        ocr_warnings.append(
            f"Çok düşük güvenli {discarded_count} metin parçası güvenilir bulunmadığı için hariç tutuldu."
        )

    if uncertain_lines:
        ocr_warnings.append(
            f"{len(uncertain_lines)} satır düşük güvenle okundu; analiz öncesinde metni kontrol edip gerekirse düzeltin."
        )

    status: OcrReadStatus = "ok"
    requires_retake = False
    requires_user_review = bool(uncertain_lines)

    too_little_text = meaningful_chars < thresholds.min_meaningful_chars
    if too_little_text:
        ocr_warnings.append(
            f"Fotoğraftan yalnızca {meaningful_chars} karakterlik anlamlı metin okunabildi; "
            "etiketi güvenilir biçimde okuyabilmek için daha yakından ve net bir fotoğraf çekin."
        )

    if too_little_text or mean_conf < thresholds.retake_mean_confidence_threshold:
        status = "unreadable"
        requires_retake = True
        requires_user_review = True
        if mean_conf < thresholds.retake_mean_confidence_threshold:
            ocr_warnings.append(
                "Genel okuma güveni çok düşük; fotoğrafı yeniden çekmeniz önerilir."
            )
    elif (
        mean_conf < thresholds.review_mean_confidence_threshold
        or len(uncertain_lines) > 0
        or preprocessing.quality.is_blurry
        or preprocessing.quality.is_glare_risk
    ):
        status = "needs_review"
        requires_user_review = True

    return OcrExtractionResult(
        status=status,
        raw_text=raw_text,
        lines=accepted,
        uncertain_lines=uncertain_lines,
        mean_confidence=mean_conf,
        requires_retake=requires_retake,
        requires_user_review=requires_user_review,
        selected_variant=selected_variant,
        applied_preprocessing_steps=preprocessing.applied_steps,
        quality_warnings=preprocessing.quality.warnings,
        ocr_warnings=ocr_warnings,
        discarded_low_confidence_count=discarded_count,
    )


def extract_label_text_from_image(
    image: np.ndarray,
    ocr_backend: OcrBackendProtocol | None = None,
    preprocessing_config: PreprocessingConfig | None = None,
    thresholds: OcrEvaluationThresholds | None = None,
) -> OcrExtractionResult:
    """OpenCV ön işleme + PaddleOCR okuma ve belirsizlik değerlendirmesi yapar."""
    backend = ocr_backend or PaddleOcrEngine()
    rules = thresholds or OcrEvaluationThresholds()

    prep = preprocess_label_image(image, config=preprocessing_config)

    primary_lines = backend.read_lines(
        prep.ocr_ready_bgr,
        uncertain_threshold=rules.uncertain_line_threshold,
    )
    chosen_lines = primary_lines
    chosen_variant = (
        "color_bgr"
        if "color_bgr_preserved" in prep.applied_steps
        else "enhanced_gray"
    )

    primary_chars, primary_conf = _score_candidate(
        primary_lines, rules.min_accept_line_threshold
    )

    # Ana çıktı neredeyse hiç metin vermediyse adaptif threshold görüntüsünü de dene.
    # CPU'da ikinci OCR turu süreyi ikiye katladığı için yalnızca metin çok azsa çalıştırılır.
    if (
        prep.binary_image is not None
        and primary_chars < rules.secondary_try_min_chars
    ):
        binary_lines = backend.read_lines(
            prep.binary_image,
            uncertain_threshold=rules.uncertain_line_threshold,
        )
        binary_chars, binary_conf = _score_candidate(
            binary_lines, rules.min_accept_line_threshold
        )

        # Yalnızca belirgin biçimde daha anlamlı veya daha güvenilirse binary adayı seç
        if (binary_chars > primary_chars * 1.15 and binary_conf >= 0.50) or (
            primary_chars == 0 and binary_chars > 0
        ) or (
            binary_chars >= primary_chars * 0.9 and binary_conf > primary_conf + 0.05
        ):
            chosen_lines = binary_lines
            chosen_variant = "adaptive_threshold"

    chosen_chars, chosen_conf = _score_candidate(
        chosen_lines, rules.min_accept_line_threshold
    )

    # Düz fotoğraflarda ek süre harcamadan, yalnızca düşük güvenli veya dikey kutulu
    # gerçek görüntülerde 90° döndürme adaylarını dene (yan çekilen etiketleri kurtarır).
    has_boxes = any(line.box and len(line.box) >= 4 for line in chosen_lines)
    if has_boxes and chosen_chars >= rules.secondary_try_min_chars and (
        chosen_conf < rules.rotation_retry_confidence_threshold
        or _looks_vertically_oriented(chosen_lines, rules.min_accept_line_threshold)
    ):
        base_variant = chosen_variant
        for rot_name, rot_code in (
            ("ccw90", cv2.ROTATE_90_COUNTERCLOCKWISE),
            ("cw90", cv2.ROTATE_90_CLOCKWISE),
        ):
            rotated_raw = cv2.rotate(image, rot_code)
            rot_prep = preprocess_label_image(rotated_raw, config=preprocessing_config)
            rot_lines = backend.read_lines(
                rot_prep.ocr_ready_bgr,
                uncertain_threshold=rules.uncertain_line_threshold,
            )
            rot_chars, rot_conf = _score_candidate(
                rot_lines, rules.min_accept_line_threshold
            )
            if (
                rot_conf > chosen_conf + 0.06 and rot_chars >= chosen_chars * 0.85
            ) or (
                rot_chars > chosen_chars * 1.25 and rot_conf >= chosen_conf + 0.03
            ):
                chosen_lines = rot_lines
                chosen_chars = rot_chars
                chosen_conf = rot_conf
                chosen_variant = f"{base_variant}_{rot_name}"

    return _filter_and_evaluate(
        lines=chosen_lines,
        thresholds=rules,
        preprocessing=prep,
        selected_variant=chosen_variant,
    )


def extract_label_text_from_bytes(
    image_bytes: bytes,
    ocr_backend: OcrBackendProtocol | None = None,
    preprocessing_config: PreprocessingConfig | None = None,
    thresholds: OcrEvaluationThresholds | None = None,
) -> OcrExtractionResult:
    """Görsel baytlarını çözer, ön işlemeden geçirir ve OCR metnini çıkarır."""
    image = decode_image_bytes(image_bytes)
    return extract_label_text_from_image(
        image=image,
        ocr_backend=ocr_backend,
        preprocessing_config=preprocessing_config,
        thresholds=thresholds,
    )
