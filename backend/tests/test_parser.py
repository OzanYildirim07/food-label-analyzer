"""Aşama 3 metin ayrıştırma, E-kodu tespiti ve birim normalizasyonu testleri."""

from app.parser import parse_ingredients_text, parse_label_texts, parse_nutrition_text


def test_parse_ingredients_handles_ocr_typos_parens_and_e_codes() -> None:
    """OCR harf sapmalarında bile içindekiler, parantezler ve E-kodları ayrışmalıdır."""
    ocr_text = (
        "içiNDEKiLER: Buğday unu, bitkisel yağ (palm, ayçiçek), şeker,\n"
        "emülgatör (soya lesitini (E 322)), asitlik düzenleyici (E330), renklendirici (E150d).\n"
        "Alerjen uyarısı: Gluten ve soya içerir.\n"
        "BESiN DEČERLERi (100 g için): Enerji 450 kcal"
    )

    result = parse_ingredients_text(ocr_text)

    assert len(result.ingredients) == 6
    assert result.ingredients[1] == "bitkisel yağ (palm, ayçiçek)"
    assert result.ingredients[3] == "emülgatör (soya lesitini (E 322))"
    assert [a.code for a in result.additives] == ["E322", "E330", "E150d"]
    assert result.allergens == ["Alerjen uyarısı: Gluten ve soya içerir."]


def test_parse_nutrition_per_100g_with_turkish_decimals_and_kj_kcal() -> None:
    """100 g referans temeli korunmalı, virgüllü sayılar ve alt türler ayrışmalıdır."""
    ocr_text = (
        "BESiN DEČERLERi (100 g için)\n"
        "Enerji: 2090 kJ / 500 kcal\n"
        "Yağ: 24,5 g\n"
        "Doymuş yağ: 11,2 g\n"
        "Karbonhidrat: 60 g\n"
        "Şekerler: 32,4 g\n"
        "Lif: 3,1 g\n"
        "Protein: 6,8 g\n"
        "Tuz: <0,5 g"
    )

    result = parse_nutrition_text(ocr_text)
    n = result.nutrition

    assert n.reference_basis == "per_100g"
    assert result.normalized_per_100 is None
    assert n.energy_kj is not None and n.energy_kj.value == 2090.0
    assert n.energy_kcal is not None and n.energy_kcal.value == 500.0
    assert n.fat_g is not None and n.fat_g.value == 24.5
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 11.2
    assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 60.0
    assert n.sugar_g is not None and n.sugar_g.value == 32.4
    assert n.fiber_g is not None and n.fiber_g.value == 3.1
    assert n.protein_g is not None and n.protein_g.value == 6.8
    assert n.salt_g is not None and n.salt_g.value == 0.5 and n.salt_g.is_less_than is True
    assert result.requires_user_review is False


def test_parse_nutrition_per_portion_creates_controlled_per_100_view() -> None:
    """Porsiyon gramajı biliniyorsa hem porsiyon verisi korunmalı hem 100 g türetilmelidir."""
    ocr_text = (
        "1 Porsiyon (25 g) için Besin Öğeleri\n"
        "Enerji: 125 kcal\n"
        "Yağ: 5 g\n"
        "Doymuş yağ: 2 g\n"
        "Şeker: 10 g\n"
        "Sodyum: 100 mg"
    )

    result = parse_nutrition_text(ocr_text)

    assert result.nutrition.reference_basis == "per_portion"
    assert result.nutrition.portion_size_value == 25.0
    assert result.nutrition.portion_size_unit == "g"
    # Sodyum 100 mg = 0.1 g -> Tuz = 0.25 g
    assert result.nutrition.sodium_g is not None and result.nutrition.sodium_g.value == 0.1
    assert result.nutrition.salt_g is not None and result.nutrition.salt_g.value == 0.25
    assert result.nutrition.salt_g.is_derived is True

    assert result.normalized_per_100 is not None
    assert result.normalized_per_100.reference_basis == "per_100g"
    assert result.normalized_per_100.energy_kcal is not None
    assert result.normalized_per_100.energy_kcal.value == 500.0
    assert result.normalized_per_100.sugar_g is not None
    assert result.normalized_per_100.sugar_g.value == 40.0
    assert result.normalized_per_100.salt_g is not None
    assert result.normalized_per_100.salt_g.value == 1.0


