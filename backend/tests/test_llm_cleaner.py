from __future__ import annotations

import json
import logging

import httpx

from app.core.config import Settings
from app.parser import (
    LlmCleanupProposal,
    parse_label_texts,
    refine_parsed_label_with_llm,
)
from app.parser.llm_cleaner import _call_gemini_cleanup


def _enabled_settings() -> Settings:
    return Settings(
        llm_cleanup_enabled=True,
        llm_api_key="test-key-never-called-over-network",
        llm_model="gemini-2.5-flash-lite",
        llm_timeout_seconds=3.0,
    )


def test_llm_disabled_returns_rule_based_and_marks_low_conf_ocr_lines():
    raw = "İçindekiler: Buğday unu, şeker, kakao yağı, emülgatör (E322)."
    rule_based = parse_label_texts(combined_text=raw)
    called = False

    def fake_transport(_raw: str, _cfg: Settings) -> LlmCleanupProposal:
        nonlocal called
        called = True
        return LlmCleanupProposal(ingredients=["Şeker"])

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        uncertain_ocr_lines=["kakao yağı"],
        settings=Settings(llm_cleanup_enabled=False),
        transport=fake_transport,
    )

    assert not called
    assert result.cleanup_source == "rule_based"
    assert result.ingredients == rule_based.ingredients
    assert "kakao yağı" in result.uncertain_ingredients


def test_llm_repairs_ocr_typos_removes_address_and_preserves_nutrition():
    raw = (
        "İçindekiler: bgdy unu, skerr, kakao yajı, yagsiz suttozu, "
        "emülgatör (lesitin, soya). "
        "İthalatçı: Ferrero Türkiye A.Ş. Balmumcu Mah. Sokak No:27 İstanbul.\n"
        "Enerji 571 kcal, Yağ 35,9 g, Şeker 43,9 g, Protein 8,5 g, Tuz 0,3 g"
    )
    rule_based = parse_label_texts(combined_text=raw)

    def fake_transport(_raw: str, _cfg: Settings) -> LlmCleanupProposal:
        return LlmCleanupProposal(
            ingredients=[
                "Buğday unu",
                "Şeker",
                "Kakao yağı",
                "Yağsız süt tozu",
                "Emülgatör (lesitin, soya)",
            ],
            allergen_notes=[],
            changes=[
                {"before": "bgdy unu", "after": "Buğday unu", "confidence": "medium"},
                {"before": "kakao yajı", "after": "Kakao yağı", "confidence": "high"},
            ],
            removed_noise=["adres ve ithalatçı bilgisi"],
        )

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=fake_transport,
    )

    assert result.cleanup_source == "llm"
    assert "Emülgatör (lesitin, soya)" in result.ingredients
    assert "Buğday unu" in result.ingredients
    assert "Kakao yağı" in result.ingredients
    assert not any("Balmumcu" in item for item in result.ingredients)
    assert "Buğday unu" in result.uncertain_ingredients
    assert result.requires_user_review is True
    assert result.nutrition == rule_based.nutrition


def test_llm_blocks_invented_ingredient_and_hallucinated_ecode():
    raw = "İçindekiler: Şeker, emülgatör (E322), kakao yağı."
    rule_based = parse_label_texts(combined_text=raw)

    def fake_transport(_raw: str, _cfg: Settings) -> LlmCleanupProposal:
        return LlmCleanupProposal(
            ingredients=[
                "Şeker",
                "Tuz",
                "Emülgatör (E332)",
                "Kakao yağı",
            ],
            allergen_notes=[],
            changes=[],
            removed_noise=[],
        )

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=fake_transport,
    )

    assert "Tuz" not in result.ingredients
    assert not any("E332" in item for item in result.ingredients)
    assert all(m.code != "E332" for m in result.additives)
    assert any("E332" in note for note in result.llm_audit_notes)
    assert any("Tuz" in note for note in result.llm_audit_notes)


