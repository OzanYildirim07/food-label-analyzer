"""Ön işleme ve OCR çıktısını birleştiren, belirsizlik/hata yönetimi yapan servis."""

from __future__ import annotations

import base64
import math
import re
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
from app.vision.quality import normalize_resolution


@dataclass(slots=True)
class OcrEvaluationThresholds:
    """Okunan metnin güvenilirliğini sınıflandırmak için eşik değerler."""

    uncertain_line_threshold: float = 0.72
    min_accept_line_threshold: float = 0.35
    retake_mean_confidence_threshold: float = 0.55
    review_mean_confidence_threshold: float = 0.80
    secondary_try_min_chars: int = 15
    gray_retry_confidence_threshold: float = 0.70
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


def _crop_original_text_roi(
    orig_image: np.ndarray,
    prep: PreprocessingResult,
    lines: list[OcrLine],
    min_accept: float,
) -> np.ndarray | None:
    """Yüksek çözünürlüklü ham fotoğraftan yalnızca tespit edilen metin bölgesini keser.

    Yalnızca ilk turda küçültme (scale_factor < 0.78) uygulanmış ve metin alanı
    çerçevenin küçük bir kısmını (< %55) kaplıyorsa devreye girer; böylece sentetik
    büyütme yapmadan gerçek kamera pikselleriyle ikinci okuma sağlar.
    """
    if (
        prep.scale_factor >= 0.78
        or prep.scale_factor <= 0.0
        or prep.perspective_corrected
        or abs(prep.deskew_angle_deg) >= 1.5
    ):
        return None

    boxes = [
        line.box
        for line in lines
        if line.confidence >= min_accept and line.box and len(line.box) >= 4
    ]
    if len(boxes) < 2:
        return None

    ph, pw = prep.ocr_ready_bgr.shape[:2]
    if ph <= 0 or pw <= 0:
        return None

    min_x = max(0, min(b[0] for b in boxes))
    min_y = max(0, min(b[1] for b in boxes))
    max_x = min(pw, max(b[2] for b in boxes))
    max_y = min(ph, max(b[3] for b in boxes))
    bw, bh = max_x - min_x, max_y - min_y
    if bw < 40 or bh < 20:
        return None

    area_ratio = (bw * bh) / float(pw * ph)
    if area_ratio >= 0.55:
        return None

    roi_off_x = prep.roi_box[0] if prep.roi_box is not None else 0
    roi_off_y = prep.roi_box[1] if prep.roi_box is not None else 0
    inv_scale = 1.0 / prep.scale_factor

    orig_h, orig_w = orig_image.shape[:2]
    ox1 = int(round((min_x + roi_off_x) * inv_scale))
    oy1 = int(round((min_y + roi_off_y) * inv_scale))
    ox2 = int(round((max_x + roi_off_x) * inv_scale))
    oy2 = int(round((max_y + roi_off_y) * inv_scale))

    pad_x = max(24, int(round((ox2 - ox1) * 0.08)))
    pad_y = max(24, int(round((oy2 - oy1) * 0.08)))
    ox1 = max(0, ox1 - pad_x)
    oy1 = max(0, oy1 - pad_y)
    ox2 = min(orig_w, ox2 + pad_x)
    oy2 = min(orig_h, oy2 + pad_y)

    if ox2 - ox1 < 120 or oy2 - oy1 < 60:
        return None
    return orig_image[oy1:oy2, ox1:ox2]


