package com.foodlabelanalyzer.app.ui.screens

import android.graphics.BitmapFactory
import android.util.Base64
import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.animateContentSize
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardActions
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Add
import androidx.compose.material.icons.outlined.Analytics
import androidx.compose.material.icons.outlined.AutoAwesome
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.Close
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.ImageSearch
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.FilledTonalIconButton
import androidx.compose.material3.FilterChip
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.clipToBounds
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.foodlabelanalyzer.app.data.model.CategoryInfo
import com.foodlabelanalyzer.app.data.model.NutritionFacts
import com.foodlabelanalyzer.app.data.model.NutritionValue
import com.foodlabelanalyzer.app.ui.AppViewModel
import com.foodlabelanalyzer.app.ui.components.AppHeader
import com.foodlabelanalyzer.app.ui.components.BulletRow
import com.foodlabelanalyzer.app.ui.components.InfoBanner
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SectionHeading
import com.foodlabelanalyzer.app.ui.theme.OrangeInk
import com.foodlabelanalyzer.app.ui.theme.SoftOrangeSurface
import com.foodlabelanalyzer.app.util.ChipValidationResult
import com.foodlabelanalyzer.app.util.extractAdditiveMentions
import com.foodlabelanalyzer.app.util.formatDecimalInput
import com.foodlabelanalyzer.app.util.formatReadableNumber
import com.foodlabelanalyzer.app.util.lowercaseTurkish
import com.foodlabelanalyzer.app.util.normalizePortionTo100
import com.foodlabelanalyzer.app.util.parseAndValidateChipEntries
import com.foodlabelanalyzer.app.util.parseDecimalInput
import com.foodlabelanalyzer.app.util.splitIngredientsRespectingParens
import com.foodlabelanalyzer.app.util.validateLabelChipItem

private val BASIS_OPTIONS = listOf(
    "per_100g" to "100 g",
    "per_100ml" to "100 ml",
    "per_portion" to "Porsiyon",
    "unknown" to "Belirtilmemiş"
)

private val COMMON_ALLERGENS = listOf(
    "Süt",
    "Gluten",
    "Yumurta",
    "Soya",
    "Fındık",
    "Yer fıstığı",
    "Susam",
    "Badem",
    "Ceviz"
)

private val STRING_LIST_SAVER = listSaver<List<String>, String>(
    save = { it },
    restore = { it.toList() }
)

private data class ChipEditTarget(
    val isAllergen: Boolean,
    val index: Int,
    val originalValue: String
)

