"""Besin değerleri tablosu ayrıştırma, referans temeli koruma ve kontrollü birim dönüşümü."""

from __future__ import annotations

import re
from dataclasses import dataclass

from app.parser.normalizer import (
    _levenshtein_bounded,
    clean_ocr_text,
    fold_turkish,
    parse_number_token,
)
from app.schemas.label import NutritionFacts, NutritionValue, ReferenceBasis

# TGK / AB 1169/2011 Ek XV kapalı besin tablosu satır sözlüğü (eşanlamlı -> kanonik anahtar)
_CLOSED_NUTRITION_LABELS: dict[str, str] = {
    "enerji": "enerji",
    "energy": "enerji",
    "doymus": "doymus",
    "karbonhidrat": "karbonhidrat",
    "carbohydrate": "karbonhidrat",
    "sekerler": "sekerler",
    "sugars": "sekerler",
    "protein": "protein",
    "sodyum": "sodyum",
    "sodium": "sodyum",
    "saturated": "saturated",
    "saturates": "saturated",
}
_PROTECTED_NUTRITION_WORDS: frozenset[str] = frozenset(
    {
        "degerleri",
        "degeri",
        "ogeleri",
        "porsiyon",
        "portion",
        "bilgileri",
        "dagilimi",
        "referans",
        "miktari",
        "gunluk",
        "ortalama",
        "yetiskin",
        "toplam",
        "miktar",
        "tuketim",
        "birimi",
        "icindekiler",
        "alerjen",
        "urunleri",
        "nutrition",
        "information",
        "nutritive",
        "values",
        "average",
        "serving",
        "quantity",
        "hazirlanmis",
        "karisim",
        "proteini",
        "enerjisi",
        "sekeri",
        "tuzu",
        "sodyumu",
    }
)
_NUTRITION_WORD_RE = re.compile(r"[a-z]+")
_LEADING_LETTER_ZERO_RE = re.compile(
    r"(?<!\w)[do]([.,]\d+)\s*(mg|g|gr)\b"
)

_PER_100G_RE = re.compile(r"\b100\s*(?:g|gr|gram|gn)(?:\b|(?=icin\b))")
_PER_100ML_RE = re.compile(r"\b100\s*(?:ml|mililitre)\b")
_PORTION_SIZE_RE = re.compile(
    r"(?:porsiyon|portion|adet|paket|pack|dilim|bardak|sise|kase)[^\d\n]{0,20}\(?\s*(\d+(?:[.,]\d+)?)\s*(g|gr|gram|ml)\s*\)?",
    re.IGNORECASE,
)
_PORTION_ONLY_RE = re.compile(r"\b(?:1\s*)?(?:porsiyon|portion)\b", re.IGNORECASE)

