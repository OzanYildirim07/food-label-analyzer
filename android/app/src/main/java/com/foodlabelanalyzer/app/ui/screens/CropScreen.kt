package com.foodlabelanalyzer.app.ui.screens

import android.graphics.Bitmap
import androidx.activity.compose.BackHandler
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.outlined.ArrowBack
import androidx.compose.material.icons.automirrored.outlined.RotateRight
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.Refresh
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableFloatStateOf
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.graphics.drawscope.Stroke
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.dp
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SecondaryActionButton
import com.foodlabelanalyzer.app.util.cropImageFile
import com.foodlabelanalyzer.app.util.decodeOrientedBitmap
import java.io.File
import kotlin.math.hypot
import kotlin.math.min
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

private enum class DragHandle {
    TOP_LEFT,
    TOP_RIGHT,
    BOTTOM_LEFT,
    BOTTOM_RIGHT,
    MOVE
}

private const val MIN_CROP_FRACTION = 0.12f

/**
 * Etiket fotoğrafını OCR'a göndermeden önce yalnızca metin alanını seçip
 * kırpmaya (ve gerekirse 90° döndürmeye) yarayan ekran.
 */
@Composable
fun CropScreen(
    sourceFile: File,
    onCropped: (File) -> Unit,
    onUseOriginal: () -> Unit,
    onBack: () -> Unit
) {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()

    var extraRotation by remember(sourceFile) { mutableIntStateOf(0) }
    var previewBitmap by remember(sourceFile) { mutableStateOf<Bitmap?>(null) }
    var isSaving by remember { mutableStateOf(false) }

    var leftFrac by remember(sourceFile) { mutableFloatStateOf(0.06f) }
    var topFrac by remember(sourceFile) { mutableFloatStateOf(0.15f) }
    var rightFrac by remember(sourceFile) { mutableFloatStateOf(0.94f) }
    var bottomFrac by remember(sourceFile) { mutableFloatStateOf(0.85f) }

    var containerSize by remember { mutableStateOf(IntSize.Zero) }
    var activeHandle by remember { mutableStateOf<DragHandle?>(null) }

    LaunchedEffect(sourceFile, extraRotation) {
        previewBitmap = withContext(Dispatchers.IO) {
            decodeOrientedBitmap(
                file = sourceFile,
                maxDimension = 1600,
                extraRotationDegrees = extraRotation
            )
        }
    }

    BackHandler(enabled = !isSaving, onBack = onBack)

    Scaffold(
        modifier = Modifier.fillMaxSize(),
        containerColor = Color.Black
    ) { innerPadding ->
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(innerPadding)
        ) {
            // Üst bar: geri, başlık, 90° döndür ve çerçeveyi sıfırla
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color.Black.copy(alpha = 0.85f))
                    .padding(horizontal = 8.dp, vertical = 6.dp),
                verticalAlignment = Alignment.CenterVertically
            ) {
                IconButton(onClick = onBack, enabled = !isSaving) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Outlined.ArrowBack,
                        contentDescription = "Geri",
                        tint = Color.White
                    )
                }
                Text(
                    text = "Etiketi Kırp",
                    style = MaterialTheme.typography.titleMedium,
                    color = Color.White,
                    modifier = Modifier.weight(1f)
                )
                IconButton(
                    onClick = {
                        extraRotation = (extraRotation + 90) % 360
                        leftFrac = 0.06f
                        topFrac = 0.15f
                        rightFrac = 0.94f
                        bottomFrac = 0.85f
                    },
                    enabled = !isSaving
                ) {
                    Icon(
                        imageVector = Icons.AutoMirrored.Outlined.RotateRight,
                        contentDescription = "90 derece döndür",
                        tint = Color.White
                    )
                }
                IconButton(
                    onClick = {
                        leftFrac = 0.0f
                        topFrac = 0.0f
                        rightFrac = 1.0f
                        bottomFrac = 1.0f
                    },
                    enabled = !isSaving
                ) {
                    Icon(
                        imageVector = Icons.Outlined.Refresh,
                        contentDescription = "Tümünü seç",
                        tint = Color.White
                    )
                }
            }

            Text(
                text = "Köşelerden sürükleyerek yalnızca etiket yazısını çerçeve içine alın.",
                style = MaterialTheme.typography.bodyMedium,
                color = Color.White.copy(alpha = 0.88f),
                modifier = Modifier
                    .fillMaxWidth()
                    .background(Color.Black.copy(alpha = 0.75f))
                    .padding(horizontal = 16.dp, vertical = 6.dp)
            )

            // Görüntü ve kırpma çerçevesi alanı
            Box(
                modifier = Modifier
                    .weight(1f)
                    .fillMaxWidth()
                    .onSizeChanged { containerSize = it },
                contentAlignment = Alignment.Center
            ) {
                val bmp = previewBitmap
                if (bmp == null) {
                    CircularProgressIndicator(color = Color.White)
                } else {
                    val imgBounds = remember(containerSize, bmp.width, bmp.height) {
                        computeFitBounds(containerSize, bmp.width, bmp.height)
                    }

                    Image(
                        bitmap = bmp.asImageBitmap(),
                        contentDescription = "Kırpılacak etiket fotoğrafı",
                        contentScale = ContentScale.Fit,
                        modifier = Modifier.fillMaxSize()
                    )

                    Canvas(
                        modifier = Modifier
                            .fillMaxSize()
                            .pointerInput(imgBounds) {
                                if (imgBounds.width <= 1f || imgBounds.height <= 1f) return@pointerInput
                                val handleRadiusPx = 42.dp.toPx()

                                detectDragGestures(
                                    onDragStart = { start ->
                                        val rectLeft = imgBounds.left + leftFrac * imgBounds.width
                                        val rectTop = imgBounds.top + topFrac * imgBounds.height
                                        val rectRight = imgBounds.left + rightFrac * imgBounds.width
                                        val rectBottom = imgBounds.top + bottomFrac * imgBounds.height

                                        val corners = listOf(
                                            DragHandle.TOP_LEFT to Offset(rectLeft, rectTop),
                                            DragHandle.TOP_RIGHT to Offset(rectRight, rectTop),
                                            DragHandle.BOTTOM_LEFT to Offset(rectLeft, rectBottom),
                                            DragHandle.BOTTOM_RIGHT to Offset(rectRight, rectBottom)
                                        )
                                        val nearest = corners.minBy { (_, pt) ->
                                            hypot(start.x - pt.x, start.y - pt.y)
                                        }
                                        val dist = hypot(
                                            start.x - nearest.second.x,
                                            start.y - nearest.second.y
                                        )
                                        activeHandle = when {
                                            dist <= handleRadiusPx -> nearest.first
                                            start.x in rectLeft..rectRight && start.y in rectTop..rectBottom ->
                                                DragHandle.MOVE
                                            else -> null
                                        }
                                    },
                                    onDragEnd = { activeHandle = null },
                                    onDragCancel = { activeHandle = null },
                                    onDrag = { change, dragAmount ->
                                        val handle = activeHandle ?: return@detectDragGestures
                                        change.consume()
                                        val dx = dragAmount.x / imgBounds.width
                                        val dy = dragAmount.y / imgBounds.height

                                        when (handle) {
                                            DragHandle.TOP_LEFT -> {
                                                leftFrac = (leftFrac + dx).coerceIn(
                                                    0f,
                                                    rightFrac - MIN_CROP_FRACTION
                                                )
                                                topFrac = (topFrac + dy).coerceIn(
                                                    0f,
                                                    bottomFrac - MIN_CROP_FRACTION
                                                )
                                            }
                                            DragHandle.TOP_RIGHT -> {
                                                rightFrac = (rightFrac + dx).coerceIn(
                                                    leftFrac + MIN_CROP_FRACTION,
                                                    1f
                                                )
                                                topFrac = (topFrac + dy).coerceIn(
                                                    0f,
                                                    bottomFrac - MIN_CROP_FRACTION
                                                )
                                            }
                                            DragHandle.BOTTOM_LEFT -> {
                                                leftFrac = (leftFrac + dx).coerceIn(
                                                    0f,
                                                    rightFrac - MIN_CROP_FRACTION
                                                )
                                                bottomFrac = (bottomFrac + dy).coerceIn(
                                                    topFrac + MIN_CROP_FRACTION,
                                                    1f
                                                )
                                            }
                                            DragHandle.BOTTOM_RIGHT -> {
                                                rightFrac = (rightFrac + dx).coerceIn(
                                                    leftFrac + MIN_CROP_FRACTION,
                                                    1f
                                                )
                                                bottomFrac = (bottomFrac + dy).coerceIn(
                                                    topFrac + MIN_CROP_FRACTION,
                                                    1f
                                                )
                                            }
                                            DragHandle.MOVE -> {
                                                val w = rightFrac - leftFrac
                                                val h = bottomFrac - topFrac
                                                val newLeft = (leftFrac + dx).coerceIn(0f, 1f - w)
                                                val newTop = (topFrac + dy).coerceIn(0f, 1f - h)
                                                leftFrac = newLeft
                                                rightFrac = newLeft + w
                                                topFrac = newTop
                                                bottomFrac = newTop + h
                                            }
                                        }
                                    }
                                )
                            }
                    ) {
                        if (imgBounds.width <= 1f || imgBounds.height <= 1f) return@Canvas

                        val l = imgBounds.left + leftFrac * imgBounds.width
                        val t = imgBounds.top + topFrac * imgBounds.height
                        val r = imgBounds.left + rightFrac * imgBounds.width
                        val b = imgBounds.top + bottomFrac * imgBounds.height
                        val scrim = Color.Black.copy(alpha = 0.58f)

                        // Seçim dışı alanları karart
                        drawRect(scrim, Offset(0f, 0f), Size(size.width, t.coerceAtLeast(0f)))
                        drawRect(
                            scrim,
                            Offset(0f, b),
                            Size(size.width, (size.height - b).coerceAtLeast(0f))
                        )
                        drawRect(
                            scrim,
                            Offset(0f, t),
                            Size(l.coerceAtLeast(0f), (b - t).coerceAtLeast(0f))
                        )
                        drawRect(
                            scrim,
                            Offset(r, t),
                            Size((size.width - r).coerceAtLeast(0f), (b - t).coerceAtLeast(0f))
                        )

                        // Çerçeve kenarlığı ve 3x3 kılavuz çizgileri
                        drawRect(
                            color = Color.White,
                            topLeft = Offset(l, t),
                            size = Size(r - l, b - t),
                            style = Stroke(width = 2.dp.toPx())
                        )
                        val thirdW = (r - l) / 3f
                        val thirdH = (b - t) / 3f
                        val gridColor = Color.White.copy(alpha = 0.35f)
                        for (i in 1..2) {
                            drawLine(
                                gridColor,
                                Offset(l + thirdW * i, t),
                                Offset(l + thirdW * i, b),
                                strokeWidth = 1.dp.toPx()
                            )
                            drawLine(
                                gridColor,
                                Offset(l, t + thirdH * i),
                                Offset(r, t + thirdH * i),
                                strokeWidth = 1.dp.toPx()
                            )
                        }

                        // 4 köşe tutamacı
                        val accent = Color(0xFFA8C3A0)
                        val dotRadius = 9.dp.toPx()
                        listOf(
                            Offset(l, t),
                            Offset(r, t),
                            Offset(l, b),
                            Offset(r, b)
                        ).forEach { pt ->
                            drawCircle(color = accent, radius = dotRadius, center = pt)
                            drawCircle(
                                color = Color.White,
                                radius = dotRadius,
                                center = pt,
                                style = Stroke(width = 2.dp.toPx())
                            )
                        }
                    }
                }
            }

            // Alt aksiyon butonları
            Column(
                modifier = Modifier
                    .fillMaxWidth()
                    .background(MaterialTheme.colorScheme.background)
                    .padding(horizontal = 20.dp, vertical = 14.dp),
                verticalArrangement = Arrangement.spacedBy(10.dp)
            ) {
                PrimaryActionButton(
                    text = if (isSaving) "Kırpılıyor..." else "Kırp ve Kullan",
                    onClick = {
                        if (isSaving) return@PrimaryActionButton
                        isSaving = true
                        scope.launch {
                            val result = cropImageFile(
                                context = context,
                                source = sourceFile,
                                leftFrac = leftFrac,
                                topFrac = topFrac,
                                rightFrac = rightFrac,
                                bottomFrac = bottomFrac,
                                extraRotationDegrees = extraRotation
                            )
                            isSaving = false
                            if (result != null) {
                                onCropped(result)
                            } else {
                                onUseOriginal()
                            }
                        }
                    },
                    enabled = !isSaving && previewBitmap != null,
                    icon = Icons.Outlined.Check
                )
                SecondaryActionButton(
                    text = "Kırpmadan Kullan",
                    onClick = onUseOriginal,
                    enabled = !isSaving,
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(2.dp))
            }
        }
    }
}

private data class FitBounds(
    val left: Float,
    val top: Float,
    val width: Float,
    val height: Float
)

private fun computeFitBounds(container: IntSize, imgW: Int, imgH: Int): FitBounds {
    if (container.width <= 0 || container.height <= 0 || imgW <= 0 || imgH <= 0) {
        return FitBounds(0f, 0f, 0f, 0f)
    }
    val scale = min(container.width.toFloat() / imgW, container.height.toFloat() / imgH)
    val drawnW = imgW * scale
    val drawnH = imgH * scale
    val left = (container.width - drawnW) / 2f
    val top = (container.height - drawnH) / 2f
    return FitBounds(left, top, drawnW, drawnH)
}
