"""Aşama 4 kategori bazlı analiz motoru, katkı maddeleri ve puanlama testleri."""

import pytest

from app.analyzer import analyze_label, get_knowledge_base, infer_category, list_categories
from app.parser import parse_label_texts


def test_knowledge_base_loads_seven_categories_and_core_additives() -> None:
    """Başlangıçtaki 7 ürün kategorisi, kaynaklar ve temel E-kodları yüklenmelidir."""
    kb = get_knowledge_base()
    categories = list_categories(kb)

    assert len(categories) == 7
    expected_ids = {
        "chocolate_wafer",
        "biscuit_cracker",
        "milk_dairy",
        "yogurt_ayran",
        "chips_savory_snacks",
        "juice_beverages",
        "instant_soups_packaged",
    }
    assert {c.id for c in categories} == expected_ids

    for code in ("E100", "E202", "E300", "E322", "E330"):
        assert code in kb.additives_by_code

    assert "tgk_nutrition_claims" in kb.sources_by_id
    assert "who_sugars_sodium_sfa" in kb.sources_by_id


def test_chocolate_and_plain_yogurt_receive_distinct_scores_and_breakdowns() -> None:
    """Çikolata ve yoğurt kendi kategori kuralları ve ağırlıklarıyla değerlendirilmelidir."""
    chocolate_parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Şeker, kakao yağı, tam yağlı süt tozu, palm yağı, emülgatör (E322), PGPR (E476).\n"
            "Besin Değerleri (100 g için)\n"
            "Enerji: 540 kcal\nYağ: 32 g\nDoymuş yağ: 18 g\n"
            "Karbonhidrat: 55 g\nŞeker: 46 g\nLif: 2,5 g\nProtein: 6 g\nTuz: 0,2 g"
        )
    )
    yogurt_parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Pastörize inek sütü, yoğurt kültürü.\n"
            "Besin Değerleri (100 g için)\n"
            "Enerji: 62 kcal\nYağ: 3,2 g\nDoymuş yağ: 2,0 g\n"
            "Karbonhidrat: 4,6 g\nŞeker: 4,6 g\nProtein: 3,6 g\nTuz: 0,12 g"
        )
    )

    choc_result = analyze_label(chocolate_parsed, category_id="chocolate_wafer")
    yogurt_result = analyze_label(yogurt_parsed, category_id="yogurt_ayran")

    assert choc_result.score_status == "scored"
    assert yogurt_result.score_status == "scored"
    assert choc_result.overall_score is not None
    assert yogurt_result.overall_score is not None
    assert yogurt_result.overall_score > choc_result.overall_score
    assert len(choc_result.score_breakdown) == 6
    assert choc_result.sources_used
    assert any(w.keyword == "palm yagi" for w in choc_result.ingredient_watch_items)


def test_low_caution_additives_do_not_trigger_false_harm_warnings() -> None:
    """E300 veya E322 gibi güvenli kabul edilen katkılar otomatik zarar uyarısı vermemelidir."""
    parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Tam buğday unu, bitkisel yağ, askorbik asit, emülgatör (E322), E999.\n"
            "Besin Değerleri (100 g için)\n"
            "Enerji: 410 kcal\nYağ: 12 g\nDoymuş yağ: 1,4 g\n"
            "Karbonhidrat: 62 g\nŞeker: 4,0 g\nLif: 6,5 g\nProtein: 13 g\nTuz: 0,3 g"
        )
    )

    result = analyze_label(parsed, category_id="biscuit_cracker")

    by_code = {a.code: a for a in result.additives}
    assert "E300" in by_code and by_code["E300"].matched_by == "ingredient_name"
    assert "E322" in by_code and by_code["E322"].caution_level == "low"
    assert "E999" in by_code and by_code["E999"].caution_level == "unknown"
    assert not any("katkı maddeleri içerir" in c for c in result.cautions)

    claim_map = {c.claim_id: c for c in result.nutrition_claims}
    assert claim_map["low_sugar"].meets_criteria is True
    assert claim_map["high_fiber"].meets_criteria is True
    assert claim_map["source_of_protein"].meets_criteria is True


