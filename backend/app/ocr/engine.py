"""PaddleOCR sarmalayıcısı ve güvenli önbellek/yapılandırma yönetimi."""

from __future__ import annotations

import logging
import os
import tempfile
import threading
from pathlib import Path
from typing import Any, Protocol

import cv2
import numpy as np

from app.ocr.models import OcrEngineError, OcrLine

logger = logging.getLogger(__name__)


def _is_ascii_path(path: str) -> bool:
    """Paddle C++ inference motoru Windows'ta ASCII dışı yollarda hata verebilir."""
    try:
        path.encode("ascii")
        return True
    except UnicodeEncodeError:
        return False


def ensure_ascii_paddlex_cache() -> str:
    """PaddleX model önbellek dizinini ASCII güvenli bir konuma ayarlar."""
    existing = os.environ.get("PADDLE_PDX_CACHE_HOME")
    if existing and _is_ascii_path(existing):
        Path(existing).mkdir(parents=True, exist_ok=True)
        return existing

    candidates: list[Path] = []
    local_app_data = os.environ.get("LOCALAPPDATA")
    if local_app_data and _is_ascii_path(local_app_data):
        candidates.append(Path(local_app_data) / "FoodLabelAnalyzer" / "paddlex_cache")

    temp_dir = tempfile.gettempdir()
    if _is_ascii_path(temp_dir):
        candidates.append(Path(temp_dir) / "FoodLabelAnalyzer" / "paddlex_cache")

    for candidate in candidates:
        try:
            candidate.mkdir(parents=True, exist_ok=True)
            os.environ["PADDLE_PDX_CACHE_HOME"] = str(candidate)
            return str(candidate)
        except OSError:
            continue

    # Son çare olarak mevcut dizini koru
    fallback = str(Path.cwd() / ".paddlex_cache")
    os.environ.setdefault("PADDLE_PDX_CACHE_HOME", fallback)
    return os.environ["PADDLE_PDX_CACHE_HOME"]


class OcrBackendProtocol(Protocol):
    """Testlerde sahte/mock motor enjekte edebilmek için protokol."""

    def read_lines(
        self,
        image: np.ndarray,
        uncertain_threshold: float = 0.72,
    ) -> list[OcrLine]:
        """Görüntüden satır bazlı metin ve güven skorları döndürür."""


