"""Kullanıcı profiline (sağlık durumu, hedef, besin tercihi, alerji) göre deterministik uygunluk motoru."""

from __future__ import annotations

import re
from typing import Literal

from app.parser.normalizer import fold_turkish
from app.schemas.analysis import (
    AllergyIntolerance,
    PersonalEvaluationResult,
    PersonalFinding,
    PersonalVerdict,
    UserProfileInput,
)
from app.schemas.label import NutritionFacts, ParsedLabelData

# Çapraz bulaşma cümlelerini (eser/iz miktarda) ayırmak için desen
_TRACE_CLAUSE_RE = re.compile(
    r"(?:eser\s*miktarda|iz\s*miktarda|may\s+contain|contains\s+traces?)[^\n.]{0,180}",
    re.IGNORECASE,
)

# Alerjen / intolerans eşleştirme kuralları (kanıtlı bileşen eşleşmesi, yanlış pozitif korumalı)
_ALLERGY_RULES: dict[AllergyIntolerance, tuple[str, tuple[tuple[str, re.Pattern[str]], ...]]] = {
    "gluten": (
        "Gluten",
        (
            ("gluten", re.compile(r"\bgluten\w*")),
            ("buğday", re.compile(r"\bbugday\w*")),
            ("arpa", re.compile(r"\barpa\b")),
            ("çavdar", re.compile(r"\bcavdar\w*")),
            ("yulaf", re.compile(r"\byulaf\w*")),
            ("irmik", re.compile(r"\birmik\w*")),
            ("bulgur", re.compile(r"\bbulgur\w*")),
            ("kuskus", re.compile(r"\bkuskus\w*")),
            # maltodekstrin (genelde mısır/patates nişastası) hariç gerçek arpa maltı
            ("malt", re.compile(r"\bmalt\b(?!odekstrin)")),
        ),
    ),
    "lactose": (
        "Laktoz",
        (
            ("laktoz", re.compile(r"\blaktoz\b")),
            ("süt", re.compile(r"\bsut(?:u|tozu|lu|un)?\b")),
            ("peyniraltı suyu", re.compile(r"\bpeynir\s*alti\w*")),
            ("peynir", re.compile(r"\bpeynir\w*")),
            ("krema", re.compile(r"\bkrema\w*")),
            ("yoğurt", re.compile(r"\byogurt\w*")),
            ("tereyağı", re.compile(r"\btereyag\w*")),
            ("sade yağ", re.compile(r"\bsade\s+yag\w*")),
            ("ayran", re.compile(r"\bayran\b")),
            ("kefir", re.compile(r"\bkefir\b")),
            ("kaymak", re.compile(r"\bkaymak\w*")),
        ),
    ),
    "milk_protein": (
        "Süt Proteini",
        (
            ("süt proteini", re.compile(r"\bsut\s+proteini\b")),
            ("kazein / kazeinat", re.compile(r"\bkazein\w*")),
            ("peyniraltı suyu", re.compile(r"\bpeynir\s*alti\w*|\bwhey\b")),
            ("süt", re.compile(r"\bsut(?:u|tozu|lu|un)?\b")),
            ("peynir", re.compile(r"\bpeynir\w*")),
            ("krema", re.compile(r"\bkrema\w*")),
            ("yoğurt", re.compile(r"\byogurt\w*")),
            ("tereyağı", re.compile(r"\btereyag\w*")),
            ("sade yağ", re.compile(r"\bsade\s+yag\w*")),
            ("kaymak", re.compile(r"\bkaymak\w*")),
        ),
    ),
    "peanut": (
        "Yer Fıstığı",
        (
            ("yer fıstığı", re.compile(r"\byer\s*fisti[gk]\w*|\bpeanut\w*")),
        ),
    ),
    "tree_nuts": (
        "Kuruyemiş",
        (
            ("fındık", re.compile(r"\bfindik\w*")),
            ("badem", re.compile(r"\bbadem\w*")),
            ("ceviz", re.compile(r"\bceviz\w*")),
            ("Antep fıstığı", re.compile(r"\bantep\s*fisti[gk]\w*")),
            ("kaju", re.compile(r"\bkaju\w*")),
            ("sert kabuklu meyveler", re.compile(r"\bsert\s+kabuklu\b")),
            ("pikan / makadamya", re.compile(r"\bpikan\b|\bmakadamya\b")),
        ),
    ),
}