@OptIn(ExperimentalLayoutApi::class, ExperimentalMaterial3Api::class)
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
                        text = "Okunan etiket bilgisi bulunamadı. Lütfen etiket fotoğrafını yeniden yükleyin.",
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

    var ingredientItems by rememberSaveable(draft, stateSaver = STRING_LIST_SAVER) {
        mutableStateOf(
            if (parsed.ingredients.isNotEmpty()) {
                parsed.ingredients.map { it.trim() }.filter { it.isNotEmpty() }
            } else {
                splitIngredientsRespectingParens(parsed.ingredientsRaw.orEmpty())
            }
        )
    }
    var allergenItems by rememberSaveable(draft, stateSaver = STRING_LIST_SAVER) {
        mutableStateOf(
            parsed.allergens.map { it.trim() }.filter { it.isNotEmpty() }.distinct()
        )
    }
    var uncertainIngredientKeys by rememberSaveable(draft, stateSaver = STRING_LIST_SAVER) {
        mutableStateOf(
            parsed.uncertainIngredients
                .map { it.trim().lowercaseTurkish() }
                .filter { it.isNotEmpty() }
                .distinct()
        )
    }
    var newIngredientText by rememberSaveable(draft) { mutableStateOf("") }
    var ingredientInputError by remember { mutableStateOf<String?>(null) }
    var newAllergenText by rememberSaveable(draft) { mutableStateOf("") }
    var allergenInputError by remember { mutableStateOf<String?>(null) }
    var editingTarget by remember { mutableStateOf<ChipEditTarget?>(null) }
    var editDialogText by remember { mutableStateOf("") }
    var editDialogError by remember { mutableStateOf<String?>(null) }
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
    var selectedCategoryId by rememberSaveable(draft) {
        mutableStateOf<String?>(draft.suggestedCategoryId)
    }
    var localError by remember { mutableStateOf<String?>(null) }
    var showRawText by rememberSaveable(draft) { mutableStateOf(false) }
    var ingredientsExpanded by rememberSaveable(draft) { mutableStateOf(false) }

    val annotatedPreviews = remember(draft) {
        buildList {
            draft.ingredientsOcr?.annotatedImageBase64?.let { b64 ->
                decodeBase64Bitmap(b64)?.let { bmp ->
                    val label = if (draft.nutritionOcr != null) "İçindekiler OCR Kutuları" else "OCR Metin Kutuları"
                    add(label to bmp)
                }
            }
            draft.nutritionOcr?.annotatedImageBase64?.let { b64 ->
                decodeBase64Bitmap(b64)?.let { bmp ->
                    add("Besin Değerleri OCR Kutuları" to bmp)
                }
            }
            if (isEmpty()) {
                draft.combinedOcr?.annotatedImageBase64?.let { b64 ->
                    decodeBase64Bitmap(b64)?.let { bmp ->
                        add("OCR Metin Kutuları" to bmp)
                    }
                }
            }
        }
    }

    val detectedAdditives = remember(ingredientItems) {
        extractAdditiveMentions(ingredientItems.joinToString(", "))
    }

    val addIngredientFromInput: () -> Unit = {
        val (added, err) = parseAndValidateChipEntries(newIngredientText, ingredientItems)
        if (err != null) {
            ingredientInputError = err
        } else {
            ingredientItems = ingredientItems + added
            newIngredientText = ""
            ingredientInputError = null
            ingredientsExpanded = true
        }
    }

    val addAllergenFromInput: () -> Unit = {
        val (added, err) = parseAndValidateChipEntries(newAllergenText, allergenItems)
        if (err != null) {
            allergenInputError = err
        } else {
            allergenItems = allergenItems + added
            newAllergenText = ""
            allergenInputError = null
        }
    }

    val openChipEditor: (Boolean, Int, String) -> Unit = { isAllergen, index, value ->
        editingTarget = ChipEditTarget(isAllergen = isAllergen, index = index, originalValue = value)
        editDialogText = value
        editDialogError = null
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

        var finalIngredients = ingredientItems
        if (newIngredientText.isNotBlank()) {
            val (added, err) = parseAndValidateChipEntries(newIngredientText, finalIngredients)
            if (err != null) {
                ingredientInputError = err
                errors += "İçindekiler ekleme kutusu: $err"
            } else {
                finalIngredients = finalIngredients + added
                ingredientItems = finalIngredients
                newIngredientText = ""
                ingredientInputError = null
            }
        }

        var finalAllergens = allergenItems
        if (newAllergenText.isNotBlank()) {
            val (added, err) = parseAndValidateChipEntries(newAllergenText, finalAllergens)
            if (err != null) {
                allergenInputError = err
                errors += "Alerjen ekleme kutusu: $err"
            } else {
                finalAllergens = finalAllergens + added
                allergenItems = finalAllergens
                newAllergenText = ""
                allergenInputError = null
            }
        }

        val hasAnyNutrition = listOf(
            energy, fat, saturatedFat, carbohydrate, sugar, fiber, protein, salt, sodium
        ).any { it != null }

        if (finalIngredients.isEmpty() && !hasAnyNutrition) {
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

        val finalIngredientsRaw = finalIngredients.joinToString(", ")
        val finalAdditives = extractAdditiveMentions(finalIngredientsRaw)

        val missingFields = buildList {
            if (finalIngredients.isEmpty()) add("ingredients")
            if (nutrition.energyKcal == null) add("energy_kcal")
            if (nutrition.fatG == null) add("fat_g")
            if (nutrition.carbohydrateG == null) add("carbohydrate_g")
            if (nutrition.sugarG == null) add("sugar_g")
            if (nutrition.proteinG == null) add("protein_g")
            if (nutrition.saltG == null) add("salt_g")
        }

        val updatedParsed = parsed.copy(
            rawText = parsed.rawText.ifBlank { finalIngredientsRaw },
            ingredientsRaw = finalIngredientsRaw.ifBlank { null },
            ingredients = finalIngredients,
            allergens = finalAllergens,
            additives = finalAdditives,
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
                        message = "Fotoğraf yeterince net okunamadı. Daha net bir fotoğrafla yeniden denemeniz önerilir; yine de aşağıdaki bilgileri kontrol edip düzeltebilirsiniz.",
                        icon = Icons.Outlined.WarningAmber,
                        containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                        iconTint = OrangeInk,
                        modifier = Modifier.padding(top = 8.dp)
                    )
                } else if (draft.requiresUserReview) {
                    InfoBanner(
                        message = "Okunan bilgileri analiz öncesinde kısaca kontrol edip gerekirse düzeltebilirsiniz.",
                        modifier = Modifier.padding(top = 8.dp)
                    )
                }

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    SectionHeading(
                        text = "İçindekiler",
                        modifier = Modifier.weight(1f)
                    )
                    if (ingredientItems.isNotEmpty()) {
                        Text(
                            text = "${ingredientItems.size} bileşen",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(top = 12.dp)
                        )
                    }
                }
                Text(
                    text = "Düzenlemek için kapsüle dokunun, silmek için × işaretine basın.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                val activeUncertainSet = remember(uncertainIngredientKeys) {
                    uncertainIngredientKeys.toSet()
                }
                val hasActiveUncertain = remember(ingredientItems, activeUncertainSet) {
                    ingredientItems.any { it.lowercaseTurkish() in activeUncertainSet }
                }
                if (hasActiveUncertain) {
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = "Turuncu kapsüller emin olunamayan ve kontrol etmeniz önerilen maddelerdir.",
                        style = MaterialTheme.typography.bodySmall,
                        color = OrangeInk,
                        fontWeight = FontWeight.Medium
                    )
                }
                Spacer(modifier = Modifier.height(8.dp))
                if (ingredientItems.isEmpty()) {
                    Surface(
                        color = SoftOrangeSurface,
                        shape = RoundedCornerShape(12.dp),
                        border = BorderStroke(1.dp, OrangeInk.copy(alpha = 0.6f)),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        Column(
                            modifier = Modifier.padding(12.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp)
                        ) {
                            Row(
                                verticalAlignment = Alignment.Top,
                                horizontalArrangement = Arrangement.spacedBy(8.dp)
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.WarningAmber,
                                    contentDescription = null,
                                    tint = OrangeInk,
                                    modifier = Modifier.size(20.dp)
                                )
                                Text(
                                    text = "İçindekiler listesi okunamadı. Lütfen fotoğrafı tekrar çekiniz veya aşağıdan elle ekleyiniz.",
                                    style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
                                    color = OrangeInk
                                )
                            }
                            TextButton(
                                onClick = onBack,
                                modifier = Modifier.align(Alignment.End)
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.PhotoCamera,
                                    contentDescription = null,
                                    tint = OrangeInk,
                                    modifier = Modifier.size(18.dp)
                                )
                                Spacer(modifier = Modifier.size(6.dp))
                                Text(
                                    text = "Fotoğrafı Tekrar Çek",
                                    color = OrangeInk,
                                    fontWeight = FontWeight.SemiBold
                                )
                            }
                        }
                    }
                } else {
                    val canCollapseIngredients = ingredientItems.size > 7
                    val isIngredientsCollapsed = canCollapseIngredients && !ingredientsExpanded
                    val hiddenUncertainCount = remember(ingredientItems, activeUncertainSet) {
                        ingredientItems.drop(5).count { it.lowercaseTurkish() in activeUncertainSet }
                    }
                    val pageBackground = MaterialTheme.colorScheme.background

                    Box(
                        modifier = Modifier
                            .fillMaxWidth()
                            .animateContentSize()
                            .then(
                                if (isIngredientsCollapsed) {
                                    Modifier
                                        .heightIn(max = 148.dp)
                                        .clipToBounds()
                                } else {
                                    Modifier
                                }
                            )
                    ) {
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(8.dp),
                            verticalArrangement = Arrangement.spacedBy(8.dp),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            ingredientItems.forEachIndexed { index, item ->
                                val isUncertain = item.lowercaseTurkish() in activeUncertainSet
                                EditableLabelChip(
                                    text = item,
                                    containerColor = if (isUncertain) {
                                        MaterialTheme.colorScheme.tertiaryContainer
                                    } else {
                                        MaterialTheme.colorScheme.surface
                                    },
                                    contentColor = if (isUncertain) {
                                        MaterialTheme.colorScheme.onTertiaryContainer
                                    } else {
                                        MaterialTheme.colorScheme.onSurface
                                    },
                                    borderColor = if (isUncertain) {
                                        OrangeInk
                                    } else {
                                        MaterialTheme.colorScheme.outline
                                    },
                                    onEdit = { openChipEditor(false, index, item) },
                                    onDelete = {
                                        ingredientItems = ingredientItems.filterIndexed { i, _ -> i != index }
                                        val removedKey = item.lowercaseTurkish()
                                        uncertainIngredientKeys = uncertainIngredientKeys.filter { it != removedKey }
                                    }
                                )
                            }
                        }
                        if (isIngredientsCollapsed) {
                            Box(
                                modifier = Modifier
                                    .align(Alignment.BottomCenter)
                                    .fillMaxWidth()
                                    .height(54.dp)
                                    .background(
                                        Brush.verticalGradient(
                                            colors = listOf(
                                                Color.Transparent,
                                                pageBackground.copy(alpha = 0.85f),
                                                pageBackground
                                            )
                                        )
                                    )
                            )
                        }
                    }

                    if (canCollapseIngredients) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            TextButton(onClick = { ingredientsExpanded = !ingredientsExpanded }) {
                                Text(
                                    text = if (isIngredientsCollapsed) {
                                        "Daha fazlasını görüntüle (${ingredientItems.size} bileşen)"
                                    } else {
                                        "Daha az göster"
                                    },
                                    style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.SemiBold),
                                    color = MaterialTheme.colorScheme.primary
                                )
                                Spacer(modifier = Modifier.size(4.dp))
                                Icon(
                                    imageVector = if (isIngredientsCollapsed) {
                                        Icons.Outlined.KeyboardArrowDown
                                    } else {
                                        Icons.Outlined.KeyboardArrowUp
                                    },
                                    contentDescription = if (isIngredientsCollapsed) "Tümünü göster" else "Daralt",
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(18.dp)
                                )
                            }
                        }
                        if (isIngredientsCollapsed && hiddenUncertainCount > 0) {
                            Text(
                                text = "Devamında kontrol edilmesi önerilen $hiddenUncertainCount bileşen daha var.",
                                style = MaterialTheme.typography.bodySmall,
                                color = OrangeInk,
                                fontWeight = FontWeight.Medium,
                                modifier = Modifier.padding(start = 12.dp, bottom = 4.dp)
                            )
                        }
                    }
                }
                Spacer(modifier = Modifier.height(10.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedTextField(
                        value = newIngredientText,
                        onValueChange = {
                            newIngredientText = it
                            if (ingredientInputError != null) ingredientInputError = null
                        },
                        label = { Text("Bileşen ekle") },
                        placeholder = { Text("Örn. Kakao yağı, Fındık (%5)") },
                        singleLine = true,
                        isError = ingredientInputError != null,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { addIngredientFromInput() }),
                        modifier = Modifier.weight(1f)
                    )
                    FilledTonalIconButton(
                        onClick = addIngredientFromInput,
                        modifier = Modifier.size(48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.Add,
                            contentDescription = "Bileşen ekle"
                        )
                    }
                }
                ingredientInputError?.let { err ->
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = err,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error
                    )
                }
                if (detectedAdditives.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(6.dp))
                    Text(
                        text = "Algılanan katkı maddeleri: " +
                            detectedAdditives.joinToString(", ") { it.code },
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.primary
                    )
                }

                Spacer(modifier = Modifier.height(12.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.SpaceBetween,
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    SectionHeading(
                        text = "Alerjenler",
                        modifier = Modifier.weight(1f)
                    )
                    if (allergenItems.isNotEmpty()) {
                        Text(
                            text = "${allergenItems.size} seçili",
                            style = MaterialTheme.typography.labelMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(top = 12.dp)
                        )
                    }
                }
                if (allergenItems.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(6.dp))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(8.dp),
                        verticalArrangement = Arrangement.spacedBy(8.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        allergenItems.forEachIndexed { index, item ->
                            EditableLabelChip(
                                text = item,
                                containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                                contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                                borderColor = OrangeInk.copy(alpha = 0.45f),
                                onEdit = { openChipEditor(true, index, item) },
                                onDelete = {
                                    allergenItems = allergenItems.filterIndexed { i, _ -> i != index }
                                }
                            )
                        }
                    }
                }
                val selectedAllergenKeys = remember(allergenItems) {
                    allergenItems.map { it.lowercaseTurkish() }.toSet()
                }
                val quickAllergens = remember(selectedAllergenKeys) {
                    COMMON_ALLERGENS.filter { it.lowercaseTurkish() !in selectedAllergenKeys }
                }
                if (quickAllergens.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = "Hızlı ekle:",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Spacer(modifier = Modifier.height(4.dp))
                    FlowRow(
                        horizontalArrangement = Arrangement.spacedBy(6.dp),
                        verticalArrangement = Arrangement.spacedBy(6.dp),
                        modifier = Modifier.fillMaxWidth()
                    ) {
                        quickAllergens.forEach { preset ->
                            Surface(
                                shape = RoundedCornerShape(16.dp),
                                color = MaterialTheme.colorScheme.surface,
                                border = BorderStroke(1.dp, MaterialTheme.colorScheme.outlineVariant),
                                modifier = Modifier
                                    .clip(RoundedCornerShape(16.dp))
                                    .clickable {
                                        allergenItems = allergenItems + preset
                                        allergenInputError = null
                                    }
                            ) {
                                Text(
                                    text = "+ $preset",
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp)
                                )
                            }
                        }
                    }
                }
                Spacer(modifier = Modifier.height(8.dp))
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    OutlinedTextField(
                        value = newAllergenText,
                        onValueChange = {
                            newAllergenText = it
                            if (allergenInputError != null) allergenInputError = null
                        },
                        label = { Text("Özel alerjen ekle") },
                        placeholder = { Text("Örn. Hardal, Antep fıstığı") },
                        singleLine = true,
                        isError = allergenInputError != null,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { addAllergenFromInput() }),
                        modifier = Modifier.weight(1f)
                    )
                    FilledTonalIconButton(
                        onClick = addAllergenFromInput,
                        modifier = Modifier.size(48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.Add,
                            contentDescription = "Alerjen ekle"
                        )
                    }
                }
                allergenInputError?.let { err ->
                    Spacer(modifier = Modifier.height(4.dp))
                    Text(
                        text = err,
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.error
                    )
                }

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

                val hasEmptyNutritionField = listOf(
                    energyKcalText, fatText, saturatedFatText, carbohydrateText,
                    sugarText, fiberText, proteinText, saltText, sodiumText
                ).any { it.isBlank() }
                if (hasEmptyNutritionField) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = "Turuncu kutular okunamayan veya boş alanlardır; dilerseniz elle girebilirsiniz.",
                        style = MaterialTheme.typography.bodySmall,
                        color = OrangeInk,
                        fontWeight = FontWeight.Medium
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
                        CategorySelectorCard(
                            categories = state.categories,
                            selectedCategoryId = selectedCategoryId,
                            suggestedCategoryId = draft.suggestedCategoryId,
                            suggestedCategoryNameTr = draft.suggestedCategoryNameTr,
                            onSelectCategory = { selectedCategoryId = it }
                        )
                    }
                }

                if (parsed.rawText.isNotBlank() || annotatedPreviews.isNotEmpty() || ocrWarnings.isNotEmpty()) {
                    Spacer(modifier = Modifier.height(12.dp))
                    TextButton(onClick = { showRawText = !showRawText }) {
                        Text(
                            if (showRawText) {
                                "Ham OCR metnini ve görselleştirmeyi gizle"
                            } else {
                                "Ham OCR metnini ve görselleştirmeyi göster"
                            }
                        )
                    }
                    if (showRawText) {
                        if (ocrWarnings.isNotEmpty()) {
                            SectionHeading(
                                text = "OCR Uyarıları",
                                icon = Icons.Outlined.WarningAmber,
                                iconTint = OrangeInk
                            )
                            ocrWarnings.forEach { warning ->
                                BulletRow(
                                    text = warning,
                                    icon = Icons.Outlined.WarningAmber,
                                    iconTint = OrangeInk
                                )
                            }
                            Spacer(modifier = Modifier.height(8.dp))
                        }
                        if (annotatedPreviews.isNotEmpty()) {
                            SectionHeading(text = "OCR Görselleştirme", icon = Icons.Outlined.ImageSearch)
                            Text(
                                text = "Yeşil kutular yüksek güvenli (≥ %72), turuncu kutular kontrol gerektiren (< %72) satırları gösterir.",
                                style = MaterialTheme.typography.bodySmall,
                                color = MaterialTheme.colorScheme.onSurfaceVariant
                            )
                            Spacer(modifier = Modifier.height(6.dp))
                            annotatedPreviews.forEach { (title, bmp) ->
                                Surface(
                                    shape = RoundedCornerShape(12.dp),
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                                    color = MaterialTheme.colorScheme.surface,
                                    modifier = Modifier
                                        .fillMaxWidth()
                                        .padding(bottom = 8.dp)
                                ) {
                                    Column(modifier = Modifier.padding(8.dp)) {
                                        Text(
                                            text = title,
                                            style = MaterialTheme.typography.labelMedium,
                                            color = MaterialTheme.colorScheme.onSurfaceVariant
                                        )
                                        Spacer(modifier = Modifier.height(4.dp))
                                        Image(
                                            bitmap = bmp.asImageBitmap(),
                                            contentDescription = title,
                                            contentScale = ContentScale.Fit,
                                            modifier = Modifier
                                                .fillMaxWidth()
                                                .heightIn(min = 120.dp, max = 260.dp)
                                        )
                                    }
                                }
                            }
                            Spacer(modifier = Modifier.height(8.dp))
                        }
                        if (parsed.rawText.isNotBlank()) {
                            Text(
                                text = if (parsed.cleanupSource == "llm") {
                                    "Metin temizleme: Opsiyonel LLM düzeltmesi uygulandı (ham OCR aşağıda)."
                                } else {
                                    "Metin temizleme: Kural tabanlı yerel ayrıştırıcı."
                                },
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary,
                                fontWeight = FontWeight.Medium
                            )
                            Spacer(modifier = Modifier.height(6.dp))
                            if (parsed.llmAuditNotes.isNotEmpty()) {
                                parsed.llmAuditNotes.forEach { note ->
                                    BulletRow(
                                        text = note,
                                        icon = Icons.Outlined.AutoAwesome,
                                        iconTint = MaterialTheme.colorScheme.primary
                                    )
                                }
                                Spacer(modifier = Modifier.height(6.dp))
                            }
                            InfoBanner(
                                message = parsed.rawText,
                                icon = Icons.Outlined.Analytics,
                                containerColor = MaterialTheme.colorScheme.secondaryContainer,
                                contentColor = MaterialTheme.colorScheme.onSurface
                            )
                        }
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

    editingTarget?.let { target ->
        val saveEdit: () -> Unit = saveEdit@{
            val pieces = splitIngredientsRespectingParens(editDialogText.trim())
            if (pieces.isEmpty()) {
                editDialogError = "Boş değer kaydedilemez."
                return@saveEdit
            }

            val validatedPieces = mutableListOf<String>()
            val currentList = if (target.isAllergen) allergenItems else ingredientItems
            val otherKeys = currentList
                .filterIndexed { idx, _ -> idx != target.index }
                .map { it.lowercaseTurkish() }
                .toMutableSet()

            for (piece in pieces) {
                when (val result = validateLabelChipItem(piece)) {
                    is ChipValidationResult.Invalid -> {
                        editDialogError = result.message
                        return@saveEdit
                    }
                    is ChipValidationResult.Valid -> {
                        val key = result.value.lowercaseTurkish()
                        if (!otherKeys.add(key)) {
                            editDialogError = "'${result.value}' listede zaten mevcut."
                            return@saveEdit
                        }
                        validatedPieces += result.value
                    }
                }
            }

            val updatedList = buildList {
                currentList.forEachIndexed { idx, old ->
                    if (idx == target.index) {
                        addAll(validatedPieces)
                    } else {
                        add(old)
                    }
                }
            }
            if (target.isAllergen) {
                allergenItems = updatedList
            } else {
                ingredientItems = updatedList
                val oldKey = target.originalValue.lowercaseTurkish()
                val newKeys = validatedPieces.map { it.lowercaseTurkish() }.toSet()
                uncertainIngredientKeys = uncertainIngredientKeys.filter {
                    it != oldKey && it !in newKeys
                }
            }
            editingTarget = null
            editDialogError = null
        }

        AlertDialog(
            onDismissRequest = {
                editingTarget = null
                editDialogError = null
            },
            title = {
                Text(if (target.isAllergen) "Alerjeni Düzenle" else "Bileşeni Düzenle")
            },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                    OutlinedTextField(
                        value = editDialogText,
                        onValueChange = {
                            editDialogText = it
                            if (editDialogError != null) editDialogError = null
                        },
                        singleLine = true,
                        isError = editDialogError != null,
                        keyboardOptions = KeyboardOptions(imeAction = ImeAction.Done),
                        keyboardActions = KeyboardActions(onDone = { saveEdit() }),
                        modifier = Modifier.fillMaxWidth()
                    )
                    Text(
                        text = "Bitişik maddeleri ayırmak için virgül koyabilirsiniz; parantez içi virgüller korunur.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    editDialogError?.let { err ->
                        Text(
                            text = err,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.error
                        )
                    }
                }
            },
            confirmButton = {
                TextButton(onClick = saveEdit) {
                    Text("Kaydet", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                Row(horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                    TextButton(
                        onClick = {
                            if (target.isAllergen) {
                                allergenItems = allergenItems.filterIndexed { i, _ -> i != target.index }
                            } else {
                                ingredientItems = ingredientItems.filterIndexed { i, _ -> i != target.index }
                                val oldKey = target.originalValue.lowercaseTurkish()
                                uncertainIngredientKeys = uncertainIngredientKeys.filter { it != oldKey }
                            }
                            editingTarget = null
                            editDialogError = null
                        }
                    ) {
                        Text("Sil", color = MaterialTheme.colorScheme.error)
                    }
                    TextButton(
                        onClick = {
                            editingTarget = null
                            editDialogError = null
                        }
                    ) {
                        Text("İptal")
                    }
                }
            }
        )
    }
}

@Composable
private fun EditableLabelChip(
    text: String,
    containerColor: Color,
    contentColor: Color,
    borderColor: Color,
    onEdit: () -> Unit,
    onDelete: () -> Unit
) {
    Surface(
        shape = RoundedCornerShape(18.dp),
        color = containerColor,
        border = BorderStroke(1.dp, borderColor)
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = text,
                style = MaterialTheme.typography.bodyMedium,
                color = contentColor,
                modifier = Modifier
                    .weight(1f, fill = false)
                    .clip(RoundedCornerShape(topStart = 18.dp, bottomStart = 18.dp))
                    .clickable(onClick = onEdit)
                    .padding(start = 12.dp, top = 7.dp, bottom = 7.dp, end = 4.dp)
            )
            Box(
                contentAlignment = Alignment.Center,
                modifier = Modifier
                    .clip(RoundedCornerShape(topEnd = 18.dp, bottomEnd = 18.dp))
                    .clickable(onClick = onDelete)
                    .padding(start = 4.dp, end = 10.dp, top = 7.dp, bottom = 7.dp)
            ) {
                Icon(
                    imageVector = Icons.Outlined.Close,
                    contentDescription = "$text sil",
                    tint = contentColor.copy(alpha = 0.72f),
                    modifier = Modifier.size(16.dp)
                )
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
    val isEmpty = value.isBlank()
    OutlinedTextField(
        value = value,
        onValueChange = onValueChange,
        label = { Text(label) },
        placeholder = if (isEmpty) {
            {
                Text(
                    text = "Boş",
                    color = OrangeInk.copy(alpha = 0.7f)
                )
            }
        } else {
            null
        },
        singleLine = true,
        keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Decimal),
        colors = if (isEmpty) {
            OutlinedTextFieldDefaults.colors(
                unfocusedBorderColor = OrangeInk.copy(alpha = 0.75f),
                focusedBorderColor = OrangeInk,
                unfocusedLabelColor = OrangeInk,
                focusedLabelColor = OrangeInk,
                unfocusedContainerColor = SoftOrangeSurface.copy(alpha = 0.55f),
                focusedContainerColor = SoftOrangeSurface.copy(alpha = 0.35f)
            )
        } else {
            OutlinedTextFieldDefaults.colors()
        },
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

private fun decodeBase64Bitmap(encoded: String): android.graphics.Bitmap? {
    return try {
        val bytes = Base64.decode(encoded, Base64.DEFAULT)
        BitmapFactory.decodeByteArray(bytes, 0, bytes.size)
    } catch (_: Exception) {
        null
    }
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

@Composable
private fun CategorySelectorCard(
    categories: List<CategoryInfo>,
    selectedCategoryId: String?,
    suggestedCategoryId: String?,
    suggestedCategoryNameTr: String?,
    onSelectCategory: (String?) -> Unit
) {
    var expanded by remember { mutableStateOf(false) }

    val sortedCategories = remember(categories, suggestedCategoryId) {
        if (suggestedCategoryId == null) {
            categories
        } else {
            val top = categories.filter { it.id == suggestedCategoryId }
            val rest = categories.filter { it.id != suggestedCategoryId }
            top + rest
        }
    }
    val selectedCategory = remember(sortedCategories, selectedCategoryId) {
        sortedCategories.firstOrNull { it.id == selectedCategoryId }
    }
    val selectedDisplayName = when {
        selectedCategory != null && selectedCategory.id == suggestedCategoryId ->
            "${selectedCategory.nameTr} (Otomatik tespit)"
        selectedCategory != null -> selectedCategory.nameTr
        suggestedCategoryId != null && selectedCategoryId == suggestedCategoryId ->
            "${suggestedCategoryNameTr ?: suggestedCategoryId} (Otomatik tespit)"
        else -> "Kategori Seçme (Genel)"
    }

    if (suggestedCategoryId != null && selectedCategoryId == suggestedCategoryId) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.padding(bottom = 6.dp)
        ) {
            Icon(
                imageVector = Icons.Outlined.AutoAwesome,
                contentDescription = null,
                tint = MaterialTheme.colorScheme.primary,
                modifier = Modifier.size(16.dp)
            )
            Text(
                text = "İçeriğe göre otomatik seçildi; aşağıdan değiştirebilirsiniz.",
                style = MaterialTheme.typography.bodySmall,
                color = MaterialTheme.colorScheme.primary,
                fontWeight = FontWeight.Medium
            )
        }
    }

    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(
            width = 1.dp,
            color = if (expanded) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline
        ),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.fillMaxWidth()) {
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clickable { expanded = !expanded }
                    .padding(horizontal = 14.dp, vertical = 14.dp),
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.SpaceBetween
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = "Ürün Kategorisi",
                        style = MaterialTheme.typography.labelSmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Spacer(modifier = Modifier.height(2.dp))
                    Text(
                        text = selectedDisplayName,
                        style = MaterialTheme.typography.bodyLarge.copy(fontWeight = FontWeight.Medium),
                        color = MaterialTheme.colorScheme.onSurface,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis
                    )
                }
                Icon(
                    imageVector = if (expanded) {
                        Icons.Outlined.KeyboardArrowUp
                    } else {
                        Icons.Outlined.KeyboardArrowDown
                    },
                    contentDescription = if (expanded) "Kategorileri kapat" else "Kategorileri aç",
                    tint = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            AnimatedVisibility(visible = expanded) {
                Column(modifier = Modifier.fillMaxWidth()) {
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    sortedCategories.forEach { category ->
                        val isSelected = category.id == selectedCategoryId
                        val isSuggested = category.id == suggestedCategoryId
                        Row(
                            modifier = Modifier
                                .fillMaxWidth()
                                .clickable {
                                    onSelectCategory(category.id)
                                    expanded = false
                                }
                                .padding(horizontal = 14.dp, vertical = 11.dp),
                            verticalAlignment = Alignment.CenterVertically,
                            horizontalArrangement = Arrangement.SpaceBetween
                        ) {
                            Column(modifier = Modifier.weight(1f)) {
                                Text(
                                    text = if (isSuggested) "${category.nameTr} (Önerilen)" else category.nameTr,
                                    style = MaterialTheme.typography.bodyMedium.copy(
                                        fontWeight = if (isSelected) FontWeight.Bold else FontWeight.Normal
                                    ),
                                    color = if (isSelected) {
                                        MaterialTheme.colorScheme.primary
                                    } else {
                                        MaterialTheme.colorScheme.onSurface
                                    }
                                )
                                Text(
                                    text = category.descriptionTr,
                                    style = MaterialTheme.typography.bodySmall,
                                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                                    maxLines = 1,
                                    overflow = TextOverflow.Ellipsis
                                )
                            }
                            if (isSelected) {
                                Icon(
                                    imageVector = Icons.Outlined.Check,
                                    contentDescription = "Seçili",
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(18.dp)
                                )
                            }
                        }
                        HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant.copy(alpha = 0.5f))
                    }
                    val generalSelected = selectedCategoryId == null
                    Row(
                        modifier = Modifier
                            .fillMaxWidth()
                            .clickable {
                                onSelectCategory(null)
                                expanded = false
                            }
                            .padding(horizontal = 14.dp, vertical = 12.dp),
                        verticalAlignment = Alignment.CenterVertically,
                        horizontalArrangement = Arrangement.SpaceBetween
                    ) {
                        Text(
                            text = "Kategori Seçme (Genel)",
                            style = MaterialTheme.typography.bodyMedium.copy(
                                fontWeight = if (generalSelected) FontWeight.Bold else FontWeight.Normal
                            ),
                            color = if (generalSelected) {
                                MaterialTheme.colorScheme.primary
                            } else {
                                MaterialTheme.colorScheme.onSurface
                            }
                        )
                        if (generalSelected) {
                            Icon(
                                imageVector = Icons.Outlined.Check,
                                contentDescription = "Seçili",
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                    }
                }
            }
        }
    }

    if (selectedCategory != null) {
        Spacer(modifier = Modifier.height(6.dp))
        Text(
            text = selectedCategory.descriptionTr,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}