def test_parse_nutrition_unknown_portion_size_does_not_fabricate_per_100() -> None:
    """Porsiyon gramajı yoksa 100g dönüşümü uydurulmamalıdır."""
    ocr_text = (
        "1 Porsiyon için\n"
        "Enerji: 140 kcal\n"
        "Şeker: 12 g"
    )

    result = parse_nutrition_text(ocr_text)

    assert result.nutrition.reference_basis == "per_portion"
    assert result.normalized_per_100 is None
    assert result.requires_user_review is True


def test_parse_nutrition_flags_inconsistent_ocr_values() -> None:
    """Doymuş yağ > toplam yağ gibi tutarsızlıklar kullanıcı kontrolü için işaretlenmelidir."""
    ocr_text = (
        "100 ml için\n"
        "Yağ: 3 g\n"
        "Doymuş yağ: 8 g\n"
        "Karbonhidrat: 5 g\n"
        "Şeker: 12 g"
    )

    result = parse_nutrition_text(ocr_text)

    assert result.nutrition.reference_basis == "per_100ml"
    assert result.requires_user_review is True
    assert len(result.warnings) >= 2


def test_parse_label_texts_combines_separate_inputs_and_reports_missing() -> None:
    """İki ayrı metin girişi birleştirilmeli ve eksik alanlar açıkça listelenmelidir."""
    parsed = parse_label_texts(
        ingredients_text="Pastörize inek sütü, yoğurt kültürü",
        nutrition_text="100 g için\nEnerji: 62 kcal\nProtein: 3,4 g\nYağ: 3,2 g",
    )

    assert parsed.ingredients == ["Pastörize inek sütü", "yoğurt kültürü"]
    assert parsed.nutrition.reference_basis == "per_100g"
    assert "sugar_g" in parsed.missing_fields
    assert "salt_g" in parsed.missing_fields
    assert parsed.requires_user_review is True


def test_parse_nutrition_dual_column_prefers_first_100g_column() -> None:
    """Tabloda hem 100 g hem porsiyon sütunu varsa ilk (100 g) sütun alınmalıdır."""
    ocr_text = (
        "Besin Öğeleri 100 g 1 Porsiyon (30 g)\n"
        "Enerji 2100 kJ / 500 kcal 630 kJ / 150 kcal\n"
        "Yağ 25g 7,5g\n"
        "Doymuş yağ 14g 4,2g\n"
        "Karbonhidrat 58g 17,4g\n"
        "Şekerler 42g 12,6g\n"
        "Protein 6g 1,8g\n"
        "Tuz 0,3g 0,09g"
    )

    result = parse_nutrition_text(ocr_text)
    n = result.nutrition

    assert n.reference_basis == "per_100g"
    assert result.normalized_per_100 is None
    assert n.energy_kcal is not None and n.energy_kcal.value == 500.0
    assert n.fat_g is not None and n.fat_g.value == 25.0
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 14.0
    assert n.sugar_g is not None and n.sugar_g.value == 42.0
    assert n.salt_g is not None and n.salt_g.value == 0.3


def test_parse_nutrition_column_rows_with_unitless_values_and_parenthesized_units() -> None:
    """İki sütunlu tabloda birim başlıkta olabilir; satır eşleşmeleri ayrışmalıdır."""
    ocr_text = (
        "Enerjive Besin Ögeleri 100g\n"
        "Enerji (kcal/kj) 569/2384\n"
        "Yağ (g) 39\n"
        "-Doymus yağ (g) 23\n"
        "Karbonhidrat (g) 38\n"
        "-Sekerter (g) 30\n"
        "Protein (g) 9.5\n"
        "Tuz (0] 0.26\n"
    )

    result = parse_nutrition_text(ocr_text)
    n = result.nutrition

    assert n.reference_basis == "per_100g"
    assert n.energy_kcal is not None and n.energy_kcal.value == 569.0
    assert n.energy_kj is not None and n.energy_kj.value == 2384.0
    assert n.fat_g is not None and n.fat_g.value == 39.0
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 23.0
    assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 38.0
    assert n.sugar_g is not None and n.sugar_g.value == 30.0
    assert n.protein_g is not None and n.protein_g.value == 9.5
    assert n.salt_g is not None and n.salt_g.value == 0.26
    # Lif satırı OCR'da okunamadıysa uydurulmamalı
    assert n.fiber_g is None


