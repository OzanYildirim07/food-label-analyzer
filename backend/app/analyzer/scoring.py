"""Mevzuata dayalı beslenme beyanı kontrolleri ve açıklanabilir puanlama."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal

from app.analyzer.knowledge_base import KnowledgeBase
from app.parser.normalizer import fold_turkish
from app.schemas.analysis import (
    AdditiveAnalysis,
    CriterionStatus,
    IngredientWatchItem,
    NutritionClaimEvaluation,
    ScoreCriterionBreakdown,
    ScoreStatus,
)
from app.schemas.label import NutritionFacts, ParsedLabelData

_CRITERION_LABELS_TR = {
    "sugar_g": "Şeker",
    "saturated_fat_g": "Doymuş Yağ",
    "salt_g": "Tuz",
    "energy_kcal": "Enerji Yoğunluğu",
    "fiber_g": "Lif (Posa)",
    "protein_g": "Protein",
}

_CORE_SCORING_FIELDS = ("energy_kcal", "sugar_g", "saturated_fat_g", "salt_g")


@dataclass(slots=True)
class ScoringOutcome:
    """Puanlama motorunun ham sonucu."""

    score_status: ScoreStatus
    overall_score: int | None
    breakdown: list[ScoreCriterionBreakdown]
    missing_fields: list[str]
    positives: list[str]
    cautions: list[str]
    source_ids: set[str]


def select_evaluation_nutrition(
    parsed: ParsedLabelData,
) -> tuple[NutritionFacts | None, str | None]:
    """Analiz için kullanılacak standart 100g/100ml besin tablosunu seçer."""
    basis = parsed.nutrition.reference_basis
    if basis in ("per_100g", "per_100ml"):
        return parsed.nutrition, None

    if basis == "per_portion" and parsed.normalized_per_100 is not None:
        return parsed.normalized_per_100, None

    if basis == "per_portion":
        return None, (
            "Besin değerleri porsiyon bazlı ancak porsiyon ölçüsü (g/ml) bilinmediği için "
            "standart 100 g/ml karşılaştırması ve genel puan hesaplanmadı."
        )

    return None, (
        "Besin değerlerinin 100 g, 100 ml veya porsiyon temeli belirlenemediği için "
        "genel puan hesaplanmadı."
    )


def evaluate_nutrition_claims(
    facts: NutritionFacts | None,
    matrix: Literal["solid", "beverage"],
    kb: KnowledgeBase,
) -> list[NutritionClaimEvaluation]:
    """Türk Gıda Kodeksi Beslenme Beyanları Yönetmeliği sınırlarını denetler."""
    if facts is None:
        return []

    claims_cfg = kb.nutrition_claims
    evaluations: list[NutritionClaimEvaluation] = []
    is_liquid = matrix == "beverage" or facts.reference_basis == "per_100ml"
    basis_unit = "100 ml" if is_liquid else "100 g"

    if facts.sugar_g is not None and facts.sugar_g.value is not None:
        val = facts.sugar_g.value
        sugar_free_max = claims_cfg["sugar_free"][
            "liquid_max_per_100ml" if is_liquid else "solid_max_per_100g"
        ]
        low_sugar_max = claims_cfg["low_sugar"][
            "liquid_max_per_100ml" if is_liquid else "solid_max_per_100g"
        ]
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="sugar_free",
                label_tr=claims_cfg["sugar_free"]["label_tr"],
                meets_criteria=val <= sugar_free_max,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır <= {sugar_free_max:g} g)",
            )
        )
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="low_sugar",
                label_tr=claims_cfg["low_sugar"]["label_tr"],
                meets_criteria=val <= low_sugar_max,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır <= {low_sugar_max:g} g)",
            )
        )

    if facts.fat_g is not None and facts.fat_g.value is not None:
        val = facts.fat_g.value
        low_fat_max = claims_cfg["low_fat"][
            "liquid_max_per_100ml" if is_liquid else "solid_max_per_100g"
        ]
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="low_fat",
                label_tr=claims_cfg["low_fat"]["label_tr"],
                meets_criteria=val <= low_fat_max,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır <= {low_fat_max:g} g)",
            )
        )

    if facts.saturated_fat_g is not None and facts.saturated_fat_g.value is not None:
        val = facts.saturated_fat_g.value
        low_sfa_max = claims_cfg["low_saturated_fat"][
            "liquid_max_per_100ml" if is_liquid else "solid_max_per_100g"
        ]
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="low_saturated_fat",
                label_tr=claims_cfg["low_saturated_fat"]["label_tr"],
                meets_criteria=val <= low_sfa_max,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır <= {low_sfa_max:g} g)",
            )
        )

    if facts.salt_g is not None and facts.salt_g.value is not None:
        val = facts.salt_g.value
        low_salt_max = claims_cfg["low_salt"][
            "liquid_max_per_100ml" if is_liquid else "solid_max_per_100g"
        ]
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="low_salt",
                label_tr=claims_cfg["low_salt"]["label_tr"],
                meets_criteria=val <= low_salt_max,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır <= {low_salt_max:g} g)",
            )
        )

    if facts.fiber_g is not None and facts.fiber_g.value is not None:
        val = facts.fiber_g.value
        src_min = claims_cfg["source_of_fiber"]["min_per_100g"]
        high_min = claims_cfg["high_fiber"]["min_per_100g"]
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="source_of_fiber",
                label_tr=claims_cfg["source_of_fiber"]["label_tr"],
                meets_criteria=val >= src_min,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır >= {src_min:g} g/100 g)",
            )
        )
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="high_fiber",
                label_tr=claims_cfg["high_fiber"]["label_tr"],
                meets_criteria=val >= high_min,
                basis_note=f"{basis_unit} içinde {val:g} g (yasal sınır >= {high_min:g} g/100 g)",
            )
        )

    if (
        facts.protein_g is not None
        and facts.protein_g.value is not None
        and facts.energy_kcal is not None
        and facts.energy_kcal.value is not None
        and facts.energy_kcal.value > 0
    ):
        energy_share = (facts.protein_g.value * 4.0 / facts.energy_kcal.value) * 100.0
        src_pct = claims_cfg["source_of_protein"]["min_energy_share_pct"]
        high_pct = claims_cfg["high_protein"]["min_energy_share_pct"]
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="source_of_protein",
                label_tr=claims_cfg["source_of_protein"]["label_tr"],
                meets_criteria=energy_share >= src_pct,
                basis_note=f"Enerjinin %{energy_share:.1f}'i proteinden (yasal sınır >= %{src_pct:g})",
            )
        )
        evaluations.append(
            NutritionClaimEvaluation(
                claim_id="high_protein",
                label_tr=claims_cfg["high_protein"]["label_tr"],
                meets_criteria=energy_share >= high_pct,
                basis_note=f"Enerjinin %{energy_share:.1f}'i proteinden (yasal sınır >= %{high_pct:g})",
            )
        )

    return evaluations


def _score_limit_nutrient(value: float, scale: dict[str, Any]) -> tuple[float, CriterionStatus]:
    """Düşük olması tercih edilen besin öğeleri için 0-100 parça-doğrusal alt puan."""
    low = float(scale["low"])
    medium = float(scale["medium"])
    high = float(scale["high"])

    if value <= low:
        return 100.0, "positive"
    if value <= medium:
        ratio = (value - low) / max(medium - low, 1e-6)
        return round(100.0 - ratio * 40.0, 1), "neutral"
    if value <= high:
        ratio = (value - medium) / max(high - medium, 1e-6)
        return round(60.0 - ratio * 45.0, 1), "caution"

    excess_ratio = min(1.0, (value - high) / max(high * 0.5, 1e-6))
    return round(max(0.0, 15.0 - excess_ratio * 15.0), 1), "caution"


def _score_positive_nutrient(value: float, scale: dict[str, Any]) -> tuple[float, CriterionStatus]:
    """Lif ve protein gibi destekleyici öğeler için 0-100 alt puan."""
    source_th = float(scale["source"])
    high_th = float(scale["high"])

    if value <= 0.0:
        return 30.0, "neutral"
    if value < source_th:
        ratio = value / max(source_th, 1e-6)
        return round(30.0 + ratio * 45.0, 1), "neutral"
    if value < high_th:
        ratio = (value - source_th) / max(high_th - source_th, 1e-6)
        return round(75.0 + ratio * 25.0, 1), "positive"
    return 100.0, "positive"


def compute_category_score(
    facts: NutritionFacts | None,
    matrix: Literal["solid", "beverage"],
    weights: dict[str, float],
    sweetener_penalty: float,
    has_non_nutritive_sweetener: bool,
    kb: KnowledgeBase,
) -> ScoringOutcome:
    """Mevcut veriler yeterliyse kategori ağırlıklı, açıklanabilir 0-100 puanı hesaplar."""
    if facts is None:
        return ScoringOutcome(
            score_status="insufficient_data",
            overall_score=None,
            breakdown=[],
            missing_fields=list(_CORE_SCORING_FIELDS),
            positives=[],
            cautions=[],
            source_ids=set(),
        )

    scales = kb.scoring_scales[matrix]
    breakdown: list[ScoreCriterionBreakdown] = []
    missing_fields: list[str] = []
    positives: list[str] = []
    cautions: list[str] = []
    used_sources: set[str] = set()

    total_weight_available = 0.0
    weighted_sum = 0.0
    basis_text = "100 ml" if matrix == "beverage" else "100 g"

    for criterion, weight in weights.items():
        if criterion == "protein_g":
            protein_item = facts.protein_g
            energy_item = facts.energy_kcal
            if (
                protein_item is None
                or protein_item.value is None
                or energy_item is None
                or energy_item.value is None
                or energy_item.value <= 0
            ):
                missing_fields.append("protein_g")
                continue

            protein_share = (protein_item.value * 4.0 / energy_item.value) * 100.0
            scale = scales["protein_energy_pct"]
            sub_score, status = _score_positive_nutrient(protein_share, scale)
            src_ids = list(scale.get("source_ids", []))
            used_sources.update(src_ids)

            if status == "positive":
                explanation = (
                    f"{basis_text} içinde {protein_item.value:g} g protein "
                    f"(enerjinin %{protein_share:.1f}'i) ile güçlü protein katkısı."
                )
                positives.append(explanation)
            else:
                explanation = (
                    f"{basis_text} içinde {protein_item.value:g} g protein "
                    f"(enerjinin %{protein_share:.1f}'i)."
                )

            contribution = round(sub_score * weight, 2)
            weighted_sum += contribution
            total_weight_available += weight
            breakdown.append(
                ScoreCriterionBreakdown(
                    criterion=criterion,
                    label_tr=_CRITERION_LABELS_TR[criterion],
                    measured_value=protein_item.value,
                    unit="g",
                    sub_score=sub_score,
                    weight=weight,
                    weighted_contribution=contribution,
                    status=status,
                    explanation_tr=explanation,
                    source_ids=src_ids,
                )
            )
            continue

        nutrient_item = getattr(facts, criterion, None)
        if nutrient_item is None or nutrient_item.value is None:
            missing_fields.append(criterion)
            continue

        val = nutrient_item.value
        scale = scales[criterion]
        src_ids = list(scale.get("source_ids", []))
        used_sources.update(src_ids)

        if criterion == "fiber_g":
            sub_score, status = _score_positive_nutrient(val, scale)
            if status == "positive":
                explanation = f"{basis_text} içinde {val:g} g lif içeriği olumlu katkı sağlıyor."
                positives.append(explanation)
            else:
                explanation = f"{basis_text} içinde {val:g} g lif bulunuyor."
        else:
            sub_score, status = _score_limit_nutrient(val, scale)
            unit_label = "kcal" if criterion == "energy_kcal" else "g"
            label_tr = _CRITERION_LABELS_TR[criterion]
            if status == "positive":
                explanation = f"{basis_text} içinde {val:g} {unit_label} {label_tr.lower()} düşük düzeyde."
                positives.append(explanation)
            elif status == "caution":
                explanation = f"{basis_text} içinde {val:g} {unit_label} {label_tr.lower()} yüksek düzeyde."
                cautions.append(explanation)
            else:
                explanation = f"{basis_text} içinde {val:g} {unit_label} {label_tr.lower()} orta düzeyde."

        contribution = round(sub_score * weight, 2)
        weighted_sum += contribution
        total_weight_available += weight
        breakdown.append(
            ScoreCriterionBreakdown(
                criterion=criterion,
                label_tr=_CRITERION_LABELS_TR[criterion],
                measured_value=val,
                unit="kcal" if criterion == "energy_kcal" else "g",
                sub_score=sub_score,
                weight=weight,
                weighted_contribution=contribution,
                status=status,
                explanation_tr=explanation,
                source_ids=src_ids,
            )
        )

    missing_core_count = sum(1 for field in _CORE_SCORING_FIELDS if field in missing_fields)
    if total_weight_available < 0.65 or missing_core_count > 2:
        return ScoringOutcome(
            score_status="insufficient_data",
            overall_score=None,
            breakdown=breakdown,
            missing_fields=missing_fields,
            positives=positives,
            cautions=cautions,
            source_ids=used_sources,
        )

    raw_score = weighted_sum / total_weight_available
    if has_non_nutritive_sweetener and sweetener_penalty > 0:
        raw_score = max(0.0, raw_score - sweetener_penalty)
        cautions.append(
            "İçecek kategorisinde yapay/kalorisiz tatlandırıcı bulunduğu için "
            f"Nutri-Score 2024 yaklaşımı doğrultusunda -{sweetener_penalty:g} puan düşüldü."
        )
        used_sources.add("nutri_score_2023_2024")

    overall_score = int(round(max(0.0, min(100.0, raw_score))))
    return ScoringOutcome(
        score_status="scored",
        overall_score=overall_score,
        breakdown=breakdown,
        missing_fields=missing_fields,
        positives=positives,
        cautions=cautions,
        source_ids=used_sources,
    )


def compute_partial_ingredients_score(
    *,
    ingredients: list[str],
    additives: list[AdditiveAnalysis],
    watch_items: list[IngredientWatchItem],
    base_outcome: ScoringOutcome,
    has_non_nutritive_sweetener: bool,
    sweetener_penalty: float,
) -> ScoringOutcome:
    """Besin tablosu eksik/yokken eldeki içindekiler ve kısmi besin verisiyle ön puan hesaplar.

    Hem içindekiler hem kısmi besin verisi boşsa puan üretmez (insufficient_data korur).
    """
    if not ingredients and not base_outcome.breakdown:
        return base_outcome

    ingredient_criteria: list[ScoreCriterionBreakdown] = []
    positives = list(base_outcome.positives)
    cautions = list(base_outcome.cautions)
    used_sources = set(base_outcome.source_ids)

    if ingredients:
        count = len(ingredients)
        if count <= 4:
            simp_score, simp_status = 95.0, "positive"
            simp_note = f"{count} bileşenden oluşan sade bir içerik listesine sahip."
            positives.append(simp_note)
        elif count <= 8:
            simp_score, simp_status = 78.0, "positive"
            simp_note = f"{count} bileşen içeriyor; orta düzeyde sade bir formülasyon."
        elif count <= 14:
            simp_score, simp_status = 58.0, "neutral"
            simp_note = f"{count} bileşen içeriyor; işlenmişlik düzeyi orta-yüksek."
        else:
            simp_score, simp_status = 40.0, "caution"
            simp_note = f"{count} bileşen içeren uzun bir içerik listesi (yüksek işlenmişlik göstergesi)."
            cautions.append(simp_note)

        # Katkı maddesi profili (E-kodu / bilinen katkı adı)
        add_score = 100.0
        for add in additives:
            if add.caution_level == "low":
                add_score -= 6.0
            elif add.caution_level in ("moderate", "context_dependent"):
                add_score -= 18.0
            else:
                add_score -= 10.0
        add_score = round(max(10.0, min(100.0, add_score)), 1)
        if not additives:
            add_status: CriterionStatus = "positive"
            add_note = "İçindekiler listesinde tanımlı katkı maddesi tespit edilmedi."
        elif add_score >= 75.0:
            add_status = "neutral"
            add_note = f"{len(additives)} adet düşük dikkat düzeyinde katkı maddesi içeriyor."
        else:
            add_status = "caution"
            add_note = f"{len(additives)} adet katkı maddesi içeriyor; detayları aşağıda inceleyebilirsiniz."

        # Dikkat çeken bileşenler (şeker/şurup, palm/hidrojenize yağ, tatlandırıcı vb.)
        caution_watch = [w for w in watch_items if w.level == "caution"]
        info_watch = [w for w in watch_items if w.level != "caution"]
        qual_score = 95.0 - len(caution_watch) * 18.0 - len(info_watch) * 6.0
        first_ing_folded = fold_turkish(ingredients[0])
        if any(tok in first_ing_folded for tok in ("seker", "glikoz", "fruktoz", "surub")):
            qual_score -= 10.0
        qual_score = round(max(10.0, min(100.0, qual_score)), 1)
        if not caution_watch:
            qual_status: CriterionStatus = "positive"
            qual_note = "İlave şurup, hidrojenize yağ veya yüksek dikkat gerektiren özel bileşen öne çıkmadı."
            positives.append(qual_note)
        elif len(caution_watch) == 1:
            qual_status = "neutral"
            qual_note = f"İçindekilerde 1 dikkat çeken bileşen tespit edildi ({caution_watch[0].title_tr})."
        else:
            qual_status = "caution"
            qual_note = f"İçindekilerde {len(caution_watch)} dikkat çeken bileşen bulunuyor."

        raw_ing_items = [
            ("ingredient_simplicity", "İçerik Sadeliği", float(count), "bileşen", simp_score, 0.30, simp_status, simp_note),
            ("additive_profile", "Katkı Maddesi Profili", float(len(additives)), "katkı", add_score, 0.30, add_status, add_note),
            ("ingredient_quality", "İçerik Bileşimi", float(len(caution_watch)), "uyarı", qual_score, 0.40, qual_status, qual_note),
        ]
        for crit, label, measured, unit, s_score, w, st, note in raw_ing_items:
            ingredient_criteria.append(
                ScoreCriterionBreakdown(
                    criterion=crit,
                    label_tr=label,
                    measured_value=measured,
                    unit=unit,
                    sub_score=s_score,
                    weight=w,
                    weighted_contribution=round(s_score * w, 2),
                    status=st,
                    explanation_tr=note,
                    source_ids=[],
                )
            )

    # Kısmi besin kriterleri varsa %40 ağırlıkla içerik kriterleriyle harmanla
    combined_breakdown: list[ScoreCriterionBreakdown] = []
    if base_outcome.breakdown and ingredient_criteria:
        nut_weight_sum = sum(c.weight for c in base_outcome.breakdown) or 1.0
        for c in base_outcome.breakdown:
            norm_w = round((c.weight / nut_weight_sum) * 0.40, 3)
            combined_breakdown.append(
                c.model_copy(
                    update={
                        "weight": norm_w,
                        "weighted_contribution": round(c.sub_score * norm_w, 2),
                    }
                )
            )
        for c in ingredient_criteria:
            norm_w = round(c.weight * 0.60, 3)
            combined_breakdown.append(
                c.model_copy(
                    update={
                        "weight": norm_w,
                        "weighted_contribution": round(c.sub_score * norm_w, 2),
                    }
                )
            )
    elif ingredient_criteria:
        combined_breakdown = ingredient_criteria
    else:
        nut_weight_sum = sum(c.weight for c in base_outcome.breakdown) or 1.0
        for c in base_outcome.breakdown:
            norm_w = round(c.weight / nut_weight_sum, 3)
            combined_breakdown.append(
                c.model_copy(
                    update={
                        "weight": norm_w,
                        "weighted_contribution": round(c.sub_score * norm_w, 2),
                    }
                )
            )

    total_w = sum(c.weight for c in combined_breakdown) or 1.0
    raw_score = sum(c.sub_score * c.weight for c in combined_breakdown) / total_w

    if has_non_nutritive_sweetener and sweetener_penalty > 0:
        raw_score = max(0.0, raw_score - sweetener_penalty)
        cautions.append(
            "Yapay/kalorisiz tatlandırıcı bulunduğu için "
            f"Nutri-Score 2024 yaklaşımı doğrultusunda -{sweetener_penalty:g} puan düşüldü."
        )
        used_sources.add("nutri_score_2023_2024")

    overall_score = int(round(max(0.0, min(100.0, raw_score))))
    return ScoringOutcome(
        score_status="partial",
        overall_score=overall_score,
        breakdown=combined_breakdown,
        missing_fields=list(base_outcome.missing_fields),
        positives=positives,
        cautions=cautions,
        source_ids=used_sources,
    )