def test_llm_blocks_cross_allergen_substitution_and_flags_uncertain_allergen_repair():
    raw_cross = "İçindekiler: Şeker, fındık (%5), kakao yağı."
    rule_cross = parse_label_texts(combined_text=raw_cross)

    result_cross = refine_parsed_label_with_llm(
        raw_text=raw_cross,
        rule_based=rule_cross,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=["Şeker", "Fıstık (%5)", "Kakao yağı"],
        ),
    )
    assert not any("fıstık" in item.lower() for item in result_cross.ingredients)
    assert any("fındık" in item.lower() for item in result_cross.ingredients)
    assert any("alerjen" in note.lower() for note in result_cross.llm_audit_notes)

    raw_garbled = "İçindekiler: Şeker, fndk, kakao yağı."
    rule_garbled = parse_label_texts(combined_text=raw_garbled)

    result_garbled = refine_parsed_label_with_llm(
        raw_text=raw_garbled,
        rule_based=rule_garbled,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=["Şeker", "Fındık", "Kakao yağı"],
            changes=[{"before": "fndk", "after": "Fındık", "confidence": "medium"}],
        ),
    )
    assert "Fındık" in result_garbled.ingredients
    assert "Fındık" in result_garbled.uncertain_ingredients
    assert result_garbled.requires_user_review is True


def test_llm_prevents_allergen_deletion():
    raw = (
        "İçindekiler: Şeker, tam yağlı süt tozu, fındık (%5), kakao yağı.\n"
        "Alerjen Uyarısı: Süt ve fındık içerir. Eser miktarda yer fıstığı içerebilir."
    )
    rule_based = parse_label_texts(combined_text=raw)

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=["Şeker", "Tam yağlı süt tozu", "Kakao yağı"],
            allergen_notes=[],
        ),
    )

    combined_text = " ".join(result.ingredients + result.allergens).lower()
    assert "fındık" in combined_text
    assert "yer fıstığı" in combined_text
    assert any("silinmeye karşı korundu" in note for note in result.llm_audit_notes)


def test_llm_timeout_and_over_deletion_fallback_gracefully():
    raw = "İçindekiler: Şeker, buğday unu, bitkisel yağ, kakao tozu, süt tozu, tuz."
    rule_based = parse_label_texts(combined_text=raw)

    def failing_transport(_r: str, _c: Settings) -> LlmCleanupProposal:
        raise httpx.ReadTimeout("timeout")

    fallback_timeout = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=failing_transport,
    )
    assert fallback_timeout.cleanup_source == "rule_based"
    assert fallback_timeout.ingredients == rule_based.ingredients

    fallback_deleted = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(ingredients=["Şeker"]),
    )
    assert fallback_deleted.cleanup_source == "rule_based"
    assert fallback_deleted.ingredients == rule_based.ingredients
    assert any("aşırı içerik sildiği" in note for note in fallback_deleted.llm_audit_notes)


def test_llm_filters_non_allergen_dietary_claims_without_dropping_real_allergens():
    raw = (
        "İçindekiler: Su, ayçiçek yağı, pastörize yumurta sarısı, hardal tozu.\n"
        "Ürünlerimizde DOMUZ YAĞI ve KATKILARI yoktur. İlave şeker içermez.\n"
        "Eser miktarda susam içerebilir."
    )
    rule_based = parse_label_texts(combined_text=raw)

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=["Su", "Ayçiçek yağı", "Pastörize yumurta sarısı", "Hardal tozu"],
            allergen_notes=[
                "Ürünlerimizde DOMUZ YAĞI ve KATKILARI yoktur.",
                "İlave şeker içermez.",
                "Eser miktarda susam içerebilir.",
            ],
        ),
    )

    assert result.allergens == ["Eser miktarda susam içerebilir."]


def _gemini_ok_response(ingredients: list[str]) -> httpx.Response:
    payload = {
        "candidates": [
            {
                "content": {
                    "parts": [
                        {
                            "text": json.dumps(
                                {
                                    "ingredients": ingredients,
                                    "allergen_notes": [],
                                    "changes": [],
                                    "removed_noise": [],
                                }
                            )
                        }
                    ]
                }
            }
        ]
    }
    return httpx.Response(200, json=payload)