def test_parse_ingredients_splits_sentences_skips_claims_and_missing_commas() -> None:
    """Cümle sonu noktaları, virgülü kaçmış 'organik' tekrarları ve beyanlar ele alınmalı."""
    ocr_text = (
        "Içindekiler: Organik rafine edilmemis seker kamısı sekeri, "
        "organik kakao yagiu organik kákao kitlesi,\n"
        "%20 organik süt tozu. %3 organik freeze dry cilek. Kakao kuru maddesi en az %50'tir\n"
        "Alerjen uyarisi: Süt ürünteri icerir."
    )

    result = parse_ingredients_text(ocr_text)

    assert result.ingredients == [
        "Organik rafine edilmemis seker kamısı sekeri",
        "organik kakao yagiu",
        "organik kákao kitlesi",
        "%20 organik süt tozu",
        "%3 organik freeze dry cilek",
    ]


def test_parse_ingredients_handles_ocr_header_stop_markers_decimal_commas_and_allergen_prefix() -> None:
    """OCR başlık/bölüm işaretçileri, ondalık virgüller ve kirli alerjen ön eki ele alınmalı."""
    ocr_text = (
        "Icindekiler: (Toz Karışım): Kırmızı mercimek unu (%45,5), buğday unu, "
        "tuz %28,8, şeker.\n"
        "İşletme Kayıt No: TR-34-K-015306\n"
        "Alerjen uyarısı: Gluten içerir.\n"
        "un, şeker, kakao. Eser miktarda fındık, susam içerebilir."
    )

    result = parse_ingredients_text(ocr_text)

    assert result.ingredients == [
        "Kırmızı mercimek unu (%45,5)",
        "buğday unu",
        "tuz %28,8",
        "şeker",
    ]
    assert "TR-34-K-015306" not in (result.ingredients_raw or "")
    assert result.allergens == [
        "Alerjen uyarısı: Gluten içerir.",
        "Eser miktarda fındık, susam içerebilir.",
    ]


def test_extract_allergens_does_not_trim_legitimate_preceding_allergen_sentence() -> None:
    """İçindekiler ön eki kırpılırken gerçek alerjen cümlesi korunmalıdır."""
    result = parse_ingredients_text(
        "İçindekiler: un, şeker, kakao.\n"
        "Allergen Warning: Contain milk. May contain trace of nuts."
    )

    assert result.allergens == [
        "Allergen Warning: Contain milk. May contain trace of nuts."
    ]


def test_parse_nutrition_handles_dual_energy_formats_and_ocr_variants() -> None:
    """Çift enerji biçimleri, parantezli birimler, 'gn' ve OCR varyantları ayrışmalıdır."""
    cases = [
        (
            "100 ml için\nEnerji 25 kcal/100 kJ\nYağ 0,2 g\nDoymuş yağ 0,06 g",
            25.0,
            100.0,
        ),
        (
            "100 ml için\nEnerji: 211 kJ/49,5 kcal\nYağ: 0 g",
            49.5,
            211.0,
        ),
        (
            "100 gn için\nEnerji Değeri 481,1 (kcal) 2010,6 (kJ)\nYağ/Fat 20,6g\n"
            "Doymuş Yağ/Saturated Fat 9,0g\nKarbonhidrat/Carbohydrate 69,1g\n"
            "Şeker/Sugar 0,6g\nLif/Fiber 3,9g\nProtein/Protein 6,7g\nTuz/Salt 1/",
            481.1,
            2010.6,
        ),
    ]

    for text, expected_kcal, expected_kj in cases:
        result = parse_nutrition_text(text)
        n = result.nutrition
        assert n.energy_kcal is not None and n.energy_kcal.value == expected_kcal
        assert n.energy_kj is not None and n.energy_kj.value == expected_kj
        if "gn" in text:
            assert n.reference_basis == "per_100g"
            assert n.fat_g is not None and n.fat_g.value == 20.6
            assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 9.0
            assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 69.1
            assert n.sugar_g is not None and n.sugar_g.value == 0.6
            assert n.fiber_g is not None and n.fiber_g.value == 3.9
            assert n.protein_g is not None and n.protein_g.value == 6.7
            # OCR'ın "1/" okuduğu tuz değeri 1 g olarak uydurulmamalıdır.
            assert n.salt_g is None


