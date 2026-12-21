"""Ürün kategorisi çözümleme ve uçtan uca açıklanabilir analiz motoru."""

from __future__ import annotations

import re
from typing import Literal

from app.analyzer.additives import analyze_additives, extract_ingredient_watch_items
from app.analyzer.knowledge_base import KnowledgeBase, get_knowledge_base
from app.analyzer.profile import evaluate_user_profile
from app.analyzer.scoring import (
    compute_category_score,
    compute_partial_ingredients_score,
    evaluate_nutrition_claims,
    select_evaluation_nutrition,
)
from app.parser.normalizer import fold_turkish
from app.schemas.analysis import (
    CategoryInfo,
    CategoryStatus,
    ProductAnalysisResult,
    SourceReference,
    UserProfileInput,
)
from app.schemas.label import ParsedLabelData

_FALLBACK_WEIGHTS: dict[str, float] = {
    "sugar_g": 0.25,
    "saturated_fat_g": 0.25,
    "salt_g": 0.20,
    "energy_kcal": 0.12,
    "fiber_g": 0.09,
    "protein_g": 0.09,
}


def list_categories(kb: KnowledgeBase | None = None) -> list[CategoryInfo]:
    """Desteklenen tüm ürün kategorilerini döndürür."""
    knowledge = kb or get_knowledge_base()
    return [
        CategoryInfo(
            id=cat["id"],
            name_tr=cat["name_tr"],
            description_tr=cat["description_tr"],
            default_matrix=cat["default_matrix"],
        )
        for cat in knowledge.categories_by_id.values()
    ]


def _resolve_category(
    parsed: ParsedLabelData,
    category_id: str | None,
    kb: KnowledgeBase,
) -> tuple[dict[str, object] | None, CategoryStatus]:
    """Açık kategori seçimi varsa onu kullanır, yoksa güçlü metin ipucu arar."""
    if category_id:
        cat = kb.categories_by_id.get(category_id)
        if cat is None:
            raise ValueError(f"Bilinmeyen ürün kategorisi: {category_id}")
        return cat, "selected"

    folded_corpus = fold_turkish(
        " ".join(
            part
            for part in (
                parsed.raw_text,
                parsed.ingredients_raw or "",
                " ".join(parsed.ingredients),
            )
            if part
        )
    )
    if not folded_corpus:
        return None, "needs_selection"

    best_cat: dict[str, object] | None = None
    best_hits = 0
    tie = False

    for cat in kb.categories_by_id.values():
        hits = sum(
            1
            for kw in cat.get("keywords", [])
            if re.search(rf"(?<!\w){re.escape(fold_turkish(kw))}(?!\w)", folded_corpus)
        )
        if hits > best_hits:
            best_hits = hits
            best_cat = cat
            tie = False
        elif hits == best_hits and hits > 0:
            tie = True

    # Yalnızca en az 2 belirgin ipucu varsa ve eşitlik yoksa çıkarım yap
    if best_cat is not None and best_hits >= 2 and not tie:
        return best_cat, "inferred"

    return None, "needs_selection"


def infer_category(
    parsed: ParsedLabelData,
    kb: KnowledgeBase | None = None,
) -> tuple[str | None, str | None]:
    """İçerik ve metin ipuçlarından en olası ürün kategorisini (id, ad) tahmin eder."""
    knowledge = kb or get_knowledge_base()
    cat, status = _resolve_category(parsed, None, knowledge)
    if cat is None or status != "inferred":
        return None, None
    return str(cat["id"]), str(cat["name_tr"])


def _resolve_matrix(
    category: dict[str, object] | None,
    parsed: ParsedLabelData,
) -> Literal["solid", "beverage"]:
    """Referans birimine ve kategori türüne göre katı/içecek ölçeğini belirler."""
    if parsed.nutrition.reference_basis == "per_100ml":
        return "beverage"
    if (
        parsed.normalized_per_100 is not None
        and parsed.normalized_per_100.reference_basis == "per_100ml"
    ):
        return "beverage"
    if category and category.get("default_matrix") == "beverage":
        return "beverage"
    return "solid"


