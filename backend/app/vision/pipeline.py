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


@dataclass
class PreprocessingResult:
    """Ön işleme çıktıları ve uygulanan adımların dökümü.

    Renkli okuma (color_bgr_preserved) seçildiğinde gri iyileştirme ve adaptif
    eşikleme peşin hesaplanmaz; yalnızca ihtiyaç duyulduğunda (lazy) üretilir.
    """

    ocr_ready_bgr: np.ndarray
    quality: ImageQualityReport
    applied_steps: list[str]
    scale_factor: float
    perspective_corrected: bool
    deskew_angle_deg: float
    roi_box: tuple[int, int, int, int] | None
    _working_bgr: np.ndarray | None = None
    _config: PreprocessingConfig | None = None
    _enhanced_gray_cache: np.ndarray | None = None
    _binary_image_cache: np.ndarray | None = None
    _binary_computed: bool = False

    @property
    def enhanced_gray(self) -> np.ndarray:
        if self._enhanced_gray_cache is not None:
            return self._enhanced_gray_cache
        src = self._working_bgr if self._working_bgr is not None else self.ocr_ready_bgr
        cfg = self._config or PreprocessingConfig()
        gray = to_grayscale(src)
        if "grayscale" not in self.applied_steps:
            self.applied_steps.append("grayscale")
        if cfg.enable_illumination_normalization and (
            self.quality.is_low_light or self.quality.is_glare_risk
        ):
            gray = normalize_illumination(gray)
            if "illumination_normalization" not in self.applied_steps:
                self.applied_steps.append("illumination_normalization")
        if cfg.enable_denoising:
            gray = reduce_noise(gray)
            if "bilateral_denoise" not in self.applied_steps:
                self.applied_steps.append("bilateral_denoise")
        if cfg.enable_clahe:
            clip = 2.6 if self.quality.contrast_std < 40.0 else cfg.clahe_clip_limit
            gray = enhance_contrast(gray, clip_limit=clip)
            if "clahe_contrast" not in self.applied_steps:
                self.applied_steps.append("clahe_contrast")
        if cfg.enable_sharpening and (
            self.quality.is_blurry or self.scale_factor > 1.2
        ):
            gray = sharpen_text(gray)
            if "unsharp_sharpen" not in self.applied_steps:
                self.applied_steps.append("unsharp_sharpen")
        self._enhanced_gray_cache = gray
        return gray

    @property
    def binary_image(self) -> np.ndarray | None:
        if self._binary_computed:
            return self._binary_image_cache
        cfg = self._config or PreprocessingConfig()
        self._binary_computed = True
        if not cfg.enable_adaptive_threshold:
            self._binary_image_cache = None
            return None
        self._binary_image_cache = apply_adaptive_threshold(self.enhanced_gray)
        if "adaptive_threshold" not in self.applied_steps:
            self.applied_steps.append("adaptive_threshold")
        return self._binary_image_cache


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

    # Normal ışık/kontrast koşullarındaki renkli görsellerde PaddleOCR doğal renk
    # geçişleriyle ince harfleri daha temiz okur. Beyaz etiket üzerine ince yazılı
    # sıkı kırpıntılarda (CropScreen) piksel standart sapması doğal olarak 25-38
    # bandındadır; yalnızca gerçekten çok soluk (< 22) veya karanlık/parlak
    # görsellerde başlangıçta iyileştirilmiş gri varyant kullanılır.
    preserve_color = (
        cfg.prefer_color_ocr
        and working.ndim == 3
        and not quality.is_low_light
        and not quality.is_glare_risk
        and quality.contrast_std >= 22.0
    )

    if preserve_color:
        applied_steps.append("color_bgr_preserved")
        return PreprocessingResult(
            ocr_ready_bgr=working.copy(),
            quality=quality,
            applied_steps=applied_steps,
            scale_factor=scale_factor,
            perspective_corrected=perspective_corrected,
            deskew_angle_deg=deskew_angle,
            roi_box=roi_box,
            _working_bgr=working,
            _config=cfg,
        )

    result = PreprocessingResult(
        ocr_ready_bgr=working,
        quality=quality,
        applied_steps=applied_steps,
        scale_factor=scale_factor,
        perspective_corrected=perspective_corrected,
        deskew_angle_deg=deskew_angle,
        roi_box=roi_box,
        _working_bgr=working,
        _config=cfg,
    )
    result.ocr_ready_bgr = cv2.cvtColor(result.enhanced_gray, cv2.COLOR_GRAY2BGR)
    return result
