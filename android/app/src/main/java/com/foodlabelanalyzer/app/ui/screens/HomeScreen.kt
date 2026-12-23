package com.foodlabelanalyzer.app.ui.screens

import androidx.compose.foundation.BorderStroke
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
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.BookmarkBorder
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material.icons.outlined.DocumentScanner
import androidx.compose.material.icons.outlined.Edit
import androidx.compose.material.icons.outlined.PersonOutline
import androidx.compose.material.icons.outlined.SwapHoriz
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.foodlabelanalyzer.app.config.BrandConfig
import com.foodlabelanalyzer.app.data.local.ProfileOptions
import com.foodlabelanalyzer.app.data.local.SavedProduct
import com.foodlabelanalyzer.app.data.local.UserProfile
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SectionHeading
import com.foodlabelanalyzer.app.ui.theme.DangerRed
import com.foodlabelanalyzer.app.ui.theme.OrangeInk
import com.foodlabelanalyzer.app.ui.theme.SoftDangerSurface
import com.foodlabelanalyzer.app.ui.theme.SoftOrangeSurface
import com.foodlabelanalyzer.app.ui.theme.SoftSageSurface
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

@OptIn(ExperimentalLayoutApi::class)
@Composable
fun HomeScreen(
    activeProfile: UserProfile?,
    savedProducts: List<SavedProduct>,
    onStartScan: () -> Unit,
    onSwitchProfile: () -> Unit,
    onEditActiveProfile: (UserProfile) -> Unit,
    onOpenSavedProduct: (SavedProduct) -> Unit,
    onDeleteSavedProduct: (String) -> Unit
) {
    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
                .verticalScroll(rememberScrollState())
                .padding(horizontal = 24.dp, vertical = 24.dp)
        ) {
            // Üst satır: marka adı + tek dokunuşla profil değiştirme butonu
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                Text(
                    text = BrandConfig.APP_NAME,
                    style = MaterialTheme.typography.titleLarge.copy(fontWeight = FontWeight.Bold),
                    color = MaterialTheme.colorScheme.primary
                )

                Surface(
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    shape = RoundedCornerShape(999.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                    modifier = Modifier
                        .clip(RoundedCornerShape(999.dp))
                        .clickable(onClick = onSwitchProfile)
                ) {
                    Row(
                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 6.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        if (activeProfile != null) {
                            Box(
                                modifier = Modifier
                                    .size(24.dp)
                                    .clip(CircleShape)
                                    .background(ProfileOptions.avatarColor(activeProfile.avatarColorIndex)),
                                contentAlignment = Alignment.Center
                            ) {
                                Text(
                                    text = activeProfile.initials(),
                                    style = MaterialTheme.typography.labelSmall.copy(
                                        fontWeight = FontWeight.Bold,
                                        fontSize = 11.sp
                                    ),
                                    color = Color.White
                                )
                            }
                            Spacer(modifier = Modifier.width(6.dp))
                            Text(
                                text = "Değiştir",
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.onSurface
                            )
                            Spacer(modifier = Modifier.width(2.dp))
                            Icon(
                                imageVector = Icons.Outlined.SwapHoriz,
                                contentDescription = "Profil değiştir",
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(16.dp)
                            )
                        } else {
                            Icon(
                                imageVector = Icons.Outlined.PersonOutline,
                                contentDescription = "Profil seç",
                                tint = MaterialTheme.colorScheme.primary,
                                modifier = Modifier.size(18.dp)
                            )
                            Spacer(modifier = Modifier.width(4.dp))
                            Text(
                                text = "Profil Seç",
                                style = MaterialTheme.typography.labelMedium,
                                color = MaterialTheme.colorScheme.primary
                            )
                        }
                    }
                }
            }

            Spacer(modifier = Modifier.height(16.dp))

            if (activeProfile != null) {
                Text(
                    text = "Merhaba ${activeProfile.firstName()}!",
                    style = MaterialTheme.typography.headlineMedium.copy(fontWeight = FontWeight.Bold),
                    color = MaterialTheme.colorScheme.onSurface
                )
                Spacer(modifier = Modifier.height(4.dp))
                Text(
                    text = "Bugün ne yiyoruz? Taradığın ürünleri senin profiline göre değerlendirelim.",
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )

                Spacer(modifier = Modifier.height(14.dp))
                Surface(
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                    modifier = Modifier
                        .fillMaxWidth()
                        .clip(RoundedCornerShape(14.dp))
                        .clickable { onEditActiveProfile(activeProfile) }
                ) {
                    Column(modifier = Modifier.padding(14.dp)) {
                        Row(
                            modifier = Modifier.fillMaxWidth(),
                            horizontalArrangement = Arrangement.SpaceBetween,
                            verticalAlignment = Alignment.CenterVertically
                        ) {
                            Text(
                                text = "Aktif profilin" + (activeProfile.age?.let { " • $it yaş" } ?: ""),
                                style = MaterialTheme.typography.labelLarge,
                                color = MaterialTheme.colorScheme.primary
                            )
                            Icon(
                                imageVector = Icons.Outlined.Edit,
                                contentDescription = "Profili düzenle",
                                tint = MaterialTheme.colorScheme.onSurfaceVariant,
                                modifier = Modifier.size(18.dp)
                            )
                        }
                        Spacer(modifier = Modifier.height(8.dp))
                        FlowRow(
                            horizontalArrangement = Arrangement.spacedBy(6.dp),
                            verticalArrangement = Arrangement.spacedBy(6.dp)
                        ) {
                            activeProfile.summaryTags(maxItems = 5).forEach { tag ->
                                Surface(
                                    color = MaterialTheme.colorScheme.surface,
                                    shape = RoundedCornerShape(999.dp),
                                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)
                                ) {
                                    Text(
                                        text = tag,
                                        style = MaterialTheme.typography.labelMedium,
                                        color = MaterialTheme.colorScheme.onSurface,
                                        modifier = Modifier.padding(horizontal = 10.dp, vertical = 4.dp)
                                    )
                                }
                            }
                        }
                    }
                }
            } else {
                Text(
                    text = BrandConfig.APP_SUBTITLE,
                    style = MaterialTheme.typography.bodyLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
            }

            Spacer(modifier = Modifier.height(18.dp))
            PrimaryActionButton(
                text = "Etiket Tara",
                onClick = onStartScan,
                icon = Icons.Outlined.DocumentScanner
            )

            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.SpaceBetween,
                verticalAlignment = Alignment.CenterVertically
            ) {
                SectionHeading(
                    text = if (activeProfile != null) "${activeProfile.firstName()} — Ürünlerim" else "Ürünlerim",
                    icon = Icons.Outlined.BookmarkBorder,
                    modifier = Modifier.weight(1f)
                )
                if (savedProducts.isNotEmpty()) {
                    Text(
                        text = "${savedProducts.size} ürün",
                        style = MaterialTheme.typography.labelMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(top = 12.dp)
                    )
                }
            }

            if (savedProducts.isEmpty()) {
                Surface(
                    color = MaterialTheme.colorScheme.secondaryContainer,
                    shape = RoundedCornerShape(14.dp),
                    border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(
                        text = "Henüz kayıtlı ürün yok. Bir ürünü analiz ettikten sonra 'Kaydet' diyerek puanlı listeni burada tutabilirsin.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        modifier = Modifier.padding(14.dp)
                    )
                }
            } else {
                Column(verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    savedProducts.forEach { product ->
                        SavedProductRowCard(
                            product = product,
                            onClick = { onOpenSavedProduct(product) },
                            onDelete = { onDeleteSavedProduct(product.id) }
                        )
                    }
                }
            }

            Spacer(modifier = Modifier.height(12.dp))
            SectionHeading(text = "Nasıl çalışır?")
            HomeStepRow(
                step = "1",
                title = "Fotoğraf çek veya galeriden seç",
                description = "İçindekiler listesini, istersen ayrıca besin değerleri tablosunu fotoğrafla."
            )
            HomeStepRow(
                step = "2",
                title = "Okunan içerikleri kontrol et",
                description = "Okunan içerikleri ve besin değerlerini incele, gerekirse düzelt ve kategoriyi seç."
            )
            HomeStepRow(
                step = "3",
                title = "Kişisel analiz raporunu gör",
                description = "Kategoriye özel puanı, katkı maddelerini ve profiline özel uygunluk uyarılarını incele."
            )

            Spacer(modifier = Modifier.height(14.dp))
            Text(
                text = "Bu uygulama bilgilendirme amaçlıdır; tıbbi tanı veya kişiye özel sağlık hükmü vermez.",
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun HomeStepRow(
    step: String,
    title: String,
    description: String
) {
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .padding(vertical = 8.dp),
        horizontalArrangement = Arrangement.spacedBy(12.dp),
        verticalAlignment = Alignment.Top
    ) {
        Box(
            modifier = Modifier
                .size(30.dp)
                .background(MaterialTheme.colorScheme.primary, CircleShape),
            contentAlignment = Alignment.Center
        ) {
            Text(
                text = step,
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onPrimary
            )
        }
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                text = title,
                style = MaterialTheme.typography.titleMedium,
                color = MaterialTheme.colorScheme.onSurface
            )
            Text(
                text = description,
                style = MaterialTheme.typography.bodyMedium,
                color = MaterialTheme.colorScheme.onSurfaceVariant
            )
        }
    }
}