_KCAL_RE = re.compile(
    r"(\d+(?:[.,]\d+)?)\s*\(?\s*kcal\b\s*\)?", re.IGNORECASE
)
_KCAL_BEFORE_RE = re.compile(
    r"\(\s*kcal\s*\)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE
)
_KJ_RE = re.compile(r"(\d+(?:[.,]\d+)?)\s*\(?\s*kj\b\s*\)?", re.IGNORECASE)
_KJ_BEFORE_RE = re.compile(
    r"\(\s*kj\s*\)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)", re.IGNORECASE
)
_ENERGY_LABEL_RE = re.compile(
    r"\b(?:enerji|enerfi|enerjre|eneje|eneriji|eneni|energy|kalori)\b",
    re.IGNORECASE,
)
_ENERGY_UNITLESS_RE = re.compile(
    r"(?:enerji(?:\s+degeri)?|energy(?:\s+value)?)(?:\s*/\s*(?:energy|enerji))?"
    r"\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\b",
    re.IGNORECASE,
)
# Aynı satırda birimleriyle birlikte iki enerji değeri:
# "25 kcal/100 kJ", "211 kJ/49,5 kcal", "1878kJ/448kcal",
# "481,1 (kcal) 2010,6 (kJ)"
_ENERGY_NUM = r"(\d+(?:[.,]\d+)?)"
_ENERGY_KCAL_TOKEN = r"\(?\s*kcal\s*\)?"
_ENERGY_KJ_TOKEN = r"\(?\s*kj\s*\)?"
_ENERGY_SEPARATOR = r"\s*(?:/\s*|\s+)\s*"
_ENERGY_PAIR_KCAL_FIRST_RE = re.compile(
    _ENERGY_NUM
    + r"\s*"
    + _ENERGY_KCAL_TOKEN
    + _ENERGY_SEPARATOR
    + _ENERGY_NUM
    + r"\s*"
    + _ENERGY_KJ_TOKEN,
    re.IGNORECASE,
)
_ENERGY_PAIR_KJ_FIRST_RE = re.compile(
    _ENERGY_NUM
    + r"\s*"
    + _ENERGY_KJ_TOKEN
    + _ENERGY_SEPARATOR
    + _ENERGY_NUM
    + r"\s*"
    + _ENERGY_KCAL_TOKEN,
    re.IGNORECASE,
)
# Tablo başlığı birimi verip değerlerin yalın kaldığı sütun düzeni:
# "Enerji (kcal/kj)" + "569/2384" (OCR'da kj -> ki sapması dahil)
_ENERGY_RATIO_HEADER_RE = re.compile(
    r"(kcal\s*/\s*k[ji]|k[ji]\s*/\s*kcal)", re.IGNORECASE
)
_NUMBER_RATIO_RE = re.compile(
    r"(?<![\d.,])(\d+(?:[.,]\d+)?)\s*/\s*(\d+(?:[.,]\d+)?)(?![\d.,])"
)
# Etiket adından sonra birim parantezi gelebilir: "Yağ (g) 23", "Tuz [g] 0.26", "Tuz (0] 0.26"
_OPTIONAL_UNIT_PAREN = r"(?:\s*[\(\[][^)\]\n]{1,6}[\)\]])?"

