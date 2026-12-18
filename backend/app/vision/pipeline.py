"""Etiket fotoğrafları için uçtan uca OpenCV ön işleme akışı."""

from dataclasses import dataclass

import cv2
import numpy as np

from app.vision.enhancement import (
    apply_adaptive_threshold,
    enhance_contrast,
    normalize_illumination,
    reduce_noise,
    sharpen_text,
    to_grayscale,
)
from app.vision.geometry import (
    correct_perspective,
    crop_text_region,
    deskew_image,
)
from app.vision.quality import (
    ImageQualityReport,
    analyze_image_quality,
    normalize_resolution,
)


@dataclass(slots=True)
class PreprocessingConfig:
    """Ön işleme adımlarını kontrol eden yapılandırma."""

    enable_perspective_correction: bool = True
    enable_roi_crop: bool = True
    enable_deskew: bool = True
    enable_illumination_normalization: bool = True
    enable_denoising: bool = True
    enable_clahe: bool = True
    enable_sharpening: bool = True
    enable_adaptive_threshold: bool = True
    prefer_color_ocr: bool = True
    clahe_clip_limit: float = 2.0


@dataclass(slots=True)
class PreprocessingResult:
    """Ön işleme çıktıları ve uygulanan adımların dökümü."""

    ocr_ready_bgr: np.ndarray
    enhanced_gray: np.ndarray
    binary_image: np.ndarray | None
    quality: ImageQualityReport
    applied_steps: list[str]
    scale_factor: float
    perspective_corrected: bool
    deskew_angle_deg: float
    roi_box: tuple[int, int, int, int] | None


def decode_image_bytes(image_bytes: bytes) -> np.ndarray:
    """Ham görsel baytlarını OpenCV BGR dizisine çözer."""
    if not image_bytes:
        raise ValueError("Boş görsel verisi gönderildi.")

    buffer = np.frombuffer(image_bytes, dtype=np.uint8)
    image = cv2.imdecode(buffer, cv2.IMREAD_COLOR)
    if image is None or image.size == 0:
        raise ValueError("Görsel çözümlenemedi; desteklenen bir fotoğraf formatı kullanın.")
    return image


def preprocess_label_image(
    image: np.ndarray,
    config: PreprocessingConfig | None = None,
) -> PreprocessingResult:
    """Etiket görseline kalite analizi, geometrik düzeltme ve iyileştirme uygular."""
    cfg = config or PreprocessingConfig()
    applied_steps: list[str] = []

    quality = analyze_image_quality(image)
    applied_steps.append("quality_analysis")

    working, scale_factor = normalize_resolution(image)
    if abs(scale_factor - 1.0) >= 0.05:
        applied_steps.append(f"resolution_normalize(x{scale_factor})")

    perspective_corrected = False
    if cfg.enable_perspective_correction:
        working, perspective_corrected = correct_perspective(working)
        if perspective_corrected:
            applied_steps.append("perspective_correction")

    roi_box: tuple[int, int, int, int] | None = None
    if cfg.enable_roi_crop:
        working, roi_box = crop_text_region(working)
        if roi_box is not None:
            applied_steps.append("roi_crop")

    deskew_angle = 0.0
    if cfg.enable_deskew:
        working, deskew_angle = deskew_image(working)
        if abs(deskew_angle) > 0.0:
            applied_steps.append(f"deskew({deskew_angle}deg)")

    gray = to_grayscale(working)
    applied_steps.append("grayscale")

    if cfg.enable_illumination_normalization and (
        quality.is_low_light or quality.is_glare_risk
    ):
        gray = normalize_illumination(gray)
        applied_steps.append("illumination_normalization")

    if cfg.enable_denoising:
        gray = reduce_noise(gray)
        applied_steps.append("bilateral_denoise")

    if cfg.enable_clahe:
        clip = 2.6 if quality.contrast_std < 40.0 else cfg.clahe_clip_limit
        gray = enhance_contrast(gray, clip_limit=clip)
        applied_steps.append("clahe_contrast")

    if cfg.enable_sharpening and (quality.is_blurry or scale_factor > 1.2):
        gray = sharpen_text(gray)
        applied_steps.append("unsharp_sharpen")

    binary_image: np.ndarray | None = None
    if cfg.enable_adaptive_threshold:
        binary_image = apply_adaptive_threshold(gray)
        applied_steps.append("adaptive_threshold")

    # Normal ışık/kontrast koşullarındaki renkli görsellerde PaddleOCR doğal renk
    # geçişleriyle ince harfleri daha temiz okur; karanlık, parlama riskli veya
    # düşük kontrastlı görsellerde iyileştirilmiş gri varyant kullanılır.
    if (
        cfg.prefer_color_ocr
        and working.ndim == 3
        and not quality.is_low_light
        and not quality.is_glare_risk
        and quality.contrast_std >= 40.0
    ):
        ocr_ready_bgr = working.copy()
        applied_steps.append("color_bgr_preserved")
    else:
        ocr_ready_bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)

    return PreprocessingResult(
        ocr_ready_bgr=ocr_ready_bgr,
        enhanced_gray=gray,
        binary_image=binary_image,
        quality=quality,
        applied_steps=applied_steps,
        scale_factor=scale_factor,
        perspective_corrected=perspective_corrected,
        deskew_angle_deg=deskew_angle,
        roi_box=roi_box,
    )
