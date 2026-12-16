"""Örnek ürün etiket fotoğrafları üzerinde ön işleme ve OCR deneme betiği."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

# backend/ kökünü import yoluna ekle
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.ocr import PaddleOcrEngine, extract_label_text_from_bytes  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Etiket fotoğrafı üzerinde OpenCV ön işleme + PaddleOCR çalıştırır."
    )
    parser.add_argument("image_path", type=Path, help="Etiket fotoğrafı yolu")
    args = parser.parse_args()

    if not args.image_path.is_file():
        print(f"Hata: Dosya bulunamadı: {args.image_path}", file=sys.stderr)
        return 1

    engine = PaddleOcrEngine(lang="tr")
    result = extract_label_text_from_bytes(
        args.image_path.read_bytes(),
        ocr_backend=engine,
    )

    output = {
        "status": result.status,
        "mean_confidence": result.mean_confidence,
        "selected_variant": result.selected_variant,
        "requires_retake": result.requires_retake,
        "requires_user_review": result.requires_user_review,
        "applied_preprocessing_steps": result.applied_preprocessing_steps,
        "quality_warnings": result.quality_warnings,
        "ocr_warnings": result.ocr_warnings,
        "uncertain_lines": [
            {"text": line.text, "confidence": line.confidence}
            for line in result.uncertain_lines
        ],
        "raw_text": result.raw_text,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