# Her alan için dikkatle sıralanmış anahtar kelime desenleri (önce alt türler!)
_NUTRIENT_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    (
        "saturated_fat_g",
        re.compile(
            r"(?:(?:[dsoc]oymu[s]?|somus|ooymu[s]?)\s*yag(?:\s+asitleri)?"
            r"(?:\s*/\s*(?:of\s+which\s+saturates|wich\s+saturates|saturated(?:\s+fat)?))?"
            r"|(?:of\s+)?w?h?ich\s+saturates|saturated(?:\s+fat)?)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "fat_g",
        re.compile(
            r"(?<!doymus\s)(?<!doymu\s)(?<!soymus\s)(?<!somus\s)(?<!coymus\s)(?<!ooymu\s)"
            r"(?<!doymamis\s)(?<!trans\s)"
            r"(?<!saturated\s)\b(?:toplam\s+)?(?:yag|fat)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "sugar_g",
        re.compile(
            r"(?:seker(?:ler|ter|ier)?|selerler|[\[\(\{]eker(?:ler|ter|ier)?|"
            r"of\s+which\s+sugars?|sugars?)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "carbohydrate_g",
        re.compile(
            r"(?:karbonhidra(?:t(?:lar)?)?|arbonhidra[tr]?|labonhidrat|abonhidrat|kaboida|carbohydrate(?:s)?)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "fiber_g",
        re.compile(
            r"(?:besin\s+lifi|diyet\s+lifi|\blif\b|fiber|fibre)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "protein_g",
        re.compile(
            r"(?:pr[oa]tein(?:ler)?)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "salt_g",
        re.compile(
            r"(?:\btuz\b(?:\s*/\s*sa[lt]t?)?|\btur\s*/\s*salt\b|\bsalt\b)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
    (
        "sodium_g",
        re.compile(
            r"(?:sodyum|sodium)"
            + _OPTIONAL_UNIT_PAREN
            + r"\s*[:\-]?\s*(<)?\s*(\d+(?:[.,]\d+)?)(?!\s*/)\s*(mg|g|gr)?\b"
        ),
    ),
]


@dataclass(slots=True)
class NutritionParseResult:
    """Besin değerleri ayrıştırma ve normalizasyon çıktısı."""

    nutrition: NutritionFacts
    normalized_per_100: NutritionFacts | None
    warnings: list[str]
    requires_user_review: bool


def _detect_reference_basis(
    folded_text: str,
) -> tuple[ReferenceBasis, str | None, float | None, str | None, str]:
    """Besin tablosunun bazını ve ayrıştırılacak hedef metin kapsamını belirler.

    Hem porsiyon hem 100 g/ml birlikte geçiyorsa:
    - 100 g/ml ayrı bir ikinci blok olarak sonra geliyorsa doğrudan o 100 g/ml bloğu seçilir.
    - İkisi aynı başlıkta yan yana ve porsiyon soldaysa ilk sütun (porsiyon) esas alınır.
    """
    portion_val: float | None = None
    portion_unit: str | None = None
    portion_match = _PORTION_SIZE_RE.search(folded_text)
    if portion_match:
        portion_val = parse_number_token(portion_match.group(1))
        raw_unit = portion_match.group(2).lower()
        portion_unit = "ml" if raw_unit == "ml" else "g"

    m_100g = _PER_100G_RE.search(folded_text)
    m_100ml = _PER_100ML_RE.search(folded_text)
    m_portion = portion_match or _PORTION_ONLY_RE.search(folded_text)

    m_100: re.Match[str] | None = None
    hundred_basis: ReferenceBasis = "unknown"
    if m_100g and (not m_100ml or m_100g.start() <= m_100ml.start()):
        m_100 = m_100g
        hundred_basis = "per_100g"
    elif m_100ml:
        m_100 = m_100ml
        hundred_basis = "per_100ml"

    portion_label = (
        f"1 porsiyon ({portion_val:g} {portion_unit})"
        if portion_val is not None and portion_unit is not None
        else (m_portion.group(0) if m_portion is not None else None)
    )

    if m_100 is not None and m_portion is not None and m_portion.start() < m_100.start():
        gap = m_100.start() - m_portion.end()
        if gap > 80:
            # Ayrı ikinci blok olarak gelen 100 g/ml bölümünde gerçek değerler varsa onu kullan
            tail = folded_text[m_100.start() :]
            tail_hits = sum(1 for _, pat in _NUTRIENT_PATTERNS if pat.search(tail))
            if tail_hits >= 2:
                return (hundred_basis, m_100.group(0), portion_val, portion_unit, tail)
            # İkinci 100 g bloğundan yeterli değer okunamadıysa ilk porsiyon bloğunu kullan
            return ("per_portion", portion_label, portion_val, portion_unit, folded_text)
        # Aynı başlık satırında porsiyon sütunu solda -> tablodaki ilk sütun porsiyondur
        return ("per_portion", portion_label, portion_val, portion_unit, folded_text)

    if m_100 is not None:
        return (hundred_basis, m_100.group(0), portion_val, portion_unit, folded_text)
    if m_portion is not None:
        return ("per_portion", portion_label, portion_val, portion_unit, folded_text)

    return ("unknown", None, portion_val, portion_unit, folded_text)


def _to_grams(value: float, unit: str | None) -> float:
    """mg veya gr/g birimini standart gram cinsine çevirir."""
    if unit and unit.lower() == "mg":
        return round(value / 1000.0, 4)
    return round(value, 4)


def _parse_energy_pair(
    text: str,
) -> tuple[NutritionValue, NutritionValue] | None:
    """Aynı satırdaki birimli kcal/kJ çiftini (en erken geçen) çıkarır."""
    candidates: list[tuple[int, float, float]] = []
    for pattern, kcal_group, kj_group in (
        (_ENERGY_PAIR_KCAL_FIRST_RE, 1, 2),
        (_ENERGY_PAIR_KJ_FIRST_RE, 2, 1),
    ):
        match = pattern.search(text)
        if match is None:
            continue
        kcal_num = parse_number_token(match.group(kcal_group))
        kj_num = parse_number_token(match.group(kj_group))
        if kcal_num is not None and kj_num is not None:
            candidates.append((match.start(), kcal_num, kj_num))
    if not candidates:
        return None
    _, kcal_num, kj_num = min(candidates, key=lambda item: item[0])
    raw = _KCAL_RE.search(text)
    raw_text = raw.group(0) if raw is not None else ""
    return (
        NutritionValue(value=round(kcal_num, 2), unit="kcal", raw_text=raw_text),
        NutritionValue(value=round(kj_num, 2), unit="kJ", raw_text=raw_text),
    )


def _extract_energy(folded_text: str) -> tuple[NutritionValue | None, NutritionValue | None]:
    """Enerji satırından veya metinden kcal ve kJ değerlerini çıkarır."""
    kcal_val: NutritionValue | None = None
    kj_val: NutritionValue | None = None

    # Önce "Enerji" kelimesinin geçtiği satırları tercih et
    candidate_lines = [
        line for line in folded_text.splitlines() if _ENERGY_LABEL_RE.search(line)
    ]
    search_scope = "\n".join(candidate_lines) if candidate_lines else folded_text

    # 1) Birimleriyle birlikte yazılmış çift değer
    #    ("211 kJ/49,5 kcal", "1878kJ/448kcal", "481,1 (kcal) 2010,6 (kJ)")
    for scope in (search_scope, folded_text):
        pair = _parse_energy_pair(scope)
        if pair is not None:
            kcal_val, kj_val = pair
            break

    # 2) Sütunlu tabloda başlık "Enerji (kcal/kj)" biçiminde birim verir,
    #    değer ise "569/2384" gibi birimsiz bir oran olarak okunabilir.
    if kcal_val is None and kj_val is None:
        header = _ENERGY_RATIO_HEADER_RE.search(folded_text)
        if header is not None:
            ratio = _NUMBER_RATIO_RE.search(folded_text[header.end() :])
            if ratio is not None:
                first = parse_number_token(ratio.group(1))
                second = parse_number_token(ratio.group(2))
                if first is not None and second is not None:
                    kcal_first = header.group(1).lower().startswith("kcal")
                    kcal_num, kj_num = (first, second) if kcal_first else (second, first)
                    kcal_val = NutritionValue(
                        value=round(kcal_num, 2),
                        unit="kcal",
                        raw_text=ratio.group(0),
                    )
                    kj_val = NutritionValue(
                        value=round(kj_num, 2),
                        unit="kJ",
                        raw_text=ratio.group(0),
                    )

    # 3) Tek başına birimli değerler (önce enerji etiketli satırlar, sonra tüm metin)
    #    Hem "44 kcal" hem "(kcal) 44" biçimleri desteklenir.
    if kcal_val is None:
        for scope in (search_scope, folded_text):
            kcal_match = _KCAL_RE.search(scope) or _KCAL_BEFORE_RE.search(scope)
            if kcal_match:
                num = parse_number_token(kcal_match.group(1))
                if num is not None:
                    kcal_val = NutritionValue(
                        value=round(num, 2),
                        unit="kcal",
                        raw_text=kcal_match.group(0),
                    )
                    break

    if kj_val is None:
        for scope in (search_scope, folded_text):
            kj_match = _KJ_RE.search(scope) or _KJ_BEFORE_RE.search(scope)
            if kj_match:
                num = parse_number_token(kj_match.group(1))
                if num is not None:
                    kj_val = NutritionValue(
                        value=round(num, 2),
                        unit="kJ",
                        raw_text=kj_match.group(0),
                    )
                    break

    # 4) Sütunlu tabloda "(kcal)" ayrı satırda kalmış, "Enerji/Energy 150" birimsiz gelmişse
    if kcal_val is None and kj_val is None and "(kcal)" in folded_text:
        for line in candidate_lines:
            unitless = _ENERGY_UNITLESS_RE.search(line)
            if unitless:
                num = parse_number_token(unitless.group(1))
                if num is not None and 0 < num <= 1000:
                    kcal_val = NutritionValue(
                        value=round(num, 2),
                        unit="kcal",
                        raw_text=unitless.group(0),
                    )
                    break

    if kcal_val is None and kj_val is not None and kj_val.value is not None:
        # 1 kcal = 4.184 kJ kontrollü dönüşüm
        kcal_val = NutritionValue(
            value=round(kj_val.value / 4.184, 1),
            unit="kcal",
            raw_text=kj_val.raw_text,
            is_derived=True,
        )

    return kcal_val, kj_val


def _scale_nutrition_value(
    item: NutritionValue | None,
    factor: float,
) -> NutritionValue | None:
    """Porsiyon bazlı bir besin ölçümünü 100g/100ml ölçeğine taşır."""
    if item is None or item.value is None:
        return None
    return NutritionValue(
        value=round(item.value * factor, 2),
        unit=item.unit,
        raw_text=item.raw_text,
        is_less_than=item.is_less_than,
        is_derived=True,
    )


def _normalize_portion_to_100(facts: NutritionFacts) -> NutritionFacts | None:
    """Yalnızca porsiyon ölçüsü (g veya ml) açıkça biliniyorsa 100g/ml görünümü üretir."""
    if (
        facts.reference_basis != "per_portion"
        or facts.portion_size_value is None
        or facts.portion_size_unit is None
    ):
        return None

    factor = 100.0 / facts.portion_size_value
    target_basis: ReferenceBasis = (
        "per_100ml" if facts.portion_size_unit == "ml" else "per_100g"
    )
    target_label = "100 ml" if target_basis == "per_100ml" else "100 g"

    return NutritionFacts(
        reference_basis=target_basis,
        reference_label=f"{target_label} (porsiyondan hesaplandı)",
        portion_size_value=facts.portion_size_value,
        portion_size_unit=facts.portion_size_unit,
        energy_kcal=_scale_nutrition_value(facts.energy_kcal, factor),
        energy_kj=_scale_nutrition_value(facts.energy_kj, factor),
        fat_g=_scale_nutrition_value(facts.fat_g, factor),
        saturated_fat_g=_scale_nutrition_value(facts.saturated_fat_g, factor),
        carbohydrate_g=_scale_nutrition_value(facts.carbohydrate_g, factor),
        sugar_g=_scale_nutrition_value(facts.sugar_g, factor),
        fiber_g=_scale_nutrition_value(facts.fiber_g, factor),
        protein_g=_scale_nutrition_value(facts.protein_g, factor),
        salt_g=_scale_nutrition_value(facts.salt_g, factor),
        sodium_g=_scale_nutrition_value(facts.sodium_g, factor),
    )


def _clean_numeric_ocr_tokens(folded_text: str) -> str:
    """Yalnızca birimle bitişik sayısal hücrelerde 'D.8 g' / 'o,5 g' -> '0.8 g' düzeltmesi yapar."""
    return _LEADING_LETTER_ZERO_RE.sub(r"0\1 \2", folded_text)


def _normalize_closed_nutrition_labels(folded_text: str) -> str:
    """Sayı içeren besin tablosu satırlarında bozuk etiket adlarını kapalı sözlüğe hizalar.

    Böylece tek tek bozuk regex ezberlemeden yeni OCR sapmaları (ör. 'carbohidrat',
    'pratein', 'selerler', 'soymus') genel Levenshtein eşleştirmesiyle yakalanır.
    """
    normalized_lines: list[str] = []
    for line in folded_text.splitlines():
        if not any(ch.isdigit() for ch in line):
            normalized_lines.append(line)
            continue

        def _fix_word(match: re.Match[str]) -> str:
            tok = match.group(0)
            n = len(tok)
            if (
                n < 6
                or tok in _CLOSED_NUTRITION_LABELS
                or tok in _PROTECTED_NUTRITION_WORDS
            ):
                return tok
            max_dist = 1 if n <= 7 else 2
            best_by_canonical: dict[str, int] = {}
            for label, canonical in _CLOSED_NUTRITION_LABELS.items():
                if abs(len(label) - n) > max_dist:
                    continue
                dist = _levenshtein_bounded(tok, label, max_dist)
                if dist > max_dist:
                    continue
                if dist / float(max(n, len(label))) > 0.28:
                    continue
                prev = best_by_canonical.get(canonical)
                if prev is None or dist < prev:
                    best_by_canonical[canonical] = dist
            if not best_by_canonical:
                return tok
            ranked = sorted(best_by_canonical.items(), key=lambda item: item[1])
            if len(ranked) == 1 or ranked[0][1] < ranked[1][1]:
                return ranked[0][0]
            return tok

        normalized_lines.append(_NUTRITION_WORD_RE.sub(_fix_word, line))
    return "\n".join(normalized_lines)


def _recover_dropped_decimal_from_portion(
    field_name: str,
    raw_num: str,
    unit: str | None,
    earlier_text: str,
    portion_val: float | None,
) -> float | None:
    """Porsiyon sütunu kanıtıyla '04' -> 0.4 g gibi düşmüş ondalık ayracını doğrular.

    Yalnızca etiket içinde porsiyon gramajı ve aynı besin öğesinin porsiyon değeri
    okunabilmişse ve porsiyondan hesaplanan 100 g değeri tek aday (0.x) ile ±%20
    uyumluysa değeri kurtarır; kanıt yoksa None döner (asla uydurmaz).
    """
    if not earlier_text or portion_val is None or portion_val <= 0:
        return None
    pattern = next((pat for name, pat in _NUTRIENT_PATTERNS if name == field_name), None)
    if pattern is None:
        return None
    match = pattern.search(earlier_text)
    if match is None:
        return None
    portion_num = parse_number_token(match.group(2))
    if portion_num is None or portion_num <= 0:
        return None
    portion_g = _to_grams(portion_num, match.group(3))
    expected_per_100 = portion_g * (100.0 / portion_val)
    if expected_per_100 <= 0:
        return None

    candidate = parse_number_token(f"0.{raw_num[1:]}")
    if candidate is None:
        return None
    cand_g = _to_grams(candidate, unit)
    rel_err = abs(cand_g - expected_per_100) / expected_per_100
    if rel_err <= 0.22:
        return cand_g
    return None


def _cross_validate_atwater_and_macros(
    facts: NutritionFacts,
    warnings: list[str],
) -> bool:
    """Atwater enerji denklemi ve 100 g makro toplamıyla düşmüş ondalıkları denetler.

    Makro toplamı > 102 g ise ve tek bir makro değerini 10'a bölmek (ör. Protein 62 -> 6.2)
    hem toplamı <= 102 g'a indiriyor hem de Atwater enerjisini (9*Yağ + 4*KH + 4*Protein + 2*Lif)
    etiketteki kcal ile <= %12 hataya getiriyorsa kanıta dayalı kurtarma uygular.
    """
    if facts.reference_basis not in ("per_100g", "per_100ml"):
        return False

    fat = facts.fat_g.value if facts.fat_g and facts.fat_g.value is not None else None
    carb = (
        facts.carbohydrate_g.value
        if facts.carbohydrate_g and facts.carbohydrate_g.value is not None
        else None
    )
    prot = (
        facts.protein_g.value
        if facts.protein_g and facts.protein_g.value is not None
        else None
    )
    fiber = (
        facts.fiber_g.value
        if facts.fiber_g and facts.fiber_g.value is not None
        else 0.0
    )
    sugar = (
        facts.sugar_g.value
        if facts.sugar_g and facts.sugar_g.value is not None
        else None
    )
    sat_fat = (
        facts.saturated_fat_g.value
        if facts.saturated_fat_g and facts.saturated_fat_g.value is not None
        else None
    )
    kcal = (
        facts.energy_kcal.value
        if facts.energy_kcal and facts.energy_kcal.value is not None
        else None
    )

    if fat is None or carb is None or prot is None:
        return False

    macro_sum = fat + carb + prot
    if macro_sum <= 102.0:
        return False

    if kcal is not None and kcal > 40.0:
        base_atwater = 9.0 * fat + 4.0 * carb + 4.0 * prot + 2.0 * fiber
        base_err = abs(base_atwater - kcal) / kcal
        vals = {"fat_g": fat, "carbohydrate_g": carb, "protein_g": prot}
        valid_fixes: list[tuple[str, float, float]] = []

        for field_name, orig_val in vals.items():
            if orig_val < 10.0:
                continue
            cand = round(orig_val / 10.0, 2)
            trial = dict(vals)
            trial[field_name] = cand
            if trial["fat_g"] + trial["carbohydrate_g"] + trial["protein_g"] > 102.0:
                continue
            # Hiyerarşi kısıtı: şeker > karbonhidrat veya doymuş yağ > toplam yağ olamaz
            if sugar is not None and trial["carbohydrate_g"] < sugar:
                continue
            if sat_fat is not None and trial["fat_g"] < sat_fat:
                continue
            trial_atwater = (
                9.0 * trial["fat_g"]
                + 4.0 * trial["carbohydrate_g"]
                + 4.0 * trial["protein_g"]
                + 2.0 * fiber
            )
            trial_err = abs(trial_atwater - kcal) / kcal
            if trial_err <= 0.12 and (base_err - trial_err) >= 0.20:
                valid_fixes.append((field_name, cand, trial_err))

        if len(valid_fixes) == 1:
            fix_field, fixed_val, _ = valid_fixes[0]
            orig_item = getattr(facts, fix_field)
            setattr(
                facts,
                fix_field,
                NutritionValue(
                    value=fixed_val,
                    unit=orig_item.unit,
                    raw_text=orig_item.raw_text,
                    is_less_than=orig_item.is_less_than,
                    is_derived=True,
                ),
            )
            warnings.append(
                f"{fix_field} değerinde düşen ondalık ayracı ({orig_item.value:g} -> {fixed_val:g} g) "
                "Atwater enerji ve 100 g makro toplamı denklemiyle doğrulanarak düzeltildi."
            )
            return True

    warnings.append(
        "Yağ, karbonhidrat ve protein toplamı 100 g sınırını aşıyor; lütfen OCR besin değerlerini kontrol edin."
    )
    return True


def parse_nutrition_text(text: str) -> NutritionParseResult:
    """Besin değerleri metnini ayrıştırır, referans birimini korur ve tutarlılığı denetler."""
    cleaned = clean_ocr_text(text)
    warnings: list[str] = []
    requires_review = False

    if not cleaned:
        return NutritionParseResult(
            nutrition=NutritionFacts(),
            normalized_per_100=None,
            warnings=["Besin değerleri metni boş."],
            requires_user_review=True,
        )

    folded = _normalize_closed_nutrition_labels(
        _clean_numeric_ocr_tokens(fold_turkish(cleaned))
    )
    basis, ref_label, portion_val, portion_unit, parse_scope = _detect_reference_basis(
        folded
    )
    earlier_portion_text = (
        folded[: len(folded) - len(parse_scope)]
        if len(parse_scope) < len(folded)
        else ""
    )

    energy_kcal, energy_kj = _extract_energy(parse_scope)
    extracted: dict[str, NutritionValue] = {}

    for field_name, pattern in _NUTRIENT_PATTERNS:
        match = pattern.search(parse_scope)
        if not match:
            continue
        less_than = bool(match.group(1))
        raw_num = match.group(2)
        unit = match.group(3)
        # "04" gibi başında sıfır olup ondalık ayracı düşmüş OCR okumalarında:
        # porsiyon sütunuyla kanıta dayalı doğrulanabiliyorsa kurtar, yoksa boş bırak.
        if len(raw_num) >= 2 and raw_num.startswith("0") and raw_num.isdigit():
            recovered = _recover_dropped_decimal_from_portion(
                field_name=field_name,
                raw_num=raw_num,
                unit=unit,
                earlier_text=earlier_portion_text,
                portion_val=portion_val,
            )
            if recovered is not None:
                extracted[field_name] = NutritionValue(
                    value=recovered,
                    unit="g",
                    raw_text=match.group(0).strip(),
                    is_less_than=less_than,
                    is_derived=True,
                )
                warnings.append(
                    f"OCR'dan gelen {field_name} değerinde düşen ondalık ayracı "
                    f"('{raw_num}' -> {recovered:g} g) porsiyon sütunuyla doğrulanarak kurtarıldı."
                )
                requires_review = True
                continue
            warnings.append(
                f"OCR'dan gelen {field_name} değeri ('{raw_num}') ondalık ayracı düşmüş "
                "göründüğü için boş bırakıldı; lütfen kontrol edin."
            )
            requires_review = True
            continue
        num = parse_number_token(raw_num)
        if num is None:
            continue
        gram_val = _to_grams(num, unit)
        extracted[field_name] = NutritionValue(
            value=gram_val,
            unit="g",
            raw_text=match.group(0).strip(),
            is_less_than=less_than,
        )

    # Doğrudan tuz yoksa ve sodyum okunduysa kontrollü dönüşüm: Tuz = Sodyum × 2.5
    if "salt_g" not in extracted and "sodium_g" in extracted:
        sodium = extracted["sodium_g"]
        if sodium.value is not None:
            extracted["salt_g"] = NutritionValue(
                value=round(sodium.value * 2.5, 4),
                unit="g",
                raw_text=sodium.raw_text,
                is_less_than=sodium.is_less_than,
                is_derived=True,
            )
            warnings.append(
                "Tuz değeri doğrudan bulunamadı; sodyum miktarından (sodyum × 2.5) hesaplandı."
            )

    facts = NutritionFacts(
        reference_basis=basis,
        reference_label=ref_label,
        portion_size_value=portion_val,
        portion_size_unit=portion_unit,  # type: ignore[arg-type]
        energy_kcal=energy_kcal,
        energy_kj=energy_kj,
        fat_g=extracted.get("fat_g"),
        saturated_fat_g=extracted.get("saturated_fat_g"),
        carbohydrate_g=extracted.get("carbohydrate_g"),
        sugar_g=extracted.get("sugar_g"),
        fiber_g=extracted.get("fiber_g"),
        protein_g=extracted.get("protein_g"),
        salt_g=extracted.get("salt_g"),
        sodium_g=extracted.get("sodium_g"),
    )

    if basis == "unknown":
        warnings.append(
            "Besin değerlerinin 100 g, 100 ml veya porsiyon temeli belirlenemedi; değerler doğrudan karşılaştırılmamalıdır."
        )
        requires_review = True

    normalized_per_100: NutritionFacts | None = None
    if basis == "per_portion":
        normalized_per_100 = _normalize_portion_to_100(facts)
        if normalized_per_100 is None:
            warnings.append(
                "Değerler porsiyon bazlı okundu ancak porsiyon gramajı/mililitresi saptanamadığı için 100 g/ml dönüşümü yapılmadı."
            )
            requires_review = True
        else:
            warnings.append(
                "Etiket değerleri porsiyon bazlı okundu; 100 g/ml görünümü porsiyon ölçüsüne göre kontrollü hesaplandı."
            )

    # Fiziksel olarak imkânsız OCR sayı okumalarını ele (100 g/ml içinde > 100 g makro besin olamaz)
    if basis in ("per_100g", "per_100ml"):
        for macro_field in (
            "fat_g",
            "saturated_fat_g",
            "carbohydrate_g",
            "sugar_g",
            "fiber_g",
            "protein_g",
            "salt_g",
            "sodium_g",
        ):
            item = getattr(facts, macro_field)
            if item is not None and item.value is not None and item.value > 100.0:
                setattr(facts, macro_field, None)
                warnings.append(
                    f"OCR'dan gelen {macro_field} değeri ({item.value:g} g) 100 g/ml için "
                    "fiziksel olarak imkânsız olduğu için boş bırakıldı; lütfen kontrol edin."
                )
                requires_review = True

    # Tutarlılık kontrolleri (OCR sayı okuma hatalarını yakalamak için)
    if (
        facts.saturated_fat_g is not None
        and facts.fat_g is not None
        and facts.saturated_fat_g.value is not None
        and facts.fat_g.value is not None
        and facts.saturated_fat_g.value > facts.fat_g.value
    ):
        if facts.fat_g.value > 0 and facts.saturated_fat_g.value > facts.fat_g.value * 2.0:
            # Bariz ondalık virgül kayması (ör. 2,7 -> 27) analiz puanını bozmasın
            facts.saturated_fat_g = None
        warnings.append(
            "Doymuş yağ miktarı toplam yağdan yüksek görünüyor; lütfen OCR sonucunu kontrol edin."
        )
        requires_review = True

    if (
        facts.sugar_g is not None
        and facts.carbohydrate_g is not None
        and facts.sugar_g.value is not None
        and facts.carbohydrate_g.value is not None
        and facts.sugar_g.value > facts.carbohydrate_g.value
    ):
        warnings.append(
            "Şeker miktarı toplam karbonhidrattan yüksek görünüyor; lütfen OCR sonucunu kontrol edin."
        )
        requires_review = True

    if _cross_validate_atwater_and_macros(facts, warnings):
        requires_review = True

    return NutritionParseResult(
        nutrition=facts,
        normalized_per_100=normalized_per_100,
        warnings=warnings,
        requires_user_review=requires_review,
    )