_SYRUP_RE = re.compile(
    r"\b(?:glikoz|glukoz|fruktoz|misir|invert)\s*(?:[-–/]\s*(?:fruktoz|glikoz)\s*)?(?:surub|surup|seker)\w*"
)
_ADDED_SUGAR_RE = re.compile(r"\b(?:seker|sofra\s+sekeri|sakkaroz|kamis\s+sekeri)\b")
_HYDROGENATED_RE = re.compile(r"\b(?:tam\s+hidrojenize|kismen\s+hidrojenize|hidrojenize|trans\s+yag)\b")
_LACTOSE_FREE_RE = re.compile(r"\blaktozsuz\b|\blactose\s*free\b")
_GLUTEN_FREE_RE = re.compile(r"\bglutensiz\b|\bgluten\s*free\b")


def _val(facts: NutritionFacts, field: str) -> float | None:
    item = getattr(facts, field, None)
    if item is None or item.value is None:
        return None
    return float(item.value)


def _fmt(value: float) -> str:
    if abs(value - round(value)) < 0.05:
        return str(int(round(value)))
    return f"{value:.1f}".replace(".", ",")


def _find_rule_matches(
    text: str,
    patterns: tuple[tuple[str, re.Pattern[str]], ...],
) -> list[str]:
    matched: list[str] = []
    for label, pattern in patterns:
        if pattern.search(text):
            matched.append(label)
    return matched


def _evaluate_allergy_check(
    *,
    allergy_key: AllergyIntolerance,
    display_reason: str,
    finding_category: Literal["allergy", "health"],
    main_text: str,
    trace_text: str,
    has_ingredients: bool,
    is_gluten_free_claim: bool,
    is_lactose_free_claim: bool,
) -> PersonalFinding:
    label_tr, patterns = _ALLERGY_RULES[allergy_key]

    if allergy_key == "lactose" and is_lactose_free_claim:
        return PersonalFinding(
            severity="positive",
            category=finding_category,
            title_tr="Laktozsuz ürün ifadesi tespit edildi",
            detail_tr=(
                "Etikette 'laktozsuz' ibaresi okundu; laktoz intoleransı açısından "
                "avantajlıdır (ambalaj beyanını yine de kontrol edin)."
            ),
        )

    direct_hits = _find_rule_matches(main_text, patterns)
    if allergy_key == "gluten" and is_gluten_free_claim and not direct_hits:
        return PersonalFinding(
            severity="positive",
            category=finding_category,
            title_tr="Glutensiz ürün ifadesi tespit edildi",
            detail_tr=(
                "Etikette 'glutensiz' ibaresi okundu; çölyak/gluten hassasiyeti için "
                "ambalaj üzerindeki sertifika/uyarıyı doğrulayarak değerlendirin."
            ),
        )

    if direct_hits:
        hits_str = ", ".join(dict.fromkeys(direct_hits[:3]))
        return PersonalFinding(
            severity="danger",
            category=finding_category,
            title_tr=f"{label_tr} tespit edildi ({hits_str})",
            detail_tr=(
                f"İçindekiler listesinde {hits_str} eşleşmesi bulundu. "
                f"{display_reason} profiliniz nedeniyle bu ürün sizin için uygun değildir."
            ),
        )

    trace_hits = _find_rule_matches(trace_text, patterns)
    if trace_hits:
        hits_str = ", ".join(dict.fromkeys(trace_hits[:3]))
        return PersonalFinding(
            severity="warning",
            category=finding_category,
            title_tr=f"{label_tr} için çapraz bulaşma uyarısı",
            detail_tr=(
                f"Doğrudan bileşenlerde görünmese de etikette eser/iz miktarda {hits_str} "
                f"uyarısı yer alıyor; {display_reason} açısından risk oluşturabilir."
            ),
        )

    if not has_ingredients:
        return PersonalFinding(
            severity="warning",
            category=finding_category,
            title_tr=f"İçindekiler okunamadığı için {label_tr.lower()} kontrol edilemedi",
            detail_tr=(
                f"{display_reason} güvenliği için içindekiler fotoğrafını net biçimde "
                "yeniden tarayın veya ambalajdan doğrudan kontrol edin."
            ),
        )

    return PersonalFinding(
        severity="info",
        category=finding_category,
        title_tr=f"Okunan içerikte {label_tr.lower()} eşleşmesi görülmedi",
        detail_tr=(
            f"Okunan metinde {label_tr.lower()} kaynağına rastlanmadı; ancak OCR "
            "eksikliği veya çapraz bulaşma riskine karşı ambalajı fiziksel olarak doğrulayın."
        ),
    )


