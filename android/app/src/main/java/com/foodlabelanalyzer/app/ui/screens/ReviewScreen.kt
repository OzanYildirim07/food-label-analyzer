package com.foodlabelanalyzer.app.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Analytics
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.FilterChip
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import com.foodlabelanalyzer.app.data.model.AdditiveMention
import com.foodlabelanalyzer.app.data.model.NutritionFacts
import com.foodlabelanalyzer.app.data.model.NutritionValue
import com.foodlabelanalyzer.app.data.model.ParsedLabelData
import com.foodlabelanalyzer.app.ui.AppViewModel
import com.foodlabelanalyzer.app.ui.components.AppHeader
import com.foodlabelanalyzer.app.ui.components.BulletRow
import com.foodlabelanalyzer.app.ui.components.InfoBanner
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SectionHeading
import com.foodlabelanalyzer.app.ui.theme.OrangeInk
import com.foodlabelanalyzer.app.util.extractAdditiveMentions
import com.foodlabelanalyzer.app.util.formatDecimalInput
import com.foodlabelanalyzer.app.util.formatReadableNumber
import com.foodlabelanalyzer.app.util.normalizePortionTo100
import com.foodlabelanalyzer.app.util.parseDecimalInput
import com.foodlabelanalyzer.app.util.splitIngredientsRespectingParens

private val BASIS_OPTIONS = listOf(
    "per_100g" to "100 g",
    "per_100ml" to "100 ml",
    "per_portion" to "Porsiyon",
    "unknown" to "Belirtilmemiş"
)