def test_parse_nutrition_handles_ocr_corrupted_labels() -> None:
    """OCR'ın bozduğu doymuş yağ/şeker etiketleri hatalı alan üretmemelidir."""
    result = parse_nutrition_text(
        "EnerjiveBesinÖgeleri(100g'da): Enerji 1878kJ/448kcal.\n"
        "Yag 17g [DoymuYag 3,4g, TransYag 0g], Karbonhidrat 60 g, "
        "[ekerler 13 g, Lif 7,7 g, Protein 10 g, Tuz 0,98 g"
    )
    n = result.nutrition

    assert n.reference_basis == "per_100g"
    assert n.energy_kcal is not None and n.energy_kcal.value == 448.0
    assert n.energy_kj is not None and n.energy_kj.value == 1878.0
    assert n.fat_g is not None and n.fat_g.value == 17.0
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 3.4
    assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 60.0
    assert n.sugar_g is not None and n.sugar_g.value == 13.0
    assert n.fiber_g is not None and n.fiber_g.value == 7.7
    assert n.protein_g is not None and n.protein_g.value == 10.0
    assert n.salt_g is not None and n.salt_g.value == 0.98


def test_restore_turkish_diacritics_uses_conservative_lexicon() -> None:
    """Sözlükteki kelimelerin diakritikleri geri yüklenir; bilinmeyen kelime ve marka korunur."""
    from app.parser.normalizer import restore_turkish_diacritics

    restored, count = restore_turkish_diacritics(
        "Içindekiler: seker, yag, doymus yag, sut, SEKER, Sutas, kakaoyagiu"
    )

    assert restored == "İçindekiler: şeker, yağ, doymuş yağ, süt, ŞEKER, Sutas, kakaoyagiu"
    assert count == 7


def test_parse_label_texts_restores_turkish_display_text_but_keeps_raw_text() -> None:
    """Ayrıştırıcı görünen içindekilerde Türkçe karakteri düzeltir, ham metne dokunmaz."""
    raw = (
        "Içindekiler: seker, bitkisel yag (palm), sut tozu, findik, fistigi.\n"
        "Alerjen uyarisi: sut urunleri icerir.\n"
        "Besin Degerleri (100 g): Enerji 100 kcal, Yag 2 g, Karbonhidrat 10 g, "
        "Seker 5 g, Protein 1 g, Tuz 0.1 g"
    )

    result = parse_label_texts(combined_text=raw)

    assert result.raw_text == raw
    assert any("şeker" in item for item in result.ingredients)
    assert any("yağ" in item for item in result.ingredients)
    assert any("süt" in item for item in result.ingredients)
    assert any("fındık" in item for item in result.ingredients)
    assert result.allergens and "süt ürünleri içerir" in result.allergens[0]
    assert any("Türkçe karakterler" in warning for warning in result.warnings)


def test_parse_label_texts_recovers_ingredients_without_readable_heading() -> None:
    """İçindekiler başlığı OCR'da bozulsa da belirgin içerik ifadelerinden liste çıkarılır."""
    raw = (
        "Tam Yağlı Sütaş Ayran\n"
        "ekile Homojenize ve pastörie lnek sütü, içme suyu, yoğurt kültürü, sofra tuzu\n"
        "Ambalajdaki son tüketim tarihine kadar buzdolabında saklayınız.\n"
        "Türk Gıda Kodeksi Fermente Süt Ürünleri Tebliği'ne uygundur."
    )

    result = parse_label_texts(ingredients_text=raw)

    assert result.ingredients == [
        "Homojenize ve pastörize inek sütü",
        "içme suyu",
        "yoğurt kültürü",
        "sofra tuzu",
    ]
    assert any("belirgin" in warning for warning in result.warnings)
    assert result.raw_text == raw


def test_nfkd_folding_restores_macron_and_romanian_ocr_accents() -> None:
    """OCR'da oluşan makronlu (ū) ve Romen ş/t (ș) karakterleri sözlükle düzelmelidir."""
    raw = (
        "dekile Homojenize ve pastörize\n"
        "Inek sütü, içme suyu, yoğurt\n"
        "kütürū, sofra tuzu\n"
        "Ambalajdaki son tüketim tarihine kadar saklayınız."
    )
    result = parse_label_texts(combined_text=raw)

    assert result.ingredients == [
        "Homojenize ve pastörize İnek sütü",
        "içme suyu",
        "yoğurt kültürü",
        "sofra tuzu",
    ]
    assert result.raw_text == raw


