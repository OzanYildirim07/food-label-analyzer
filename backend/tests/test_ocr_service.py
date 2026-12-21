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


def test_too_little_meaningful_text_triggers_retake_instead_of_ok() -> None:
    """Az sayıda anlamlı karakter (ör. 'Not:50') yeterli etiket metni sayılmamalıdır."""
    backend = _StubOcrBackend(
        [[OcrLine(text="Not:50", confidence=0.98)]]
    )
    result = extract_label_text_from_image(_make_blank_label(), ocr_backend=backend)

    assert result.status == "unreadable"
    assert result.requires_retake is True
    assert result.requires_user_review is True
    assert any("anlamlı metin" in warning for warning in result.ocr_warnings)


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


def test_layout_aligns_skewed_table_rows_and_keeps_tilted_lines_separate() -> None:
    """Eğik tabloda etiket-değer sırası korunmalı, eğik uzun satırlar birleşmemelidir."""
    lines = [
        OcrLine(
            text="Ingredients: Corn, vegetable oil (palm olein oil),",
            confidence=0.93,
            box=[1050, 1089, 1537, 1141],
        ),
        OcrLine(
            text="cheese seasoning (%8) (flavouring, salt",
            confidence=0.94,
            box=[1050, 1115, 1522, 1161],
        ),
        OcrLine(
            text="ENERJI VE BESIN ÖGELERI (100g için)",
            confidence=0.92,
            box=[1070, 1389, 1438, 1448],
        ),
        OcrLine(
            text="ENERGY AND NUTRITIONAL FACTS (for 100 g)",
            confidence=0.95,
            box=[1073, 1415, 1501, 1487],
        ),
        OcrLine(
            text="481,1 (kcal) 2010,6 (kJ)",
            confidence=0.97,
            box=[1340, 1456, 1539, 1503],
        ),
        OcrLine(
            text="Enerji Değeri/Energy Value",
            confidence=0.97,
            box=[1072, 1475, 1313, 1529],
        ),
    ]
    table_rows = [
        ("Yağ/Fat", [1068, 1523, 1158, 1567], "20,6g", [1419, 1498, 1482, 1532]),
        (
            "- Doymuş Yağ/Saturated Fat",
            [1077, 1546, 1343, 1605],
            "9,0g",
            [1431, 1536, 1483, 1571],
        ),
        ("*Trans Yağ/Trans Fat", [1082, 1590, 1297, 1642], "0g", [1441, 1573, 1479, 1609]),
        (
            "Karbonhidrat/Carbohydrate",
            [1079, 1624, 1349, 1681],
            "69,1g",
            [1430, 1609, 1487, 1643],
        ),
        ("-Seker/Sugar", [1083, 1674, 1230, 1725], "0,6g", [1434, 1643, 1487, 1682]),
        ("Lif/Fiber", [1081, 1717, 1184, 1758], "3,9g", [1442, 1681, 1496, 1721]),
        ("Protein/Protein", [1083, 1747, 1250, 1796], "6,7g", [1450, 1720, 1501, 1760]),
        ("Tuz/Salt", [1084, 1790, 1182, 1832], "1/", [1462, 1766, 1488, 1794]),
    ]
    for label, label_box, value, value_box in table_rows:
        lines.append(OcrLine(text=label, confidence=0.98, box=label_box))
        lines.append(OcrLine(text=value, confidence=0.99, box=value_box))

    text = layout_lines_to_text(lines)
    output_lines = text.splitlines()

    assert "Enerji Değeri/Energy Value 481,1 (kcal) 2010,6 (kJ)" in output_lines
    assert "Yağ/Fat 20,6g" in output_lines
    assert "- Doymuş Yağ/Saturated Fat 9,0g" in output_lines
    assert "Karbonhidrat/Carbohydrate 69,1g" in output_lines
    assert "-Seker/Sugar 0,6g" in output_lines
    assert "Lif/Fiber 3,9g" in output_lines
    assert "Protein/Protein 6,7g" in output_lines
    assert "Tuz/Salt 1/" in output_lines
    assert any(line.startswith("Ingredients: Corn") for line in output_lines)
    assert not any(
        "Ingredients:" in line and "cheese seasoning" in line for line in output_lines
    )

    parsed = parse_label_texts(combined_text=text)
    n = parsed.nutrition
    assert n.reference_basis == "per_100g"
    assert n.energy_kcal is not None and n.energy_kcal.value == 481.1
    assert n.energy_kj is not None and n.energy_kj.value == 2010.6
    assert n.fat_g is not None and n.fat_g.value == 20.6
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 9.0
    assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 69.1
    assert n.sugar_g is not None and n.sugar_g.value == 0.6
    assert n.fiber_g is not None and n.fiber_g.value == 3.9
    assert n.protein_g is not None and n.protein_g.value == 6.7
    assert n.salt_g is None
    assert parsed.ingredients[:2] == ["Corn", "vegetable oil (palm olein oil)"]


