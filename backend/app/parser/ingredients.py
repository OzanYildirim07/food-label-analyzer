"""İçindekiler listesi, alerjen ve katkı maddesi (E-kodu) ayrıştırıcısı."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.parser.normalizer import clean_ocr_text, fold_turkish
from app.schemas.label import AdditiveMention

_INGREDIENT_HEADER_RE = re.compile(
    r"(?:icindek(?:iler|iter|leri|lier|ller|iier|er)|"
    r"iindekiler|indekiler|lcindek(?:iler|iier|ier)|cindeker|"
    r"bilesenler|bilesen|ingredients?)\b"
)

# Başlık okunamadığında içindekiler listesinin başladığını gösteren güçlü ifadeler.
# (fold_turkish uygulanmış küçük harfli biçimler)
_INGREDIENT_CUE_RE = re.compile(
    r"(?:homojenize|pastorize|icme suyu|sofra tuzu|kultur|kulturu|"
    r"bitkisel yag|bugday unu|nisasta|glikoz surubu|emulgator|"
    r"asitlik duzenleyici|renklendirici|topaklanmayi onleyici)"
)

_SECTION_STOP_MARKERS = (
    "besin degerleri",
    "besin ogeleri",
    "enerji ve besin",
    "enerjive besin",
    "nutrition",
    "en ingredients",
    "ingredients:",
    "kutu acilmadigi",
    "acildiktan sonra",
    "alerjen",
    "iz miktarda",
    "izmiktarda",
    "eser miktarda",
    "esermiktarda",
    "may contain",
    "contains trace",
    "saklama kosul",
    "muhafaza",
    "ambalaj",
    "tuketim",
    "net miktar",
    "net agirlik",
    "mensei",
    "uretici",
    "isletme kayit",
    "uretim yeri",
    "uretim tarihi",
    "turk gida kodeksi",
    "gida isletmecisi",
    "tavsiye edilen",
    "parti no",
    "bu urun",
    "urunun uretildigi",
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


def _first_stop_index(folded: str) -> int | None:
    """Metin içinde geçen ilk bölüm sonu/beyan işaretçisinin konumunu döndürür."""
    earliest: int | None = None
    for stop in _SECTION_STOP_MARKERS:
        match = re.search(rf"(?<!\w){re.escape(stop)}", folded)
        if match is not None and (earliest is None or match.start() < earliest):
            earliest = match.start()
    return earliest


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
            match = _INGREDIENT_HEADER_RE.search(folded)
            if match is None:
                continue
            started = True
            # Aynı satırda başlıktan sonrasını al (":" veya boşluk temizle)
            after = line[match.end() :].lstrip(" :.-")
            if after:
                stop_idx = _first_stop_index(fold_turkish(after))
                if stop_idx is not None:
                    after = after[:stop_idx].strip()
                    collected.append(after)
                    break
                collected.append(after)
            continue

        stop_idx = _first_stop_index(folded)
        if stop_idx is not None:
            prefix = line[:stop_idx].strip()
            if prefix:
                collected.append(prefix)
            break
        collected.append(line)

    if not started:
        return None

    raw_block = " ".join(collected).strip()
    # Sondaki tek noktayı temizle
    return raw_block.rstrip(".") if raw_block else None


def _extract_section_from_cues(text: str) -> str | None:
    """'İçindekiler' başlığı okunamadıysa belirgin içerik ifadesinden başlayarak bölümü çıkarır."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return None

    lines = cleaned.splitlines()
    for idx, line in enumerate(lines):
        folded = fold_turkish(line)
        match = _INGREDIENT_CUE_RE.search(folded)
        if match is None:
            continue

        collected = [line[match.start() :].strip()]
        for next_line in lines[idx + 1 :]:
            stop_idx = _first_stop_index(fold_turkish(next_line))
            if stop_idx is not None:
                prefix = next_line[:stop_idx].strip()
                if prefix:
                    collected.append(prefix)
                break
            collected.append(next_line)

        raw_block = " ".join(part for part in collected if part).strip()
        if raw_block:
            return raw_block.rstrip(".")
    return None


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


