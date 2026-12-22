"""Ayrıştırılmış gıda etiketi verileri için Pydantic şemaları.

Bu modeller OCR çıktısından elde edilen verilerin doğrulanabilir ve gerektiğinde
kullanıcı tarafından düzenlenebilir yapıda taşınmasını sağlar.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field

ReferenceBasis = Literal["per_100g", "per_100ml", "per_portion", "unknown"]


class NutritionValue(BaseModel):
    """Tek bir besin öğesi ölçümü ve kaynağı."""

    value: float | None = Field(default=None, ge=0.0)
    unit: str | None = Field(default=None, description="Ölçülen birim (kcal, kJ, g, mg)")
    raw_text: str | None = Field(default=None, description="OCR metninden yakalanan ham ifade")
    is_less_than: bool = Field(
        default=False,
        description="Etikette '<0.5 g' veya 'eser miktarda' gibi üst sınır ifadesi varsa True",
    )
    is_derived: bool = Field(
        default=False,
        description="Doğrudan okunmayıp kontrollü dönüşümle (ör. porsiyondan 100g'a) üretildiyse True",
    )


class NutritionFacts(BaseModel):
    """Standartlaştırılmış besin değerleri tablosu."""

    reference_basis: ReferenceBasis = "unknown"
    reference_label: str | None = Field(
        default=None,
        description="Etikette geçen referans başlığı (ör. '100 g', '100 ml', '1 porsiyon (30 g)')",
    )
    portion_size_value: float | None = Field(default=None, gt=0.0)
    portion_size_unit: Literal["g", "ml"] | None = None

    energy_kcal: NutritionValue | None = None
    energy_kj: NutritionValue | None = None
    fat_g: NutritionValue | None = None
    saturated_fat_g: NutritionValue | None = None
    carbohydrate_g: NutritionValue | None = None
    sugar_g: NutritionValue | None = None
    fiber_g: NutritionValue | None = None
    protein_g: NutritionValue | None = None
    salt_g: NutritionValue | None = None
    sodium_g: NutritionValue | None = None


class AdditiveMention(BaseModel):
    """İçindekiler metninden yakalanan katkı maddesi referansı."""

    code: str = Field(..., description="Normalize edilmiş E-kodu (ör. E322, E150d)")
    raw_text: str = Field(..., description="Metinde geçtiği ham ifade")


class ParsedLabelData(BaseModel):
    """Ayrıştırılmış ve kullanıcı tarafından doğrulanabilir ürün etiketi verisi."""

    raw_text: str
    ingredients_raw: str | None = None
    ingredients: list[str] = Field(default_factory=list)
    allergens: list[str] = Field(default_factory=list)
    additives: list[AdditiveMention] = Field(default_factory=list)

    nutrition: NutritionFacts = Field(default_factory=NutritionFacts)
    normalized_per_100: NutritionFacts | None = Field(
        default=None,
        description="Yalnızca porsiyon ölçüsü net (g/ml) verildiğinde kontrollü üretilen 100g/100ml görünümü",
    )

    missing_fields: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    requires_user_review: bool = False
    cleanup_source: Literal["rule_based", "llm"] = "rule_based"
    uncertain_ingredients: list[str] = Field(
        default_factory=list,
        description="Düşük OCR güveni veya şüpheli LLM düzeltmesi nedeniyle kullanıcı kontrolü önerilen bileşenler",
    )
    llm_audit_notes: list[str] = Field(
        default_factory=list,
        description="Opsiyonel LLM temizleme ve doğrulama aşamasına ait denetim notları",
    )