def test_gemini_retries_once_on_503_and_succeeds():
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(503, json={"error": {"message": "Unavailable"}})
        return _gemini_ok_response(["Buğday unu", "Şeker"])

    cfg = Settings(
        llm_cleanup_enabled=True,
        llm_api_key="AIza" + "TestDummyKey1234567890",
        llm_model="gemini-flash-lite-latest",
        llm_fallback_models="",
        llm_thinking_level="minimal",
        llm_timeout_seconds=5.0,
        llm_retry_backoff_seconds=0.0,
    )
    raw = "İçindekiler: bgdy unu, skerr."
    rule_based = parse_label_texts(combined_text=raw)

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        result = refine_parsed_label_with_llm(
            raw_text=raw,
            rule_based=rule_based,
            settings=cfg,
            transport=lambda r, s: _call_gemini_cleanup(r, s, http_client=mock_client),
        )

    assert calls == 2
    assert result.cleanup_source == "llm"
    assert result.ingredients == ["Buğday unu", "Şeker"]


def test_gemini_503_twice_falls_back_to_rule_based_without_extra_retries():
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(503, json={"error": {"message": "Still unavailable"}})

    cfg = Settings(
        llm_cleanup_enabled=True,
        llm_api_key="AIza" + "TestDummyKey1234567890",
        llm_fallback_models="",
        llm_timeout_seconds=5.0,
        llm_retry_backoff_seconds=0.0,
    )
    raw = "İçindekiler: Şeker, kakao yağı, süt tozu."
    rule_based = parse_label_texts(combined_text=raw)

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        result = refine_parsed_label_with_llm(
            raw_text=raw,
            rule_based=rule_based,
            settings=cfg,
            transport=lambda r, s: _call_gemini_cleanup(r, s, http_client=mock_client),
        )

    assert calls == 2
    assert result.cleanup_source == "rule_based"
    assert result.ingredients == rule_based.ingredients


def test_gemini_does_not_retry_on_4xx_and_redacts_api_key_in_logs(caplog):
    calls = 0
    secret = "AIza" + "SuperSecretDummyKey99999"

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(429, json={"error": {"message": f"Quota exceeded for {secret}"}})

    cfg = Settings(
        llm_cleanup_enabled=True,
        llm_api_key=secret,
        llm_fallback_models="",
        llm_timeout_seconds=5.0,
        llm_retry_backoff_seconds=0.0,
    )
    raw = "İçindekiler: Şeker, kakao yağı, süt tozu."
    rule_based = parse_label_texts(combined_text=raw)

    with caplog.at_level(logging.WARNING):
        with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
            result = refine_parsed_label_with_llm(
                raw_text=raw,
                rule_based=rule_based,
                settings=cfg,
                transport=lambda r, s: _call_gemini_cleanup(r, s, http_client=mock_client),
            )

    assert calls == 1
    assert result.cleanup_source == "rule_based"
    assert secret not in caplog.text
    assert secret not in " ".join(result.llm_audit_notes)


def test_unclosed_parentheses_repaired_and_turkish_address_capsules_filtered():
    raw = (
        "İçindekiler: Şeker, emülgatör (soya, modifiye nişasta (tapyoka)), "
        "Atatürk Mahallesi İnönü Caddesi No:14 34768 Ümraniye/İstanbul, "
        "Örnek Gıda San. ve Tic. A.Ş., Türkiye'de üretilmiştir."
    )
    rule_based = parse_label_texts(combined_text=raw)

    assert all(item.count("(") == item.count(")") for item in rule_based.ingredients)
    assert not any(
        any(tok in item for tok in ("Atatürk", "Ümraniye", "San. ve Tic.", "A.Ş"))
        for item in rule_based.ingredients
    )

    raw_llm = (
        "İçindekiler: Şeker, soya(lesitin, krema tozu (süt, "
        "Atatürk Mahallesi İnönü Caddesi No:14, Örnek Gıda San. ve Tic. A.Ş."
    )
    rule_llm = parse_label_texts(combined_text=raw_llm)
    llm_res = refine_parsed_label_with_llm(
        raw_text=raw_llm,
        rule_based=rule_llm,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=[
                "Şeker",
                "soya(lesitin",
                "krema tozu (süt",
                "Atatürk Mahallesi İnönü Caddesi No:14",
                "Örnek Gıda San. ve Tic. A.Ş.",
            ],
        ),
    )
    assert "soya(lesitin)" in llm_res.ingredients
    assert "krema tozu (süt)" in llm_res.ingredients
    assert all(item.count("(") == item.count(")") for item in llm_res.ingredients)
    assert not any("Atatürk" in item or "San. ve Tic." in item or "A.Ş" in item for item in llm_res.ingredients)