def test_parser_handles_kcal_ki_ratio_and_bracketed_salt_unit() -> None:
    """OCR'da 'kcal/ki' ve 'Tuz [g]' biçimleri kayıpsız ayrışmalıdır."""
    raw = (
        "Enerji ve Besin Öğeleri 100g\n"
        "Enerji (kcal/ki) 569/2384\n"
        "Yağ (o] 39\n"
        "Lif (g) 5.2\n"
        "Tuz [g] 0.26\n"
    )
    result = parse_label_texts(combined_text=raw)
    n = result.nutrition

    assert n.reference_basis == "per_100g"
    assert n.energy_kcal is not None and n.energy_kcal.value == 569.0
    assert n.energy_kj is not None and n.energy_kj.value == 2384.0
    assert n.fat_g is not None and n.fat_g.value == 39.0
    assert n.fiber_g is not None and n.fiber_g.value == 5.2
    assert n.salt_g is not None and n.salt_g.value == 0.26


def test_unclosed_parenthesis_does_not_swallow_remaining_ingredients() -> None:
    """OCR'da kapanışı kaybolmuş '(' geri kalan içindekiler maddelerini kilitlememelidir."""
    raw = (
        "İçindekiler: Su, domates salçası (%1gy şeker, modifiye nişasta, "
        "sirke, tuz, koruyucu (sodyum benzoat), aroma vericiler."
    )
    result = parse_label_texts(combined_text=raw)

    assert len(result.ingredients) == 7
    assert result.ingredients[0] == "Su"
    assert "koruyucu (sodyum benzoat)" in result.ingredients
    assert "aroma vericiler" in result.ingredients


def test_turkish_ingredients_stop_at_english_section_and_skip_slogan() -> None:
    """Türkçe içindekiler İngilizce 'Ingredients:' başlayınca durmalı, 'İçindekilere Bak' sloganı başlık olmamalıdır."""
    milk_raw = (
        "İçindekiler: Yarım Yağlı inek sütü.\n"
        "Ingredients: Semi skimmed cow's milk.\n"
        "Kutu açılmadığı takdirde saklanır."
    )
    milk_parsed = parse_label_texts(combined_text=milk_raw)
    assert milk_parsed.ingredients == ["Yarım Yağlı inek sütü"]

    slogan_raw = "ZUBER İCİNDEKİLERE BAK\nİÇİN RAHAT OLSUN"
    slogan_parsed = parse_label_texts(combined_text=slogan_raw)
    assert slogan_parsed.ingredients == []


def test_nutrition_handles_unit_before_value_saturates_and_rejects_impossible_values() -> None:
    """'(kcal) 44', 'of which Saturates' ayrışmalı; 100 g üstü imkânsız değerler elenmelidir."""
    raw = (
        "Besin Dağılımı 100 ml\n"
        "Enerji Değeri / Energy (kcal) 44\n"
        "Enerji Değeri / Energy (kJ) 185\n"
        "Yağ / Fat (g) 3,8\n"
        "- Doymuş Yağ / of which Saturates 27\n"
        "Protein (g) 174\n"
    )
    result = parse_nutrition_text(raw)
    n = result.nutrition

    assert n.energy_kcal is not None and n.energy_kcal.value == 44.0
    assert n.energy_kj is not None and n.energy_kj.value == 185.0
    assert n.fat_g is not None and n.fat_g.value == 3.8
    assert n.protein_g is None
    assert n.saturated_fat_g is None
    assert result.requires_user_review is True

    valid_sat = parse_nutrition_text(
        "1 paket (28 g)\nEnerji/Energy 150\n(kcal)\nYağ 9.7\n- Doymus Yağ/of which Saturates 5.3"
    )
    assert valid_sat.nutrition.energy_kcal is not None
    assert valid_sat.nutrition.energy_kcal.value == 150.0
    assert valid_sat.nutrition.saturated_fat_g is not None
    assert valid_sat.nutrition.saturated_fat_g.value == 5.3


def test_nutrition_prefers_second_100g_block_over_earlier_portion_block() -> None:
    """Önce '1 paket (32 g)', sonra '100 g için' bloğu geliyorsa 100 g bloğu ayrışmalıdır."""
    raw = (
        "ENERJİ VE BESİN ÖĞELERİ 1 paket için (32 g) Enerji/Energy 149 (kcal) "
        "Yağ/Fat 8 (g) Karbonhidrat 19 (g) Şekerler 17 (g) Lif 0.6 (g) Protein 2.1 (g) Tuz/Sal 0.12 (g) "
        "ENERJİ VE BESİN ÖĞELERİ 100 g için Per 100 g Enerji/Energy 464 (kcal) "
        "Yağ/Fat 25 (g) Doymuş yağ / of which Saturates 15 (g) Karbonhidrat 60 (g) "
        "Şekerler / of which Sugars 52 (g) Lif/Fibre 1.9 (g) Protein 6.2 (g) Tuz/Salt 0.44 (g)"
    )
    result = parse_nutrition_text(raw)
    n = result.nutrition

    assert n.reference_basis == "per_100g"
    assert n.energy_kcal is not None and n.energy_kcal.value == 464.0
    assert n.fat_g is not None and n.fat_g.value == 25.0
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 15.0
    assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 60.0
    assert n.sugar_g is not None and n.sugar_g.value == 52.0
    assert n.protein_g is not None and n.protein_g.value == 6.2
    assert n.salt_g is not None and n.salt_g.value == 0.44


