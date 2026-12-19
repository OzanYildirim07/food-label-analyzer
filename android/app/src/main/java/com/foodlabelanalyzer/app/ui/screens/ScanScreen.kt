package com.foodlabelanalyzer.app.ui.screens

import androidx.activity.compose.BackHandler
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Crop
import androidx.compose.material.icons.outlined.Delete
import androidx.compose.material.icons.outlined.DocumentScanner
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material.icons.outlined.PhotoCamera
import androidx.compose.material.icons.outlined.PhotoLibrary
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.foodlabelanalyzer.app.ui.AppViewModel
import com.foodlabelanalyzer.app.ui.ImageSlot
import com.foodlabelanalyzer.app.ui.components.AppHeader
import com.foodlabelanalyzer.app.ui.components.FileImagePreview
import com.foodlabelanalyzer.app.ui.components.InfoBanner
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SecondaryActionButton
import com.foodlabelanalyzer.app.ui.theme.OrangeInk
import com.foodlabelanalyzer.app.util.copyImageUriToCache
import java.io.File
import kotlinx.coroutines.launch

private const val MAX_UPLOAD_BYTES = 10L * 1024L * 1024L

/**
 * Etiket fotoğraflarının kamera veya galeriden seçildiği ekran.
 * İçindekiler ve (opsiyonel) besin değerleri için iki ayrı alan sunar.
 */
@Composable
fun ScanScreen(
    viewModel: AppViewModel,
    onOpenCamera: (ImageSlot) -> Unit,
    onOpenCrop: (ImageSlot) -> Unit,
    onExtract: () -> Unit,
    onBack: () -> Unit
) {
    val state = viewModel.uiState
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var pendingGallerySlot by remember { mutableStateOf<ImageSlot?>(null) }

    val galleryLauncher = rememberLauncherForActivityResult(
        contract = ActivityResultContracts.GetContent()
    ) { uri ->
        val targetSlot = pendingGallerySlot
        pendingGallerySlot = null
        if (uri == null || targetSlot == null) return@rememberLauncherForActivityResult
        scope.launch {
            val copied = copyImageUriToCache(
                context = context,
                uri = uri,
                prefix = "label_${targetSlot.name.lowercase()}_"
            )
            if (copied == null) {
                viewModel.showLocalError("Seçilen görsel okunamadı. Lütfen başka bir fotoğraf deneyin.")
            } else if (copied.length() > MAX_UPLOAD_BYTES) {
                copied.delete()
                viewModel.showLocalError("Seçilen görsel 10 MB sınırından büyük. Daha düşük çözünürlüklü bir fotoğraf seçin.")
            } else {
                viewModel.setImage(targetSlot, copied)
                onOpenCrop(targetSlot)
            }
        }
    }

    val pickFromGallery = { slot: ImageSlot ->
        pendingGallerySlot = slot
        galleryLauncher.launch("image/*")
    }

    BackHandler(onBack = onBack)

    val hasAnyImage = state.ingredientsImage != null || state.nutritionImage != null

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = MaterialTheme.colorScheme.background
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            AppHeader(title = "Etiket Tara", onBack = onBack)
            Column(
                modifier = Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp)
            ) {
                InfoBanner(
                    message = "Etiketteki yazıların net göründüğü, ışığın yeterli olduğu bir fotoğraf çekin. Tek fotoğrafta hem içindekiler hem besin tablosu varsa yalnızca bir alanı doldurmanız yeterlidir.",
                    modifier = Modifier.padding(top = 8.dp)
                )

                Spacer(modifier = Modifier.height(16.dp))

                ImageSlotCard(
                    title = "İçindekiler Listesi",
                    description = "Ürünün içindekiler bölümünün fotoğrafı",
                    image = state.ingredientsImage,
                    onCamera = { onOpenCamera(ImageSlot.INGREDIENTS) },
                    onGallery = { pickFromGallery(ImageSlot.INGREDIENTS) },
                    onCrop = { onOpenCrop(ImageSlot.INGREDIENTS) },
                    onRemove = { viewModel.removeImage(ImageSlot.INGREDIENTS) }
                )

                Spacer(modifier = Modifier.height(14.dp))

                ImageSlotCard(
                    title = "Besin Değerleri Tablosu (Opsiyonel)",
                    description = "Enerji, yağ, şeker, tuz gibi değerlerin tablosu",
                    image = state.nutritionImage,
                    onCamera = { onOpenCamera(ImageSlot.NUTRITION) },
                    onGallery = { pickFromGallery(ImageSlot.NUTRITION) },
                    onCrop = { onOpenCrop(ImageSlot.NUTRITION) },
                    onRemove = { viewModel.removeImage(ImageSlot.NUTRITION) }
                )

                state.errorMessage?.let { message ->
                    Spacer(modifier = Modifier.height(14.dp))
                    InfoBanner(
                        message = message,
                        icon = Icons.Outlined.ErrorOutline,
                        containerColor = MaterialTheme.colorScheme.tertiaryContainer,
                        contentColor = MaterialTheme.colorScheme.onTertiaryContainer,
                        iconTint = OrangeInk
                    )
                }

                Spacer(modifier = Modifier.height(24.dp))
                PrimaryActionButton(
                    text = "Metni Çıkar",
                    onClick = {
                        if (!hasAnyImage) {
                            viewModel.showLocalError("En az bir etiket fotoğrafı seçmelisiniz.")
                        } else {
                            viewModel.extractOcr()
                            onExtract()
                        }
                    },
                    enabled = hasAnyImage,
                    icon = Icons.Outlined.DocumentScanner
                )
                if (!hasAnyImage) {
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = "Devam etmek için en az bir fotoğraf ekleyin.",
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant
                    )
                }
                Spacer(modifier = Modifier.height(24.dp))
            }
        }
    }
}

