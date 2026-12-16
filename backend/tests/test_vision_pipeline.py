"""OpenCV ön işleme akışı için birim testleri."""

import cv2
import numpy as np
import pytest

from app.vision import (
    PreprocessingConfig,
    analyze_image_quality,
    decode_image_bytes,
    preprocess_label_image,
)


def _create_synthetic_label_image(
    width: int = 900,
    height: int = 500,
    background: int = 240,
    text_color: int = 20,
    angle_deg: float = 0.0,
) -> np.ndarray:
    """Testler için sentetik Türkçe etiket görüntüsü üretir."""
    canvas = np.full((height, width, 3), background, dtype=np.uint8)
    lines = [
        "ICINDEKILER: Bugday unu, seker, bitkisel yag",
        "BESIN DEGERLERI (100 g icin)",
        "Enerji: 450 kcal  Yag: 18 g",
        "Karbonhidrat: 62 g  Protein: 7.5 g  Tuz: 0.9 g",
    ]
    y = 110
    for line in lines:
        cv2.putText(
            canvas,
            line,
            (50, y),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.8,
            (text_color, text_color, text_color),
            2,
            cv2.LINE_AA,
        )
        y += 80

    if abs(angle_deg) > 0.01:
        matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), angle_deg, 1.0)
        canvas = cv2.warpAffine(
            canvas,
            matrix,
            (width, height),
            borderValue=(background, background, background),
        )
    return canvas


def test_decode_image_bytes_rejects_empty_or_invalid_data() -> None:
    """Boş veya bozuk görsel baytları anlamlı ValueError fırlatmalıdır."""
    with pytest.raises(ValueError):
        decode_image_bytes(b"")

    with pytest.raises(ValueError):
        decode_image_bytes(b"not-an-image")


def test_quality_analysis_flags_blurry_and_low_light_images() -> None:
    """Bulanık ve karanlık görseller kalite raporunda uyarı üretmelidir."""
    dark_blurry = np.full((300, 300, 3), 25, dtype=np.uint8)
    report = analyze_image_quality(dark_blurry)

    assert report.is_blurry is True
    assert report.is_low_light is True
    assert len(report.warnings) >= 2


def test_preprocessing_pipeline_runs_and_returns_expected_outputs() -> None:
    """Ön işleme akışı gri, BGR ve adaptif threshold çıktıları üretmelidir."""
    sample = _create_synthetic_label_image(angle_deg=5.0)
    result = preprocess_label_image(sample)

    assert result.ocr_ready_bgr.ndim == 3
    assert result.enhanced_gray.ndim == 2
    assert result.binary_image is not None
    assert result.binary_image.ndim == 2
    assert "grayscale" in result.applied_steps
    assert "clahe_contrast" in result.applied_steps
    assert "adaptive_threshold" in result.applied_steps


def test_preprocessing_handles_low_light_and_small_resolution() -> None:
    """Düşük ışıklı ve küçük görsellerde aydınlatma dengeleme ve ölçekleme çalışmalıdır."""
    low_light = _create_synthetic_label_image(
        width=500, height=280, background=48, text_color=15
    )
    result = preprocess_label_image(
        low_light,
        config=PreprocessingConfig(enable_perspective_correction=False),
    )

    assert result.scale_factor > 1.0
    assert result.quality.is_low_light is True
    assert "illumination_normalization" in result.applied_steps
