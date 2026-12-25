package com.foodlabelanalyzer.app.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.animateFloatAsState
import androidx.compose.animation.core.tween
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.BookmarkAdd
import androidx.compose.material.icons.outlined.BookmarkAdded
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.GppBad
import androidx.compose.material.icons.outlined.GppMaybe
import androidx.compose.material.icons.outlined.HelpOutline
import androidx.compose.material.icons.outlined.Info
import androidx.compose.material.icons.outlined.KeyboardArrowDown
import androidx.compose.material.icons.outlined.KeyboardArrowUp
import androidx.compose.material.icons.outlined.VerifiedUser
import androidx.compose.material.icons.outlined.WarningAmber
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.foodlabelanalyzer.app.data.model.AdditiveAnalysis
import com.foodlabelanalyzer.app.data.model.IngredientWatchItem
import com.foodlabelanalyzer.app.data.model.NutritionClaimEvaluation
import com.foodlabelanalyzer.app.data.model.PersonalEvaluationResult
import com.foodlabelanalyzer.app.data.model.PersonalFinding
import com.foodlabelanalyzer.app.data.model.ProductAnalysisResult
import com.foodlabelanalyzer.app.data.model.ScoreCriterionBreakdown
import com.foodlabelanalyzer.app.ui.AppViewModel
import com.foodlabelanalyzer.app.ui.components.AppHeader
import com.foodlabelanalyzer.app.ui.components.BulletRow
import com.foodlabelanalyzer.app.ui.components.InfoBanner
import com.foodlabelanalyzer.app.ui.components.LabelValueRow
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SecondaryActionButton
import com.foodlabelanalyzer.app.ui.components.StatusPill
import com.foodlabelanalyzer.app.ui.theme.DangerRed
import com.foodlabelanalyzer.app.ui.theme.OrangeInk
import com.foodlabelanalyzer.app.ui.theme.SoftDangerSurface
import com.foodlabelanalyzer.app.ui.theme.SoftOrangeSurface
import com.foodlabelanalyzer.app.ui.theme.SoftSageSurface
import com.foodlabelanalyzer.app.util.formatReadableNumber