@Composable
private fun SavedProductRowCard(
    product: SavedProduct,
    onClick: () -> Unit,
    onDelete: () -> Unit
) {
    val analysis = product.analysisResponse.analysis
    val score = analysis.overallScore
    val isPartial = analysis.scoreStatus == "partial"

    val (scoreBg, scoreFg) = when {
        score == null -> MaterialTheme.colorScheme.surfaceVariant to MaterialTheme.colorScheme.onSurfaceVariant
        score >= 75 -> SoftSageSurface to MaterialTheme.colorScheme.primary
        score >= 50 -> SoftOrangeSurface to OrangeInk
        else -> SoftDangerSurface to DangerRed
    }

    val dateLabel = remember(product.savedAtMillis) {
        SimpleDateFormat("d MMM HH:mm", Locale("tr", "TR")).format(Date(product.savedAtMillis))
    }

    val personalVerdictBadge: Pair<String, Pair<Color, Color>>? = when (analysis.personalEvaluation?.overallVerdict) {
        "suitable" -> "Uyumlu" to (SoftSageSurface to MaterialTheme.colorScheme.primary)
        "caution" -> "Dikkatli" to (SoftOrangeSurface to OrangeInk)
        "not_suitable" -> "Uygun Değil" to (SoftDangerSurface to DangerRed)
        else -> null
    }

    Surface(
        color = MaterialTheme.colorScheme.surface,
        shape = RoundedCornerShape(14.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier
            .fillMaxWidth()
            .clip(RoundedCornerShape(14.dp))
            .clickable(onClick = onClick)
    ) {
        Row(
            modifier = Modifier
                .fillMaxWidth()
                .padding(horizontal = 12.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(12.dp)
        ) {
            // Doğrudan görünür puan kutusu
            Surface(
                color = scoreBg,
                shape = RoundedCornerShape(12.dp),
                border = BorderStroke(1.dp, scoreFg.copy(alpha = 0.35f)),
                modifier = Modifier.size(width = 58.dp, height = 58.dp)
            ) {
                Column(
                    modifier = Modifier.fillMaxSize(),
                    verticalArrangement = Arrangement.Center,
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Text(
                        text = score?.toString() ?: "—",
                        style = MaterialTheme.typography.titleLarge.copy(
                            fontWeight = FontWeight.Bold,
                            fontSize = 22.sp,
                            lineHeight = 24.sp
                        ),
                        color = scoreFg
                    )
                    Text(
                        text = if (score != null) (if (isPartial) "Ön" else "/100") else "Veri yok",
                        style = MaterialTheme.typography.labelSmall.copy(fontSize = 10.sp),
                        color = scoreFg.copy(alpha = 0.85f)
                    )
                }
            }

            Column(
                modifier = Modifier.weight(1f),
                verticalArrangement = Arrangement.spacedBy(3.dp)
            ) {
                Text(
                    text = product.name,
                    style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.SemiBold),
                    color = MaterialTheme.colorScheme.onSurface,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                Text(
                    text = listOfNotNull(
                        analysis.categoryNameTr ?: "Genel",
                        dateLabel
                    ).joinToString(" • "),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    maxLines = 1,
                    overflow = TextOverflow.Ellipsis
                )
                personalVerdictBadge?.let { (label, colors) ->
                    Surface(
                        color = colors.first,
                        shape = RoundedCornerShape(999.dp)
                    ) {
                        Text(
                            text = label,
                            style = MaterialTheme.typography.labelSmall.copy(fontWeight = FontWeight.SemiBold),
                            color = colors.second,
                            modifier = Modifier.padding(horizontal = 8.dp, vertical = 2.dp)
                        )
                    }
                }
            }

            IconButton(
                onClick = onDelete,
                modifier = Modifier.size(36.dp)
            ) {
                Icon(
                    imageVector = Icons.Outlined.DeleteOutline,
                    contentDescription = "${product.name} sil",
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.size(20.dp)
                )
            }
        }
    }
}
