package com.foodlabelanalyzer.app.data.model

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable

// ---------------------------------------------------------------------------
// Etiket ayrıştırma veri modelleri (backend/app/schemas/label.py karşılığı)
// ---------------------------------------------------------------------------

@Serializable
data class NutritionValue(
    val value: Double? = null,
    val unit: String? = null,
    @SerialName("raw_text") val rawText: String? = null,
    @SerialName("is_less_than") val isLessThan: Boolean = false,
    @SerialName("is_derived") val isDerived: Boolean = false
)

@Serializable
data class NutritionFacts(
    @SerialName("reference_basis") val referenceBasis: String = "unknown",
    @SerialName("reference_label") val referenceLabel: String? = null,
    @SerialName("portion_size_value") val portionSizeValue: Double? = null,
    @SerialName("portion_size_unit") val portionSizeUnit: String? = null,
    @SerialName("energy_kcal") val energyKcal: NutritionValue? = null,
    @SerialName("energy_kj") val energyKj: NutritionValue? = null,
    @SerialName("fat_g") val fatG: NutritionValue? = null,
    @SerialName("saturated_fat_g") val saturatedFatG: NutritionValue? = null,
    @SerialName("carbohydrate_g") val carbohydrateG: NutritionValue? = null,
    @SerialName("sugar_g") val sugarG: NutritionValue? = null,
    @SerialName("fiber_g") val fiberG: NutritionValue? = null,
    @SerialName("protein_g") val proteinG: NutritionValue? = null,
    @SerialName("salt_g") val saltG: NutritionValue? = null,
    @SerialName("sodium_g") val sodiumG: NutritionValue? = null
)

@Serializable
data class AdditiveMention(
    val code: String,
    @SerialName("raw_text") val rawText: String
)

@Serializable
data class ParsedLabelData(
    @SerialName("raw_text") val rawText: String = "",
    @SerialName("ingredients_raw") val ingredientsRaw: String? = null,
    val ingredients: List<String> = emptyList(),
    val allergens: List<String> = emptyList(),
    val additives: List<AdditiveMention> = emptyList(),
    val nutrition: NutritionFacts = NutritionFacts(),
    @SerialName("normalized_per_100") val normalizedPer100: NutritionFacts? = null,
    @SerialName("missing_fields") val missingFields: List<String> = emptyList(),
    val warnings: List<String> = emptyList(),
    @SerialName("requires_user_review") val requiresUserReview: Boolean = false,
    @SerialName("cleanup_source") val cleanupSource: String = "rule_based",
    @SerialName("uncertain_ingredients") val uncertainIngredients: List<String> = emptyList(),
    @SerialName("llm_audit_notes") val llmAuditNotes: List<String> = emptyList()
)

// ---------------------------------------------------------------------------
// OCR yanıt modelleri (backend/app/schemas/api.py karşılığı)
// ---------------------------------------------------------------------------

@Serializable
data class OcrLineSchema(
    val text: String,
    val confidence: Double,
    val box: List<Int>? = null,
    @SerialName("is_uncertain") val isUncertain: Boolean = false
)

@Serializable
data class OcrStageReport(
    val status: String,
    @SerialName("raw_text") val rawText: String,
    @SerialName("mean_confidence") val meanConfidence: Double,
    @SerialName("requires_retake") val requiresRetake: Boolean,
    @SerialName("requires_user_review") val requiresUserReview: Boolean,
    @SerialName("selected_variant") val selectedVariant: String,
    @SerialName("applied_preprocessing_steps") val appliedPreprocessingSteps: List<String> = emptyList(),
    @SerialName("quality_warnings") val qualityWarnings: List<String> = emptyList(),
    @SerialName("ocr_warnings") val ocrWarnings: List<String> = emptyList(),
    @SerialName("uncertain_lines") val uncertainLines: List<OcrLineSchema> = emptyList(),
    val lines: List<OcrLineSchema> = emptyList(),
    @SerialName("discarded_low_confidence_count") val discardedLowConfidenceCount: Int = 0,
    @SerialName("annotated_image_base64") val annotatedImageBase64: String? = null
)

@Serializable
data class OcrExtractResponse(
    @SerialName("ingredients_ocr") val ingredientsOcr: OcrStageReport? = null,
    @SerialName("nutrition_ocr") val nutritionOcr: OcrStageReport? = null,
    @SerialName("combined_ocr") val combinedOcr: OcrStageReport? = null,
    val parsed: ParsedLabelData,
    @SerialName("suggested_category_id") val suggestedCategoryId: String? = null,
    @SerialName("suggested_category_name_tr") val suggestedCategoryNameTr: String? = null,
    @SerialName("requires_retake") val requiresRetake: Boolean = false,
    @SerialName("requires_user_review") val requiresUserReview: Boolean = false,
    val warnings: List<String> = emptyList()
)

// ---------------------------------------------------------------------------
// Analiz ve kategori modelleri (backend/app/schemas/analysis.py karşılığı)
// ---------------------------------------------------------------------------

@Serializable
data class SourceReference(
    val id: String,
    val title: String,
    val organization: String,
    val scope: String,
    val note: String? = null
)

