"""Gri tonlama, parlama/gölge dengeleme, gürültü azaltma, kontrast ve ikili eşikleme."""

import cv2
import numpy as np


def to_grayscale(image: np.ndarray) -> np.ndarray:
    """Renkli görüntüyü gri tona dönüştürür."""
    if image.ndim == 2:
        return image.copy()
    return cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)


def reduce_noise(gray: np.ndarray) -> np.ndarray:
    """Harf kenarlarını koruyarak sensör ve sıkıştırma gürültüsünü azaltır."""
    return cv2.bilateralFilter(gray, d=5, sigmaColor=40, sigmaSpace=40)


def normalize_illumination(gray: np.ndarray) -> np.ndarray:
    """Parlak ambalaj yansıması ve gölgeli çekimlerde aydınlatmayı dengeler."""
    kernel_size = max(31, (min(gray.shape[:2]) // 18) | 1)
    background = cv2.GaussianBlur(gray, (kernel_size, kernel_size), 0)
    background = np.maximum(background, 1)
    normalized = cv2.divide(gray, background, scale=235)
    return np.clip(normalized, 0, 255).astype(np.uint8)


def enhance_contrast(gray: np.ndarray, clip_limit: float = 2.0) -> np.ndarray:
    """CLAHE ile yerel kontrastı artırır."""
    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=(8, 8))
    return clahe.apply(gray)


def sharpen_text(gray: np.ndarray, amount: float = 0.7) -> np.ndarray:
    """Küçük veya hafif bulanık etiket yazılarını unsharp mask ile keskinleştirir."""
    blurred = cv2.GaussianBlur(gray, (0, 0), sigmaX=1.2)
    sharpened = cv2.addWeighted(gray, 1.0 + amount, blurred, -amount, 0)
    return np.clip(sharpened, 0, 255).astype(np.uint8)


def apply_adaptive_threshold(
    gray: np.ndarray,
    block_size: int = 31,
    c_constant: int = 11,
) -> np.ndarray:
    """Değişken ışık koşulları için adaptif ikili eşikleme uygular."""
    safe_block = block_size if block_size % 2 == 1 else block_size + 1
    safe_block = max(3, safe_block)
    return cv2.adaptiveThreshold(
        gray,
        255,
        cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
        cv2.THRESH_BINARY,
        safe_block,
        c_constant,
    )
