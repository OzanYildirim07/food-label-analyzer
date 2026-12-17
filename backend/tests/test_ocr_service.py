"""OCR servisi, belirsizlik/hata yönetimi ve gerçek PaddleOCR doğrulama testleri."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from app.ocr import (
    OcrEvaluationThresholds,
    OcrLine,
    PaddleOcrEngine,
    extract_label_text_from_image,
    layout_lines_to_text,
)
from app.parser import parse_label_texts


class _StubOcrBackend:
    """Ön işleme ve belirsizlik akışını test etmek için sahte OCR motoru."""

    def __init__(self, responses: list[list[OcrLine]]) -> None:
        self._responses = responses
        self.calls = 0

    def read_lines(
        self,
        image: np.ndarray,
        uncertain_threshold: float = 0.72,
    ) -> list[OcrLine]:
        idx = min(self.calls, len(self._responses) - 1)
        self.calls += 1
        lines = self._responses[idx]
        return [
            OcrLine(
                text=line.text,
                confidence=line.confidence,
                box=line.box,
                is_uncertain=line.confidence < uncertain_threshold,
            )
            for line in lines
        ]


def _make_blank_label() -> np.ndarray:
    canvas = np.full((300, 600, 3), 240, dtype=np.uint8)
    cv2.putText(canvas, "TEST ETIKET", (60, 150), cv2.FONT_HERSHEY_SIMPLEX, 1.0, (20, 20, 20), 2)
    return canvas


def _create_turkish_label_image(angle_deg: float = 0.0) -> np.ndarray:
    """Türkçe karakterler içeren sentetik paketli gıda etiketi oluşturur."""
    width, height = 960, 420
    pil_img = Image.new("RGB", (width, height), color=(246, 245, 240))
    draw = ImageDraw.Draw(pil_img)

    font_candidates = [
        Path("C:/Windows/Fonts/arial.ttf"),
        Path("C:/Windows/Fonts/segoeui.ttf"),
    ]
    font_path = next((p for p in font_candidates if p.exists()), None)
    font = (
        ImageFont.truetype(str(font_path), 28)
        if font_path
        else ImageFont.load_default()
    )

    lines = [
        "İÇİNDEKİLER: Buğday unu, şeker, bitkisel yağ, tuz.",
        "Katkı maddeleri: E322 (soya lesitini), E330 (sitrik asit).",
        "BESİN DEĞERLERİ (100 g için): Enerji 450 kcal",
        "Yağ: 18 g  Doymuş yağ: 6.5 g  Karbonhidrat: 62 g  Şeker: 24 g",
    ]
    y = 45
    for line in lines:
        draw.text((40, y), line, fill=(20, 20, 20), font=font)
        y += 75

    bgr = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGB2BGR)
    if abs(angle_deg) > 0.01:
        matrix = cv2.getRotationMatrix2D((width / 2.0, height / 2.0), angle_deg, 1.0)
        bgr = cv2.warpAffine(
            bgr,
            matrix,
            (width, height),
            borderValue=(246, 245, 240),
        )
    return bgr


def test_unreadable_image_triggers_retake_without_fabricating_text() -> None:
    """Hiç metin okunamazsa sahte metin üretilmemeli ve yeniden çekim istenmelidir."""
    backend = _StubOcrBackend([[], []])
    result = extract_label_text_from_image(_make_blank_label(), ocr_backend=backend)

    assert result.status == "unreadable"
    assert result.raw_text == ""
    assert result.requires_retake is True
    assert result.requires_user_review is True
    assert len(result.ocr_warnings) > 0


def test_low_confidence_lines_are_flagged_for_user_review() -> None:
    """Belirsiz satırlar gizlenmemeli, kullanıcı doğrulaması için işaretlenmelidir."""
    backend = _StubOcrBackend(
        [
            [
                OcrLine(text="İÇİNDEKİLER: Buğday unu", confidence=0.95),
                OcrLine(text="Seker, E32?", confidence=0.61),
                OcrLine(text="###", confidence=0.20),
            ]
        ]
    )
    result = extract_label_text_from_image(_make_blank_label(), ocr_backend=backend)

    assert result.status == "needs_review"
    assert result.requires_user_review is True
    assert result.requires_retake is False
    assert result.discarded_low_confidence_count == 1
    assert len(result.uncertain_lines) == 1
    assert result.uncertain_lines[0].text == "Seker, E32?"


def test_adaptive_threshold_fallback_is_selected_when_primary_is_weak() -> None:
    """Ana aday yetersizse adaptif threshold adayı denenip daha iyi sonuç seçilmelidir."""
    backend = _StubOcrBackend(
        [
            [OcrLine(text="abc", confidence=0.45)],
            [
                OcrLine(text="İÇİNDEKİLER: Süt, şeker, kakao", confidence=0.91),
                OcrLine(text="Enerji: 520 kcal", confidence=0.93),
            ],
        ]
    )
    result = extract_label_text_from_image(
        _make_blank_label(),
        ocr_backend=backend,
        thresholds=OcrEvaluationThresholds(),
    )

    assert backend.calls == 2
    assert result.selected_variant == "adaptive_threshold"
    assert result.status == "ok"
    assert "Enerji: 520 kcal" in result.raw_text


def test_layout_lines_reconstructs_columns_and_pairs_table_rows() -> None:
    """Yan yana sütunlar birbirine karışmamalı; tablo etiketi ve değeri aynı satırda birleşmeli."""
    lines = [
        OcrLine(text="Içindekiler: Buğday unu, şeker, emülgatör (E322),", confidence=0.95, box=[73, 28, 745, 56]),
        OcrLine(text="joviacikolata", confidence=0.99, box=[1063, 21, 1204, 50]),
        OcrLine(text="www.joviacikolata.com", confidence=0.99, box=[893, 28, 1060, 49]),
        OcrLine(text="%20 organik süt tozu. %3 çilek.", confidence=0.95, box=[74, 47, 664, 75]),
        OcrLine(text="Enerji (kcal/kj)", confidence=0.94, box=[767, 82, 871, 106]),
        OcrLine(text="569/2384", confidence=0.99, box=[925, 85, 997, 107]),
        OcrLine(text="-Doymus yağ (g)", confidence=0.94, box=[769, 128, 885, 152]),
        OcrLine(text="23", confidence=0.99, box=[973, 131, 997, 153]),
        OcrLine(text="Alerjen uyarisi: Süt ürünteri icerir.", confidence=0.84, box=[72, 67, 740, 96]),
    ]

    text = layout_lines_to_text(lines)

    assert "Içindekiler: Buğday unu, şeker, emülgatör (E322)," in text
    assert "%20 organik süt tozu. %3 çilek." in text
    assert "Enerji (kcal/kj) 569/2384" in text
    assert "-Doymus yağ (g) 23" in text
    # Sağ sütun satırı içindekiler veya tablo satırına yapışmamalı
    ingredients_line = next(
        line for line in text.splitlines() if line.startswith("Içindekiler:")
    )
    assert "joviacikolata" not in ingredients_line
    assert "569/2384" not in ingredients_line

    parsed = parse_label_texts(combined_text=text)
    assert parsed.ingredients == [
        "Buğday unu",
        "şeker",
        "emülgatör (E322)",
        "%20 organik süt tozu",
        "%3 çilek",
    ]
    assert parsed.nutrition.energy_kcal is not None
    assert parsed.nutrition.energy_kcal.value == 569.0
    assert parsed.nutrition.saturated_fat_g is not None
    assert parsed.nutrition.saturated_fat_g.value == 23.0


def test_paddleocr_reads_tilted_turkish_synthetic_label() -> None:
    """Gerçek PaddleOCR motoru eğik sentetik Türkçe etiketi okuyabilmelidir."""
    label_img = _create_turkish_label_image(angle_deg=4.0)
    engine = PaddleOcrEngine(lang="tr")

    result = extract_label_text_from_image(label_img, ocr_backend=engine)

    assert result.status in ("ok", "needs_review")
    assert result.mean_confidence >= 0.70
    normalized_upper = result.raw_text.upper()
    assert "450" in normalized_upper
    assert "E322" in normalized_upper
    assert "E330" in normalized_upper
