"""İçindekiler ve besin değerleri ayrıştırmasını birleştiren servis."""

from __future__ import annotations

from app.parser.ingredients import parse_ingredients_text
from app.parser.normalizer import clean_ocr_text, restore_turkish_diacritics
from app.parser.nutrition import parse_nutrition_text
from app.schemas.label import NutritionFacts, ParsedLabelData

_CORE_NUTRIENT_FIELDS = (
    "energy_kcal",
    "fat_g",
    "saturated_fat_g",
    "carbohydrate_g",
    "sugar_g",
    "protein_g",
    "salt_g",
)


def _collect_missing_fields(
    ingredients: list[str],
    nutrition: NutritionFacts,
) -> list[str]:
    """Eksik kalan temel etiket alanlarını listeler."""
    missing: list[str] = []
    if not ingredients:
        missing.append("ingredients")
    for field_name in _CORE_NUTRIENT_FIELDS:
        if getattr(nutrition, field_name) is None:
            missing.append(field_name)
    return missing


def parse_label_texts(
    combined_text: str | None = None,
    ingredients_text: str | None = None,
    nutrition_text: str | None = None,
) -> ParsedLabelData:
    """Tek bir birleşik OCR çıktısını veya ayrı içindekiler/besin metinlerini ayrıştırır."""
    clean_combined = clean_ocr_text(combined_text or "")
    clean_ing = clean_ocr_text(ingredients_text or "")
    clean_nut = clean_ocr_text(nutrition_text or "")

    ing_source = clean_ing or clean_combined
    nut_source = clean_nut or clean_combined

    ing_result = parse_ingredients_text(
        ing_source,
        assume_direct_ingredients_list=bool(clean_ing and not clean_combined),
    )
    nut_result = parse_nutrition_text(nut_source)

    missing_fields = _collect_missing_fields(
        ing_result.ingredients, nut_result.nutrition
    )

    warnings = list(dict.fromkeys(ing_result.warnings + nut_result.warnings))
    if missing_fields:
        warnings.append(
            "Bazı temel alanlar metinden çıkarılamadı ("
            + ", ".join(missing_fields)
            + "); gerekirse veriyi kontrol edip tamamlayın."
        )

    # OCR'da düşen Türkçe diakritikleri (ş, ğ, ö, İ, ç) yalnızca görünen
    # içindekiler/alerjen metninde sözlükten geri yükle; ham OCR metni korunur.
    ingredients: list[str] = []
    diacritic_fix_count = 0
    for item in ing_result.ingredients:
        restored, count = restore_turkish_diacritics(item)
        ingredients.append(restored)
        diacritic_fix_count += count
    allergens: list[str] = []
    for item in ing_result.allergens:
        restored, count = restore_turkish_diacritics(item)
        allergens.append(restored)
        diacritic_fix_count += count
    ingredients_raw = ing_result.ingredients_raw
    if ingredients_raw:
        ingredients_raw, count = restore_turkish_diacritics(ingredients_raw)
        diacritic_fix_count += count
    if diacritic_fix_count:
        warnings.append(
            f"{diacritic_fix_count} kelimede OCR'da düşen Türkçe karakterler "
            "sözlükten geri yüklendi; ham OCR metni değiştirilmedi."
        )

    requires_review = (
        nut_result.requires_user_review
        or not ing_result.ingredients
        or bool(missing_fields)
    )

    raw_parts = [p for p in (clean_combined, clean_ing, clean_nut) if p]
    raw_joined = "\n---\n".join(dict.fromkeys(raw_parts))

    return ParsedLabelData(
        raw_text=raw_joined,
        ingredients_raw=ingredients_raw,
        ingredients=ingredients,
        allergens=allergens,
        additives=ing_result.additives,
        nutrition=nut_result.nutrition,
        normalized_per_100=nut_result.normalized_per_100,
        missing_fields=missing_fields,
        warnings=warnings,
        requires_user_review=requires_review,
    )
