"""OCR etiket metni temizleme ve Türkçe eşleştirme yardımcıları."""

from __future__ import annotations

import re

_FOLD_MAP = str.maketrans(
    {
        "ç": "c",
        "Ç": "c",
        "ğ": "g",
        "Ğ": "g",
        "ı": "i",
        "İ": "i",
        "I": "i",
        "ö": "o",
        "Ö": "o",
        "ş": "s",
        "Ş": "s",
        "ü": "u",
        "Ü": "u",
        # PaddleOCR denemelerinde gözlemlenen olası diakritik sapmalar
        "č": "g",
        "Č": "g",
        "ć": "c",
        "Ć": "c",
        # Latin aksanlarının OCR'da Türkçe harf yerine okunması olasılığı
        "á": "a",
        "Á": "a",
        "à": "a",
        "â": "a",
        "é": "e",
        "É": "e",
        "è": "e",
        "ê": "e",
        "í": "i",
        "Í": "i",
        "î": "i",
        "ó": "o",
        "Ó": "o",
        "ô": "o",
        "ú": "u",
        "Ú": "u",
        "û": "u",
        "ñ": "n",
        "Ñ": "n",
    }
)


def fold_turkish(text: str) -> str:
    """Anahtar kelime eşleştirmesi için metni küçük harfli ASCII eşdeğerine indirger."""
    return text.translate(_FOLD_MAP).lower()


def clean_ocr_text(text: str) -> str:
    """Satır sonu tirelemelerini ve fazla boşlukları temizler, satır yapısını korur."""
    if not text:
        return ""

    # Satır sonundaki kelime bölme tirelerini birleştir (ör. "buğ-\nday" -> "buğday")
    normalized = re.sub(r"([A-Za-zÇĞİÖŞÜçğıöşü])-\s*\n\s*([A-Za-zÇĞİÖŞÜçğıöşü])", r"\1\2", text)
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in normalized.splitlines()]
    return "\n".join(line for line in lines if line)


def parse_number_token(token: str) -> float | None:
    """Türkçe virgüllü veya noktalı sayı metnini float değere çevirir."""
    cleaned = token.strip().replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return None