def estimate_text_polygon_angle(
    lines: list[OcrLine],
    min_accept: float = 0.35,
    max_angle_deg: float = 15.0,
) -> float:
    """dt_polys 4 köşeli metin poligonlarından uzunluk ağırlıklı medyan eğim açısını hesaplar.

    Global OTSU eşiklemesinden farklı olarak koyu market rafı, el veya ambalaj
    deseninden etkilenmez; yalnızca gerçek metin satırlarının üst kenar eğimini ölçer.
    """
    angles: list[float] = []
    weights: list[float] = []
    for line in lines:
        if line.confidence < min_accept or not line.poly or len(line.poly) != 4:
            continue
        p0, p1 = line.poly[0], line.poly[1]
        dx = float(p1[0] - p0[0])
        dy = float(p1[1] - p0[1])
        length = math.hypot(dx, dy)
        if length < 35.0:
            continue
        ang = math.degrees(math.atan2(dy, dx))
        if abs(ang) <= max_angle_deg:
            angles.append(ang)
            weights.append(length)

    if len(angles) < 2:
        return 0.0

    paired = sorted(zip(angles, weights), key=lambda item: item[0])
    half_weight = sum(w for _, w in paired) / 2.0
    acc = 0.0
    for ang, weight in paired:
        acc += weight
        if acc >= half_weight:
            return round(ang, 2)
    return round(paired[len(paired) // 2][0], 2)


def _crop_poly_straightened(
    source: np.ndarray,
    poly_pts: np.ndarray,
) -> np.ndarray | None:
    """4 köşeli eğik metin poligonunu perspektif dönüşümle yatay ve temiz bir şeride çevirir."""
    if source is None or source.size == 0 or poly_pts.shape != (4, 2):
        return None
    pts = poly_pts.astype(np.float32)
    w_top = float(np.linalg.norm(pts[1] - pts[0]))
    w_bot = float(np.linalg.norm(pts[2] - pts[3]))
    h_left = float(np.linalg.norm(pts[3] - pts[0]))
    h_right = float(np.linalg.norm(pts[2] - pts[1]))
    width = int(round(max(w_top, w_bot)))
    height = int(round(max(h_left, h_right)))
    if width < 12 or height < 6:
        return None

    # Harf kenarlarının kırpılmaması için poligonu hafifçe dışa genişlet
    pad_x = max(4.0, height * 0.24)
    pad_y = max(3.0, height * 0.16)
    center = pts.mean(axis=0)
    u_vec = pts[1] - pts[0]
    u_len = float(np.linalg.norm(u_vec)) or 1.0
    u_unit = u_vec / u_len
    v_vec = pts[3] - pts[0]
    v_len = float(np.linalg.norm(v_vec)) or 1.0
    v_unit = v_vec / v_len

    expanded = np.array(
        [
            pts[0] - u_unit * pad_x - v_unit * pad_y,
            pts[1] + u_unit * pad_x - v_unit * pad_y,
            pts[2] + u_unit * pad_x + v_unit * pad_y,
            pts[3] - u_unit * pad_x + v_unit * pad_y,
        ],
        dtype=np.float32,
    )
    sh, sw = source.shape[:2]
    expanded[:, 0] = np.clip(expanded[:, 0], 0, sw - 1)
    expanded[:, 1] = np.clip(expanded[:, 1], 0, sh - 1)

    dst_w = max(12, int(round(width + 2 * pad_x)))
    dst_h = max(6, int(round(height + 2 * pad_y)))
    dst = np.array(
        [[0, 0], [dst_w - 1, 0], [dst_w - 1, dst_h - 1], [0, dst_h - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(expanded, dst)
    warped = cv2.warpPerspective(
        source,
        matrix,
        (dst_w, dst_h),
        flags=cv2.INTER_CUBIC,
        borderMode=cv2.BORDER_REPLICATE,
    )
    return warped


def _refine_lines_high_res_and_split(
    orig_image: np.ndarray,
    prep: PreprocessingResult,
    lines: list[OcrLine],
    backend: OcrBackendProtocol,
    rules: OcrEvaluationThresholds,
    extra_deskew_deg: float = 0.0,
) -> tuple[list[OcrLine], int]:
    """Satır kırpıntılarını orijinal yüksek çözünürlükten ve uzun şeritleri bölerek yeniden tanır.

    - Orijinal fotoğraf 1600 px proxy'den büyükse (scale_factor < 0.90) ve perspektif
      dönüşümü yoksa satırları (deskew uygulanmış olsa bile ters dönüşüm + dt_polys ile)
      doğrudan ham kamera piksellerinden yatay şerit olarak kesip yeniden tanır.
    - En/boy oranı > 22 olan aşırı uzun satırları kelime boşluklarından bölerek
      tanıma modelinin 3200 px yatay sıkıştırma tavanını aşar.
    - Yalnızca satır bazında daha iyi sonuç çıkan satırları günceller.
    """
    recognize_fn = getattr(backend, "recognize_line_crops", None)
    if recognize_fn is None or not lines:
        return lines, 0

    can_map_orig = (
        0.0 < prep.scale_factor < 0.90
        and not prep.perspective_corrected
    )

    roi_off_x = prep.roi_box[0] if prep.roi_box is not None else 0
    roi_off_y = prep.roi_box[1] if prep.roi_box is not None else 0
    orig_h, orig_w = orig_image.shape[:2]
    prep_h, prep_w = prep.ocr_ready_bgr.shape[:2]
    if can_map_orig:
        if prep.roi_box is None and prep_w > 0 and prep_h > 0:
            inv_scale_x = orig_w / float(prep_w)
            inv_scale_y = orig_h / float(prep_h)
        else:
            inv_scale_x = 1.0 / prep.scale_factor
            inv_scale_y = 1.0 / prep.scale_factor
    else:
        inv_scale_x = 1.0
        inv_scale_y = 1.0

    # deskew uygulanmışsa koordinatları ham görüntüye geri haritalamak için ters dönüşüm matrisi
    total_deskew = prep.deskew_angle_deg + extra_deskew_deg
    inv_rot_mat: np.ndarray | None = None
    if can_map_orig and abs(total_deskew) >= 0.05:
        inv_rot_mat = cv2.getRotationMatrix2D(
            (prep_w / 2.0, prep_h / 2.0), -total_deskew, 1.0
        )

    candidate_indices: list[int] = []
    candidate_crops: list[np.ndarray] = []
    candidate_ratios: list[float] = []

    for idx, line in enumerate(lines):
        if (
            line.confidence < rules.min_accept_line_threshold
            or not line.box
            or len(line.box) < 4
        ):
            continue
        x1, y1, x2, y2 = line.box[:4]
        bw = max(1, x2 - x1)
        bh = max(1, y2 - y1)
        ratio = bw / float(bh)
        is_wide = ratio > 22.0

        if not can_map_orig and not is_wide:
            continue
        if can_map_orig and not is_wide and line.confidence >= 0.88:
            continue

        crop: np.ndarray | None = None
        if line.poly and len(line.poly) == 4:
            pts = np.asarray(line.poly, dtype=np.float32)
            if can_map_orig:
                if inv_rot_mat is not None:
                    ones = np.ones((4, 1), dtype=np.float32)
                    pts = (inv_rot_mat @ np.hstack([pts, ones]).T).T
                pts[:, 0] = (pts[:, 0] + roi_off_x) * inv_scale_x
                pts[:, 1] = (pts[:, 1] + roi_off_y) * inv_scale_y
                crop = _crop_poly_straightened(orig_image, pts)
            else:
                crop = _crop_poly_straightened(prep.ocr_ready_bgr, pts)

        if crop is None:
            if can_map_orig and inv_rot_mat is None:
                ox1 = int(round((x1 + roi_off_x) * inv_scale_x))
                oy1 = int(round((y1 + roi_off_y) * inv_scale_y))
                ox2 = int(round((x2 + roi_off_x) * inv_scale_x))
                oy2 = int(round((y2 + roi_off_y) * inv_scale_y))
                pad_y = max(4, int(round((oy2 - oy1) * 0.16)))
                pad_x = max(6, int(round((oy2 - oy1) * 0.28)))
                cx1 = max(0, ox1 - pad_x)
                cy1 = max(0, oy1 - pad_y)
                cx2 = min(orig_w, ox2 + pad_x)
                cy2 = min(orig_h, oy2 + pad_y)
                crop = orig_image[cy1:cy2, cx1:cx2]
            else:
                pad_y = max(2, int(round(bh * 0.16)))
                pad_x = max(4, int(round(bh * 0.25)))
                cx1 = max(0, x1 - pad_x)
                cy1 = max(0, y1 - pad_y)
                cx2 = min(prep_w, x2 + pad_x)
                cy2 = min(prep_h, y2 + pad_y)
                crop = prep.ocr_ready_bgr[cy1:cy2, cx1:cx2]

        if crop is None or crop.size == 0 or crop.shape[0] < 6 or crop.shape[1] < 12:
            continue

        candidate_indices.append(idx)
        candidate_crops.append(crop)
        candidate_ratios.append(ratio)

    if not candidate_crops:
        return lines, 0

    recognized = recognize_fn(candidate_crops, max_split_ratio=24.0)
    if not recognized or len(recognized) != len(candidate_indices):
        return lines, 0

    updated = list(lines)
    improved_count = 0
    for idx, ratio, (new_text, new_conf) in zip(
        candidate_indices, candidate_ratios, recognized
    ):
        if not new_text or new_conf < rules.min_accept_line_threshold:
            continue
        old_line = updated[idx]
        old_len = len(old_line.text.strip())
        new_len = len(new_text.strip())
        # Yüksek çözünürlüklü kırpıntıda küçük virgül/nokta düşüşü (ör. "1,1g" -> "11g") engelle
        if re.search(r"\d[.,]\d", old_line.text) and not re.search(r"\d[.,]\d", new_text):
            continue

        better_conf = (
            new_len >= old_len and new_conf > old_line.confidence + 0.015
        ) or (
            new_len >= max(1, int(old_len * 0.92))
            and new_conf > old_line.confidence + 0.06
        )
        better_wide_split = (
            ratio > 24.0
            and new_len >= int(old_len * 1.04)
            and new_conf >= old_line.confidence - 0.04
        )
        if better_conf or better_wide_split:
            updated[idx] = OcrLine(
                text=new_text,
                confidence=new_conf,
                box=old_line.box,
                poly=old_line.poly,
                is_uncertain=new_conf < rules.uncertain_line_threshold,
            )
            improved_count += 1

    return updated, improved_count


def _render_annotated_ocr_base64(
    image_bgr: np.ndarray | None,
    lines: list[OcrLine],
    max_long_side: int = 800,
) -> str | None:
    """OCR'ın okuduğu metin kutularını güven rengiyle görsel üzerine çizip JPEG base64 döner.

    Yeşil kutu: yüksek güven (>= 0.72), turuncu kutu: kontrol gerektirir (< 0.72).
    """
    if image_bgr is None or image_bgr.size == 0:
        return None
    boxed_lines = [
        line for line in lines if line.box and len(line.box) >= 4
    ]
    if not boxed_lines:
        return None

    canvas = (
        image_bgr.copy()
        if image_bgr.ndim == 3
        else cv2.cvtColor(image_bgr, cv2.COLOR_GRAY2BGR)
    )
    h, w = canvas.shape[:2]
    thickness = max(2, int(round(max(h, w) / 450.0)))
    font_scale = max(0.45, min(0.85, max(h, w) / 1400.0))

    for line in boxed_lines:
        assert line.box is not None
        x1 = max(0, min(w - 1, int(line.box[0])))
        y1 = max(0, min(h - 1, int(line.box[1])))
        x2 = max(0, min(w - 1, int(line.box[2])))
        y2 = max(0, min(h - 1, int(line.box[3])))
        if x2 <= x1 or y2 <= y1:
            continue
        # BGR: yüksek güven -> yeşil, belirsiz -> turuncu
        color = (0, 140, 255) if line.is_uncertain else (58, 168, 72)
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, thickness)
        pct = f"{int(round(line.confidence * 100))}%"
        label_y = max(14, y1 - 4)
        cv2.putText(
            canvas,
            pct,
            (x1, label_y),
            cv2.FONT_HERSHEY_SIMPLEX,
            font_scale,
            color,
            max(1, thickness - 1),
            cv2.LINE_AA,
        )

    long_side = max(h, w)
    if long_side > max_long_side:
        scale = max_long_side / float(long_side)
        canvas = cv2.resize(
            canvas,
            (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
            interpolation=cv2.INTER_AREA,
        )

    ok, encoded = cv2.imencode(".jpg", canvas, [int(cv2.IMWRITE_JPEG_QUALITY), 76])
    if not ok:
        return None
    return base64.b64encode(encoded.tobytes()).decode("ascii")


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

    annotated_b64 = _render_annotated_ocr_base64(preprocessing.ocr_ready_bgr, accepted)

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
        annotated_image_base64=annotated_b64,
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
    if primary_chars < rules.secondary_try_min_chars and prep.binary_image is not None:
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

    chosen_image = image
    chosen_prep = prep

    # Düz fotoğraflarda ek süre harcamadan, yalnızca düşük güvenli veya dikey kutulu
    # gerçek görüntülerde 90° döndürme adaylarını dene (yan çekilen etiketleri kurtarır).
    has_boxes = any(line.box and len(line.box) >= 4 for line in chosen_lines)
    was_vertical = _looks_vertically_oriented(
        chosen_lines, rules.min_accept_line_threshold
    )
    if has_boxes and chosen_chars >= rules.secondary_try_min_chars and (
        chosen_conf < rules.rotation_retry_confidence_threshold or was_vertical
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
            rot_is_vertical = _looks_vertically_oriented(
                rot_lines, rules.min_accept_line_threshold
            )
            vertical_recovered = (
                was_vertical
                and not rot_is_vertical
                and (
                    (rot_chars >= chosen_chars and rot_conf >= chosen_conf)
                    or (
                        rot_chars >= chosen_chars * 1.15
                        and rot_conf >= chosen_conf - 0.03
                    )
                )
            )
            if (
                (rot_conf > chosen_conf + 0.06 and rot_chars >= chosen_chars * 0.85)
                or (rot_chars > chosen_chars * 1.25 and rot_conf >= chosen_conf + 0.03)
                or vertical_recovered
            ):
                chosen_lines = rot_lines
                chosen_chars = rot_chars
                chosen_conf = rot_conf
                chosen_image = rotated_raw
                chosen_prep = rot_prep
                chosen_variant = f"{base_variant}_{rot_name}"
                was_vertical = rot_is_vertical

    # Metin poligonlarından (dt_polys) ölçülen gerçek satır eğimi belirginse (>= 1.5°),
    # arka plandan etkilenmeyen metin-tabanlı deskew ile 2. tur dene; yalnızca daha iyi
    # metin kapsamı/güveni sağlarsa kabul et.
    poly_deskew_applied_deg = 0.0
    poly_angle = estimate_text_polygon_angle(
        chosen_lines, min_accept=rules.min_accept_line_threshold
    )
    if (
        abs(poly_angle) >= 1.5
        and chosen_chars >= rules.secondary_try_min_chars
        and chosen_conf < 0.94
    ):
        ph, pw = chosen_prep.ocr_ready_bgr.shape[:2]
        rot_m = cv2.getRotationMatrix2D((pw / 2.0, ph / 2.0), poly_angle, 1.0)
        deskewed_bgr = cv2.warpAffine(
            chosen_prep.ocr_ready_bgr,
            rot_m,
            (pw, ph),
            flags=cv2.INTER_CUBIC,
            borderMode=cv2.BORDER_REPLICATE,
        )
        deskew_lines = backend.read_lines(
            deskewed_bgr,
            uncertain_threshold=rules.uncertain_line_threshold,
        )
        deskew_chars, deskew_conf = _score_candidate(
            deskew_lines, rules.min_accept_line_threshold
        )
        if (deskew_chars > chosen_chars * 1.04 and deskew_conf >= chosen_conf - 0.025) or (
            deskew_conf > chosen_conf + 0.02 and deskew_chars >= chosen_chars * 0.96
        ):
            chosen_lines = deskew_lines
            chosen_chars = deskew_chars
            chosen_conf = deskew_conf
            poly_deskew_applied_deg = poly_angle
            chosen_prep.ocr_ready_bgr = deskewed_bgr
            chosen_prep.applied_steps.append(f"poly_deskew({poly_angle}deg)")
            chosen_variant = f"{chosen_variant}_pdeskew"

    # İlk turda enhanced_gray seçildiyse ancak çok az metin okunduysa renkli
    # ham görüntüyü de güvenlik yedeği olarak dene (beyaz zeminli kırpıntıları korur).
    if (
        has_boxes
        and chosen_variant == "enhanced_gray"
        and chosen_chars < 220
        and chosen_prep._working_bgr is not None
        and chosen_prep._working_bgr.ndim == 3
    ):
        color_lines = backend.read_lines(
            chosen_prep._working_bgr,
            uncertain_threshold=rules.uncertain_line_threshold,
        )
        color_chars, color_conf = _score_candidate(
            color_lines, rules.min_accept_line_threshold
        )
        if (color_chars > chosen_chars * 1.20 and color_conf >= chosen_conf - 0.05) or (
            color_conf > chosen_conf + 0.04 and color_chars >= chosen_chars * 0.95
        ):
            chosen_lines = color_lines
            chosen_chars = color_chars
            chosen_conf = color_conf
            chosen_prep.ocr_ready_bgr = chosen_prep._working_bgr.copy()
            chosen_variant = "color_bgr_fallback"

    # Doğru yöne getirildikten sonra renkli okuma hâlâ düşük güvenli kaldıysa,
    # CLAHE + gürültü azaltma + keskinleştirme uygulanmış gri varyantla 2. deneme yap;
    # satır kaybetmemek için karakter sayısının korunmasını (>= %98) şart koş.
    if (
        chosen_variant.startswith("color_bgr")
        and chosen_chars >= rules.secondary_try_min_chars
        and chosen_conf < rules.gray_retry_confidence_threshold
    ):
        gray_bgr = cv2.cvtColor(chosen_prep.enhanced_gray, cv2.COLOR_GRAY2BGR)
        gray_lines = backend.read_lines(
            gray_bgr,
            uncertain_threshold=rules.uncertain_line_threshold,
        )
        gray_chars, gray_conf = _score_candidate(
            gray_lines, rules.min_accept_line_threshold
        )
        if (gray_conf > chosen_conf + 0.025 and gray_chars >= chosen_chars * 0.98) or (
            gray_chars > chosen_chars * 1.15 and gray_conf >= chosen_conf
        ):
            chosen_lines = gray_lines
            chosen_chars = gray_chars
            chosen_conf = gray_conf
            chosen_variant = f"{chosen_variant}_gray"

    # Yüksek çözünürlüklü ham kamera fotoğrafında metin küçük bir bölgedeyse,
    # o bölgeyi küçültülmemiş ham pikselden kırpıp 2. tur (Auto-Zoom) dene.
    zoom_crop = _crop_original_text_roi(
        chosen_image,
        chosen_prep,
        chosen_lines,
        rules.min_accept_line_threshold,
    )
    if zoom_crop is not None:
        base_cfg = preprocessing_config or PreprocessingConfig()
        zoom_cfg = PreprocessingConfig(
            enable_perspective_correction=False,
            enable_roi_crop=False,
            enable_deskew=base_cfg.enable_deskew,
            enable_illumination_normalization=base_cfg.enable_illumination_normalization,
            enable_denoising=base_cfg.enable_denoising,
            enable_clahe=base_cfg.enable_clahe,
            enable_sharpening=base_cfg.enable_sharpening,
            enable_adaptive_threshold=False,
            prefer_color_ocr=base_cfg.prefer_color_ocr,
            clahe_clip_limit=base_cfg.clahe_clip_limit,
        )
        zoom_prep = preprocess_label_image(zoom_crop, config=zoom_cfg)
        zoom_lines = backend.read_lines(
            zoom_prep.ocr_ready_bgr,
            uncertain_threshold=rules.uncertain_line_threshold,
        )
        zoom_chars, zoom_conf = _score_candidate(
            zoom_lines, rules.min_accept_line_threshold
        )
        if (zoom_conf > chosen_conf + 0.02 and zoom_chars >= chosen_chars * 0.90) or (
            zoom_chars > chosen_chars * 1.15 and zoom_conf >= chosen_conf
        ):
            chosen_lines = zoom_lines
            chosen_prep = zoom_prep
            chosen_variant = f"{chosen_variant}_zoom"

    # Yüksek çözünürlüklü ham fotoğrafta Auto-Zoom devreye girmediyse (metin kareyi
    # dolduruyor) ancak 1600 px tespit güveni hâlâ düşük kaldıysa (< 0.82), küçük/sıkışık
    # içindekiler satırlarını det aşamasında yakalamak için 2200 px tespiti dene.
    orig_long_side = max(chosen_image.shape[:2])
    if (
        not chosen_variant.endswith("_zoom")
        and orig_long_side >= 1900
        and chosen_chars >= rules.secondary_try_min_chars
        and chosen_conf < 0.82
    ):
        hd_img, _ = normalize_resolution(
            chosen_image, min_short_side=900, max_long_side=2200
        )
        hd_lines = backend.read_lines(
            hd_img,
            uncertain_threshold=rules.uncertain_line_threshold,
        )
        hd_chars, hd_conf = _score_candidate(
            hd_lines, rules.min_accept_line_threshold
        )
        if (hd_chars > chosen_chars * 1.08 and hd_conf >= chosen_conf - 0.02) or (
            hd_conf > chosen_conf + 0.025 and hd_chars >= chosen_chars * 0.96
        ):
            chosen_lines = hd_lines
            chosen_chars = hd_chars
            chosen_conf = hd_conf
            chosen_prep.ocr_ready_bgr = hd_img
            chosen_prep.applied_steps.append("high_res_det(2200px)")
            chosen_variant = f"{chosen_variant}_hd2200"

    # Tespit proxy'de kaldıysa ham yüksek çözünürlükten satır kırpıp yeniden tanı;
    # 220 karakterlik çok geniş satırları da kelime boşluklarından bölerek 3200 px tavanını aş.
    if not chosen_variant.endswith("_zoom") and not chosen_variant.endswith("_hd2200"):
        refined_lines, improved_count = _refine_lines_high_res_and_split(
            orig_image=chosen_image,
            prep=chosen_prep,
            lines=chosen_lines,
            backend=backend,
            rules=rules,
            extra_deskew_deg=poly_deskew_applied_deg,
        )
        if improved_count > 0:
            chosen_lines = refined_lines
            chosen_variant = f"{chosen_variant}_hires"

    return _filter_and_evaluate(
        lines=chosen_lines,
        thresholds=rules,
        preprocessing=chosen_prep,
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