/**
 * OCR çıktısını kullanıcıya doğrulatan, düzenlenebilir etiket formu ekranı.
 * Kullanıcı içindekileri, besin değerlerini ve kategoriyi kontrol ettikten sonra analiz isteği gönderilir.
 */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ReviewScreen(
    viewModel: AppViewModel,
    onBack: () -> Unit,
    onAnalyzeRequested: () -> Unit
) {
    val state = viewModel.uiState
    val draft = state.ocrDraft

    BackHandler(onBack = onBack)

    if (draft == null) {
        Scaffold(
            modifier = Modifier.fillMaxSize(),
            containerColor = MaterialTheme.colorScheme.background
        ) { innerPadding ->
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(innerPadding)
            ) {
                AppHeader(title = "Etiketi Kontrol Et", onBack = onBack)
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "OCR sonucu bulunamadı. Lütfen etiket fotoğrafını yeniden yükleyin.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Spacer(modifier = Modifier.height(16.dp))
                    PrimaryActionButton(text = "Geri Dön", onClick = onBack)
                }
            }
        }
        return
    }

    val parsed = draft.parsed

    var ingredientsText by rememberSaveable(draft) {
        mutableStateOf(
            if (parsed.ingredients.isNotEmpty()) {
                parsed.ingredients.joinToString(", ")
            } else {
                parsed.ingredientsRaw.orEmpty()
            }
        )
    }
    var allergensText by rememberSaveable(draft) {
        mutableStateOf(parsed.allergens.joinToString(", "))
    }
    var referenceBasis by rememberSaveable(draft) {
        mutableStateOf(parsed.nutrition.referenceBasis)
    }
    var portionSizeText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.portionSizeValue))
    }
    var portionUnit by rememberSaveable(draft) {
        mutableStateOf(parsed.nutrition.portionSizeUnit ?: "g")
    }
    var energyKcalText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.energyKcal?.value))
    }
    var fatText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.fatG?.value))
    }
    var saturatedFatText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.saturatedFatG?.value))
    }
    var carbohydrateText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.carbohydrateG?.value))
    }
    var sugarText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.sugarG?.value))
    }
    var fiberText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.fiberG?.value))
    }
    var proteinText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.proteinG?.value))
    }
    var saltText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.saltG?.value))
    }
    var sodiumText by rememberSaveable(draft) {
        mutableStateOf(formatDecimalInput(parsed.nutrition.sodiumG?.value))
    }
    var selectedCategoryId by rememberSaveable(draft) { mutableStateOf<String?>(null) }
    var localError by remember { mutableStateOf<String?>(null) }
    var showRawText by rememberSaveable(draft) { mutableStateOf(false) }

    val detectedAdditives = remember(ingredientsText) {
        extractAdditiveMentions(ingredientsText)
    }

    val ocrWarnings = remember(draft) {
        buildList {
            addAll(draft.warnings)
            listOfNotNull(draft.combinedOcr, draft.ingredientsOcr, draft.nutritionOcr).forEach { report ->
                addAll(report.qualityWarnings)
                addAll(report.ocrWarnings)
            }
        }.distinct()
    }

    val analyze: () -> Unit = analyze@{
        val errors = mutableListOf<String>()

        val energy = parseNutritionInput("Enerji", energyKcalText, errors)
        val fat = parseNutritionInput("Yağ", fatText, errors)
        val saturatedFat = parseNutritionInput("Doymuş yağ", saturatedFatText, errors)
        val carbohydrate = parseNutritionInput("Karbonhidrat", carbohydrateText, errors)
        val sugar = parseNutritionInput("Şeker", sugarText, errors)
        val fiber = parseNutritionInput("Lif", fiberText, errors)
        val protein = parseNutritionInput("Protein", proteinText, errors)
        val salt = parseNutritionInput("Tuz", saltText, errors)
        val sodium = parseNutritionInput("Sodyum", sodiumText, errors)

        val portionValue: Double? = if (referenceBasis == "per_portion") {
            if (portionSizeText.isBlank()) {
                errors += "Porsiyon bazlı değerler için porsiyon miktarını girin."
                null
            } else {
                val parsedPortion = parseDecimalInput(portionSizeText)
                if (parsedPortion == null) {
                    errors += "Porsiyon miktarı alanına geçerli bir sayı girin."
                    null
                } else if (parsedPortion <= 0.0) {
                    errors += "Porsiyon miktarı sıfırdan büyük olmalıdır."
                    null
                } else {
                    parsedPortion
                }
            }
        } else {
            null
        }

        val hasAnyNutrition = listOf(
            energy, fat, saturatedFat, carbohydrate, sugar, fiber, protein, salt, sodium
        ).any { it != null }

        if (ingredientsText.isBlank() && !hasAnyNutrition) {
            errors += "Analiz için içindekiler listesini veya en az birkaç besin değerini girin."
        }

        if (errors.isNotEmpty()) {
            localError = errors.first()
            return@analyze
        }
        localError = null

        val originalNutrition = parsed.nutrition
        val preserveOriginal = referenceBasis == originalNutrition.referenceBasis
        val defaultLabel = when (referenceBasis) {
            "per_100g" -> "100 g"
            "per_100ml" -> "100 ml"
            "per_portion" -> portionValue?.let {
                "1 porsiyon (${formatReadableNumber(it)} $portionUnit)"
            }
            else -> null
        }

        val nutrition = NutritionFacts(
            referenceBasis = referenceBasis,
            referenceLabel = if (preserveOriginal) {
                originalNutrition.referenceLabel ?: defaultLabel
            } else {
                defaultLabel
            },
            portionSizeValue = portionValue,
            portionSizeUnit = if (referenceBasis == "per_portion") portionUnit else null,
            energyKcal = buildNutritionValue(originalNutrition.energyKcal, energy, "kcal", preserveOriginal),
            energyKj = if (preserveOriginal) originalNutrition.energyKj else null,
            fatG = buildNutritionValue(originalNutrition.fatG, fat, "g", preserveOriginal),
            saturatedFatG = buildNutritionValue(originalNutrition.saturatedFatG, saturatedFat, "g", preserveOriginal),
            carbohydrateG = buildNutritionValue(originalNutrition.carbohydrateG, carbohydrate, "g", preserveOriginal),
            sugarG = buildNutritionValue(originalNutrition.sugarG, sugar, "g", preserveOriginal),
            fiberG = buildNutritionValue(originalNutrition.fiberG, fiber, "g", preserveOriginal),
            proteinG = buildNutritionValue(originalNutrition.proteinG, protein, "g", preserveOriginal),
            saltG = buildNutritionValue(originalNutrition.saltG, salt, "g", preserveOriginal),
            sodiumG = buildNutritionValue(originalNutrition.sodiumG, sodium, "g", preserveOriginal)
        )
        val normalizedPer100 = if (referenceBasis == "per_portion") {
            normalizePortionTo100(nutrition)
        } else {
            null
        }

        val ingredientItems = splitIngredientsRespectingParens(ingredientsText.trim())
        val allergens = allergensText
            .split(",", ";")
            .map { it.trim() }
            .filter { it.isNotEmpty() }
            .distinct()

        val missingFields = buildList {
            if (ingredientItems.isEmpty()) add("ingredients")
            if (nutrition.energyKcal == null) add("energy_kcal")
            if (nutrition.fatG == null) add("fat_g")
            if (nutrition.carbohydrateG == null) add("carbohydrate_g")
            if (nutrition.sugarG == null) add("sugar_g")
            if (nutrition.proteinG == null) add("protein_g")
            if (nutrition.saltG == null) add("salt_g")
        }

        val updatedParsed = parsed.copy(
            rawText = parsed.rawText.ifBlank { ingredientsText },
            ingredientsRaw = ingredientsText.trim().ifBlank { null },
            ingredients = ingredientItems,
            allergens = allergens,
            additives = detectedAdditives,
            nutrition = nutrition,
            normalizedPer100 = normalizedPer100,
            missingFields = missingFields,
            requiresUserReview = missingFields.isNotEmpty()
        )

        viewModel.analyze(updatedParsed, selectedCategoryId)
        onAnalyzeRequested()
    }

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            AppHeader(title = "Etiketi Kontrol Et", onBack = onBack)
            Column(
                modifier = Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp)
            ) {
                if (draft.requiresRetake) {
                    InfoBanner(
                        message = "Fotoğraf düşük güvenilirlikte okundu. Daha net bir fotoğrafla yeniden denemeniz önerilir; yine de aşağıdaki bilgileri kontrol edip düzeltebilirsiniz.",
                        icon = Icons.Outlined.WarningAmber,
                        containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                        iconTint = OrangeInk,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                } else if (draft.requiresUserReview) {
                    InfoBanner(
                        message = "OCR sonucu kullanıcı kontrolü gerektiriyor. Lütfen aşağıdaki alanları kontrol edin ve gerekirse düzeltin.",
                        modifier = Modifier.padding(top = 8.dp)
                    )
                }

                if (ocrWarnings.isNotEmpty()) {
                    SectionHeading(text = "OCR Uyarıları", icon = Icons.Outlined.WarningAmber, iconTint = OrangeInk)
                    ocrWarnings.forEach { warning ->
                        BulletRow(
                            text = warning,
                            icon = Icons.Outlined.WarningAmber,
                            iconTint = OrangeInk
                        )
                    }
                }

                SectionHeading(text = "İçindekiler")
                OutlinedTextField(
                    value = ingredientsText,
                    onValueChange = { ingredientsText = it },
                    label = { Text("İçindekiler (virgülle ayırın)") },
                    minLines = 3,
                    modifier = Modifier.fillMaxWidth()
                )
                if (detectedAdditives.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "Algılanan katkı maddeleri: " +
                            detectedAdditives.joinToString(", ") { it.code },
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.primary
                    )
                }
                Spacer(modifier = Modifier.height(10.dp))
                OutlinedTextField(
                    value = allergensText,
                    onValueChange = { allergensText = it },
                    label = { Text("Alerjenler (virgülle ayırın)") },
                    singleLine = true,
                    modifier = Modifier.fillMaxWidth()
                )

                SectionHeading(text = "Besin Değerleri")
                Text(
                    text = "Değerlerin hangi miktara göre verildiğini seçin:",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(6.dp))
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    BASIS_OPTIONS.forEach { (basis, label) ->
                        FilterChip(
                            selected = referenceBasis == basis,
                            onClick = { referenceBasis = basis },
                            label = { Text(label) }
                        )
                    }
                }

                if (referenceBasis == "per_portion") {
                    Spacer(modifier = Modifier.height(8.dp))
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.spacedBy(12.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        OutlinedTextField(
                            value = portionSizeText,
                            onValueChange = { portionSizeText = it },
                            label = { Text("Porsiyon miktarı") },
                            singleLine = true,
                            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
                            modifier = Modifier.weight(1f)
                        )
                        FilterChip(
                            selected = portionUnit == "g",
                            onClick = { portionUnit = "g" },
                            label = { Text("g") }
                        )
                        FilterChip(
                            selected = portionUnit == "ml",
                            onClick = { portionUnit = "ml" },
                            label = { Text("ml") }
                        )
                    }
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Porsiyon değerleri analiz için otomatik olarak 100 g/ml karşılığına dönüştürülür.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }

                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    NutritionInputField(
                        label = "Enerji (kcal)",
                        value = energyKcalText,
                        onValueChange = { energyKcalText = it },
                        modifier = Modifier.weight(1f)
                    )
                    NutritionInputField(
                        label = "Yağ (g)",
                        value = fatText,
                        onValueChange = { fatText = it },
                        modifier = Modifier.weight(1f)
                    )
                }
                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    NutritionInputField(
                        label = "Doymuş yağ (g)",
                        value = saturatedFatText,
                        onValueChange = { saturatedFatText = it },
                        modifier = Modifier.weight(1f)
                    )
                    NutritionInputField(
                        label = "Karbonhidrat (g)",
                        value = carbohydrateText,
                        onValueChange = { carbohydrateText = it },
                        modifier = Modifier.weight(1f)
                    )
                }
                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    NutritionInputField(
                        label = "Şeker (g)",
                        value = sugarText,
                        onValueChange = { sugarText = it },
                        modifier = Modifier.weight(1f)
                    )
                    NutritionInputField(
                        label = "Lif (g)",
                        value = fiberText,
                        onValueChange = { fiberText = it },
                        modifier = Modifier.weight(1f)
                    )
                }
                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(10.dp)
                ) {
                    NutritionInputField(
                        label = "Protein (g)",
                        value = proteinText,
                        onValueChange = { proteinText = it },
                        modifier = Modifier.weight(1f)
                    )
                    NutritionInputField(
                        label = "Tuz (g)",
                        value = saltText,
                        onValueChange = { saltText = it },
                        modifier = Modifier.weight(1f)
                    )
                }
                Spacer(modifier = Modifier.height(8.dp))
                NutritionInputField(
                    label = "Sodyum (g)",
                    value = sodiumText,
                    onValueChange = { sodiumText = it },
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "Etikette olmayan alanları boş bırakabilirsiniz. Ondalık değerler için virgül veya nokta kullanabilirsiniz.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )

                SectionHeading(text = "Ürün Kategorisi (Opsiyonel)")
                Text(
                    text = "Kategori seçmezseniz genel değerlendirme matrisi kullanılır. Daha isabetli puan için ürününüzü en yakın kategoriye atayabilirsiniz.",
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(6.dp))
                when {
                    state.categoriesLoading && state.categories.isEmpty() -> {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(10.dp)
                        ) {
                            CircularProgressIndicator(
                                modifier = Modifier.size(20.dp),
                                strokeWidth = 2.dp,
                                color = MaterialTheme.colorScheme.primary
                            )
                            Text(
                                text = "Kategoriler yükleniyor...",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                        }
                    }
                    state.categories.isEmpty() -> {
                        Row(
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Text(
                                text = "Kategoriler yüklenemedi.",
                                style = MaterialTheme.typography.bodyMedium,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            TextButton(onClick = { viewModel.loadCategories() }) {
                                Text("Tekrar Dene")
                            }
                        }
                    }
                    else -> {
                        FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                            FilterChip(
                                selected = selectedCategoryId == null,
                                onClick = { selectedCategoryId = null },
                                label = { Text("Kategori Seçme (Genel)") }
                            )
                            state.categories.forEach { category ->
                                FilterChip(
                                    selected = selectedCategoryId == category.id,
                                    onClick = { selectedCategoryId = category.id },
                                    label = { Text(category.nameTr) }
                                )
                            }
                        }
                        selectedCategoryId?.let { id ->
                            val selected = state.categories.firstOrNull { it.id == id }
                            if (selected != null) {
                                Spacer(modifier = Modifier.height(6.dp))
                                Text(
                                    text = selected.descriptionTr,
                                    style = MaterialTheme.typography.bodyMedium,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                )
                            }
                        }
                    }
                }

                if (parsed.rawText.isNotBlank()) {
                    Spacer(modifier = Modifier.height(12.dp))
                    TextButton(onClick = { showRawText = !showRawText }) {
                        Text(if (showRawText) "Ham OCR metnini gizle" else "Ham OCR metnini göster")
                    }
                    if (showRawText) {
                        InfoBanner(
                            message = parsed.rawText,
                            icon = Icons.Outlined.Analytics,
                            containerColor = MaterialTheme.colorScheme.secondaryContainer,
                            contentColor = MaterialTheme.colorScheme.onSurface
                        )
                    }
                }

                localError?.let { message ->
                    Spacer(modifier = Modifier.height(12.dp))
                    InfoBanner(
                        message = message,
                        icon = Icons.Outlined.ErrorOutline,
                        containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                        iconTint = OrangeInk
                    )
                }

                Spacer(modifier = Modifier.height(18.dp))
                PrimaryActionButton(
                    text = "Analiz Et",
                    onClick = analyze,
                    icon = Icons.Outlined.Analytics
                )
                Spacer(modifier = Modifier.height(24.dp))
            }
        }
    }
}

@Composable
private fun NutritionInputField(
    label: String,
    value: String,
    onValueChange: (String) -> Unit,
    modifier: Modifier = Modifier
) {
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        label = { Text(label) },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        modifier = modifier
    )
}

private fun parseNutritionInput(
    label: String,
    input: String,
    errors: MutableList<String>
): Double? {
    val trimmed = input.trim()
    if (trimmed.isEmpty()) return null
    val value = parseDecimalInput(trimmed)
    if (value == null) {
        errors += "$label alanına geçerli bir sayı girin."
        return null
    }
    if (value < 0.0) {
        errors += "$label alanı negatif olamaz."
        return null
    }
    return value
}

private fun buildNutritionValue(
    original: NutritionValue?,
    value: Double?,
    defaultUnit: String,
    preserveOriginal: Boolean
): NutritionValue? {
    if (value == null) return null
    val base = if (preserveOriginal) original else null
    return NutritionValue(
        value = value,
        unit = base?.unit ?: defaultUnit,
        rawText = if (base?.value == value) base.rawText else null,
        isLessThan = base?.isLessThan ?: false,
        isDerived = false
    )
}