def test_beverage_with_artificial_sweetener_applies_nutri_score_penalty() -> None:
    """İçecekte tatlandırıcı varsa Nutri-Score 2024 yaklaşımı doğrultusunda puan düşmelidir."""
    base_drink = parse_label_texts(
        combined_text=(
            "İçindekiler: Su, sitrik asit (E330).\n"
            "Besin Değerleri (100 ml için)\n"
            "Enerji: 2 kcal\nYağ: 0 g\nDoymuş yağ: 0 g\n"
            "Karbonhidrat: 0 g\nŞeker: 0 g\nProtein: 0 g\nTuz: 0,02 g"
        )
    )
    sweetened_drink = parse_label_texts(
        combined_text=(
            "İçindekiler: Su, sitrik asit (E330), tatlandırıcılar (asesülfam K E950, aspartam E951).\n"
            "Besin Değerleri (100 ml için)\n"
            "Enerji: 2 kcal\nYağ: 0 g\nDoymuş yağ: 0 g\n"
            "Karbonhidrat: 0 g\nŞeker: 0 g\nProtein: 0 g\nTuz: 0,02 g"
        )
    )

    plain_res = analyze_label(base_drink, category_id="juice_beverages")
    diet_res = analyze_label(sweetened_drink, category_id="juice_beverages")

    assert plain_res.overall_score is not None and diet_res.overall_score is not None
    assert diet_res.overall_score < plain_res.overall_score
    assert any("tatlandırıcı" in c.lower() for c in diet_res.cautions)


def test_insufficient_data_never_fabricates_overall_score() -> None:
    """Hem içindekiler hem besin değerleri boşsa puan üretilmemelidir."""
    parsed = parse_label_texts(combined_text="Net: 50 g")

    result = analyze_label(parsed, category_id="chips_savory_snacks")

    assert result.score_status == "insufficient_data"
    assert result.overall_score is None
    assert len(result.missing_data_for_scoring) > 0


def test_ingredients_only_produces_transparent_partial_score() -> None:
    """Besin tablosu okunamadığında eldeki içindekilerle şeffaf ön puan ('partial') hesaplanmalıdır."""
    simple_ayran = parse_label_texts(
        combined_text="İçindekiler: Pastörize inek sütü, içme suyu, yoğurt kültürü, sofra tuzu."
    )
    processed_snack = parse_label_texts(
        combined_text=(
            "İçindekiler: Şeker, buğday unu, bitkisel yağ (palm yağı, tam hidrojenize palm), "
            "glikoz şurubu, kakao tozu, süttozu, peyniraltı suyu tozu, maltodekstrin, "
            "emülgatör (E322, E476), kabartıcılar (E500, E503), aroma vericiler, "
            "renklendirici (E150d), koruyucu (E202), monosodyum glutamat (E621)."
        )
    )

    ayran_res = analyze_label(simple_ayran)
    snack_res = analyze_label(processed_snack)

    assert ayran_res.score_status == "partial"
    assert snack_res.score_status == "partial"
    assert ayran_res.overall_score is not None and snack_res.overall_score is not None
    assert ayran_res.overall_score > snack_res.overall_score
    assert len(ayran_res.score_breakdown) >= 3
    assert len(ayran_res.missing_data_for_scoring) > 0
    assert "ön" in ayran_res.summary_comment_tr.lower()

    cat_id, cat_name = infer_category(simple_ayran)
    assert cat_id == "yogurt_ayran"
    assert cat_name is not None


def test_unidentified_category_requests_selection_and_invalid_raises() -> None:
    """Kategori ipucu yoksa seçim istenmeli; geçersiz kategori reddedilmelidir."""
    parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Su, tuz.\n"
            "100 g için\nEnerji: 100 kcal\nYağ: 2 g\nDoymuş yağ: 0,5 g\n"
            "Karbonhidrat: 15 g\nŞeker: 3 g\nProtein: 4 g\nTuz: 0,5 g"
        )
    )

    res = analyze_label(parsed)
    assert res.category_status == "needs_selection"
    assert res.category_id is None
    assert res.score_status == "scored"

    with pytest.raises(ValueError):
        analyze_label(parsed, category_id="non_existent_category")