def evaluate_user_profile(
    *,
    profile: UserProfileInput,
    parsed: ParsedLabelData,
    eval_facts: NutritionFacts,
    matrix: Literal["solid", "beverage"],
    overall_score: int | None,
) -> PersonalEvaluationResult:
    """Kullanıcı profiline göre ürüne özel bulgular ve uygunluk özeti üretir."""
    profile_name = profile.name.strip() or "Kullanıcı"
    basis_unit = "100 ml" if matrix == "beverage" else "100 g"
    findings: list[PersonalFinding] = []

    main_ing_corpus = fold_turkish(
        " ".join(
            part
            for part in (
                parsed.ingredients_raw or "",
                " ".join(parsed.ingredients),
            )
            if part
        )
    )
    raw_folded = fold_turkish(parsed.raw_text or "")
    trace_clauses = _TRACE_CLAUSE_RE.findall(raw_folded)
    trace_corpus = " ".join(trace_clauses)

    has_ingredients = bool(parsed.ingredients or (parsed.ingredients_raw or "").strip())
    # Doğrudan içindekiler okunamadıysa alerjen özetini yedek kaynak olarak ekle
    if not has_ingredients and parsed.allergens:
        non_trace_allergens = [
            fold_turkish(a)
            for a in parsed.allergens
            if fold_turkish(a) and fold_turkish(a) not in trace_corpus
        ]
        if non_trace_allergens:
            main_ing_corpus = (main_ing_corpus + " " + " ".join(non_trace_allergens)).strip()
    is_gluten_free = bool(_GLUTEN_FREE_RE.search(raw_folded))
    is_lactose_free = bool(_LACTOSE_FREE_RE.search(raw_folded))
    has_syrup = bool(_SYRUP_RE.search(main_ing_corpus))
    has_added_sugar = bool(_ADDED_SUGAR_RE.search(main_ing_corpus))
    has_hydrogenated = bool(_HYDROGENATED_RE.search(main_ing_corpus))

    sugar = _val(eval_facts, "sugar_g")
    salt = _val(eval_facts, "salt_g")
    sat_fat = _val(eval_facts, "saturated_fat_g")
    fat = _val(eval_facts, "fat_g")
    protein = _val(eval_facts, "protein_g")
    fiber = _val(eval_facts, "fiber_g")
    kcal = _val(eval_facts, "energy_kcal")
    carb = _val(eval_facts, "carbohydrate_g")

    # 1) Çölyak + Alerji / İntolerans kontrolleri (en yüksek öncelik)
    checked_allergies: set[AllergyIntolerance] = set()
    if "celiac" in profile.health_conditions:
        checked_allergies.add("gluten")
        findings.append(
            _evaluate_allergy_check(
                allergy_key="gluten",
                display_reason="Çölyak hastalığı",
                finding_category="health",
                main_text=main_ing_corpus,
                trace_text=trace_corpus,
                has_ingredients=has_ingredients,
                is_gluten_free_claim=is_gluten_free,
                is_lactose_free_claim=is_lactose_free,
            )
        )

    for allergy in profile.allergies:
        if allergy in checked_allergies:
            continue
        checked_allergies.add(allergy)
        label_tr = _ALLERGY_RULES[allergy][0]
        findings.append(
            _evaluate_allergy_check(
                allergy_key=allergy,
                display_reason=f"{label_tr} alerjisi / intoleransı",
                finding_category="allergy",
                main_text=main_ing_corpus,
                trace_text=trace_corpus,
                has_ingredients=has_ingredients,
                is_gluten_free_claim=is_gluten_free,
                is_lactose_free_claim=is_lactose_free,
            )
        )

    # 2) Sağlık durumları (Diyabet, Hipertansiyon, Kalp / Kolesterol)
    sugar_low_thr = 2.5 if matrix == "beverage" else 5.0
    sugar_high_thr = 7.5 if matrix == "beverage" else 15.0
    sat_low_thr = 0.75 if matrix == "beverage" else 1.5
    sat_high_thr = 2.5 if matrix == "beverage" else 5.0
    fat_low_thr = 1.5 if matrix == "beverage" else 3.0
    fat_high_thr = 8.75 if matrix == "beverage" else 17.5

    if "diabetes" in profile.health_conditions:
        if sugar is not None:
            if sugar >= sugar_high_thr:
                syrup_note = " ve şurup içeriyor" if has_syrup else ""
                findings.append(
                    PersonalFinding(
                        severity="danger",
                        category="health",
                        title_tr=f"Yüksek şeker ({_fmt(sugar)} g/{basis_unit}) — Diyabet için uygun değil",
                        detail_tr=(
                            f"Ürün {basis_unit}'da {_fmt(sugar)} g şeker{syrup_note} barındırıyor. "
                            "Kan şekerini hızlı yükseltebileceği için diyabet profili açısından önerilmez."
                        ),
                    )
                )
            elif sugar > sugar_low_thr or has_syrup:
                findings.append(
                    PersonalFinding(
                        severity="warning",
                        category="health",
                        title_tr=f"Orta düzey şeker ({_fmt(sugar)} g/{basis_unit}) — Porsiyon kontrolü gerekir",
                        detail_tr=(
                            f"{basis_unit}'da {_fmt(sugar)} g şeker okundu"
                            + (" ve glikoz/fruktoz şurubu içeriyor." if has_syrup else ".")
                            + " Diyabet takibinde küçük porsiyonla ve ölçülü tüketilmelidir."
                        ),
                    )
                )
            else:
                findings.append(
                    PersonalFinding(
                        severity="positive",
                        category="health",
                        title_tr=f"Düşük şeker ({_fmt(sugar)} g/{basis_unit}) — Şeker kontrolüne uyumlu",
                        detail_tr=(
                            f"TGK düşük şeker eşiğinin (<= {_fmt(sugar_low_thr)} g/{basis_unit}) altında; "
                            "şeker kontrolü açısından avantajlı bir profil sunuyor."
                        ),
                    )
                )
        elif has_syrup or has_added_sugar:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="health",
                    title_tr="İlave şeker / şurup tespit edildi (şeker gramajı eksik)",
                    detail_tr=(
                        "Besin tablosunda şeker değeri okunamadı ancak içindekilerde şeker/şurup yer alıyor; "
                        "diyabet profili için dikkatli olunmalıdır."
                    ),
                )
            )

    if "hypertension" in profile.health_conditions:
        if salt is not None:
            if salt >= 1.5:
                findings.append(
                    PersonalFinding(
                        severity="danger",
                        category="health",
                        title_tr=f"Yüksek tuz ({_fmt(salt)} g/{basis_unit}) — Hipertansiyon için uygun değil",
                        detail_tr=(
                            f"{basis_unit}'da {_fmt(salt)} g tuz yüksek sınıftadır (>= 1,5 g). "
                            "Yüksek tansiyon profili nedeniyle tüketimden kaçınılması önerilir."
                        ),
                    )
                )
            elif salt > 0.3:
                findings.append(
                    PersonalFinding(
                        severity="warning",
                        category="health",
                        title_tr=f"Orta düzey tuz ({_fmt(salt)} g/{basis_unit}) — Tansiyon takibi gerekir",
                        detail_tr=(
                            f"{basis_unit}'da {_fmt(salt)} g tuz içerir; günlük toplam tuz limitini "
                            "aşmamak için porsiyon miktarına dikkat edin."
                        ),
                    )
                )
            else:
                findings.append(
                    PersonalFinding(
                        severity="positive",
                        category="health",
                        title_tr=f"Düşük tuz ({_fmt(salt)} g/{basis_unit}) — Tansiyon dostu düzeyde",
                        detail_tr=(
                            f"TGK düşük tuz ölçütüne (<= 0,3 g/{basis_unit}) uyuyor; "
                            "hipertansiyon profili açısından olumlu."
                        ),
                    )
                )

    if "heart_cholesterol" in profile.health_conditions:
        if sat_fat is not None:
            if sat_fat >= sat_high_thr or has_hydrogenated:
                hydro_note = " ve hidrojenize yağ içeriyor" if has_hydrogenated else ""
                findings.append(
                    PersonalFinding(
                        severity="danger",
                        category="health",
                        title_tr=f"Yüksek doymuş yağ ({_fmt(sat_fat)} g/{basis_unit}) — Kalp sağlığı için dikkat",
                        detail_tr=(
                            f"{basis_unit}'da {_fmt(sat_fat)} g doymuş yağ{hydro_note} bulunuyor "
                            f"(yüksek eşik >= {_fmt(sat_high_thr)} g). Kalp / kolesterol profili için uygun görünmüyor."
                        ),
                    )
                )
            elif sat_fat > sat_low_thr:
                findings.append(
                    PersonalFinding(
                        severity="warning",
                        category="health",
                        title_tr=f"Orta düzey doymuş yağ ({_fmt(sat_fat)} g/{basis_unit})",
                        detail_tr=(
                            "Kalp ve kolesterol dengesi için sık ve büyük porsiyonlarda tüketilmemelidir."
                        ),
                    )
                )
            else:
                findings.append(
                    PersonalFinding(
                        severity="positive",
                        category="health",
                        title_tr=f"Düşük doymuş yağ ({_fmt(sat_fat)} g/{basis_unit}) — Kalp dostu düzeyde",
                        detail_tr=(
                            f"Doymuş yağ miktarı TGK düşük sınırında (<= {_fmt(sat_low_thr)} g/{basis_unit})."
                        ),
                    )
                )
        elif has_hydrogenated:
            findings.append(
                PersonalFinding(
                    severity="danger",
                    category="health",
                    title_tr="Hidrojenize / trans yağ ifadesi tespit edildi",
                    detail_tr=(
                        "İçindekilerde hidrojenize yağ geçiyor; kalp ve damar sağlığı açısından "
                        "önerilmez."
                    ),
                )
            )

    # 3) Beslenme hedefi yorumu
    portion_hint = ""
    if (
        parsed.nutrition.portion_size_value is not None
        and parsed.nutrition.portion_size_unit
    ):
        portion_hint = (
            f" (Etiket porsiyonu: {_fmt(parsed.nutrition.portion_size_value)} "
            f"{parsed.nutrition.portion_size_unit})"
        )

    if profile.goal == "lose_weight":
        if kcal is not None and kcal >= 400.0:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="goal",
                    title_tr=f"Kilo verme hedefi için yüksek enerji yoğunluğu ({_fmt(kcal)} kcal/{basis_unit})",
                    detail_tr=(
                        f"Kalori yoğunluğu yüksek; kilo verme sürecinde küçük porsiyon kontrolü gerekir{portion_hint}."
                    ),
                )
            )
        elif sugar is not None and sugar >= sugar_high_thr:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="goal",
                    title_tr=f"Kilo verme hedefi için yüksek şeker ({_fmt(sugar)} g/{basis_unit})",
                    detail_tr="Yüksek şeker oranı tokluk süresini kısaltıp günlük kalori fazlasına yol açabilir.",
                )
            )
        elif kcal is not None and kcal <= 180.0:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="goal",
                    title_tr=f"Kilo verme hedefiyle uyumlu kalori ({_fmt(kcal)} kcal/{basis_unit})",
                    detail_tr=f"Enerji yoğunluğu makul düzeyde; dengeli bir öğün parçası olabilir{portion_hint}.",
                )
            )
        elif kcal is not None:
            findings.append(
                PersonalFinding(
                    severity="info",
                    category="goal",
                    title_tr=f"Kilo verme hedefi: orta enerji ({_fmt(kcal)} kcal/{basis_unit})",
                    detail_tr=f"Günlük kalori bütçene göre porsiyon miktarını ayarlaman önerilir{portion_hint}.",
                )
            )

    elif profile.goal == "gain_weight":
        if kcal is not None and kcal >= 350.0:
            sugar_extra = (
                " Ancak yüksek şeker içeriği nedeniyle daha kaliteli kalori kaynaklarıyla desteklenmesi iyi olur."
                if sugar is not None and sugar >= 20.0
                else " Kalori fazlası oluşturmak açısından destekleyici bir enerji yoğunluğuna sahip."
            )
            findings.append(
                PersonalFinding(
                    severity="positive" if (sugar is None or sugar < 20.0) else "info",
                    category="goal",
                    title_tr=f"Kilo alma hedefi için yüksek enerji ({_fmt(kcal)} kcal/{basis_unit})",
                    detail_tr=f"{basis_unit}'da {_fmt(kcal)} kcal sunuyor.{sugar_extra}{portion_hint}",
                )
            )
        elif kcal is not None and kcal < 120.0:
            findings.append(
                PersonalFinding(
                    severity="info",
                    category="goal",
                    title_tr=f"Kilo alma hedefi için düşük kalori ({_fmt(kcal)} kcal/{basis_unit})",
                    detail_tr="Tek başına yeterli enerji fazlası sağlamaz; yüksek enerjili besinlerle eşleştirilebilir.",
                )
            )

    elif profile.goal == "build_muscle":
        if protein is not None:
            protein_kcal_ratio = (
                (protein * 4.0 / kcal) if (kcal is not None and kcal > 0) else 0.0
            )
            if protein >= 12.0 or protein_kcal_ratio >= 0.20:
                findings.append(
                    PersonalFinding(
                        severity="positive",
                        category="goal",
                        title_tr=f"Kas geliştirme hedefine uygun protein ({_fmt(protein)} g/{basis_unit})",
                        detail_tr=(
                            f"{basis_unit}'da {_fmt(protein)} g protein içerir; "
                            "kas onarımı ve günlük protein hedefini destekler."
                        ),
                    )
                )
            elif protein >= 6.0:
                findings.append(
                    PersonalFinding(
                        severity="info",
                        category="goal",
                        title_tr=f"Kas geliştirme hedefi için orta protein ({_fmt(protein)} g/{basis_unit})",
                        detail_tr="Makul protein katkısı sunar; yüksek proteinli bir öğünle desteklenebilir.",
                    )
                )
            else:
                findings.append(
                    PersonalFinding(
                        severity="warning",
                        category="goal",
                        title_tr=f"Kas geliştirme hedefi için düşük protein ({_fmt(protein)} g/{basis_unit})",
                        detail_tr=(
                            f"Protein oranı zayıf ({_fmt(protein)} g/{basis_unit}); "
                            "antrenman sonrası ana protein kaynağı olarak yeterli olmaz."
                        ),
                    )
                )
        elif carb is not None:
            findings.append(
                PersonalFinding(
                    severity="info",
                    category="goal",
                    title_tr="Protein değeri okunamadı",
                    detail_tr="Kas geliştirme değerlendirmesi için besin tablosundan protein bilgisini ekleyebilirsiniz.",
                )
            )

    elif profile.goal == "balanced" and overall_score is not None:
        if overall_score >= 75:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="goal",
                    title_tr="Dengeli beslenme hedefiyle uyumlu genel profil",
                    detail_tr=f"Genel ürün puanı ({overall_score}/100) günlük dengeli beslenme açısından olumlu.",
                )
            )
        elif overall_score < 50:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="goal",
                    title_tr="Dengeli beslenme için sık tüketim önerilmez",
                    detail_tr=f"Genel ürün puanı ({overall_score}/100) düşük; ara sıra ve küçük porsiyonla tüketmek daha dengeli olur.",
                )
            )

    # 4) Besin tercihleri (TGK / AB 1924/2006 beslenme beyanı eşikleri)
    if "high_protein" in profile.preferences and protein is not None:
        protein_kcal_ratio = (
            (protein * 4.0 / kcal) if (kcal is not None and kcal > 0) else 0.0
        )
        if protein >= 12.0 or protein_kcal_ratio >= 0.20:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="preference",
                    title_tr=f"Yüksek protein tercihini karşılıyor ({_fmt(protein)} g/{basis_unit})",
                    detail_tr="Protein oranı yüksek (TGK yüksek protein eşiğine yakın/uygun).",
                )
            )
        elif protein < 6.0:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="preference",
                    title_tr=f"Yüksek protein tercihi için düşük ({_fmt(protein)} g/{basis_unit})",
                    detail_tr="Bu ürün yüksek protein önceliğinize göre düşük protein içeriğine sahip.",
                )
            )

    if "low_sugar" in profile.preferences and sugar is not None:
        if sugar <= sugar_low_thr:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="preference",
                    title_tr=f"Düşük şeker tercihini karşılıyor ({_fmt(sugar)} g/{basis_unit})",
                    detail_tr=f"TGK düşük şeker sınırının (<= {_fmt(sugar_low_thr)} g/{basis_unit}) altında.",
                )
            )
        elif sugar >= sugar_high_thr:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="preference",
                    title_tr=f"Düşük şeker tercihinizle çelişiyor ({_fmt(sugar)} g/{basis_unit})",
                    detail_tr="Şeker miktarı yüksek düzeyde.",
                )
            )

    if "low_salt" in profile.preferences and salt is not None:
        if salt <= 0.3:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="preference",
                    title_tr=f"Düşük tuz tercihini karşılıyor ({_fmt(salt)} g/{basis_unit})",
                    detail_tr="TGK düşük tuz ölçütüne (<= 0,3 g) uygun.",
                )
            )
        elif salt >= 1.5:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="preference",
                    title_tr=f"Düşük tuz tercihinizle çelişiyor ({_fmt(salt)} g/{basis_unit})",
                    detail_tr="Tuz oranı yüksek düzeyde (>= 1,5 g).",
                )
            )

    if "low_fat" in profile.preferences and fat is not None:
        if fat <= fat_low_thr:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="preference",
                    title_tr=f"Düşük yağ tercihini karşılıyor ({_fmt(fat)} g/{basis_unit})",
                    detail_tr=f"TGK düşük yağ ölçütüne (<= {_fmt(fat_low_thr)} g/{basis_unit}) uygun.",
                )
            )
        elif fat >= fat_high_thr:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="preference",
                    title_tr=f"Düşük yağ tercihinizle çelişiyor ({_fmt(fat)} g/{basis_unit})",
                    detail_tr="Toplam yağ miktarı yüksek düzeyde.",
                )
            )

    if "high_fiber" in profile.preferences and fiber is not None:
        if fiber >= 6.0:
            findings.append(
                PersonalFinding(
                    severity="positive",
                    category="preference",
                    title_tr=f"Yüksek lif tercihini karşılıyor ({_fmt(fiber)} g/{basis_unit})",
                    detail_tr="TGK yüksek lif ölçütünü (>= 6 g/100 g) karşılıyor.",
                )
            )
        elif fiber >= 3.0:
            findings.append(
                PersonalFinding(
                    severity="info",
                    category="preference",
                    title_tr=f"Lif kaynağı ({_fmt(fiber)} g/{basis_unit})",
                    detail_tr="Yüksek lif sınırının (6 g) altında ancak lif kaynağı (>= 3 g) düzeyinde.",
                )
            )
        else:
            findings.append(
                PersonalFinding(
                    severity="warning",
                    category="preference",
                    title_tr=f"Yüksek lif tercihi için düşük ({_fmt(fiber)} g/{basis_unit})",
                    detail_tr="Lif miktarı 3 g/100 g eşiğinin altında.",
                )
            )

    # Bulguları önem sırasına göre diz: danger -> warning -> positive -> info
    severity_rank = {"danger": 0, "warning": 1, "positive": 2, "info": 3}
    findings.sort(key=lambda item: severity_rank[item.severity])

    danger_items = [f for f in findings if f.severity == "danger"]
    warning_items = [f for f in findings if f.severity == "warning"]
    positive_items = [f for f in findings if f.severity == "positive"]

    has_any_nutrition = any(
        v is not None for v in (kcal, fat, sat_fat, carb, sugar, fiber, protein, salt)
    )

    verdict: PersonalVerdict
    if danger_items:
        verdict = "not_suitable"
        top_reason = danger_items[0].title_tr
        headline = f"{profile_name} için uygun görünmüyor — {top_reason}."
    elif not has_ingredients and not has_any_nutrition:
        verdict = "insufficient_data"
        headline = f"{profile_name} için kişisel değerlendirme yapılabilecek yeterli etiket verisi okunamadı."
    elif warning_items:
        verdict = "caution"
        headline = (
            f"{profile_name} için dikkatli tüketim önerilir "
            f"({len(warning_items)} dikkat noktası"
            + (f", {len(positive_items)} olumlu yön)." if positive_items else ").")
        )
    elif positive_items or findings:
        verdict = "suitable"
        headline = f"{profile_name} için mevcut etiket verilerine göre uyumlu görünüyor."
    else:
        verdict = "insufficient_data"
        headline = f"{profile_name} profilinin kriterlerini kontrol etmek için besin tablosu verisi eksik."

    return PersonalEvaluationResult(
        profile_name=profile_name,
        overall_verdict=verdict,
        headline_tr=headline,
        findings=findings,
    )