@Composable
fun ResultScreen(
    viewModel: AppViewModel,
    onEdit: () -> Unit,
    onNewScan: () -> Unit
) {
    val uiState = viewModel.uiState
    val analysis = uiState.analysisResponse?.analysis
    val savedProductId = uiState.currentSavedProductId
    val savedProductName = uiState.currentSavedProductName
    val activeProfileName = uiState.activeProfile?.firstName()

    var showSaveDialog by remember { mutableStateOf(false) }
    var productNameInput by remember { mutableStateOf("") }
    var saveNameError by remember { mutableStateOf<String?>(null) }
    var showDetails by remember { mutableStateOf(false) }

    BackHandler(onBack = onEdit)

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            AppHeader(title = "Analiz Sonucu", onBack = onEdit)
            if (analysis == null) {
                Column(
                    modifier = Modifier
                        .fillMaxSize()
                        .padding(24.dp),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = "Analiz sonucu bulunamadı.",
                        style = MaterialTheme.typography.bodyLarge,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Spacer(modifier = Modifier.height(16.dp))
                    PrimaryActionButton(text = "Yeni Tarama", onClick = onNewScan)
                }
            } else {
                Column(
                    modifier = Modifier
                        .weight(1f)
                        .verticalScroll(rememberScrollState())
                        .padding(horizontal = 20.dp)
                ) {
                    if (!savedProductName.isNullOrBlank()) {
                        Text(
                            text = savedProductName,
                            style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Bold),
                            color = MaterialTheme.colorScheme.onSurface,
                            modifier = Modifier.padding(top = 8.dp, bottom = 4.dp)
                        )
                    }

                    analysis.personalEvaluation?.let { personal ->
                        PersonalEvaluationCard(personal)
                        Spacer(modifier = Modifier.height(12.dp))
                    }

                    ScoreSummaryCard(analysis)

                    Spacer(modifier = Modifier.height(10.dp))
                    if (savedProductId == null) {
                        Surface(
                            color = MaterialTheme.colorScheme.surface,
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary),
                            modifier = Modifier
                                .fillMaxWidth()
                                .clip(RoundedCornerShape(12.dp))
                                .clickable {
                                    productNameInput = analysis.categoryNameTr ?: "Kaydedilen Ürün"
                                    saveNameError = null
                                    showSaveDialog = true
                                }
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 14.dp, vertical = 12.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.Center
                            ) {
                                Icon(
                                    imageVector = Icons.Outlined.BookmarkAdd,
                                    contentDescription = null,
                                    tint = MaterialTheme.colorScheme.primary,
                                    modifier = Modifier.size(20.dp)
                                )
                                Spacer(modifier = Modifier.size(8.dp))
                                Text(
                                    text = if (activeProfileName != null) {
                                        "$activeProfileName Profiline Kaydet"
                                    } else {
                                        "Ürünlerime Kaydet"
                                    },
                                    style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.SemiBold),
                                    color = MaterialTheme.colorScheme.primary
                                )
                            }
                        }
                    } else {
                        Surface(
                            color = SoftSageSurface,
                            shape = RoundedCornerShape(12.dp),
                            border = BorderStroke(1.dp, MaterialTheme.colorScheme.primary.copy(alpha = 0.4f)),
                            modifier = Modifier.fillMaxWidth()
                        ) {
                            Row(
                                modifier = Modifier
                                    .fillMaxWidth()
                                    .padding(horizontal = 14.dp, vertical = 10.dp),
                                verticalAlignment = Alignment.CenterVertically,
                                horizontalArrangement = Arrangement.SpaceBetween
                            ) {
                                Row(
                                    verticalAlignment = Alignment.CenterVertically,
                                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                                    modifier = Modifier.weight(1f)
                                ) {
                                    Icon(
                                        imageVector = Icons.Outlined.BookmarkAdded,
                                        contentDescription = null,
                                        tint = MaterialTheme.colorScheme.primary,
                                        modifier = Modifier.size(20.dp)
                                    )
                                    Text(
                                        text = "Ürünlerime kaydedildi",
                                        style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.SemiBold),
                                        color = MaterialTheme.colorScheme.primary
                                    )
                                }
                                TextButton(
                                    onClick = { viewModel.deleteSavedProduct(savedProductId) }
                                ) {
                                    Icon(
                                        imageVector = Icons.Outlined.DeleteOutline,
                                        contentDescription = "Kayıttan kaldır",
                                        tint = DangerRed,
                                        modifier = Modifier.size(18.dp)
                                    )
                                    Spacer(modifier = Modifier.size(4.dp))
                                    Text("Kaldır", color = DangerRed)
                                }
                            }
                        }
                    }

                    if (analysis.categoryStatus == "needs_selection") {
                        Spacer(modifier = Modifier.height(12.dp))
                        InfoBanner(
                            message = "Kategori seçilmediği için değerlendirme genel matrise göre yapıldı. Daha isabetli sonuç için etiketi düzenleyip uygun kategoriyi seçebilirsiniz.",
                            icon = Icons.Outlined.Info,
                            containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                            contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                            iconTint = OrangeInk
                        )
                    }

                    if (analysis.scoreStatus == "insufficient_data" && analysis.missingDataForScoring.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(12.dp))
                        InfoBanner(
                            message = "Puanlama için eksik veriler: " +
                                analysis.missingDataForScoring.joinToString(", ") { fieldLabelTr(it) },
                            icon = Icons.Outlined.WarningAmber,
                            containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                            contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                            iconTint = OrangeInk
                        )
                    } else if (analysis.scoreStatus == "partial" && analysis.missingDataForScoring.isNotEmpty()) {
                        Spacer(modifier = Modifier.height(12.dp))
                        InfoBanner(
                            message = "Besin tablosunda eksik alanlar olduğu için eldeki içindekilerle ön puan hesaplandı (" +
                                analysis.missingDataForScoring.joinToString(", ") { fieldLabelTr(it) } +
                                "). Tam puan için 'Etiketi Düzenle' ile eksik alanları ekleyebilirsiniz.",
                            icon = Icons.Outlined.Info,
                            containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                            contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                            iconTint = OrangeInk
                        )
                    }

                    val hasDetailSections = analysis.positives.isNotEmpty() ||
                        analysis.cautions.isNotEmpty() ||
                        analysis.scoreBreakdown.isNotEmpty() ||
                        analysis.additives.isNotEmpty() ||
                        analysis.ingredientWatchItems.isNotEmpty() ||
                        analysis.nutritionClaims.isNotEmpty() ||
                        analysis.contextNotesTr.isNotEmpty() ||
                        analysis.sourcesUsed.isNotEmpty()

                    if (hasDetailSections) {
                        Spacer(modifier = Modifier.height(8.dp))
                        TextButton(onClick = { showDetails = !showDetails }) {
                            Text(
                                text = "Detaylar",
                                style = MaterialTheme.typography.labelLarge.copy(fontWeight = FontWeight.SemiBold),
                                color = MaterialTheme.colorScheme.primary
                            )
                            Spacer(modifier = Modifier.size(4.dp))
                            Icon(
                                imageVector = if (showDetails) {
                                    Icons.Outlined.KeyboardArrowUp
                                } else {
                                    Icons.Outlined.KeyboardArrowDown
                                },
                                contentDescription = if (showDetails) "Detayları gizle" else "Detayları göster",
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(18.dp)
                            )
                        }

                        AnimatedVisibility(visible = showDetails) {
                            Column(modifier = Modifier.fillMaxWidth()) {
                                Spacer(modifier = Modifier.height(6.dp))

                                if (analysis.positives.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Olumlu Yönler",
                                        count = analysis.positives.size,
                                        icon = Icons.Outlined.CheckCircle,
                                        iconTint = MaterialTheme.colorScheme.primary
                                    ) {
                                        analysis.positives.forEach { item ->
                                            BulletRow(
                                                text = item,
                                                icon = Icons.Outlined.CheckCircle,
                                                iconTint = MaterialTheme.colorScheme.primary
                                            )
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.cautions.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Dikkat Edilmesi Gerekenler",
                                        count = analysis.cautions.size,
                                        icon = Icons.Outlined.WarningAmber,
                                        iconTint = OrangeInk
                                    ) {
                                        analysis.cautions.forEach { item ->
                                            BulletRow(
                                                text = item,
                                                icon = Icons.Outlined.WarningAmber,
                                                iconTint = OrangeInk
                                            )
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.scoreBreakdown.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Puan Kırılımı",
                                        count = analysis.scoreBreakdown.size
                                    ) {
                                        analysis.scoreBreakdown.forEachIndexed { idx, criterion ->
                                            CriterionCard(criterion)
                                            if (idx < analysis.scoreBreakdown.lastIndex) {
                                                Spacer(modifier = Modifier.height(10.dp))
                                            }
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.additives.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Katkı Maddeleri",
                                        count = analysis.additives.size
                                    ) {
                                        analysis.additives.forEachIndexed { idx, additive ->
                                            AdditiveCard(additive)
                                            if (idx < analysis.additives.lastIndex) {
                                                Spacer(modifier = Modifier.height(10.dp))
                                            }
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.ingredientWatchItems.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "İçindekilerde Öne Çıkanlar",
                                        count = analysis.ingredientWatchItems.size,
                                        icon = Icons.Outlined.Info,
                                        iconTint = OrangeInk
                                    ) {
                                        analysis.ingredientWatchItems.forEachIndexed { idx, item ->
                                            WatchItemCard(item)
                                            if (idx < analysis.ingredientWatchItems.lastIndex) {
                                                Spacer(modifier = Modifier.height(8.dp))
                                            }
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.nutritionClaims.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Beslenme Beyanları",
                                        count = analysis.nutritionClaims.size
                                    ) {
                                        analysis.nutritionClaims.forEach { claim ->
                                            ClaimRow(claim)
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.contextNotesTr.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Bağlam Notları",
                                        count = analysis.contextNotesTr.size,
                                        icon = Icons.Outlined.Info
                                    ) {
                                        analysis.contextNotesTr.forEach { note ->
                                            BulletRow(
                                                text = note,
                                                icon = Icons.Outlined.Info,
                                                iconTint = MaterialTheme.colorScheme.onSurfaceVariant
                                            )
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }

                                if (analysis.sourcesUsed.isNotEmpty()) {
                                    ExpandableResultSection(
                                        title = "Kaynaklar",
                                        count = analysis.sourcesUsed.size
                                    ) {
                                        analysis.sourcesUsed.forEach { source ->
                                            Column(modifier = Modifier.padding(vertical = 4.dp)) {
                                                Text(
                                                    text = source.title,
                                                    style = MaterialTheme.typography.titleMedium,
                                                    color = MaterialTheme.colorScheme.onSurface
                                                )
                                                Text(
                                                    text = "${source.organization} — ${source.scope}",
                                                    style = MaterialTheme.typography.bodyMedium,
                                                    color = MaterialTheme.colorScheme.onSurfaceVariant
                                                )
                                                if (!source.note.isNullOrBlank()) {
                                                    Text(
                                                        text = source.note,
                                                        style = MaterialTheme.typography.bodyMedium,
                                                        color = MaterialTheme.colorScheme.onSurfaceVariant
                                                    )
                                                }
                                            }
                                        }
                                    }
                                    Spacer(modifier = Modifier.height(8.dp))
                                }
                            }
                        }
                    }

                    if (analysis.disclaimerTr.isNotBlank()) {
                        Spacer(modifier = Modifier.height(16.dp))
                        Text(
                            text = analysis.disclaimerTr,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                    }

                    Spacer(modifier = Modifier.height(20.dp))
                    if (!uiState.openedFromSavedProducts) {
                        SecondaryActionButton(
                            text = "Etiketi Düzenle",
                            onClick = onEdit,
                            modifier = Modifier.fillMaxWidth()
                        )
                        Spacer(modifier = Modifier.height(10.dp))
                    }
                    PrimaryActionButton(text = "Yeni Tarama", onClick = onNewScan)
                    Spacer(modifier = Modifier.height(24.dp))
                }
            }
        }
    }

    if (showSaveDialog && analysis != null) {
        AlertDialog(
            onDismissRequest = { showSaveDialog = false },
            icon = {
                Icon(
                    imageVector = Icons.Outlined.BookmarkAdd,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary
                )
            },
            title = { Text("Ürünü Kaydet") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = if (activeProfileName != null) {
                            "Bu analiz ve puan $activeProfileName profilinin Ürünlerim listesine kaydedilecek."
                        } else {
                            "Bu analiz ve puan Ürünlerim listesine kaydedilecek."
                        },
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    OutlinedTextField(
                        value = productNameInput,
                        onValueChange = {
                            productNameInput = it
                            if (saveNameError != null) saveNameError = null
                        },
                        label = { Text("Ürün adı") },
                        placeholder = { Text("Örn. Sütlü Çikolata, Yulaf Bar") },
                        singleLine = true,
                        isError = saveNameError != null,
                        modifier = Modifier.fillMaxWidth()
                    )
                    saveNameError?.let { err ->
                        Text(
                            text = err,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.error
                        )
                    }
                }
            },
            confirmButton = {
                TextButton(
                    onClick = {
                        val trimmed = productNameInput.trim()
                        if (trimmed.length < 2) {
                            saveNameError = "Lütfen en az 2 karakterlik bir ürün adı girin."
                        } else {
                            viewModel.saveCurrentProduct(trimmed)
                            showSaveDialog = false
                        }
                    }
                ) {
                    Text("Kaydet", fontWeight = FontWeight.SemiBold)
                }
            },
            dismissButton = {
                TextButton(onClick = { showSaveDialog = false }) {
                    Text("İptal")
                }
            }
        )
    }
}

@Composable
private fun ExpandableResultSection(
    title: String,
    count: Int,
    icon: ImageVector? = null,
    iconTint: Color = MaterialTheme.colorScheme.primary,
    content: @Composable () -> Unit
) {
    var expanded by remember { mutableStateOf(false) }

    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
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
                Row(
                    verticalAlignment = Alignment.CenterVertically,
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    modifier = Modifier.weight(1f)
                ) {
                    if (icon != null) {
                        Icon(
                            imageVector = icon,
                            contentDescription = null,
                            tint = iconTint,
                            modifier = Modifier.size(20.dp)
                        )
                    }
                    Text(
                        text = title,
                        style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.SemiBold),
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    Surface(
                        color = MaterialTheme.colorScheme.secondaryContainer,
                        shape = RoundedCornerShape(999.dp)
                    ) {
                        Text(
                            text = count.toString(),
                            style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.SemiBold),
                            color = MaterialTheme.colorScheme.onSurfaceVariant,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                        )
                    }
                }
                Icon(
                    imageVector = if (expanded) {
                        Icons.Outlined.KeyboardArrowUp
                    } else {
                        Icons.Outlined.KeyboardArrowDown
                    },
                    contentDescription = if (expanded) "Kapat" else "Aç",
                    tint = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            AnimatedVisibility(visible = expanded) {
                Column(
                    modifier = Modifier
                        .fillMaxWidth()
                        .padding(start = 14.dp, end = 14.dp, bottom = 14.dp)
                ) {
                    HorizontalDivider(color = MaterialTheme.colorScheme.outlineVariant)
                    Spacer(modifier = Modifier.height(10.dp))
                    content()
                }
            }
        }
    }
}

