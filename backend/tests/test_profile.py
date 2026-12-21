"""Kullanıcı profiline göre kişisel uygunluk motoru ve API entegrasyon testleri."""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.analyzer import analyze_label
from app.main import app
from app.parser import parse_label_texts
from app.schemas.analysis import UserProfileInput


def test_celiac_detects_direct_gluten_and_never_guarantees_safety_when_absent() -> None:
    """Çölyak profilinde buğday/gluten kırmızı uyarı vermeli; görülmediğinde fiziksel kontrol istemelidir."""
    with_gluten = parse_label_texts(
        combined_text=(
            "İçindekiler: Buğday unu, şeker, bitkisel yağ, tuz.\n"
            "Besin Değerleri (100 g için): Enerji 450 kcal, Yağ 18 g, Doymuş yağ 6 g, "
            "Karbonhidrat 64 g, Şeker 22 g, Protein 7 g, Tuz 0,8 g"
        )
    )
    celiac_profile = UserProfileInput(
        name="Ali",
        age=23,
        health_conditions=["celiac"],
        goal="balanced",
        allergies=["gluten"],
    )
    res_bad = analyze_label(with_gluten, category_id="chocolate_wafer", user_profile=celiac_profile)
    pe = res_bad.personal_evaluation
    assert pe is not None
    assert pe.profile_name == "Ali"
    assert pe.overall_verdict == "not_suitable"
    assert any(f.severity == "danger" and "Gluten" in f.title_tr for f in pe.findings)

    # Gluten içermeyen etiket: "kesin güvenlidir" dememeli, fiziksel doğrulama istemeli
    no_gluten = parse_label_texts(
        combined_text=(
            "İçindekiler: Pastörize inek sütü, yoğurt kültürü, tuz.\n"
            "Besin Değerleri (100 g için): Enerji 62 kcal, Yağ 3,2 g, Doymuş yağ 2 g, "
            "Karbonhidrat 4,5 g, Şeker 4,0 g, Protein 3,8 g, Tuz 0,15 g"
        )
    )
    res_clean = analyze_label(no_gluten, category_id="yogurt_ayran", user_profile=celiac_profile)
    pe_clean = res_clean.personal_evaluation
    assert pe_clean is not None
    assert pe_clean.overall_verdict != "not_suitable"
    gluten_findings = [f for f in pe_clean.findings if "gluten" in f.title_tr.lower()]
    assert len(gluten_findings) == 1  # celiac + gluten tekilleştirilmeli
    assert gluten_findings[0].severity == "info"
    assert "fiziksel" in gluten_findings[0].detail_tr.lower()


def test_cross_contamination_warning_for_tree_nuts_and_diabetes_hypertension_rules() -> None:
    """Eser miktarda kuruyemiş uyarısı, diyabet yüksek şeker ve hipertansiyon düşük/yüksek tuz doğru çalışmalıdır."""
    parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Şeker, kakao yağı, tam yağlı süt tozu, pirinç patlağı. "
            "Eser miktarda fındık ve badem içerebilir.\n"
            "Besin Değerleri (100 g için): Enerji 510 kcal, Yağ 26 g, Doymuş yağ 16 g, "
            "Karbonhidrat 60 g, Şeker 42 g, Lif 2 g, Protein 5 g, Tuz 0,25 g"
        )
    )
    profile = UserProfileInput(
        name="Ayşe",
        age=48,
        health_conditions=["diabetes", "hypertension", "heart_cholesterol"],
        goal="lose_weight",
        preferences=["low_sugar", "low_salt"],
        allergies=["tree_nuts"],
    )
    result = analyze_label(parsed, category_id="chocolate_wafer", user_profile=profile)
    pe = result.personal_evaluation
    assert pe is not None
    assert pe.overall_verdict == "not_suitable"
    assert any(f.severity == "danger" and "Diyabet" in f.title_tr for f in pe.findings)
    assert any(f.severity == "danger" and "doymuş yağ" in f.title_tr.lower() for f in pe.findings)
    assert any(f.severity == "positive" and "Düşük tuz" in f.title_tr for f in pe.findings)
    assert any(f.severity == "warning" and "çapraz bulaşma" in f.title_tr.lower() for f in pe.findings)


def test_muscle_goal_and_high_protein_preference_via_api() -> None:
    """Kas geliştirme + yüksek protein profili /api/v1/analyze üzerinden tam yanıt döndürmelidir."""
    client = TestClient(app)
    parsed = parse_label_texts(
        combined_text=(
            "İçindekiler: Pastörize yağsız süt, süt proteini, yoğurt kültürü, yulaf lifi.\n"
            "Besin Değerleri (100 g için): Enerji 95 kcal, Yağ 0,8 g, Doymuş yağ 0,5 g, "
            "Karbonhidrat 6,0 g, Şeker 4,2 g, Lif 6,5 g, Protein 15,0 g, Tuz 0,15 g"
        )
    )

    resp = client.post(
        "/api/v1/analyze",
        json={
            "parsed_label": parsed.model_dump(),
            "category_id": "yogurt_ayran",
            "user_profile": {
                "name": "Mert",
                "age": 25,
                "health_conditions": [],
                "goal": "build_muscle",
                "preferences": ["high_protein", "high_fiber", "low_sugar"],
                "allergies": [],
            },
        },
    )
    assert resp.status_code == 200
    pe = resp.json()["analysis"]["personal_evaluation"]
    assert pe is not None
    assert pe["profile_name"] == "Mert"
    assert pe["overall_verdict"] == "suitable"
    assert any(f["severity"] == "positive" and "protein" in f["title_tr"].lower() for f in pe["findings"])
    assert any(f["severity"] == "positive" and "lif" in f["title_tr"].lower() for f in pe["findings"])

    # Profil gönderilmezse geriye dönük uyumlu olarak personal_evaluation None dönmeli
    resp_no_profile = client.post(
        "/api/v1/analyze",
        json={"parsed_label": parsed.model_dump(), "category_id": "yogurt_ayran"},
    )
    assert resp_no_profile.status_code == 200
    assert resp_no_profile.json()["analysis"]["personal_evaluation"] is None