def test_nutrition_dual_column_with_portion_left_of_100g_uses_portion_and_normalizes() -> None:
    """Aynı başlıkta '1 paket (28 g)' solda, '100 g' sağdaysa ilk sütun porsiyon sayılmalıdır."""
    raw = (
        "Enerji ve Besin Öğeleri 1 paket için (28 g) 100 g için\n"
        "Enerji 150 kcal 537 kcal\n"
        "Yağ 9,7 g 35 g\n"
        "Doymuş yağ 5,3 g 19 g\n"
        "Şekerler 6 g 21 g\n"
    )
    result = parse_nutrition_text(raw)

    assert result.nutrition.reference_basis == "per_portion"
    assert result.nutrition.energy_kcal is not None
    assert result.nutrition.energy_kcal.value == 150.0
    assert result.normalized_per_100 is not None
    assert result.normalized_per_100.energy_kcal is not None
    assert 530.0 <= result.normalized_per_100.energy_kcal.value <= 540.0


def test_multilingual_ingredients_stop_before_azeri_and_english_blocks() -> None:
    """Türkçe içindekiler sonrası Azerice (Tərkibi) veya İngilizce bölüm içeri sızmamalıdır."""
    azeri_raw = (
        "KURU MEYVELİ YULAF BAR - İçindekiler: Yulaf Ezmesi %50, Bitkisel Yağlar (Ayçiçek, Leytinyaği), Tuz, Tarçn.\n"
        "QURU MEYVəLİ YULAFLI BATON - Tərkibi: yulaf əzməsi 50%, günəbaxan, zeytunyağı, duz, darçın."
    )
    azeri_parsed = parse_label_texts(combined_text=azeri_raw)
    assert azeri_parsed.ingredients == [
        "Yulaf Ezmesi %50",
        "Bitkisel Yağlar (Ayçiçek, Zeytinyağı)",
        "Tuz",
        "Tarçın",
    ]
    assert "Tərkibi" not in (azeri_parsed.ingredients_raw or "")

    en_leak_raw = (
        "İçindekiler: Buğday Unu, Bitkisel Yağ (Palm), Şeker, Emülgz: (Soya Lesitini), Spirulina Ekstrak.\n"
        "Kakao kuru madde e30 dur.\n"
        "Puff Pastry with Pistachio Cream (34%), Ingredients: Wheat Flour, Vegetable Fats, Sugar, Whole Milk Powder."
    )
    en_parsed = parse_label_texts(combined_text=en_leak_raw)
    assert en_parsed.ingredients == [
        "Buğday Unu",
        "Bitkisel Yağ (Palm)",
        "Şeker",
        "Emülgatör: (Soya Lesitini)",
        "Spirulina Ekstraktı",
    ]
    assert "Wheat Flour" not in (en_parsed.ingredients_raw or "")
    assert "Kakao kuru" not in (en_parsed.ingredients_raw or "")

    # Satır sonuna bölünmüş TGK kuru madde beyanı ve GB İngilizce başlığı sızmamalıdır
    split_codex_raw = (
        "İçindekiler: Sütlü çikolata (%52,5), kabartıcılar (amonyum bikarbonat, sodyum bikarbonat), "
        "Hindistan cevizi (%13,5). Sütlü çikolata min. %30 kakao\n"
        "kuru maddesi ve min. %14 süt kuru maddesi içermektedir. B Biscuit Sticks (34%) Coated milk\n"
        "Chocolate (52,5%) with Coconut (13,5%) Ingredients : Milk chocolate (52,5%)"
    )
    split_parsed = parse_label_texts(combined_text=split_codex_raw)
    joined_split = " | ".join(split_parsed.ingredients)
    assert "amonyum bikarbonat" in joined_split
    assert "Hindistan cevizi (%13,5)" in joined_split
    assert "Biscuit" not in joined_split
    assert "kuru maddesi" not in joined_split
    assert "Sütlü çikolata min" not in joined_split

    # Genel kural: kuru madde beyanı veya ürün adı ezberi olmadan farklı yabancı dil bloklarını kesmeli
    unseen_gb = parse_label_texts(
        combined_text=(
            "İçindekiler: Buğday unu, şeker, fındık püresi, tuz. "
            "GB Hazelnut Cream Filled Wafer (70%) Ingredients: Wheat flour, sugar."
        )
    )
    assert unseen_gb.ingredients == ["Buğday unu", "şeker", "fındık püresi", "tuz"]

    unseen_de = parse_label_texts(
        combined_text=(
            "İçindekiler: Patates, ayçiçek yağı, tuz. "
            "DE Gesalzene Kartoffelchips mit Paprika."
        )
    )
    assert unseen_de.ingredients == ["Patates", "ayçiçek yağı", "tuz"]

    unseen_no_badge = parse_label_texts(
        combined_text=(
            "İçindekiler: Patates, ayçiçek yağı, tuz. "
            "Salted Potato Chips with Paprika Seasoning"
        )
    )
    assert unseen_no_badge.ingredients == ["Patates", "ayçiçek yağı", "tuz"]