def split_long_line_on_word_gaps(
    line_crop: np.ndarray,
    max_ratio: float = 24.0,
) -> list[np.ndarray]:
    """Çok geniş (en/boy > max_ratio) metin satırlarını kelime boşluklarından böler.

    PaddleOCR tanıma modelinin 3200 px genişlik tavanında (48 px yükseklikte en/boy > 66)
    uzun satırları yatayda sıkıştırmasını ve karakter erimesini önler.
    """
    if line_crop is None or line_crop.size == 0:
        return []
    h, w = line_crop.shape[:2]
    if h < 6 or w / float(h) <= max_ratio:
        return [line_crop]

    gray = (
        cv2.cvtColor(line_crop, cv2.COLOR_BGR2GRAY)
        if line_crop.ndim == 3
        else line_crop
    )
    # Koyu zemin üzerinde açık renkli yazı varsa mürekkep profilini ters çevir
    ink = gray.astype(np.float32) if float(np.mean(gray)) < 115.0 else (255.0 - gray.astype(np.float32))
    col_profile = ink.mean(axis=0, keepdims=True)
    blur_k = max(3, (h // 5) | 1)
    smoothed = cv2.blur(col_profile, (blur_k, 1)).ravel()

    step = max(h * 8, int(round(h * max_ratio * 0.78)))
    cuts: list[int] = [0]
    target_x = step
    search_half = max(h, int(round(h * 1.4)))

    while target_x < w - max(h * 3, int(round(step * 0.35))):
        lo = max(cuts[-1] + h * 3, target_x - search_half)
        hi = min(w - h * 2, target_x + search_half)
        if hi <= lo:
            break
        cut_x = lo + int(np.argmin(smoothed[lo:hi]))
        cuts.append(cut_x)
        target_x = cut_x + step

    cuts.append(w)
    pieces: list[np.ndarray] = []
    for a, b in zip(cuts, cuts[1:]):
        x1 = max(0, a - 2)
        x2 = min(w, b + 2)
        if x2 - x1 >= max(8, h // 2):
            pieces.append(line_crop[:, x1:x2])
    return pieces or [line_crop]


def _sort_lines_reading_order(lines: list[OcrLine]) -> list[OcrLine]:
    """Satırları yukarıdan aşağıya, aynı satırdakileri soldan sağa sıralar."""
    def sort_key(line: OcrLine) -> tuple[int, int]:
        if not line.box or len(line.box) < 4:
            return (0, 0)
        x1, y1, _, y2 = line.box
        row_bucket = ((y1 + y2) // 2) // 12
        return (row_bucket, x1)

    return sorted(lines, key=sort_key)


class PaddleOcrEngine:
    """PaddleOCR 3.x tabanlı Türkçe etiket metin okuyucusu."""

    # Not: metin yönü sınıflandırıcısı (textline orientation) CPU'da çıkarımı
    # ~6 kat yavaşlatıyor (aynı görselde 54 sn -> 338 sn). Etiket fotoğrafları
    # genelde düz çekildiği için varsayılan olarak kapalı tutulur.
    def __init__(
        self,
        lang: str = "tr",
        enable_mkldnn: bool = False,
        enable_hpi: bool = False,
        cpu_threads: int | None = None,
        text_recognition_batch_size: int | None = None,
        disable_model_source_check: bool = True,
        det_model_name: str | None = None,
        rec_model_name: str | None = None,
        use_textline_orientation: bool = False,
        text_det_thresh: float = 0.30,
        text_det_box_thresh: float = 0.50,
    ) -> None:
        self.lang = lang
        self.enable_mkldnn = enable_mkldnn
        self.enable_hpi = enable_hpi
        self.cpu_threads = cpu_threads
        self.text_recognition_batch_size = text_recognition_batch_size
        self.disable_model_source_check = disable_model_source_check
        self.det_model_name = det_model_name
        self.rec_model_name = rec_model_name
        self.use_textline_orientation = use_textline_orientation
        self.text_det_thresh = text_det_thresh
        self.text_det_box_thresh = text_det_box_thresh
        self._ocr: Any | None = None
        self._lock = threading.Lock()

    def _get_client(self) -> Any:
        if self._ocr is not None:
            return self._ocr

        ensure_ascii_paddlex_cache()
        if self.disable_model_source_check:
            os.environ.setdefault("PADDLE_PDX_DISABLE_MODEL_SOURCE_CHECK", "True")

        base_kwargs: dict[str, Any] = {
            "lang": self.lang,
            "enable_mkldnn": self.enable_mkldnn,
            "use_doc_orientation_classify": False,
            "use_doc_unwarping": False,
            "use_textline_orientation": self.use_textline_orientation,
            "text_det_thresh": self.text_det_thresh,
            "text_det_box_thresh": self.text_det_box_thresh,
        }
        if self.det_model_name and self.rec_model_name:
            base_kwargs["text_detection_model_name"] = self.det_model_name
            base_kwargs["text_recognition_model_name"] = self.rec_model_name
        if self.cpu_threads is not None and self.cpu_threads > 0:
            base_kwargs["cpu_threads"] = self.cpu_threads
        if (
            self.text_recognition_batch_size is not None
            and self.text_recognition_batch_size > 0
        ):
            base_kwargs["text_recognition_batch_size"] = (
                self.text_recognition_batch_size
            )

        try:
            from paddleocr import PaddleOCR

            if self.enable_hpi:
                try:
                    self._ocr = PaddleOCR(**base_kwargs, enable_hpi=True)
                    return self._ocr
                except Exception as exc:
                    logger.warning(
                        "PaddleOCR HPI hızlandırması başlatılamadı; standart motora geçiliyor: %s",
                        exc,
                    )

            self._ocr = PaddleOCR(**base_kwargs)
        except Exception as exc:  # pragma: no cover - ortam/model hatası
            raise OcrEngineError(
                f"PaddleOCR başlatılamadı: {exc}"
            ) from exc

        return self._ocr

    def read_lines(
        self,
        image: np.ndarray,
        uncertain_threshold: float = 0.72,
    ) -> list[OcrLine]:
        """BGR veya gri OpenCV görüntüsünden metin satırlarını okur."""
        if image is None or image.size == 0:
            raise ValueError("OCR için boş görüntü verilemez.")

        bgr_image = (
            cv2.cvtColor(image, cv2.COLOR_GRAY2BGR)
            if image.ndim == 2
            else image
        )

        # PaddleOCR çıkarımı CPU üzerinde ağır ve eşzamanlı çağrılara duyarlıdır;
        # paylaşılan motor örneğini istekler arasında sıraya al.
        with self._lock:
            client = self._get_client()
            try:
                predictions = client.predict(bgr_image)
            except Exception as exc:  # pragma: no cover - runtime inference hatası
                raise OcrEngineError(
                    f"OCR metin çıkarımı sırasında hata oluştu: {exc}"
                ) from exc

        lines: list[OcrLine] = []
        for page in predictions or []:
            texts = page.get("rec_texts") or []
            scores = page.get("rec_scores") or []
            boxes = page.get("rec_boxes")
            polys = page.get("dt_polys")

            for idx, raw_text in enumerate(texts):
                text = str(raw_text).strip()
                if not text:
                    continue

                confidence = (
                    float(scores[idx]) if idx < len(scores) else 0.0
                )
                box_list: list[int] | None = None
                if boxes is not None and idx < len(boxes):
                    box_list = [int(v) for v in boxes[idx]]

                poly_list: list[list[int]] | None = None
                if polys is not None and idx < len(polys):
                    raw_poly = np.asarray(polys[idx])
                    if raw_poly.shape == (4, 2):
                        poly_list = [
                            [int(round(float(pt[0]))), int(round(float(pt[1])))]
                            for pt in raw_poly
                        ]

                lines.append(
                    OcrLine(
                        text=text,
                        confidence=round(confidence, 4),
                        box=box_list,
                        poly=poly_list,
                        is_uncertain=confidence < uncertain_threshold,
                    )
                )

        return _sort_lines_reading_order(lines)

    def _get_text_rec_model(self) -> Any | None:
        """Yüklü PaddleOCR örneğinin içindeki text_rec_model'i ek bellek harcamadan döner."""
        client = self._get_client()
        paddlex_pipe = getattr(client, "paddlex_pipeline", None)
        if paddlex_pipe is None:
            return None
        inner = getattr(paddlex_pipe, "_pipeline", paddlex_pipe)
        return getattr(inner, "text_rec_model", None)

    def recognize_line_crops(
        self,
        crops: list[np.ndarray],
        max_split_ratio: float = 24.0,
    ) -> list[tuple[str, float]] | None:
        """Satır kırpıntılarını (gerekiyorsa kelime boşluklarından bölerek) toplu tanır.

        Orijinal yüksek çözünürlüklü pikselden kesilmiş satırları mevcut text_rec_model
        üzerinden geçirir; uzun şeritlerin 3200 px tavanında sıkışmasını engeller.
        """
        if not crops:
            return []

        with self._lock:
            rec_model = self._get_text_rec_model()
            if rec_model is None:
                return None

            pieces: list[np.ndarray] = []
            piece_owners: list[int] = []
            for crop_idx, crop in enumerate(crops):
                if crop is None or crop.size == 0:
                    continue
                bgr_crop = (
                    cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
                    if crop.ndim == 2
                    else crop
                )
                sub_pieces = split_long_line_on_word_gaps(
                    bgr_crop, max_ratio=max_split_ratio
                )
                for piece in sub_pieces:
                    pieces.append(piece)
                    piece_owners.append(crop_idx)

            if not pieces:
                return [("", 0.0) for _ in crops]

            # Batch verimliliği için parçaları en/boy oranına göre sırala
            order = sorted(
                range(len(pieces)),
                key=lambda i: pieces[i].shape[1] / float(max(1, pieces[i].shape[0])),
            )
            sorted_pieces = [pieces[i] for i in order]

            try:
                raw_results = list(rec_model(sorted_pieces))
            except Exception as exc:
                logger.warning("Yüksek çözünürlüklü toplu satır tanıma başarısız: %s", exc)
                return None

        grouped: list[list[tuple[int, str, float]]] = [[] for _ in crops]
        for sorted_pos, res in enumerate(raw_results):
            orig_piece_idx = order[sorted_pos]
            owner = piece_owners[orig_piece_idx]
            text = str(res.get("rec_text", "")).strip()
            score = float(res.get("rec_score", 0.0))
            if text:
                grouped[owner].append((orig_piece_idx, text, score))

        output: list[tuple[str, float]] = []
        for items in grouped:
            if not items:
                output.append(("", 0.0))
                continue
            items.sort(key=lambda item: item[0])
            joined_text = " ".join(text for _, text, _ in items)
            total_weight = sum(max(1, len(text)) for _, text, _ in items)
            weighted_conf = (
                sum(score * max(1, len(text)) for _, text, score in items)
                / float(total_weight)
            )
            output.append((joined_text, round(weighted_conf, 4)))

        return output