@Composable
private fun ImageSlotCard(
    title: String,
    description: String,
    image: File?,
    onCamera: () -> Unit,
    onGallery: () -> Unit,
    onCrop: () -> Unit,
    onRemove: () -> Unit
) {
    Surface(
        color = MaterialTheme.colorScheme.secondaryContainer,
        shape = RoundedCornerShape(12.dp),
        border = BorderStroke(1.dp, MaterialTheme.colorScheme.outline),
        modifier = Modifier.fillMaxWidth()
    ) {
        Column(modifier = Modifier.padding(14.dp)) {
            Row(
                modifier = Modifier.fillMaxWidth(),
                verticalAlignment = Alignment.CenterVertically
            ) {
                Column(modifier = Modifier.weight(1f)) {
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
                if (image != null) {
                    IconButton(onClick = onCrop) {
                        Icon(
                            imageVector = Icons.Outlined.Crop,
                            contentDescription = "Fotoğrafı kırp",
                            tint = MaterialTheme.colorScheme.primary
                        )
                    }
                    IconButton(onClick = onRemove) {
                        Icon(
                            imageVector = Icons.Outlined.Delete,
                            contentDescription = "Fotoğrafı kaldır",
                            tint = OrangeInk
                        )
                    }
                }
            }

            if (image != null) {
                Spacer(modifier = Modifier.height(10.dp))
                FileImagePreview(
                    file = image,
                    contentDescription = title,
                    modifier = Modifier
                        .fillMaxWidth()
                        .height(160.dp)
                        .clip(RoundedCornerShape(10.dp))
                )
            }

            Spacer(modifier = Modifier.height(12.dp))
            Row(
                modifier = Modifier.fillMaxWidth(),
                horizontalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                SecondaryActionButton(
                    text = if (image == null) "Kamera" else "Yeniden Çek",
                    onClick = onCamera,
                    icon = Icons.Outlined.PhotoCamera,
                    modifier = Modifier.weight(1f)
                )
                SecondaryActionButton(
                    text = if (image == null) "Galeri" else "Değiştir",
                    onClick = onGallery,
                    icon = Icons.Outlined.PhotoLibrary,
                    modifier = Modifier.weight(1f)
                )
            }
        }
    }
}
