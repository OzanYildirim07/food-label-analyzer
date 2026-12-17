"""İçindekiler listesi, alerjen ve katkı maddesi (E-kodu) ayrıştırıcısı."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.parser.normalizer import clean_ocr_text, fold_turkish
from app.schemas.label import AdditiveMention

_INGREDIENT_HEADERS = (
    "icindekiler",
    "bilesenler",
    "ingredients",
)

_SECTION_STOP_MARKERS = (
    "besin degerleri",
    "besin ogeleri",
    "enerji ve besin",
    "nutrition",
    "alerjen",
    "iz miktarda",
    "saklama kosul",
    "muhafaza",
    "tuketim",
    "net miktar",
    "net agirlik",
    "mensei",
    "uretici",
    "tavsiye edilen",
    "parti no",
)

_E_CODE_PATTERN = re.compile(
    r"\bE[\s\-]?([1-9]\d{2,3}[a-zA-Z]?)\b(?!\s*(?:g|gr|mg|ml|kcal|kj)\b)",
    re.IGNORECASE,
)


@dataclass(slots=True)
class IngredientsParseResult:
    """İçindekiler ayrıştırma çıktısı."""

    ingredients_raw: str | None
    ingredients: list[str]
    allergens: list[str]
    additives: list[AdditiveMention]
    warnings: list[str]


def _extract_section_after_header(text: str) -> str | None:
    """'İçindekiler:' başlığından sonraki ilgili bloğu sonraki bölüm başlığına kadar alır."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return None

    lines = cleaned.splitlines()
    collected: list[str] = []
    started = False

    for line in lines:
        folded = fold_turkish(line)

        if not started:
            for header in _INGREDIENT_HEADERS:
                idx = folded.find(header)
                if idx != -1:
                    started = True
                    # Aynı satırda başlıktan sonrasını al (":" veya boşluk temizle)
                    after = line[idx + len(header) :].lstrip(" :.-")
                    if after:
                        collected.append(after)
                    break
            continue

        if any(folded.startswith(stop) or f"{stop}:" in folded for stop in _SECTION_STOP_MARKERS):
            break
        collected.append(line)

    if not started:
        return None

    raw_block = " ".join(collected).strip()
    # Sondaki tek noktayı temizle
    return raw_block.rstrip(".") if raw_block else None


def _is_sentence_break(raw_block: str, idx: int) -> bool:
    """Nokta sonrası yeni cümle başlıyorsa (büyük harf, % veya rakam) sınır sayar."""
    if raw_block[idx] != ".":
        return False
    if idx > 0 and raw_block[idx - 1].isdigit():
        return False
    if idx + 1 >= len(raw_block) or not raw_block[idx + 1].isspace():
        return False
    next_idx = idx + 1
    while next_idx < len(raw_block) and raw_block[next_idx].isspace():
        next_idx += 1
    if next_idx >= len(raw_block):
        return False
    next_char = raw_block[next_idx]
    return next_char.isupper() or next_char == "%" or next_char.isdigit()


def split_ingredients_respecting_parens(raw_block: str) -> list[str]:
    """Parantez içindeki alt bileşenleri bölmeden virgül/noktalı virgüle göre ayırır.

    OCR bazı virgülleri kaçırdığında cümle sonu noktaları ("... çilek. %3 ...")
    veya ardışık "organik" niteleyicileri de yeni madde sınırı kabul edilir.
    """
    if not raw_block:
        return []

    items: list[str] = []
    current: list[str] = []
    depth = 0

    for idx, char in enumerate(raw_block):
        if char in "([":
            depth += 1
            current.append(char)
        elif char in ")]":
            depth = max(0, depth - 1)
            current.append(char)
        elif depth == 0 and (
            char in (",", ";") or _is_sentence_break(raw_block, idx)
        ):
            candidate = "".join(current).strip(" .")
            if candidate:
                items.append(candidate)
            current = []
        else:
            current.append(char)

    tail = "".join(current).strip(" .")
    if tail:
        items.append(tail)

    expanded: list[str] = []
    for item in items:
        expanded.extend(_split_repeated_organic(item))
    return expanded


