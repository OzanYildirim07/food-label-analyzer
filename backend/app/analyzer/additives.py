"""Katkı maddeleri ve dikkat edilmesi gereken bileşenlerin analizi."""

from __future__ import annotations

import re

from app.analyzer.knowledge_base import KnowledgeBase
from app.parser.normalizer import fold_turkish
from app.schemas.analysis import AdditiveAnalysis, IngredientWatchItem
from app.schemas.label import ParsedLabelData

_SWEETENER_CODES = {"E950", "E951", "E952", "E954", "E955", "E960", "E961"}

_INGREDIENT_WATCH_RULES: list[tuple[tuple[str, ...], str, str, str]] = [
    (
        ("glikoz surubu", "fruktoz surubu", "glikoz-fruktoz", "yuksek fruktozlu misir", "invert seker"),
        "Glikoz/Fruktoz Şurubu veya İnvert Şeker",
        "İlave rafine şeker şurubu içeriyor; serbest şeker alımını hızla artırabilir.",
        "caution",
    ),
    (
        ("palm yagi", "hurma yagi"),
        "Palm Yağı",
        "Doymuş yağ oranı yüksek bitkisel yağ türüdür; toplam doymuş yağ miktarıyla birlikte değerlendirilmelidir.",
        "caution",
    ),
    (
        ("kismi hidrojene", "hidrojene bitkisel"),
        "Hidrojene Bitkisel Yağ",
        "İşleme yöntemine göre trans veya yüksek doymuş yağ içerebilir; etiket yağ profilini kontrol etmek önemlidir.",
        "caution",
    ),
    (
        ("aroma verici", "aroma vericiler"),
        "Aroma Vericiler",
        "Ürüne tat veya koku kazandırmak için eklenen aroma bileşenleri içerir.",
        "info",
    ),
]


def analyze_additives(
    parsed: ParsedLabelData,
    kb: KnowledgeBase,
) -> tuple[list[AdditiveAnalysis], set[str], bool]:
    """E-kodları ve içindekiler metninden katkı maddelerini eşleştirir ve açıklar."""
    results: list[AdditiveAnalysis] = []
    seen_codes: set[str] = set()
    used_sources: set[str] = set()
    has_non_nutritive_sweetener = False

    # 1. Ayrıştırılmış E-kodları üzerinden eşleştirme
    for mention in parsed.additives:
        lookup_key = mention.code.upper()
        if lookup_key in seen_codes:
            continue
        seen_codes.add(lookup_key)

        if lookup_key in _SWEETENER_CODES:
            has_non_nutritive_sweetener = True

        record = kb.additives_by_code.get(lookup_key)
        if record:
            src_ids = list(record.get("source_ids", []))
            used_sources.update(src_ids)
            results.append(
                AdditiveAnalysis(
                    code=record["code"],
                    name_tr=record["name_tr"],
                    matched_by="e_code",
                    raw_text=mention.raw_text,
                    category=record["category"],
                    purpose_tr=record["purpose_tr"],
                    function_tr=record["function_tr"],
                    typical_products=list(record.get("typical_products", [])),
                    caution_level=record.get("caution_level", "unknown"),
                    safety_note_tr=record["safety_note_tr"],
                    source_ids=src_ids,
                )
            )
        else:
            results.append(
                AdditiveAnalysis(
                    code=mention.code,
                    name_tr=f"Tanımlanmamış Katkı ({mention.code})",
                    matched_by="e_code",
                    raw_text=mention.raw_text,
                    category="Bilinmiyor",
                    purpose_tr="Bu E-kodu henüz yerel bilgi sisteminde kayıtlı değildir.",
                    function_tr="Otomatik işlev bilgisi bulunamadı.",
                    typical_products=[],
                    caution_level="unknown",
                    safety_note_tr=(
                        "Sistemde kayıtlı bilgi bulunmadığı için güvenlik yorumu üretilmedi; "
                        "Türk Gıda Kodeksi Gıda Katkı Maddeleri Yönetmeliği üzerinden kontrol edilebilir."
                    ),
                    source_ids=["tgk_additives"],
                )
            )
            used_sources.add("tgk_additives")

    # 2. E-kodu yazmayıp adı geçen katkıları içindekiler metninden yakala
    folded_ingredients = fold_turkish(parsed.ingredients_raw or " ".join(parsed.ingredients))
    if folded_ingredients:
        for record in kb.additives_list:
            code_upper = record["code"].upper()
            if code_upper in seen_codes:
                continue

            for alias in record.get("aliases", []):
                folded_alias = fold_turkish(alias)
                if re.search(rf"\b{re.escape(folded_alias)}\b", folded_ingredients):
                    seen_codes.add(code_upper)
                    if code_upper in _SWEETENER_CODES:
                        has_non_nutritive_sweetener = True
                    src_ids = list(record.get("source_ids", []))
                    used_sources.update(src_ids)
                    results.append(
                        AdditiveAnalysis(
                            code=record["code"],
                            name_tr=record["name_tr"],
                            matched_by="ingredient_name",
                            raw_text=alias,
                            category=record["category"],
                            purpose_tr=record["purpose_tr"],
                            function_tr=record["function_tr"],
                            typical_products=list(record.get("typical_products", [])),
                            caution_level=record.get("caution_level", "unknown"),
                            safety_note_tr=record["safety_note_tr"],
                            source_ids=src_ids,
                        )
                    )
                    break

    return results, used_sources, has_non_nutritive_sweetener


def extract_ingredient_watch_items(
    parsed: ParsedLabelData,
) -> list[IngredientWatchItem]:
    """İçindekiler listesinde özel dikkat gerektirebilecek bileşenleri tespit eder."""
    text = fold_turkish(parsed.ingredients_raw or " ".join(parsed.ingredients))
    if not text:
        return []

    found: list[IngredientWatchItem] = []
    for keywords, title_tr, explanation_tr, level in _INGREDIENT_WATCH_RULES:
        for kw in keywords:
            if kw in text:
                found.append(
                    IngredientWatchItem(
                        keyword=kw,
                        title_tr=title_tr,
                        explanation_tr=explanation_tr,
                        level=level,  # type: ignore[arg-type]
                    )
                )
                break
    return found
