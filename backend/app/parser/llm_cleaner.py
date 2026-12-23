"""Opsiyonel Post-OCR LLM metin temizleyici ve Python doğrulama (guardrail) katmanı.

Bu modül:
- Yalnızca PaddleOCR'ın ürettiği ham metni alır (asla görüntü göndermez).
- Yalnızca Türkçe içindekiler ve alerjen metinlerindeki OCR hatalarını/gürültüsünü temizler.
- Besin değerlerine, puanlamaya ve kullanıcı profili analizine asla dokunmaz.
- Halüsinasyon, yeni E-kodu/sayı üretimi, alerjen değişimi veya silinmesi tespit ederse
  değişikliği engeller veya otomatik olarak mevcut kural tabanlı sonuca (fallback) döner.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any, Callable

import httpx

from app.core.config import Settings, get_settings
from app.parser.ingredients import (
    _extract_allergens,
    _is_non_ingredient_claim,
    extract_e_codes,
    has_food_signal,
    is_address_or_metadata_noise,
    repair_ingredient_punctuation,
    split_ingredients_respecting_parens,
)
from app.parser.normalizer import (
    clean_ocr_text,
    fold_turkish,
    restore_turkish_diacritics,
)
from app.schemas.label import ParsedLabelData

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """Sen Türkçe paketli gıda etiketleri için sıkı kurallı bir Post-OCR metin temizleyicisisin.
Görevin YALNIZCA verilen ham PaddleOCR metninden Türkçe içindekiler bileşenlerini ve Türkçe alerjen uyarılarını ayıklayıp OCR kaynaklı harf, Türkçe karakter, boşluk ve noktalama hatalarını düzeltmektir.