def test_smart_colon_and_cue_fallback_preserve_ingredients_before_emulsifier() -> None:
    """Başlık bozulsa bile akıllı ':' kuralı ve ipucu kurtarıcısı emülgatör öncesini atmamalıdır."""
    clipped_header = parse_label_texts(
        combined_text="er: Hurma, Sütlü çikolata (%25), kakao kitlesi, kakao yağı."
    )
    assert clipped_header.ingredients == [
        "Hurma",
        "Sütlü çikolata (%25)",
        "kakao kitlesi",
        "kakao yağı",
    ]

    # Başlık hiç yokken ipucu 'emülgatör' satır ortasında kalsa bile satır başından başlamalı
    no_header = parse_label_texts(
        combined_text=(
            "Beyaz çikolata (%28) (kakao yağı, şeker, yağsız süttozu), emülgatör (soya lesitini)\n"
            "buğday unu, fındık (%5), tuz.\n"
            "Dış Ticaret A.Ş. Balmumcu Mah. Sokak No:27"
        )
    )
    assert no_header.ingredients[0].startswith("Beyaz çikolata")
    assert any("emülgatör" in item.lower() for item in no_header.ingredients)
    assert any("buğday unu" in item.lower() for item in no_header.ingredients)
    assert not any("Balmumcu" in item for item in no_header.ingredients)


def test_fuzzy_food_lexicon_fixes_ocr_typos_and_preserves_brands_and_valid_words() -> None:
    """Kontrollü fuzzy gıda sözlüğü bozuk kelimeleri düzeltmeli, markalara dokunmamalıdır."""
    raw = (
        "İçindekiler: BitkiselYag(Ayçiçek, Leytinyaği, Paim, Palm Cakirdegi), "
        "YulafEzmesi, Kakao Kitesi, havuç ekstraki, yoğurt külfürü, "
        "modifiyeniasta, Kabartialar (Disodyum Difosfat), Aroma Arttrclar (Monosodyum Glutamal), "
        "kakao yaj, bitkisel yaj, orman meyveleri, freeze dry çilek, guar gum.\n"
        "Uretic: Sutas Süt Ürünleri A.Ş."
    )
    parsed = parse_label_texts(combined_text=raw)
    joined = " | ".join(parsed.ingredients)

    assert "Bitkisel Yağ(Ayçiçek, Zeytinyağı, Palm, Palm Çekirdeği)" in joined
    assert "Yulaf Ezmesi" in joined
    assert "Kakao Kitlesi" in joined
    assert "havuç ekstraktı" in joined
    assert "yoğurt kültürü" in joined
    assert "modifiye nişasta" in joined
    assert "Kabartıcılar" in joined
    assert "Arttırıcılar" in joined
    assert "Glutamat" in joined
    assert "kakao yağı" in joined
    assert "bitkisel yağ" in joined
    assert "orman meyveleri" in joined
    assert "freeze dry çilek" in joined
    assert "guar gum" in joined
    # Üretici adresi (Uretic:) içindekilere sızmamalı
    assert "Sutas" not in joined


