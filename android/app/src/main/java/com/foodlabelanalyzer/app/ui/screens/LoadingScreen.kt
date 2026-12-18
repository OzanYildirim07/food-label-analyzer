package com.foodlabelanalyzer.app.ui.screens

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.ErrorOutline
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import com.foodlabelanalyzer.app.ui.AppViewModel
import com.foodlabelanalyzer.app.ui.components.AppHeader
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SecondaryActionButton

/** OCR veya analiz isteği sürerken gösterilen yükleniyor / hata ekranı. */
@Composable
fun LoadingScreen(
    mode: String,
    viewModel: AppViewModel,
    onOcrReady: () -> Unit,
    onAnalysisReady: () -> Unit,
    onBack: () -> Unit
) {
    val state = viewModel.uiState
    val isOcrMode = mode == "ocr"
    var navigated by rememberSaveable { mutableStateOf(false) }

    val title = if (isOcrMode) "Etiket okunuyor..." else "Analiz hazırlanıyor..."
    val description = if (isOcrMode) {
        "Görsel iyileştirme (OpenCV) ve OCR çalışıyor. İki fotoğrafta bu işlem birkaç dakika sürebilir, lütfen bekleyin."
    } else {
        "Kategori kuralları, besin değerleri ve katkı maddeleri değerlendiriliyor."
    }

    var elapsedSeconds by rememberSaveable { mutableStateOf(0) }
    LaunchedEffect(isOcrMode, state.isLoading) {
        if (isOcrMode && state.isLoading) {
            elapsedSeconds = 0
            while (true) {
                kotlinx.coroutines.delay(1_000)
                elapsedSeconds += 1
            }
        }
    }

    val handleBack = {
        viewModel.cancelOperation()
        onBack()
    }
    BackHandler(onBack = handleBack)

    LaunchedEffect(
        state.isLoading,
        state.errorMessage,
        state.ocrDraft,
        state.analysisResponse
    ) {
        if (!navigated && !state.isLoading && state.errorMessage == null) {
            if (isOcrMode && state.ocrDraft != null) {
                navigated = true
                onOcrReady()
            } else if (!isOcrMode && state.analysisResponse != null) {
                navigated = true
                onAnalysisReady()
            }
        }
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
            AppHeader(title = if (isOcrMode) "Metin Çıkarılıyor" else "Analiz", onBack = handleBack)
            Column(
                modifier = Modifier
                    .fillMaxSize()
                    .padding(horizontal = 28.dp),
                verticalArrangement = Arrangement.Center,
                horizontalAlignment = Alignment.CenterHorizontally
            ) {
                if (state.isLoading) {
                    CircularProgressIndicator(
                        color = MaterialTheme.colorScheme.primary,
                        strokeWidth = 4.dp,
                        modifier = Modifier.size(56.dp)
                    )
                    Spacer(modifier = Modifier.height(24.dp))
                    Text(
                        text = title,
                        style = MaterialTheme.typography.titleLarge,
                        color = MaterialTheme.colorScheme.primary,
                        textAlign = TextAlign.Center
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = description,
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center
                    )
                    if (isOcrMode) {
                        Spacer(modifier = Modifier.height(10.dp))
                        Text(
                            text = "Geçen süre: ${elapsedSeconds} sn",
                            style = MaterialTheme.typography.labelLarge,
                            color = MaterialTheme.colorScheme.primary,
                            textAlign = TextAlign.Center
                        )
                    }
                } else if (state.errorMessage != null) {
                    Icon(
                        imageVector = Icons.Outlined.ErrorOutline,
                        contentDescription = null,
                        tint = MaterialTheme.colorScheme.tertiary,
                        modifier = Modifier.size(48.dp)
                    )
                    Spacer(modifier = Modifier.height(16.dp))
                    Text(
                        text = "İşlem tamamlanamadı",
                        style = MaterialTheme.typography.titleLarge,
                        color = MaterialTheme.colorScheme.primary,
                        textAlign = TextAlign.Center
                    )
                    Spacer(modifier = Modifier.height(8.dp))
                    Text(
                        text = state.errorMessage.orEmpty(),
                        style = MaterialTheme.typography.bodyMedium,
                        color = MaterialTheme.colorScheme.onSurfaceVariant,
                        textAlign = TextAlign.Center
                    )
                    Spacer(modifier = Modifier.height(24.dp))
                    PrimaryActionButton(
                        text = "Tekrar Dene",
                        onClick = { viewModel.retryOperation() }
                    )
                    Spacer(modifier = Modifier.height(10.dp))
                    SecondaryActionButton(
                        text = "Geri Dön",
                        onClick = handleBack,
                        modifier = Modifier.fillMaxWidth()
                    )
                }
            }
        }
    }
}