@Composable
private fun PersonalEvaluationCard(personal: PersonalEvaluationResult) {
    val (bgColor, accentColor, badgeText) = when (personal.overallVerdict) {
        "not_suitable" -> Triple(SoftDangerSurface, DangerRed, "Uygun Görünmüyor")
        "caution" -> Triple(SoftOrangeSurface, OrangeInk, "Dikkatli Tüketim")
        "suitable" -> Triple(SoftSageSurface, MaterialTheme.colorScheme.primary, "Profiline Uyumlu")
        else -> Triple(
            MaterialTheme.colorScheme.secondaryContainer,
            MaterialTheme.colorScheme.onSurfaceVariant,
            "Yetersiz Veri"
        )
    }
    val verdictIcon = when (personal.overallVerdict) {
        "not_suitable" -> Icons.Outlined.GppBad
        "caution" -> Icons.Outlined.GppMaybe
        "suitable" -> Icons.Outlined.VerifiedUser
        else -> Icons.Outlined.Info
    }

    Surface(
        color = bgColor,
        shape = RoundedCornerShape(16.dp),
        border = BorderStroke(1.5.dp, accentColor.copy(alpha = 0.45f)),
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 8.dp)
    ) {
        Column(modifier = Modifier.padding(16.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(12.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Surface(
                    color = accentColor.copy(alpha = 0.14f),
                    shape = CircleShape,
                    border = BorderStroke(1.dp, accentColor.copy(alpha = 0.35f)),
                    modifier = Modifier.size(46.dp)
                ) {
                    Box(contentAlignment = Alignment.Center) {
                        Icon(
                            imageVector = verdictIcon,
                            contentDescription = badgeText,
                            tint = accentColor,
                            modifier = Modifier.size(26.dp)
                        )
                    }
                }
                Column(
                    modifier = Modifier.weight(1f),
                    verticalArrangement = Arrangement.spacedBy(4.dp)
                ) {
                    Text(
                        text = "${personal.profileName} İçin Değerlendirme",
                        style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold),
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    StatusPill(
                        text = badgeText,
                        containerColor = accentColor,
                        contentColor = Color.White
                    )
                }
            }

            Spacer(modifier = Modifier.height(10.dp))
            Text(
                text = personal.headlineTr,
                style = MaterialTheme.typography.bodyLarge.copy(fontWeight = FontWeight.SemiBold),
                color = accentColor
            )

            if (personal.findings.isNotEmpty()) {
                Spacer(modifier = Modifier.height(10.dp))
                HorizontalDivider(color = accentColor.copy(alpha = 0.22f))
                Spacer(modifier = Modifier.height(10.dp))
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    personal.findings.forEach { finding ->
                        PersonalFindingRow(finding)
                    }
                }
            }
        }
    }
}