def test_nutrition_handles_corrupted_saturated_carb_protein_and_salt_labels() -> None:
    """Besin tablosundaki OCR harf sapmaları (Soymus, Pratein, Tur/Salt, Selerler) ayrışmalıdır."""
    raw = (
        "Enerfi ve Besin Öğeleri 100 g için\n"
        "Eneriji / Energy 464 kcal\n"
        "Yağ / Fat 25 g\n"
        "Soymus yağ / wich Saturates 15 g\n"
        "arbonhidrar 56 g\n"
        "Selerler 48 g\n"
        "Pratein 7,7 g\n"
        "Tur / Salt 0,36 g\n"
    )
    result = parse_nutrition_text(raw)
    n = result.nutrition

    assert n.energy_kcal is not None and n.energy_kcal.value == 464.0
    assert n.fat_g is not None and n.fat_g.value == 25.0
    assert n.saturated_fat_g is not None and n.saturated_fat_g.value == 15.0
    assert n.carbohydrate_g is not None and n.carbohydrate_g.value == 56.0
    assert n.sugar_g is not None and n.sugar_g.value == 48.0
    assert n.protein_g is not None and n.protein_g.value == 7.7
    assert n.salt_g is not None and n.salt_g.value == 0.36

    # Ondalık ayracı düşmüş "04" gibi OCR okuması kanıt yoksa 4.0 g olarak uydurulmamalıdır
    dropped_decimal = parse_nutrition_text("100 g için\nTuz/Sat 04(g)\nProtein 6,2 g")
    assert dropped_decimal.nutrition.salt_g is None
    assert dropped_decimal.nutrition.protein_g is not None
    assert dropped_decimal.nutrition.protein_g.value == 6.2
    assert dropped_decimal.requires_user_review is True


def test_nutrition_numeric_repair_portion_recovery_and_atwater_cross_check() -> None:
    """'D.8 g' sayı düzeltmesi, porsiyon kanıtlı ondalık kurtarma ve Atwater denklemi çalışmalıdır."""
    # 1) D.8 g / D.13 g + kapalı sözlük bulanık başlık eşleştirme
    dubai_like = parse_nutrition_text(
        "Enerji ve Besin Öğeleri 100 g için\n"
        "Enerji 535 kcal\n"
        "Carbohidrat 56 g\n"
        "Lif D.8 g\n"
        "Proteim 7.7 g\n"
        "Tuz D.13 g\n"
    )
    assert dubai_like.nutrition.carbohydrate_g is not None
    assert dubai_like.nutrition.carbohydrate_g.value == 56.0
    assert dubai_like.nutrition.fiber_g is not None and dubai_like.nutrition.fiber_g.value == 0.8
    assert dubai_like.nutrition.protein_g is not None and dubai_like.nutrition.protein_g.value == 7.7
    assert dubai_like.nutrition.salt_g is not None and dubai_like.nutrition.salt_g.value == 0.13

    # 2) Porsiyon sütunu kanıtıyla 100 g bloğundaki '04' -> 0.4 g kurtarma
    portion_verified = parse_nutrition_text(
        "ENERJİ VE BESİN ÖĞELERİ 1 paket için (32 g) Enerji 149 (kcal) "
        "Yağ 8 (g) Karbonhidrat 19 (g) Şekerler 17 (g) Lif 0.6 (g) Protein 2.1 (g) Tuz/Sal 0.12 (g) "
        "ENERJİ VE BESİN ÖĞELERİ 100 g için Enerji 464 (kcal) "
        "Yağ 25 (g) Karbonhidrat 60 (g) Şekerler 52 (g) Lif 1.9 (g) Protein 6.2 (g) Tuz/Sat 04(g)"
    )
    assert portion_verified.nutrition.salt_g is not None
    assert portion_verified.nutrition.salt_g.value == 0.4
    assert portion_verified.nutrition.salt_g.is_derived is True

    # 3) Atwater + hiyerarşi (Şeker <= KH) + 100 g makro toplamıyla Protein 62 -> 6.2 g kurtarma
    atwater_verified = parse_nutrition_text(
        "Besin Değerleri 100 g için\n"
        "Enerji: 2134 kJ / 510 kcal\n"
        "Yağ: 26 g\n"
        "Karbonhidrat: 62 g\n"
        "Şekerler: 36 g\n"
        "Lif: 3.0 g\n"
        "Protein: 62 g\n"
        "Tuz: 0,61 g"
    )
    assert atwater_verified.nutrition.protein_g is not None
    assert atwater_verified.nutrition.protein_g.value == 6.2
    assert atwater_verified.nutrition.protein_g.is_derived is True
