"""Perspektif düzeltme, eğiklik giderme (deskew) ve metin alanı kırpma."""

import cv2
import numpy as np


def _order_quad_points(points: np.ndarray) -> np.ndarray:
    """Dörtgen köşelerini sol-üst, sağ-üst, sağ-alt, sol-alt olarak sıralar."""
    pts = points.reshape(4, 2).astype(np.float32)
    ordered = np.zeros((4, 2), dtype=np.float32)

    sums = pts.sum(axis=1)
    diffs = np.diff(pts, axis=1)

    ordered[0] = pts[np.argmin(sums)]
    ordered[2] = pts[np.argmax(sums)]
    ordered[1] = pts[np.argmin(diffs)]
    ordered[3] = pts[np.argmax(diffs)]
    return ordered


def correct_perspective(
    image: np.ndarray,
    min_area_ratio: float = 0.45,
    max_area_ratio: float = 0.96,
) -> tuple[np.ndarray, bool]:
    """Etiket veya ambalaj dörtgeni tespit edilirse perspektif düzeltmesi uygular."""
    height, width = image.shape[:2]
    total_area = float(width * height)

    gray = (
        cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if image.ndim == 3
        else image
    )
    blurred = cv2.GaussianBlur(gray, (5, 5), 0)
    edges = cv2.Canny(blurred, 50, 150)

    kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))
    closed = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, kernel, iterations=2)

    contours, _ = cv2.findContours(
        closed, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    contours = sorted(contours, key=cv2.contourArea, reverse=True)[:5]

    for contour in contours:
        area = cv2.contourArea(contour)
        area_ratio = area / total_area
        if area_ratio < min_area_ratio or area_ratio > max_area_ratio:
            continue

        perimeter = cv2.arcLength(contour, True)
        approx = cv2.approxPolyDP(contour, 0.02 * perimeter, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue

        ordered = _order_quad_points(approx)
        tl, tr, br, bl = ordered

        width_top = np.linalg.norm(tr - tl)
        width_bottom = np.linalg.norm(br - bl)
        target_width = int(round(max(width_top, width_bottom)))

        height_right = np.linalg.norm(tr - br)
        height_left = np.linalg.norm(tl - bl)
        target_height = int(round(max(height_right, height_left)))

        if target_width < 120 or target_height < 120:
            continue

        dst = np.array(
            [
                [0, 0],
                [target_width - 1, 0],
                [target_width - 1, target_height - 1],
                [0, target_height - 1],
            ],
            dtype=np.float32,
        )
        matrix = cv2.getPerspectiveTransform(ordered, dst)
        warped = cv2.warpPerspective(
            image,
            matrix,
            (target_width, target_height),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        return warped, True

    return image, False


def crop_text_region(
    image: np.ndarray,
    padding_ratio: float = 0.04,
    min_coverage_ratio: float = 0.05,
) -> tuple[np.ndarray, tuple[int, int, int, int] | None]:
    """Morfolojik gradyan ile metin yoğunluk alanını bulur ve kenar payıyla kırpar."""
    height, width = image.shape[:2]
    gray = (
        cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if image.ndim == 3
        else image
    )

    grad_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    grad = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, grad_kernel)
    _, binary = cv2.threshold(
        grad, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
    )

    connect_w = max(15, width // 40)
    connect_h = max(5, height // 120)
    connect_kernel = cv2.getStructuringElement(
        cv2.MORPH_RECT, (connect_w, connect_h)
    )
    connected = cv2.morphologyEx(binary, cv2.MORPH_CLOSE, connect_kernel)

    contours, _ = cv2.findContours(
        connected, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    if not contours:
        return image, None

    min_contour_area = (width * height) * 0.002
    valid_boxes: list[tuple[int, int, int, int]] = []
    for contour in contours:
        x, y, w, h = cv2.boundingRect(contour)
        if w * h >= min_contour_area and w > 20 and h > 10:
            valid_boxes.append((x, y, x + w, y + h))

    if not valid_boxes:
        return image, None

    x1 = min(box[0] for box in valid_boxes)
    y1 = min(box[1] for box in valid_boxes)
    x2 = max(box[2] for box in valid_boxes)
    y2 = max(box[3] for box in valid_boxes)

    roi_area = (x2 - x1) * (y2 - y1)
    if roi_area / float(width * height) < min_coverage_ratio:
        return image, None

    pad_x = int(round((x2 - x1) * padding_ratio))
    pad_y = int(round((y2 - y1) * padding_ratio))

    cx1 = max(0, x1 - pad_x)
    cy1 = max(0, y1 - pad_y)
    cx2 = min(width, x2 + pad_x)
    cy2 = min(height, y2 + pad_y)

    # Kırpma görüntünün neredeyse tamamını zaten kapsıyorsa gereksiz işlem yapma
    if (cx2 - cx1) * (cy2 - cy1) > 0.94 * (width * height):
        return image, None

    return image[cy1:cy2, cx1:cx2], (cx1, cy1, cx2 - cx1, cy2 - cy1)


def deskew_image(
    image: np.ndarray,
    max_angle_deg: float = 15.0,
    min_angle_deg: float = 0.6,
) -> tuple[np.ndarray, float]:
    """Metin satır yönelimine göre küçük eğiklikleri (deskew) düzeltir."""
    gray = (
        cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        if image.ndim == 3
        else image
    )

    inverted = cv2.bitwise_not(gray)
    _, thresh = cv2.threshold(
        inverted, 0, 255, cv2.THRESH_BINARY | cv2.THRESH_OTSU
    )

    kernel_w = max(15, gray.shape[1] // 45)
    line_kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (kernel_w, 3))
    dilated = cv2.dilate(thresh, line_kernel, iterations=1)

    contours, _ = cv2.findContours(
        dilated, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE
    )
    angles: list[float] = []
    weights: list[float] = []

    for contour in contours:
        area = cv2.contourArea(contour)
        if area < 150:
            continue
        rect = cv2.minAreaRect(contour)
        (_, _), (rw, rh), raw_angle = rect
        if rw < 1 or rh < 1:
            continue

        # Yatay metin satırlarının gerçek eğim açısını normalize et
        if rw < rh:
            angle = raw_angle - 90.0
        else:
            angle = raw_angle

        if angle < -45.0:
            angle += 90.0
        elif angle > 45.0:
            angle -= 90.0

        if abs(angle) <= max_angle_deg:
            angles.append(angle)
            weights.append(max(rw, rh))

    if not angles:
        return image, 0.0

    estimated_angle = float(np.average(angles, weights=weights))
    if abs(estimated_angle) < min_angle_deg:
        return image, 0.0

    height, width = image.shape[:2]
    center = (width / 2.0, height / 2.0)
    rotation_matrix = cv2.getRotationMatrix2D(center, estimated_angle, 1.0)
    rotated = cv2.warpAffine(
        image,
        rotation_matrix,
        (width, height),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return rotated, round(estimated_angle, 2)