def _split_repeated_organic(item: str) -> list[str]:
    """Virgülü kaçmış "organik X organik Y" ifadesini iki maddeye ayırır."""
    starts = [
        match.start()
        for match in re.finditer(r"(?i)(?<!\S)organik(?=\s)", item)
        if match.start() == 0 or item[match.start() - 1].isspace()
    ]
    if len(starts) < 2:
        return [item]

    pieces: list[str] = []
    prefix = item[: starts[0]].strip(" ,;.")
    if prefix:
        pieces.append(prefix)
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(item)
        piece = item[start:end].strip(" ,;.")
        if piece:
            pieces.append(piece)
    return pieces


def _is_non_ingredient_claim(item: str) -> bool:
    """İçindekiler listesine karışan "kakao kuru maddesi en az %50" gibi beyanları eler."""
    folded = fold_turkish(item)
    return "kuru maddesi" in folded or bool(re.search(r"en az\s*%", folded))


def extract_e_codes(text: str) -> list[AdditiveMention]:
    """Metindeki E-kodlarını (ör. E322, E 330, E150d) normalize ederek çıkarır."""
    if not text:
        return []

    mentions: list[AdditiveMention] = []
    seen_codes: set[str] = set()

    for match in _E_CODE_PATTERN.finditer(text):
        code_suffix = match.group(1)
        # Rakam + varsa küçük harf alt tipi (ör. E150d)
        normalized = f"E{code_suffix[:-1]}{code_suffix[-1].lower()}" if code_suffix[-1].isalpha() else f"E{code_suffix}"
        if normalized in seen_codes:
            continue
        seen_codes.add(normalized)
        mentions.append(
            AdditiveMention(code=normalized, raw_text=match.group(0).strip())
        )

    return mentions


def _extract_allergens(text: str) -> list[str]:
    """Alerjen uyarısı ve 'iz miktarda ... içerebilir' cümlelerini yakalar."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return []

    allergens: list[str] = []
    for line in cleaned.splitlines():
        folded = fold_turkish(line)
        if "alerjen" in folded or "iz miktarda" in folded or "icerebilir" in folded:
            entry = line.strip()
            if entry and entry not in allergens:
                allergens.append(entry)
    return allergens


def parse_ingredients_text(
    text: str,
    assume_direct_ingredients_list: bool = False,
) -> IngredientsParseResult:
    """Etiket metninden içindekiler listesini, alerjenleri ve E-kodlarını ayrıştırır."""
    cleaned = clean_ocr_text(text)
    warnings: list[str] = []

    if not cleaned:
        return IngredientsParseResult(
            ingredients_raw=None,
            ingredients=[],
            allergens=[],
            additives=[],
            warnings=["İçindekiler metni boş."],
        )

    section = _extract_section_after_header(cleaned)
    if section is None and assume_direct_ingredients_list:
        # Kullanıcı ayrı içindekiler fotoğrafı çektiğinde başlık kesilmiş olabilir
        section = " ".join(cleaned.splitlines()).strip().rstrip(".")
        warnings.append(
            "İçindekiler başlığı açıkça okunamadı; metnin tamamı içindekiler olarak ayrıştırıldı."
        )

    if section is None:
        return IngredientsParseResult(
            ingredients_raw=None,
            ingredients=[],
            allergens=_extract_allergens(cleaned),
            additives=extract_e_codes(cleaned),
            warnings=["Metin içinde 'İçindekiler' bölümü tespit edilemedi."],
        )

    ingredients = [
        item
        for item in split_ingredients_respecting_parens(section)
        if not _is_non_ingredient_claim(item)
    ]
    additives = extract_e_codes(section)
    allergens = _extract_allergens(cleaned)

    return IngredientsParseResult(
        ingredients_raw=section,
        ingredients=ingredients,
        allergens=allergens,
        additives=additives,
        warnings=warnings,
    )