def _find_matched_paren_indices(raw_block: str, max_span: int = 180) -> tuple[set[int], set[int]]:
    """Yalnızca gerçekten kapanan ve makul uzunluktaki parantez çiftlerini bulur.

    OCR'da kapanışı kaybolmuş tekil bir '(' tüm kalan içindekiler listesini
    tek parçaya kilitlememelidir.
    """
    stack: list[tuple[int, str]] = []
    matched_open: set[int] = set()
    matched_close: set[int] = set()
    closing_for = {"(": ")", "[": "]"}

    for idx, char in enumerate(raw_block):
        if char in closing_for:
            stack.append((idx, closing_for[char]))
        elif char in (")", "]"):
            for s_idx in range(len(stack) - 1, -1, -1):
                open_idx, expected = stack[s_idx]
                if expected == char:
                    if idx - open_idx <= max_span:
                        matched_open.add(open_idx)
                        matched_close.add(idx)
                    del stack[s_idx:]
                    break
    return matched_open, matched_close


def split_ingredients_respecting_parens(raw_block: str) -> list[str]:
    """Parantez içindeki alt bileşenleri bölmeden virgül/noktalı virgüle göre ayırır.

    OCR bazı virgülleri kaçırdığında cümle sonu noktaları ("... çilek. %3 ...")
    veya ardışık "organik" niteleyicileri de yeni madde sınırı kabul edilir.
    Kapanışı OCR'da kaybolmuş yetim parantezler listeyi kilitlemez.
    """
    if not raw_block:
        return []

    matched_open, matched_close = _find_matched_paren_indices(raw_block)
    items: list[str] = []
    current: list[str] = []
    depth = 0

    for idx, char in enumerate(raw_block):
        if idx in matched_open:
            depth += 1
            current.append(char)
        elif idx in matched_close:
            depth = max(0, depth - 1)
            current.append(char)
        elif (
            depth == 0
            and char == ","
            and 0 < idx < len(raw_block) - 1
            and raw_block[idx - 1].isdigit()
            and raw_block[idx + 1].isdigit()
        ):
            # "%28,8" gibi ondalık virgülü madde ayırıcısı sayma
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
        cleaned_item = re.sub(r"^\([^)]{1,40}\)\s*:\s*", "", item).strip()
        if cleaned_item:
            expanded.extend(_split_repeated_organic(cleaned_item))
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
    """Alerjen uyarısı ve 'iz/eser miktarda ... içerebilir' cümlelerini yakalar."""
    cleaned = clean_ocr_text(text)
    if not cleaned:
        return []

    # Alerjen cümlesinden önce aynı satıra karışmış içindekiler parçası varsa
    # ("...Demir Minerali.Eser miktarda fındık") alerjen ifadesini tetikleyiciden başlat.
    start_markers = (
        "alerjen",
        "iz miktarda",
        "izmiktarda",
        "eser miktarda",
        "esermiktarda",
        "may contain",
        "contains trace",
    )
    detection_markers = start_markers + ("icerebilir",)

    allergens: list[str] = []
    for line in cleaned.splitlines():
        folded = fold_turkish(line)
        if any(marker in folded for marker in detection_markers):
            entry = line.strip()
            if not entry:
                continue
            start_match = next(
                (
                    match
                    for marker in start_markers
                    if (match := re.search(re.escape(marker), folded))
                    is not None
                ),
                None,
            )
            if start_match is not None and start_match.start() > 0:
                prefix = entry[: start_match.start()].rstrip()
                looks_like_ingredient_prefix = len(prefix) > 80 or any(
                    ch in prefix for ch in ",%"
                )
                if prefix.endswith((".", "!")) and (
                    looks_like_ingredient_prefix or start_match.group(0) == "alerjen"
                ):
                    entry = entry[start_match.start() :].lstrip(" .,;:-")
                elif start_match.group(0) == "alerjen":
                    entry = entry[start_match.start() :].lstrip(" .,;:-")
            if not entry:
                continue
            if folded.strip(" .") == "icerebilir" and allergens:
                if not allergens[-1].rstrip().endswith((".", "!")):
                    allergens[-1] = f"{allergens[-1]} {entry}"
                continue
            if entry not in allergens:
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
    if section is None:
        section = _extract_section_from_cues(cleaned)
        if section is not None:
            warnings.append(
                "İçindekiler başlığı okunamadı; içindekiler listesi metindeki belirgin "
                "içerik ifadelerinden başlatılarak ayrıştırıldı."
            )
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