KESİN KURALLAR:
1. Ham OCR metninde bulunmayan HİÇBİR yeni bileşen, alerjen, yüzde, sayı veya E-kodu ekleme/tahmin etme. Eksik okunmuş satırları tamamlama.
2. İŞİMİZE YARAMAYAN HİÇBİR ŞEYİ ALMA: Gıda bileşeni OLMAYAN hiçbir ifadeyi (adres, il/ilçe/posta kodu, üretici/ithalatçı/marka/firma adı, telefon, web sitesi, e-posta, menşe, barkod/TETT/parti/seri no, saklama/hazırlama/uyarı cümlesi, slogan, ürün başlığı/adı, besin değerleri tablosu ve yabancı dil EN/GB/DE/FR/NL/AZ/AR/RU blokları) ingredients listesine KOYMA; neyi çıkardığını kısaca removed_noise içine yaz. Ham OCR metninde hiç gıda bileşeni yoksa ingredients listesini BOŞ [] döndür.
3. allergen_notes içine YALNIZCA gerçek alerjen beyanlarını (süt, gluten, fındık, yer fıstığı, yumurta, soya, susam, kereviz, hardal, balık vb. içerir/içerebilir) koy; "domuz yağı yoktur", "ilave şeker içermez", "vegan", "koruyucu içermez" gibi diyet/helal beyanlarını allergen_notes içine KOYMA.
4. E-kodlarındaki rakamları ASLA değiştirme (ör. E322 -> E332 yasak).
5. Bir alerjeni başka bir alerjene ASLA çevirme (ör. fındık -> fıstık yasak). Ham OCR'da geçen alerjenleri silme.
6. İçerik sırasını koru. Parantez içindeki virgülleri bölme (ör. "Emülgatör (lesitin, soya)" tek öğe kalmalıdır).
7. TÜRKÇE İMLA ZORUNLULUĞU: Çıktıdaki tüm Türkçe kelimelerde ı/i, İ/I, ş/s, ğ/g, ç/c, ö/o, ü/u harfleri TDK kurallarına tam uygun ve eksiksiz olmalıdır (ör. "kirmizi" -> "Kırmızı", "kadayif" -> "Kadayıf", "yagi" -> "Yağı", "sütozu/suttozu" -> "Süttozu", "fistik" -> "Fıstık", "seker" -> "Şeker", "ekstrak" -> "Ekstraktı"). Asla ı yerine i veya eksik/bozuk harfli Türkçe kelime bırakma.
8. Yaptığın her anlamlı kelime düzeltmesini changes listesine before/after/confidence olarak ekle. Ağır bozuk veya belirsiz düzeltmelerde (ör. "bgdy" -> "Buğday", "fndk" -> "Fındık") confidence değerini "low" veya "medium" işaretle; hiç emin değilsen kelimeyi değiştirme.
9. Yalnızca istenen JSON şemasına uygun yanıt döndür."""

_RESPONSE_SCHEMA: dict[str, Any] = {
    "type": "OBJECT",
    "properties": {
        "ingredients": {"type": "ARRAY", "items": {"type": "STRING"}},
        "allergen_notes": {"type": "ARRAY", "items": {"type": "STRING"}},
        "changes": {
            "type": "ARRAY",
            "items": {
                "type": "OBJECT",
                "properties": {
                    "before": {"type": "STRING"},
                    "after": {"type": "STRING"},
                    "confidence": {
                        "type": "STRING",
                        "enum": ["high", "medium", "low"],
                    },
                },
                "required": ["before", "after", "confidence"],
            },
        },
        "removed_noise": {"type": "ARRAY", "items": {"type": "STRING"}},
    },
    "required": ["ingredients", "allergen_notes", "changes", "removed_noise"],
}

# Çapraz değişimi (ör. fındık -> fıstık) ve silinmesi kritik olan alerjen aileleri.
_ALLERGEN_FAMILIES: dict[str, tuple[str, ...]] = {
    "findik": ("findik", "findig", "hazelnut"),
    "fistik": ("fistik", "fistig", "yer fistig", "yerfistig", "antep fistig", "peanut"),
    "badem": ("badem", "almond"),
    "ceviz": ("ceviz", "walnut"),
    "susam": ("susam", "sesame"),
    "soya": ("soya",),
    "sut": (
        "sut",
        "suttozu",
        "peynir",
        "yogurt",
        "krema",
        "tereyag",
        "sadeyag",
        "kazein",
        "laktoz",
        "milk",
    ),
    "gluten": ("gluten", "bugday", "arpa", "cavdar", "yulaf", "irmik", "wheat"),
    "yumurta": ("yumurta", "egg"),
    "hardal": ("hardal", "mustard"),
    "kereviz": ("kereviz", "celery"),
    "balik": ("balik", "fish"),
}

_ALLERGEN_FAMILY_LABELS_TR: dict[str, str] = {
    "findik": "Fındık",
    "fistik": "Fıstık",
    "badem": "Badem",
    "ceviz": "Ceviz",
    "susam": "Susam",
    "soya": "Soya",
    "sut": "Süt",
    "gluten": "Gluten",
    "yumurta": "Yumurta",
    "hardal": "Hardal",
    "kereviz": "Kereviz",
    "balik": "Balık",
}

_ADDRESS_NOISE_RE = re.compile(
    r"(?:www\.|https?://|@|\bmah\.|\bsokak\s*no|\bcadde\s*no|"
    r"\bmersis|\bisletme\s+kayit|\btuketici\s+iletisim|\b444\s*\d{2}\s*\d{2}|"
    r"\b0\s*800|\b0\s*21[26]\b|\b\d{5}\s+[a-z]+/[a-z]+)",
    re.IGNORECASE,
)
_NON_ALLERGEN_CLAIM_RE = re.compile(
    r"(?:domuz\s*yag|ilave\s+seker\s+icermez|seker\s+ilavesiz|"
    r"koruyucu\s+icermez|renklendirici\s+icermez|trans\s+yag\s+icermez|"
    r"vegan\s+beslenme|helal\s+sertifika)",
    re.IGNORECASE,
)
_PERCENT_RE = re.compile(r"(?:%\s*(\d+(?:[.,]\d+)?)|(\d+(?:[.,]\d+)?)\s*%)")
_DIGIT_GROUP_RE = re.compile(r"\d+(?:[.,]\d+)?")
_WORD_TOKEN_RE = re.compile(r"[a-z]+")
_VOWELS = frozenset("aeiou")
_STOP_TOKENS = frozenset({"ve", "ile", "veya", "en", "az", "icin", "de", "da"})


@dataclass
class LlmCleanupProposal:
    """LLM yanıtından çözümlenen ham öneri."""

    ingredients: list[str] = field(default_factory=list)
    allergen_notes: list[str] = field(default_factory=list)
    changes: list[dict[str, str]] = field(default_factory=list)
    removed_noise: list[str] = field(default_factory=list)


LlmTransportFn = Callable[[str, Settings], LlmCleanupProposal]


def _consonant_skeleton(token: str) -> str:
    """Türkçe sadeleştirilmiş kelimeden sesli harfleri atarak ünsüz iskeletini çıkarır.

    Ör: 'bgdy' -> 'bgdy', 'bugday' -> 'bgdy', 'fndk' -> 'fndk', 'findik' -> 'fndk',
        'fistik' -> 'fstk' (fındık ile fıstık iskeletleri çakışmaz).
    """
    folded = fold_turkish(token)
    letters = "".join(ch for ch in folded if "a" <= ch <= "z")
    skeleton = "".join(ch for ch in letters if ch not in _VOWELS)
    return skeleton or letters


def _word_tokens(text: str) -> list[str]:
    return _WORD_TOKEN_RE.findall(fold_turkish(text))


def _token_grounded_in_raw(
    token: str,
    raw_folded: str,
    raw_tokens: list[str],
    raw_skeletons: set[str],
) -> tuple[bool, bool]:
    """Bir kelimenin ham OCR metninde karşılığı olup olmadığını döndürür.

    Dönüş: (grounded, strong_match)
    - strong_match=True: birebir veya yüksek benzerlikli eşleşme (ör. sut -> süt, yajı -> yağı).
    - strong_match=False ama grounded=True: ünsüz iskeleti veya orta benzerlik (ör. bgdy -> buğday).
    """
    if len(token) <= 2 or token in _STOP_TOKENS:
        return True, True
    if token in raw_folded:
        return True, True

    tok_skel = _consonant_skeleton(token)
    best_ratio = 0.0
    for rt in raw_tokens:
        if rt == token:
            return True, True
        if len(rt) >= 4 and (rt in token or token in rt):
            return True, True
        ratio = SequenceMatcher(None, token, rt).ratio()
        if ratio > best_ratio:
            best_ratio = ratio

    if best_ratio >= 0.72:
        return True, True
    if len(tok_skel) >= 3 and tok_skel in raw_skeletons:
        return True, False
    if best_ratio >= 0.58:
        return True, False

    # Birleşmiş OCR kelimesi kontrolü (ör. 'suttozu' -> 'süt', 'tozu')
    if len(token) >= 3 and any(token in rt for rt in raw_tokens if len(rt) >= len(token) + 2):
        return True, True

    return False, False


def _detect_allergen_families(text: str) -> set[str]:
    """Metinde doğrudan geçen alerjen ailelerini tespit eder."""
    folded = fold_turkish(text)
    tokens = _word_tokens(text)
    found: set[str] = set()
    for family, keywords in _ALLERGEN_FAMILIES.items():
        for kw in keywords:
            if " " in kw:
                if kw in folded:
                    found.add(family)
                    break
            else:
                if any(tok == kw or tok.startswith(kw) for tok in tokens):
                    found.add(family)
                    break
    return found


def _allergen_family_in_raw(
    family: str,
    raw_folded: str,
    raw_tokens: list[str],
    raw_skeletons: set[str],
) -> tuple[bool, bool]:
    """Bir alerjen ailesinin ham OCR metninde doğrudan veya ünsüz iskeletiyle geçip geçmediğini kontrol eder.

    Dönüş: (present, exact_or_strong)
    """
    keywords = _ALLERGEN_FAMILIES[family]
    for kw in keywords:
        if " " in kw:
            if kw in raw_folded:
                return True, True
        else:
            if any(tok == kw or tok.startswith(kw) for tok in raw_tokens):
                return True, True

    # Ünsüz iskeleti eşleşmesi (ör. 'fndk' -> findik, ama 'findik' ASLA 'fistik' eşleşmez!)
    for kw in keywords:
        if " " in kw or len(kw) < 4:
            continue
        kw_skel = _consonant_skeleton(kw)
        if len(kw_skel) >= 3 and kw_skel in raw_skeletons:
            return True, False

    return False, False


def _extract_percentage_numbers(text: str) -> set[str]:
    nums: set[str] = set()
    for match in _PERCENT_RE.finditer(text):
        raw_num = match.group(1) or match.group(2)
        if raw_num:
            nums.add(raw_num.replace(",", "."))
    return nums


def _extract_raw_number_tokens(raw_text: str) -> set[str]:
    nums: set[str] = set()
    for token in _DIGIT_GROUP_RE.findall(raw_text):
        normalized = token.replace(",", ".")
        nums.add(normalized)
        nums.add(normalized.split(".")[0])
    return nums


def _find_uncertain_from_ocr_lines(
    ingredients: list[str],
    uncertain_ocr_lines: list[str],
) -> set[str]:
    """Düşük güvenli PaddleOCR satırlarıyla örtüşen bileşenleri bulur."""
    if not ingredients or not uncertain_ocr_lines:
        return set()

    uncertain_tokens = set()
    for line in uncertain_ocr_lines:
        for tok in _word_tokens(line):
            if len(tok) >= 4 and tok not in _STOP_TOKENS:
                uncertain_tokens.add(tok)

    if not uncertain_tokens:
        return set()

    flagged: set[str] = set()
    for item in ingredients:
        item_tokens = [t for t in _word_tokens(item) if len(t) >= 4 and t not in _STOP_TOKENS]
        if not item_tokens:
            continue
        overlap = sum(
            1
            for tok in item_tokens
            if tok in uncertain_tokens
            or any(SequenceMatcher(None, tok, ut).ratio() >= 0.78 for ut in uncertain_tokens)
        )
        if overlap >= max(1, len(item_tokens) // 2):
            flagged.add(item)
    return flagged


def _looks_like_address_noise(item: str) -> bool:
    return is_address_or_metadata_noise(item)


def _is_non_allergen_dietary_claim(note: str) -> bool:
    """'Domuz yağı yoktur / ilave şeker içermez' gibi alerjen olmayan beyanları ayırır.

    İçinde gerçek alerjen ailesi (süt, fındık, gluten vb.) geçiyorsa asla silmez.
    """
    folded = fold_turkish(note)
    if not _NON_ALLERGEN_CLAIM_RE.search(folded):
        return False
    return not bool(_detect_allergen_families(note))


def _resolve_api_key(settings: Settings) -> str | None:
    return (
        (settings.llm_api_key or "").strip()
        or os.getenv("LLM_API_KEY", "").strip()
        or os.getenv("GEMINI_API_KEY", "").strip()
        or None
    )


def _redact_secret(message: str, secret: str | None) -> str:
    """Hata veya log metninde API anahtarı geçme olasılığına karşı gizler."""
    redacted = re.sub(r"AIza[0-9A-Za-z_\-]{10,}", "[REDACTED]", message)
    if secret and len(secret) >= 6:
        redacted = redacted.replace(secret, "[REDACTED]")
    return redacted


def _call_gemini_cleanup(
    raw_text: str,
    settings: Settings,
    *,
    http_client: httpx.Client | None = None,
) -> LlmCleanupProposal:
    """Gemini REST API'ye yalnızca ham OCR metnini gönderir ve katı JSON önerisi alır.

    Geçici 5xx (ör. 503) yanıtında toplam zaman aşımı bütçesini aşmadan en fazla
    1 kez kısa beklemeyle yeniden dener; 4xx veya zaman aşımında tekrar denemez.
    """
    api_key = _resolve_api_key(settings)
    if not api_key:
        raise RuntimeError("LLM API anahtarı tanımlı değil.")

    url = (
        f"{settings.llm_base_url.rstrip('/')}/models/"
        f"{settings.llm_model}:generateContent"
    )
    generation_config: dict[str, Any] = {
        "temperature": 0.0,
        "responseMimeType": "application/json",
        "responseSchema": _RESPONSE_SCHEMA,
    }
    if settings.llm_thinking_level:
        generation_config["thinkingConfig"] = {
            "thinkingLevel": settings.llm_thinking_level
        }

    payload = {
        "systemInstruction": {"parts": [{"text": _SYSTEM_PROMPT}]},
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": (
                            "Aşağıdaki ham PaddleOCR metninden yalnızca Türkçe içindekiler "
                            "bileşenlerini ve Türkçe alerjen uyarılarını ayıklayıp OCR "
                            "hatalarını düzelt:\n\n"
                            f"{raw_text}"
                        )
                    }
                ],
            }
        ],
        "generationConfig": generation_config,
    }
    headers = {
        "Content-Type": "application/json",
        "x-goog-api-key": api_key,
    }

    total_budget = max(1.0, float(settings.llm_timeout_seconds))
    backoff = max(0.0, min(1.5, float(settings.llm_retry_backoff_seconds)))
    deadline = time.monotonic() + total_budget

    def _execute(client: httpx.Client) -> httpx.Response:
        response: httpx.Response | None = None
        for attempt in range(2):
            remaining = deadline - time.monotonic()
            if remaining <= 0.25:
                raise httpx.ReadTimeout("LLM toplam zaman aşımı bütçesi doldu.")
            response = client.post(
                url,
                headers=headers,
                json=payload,
                timeout=remaining,
            )
            if 500 <= response.status_code < 600 and attempt == 0:
                # Yalnızca ikinci deneme için yeterli bütçe kaldıysa kısa bekle ve 1 kez tekrarla
                remaining_after = deadline - time.monotonic()
                if remaining_after > backoff + 1.0:
                    if backoff > 0:
                        time.sleep(backoff)
                    continue
            break
        assert response is not None
        response.raise_for_status()
        return response

    if http_client is not None:
        response = _execute(http_client)
    else:
        with httpx.Client(timeout=total_budget) as client:
            response = _execute(client)
    body = response.json()

    candidates = body.get("candidates") or []
    if not candidates:
        raise ValueError("LLM yanıtında aday çıktı yok.")
    parts = ((candidates[0].get("content") or {}).get("parts")) or []
    text_blob = "".join(part.get("text", "") for part in parts if isinstance(part, dict)).strip()
    if not text_blob:
        raise ValueError("LLM yanıt metni boş.")

    data = json.loads(text_blob)
    if not isinstance(data, dict):
        raise ValueError("LLM JSON çıktısı nesne biçiminde değil.")

    return LlmCleanupProposal(
        ingredients=[
            str(item).strip()
            for item in (data.get("ingredients") or [])
            if str(item).strip()
        ],
        allergen_notes=[
            str(item).strip()
            for item in (data.get("allergen_notes") or [])
            if str(item).strip()
        ],
        changes=[
            {
                "before": str(ch.get("before", "")).strip(),
                "after": str(ch.get("after", "")).strip(),
                "confidence": str(ch.get("confidence", "medium")).strip().lower(),
            }
            for ch in (data.get("changes") or [])
            if isinstance(ch, dict)
        ],
        removed_noise=[
            str(item).strip()
            for item in (data.get("removed_noise") or [])
            if str(item).strip()
        ],
    )


def validate_and_merge_llm_proposal(
    *,
    raw_text: str,
    rule_based: ParsedLabelData,
    proposal: LlmCleanupProposal,
    uncertain_ocr_lines: list[str] | None = None,
) -> ParsedLabelData:
    """LLM önerisini katı Python güvenlik kurallarıyla denetler ve güvenli şekilde birleştirir.

    - Besin değerlerine (nutrition, normalized_per_100) kesinlikle dokunmaz.
    - Yeni/değişmiş E-kodu, yeni yüzde, çapraz alerjen dönüşümü veya ham OCR'da karşılığı
      olmayan uydurma bileşenleri engeller.
    - Alerjen silinmesini önler ve şüpheli düzeltmeleri uncertain_ingredients listesine ekler.
    """
    cleaned_raw = clean_ocr_text(raw_text)
    raw_folded = fold_turkish(cleaned_raw)
    raw_tokens = _word_tokens(cleaned_raw)
    raw_skeletons = {
        _consonant_skeleton(tok) for tok in raw_tokens if len(_consonant_skeleton(tok)) >= 3
    }
    raw_numbers = _extract_raw_number_tokens(cleaned_raw)
    raw_ecode_digits = {
        re.sub(r"\D", "", mention.code) for mention in extract_e_codes(cleaned_raw)
    }
    raw_all_34_digits = set(re.findall(r"\b\d{3,4}\b", cleaned_raw))
    allowed_ecode_digits = raw_ecode_digits | raw_all_34_digits

    audit_notes: list[str] = []
    uncertain_items: list[str] = []
    accepted_ingredients: list[str] = []
    seen_folded: set[str] = set()

    # LLM'in kendi bildirdiği düşük/orta güvenli değişiklikler
    low_conf_afters: list[str] = []
    for ch in proposal.changes:
        conf = ch.get("confidence", "medium")
        after_folded = fold_turkish(ch.get("after", ""))
        before_folded = fold_turkish(ch.get("before", ""))
        if conf in ("low", "medium") and after_folded and after_folded != before_folded:
            low_conf_afters.append(after_folded)

    # Kural tabanlı listedeki gıda maddeleri (aşırı silme kontrolü için)
    clean_rule_ingredients = [
        item
        for item in rule_based.ingredients
        if not _looks_like_address_noise(item) and not _is_non_ingredient_claim(item)
    ]
    real_food_rule_ingredients = [
        item for item in clean_rule_ingredients if has_food_signal(item)
    ]

    for raw_item in proposal.ingredients:
        # Parantez dışındaki yanlış birleşmeleri koruyarak temizle
        sub_items = split_ingredients_respecting_parens(raw_item) or [raw_item]
        for candidate in sub_items:
            repaired = repair_ingredient_punctuation(candidate)
            item, _ = restore_turkish_diacritics(repaired)
            if not item or _looks_like_address_noise(item) or _is_non_ingredient_claim(item):
                continue

            item_folded = fold_turkish(item)
            if item_folded in seen_folded:
                continue

            # 1) E-kodu rakam değişimi / uydurma E-kodu kilidi (E322 -> E332 engeli)
            item_ecodes = extract_e_codes(item)
            invalid_ecodes = [
                m.code
                for m in item_ecodes
                if re.sub(r"\D", "", m.code) not in allowed_ecode_digits
            ]
            if invalid_ecodes:
                audit_notes.append(
                    f"Ham OCR'da doğrulanamayan E-kodu engellendi ({', '.join(invalid_ecodes)})."
                )
                # Aynı öğeyi kural tabanlı listede bulabilirsek geri koy
                fallback_match = next(
                    (
                        rb
                        for rb in clean_rule_ingredients
                        if SequenceMatcher(None, fold_turkish(rb), item_folded).ratio() >= 0.55
                    ),
                    None,
                )
                if fallback_match and fold_turkish(fallback_match) not in seen_folded:
                    accepted_ingredients.append(fallback_match)
                    seen_folded.add(fold_turkish(fallback_match))
                    uncertain_items.append(fallback_match)
                continue

            # 2) Uydurma yüzde kontrolü (%28 ham OCR'da yoksa yüzde parçasını reddet)
            item_percents = _extract_percentage_numbers(item)
            ungrounded_percents = [
                p for p in item_percents if p not in raw_numbers and p.split(".")[0] not in raw_numbers
            ]
            if ungrounded_percents:
                audit_notes.append(
                    f"Ham OCR'da geçmeyen yüzde değeri nedeniyle '{item}' şüpheli sayılıp atlandı."
                )
                continue

            # 3) Alerjen çapraz değişimi ve uydurma alerjen kilidi (fındık -> fıstık engeli)
            item_allergens = _detect_allergen_families(item)
            blocked_allergen = False
            weak_allergen_repair = False
            for family in item_allergens:
                present, strong = _allergen_family_in_raw(
                    family, raw_folded, raw_tokens, raw_skeletons
                )
                if not present:
                    blocked_allergen = True
                    label = _ALLERGEN_FAMILY_LABELS_TR.get(family, family)
                    audit_notes.append(
                        f"Ham OCR'da bulunmayan alerjen dönüşümü engellendi ({label}: '{item}')."
                    )
                    break
                if not strong:
                    weak_allergen_repair = True

            if blocked_allergen:
                # Kural tabanlı karşılık varsa (ör. orijinal 'Fındık') onu koru
                fallback_match = next(
                    (
                        rb
                        for rb in clean_rule_ingredients
                        if SequenceMatcher(None, fold_turkish(rb), item_folded).ratio() >= 0.50
                    ),
                    None,
                )
                if fallback_match and fold_turkish(fallback_match) not in seen_folded:
                    accepted_ingredients.append(fallback_match)
                    seen_folded.add(fold_turkish(fallback_match))
                    uncertain_items.append(fallback_match)
                continue

            # 4) Ham OCR'da dayanak kontrolü (şeker -> şeker, tuz gibi uydurma maddeyi engelle)
            content_tokens = [
                t for t in _word_tokens(item) if len(t) >= 3 and t not in _STOP_TOKENS
            ]
            if content_tokens:
                grounded_flags = [
                    _token_grounded_in_raw(tok, raw_folded, raw_tokens, raw_skeletons)
                    for tok in content_tokens
                ]
                grounded_count = sum(1 for g, _ in grounded_flags if g)
                strong_count = sum(1 for _, s in grounded_flags if s)
                if grounded_count == 0 or (len(content_tokens) >= 2 and grounded_count / len(content_tokens) < 0.5):
                    audit_notes.append(
                        f"Ham OCR metninde karşılığı olmayan ekleme engellendi: '{item}'."
                    )
                    continue
                weak_word_repair = strong_count < len(content_tokens)
            else:
                weak_word_repair = False

            accepted_ingredients.append(item)
            seen_folded.add(item_folded)

            # Şüpheli / kullanıcı onayı gerektiren düzeltme kontrolü
            flagged_by_llm_conf = any(
                after in item_folded or item_folded in after for after in low_conf_afters
            )
            if weak_allergen_repair or weak_word_repair or flagged_by_llm_conf:
                uncertain_items.append(item)
                if weak_allergen_repair:
                    audit_notes.append(
                        f"Alerjen düzeltmesi kullanıcı onayı gerektiriyor: '{item}'."
                    )

    # 5) Aşırı silme / boş sonuç kontrolü
    if not accepted_ingredients:
        # LLM gürültüyü (adres/firma/yabancı dil) ayıklayıp metinde hiç gıda bileşeni
        # bulunmadığını bildirdiyse ve kural tabanlı tarafta da gerçek gıda bileşeni
        # yoksa LLM'in temiz boş sonucuna güven (adresleri geri koyma!).
        if not proposal.ingredients and proposal.removed_noise and not real_food_rule_ingredients:
            missing_fields = list(rule_based.missing_fields)
            if "ingredients" not in missing_fields:
                missing_fields.insert(0, "ingredients")
            return rule_based.model_copy(
                update={
                    "ingredients_raw": None,
                    "ingredients": [],
                    "additives": [],
                    "missing_fields": missing_fields,
                    "requires_user_review": True,
                    "cleanup_source": "llm",
                    "uncertain_ingredients": [],
                    "llm_audit_notes": list(
                        dict.fromkeys(
                            audit_notes
                            + [
                                "Metinde gıda bileşeni bulunamadı; gürültü ayıklandı: "
                                + ", ".join(proposal.removed_noise[:4])
                            ]
                        )
                    ),
                }
            )
        return _attach_ocr_uncertainty(
            rule_based,
            uncertain_ocr_lines=uncertain_ocr_lines,
            extra_notes=audit_notes + ["LLM geçerli bileşen üretmediği için kural tabanlı sonuç kullanıldı."],
        )

    if len(real_food_rule_ingredients) >= 4 and len(accepted_ingredients) < max(
        2, int(len(real_food_rule_ingredients) * 0.45)
    ):
        return _attach_ocr_uncertainty(
            rule_based,
            uncertain_ocr_lines=uncertain_ocr_lines,
            extra_notes=audit_notes
            + [
                "LLM kural tabanlı sonuca göre aşırı içerik sildiği için kural tabanlı sonuç korundu."
            ],
        )

    # 6) Silinen potansiyel gıda maddelerini denetim notuna ekle
    accepted_joined = " ".join(accepted_ingredients)
    accepted_tokens_all = set(_word_tokens(accepted_joined))
    dropped_candidates: list[str] = []
    for rb_item in clean_rule_ingredients:
        rb_tokens = [t for t in _word_tokens(rb_item) if len(t) >= 4 and t not in _STOP_TOKENS]
        if not rb_tokens:
            continue
        if not any(
            t in accepted_tokens_all
            or any(SequenceMatcher(None, t, at).ratio() >= 0.72 for at in accepted_tokens_all)
            for t in rb_tokens
        ):
            dropped_candidates.append(rb_item)
    if dropped_candidates:
        preview = ", ".join(dropped_candidates[:3])
        audit_notes.append(
            f"LLM tarafından çıkarılan bölümler kontrol edilebilir: {preview}."
        )

    # 7) Alerjen birleştirme ve alerjen silinmesine karşı koruma
    validated_llm_allergens: list[str] = []
    for note in proposal.allergen_notes:
        note_clean, _ = restore_turkish_diacritics(note.strip())
        if (
            not note_clean
            or _looks_like_address_noise(note_clean)
            or _is_non_allergen_dietary_claim(note_clean)
        ):
            continue
        note_families = _detect_allergen_families(note_clean)
        # Alerjen notunda uydurma alerjen ailesi varsa engelle
        if any(
            not _allergen_family_in_raw(fam, raw_folded, raw_tokens, raw_skeletons)[0]
            for fam in note_families
        ):
            audit_notes.append(
                f"Ham OCR'da bulunmayan alerjen uyarısı engellendi: '{note_clean}'."
            )
            continue
        validated_llm_allergens.append(note_clean)

    # Python ayrıştırıcısının yakaladığı alerjen aileleri asla silinmez
    rule_allergen_families = _detect_allergen_families(
        " ".join(rule_based.allergens + clean_rule_ingredients)
    )
    merged_allergens: list[str] = []
    seen_allergens: set[str] = set()
    for entry in validated_llm_allergens + _extract_allergens("\n".join(validated_llm_allergens)):
        key = fold_turkish(entry)
        if key and key not in seen_allergens:
            merged_allergens.append(entry)
            seen_allergens.add(key)

    llm_combined_families = _detect_allergen_families(
        " ".join(accepted_ingredients + merged_allergens)
    )
    missing_allergen_families = rule_allergen_families - llm_combined_families
    if missing_allergen_families:
        # Kural tabanlı alerjen satırlarını ve gerekirse silinen alerjen bileşenini koru
        for rb_allergen in rule_based.allergens:
            key = fold_turkish(rb_allergen)
            if key and key not in seen_allergens:
                merged_allergens.append(rb_allergen)
                seen_allergens.add(key)
        still_missing = missing_allergen_families - _detect_allergen_families(
            " ".join(accepted_ingredients + merged_allergens)
        )
        if still_missing:
            for rb_item in clean_rule_ingredients:
                if _detect_allergen_families(rb_item) & still_missing:
                    rb_key = fold_turkish(rb_item)
                    if rb_key not in seen_folded:
                        accepted_ingredients.append(rb_item)
                        seen_folded.add(rb_key)
                        uncertain_items.append(rb_item)
        labels = ", ".join(
            _ALLERGEN_FAMILY_LABELS_TR.get(f, f) for f in sorted(missing_allergen_families)
        )
        audit_notes.append(
            f"Ham OCR'da geçen alerjen bilgisi silinmeye karşı korundu ({labels})."
        )
    elif not merged_allergens and rule_based.allergens:
        merged_allergens = list(rule_based.allergens)

    # Düşük güvenli OCR satırlarıyla örtüşen maddeleri de belirsiz listesine ekle
    ocr_uncertain = _find_uncertain_from_ocr_lines(
        accepted_ingredients, uncertain_ocr_lines or []
    )
    for item in accepted_ingredients:
        if item in ocr_uncertain and item not in uncertain_items:
            uncertain_items.append(item)

    if proposal.removed_noise:
        audit_notes.append(
            "Gürültü temizlendi: " + ", ".join(proposal.removed_noise[:4])
        )

    final_ingredients_raw = ", ".join(accepted_ingredients)
    # Katkı maddeleri (E-kodları) her zaman deterministik Python fonksiyonuyla çıkarılır
    final_additives = extract_e_codes(final_ingredients_raw)

    missing_fields = [f for f in rule_based.missing_fields if f != "ingredients"]
    if not accepted_ingredients and "ingredients" not in missing_fields:
        missing_fields.insert(0, "ingredients")

    return rule_based.model_copy(
        update={
            "ingredients_raw": final_ingredients_raw,
            "ingredients": accepted_ingredients,
            "allergens": merged_allergens,
            "additives": final_additives,
            "missing_fields": missing_fields,
            "requires_user_review": (
                rule_based.requires_user_review
                or bool(uncertain_items)
                or bool(missing_allergen_families)
            ),
            "cleanup_source": "llm",
            "uncertain_ingredients": list(dict.fromkeys(uncertain_items)),
            "llm_audit_notes": list(dict.fromkeys(audit_notes)),
        }
    )


def _attach_ocr_uncertainty(
    parsed: ParsedLabelData,
    *,
    uncertain_ocr_lines: list[str] | None,
    extra_notes: list[str] | None = None,
) -> ParsedLabelData:
    """LLM kapalı veya fallback olduğunda bile düşük güvenli OCR satırlarını kapsüllerde işaretler."""
    ocr_uncertain = _find_uncertain_from_ocr_lines(
        parsed.ingredients, uncertain_ocr_lines or []
    )
    uncertain_list = list(dict.fromkeys(list(parsed.uncertain_ingredients) + [
        item for item in parsed.ingredients if item in ocr_uncertain
    ]))
    notes = list(dict.fromkeys(list(parsed.llm_audit_notes) + (extra_notes or [])))
    if uncertain_list == parsed.uncertain_ingredients and notes == parsed.llm_audit_notes:
        return parsed
    return parsed.model_copy(
        update={
            "uncertain_ingredients": uncertain_list,
            "llm_audit_notes": notes,
        }
    )


def refine_parsed_label_with_llm(
    *,
    raw_text: str,
    rule_based: ParsedLabelData,
    uncertain_ocr_lines: list[str] | None = None,
    settings: Settings | None = None,
    transport: LlmTransportFn | None = None,
) -> ParsedLabelData:
    """Opsiyonel LLM metin temizleyiciyi çalıştırır; hata/kapalı durumda kural tabanlı sonucu korur."""
    cfg = settings or get_settings()
    if not cfg.llm_cleanup_enabled:
        return _attach_ocr_uncertainty(
            rule_based, uncertain_ocr_lines=uncertain_ocr_lines
        )

    cleaned_raw = clean_ocr_text(raw_text)
    if not cleaned_raw or len(cleaned_raw) < 12:
        return _attach_ocr_uncertainty(
            rule_based, uncertain_ocr_lines=uncertain_ocr_lines
        )

    if transport is None and not _resolve_api_key(cfg):
        logger.warning("LLM temizleme açık ancak API anahtarı bulunamadı; kural tabanlı parser kullanılıyor.")
        return _attach_ocr_uncertainty(
            rule_based,
            uncertain_ocr_lines=uncertain_ocr_lines,
            extra_notes=["LLM API anahtarı tanımlı olmadığı için kural tabanlı ayrıştırma kullanıldı."],
        )

    caller = transport or _call_gemini_cleanup
    try:
        proposal = caller(cleaned_raw, cfg)
        return validate_and_merge_llm_proposal(
            raw_text=cleaned_raw,
            rule_based=rule_based,
            proposal=proposal,
            uncertain_ocr_lines=uncertain_ocr_lines,
        )
    except Exception as exc:  # noqa: BLE001 - Fail-open fallback garantisi
        safe_err = _redact_secret(str(exc), _resolve_api_key(cfg))
        logger.warning(
            "LLM temizleyici başarısız oldu, kural tabanlı sonuca dönüldü: %s",
            safe_err,
        )
        return _attach_ocr_uncertainty(
            rule_based,
            uncertain_ocr_lines=uncertain_ocr_lines,
            extra_notes=["LLM servisine ulaşılamadığı için kural tabanlı ayrıştırma kullanıldı."],
        )