@Serializable
data class CategoryInfo(
    val id: String,
    @SerialName("name_tr") val nameTr: String,
    @SerialName("description_tr") val descriptionTr: String,
    @SerialName("default_matrix") val defaultMatrix: String
)

@Serializable
data class NutritionClaimEvaluation(
    @SerialName("claim_id") val claimId: String,
    @SerialName("label_tr") val labelTr: String,
    @SerialName("meets_criteria") val meetsCriteria: Boolean,
    @SerialName("basis_note") val basisNote: String,
    @SerialName("source_id") val sourceId: String = "tgk_nutrition_claims"
)

@Serializable
data class AdditiveAnalysis(
    val code: String? = null,
    @SerialName("name_tr") val nameTr: String,
    @SerialName("matched_by") val matchedBy: String,
    @SerialName("raw_text") val rawText: String,
    val category: String,
    @SerialName("purpose_tr") val purposeTr: String,
    @SerialName("function_tr") val functionTr: String,
    @SerialName("typical_products") val typicalProducts: List<String> = emptyList(),
    @SerialName("caution_level") val cautionLevel: String = "unknown",
    @SerialName("safety_note_tr") val safetyNoteTr: String,
    @SerialName("source_ids") val sourceIds: List<String> = emptyList()
)

@Serializable
data class ScoreCriterionBreakdown(
    val criterion: String,
    @SerialName("label_tr") val labelTr: String,
    @SerialName("measured_value") val measuredValue: Double,
    val unit: String,
    @SerialName("sub_score") val subScore: Double,
    val weight: Double,
    @SerialName("weighted_contribution") val weightedContribution: Double,
    val status: String,
    @SerialName("explanation_tr") val explanationTr: String,
    @SerialName("source_ids") val sourceIds: List<String> = emptyList()
)

@Serializable
data class IngredientWatchItem(
    val keyword: String,
    @SerialName("title_tr") val titleTr: String,
    @SerialName("explanation_tr") val explanationTr: String,
    val level: String = "caution"
)

@Serializable
data class UserProfileRequest(
    val name: String,
    val age: Int? = null,
    @SerialName("health_conditions") val healthConditions: List<String> = emptyList(),
    val goal: String = "balanced",
    val preferences: List<String> = emptyList(),
    val allergies: List<String> = emptyList()
)

@Serializable
data class PersonalFinding(
    val severity: String,
    val category: String,
    @SerialName("title_tr") val titleTr: String,
    @SerialName("detail_tr") val detailTr: String
)

@Serializable
data class PersonalEvaluationResult(
    @SerialName("profile_name") val profileName: String,
    @SerialName("overall_verdict") val overallVerdict: String,
    @SerialName("headline_tr") val headlineTr: String,
    val findings: List<PersonalFinding> = emptyList(),
    @SerialName("disclaimer_tr") val disclaimerTr: String = ""
)

@Serializable
data class ProductAnalysisResult(
    @SerialName("category_id") val categoryId: String? = null,
    @SerialName("category_name_tr") val categoryNameTr: String? = null,
    @SerialName("category_status") val categoryStatus: String,
    @SerialName("evaluation_matrix") val evaluationMatrix: String,
    @SerialName("reference_basis_used") val referenceBasisUsed: String,
    @SerialName("score_status") val scoreStatus: String,
    @SerialName("overall_score") val overallScore: Int? = null,
    @SerialName("summary_comment_tr") val summaryCommentTr: String,
    @SerialName("score_breakdown") val scoreBreakdown: List<ScoreCriterionBreakdown> = emptyList(),
    val positives: List<String> = emptyList(),
    val cautions: List<String> = emptyList(),
    val additives: List<AdditiveAnalysis> = emptyList(),
    @SerialName("ingredient_watch_items") val ingredientWatchItems: List<IngredientWatchItem> = emptyList(),
    @SerialName("nutrition_claims") val nutritionClaims: List<NutritionClaimEvaluation> = emptyList(),
    @SerialName("missing_data_for_scoring") val missingDataForScoring: List<String> = emptyList(),
    @SerialName("context_notes_tr") val contextNotesTr: List<String> = emptyList(),
    @SerialName("sources_used") val sourcesUsed: List<SourceReference> = emptyList(),
    @SerialName("personal_evaluation") val personalEvaluation: PersonalEvaluationResult? = null,
    @SerialName("disclaimer_tr") val disclaimerTr: String = ""
)

// ---------------------------------------------------------------------------
// API istek / yanıt zarfları
// ---------------------------------------------------------------------------

@Serializable
data class AnalyzeRequest(
    @SerialName("parsed_label") val parsedLabel: ParsedLabelData,
    @SerialName("category_id") val categoryId: String? = null,
    @SerialName("user_profile") val userProfile: UserProfileRequest? = null
)

@Serializable
data class AnalyzeResponse(
    val parsed: ParsedLabelData,
    val analysis: ProductAnalysisResult
)

@Serializable
data class AnalyzeFromImagesResponse(
    @SerialName("ocr_summary") val ocrSummary: OcrExtractResponse,
    val analysis: ProductAnalysisResult? = null
)

@Serializable
data class CategoryListResponse(
    val categories: List<CategoryInfo> = emptyList()
)

@Serializable
data class ApiErrorResponse(
    @SerialName("error_code") val errorCode: String,
    val message: String,
    val detail: String? = null
)