def _build_summary_comment(
    score_status: str,
    overall_score: int | None,
    category_name: str | None,
    category_status: CategoryStatus,
    positives: list[str],
    cautions: list[str],
) -> str:
    """Puan ve bulgulara göre dengeli, tıbbi hüküm içermeyen özet yorum üretir."""
    if score_status == "insufficient_data" or overall_score is None:
        base = (
            "Hem besin değerleri hem de içindekiler listesi yetersiz olduğundan "
            "puan hesaplanamadı; lütfen daha net bir fotoğrafla tekrar deneyin."
        )
        if category_status == "needs_selection":
            return base + " Daha isabetli değerlendirme için ürün kategorisi seçilebilir."
        return base

    if score_status == "partial":
        cat_prefix = f"{category_name} kategorisinde " if category_name else ""
        if overall_score >= 75:
            tone = f"{cat_prefix}eldeki içindekiler verilerine göre sade ve olumlu bir ön profil sergiliyor"
        elif overall_score >= 50:
            tone = f"{cat_prefix}eldeki içindekiler verilerine göre orta düzeyde bir ön profile sahip"
        else:
            tone = f"{cat_prefix}eldeki içindekiler verilerine göre yüksek işlenmişlik veya dikkat noktaları öne çıkıyor"
        return (
            f"{tone}. Besin değerleri tablosu eksik olduğundan bu skor ön değerlendirme "
            "niteliğindedir; besin tablosu eklendiğinde tam puan hesaplanır."
        )

    cat_prefix = f"{category_name} kategorisinde " if category_name else "Genel besin profili açısından "
    if overall_score >= 75:
        tone = f"{cat_prefix}dengeli bir besin profili sergiliyor"
    elif overall_score >= 50:
        tone = f"{cat_prefix}orta düzeyde bir besin profiline sahip; bazı bileşenlerde ölçümlü tüketim önerilir"
    else:
        tone = f"{cat_prefix}yüksek dikkat gerektiren besin değerleri içeriyor; sık ve yüksek miktarda tüketimden kaçınılması önerilir"

    detail_parts: list[str] = []
    if positives:
        detail_parts.append(f"{len(positives)} olumlu özellik")
    if cautions:
        detail_parts.append(f"{len(cautions)} dikkat noktası")

    suffix = f" ({', '.join(detail_parts)} belirlendi)." if detail_parts else "."
    if category_status == "needs_selection":
        suffix += " Ürün kategorisi seçilirse kategoriye özel ağırlıklarla daha hassas değerlendirme yapılabilir."
    return tone + suffix


