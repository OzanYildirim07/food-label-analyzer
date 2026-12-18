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

                lines.append(
                    OcrLine(
                        text=text,
                        confidence=round(confidence, 4),
                        box=box_list,
                        is_uncertain=confidence < uncertain_threshold,
                    )
                )

        return _sort_lines_reading_order(lines)