def test_layout_lines_keeps_inline_continuation_word_on_same_line() -> None:
    """Satır sonuna ayrı kutu olarak düşen devam kelimesi ayrı sütun sanılmamalıdır."""
    lines = [
        OcrLine(
            text="dekile Homojenize ve pastörize",
            confidence=0.95,
            box=[120, 140, 620, 175],
        ),
        OcrLine(
            text="Inek sütü, içme suyu,",
            confidence=0.96,
            box=[122, 182, 490, 216],
        ),
        OcrLine(
            text="yoğurt",
            confidence=0.97,
            box=[505, 183, 615, 217],
        ),
        OcrLine(
            text="kültürü, sofra tuzu",
            confidence=0.96,
            box=[121, 222, 430, 256],
        ),
        OcrLine(
            text="Ambalajdaki son tüketim",
            confidence=0.95,
            box=[120, 265, 510, 298],
        ),
        OcrLine(
            text="tarihine",
            confidence=0.96,
            box=[525, 266, 635, 298],
        ),
    ]

    text = layout_lines_to_text(lines)
    output_lines = text.splitlines()

    assert "Inek sütü, içme suyu, yoğurt" in output_lines
    assert "Ambalajdaki son tüketim tarihine" in output_lines
    parsed = parse_label_texts(combined_text=text)
    assert parsed.ingredients == [
        "Homojenize ve pastörize İnek sütü",
        "içme suyu",
        "yoğurt kültürü",
        "sofra tuzu",
    ]


def test_layout_lines_does_not_merge_right_column_text_into_numeric_table_cell() -> None:
    """Sayısal tablo değeri sağındaki başka bir sütun metniyle birleşmemelidir."""
    lines = [
        OcrLine(text="-Doymus yağ (o)", confidence=0.95, box=[769, 128, 885, 152]),
        OcrLine(text="23", confidence=0.99, box=[973, 131, 997, 153]),
        OcrLine(text="5262 sayili Kanun", confidence=0.95, box=[1010, 130, 1210, 154]),
    ]

    text = layout_lines_to_text(lines)
    assert "-Doymus yağ (o) 23" in text.splitlines()
    assert "5262 sayili Kanun" in text.splitlines()


def test_rotation_retry_recovers_sideways_low_confidence_label() -> None:
    """Düşük güvenli kutulu OCR çıktısında 90 derece döndürme daha iyi sonucu seçmelidir."""
    backend = _StubOcrBackend(
        [
            [
                OcrLine(
                    text="bozuk dikey okuma metni",
                    confidence=0.62,
                    box=[10, 10, 30, 180],
                )
            ],
            [
                OcrLine(
                    text="İÇİNDEKİLER: Şeker, kakao yağı, süt tozu",
                    confidence=0.91,
                    box=[20, 40, 420, 72],
                )
            ],
            [
                OcrLine(
                    text="x",
                    confidence=0.40,
                    box=[10, 10, 20, 20],
                )
            ],
        ]
    )
    result = extract_label_text_from_image(_make_blank_label(), ocr_backend=backend)

    assert result.selected_variant.endswith("_ccw90")
    assert result.mean_confidence >= 0.90
    assert "kakao yağı" in result.raw_text