def test_llm_post_restores_turkish_orthography_and_diacritics():
    raw = (
        "İçindekiler: kirmizi mercimek (%11), Kadayif Parçacıkları, "
        "Tam Yağlı Sütozu, Spirulina Ekstrak.\n"
        "Eser miktarda yer fistigi ve findik icerebilir."
    )
    rule_based = parse_label_texts(combined_text=raw)

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=[
                "kirmizi mercimek (%11)",
                "Kadayif Parçacıkları",
                "Tam Yağlı Sütozu",
                "Spirulina Ekstrak",
            ],
            allergen_notes=["Eser miktarda yer fistigi ve findik icerebilir."],
        ),
    )

    assert "kırmızı mercimek (%11)" in result.ingredients
    assert "Kadayıf Parçacıkları" in result.ingredients
    assert "Tam Yağlı Süttozu" in result.ingredients
    assert "Spirulina Ekstraktı" in result.ingredients
    assert any("fıstığı" in a and "fındık" in a and "içerebilir" in a for a in result.allergens)


def test_llm_does_not_restore_address_dump_when_only_non_food_text_exists():
    raw = (
        "Ferrero Türkiye Çikolata ve Tarım Ürünleri, "
        "Gazi Umur Paşa, D. 4-6-8, 34349 Beşiktaş/İstanbul/Türkiye, "
        "Polonya, 8690526065533, Plastik."
    )
    rule_based = parse_label_texts(ingredients_text=raw, nutrition_text=None)
    assert rule_based.ingredients == []

    dirty_rule = rule_based.model_copy(
        update={"ingredients": ["Ferrero Türkiye", "Gazi Umur Paşa", "D. 4-6-8"]}
    )
    llm_res = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=dirty_rule,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=[],
            removed_noise=["firma adı ve adres bilgisi"],
        ),
    )
    assert llm_res.cleanup_source == "llm"
    assert llm_res.ingredients == []


def test_llm_cleaning_many_address_chunks_down_to_real_ingredients_is_not_reverted():
    raw = (
        "Şeker, kakao yağı, tam yağlı süt tozu, "
        "Gazi Umur Paşa, D. 4-6-8, Ferrero Türkiye, Polonya, "
        "Özel Seri, Yeni Ambalaj, Kampanya Kodu."
    )
    dirty_rule = parse_label_texts(combined_text=raw).model_copy(
        update={
            "ingredients": [
                "Şeker",
                "kakao yağı",
                "tam yağlı süt tozu",
                "Gazi Umur Paşa",
                "D. 4-6-8",
                "Ferrero Türkiye",
                "Özel Seri",
                "Yeni Ambalaj",
                "Kampanya Kodu",
            ]
        }
    )
    llm_res = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=dirty_rule,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=["Şeker", "Kakao yağı", "Tam yağlı süt tozu"],
            removed_noise=["adres ve ambalaj metinleri"],
        ),
    )
    assert llm_res.cleanup_source == "llm"
    assert llm_res.ingredients == ["Şeker", "Kakao yağı", "Tam yağlı süt tozu"]


