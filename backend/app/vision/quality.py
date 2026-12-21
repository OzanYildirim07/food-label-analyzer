"""Görüntü kalite metrikleri ve çözünürlük standardizasyonu."""

from dataclasses import dataclass

import cv2
import numpy as np


@dataclass(slots=True)
class ImageQualityReport:
    """Girdi görüntüsünün okunabilirlik öncesi teknik kalite özeti."""

    width: int
    height: int
    blur_score: float
    mean_brightness: float
    contrast_std: float
    overexposed_ratio: float
    is_blurry: bool
    is_low_light: bool
    is_glare_risk: bool
    warnings: list[str]


def analyze_image_quality(
    image: np.ndarray,
    blur_threshold: float = 80.0,
    low_light_threshold: float = 65.0,
    glare_ratio_threshold: float = 0.08,
) -> ImageQualityReport:
    """Görüntünün bulanıklık, ışık seviyesi, kontrast ve parlama riskini ölçer."""
    if image is None or image.size == 0:
        raise ValueError("Görüntü verisi boş veya geçersiz.")

    gray = (
        cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if image.ndim == 3
        else image
    )
    height, width = gray.shape[:2]

    # Laplacian varyansı çözünürlüğe duyarlı olduğu için kalite metriklerini
    # sabit bir üst ölçek (1280 px) üzerinden hesaplayarak 12 MP / 1600 px tutarlılığı sağla.
    long_side = max(height, width)
    if long_side > 1280:
        metric_scale = 1280.0 / float(long_side)
        metric_gray = cv2.resize(
            gray,
            (max(1, int(round(width * metric_scale))), max(1, int(round(height * metric_scale)))),
            interpolation=cv2.INTER_AREA,
        )
    else:
        metric_gray = gray

    blur_score = float(cv2.Laplacian(metric_gray, cv2.CV_64F).var())
    mean_brightness = float(np.mean(metric_gray))
    contrast_std = float(np.std(metric_gray))
    # 252+ değeri speküler yansıma / aşırı pozlanmış alan adayını gösterir
    overexposed_ratio = float(np.mean(metric_gray >= 252))

    is_blurry = blur_score < blur_threshold
    is_low_light = mean_brightness < low_light_threshold
    # Beyaz etiket zemini ile gerçek ambalaj parlamasını ayır:
    # zemin çok parlak değilken (%6-%45 arası kırpılmış parlak leke) veya tüm kare patlamışsa uyar
    is_glare_risk = (
        (glare_ratio_threshold <= overexposed_ratio <= 0.45 and mean_brightness < 215.0)
        or mean_brightness >= 245.0
    )

    warnings: list[str] = []
    if is_blurry:
        warnings.append(
            "Fotoğraf bulanık görünüyor; küçük yazılar tam okunamayabilir."
        )
    if is_low_light:
        warnings.append(
            "Görüntü karanlık; daha aydınlık ortamda yeniden çekim gerekebilir."
        )
    if is_glare_risk:
        warnings.append(
            "Ambalaj üzerinde yüksek parlama tespit edildi; yansıma metni kapatmış olabilir."
        )
    if min(width, height) < 400:
        warnings.append(
            "Görüntü çözünürlüğü düşük; etikete daha yakın çekim önerilir."
        )

    return ImageQualityReport(
        width=width,
        height=height,
        blur_score=round(blur_score, 2),
        mean_brightness=round(mean_brightness, 2),
        contrast_std=round(contrast_std, 2),
        overexposed_ratio=round(overexposed_ratio, 4),
        is_blurry=is_blurry,
        is_low_light=is_low_light,
        is_glare_risk=is_glare_risk,
        warnings=warnings,
    )


def normalize_resolution(
    image: np.ndarray,
    min_short_side: int = 900,
    max_long_side: int = 1600,
) -> tuple[np.ndarray, float]:
    """Küçük etiket yazılarını okunur kılmak için çözünürlüğü dengeler.

    Çok küçük görüntüler INTER_CUBIC ile büyütülür; aşırı büyük görüntüler
    bellek ve işlem süresi için INTER_AREA ile küçültülür.
    """
    height, width = image.shape[:2]
    short_side = min(width, height)
    long_side = max(width, height)

    scale = 1.0
    # Yalnızca gerçekten küçük kareleri büyüt; kullanıcı CropScreen ile uzun ince
    # bir içindekiler şeridi (ör. 1200x350) kırptığında sentetik büyütme yapma.
    if short_side < min_short_side and long_side < min_short_side:
        scale = min_short_side / float(short_side)
        if long_side * scale > max_long_side:
            scale = max_long_side / float(long_side)
    elif long_side > max_long_side:
        scale = max_long_side / float(long_side)

    if abs(scale - 1.0) < 0.05:
        return image.copy(), 1.0

    new_width = max(1, int(round(width * scale)))
    new_height = max(1, int(round(height * scale)))
    interpolation = cv2.INTER_CUBIC if scale > 1.0 else cv2.INTER_AREA
    resized = cv2.resize(image, (new_width, new_height), interpolation=interpolation)
    return resized, round(scale, 3)