def test_split_long_line_on_word_gaps_splits_ultra_wide_strips() -> None:
    """En/boy oranı > 24 olan aşırı geniş metin şeritleri kelime boşluklarından bölünmelidir."""
    from app.ocr.engine import split_long_line_on_word_gaps

    # Normal satır (300x30 -> oran 10) bölünmemelidir
    normal = np.full((30, 300, 3), 255, dtype=np.uint8)
    assert len(split_long_line_on_word_gaps(normal, max_ratio=24.0)) == 1

    # Aşırı geniş satır (30x1600 -> oran 53.3) beyaz boşluklardan bölünmelidir
    wide = np.full((30, 1600, 3), 255, dtype=np.uint8)
    for x in range(20, 1560, 120):
        cv2.rectangle(wide, (x, 5), (x + 85, 25), (20, 20, 20), -1)
    pieces = split_long_line_on_word_gaps(wide, max_ratio=24.0)
    assert len(pieces) >= 2
    assert all(p.shape[0] == 30 and p.shape[1] > 50 for p in pieces)


def test_layout_preserves_table_alignment_with_truncated_kj_unit() -> None:
    """Enerji çiftinde kJ son harfi düşse bile ('2010,6(k)') tablo satırları kaymamalıdır."""
    lines = [
        OcrLine(text="Enerji Değeri/Energy Value", confidence=0.98, box=[50, 100, 320, 132]),
        OcrLine(text="Yağ/Fat", confidence=0.98, box=[50, 136, 170, 166]),
        OcrLine(text="Tuz/Salt", confidence=0.98, box=[50, 170, 170, 200]),
        OcrLine(text="481,1 (kcal) 2010,6(k)", confidence=0.95, box=[420, 92, 620, 122]),
        OcrLine(text="20,6g", confidence=0.95, box=[420, 118, 490, 146]),
        OcrLine(text="1,1g", confidence=0.95, box=[420, 152, 490, 180]),
    ]
    text = layout_lines_to_text(lines)
    assert "Enerji Değeri/Energy Value 481,1 (kcal) 2010,6(k)" in text
    assert "Yağ/Fat 20,6g" in text
    assert "Tuz/Salt 1,1g" in text


def test_layout_handles_indented_subrows_and_ignores_distant_codes() -> None:
    """Girintili alt satırlar ('Doymuş Yağ', 'Şekerler') ve üstteki ürün/telefon kodları ana değerleri koparmamalıdır."""
    lines = [
        # Ambalaj üstündeki uzak ürün kodu ve telefon numarası (sağ sütunla aynı x)
        OcrLine(text="4002", confidence=0.98, box=[880, 120, 940, 148]),
        OcrLine(text="08002618888", confidence=0.98, box=[860, 420, 980, 448]),
        # Besin tablosu ana satırları (x1=400)
        OcrLine(text="Yağ/Fat", confidence=0.98, box=[400, 900, 520, 928]),
        OcrLine(text="Karbonhidrat/Carbohydrate", confidence=0.98, box=[400, 990, 680, 1018]),
        OcrLine(text="Lif/Fibre", confidence=0.98, box=[400, 1050, 520, 1078]),
        OcrLine(text="Protein", confidence=0.98, box=[400, 1080, 510, 1108]),
        OcrLine(text="Tuz/Salt", confidence=0.98, box=[400, 1110, 520, 1138]),
        # Girintili alt satırlar (x1=460, değerleri zaten kendi satırında)
        OcrLine(text="Doymuş Yağ / of which saturates 16.4g", confidence=0.97, box=[460, 930, 820, 958]),
        OcrLine(text="Trans Yağ / of which trans 0.0g", confidence=0.97, box=[460, 960, 780, 988]),
        OcrLine(text="Şekerler / of which sugars 34.1g", confidence=0.97, box=[460, 1020, 810, 1048]),
        # Ana satırların sağ sütun değerleri (x1=880)
        OcrLine(text="23.0g", confidence=0.99, box=[880, 900, 950, 928]),
        OcrLine(text="59.1g", confidence=0.99, box=[880, 990, 950, 1018]),
        OcrLine(text="4.4g", confidence=0.99, box=[880, 1050, 950, 1078]),
        OcrLine(text="9.0g", confidence=0.99, box=[880, 1080, 950, 1108]),
        OcrLine(text="0.6g", confidence=0.99, box=[880, 1110, 950, 1138]),
    ]
    text = layout_lines_to_text(lines)
    assert "Yağ/Fat 23.0g" in text
    assert "Karbonhidrat/Carbohydrate 59.1g" in text
    assert "Lif/Fibre 4.4g" in text
    assert "Protein 9.0g" in text
    assert "Tuz/Salt 0.6g" in text
    assert "Yağ/Fat 4002" not in text
    assert "Yağ/Fat 08002618888" not in text