def analyze_label(
    parsed: ParsedLabelData,
    category_id: str | None = None,
    kb: KnowledgeBase | None = None,
    user_profile: UserProfileInput | None = None,
) -> ProductAnalysisResult:
    """Ayrıştırılmış etiket verisini kategori kuralları ve bilgi sistemiyle değerlendirir."""
    knowledge = kb or get_knowledge_base()
    category, category_status = _resolve_category(parsed, category_id, knowledge)

    eval_facts, basis_warning = select_evaluation_nutrition(parsed)
    matrix = _resolve_matrix(category, parsed)

    additives, additive_sources, has_sweetener = analyze_additives(parsed, knowledge)
    watch_items = extract_ingredient_watch_items(parsed)
    claims = evaluate_nutrition_claims(eval_facts, matrix, knowledge)

    weights = (
        dict(category["weights"])  # type: ignore[arg-type]
        if category is not None
        else _FALLBACK_WEIGHTS
    )
    sweetener_penalty = (
        float(category.get("sweetener_penalty", 0.0))  # type: ignore[arg-type]
        if category is not None
        else (10.0 if matrix == "beverage" else 0.0)
    )

    scoring = compute_category_score(
        facts=eval_facts,
        matrix=matrix,
        weights=weights,
        sweetener_penalty=sweetener_penalty,
        has_non_nutritive_sweetener=has_sweetener,
        kb=knowledge,
    )
    if scoring.score_status == "insufficient_data" and (
        parsed.ingredients or scoring.breakdown
    ):
        scoring = compute_partial_ingredients_score(
            ingredients=parsed.ingredients,
            additives=additives,
            watch_items=watch_items,
            base_outcome=scoring,
            has_non_nutritive_sweetener=has_sweetener,
            sweetener_penalty=sweetener_penalty,
        )

    positives = list(scoring.positives)
    cautions = list(scoring.cautions)

    for claim in claims:
        if claim.meets_criteria and claim.claim_id in (
            "source_of_fiber",
            "high_fiber",
            "source_of_protein",
            "high_protein",
            "low_sugar",
            "low_salt",
        ):
            positives.append(
                f"TGK Beslenme Beyanları sınırına göre '{claim.label_tr}' ölçütünü karşılıyor ({claim.basis_note})."
            )

    for item in watch_items:
        if item.level == "caution":
            cautions.append(f"{item.title_tr}: {item.explanation_tr}")

    moderate_additives = [
        a for a in additives if a.caution_level in ("moderate", "context_dependent")
    ]
    if moderate_additives:
        codes = ", ".join(a.code or a.name_tr for a in moderate_additives)
        cautions.append(
            f"Bağlama bağlı veya ölçülü tüketim notu bulunan katkı maddeleri içerir ({codes}); ayrıntılar katkı bölümünde açıklanmıştır."
        )

    if not additives and parsed.ingredients:
        positives.append("İçindekiler listesinde tanımlı bir E-kodu katkı maddesi tespit edilmedi.")

    context_notes: list[str] = []
    if basis_warning:
        context_notes.append(basis_warning)
    if category is not None:
        context_notes.extend(category.get("context_notes_tr", []))  # type: ignore[arg-type]
    else:
        context_notes.append(
            "Ürün kategorisi otomatik olarak kesinleştirilemedi; genel referans ağırlıkları kullanıldı. Doğru kategori seçildiğinde değerlendirme hassaslaşır."
        )

    all_source_ids = set(scoring.source_ids) | additive_sources
    if claims:
        all_source_ids.add("tgk_nutrition_claims")
    if category is not None:
        all_source_ids.update(category.get("source_ids", []))  # type: ignore[arg-type]

    sources_used: list[SourceReference] = [
        knowledge.sources_by_id[src_id]
        for src_id in sorted(all_source_ids)
        if src_id in knowledge.sources_by_id
    ]

    category_name = str(category["name_tr"]) if category is not None else None
    resolved_cat_id = str(category["id"]) if category is not None else None

    summary_comment = _build_summary_comment(
        score_status=scoring.score_status,
        overall_score=scoring.overall_score,
        category_name=category_name,
        category_status=category_status,
        positives=list(dict.fromkeys(positives)),
        cautions=list(dict.fromkeys(cautions)),
    )

    personal_evaluation = (
        evaluate_user_profile(
            profile=user_profile,
            parsed=parsed,
            eval_facts=eval_facts,
            matrix=matrix,
            overall_score=scoring.overall_score,
        )
        if user_profile is not None
        else None
    )

    return ProductAnalysisResult(
        category_id=resolved_cat_id,
        category_name_tr=category_name,
        category_status=category_status,
        evaluation_matrix=matrix,
        reference_basis_used=parsed.nutrition.reference_basis,
        score_status=scoring.score_status,
        overall_score=scoring.overall_score,
        summary_comment_tr=summary_comment,
        score_breakdown=scoring.breakdown,
        positives=list(dict.fromkeys(positives)),
        cautions=list(dict.fromkeys(cautions)),
        additives=additives,
        ingredient_watch_items=watch_items,
        nutrition_claims=claims,
        missing_data_for_scoring=scoring.missing_fields,
        context_notes_tr=list(dict.fromkeys(context_notes)),
        sources_used=sources_used,
        personal_evaluation=personal_evaluation,
    )