def test_gemini_fails_over_to_backup_models_on_503_and_429():
    seen_urls: list[str] = []
    seen_thinking: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen_urls.append(str(request.url))
        body = json.loads(request.content.decode("utf-8"))
        seen_thinking.append(body["generationConfig"].get("thinkingConfig", {}))
        if "gemini-flash-lite-latest" in str(request.url):
            return httpx.Response(503, json={"error": {"message": "Overloaded"}})
        if "gemini-3.1-flash-lite" in str(request.url):
            return httpx.Response(429, json={"error": {"message": "Rate limited"}})
        return _gemini_ok_response(["Buğday unu", "Şeker"])

    cfg = Settings(
        llm_cleanup_enabled=True,
        llm_api_key="AIza" + "TestDummyKey1234567890",
        llm_model="gemini-flash-lite-latest",
        llm_fallback_models="gemini-3.1-flash-lite,gemini-2.5-flash",
        llm_thinking_level="minimal",
        llm_timeout_seconds=10.0,
        llm_retry_backoff_seconds=0.0,
    )
    raw = "İçindekiler: bgdy unu, skerr."
    rule_based = parse_label_texts(combined_text=raw)

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        result = refine_parsed_label_with_llm(
            raw_text=raw,
            rule_based=rule_based,
            settings=cfg,
            transport=lambda r, s: _call_gemini_cleanup(r, s, http_client=mock_client),
        )

    assert len(seen_urls) == 3
    assert "gemini-flash-lite-latest" in seen_urls[0]
    assert "gemini-3.1-flash-lite" in seen_urls[1]
    assert "gemini-2.5-flash" in seen_urls[2]
    assert seen_thinking[0] == {"thinkingLevel": "minimal"}
    assert seen_thinking[1] == {"thinkingLevel": "minimal"}
    assert seen_thinking[2] == {"thinkingBudget": 0}
    assert result.cleanup_source == "llm"
    assert result.ingredients == ["Buğday unu", "Şeker"]


def test_gemini_stops_immediately_on_401_without_trying_fallback_models():
    calls = 0

    def handler(_request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return httpx.Response(401, json={"error": {"message": "Invalid API key"}})

    cfg = Settings(
        llm_cleanup_enabled=True,
        llm_api_key="AIza" + "InvalidKey1234567890",
        llm_model="gemini-flash-lite-latest",
        llm_fallback_models="gemini-3.1-flash-lite,gemini-2.5-flash",
        llm_timeout_seconds=10.0,
        llm_retry_backoff_seconds=0.0,
    )
    raw = "İçindekiler: Şeker, kakao yağı."
    rule_based = parse_label_texts(combined_text=raw)

    with httpx.Client(transport=httpx.MockTransport(handler)) as mock_client:
        result = refine_parsed_label_with_llm(
            raw_text=raw,
            rule_based=rule_based,
            settings=cfg,
            transport=lambda r, s: _call_gemini_cleanup(r, s, http_client=mock_client),
        )

    assert calls == 1
    assert result.cleanup_source == "rule_based"


def test_llm_keeps_repaired_allergen_note_from_garbled_or_english_trace_warning():
    raw = (
        "İçindekiler: Şeker, tam yağlı süttozu, kakao yağı.\n"
        "minimum.May Contain Traces of Gluten, Egg, Sesame, Peanuts and Nuts. "
        "ENERJİ VE Besin ÖGELERi 1 paket icin (32 g) Enerji 149 kcal"
    )
    rule_based = parse_label_texts(combined_text=raw)
    assert all("Enerji" not in a and "Besin" not in a for a in rule_based.allergens)

    result = refine_parsed_label_with_llm(
        raw_text=raw,
        rule_based=rule_based,
        settings=_enabled_settings(),
        transport=lambda _r, _c: LlmCleanupProposal(
            ingredients=["Şeker", "Tam yağlı süttozu", "Kakao yağı"],
            allergen_notes=[
                "Eser miktarda glüten, yumurta, susam, yer fıstığı ve fındık içerebilir."
            ],
        ),
    )

    assert result.cleanup_source == "llm"
    assert any(
        "glüten" in a.lower() and "yumurta" in a.lower() and "fındık" in a.lower()
        for a in result.allergens
    )
    assert not any("May Contain" in a or "Besin" in a for a in result.allergens)
    assert not any("engellendi" in n for n in result.llm_audit_notes)