@Composable
private fun PersonalFindingRow(finding: PersonalFinding) {
    val (icon, tint) = when (finding.severity) {
        "danger" -> Icons.Outlined.ErrorOutline to DangerRed
        "warning" -> Icons.Outlined.WarningAmber to OrangeInk
        "positive" -> Icons.Outlined.CheckCircle to MaterialTheme.colorScheme.primary
        else -> Icons.Outlined.Info to MaterialTheme.colorScheme.onSurfaceVariant
    }

    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically
    ) {
        Icon(
            imageVector = icon,
            contentDescription = null,
            tint = tint,
            modifier = Modifier.size(18.dp)
        )
        Text(
            text = finding.titleTr,
            style = MaterialTheme.typography.bodyMedium.copy(fontWeight = FontWeight.Medium),
            color = MaterialTheme.colorScheme.onSurface,
            modifier = Modifier.weight(1f)
        )
    }
}

@Composable
private fun ScoreSummaryCard(analysis: ProductAnalysisResult) {
    var showScoringInfo by remember { mutableStateOf(false) }

    Surface(
        color = MaterialTheme.colorScheme.secondaryContainer,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier
            .fillMaxWidth()
            .padding(top = 8.dp)
    ) {
        Column(modifier = Modifier.padding(18.dp)) {
            val categoryLabel = when {
                analysis.categoryStatus == "inferred" -> "Tahmini kategori"
                analysis.categoryNameTr != null -> "Kategori"
                else -> "Kategori seçilmedi"
            }

            if ((analysis.scoreStatus == "scored" || analysis.scoreStatus == "partial") && analysis.overallScore != null) {
                val score = analysis.overallScore
                val scoreColor = when {
                    score >= 70 -> MaterialTheme.colorScheme.primary
                    score >= 45 -> OrangeInk
                    else -> DangerRed
                }
                val isPartial = analysis.scoreStatus == "partial"

                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(16.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    AnimatedScoreRing(
                        score = score,
                        accentColor = scoreColor
                    )
                    Column(
                        modifier = Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Text(
                            text = categoryLabel,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Text(
                            text = analysis.categoryNameTr ?: "Genel değerlendirme",
                            style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Bold),
                            color = MaterialTheme.colorScheme.onSurface
                        )
                        Spacer(modifier = Modifier.height(4.dp))
                        StatusPill(
                            text = if (isPartial) "Ön Değerlendirme" else "Değerlendirme puanı",
                            containerColor = if (isPartial) {
                                MaterialTheme.colorScheme.tertiaryContainer
                            } else {
                                scoreColor
                            },
                            contentColor = if (isPartial) {
                                MaterialTheme.colorScheme.onTertiaryContainer
                            } else {
                                Color.White
                            }
                        )
                    }
                }
            } else {
                Row(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalArrangement = Arrangement.spacedBy(14.dp),
                    verticalAlignment = Alignment.CenterVertically
                ) {
                    Surface(
                        color = SoftOrangeSurface,
                        shape = CircleShape,
                        border = BorderStroke(1.dp, OrangeInk.copy(alpha = 0.35f)),
                        modifier = Modifier.size(64.dp)
                    ) {
                        Box(contentAlignment = Alignment.Center) {
                            Icon(
                                imageVector = Icons.Outlined.HelpOutline,
                                contentDescription = "Yetersiz veri",
                                tint = OrangeInk,
                                modifier = Modifier.size(32.dp)
                            )
                        }
                    }
                    Column(
                        modifier = Modifier.weight(1f),
                        verticalArrangement = Arrangement.spacedBy(4.dp)
                    ) {
                        Text(
                            text = categoryLabel,
                            style = MaterialTheme.typography.bodySmall,
                            color = MaterialTheme.colorScheme.onSurfaceVariant
                        )
                        Text(
                            text = analysis.categoryNameTr ?: "Genel değerlendirme",
                            style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Bold),
                            color = MaterialTheme.colorScheme.onSurface
                        )
                        Text(
                            text = "Puan hesaplanamadı",
                            style = MaterialTheme.typography.titleMedium,
                            color = OrangeInk
                        )
                        StatusPill(
                            text = "Yetersiz veri",
                            containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                            contentColor = MaterialTheme.colorScheme.onTertiaryContainer
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(12.dp))
            Row(
                verticalAlignment = Alignment.CenterVertically,
                horizontalArrangement = Arrangement.spacedBy(6.dp),
                modifier = Modifier
                    .clip(RoundedCornerShape(8.dp))
                    .clickable { showScoringInfo = true }
                    .padding(vertical = 4.dp, horizontal = 2.dp)
            ) {
                Icon(
                    imageVector = Icons.Outlined.Info,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary,
                    modifier = Modifier.size(16.dp)
                )
                Text(
                    text = "Puan neye göre hesaplanıyor?",
                    style = MaterialTheme.typography.labelMedium.copy(
                        fontWeight = FontWeight.SemiBold,
                        textDecoration = TextDecoration.Underline
                    ),
                    color = MaterialTheme.colorScheme.primary
                )
            }
        }
    }

    if (showScoringInfo) {
        AlertDialog(
            onDismissRequest = { showScoringInfo = false },
            icon = {
                Icon(
                    imageVector = Icons.Outlined.Info,
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.primary
                )
            },
            title = { Text("Puan Neye Göre Hesaplanıyor?") },
            text = {
                Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text(
                        text = "0–100 arasındaki genel puan tamamen şeffaf, kural tabanlı bir besin matrisiyle hesaplanır:",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    Text(
                        text = "• Besin Değerleri (100 g / 100 ml): Şeker, doymuş yağ, tuz ve enerji (düşük olması olumlu) ile lif ve protein (yüksek olması olumlu) Nutri-Score, WHO, EFSA ve Türk Gıda Kodeksi eşiklerine göre puanlanır.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Text(
                        text = "• Ürün Kategorisi: Seçilen veya otomatik tespit edilen kategoriye göre (ör. çikolata, süt ürünü, içecek) her kriterin ağırlığı uyarlanır.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Text(
                        text = "• İçindekiler & Katkılar: Yapay tatlandırıcılar, E-kodlu katkı maddeleri, palm/hidrojenize yağ ve ilave şuruplar puana ve uyarılara yansıtılır.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Text(
                        text = "• Ön Değerlendirme: Besin tablosu eksikse yalnızca içindekiler sadeliği ve katkı profiliyle ön puan üretilir.",
                        style = MaterialTheme.typography.bodySmall,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                    Text(
                        text = "Not: Hastalık, alerji ve hedef profiliniz üstteki kişisel değerlendirme kartında ayrıca hesaplanır; genel ürün puanını değiştirmez.",
                        style = MaterialTheme.typography.bodySmall,
                        fontWeight = FontWeight.Medium,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                }
            },
            confirmButton = {
                TextButton(onClick = { showScoringInfo = false }) {
                    Text("Anladım", fontWeight = FontWeight.SemiBold)
                }
            }
        )
    }
}

@Composable
private fun AnimatedScoreRing(
    score: Int,
    accentColor: Color
) {
    val targetFraction = (score.coerceIn(0, 100)) / 100f
    var started by remember(score) { mutableStateOf(false) }
    LaunchedEffect(score) {
        started = true
    }
    val animatedFraction by animateFloatAsState(
        targetValue = if (started) targetFraction else 0f,
        animationSpec = tween(durationMillis = 800, easing = FastOutSlowInEasing),
        label = "scoreRingProgress"
    )
    val trackColor = accentColor.copy(alpha = 0.16f)

    Box(
        contentAlignment = Alignment.Center,
        modifier = Modifier.size(100.dp)
    ) {
        Canvas(modifier = Modifier.fillMaxSize()) {
            val strokePx = 10.dp.toPx()
            val inset = strokePx / 2f
            val arcSize = Size(size.width - strokePx, size.height - strokePx)
            drawArc(
                color = trackColor,
                startAngle = 0f,
                sweepAngle = 360f,
                useCenter = false,
                topLeft = Offset(inset, inset),
                size = arcSize,
                style = Stroke(width = strokePx, cap = StrokeCap.Round)
            )
            drawArc(
                color = accentColor,
                startAngle = -90f,
                sweepAngle = 360f * animatedFraction,
                useCenter = false,
                topLeft = Offset(inset, inset),
                size = arcSize,
                style = Stroke(width = strokePx, cap = StrokeCap.Round)
            )
        }
        Column(horizontalAlignment = Alignment.CenterHorizontally) {
            Text(
                text = score.toString(),
                style = MaterialTheme.typography.headlineMedium.copy(
                    fontSize = 30.sp,
                    lineHeight = 32.sp,
                    fontWeight = FontWeight.Bold
                ),
                color = accentColor
            )
            Text(
                text = "/ 100",
                style = MaterialTheme.typography.labelSmall,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun CriterionCard(criterion: ScoreCriterionBreakdown) {
    val statusColor = criterionStatusColor(criterion.status)
    Surface(
        color = MaterialTheme.colorScheme.secondaryContainer,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = criterion.labelTr,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface,
                    modifier = Modifier.weight(1f)
                )
                StatusPill(
                    text = "${formatReadableNumber(criterion.subScore)}/100",
                    containerColor = statusColor.copy(alpha = 0.18f),
                    contentColor = statusColor
                )
            }
            Spacer(modifier = Modifier.height(8.dp))
            LinearProgressIndicator(
                progress = { (criterion.subScore / 100.0).toFloat().coerceIn(0f, 1f) },
                color = statusColor,
                trackColor = MaterialTheme.colorScheme.outline,
                modifier = Modifier
                    .fillMaxWidth()
                    .height(6.dp)
            )
            Spacer(modifier = Modifier.height(8.dp))
            LabelValueRow(
                label = "Ölçülen değer",
                value = "${formatReadableNumber(criterion.measuredValue)} ${criterion.unit}",
                emphasized = true
            )
            LabelValueRow(
                label = "Ağırlık",
                value = "%${formatReadableNumber(criterion.weight * 100.0)}"
            )
            Spacer(modifier = Modifier.height(4.dp))
            Text(
                text = criterion.explanationTr,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun AdditiveCard(additive: AdditiveAnalysis) {
    val levelText = when (additive.cautionLevel) {
        "low" -> "Düşük dikkat"
        "moderate" -> "Orta dikkat"
        "context_dependent" -> "Duruma bağlı"
        else -> "Bilinmiyor"
    }
    val levelColor = when (additive.cautionLevel) {
        "low" -> MaterialTheme.colorScheme.primary
        "moderate", "context_dependent" -> OrangeInk
        else -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Surface(
        color = MaterialTheme.colorScheme.secondaryContainer,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.Top
            ) {
                Column(modifier = Modifier.weight(1f)) {
                    Text(
                        text = additive.nameTr,
                        style = MaterialTheme.typography.titleMedium,
                        color = MaterialTheme.colorScheme.onSurface
                    )
                    if (!additive.code.isNullOrBlank()) {
                        Text(
                            text = additive.code,
                            style = MaterialTheme.typography.bodyMedium,
                            color = MaterialTheme.colorScheme.primary
                        )
                    }
                }
                StatusPill(
                    text = levelText,
                    containerColor = levelColor.copy(alpha = 0.16f),
                    contentColor = levelColor
                )
            }
            Spacer(modifier = Modifier.height(8.dp))
            Text(
                text = additive.purposeTr,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurface
            )
            if (additive.functionTr.isNotBlank()) {
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = additive.functionTr,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            if (additive.safetyNoteTr.isNotBlank()) {
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = additive.safetyNoteTr,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
            if (additive.typicalProducts.isNotEmpty()) {
                Spacer(modifier = Modifier.height(6.dp))
                Text(
                    text = "Yaygın kullanım: " + additive.typicalProducts.joinToString(", "),
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun WatchItemCard(item: IngredientWatchItem) {
    val tint = if (item.level == "info") MaterialTheme.colorScheme.primary else OrangeInk
    val icon = if (item.level == "info") Icons.Outlined.Info else Icons.Outlined.WarningAmber
    Surface(
        color = MaterialTheme.colorScheme.secondaryContainer,
        shape = RoundedCornerShape(10.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth()
    ) {
        Row(
            modifier = Modifier.padding(12.dp),
            horizontalArrangement = Arrangement.spacedBy(10.dp),
            verticalAlignment = Alignment.Top
        ) {
            Icon(
                imageVector = icon,
                contentDescription = null,
                tint = tint,
                modifier = Modifier.padding(top = 2.dp)
            )
            Column {
                Text(
                    text = item.titleTr,
                    style = MaterialTheme.typography.titleMedium,
                    color = MaterialTheme.colorScheme.onSurface
                )
                Text(
                    text = item.explanationTr,
                    style = MaterialTheme.typography.bodyMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }
        }
    }
}

@Composable
private fun ClaimRow(claim: NutritionClaimEvaluation) {
    val meets = claim.meetsCriteria
    val tint = if (meets) MaterialTheme.colorScheme.primary else OrangeInk
    Column(modifier = Modifier.padding(vertical = 6.dp)) {
        Row(
            modifier = Modifier.fillMaxWidth(),
            horizontalArrangement = Arrangement.SpaceBetween,
            verticalAlignment = Alignment.CenterVertically
        ) {
            Text(
                text = claim.labelTr,
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface,
                modifier = Modifier.weight(1f)
            )
            StatusPill(
                text = if (meets) "Karşılıyor" else "Karşılamıyor",
                containerColor = tint.copy(alpha = 0.16f),
                contentColor = tint
            )
        }
        Text(
            text = claim.basisNote,
            style = MaterialTheme.typography.bodyMedium,
            color = MaterialTheme.colorScheme.onSurfaceVariant
        )
    }
}

@Composable
private fun criterionStatusColor(status: String): Color = when (status) {
    "positive" -> MaterialTheme.colorScheme.primary
    "caution" -> OrangeInk
    else -> MaterialTheme.colorScheme.onSurfaceVariant
}

private fun fieldLabelTr(field: String): String = when (field) {
    "ingredients" -> "İçindekiler"
    "energy_kcal" -> "Enerji"
    "energy_kj" -> "Enerji (kJ)"
    "fat_g" -> "Yağ"
    "saturated_fat_g" -> "Doymuş yağ"
    "carbohydrate_g" -> "Karbonhidrat"
    "sugar_g" -> "Şeker"
    "fiber_g" -> "Lif"
    "protein_g" -> "Protein"
    "salt_g" -> "Tuz"
    "sodium_g" -> "Sodyum"
    else -> field
}
