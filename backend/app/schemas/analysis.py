"""Analiz motoru sonuçları ve katkı maddesi bilgi sistemi için Pydantic şemaları."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.label import ReferenceBasis

ScoreStatus = Literal["scored", "partial", "insufficient_data"]
CategoryStatus = Literal["selected", "inferred", "needs_selection"]
CriterionStatus = Literal["positive", "neutral", "caution"]
CautionLevel = Literal["low", "moderate", "context_dependent", "unknown"]

HealthCondition = Literal["celiac", "diabetes", "hypertension", "heart_cholesterol"]
NutritionGoal = Literal["balanced", "lose_weight", "gain_weight", "build_muscle"]
NutritionPreference = Literal[
    "high_protein", "low_sugar", "low_salt", "low_fat", "high_fiber"
]
AllergyIntolerance = Literal[
    "gluten", "lactose", "milk_protein", "peanut", "tree_nuts"
]
PersonalVerdict = Literal["suitable", "caution", "not_suitable", "insufficient_data"]
PersonalFindingSeverity = Literal["danger", "warning", "positive", "info"]
PersonalFindingCategory = Literal["allergy", "health", "goal", "preference"]


class UserProfileInput(BaseModel):
    """Kullanıcının sağlık durumu, beslenme hedefi, tercih ve alerji profili."""

    name: str = Field(..., min_length=1, max_length=60)
    age: int | None = Field(default=None, ge=1, le=120)
    health_conditions: list[HealthCondition] = Field(default_factory=list)
    goal: NutritionGoal = "balanced"
    preferences: list[NutritionPreference] = Field(default_factory=list)
    allergies: list[AllergyIntolerance] = Field(default_factory=list)


class PersonalFinding(BaseModel):
    """Kullanıcı profiline göre üretilmiş tek bir kişiselleştirilmiş bulgu."""

    severity: PersonalFindingSeverity
    category: PersonalFindingCategory
    title_tr: str
    detail_tr: str


class PersonalEvaluationResult(BaseModel):
    """Kullanıcı profili için ürün uygunluk özeti ve madde madde gerekçeler."""

    profile_name: str
    overall_verdict: PersonalVerdict
    headline_tr: str
    findings: list[PersonalFinding] = Field(default_factory=list)
    disclaimer_tr: str = (
        "Kişisel değerlendirme okunan etiket verisine dayalı bilgilendirme amaçlıdır; "
        "tıbbi tanı veya diyetisyen tavsiyesi yerine geçmez. Çölyak veya alerji durumunda "
        "ambalajın tamamını fiziksel olarak mutlaka kontrol edin."
    )


class SourceReference(BaseModel):
    """Analiz kuralının dayandığı bilimsel veya mevzuat kaynağı."""

    id: str
    title: str
    organization: str
    scope: str
    note: str | None = None


class CategoryInfo(BaseModel):
    """Desteklenen ürün kategorisi özeti."""

    id: str
    name_tr: str
    description_tr: str
    default_matrix: str


class NutritionClaimEvaluation(BaseModel):
    """Türk Gıda Kodeksi Beslenme Beyanları Yönetmeliği sınır kontrolü."""

    claim_id: str
    label_tr: str
    meets_criteria: bool
    basis_note: str
    source_id: str = "tgk_nutrition_claims"


class AdditiveAnalysis(BaseModel):
    """Etikette tespit edilen bir katkı maddesinin detaylı açıklaması."""

    code: str | None = None
    name_tr: str
    matched_by: Literal["e_code", "ingredient_name"]
    raw_text: str
    category: str
    purpose_tr: str
    function_tr: str
    typical_products: list[str] = Field(default_factory=list)
    caution_level: CautionLevel = "unknown"
    safety_note_tr: str
    source_ids: list[str] = Field(default_factory=list)


class ScoreCriterionBreakdown(BaseModel):
    """Genel puanı oluşturan tek bir kriterin şeffaf açıklaması."""

    criterion: str
    label_tr: str
    measured_value: float
    unit: str
    sub_score: float = Field(..., ge=0.0, le=100.0)
    weight: float = Field(..., ge=0.0, le=1.0)
    weighted_contribution: float
    status: CriterionStatus
    explanation_tr: str
    source_ids: list[str] = Field(default_factory=list)


class IngredientWatchItem(BaseModel):
    """İçindekiler listesinde dikkat çekilen özel bileşen (ör. ilave şeker, palm yağı, tatlandırıcı)."""

    keyword: str
    title_tr: str
    explanation_tr: str
    level: Literal["info", "caution"] = "caution"


class ProductAnalysisResult(BaseModel):
    """Kullanıcıya sunulacak tam açıklanabilir ürün analiz raporu."""

    category_id: str | None = None
    category_name_tr: str | None = None
    category_status: CategoryStatus
    evaluation_matrix: Literal["solid", "beverage"]
    reference_basis_used: ReferenceBasis

    score_status: ScoreStatus
    overall_score: int | None = Field(default=None, ge=0, le=100)
    summary_comment_tr: str

    score_breakdown: list[ScoreCriterionBreakdown] = Field(default_factory=list)
    positives: list[str] = Field(default_factory=list)
    cautions: list[str] = Field(default_factory=list)

    additives: list[AdditiveAnalysis] = Field(default_factory=list)
    ingredient_watch_items: list[IngredientWatchItem] = Field(default_factory=list)
    nutrition_claims: list[NutritionClaimEvaluation] = Field(default_factory=list)

    missing_data_for_scoring: list[str] = Field(default_factory=list)
    context_notes_tr: list[str] = Field(default_factory=list)
    sources_used: list[SourceReference] = Field(default_factory=list)
    personal_evaluation: PersonalEvaluationResult | None = None
    disclaimer_tr: str = (
        "Bu değerlendirme etiket üzerindeki beyanlara ve genel beslenme mevzuatına/rehberlerine dayanır; "
        "tıbbi tanı veya kişiye özel sağlık hükmü niteliği taşımaz."
    )