def test_layout_merges_centered_numeric_column_and_keeps_tilted_ingredients_inline() -> None:
    """Ortalanmış sayısal sütun ('2380/571', '35,9', '53') bölünmemeli; virgüllü içindekiler devamı yapışmalıdır."""
    nut_lines = [
        OcrLine(text="Enerji", confidence=0.99, box=[190, 840, 280, 875]),
        OcrLine(text="Yağ", confidence=0.99, box=[188, 874, 246, 910]),
        OcrLine(text="-Doymuş yağ", confidence=0.99, box=[207, 905, 410, 948]),
        OcrLine(text="Karbonhidrat", confidence=0.99, box=[185, 953, 384, 998]),
        OcrLine(text="2380/571", confidence=0.99, box=[684, 812, 830, 849]),
        OcrLine(text="35,9", confidence=0.99, box=[732, 845, 805, 886]),
        OcrLine(text="16,8", confidence=0.99, box=[737, 883, 810, 923]),
        OcrLine(text="53", confidence=0.99, box=[749, 931, 797, 970]),
    ]
    nut_text = layout_lines_to_text(nut_lines)
    assert "Enerji 2380/571" in nut_text
    assert "Yağ 35,9" in nut_text
    assert "-Doymuş yağ 16,8" in nut_text
    assert "Karbonhidrat 53" in nut_text

    # Sağ devam kutusunda "yağ" kelimesi geçse bile uzun virgüllü içindekiler satırı tablo etiketi sayılmamalı
    ing_lines = [
        OcrLine(text="İçindekiler: şeker,", confidence=0.95, box=[36, 160, 210, 225]),
        OcrLine(
            text="bitkisel yağ (palm), buğday unu, tam yağlı süttozu, fındık",
            confidence=0.80,
            box=[190, 142, 1130, 200],
        ),
        OcrLine(text="Dış Ticaret A.Ş.,", confidence=0.95, box=[47, 299, 172, 351]),
        OcrLine(text="Balmumcu Mah. Sokak No:27", confidence=0.85, box=[159, 290, 900, 345]),
    ]
    ing_text = layout_lines_to_text(ing_lines)
    assert "İçindekiler: şeker, bitkisel yağ (palm), buğday unu" in ing_text
    assert ing_text.index("buğday unu") < ing_text.index("Dış Ticaret")


def test_estimate_text_polygon_angle_uses_weighted_median() -> None:
    """dt_polys ağırlıklı medyan açısı aykırı kısa kutulardan etkilenmeden gerçek satır açısını vermelidir."""
    from app.ocr.service import estimate_text_polygon_angle

    # Uzun satırlar yaklaşık -3° eğimli, tek bir kısa aykırı kutu +12° eğimli
    lines = [
        OcrLine(
            text="Uzun icindekiler satiri bir",
            confidence=0.90,
            poly=[[100, 200], [700, 168], [700, 198], [100, 230]],
        ),
        OcrLine(
            text="Uzun icindekiler satiri iki",
            confidence=0.88,
            poly=[[100, 240], [700, 209], [700, 239], [100, 270]],
        ),
        OcrLine(
            text="Kisa",
            confidence=0.85,
            poly=[[50, 50], [100, 61], [100, 81], [50, 70]],
        ),
    ]
    ang = estimate_text_polygon_angle(lines)
    assert -3.5 <= ang <= -2.5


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
