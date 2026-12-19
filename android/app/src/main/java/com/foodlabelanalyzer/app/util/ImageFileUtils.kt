package com.foodlabelanalyzer.app.util

import android.content.Context
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Matrix
import android.media.ExifInterface
import android.net.Uri
import java.io.File
import java.io.FileOutputStream
import kotlin.math.max
import kotlin.math.roundToInt
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext

/**
 * Galeriden seçilen içerik URI'sini multipart yüklemeye uygun geçici bir dosyaya kopyalar.
 * URI izni geçici olduğu için seçimden hemen sonra kopyalama yapılır.
 */
suspend fun copyImageUriToCache(context: Context, uri: Uri, prefix: String): File? =
    withContext(Dispatchers.IO) {
        var destination: File? = null
        try {
            val mimeType = context.contentResolver.getType(uri).orEmpty().lowercase()
            val extension = when {
                mimeType.contains("png") -> ".png"
                mimeType.contains("webp") -> ".webp"
                mimeType.contains("bmp") -> ".bmp"
                else -> ".jpg"
            }
            destination = File.createTempFile(prefix, extension, context.cacheDir)
            val input = context.contentResolver.openInputStream(uri)
            if (input == null) {
                destination.delete()
                return@withContext null
            }
            input.use { source ->
                FileOutputStream(destination).use { target ->
                    source.copyTo(target)
                }
            }
            if (destination.length() <= 0L) {
                destination.delete()
                null
            } else {
                destination
            }
        } catch (_: Exception) {
            destination?.delete()
            null
        }
    }

/** Görselin EXIF yön bilgisini okuyup derece cinsinden döndürme açısını verir. */
private fun readExifRotationDegrees(file: File): Int = runCatching {
    when (
        ExifInterface(file.absolutePath).getAttributeInt(
            ExifInterface.TAG_ORIENTATION,
            ExifInterface.ORIENTATION_NORMAL
        )
    ) {
        ExifInterface.ORIENTATION_ROTATE_90 -> 90
        ExifInterface.ORIENTATION_ROTATE_180 -> 180
        ExifInterface.ORIENTATION_ROTATE_270 -> 270
        else -> 0
    }
}.getOrDefault(0)

/**
 * Görseli EXIF yönünü ve isteğe bağlı ek kullanıcı döndürmesini uygulayarak
 * bellek dostu biçimde Bitmap olarak çözer.
 */
fun decodeOrientedBitmap(
    file: File,
    maxDimension: Int = 2048,
    extraRotationDegrees: Int = 0
): Bitmap? {
    val bounds = BitmapFactory.Options().apply { inJustDecodeBounds = true }
    BitmapFactory.decodeFile(file.absolutePath, bounds)
    if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null

    var sampleSize = 1
    val longest = max(bounds.outWidth, bounds.outHeight)
    while (longest / (sampleSize * 2) >= maxDimension) {
        sampleSize *= 2
    }

    val decoded = BitmapFactory.decodeFile(
        file.absolutePath,
        BitmapFactory.Options().apply { inSampleSize = sampleSize }
    ) ?: return null

    val totalRotation = (readExifRotationDegrees(file) + extraRotationDegrees) % 360
    if (totalRotation == 0) return decoded

    val matrix = Matrix().apply { postRotate(totalRotation.toFloat()) }
    val rotated = Bitmap.createBitmap(
        decoded,
        0,
        0,
        decoded.width,
        decoded.height,
        matrix,
        true
    )
    if (rotated !== decoded) {
        decoded.recycle()
    }
    return rotated
}

/**
 * Seçilen normalize kırpma dikdörtgenini (0..1 aralığı) yüksek kalitede kırparak
 * yeni bir JPEG önbellek dosyasına kaydeder.
 */
suspend fun cropImageFile(
    context: Context,
    source: File,
    leftFrac: Float,
    topFrac: Float,
    rightFrac: Float,
    bottomFrac: Float,
    extraRotationDegrees: Int = 0
): File? = withContext(Dispatchers.IO) {
    val bitmap = decodeOrientedBitmap(
        file = source,
        maxDimension = 3072,
        extraRotationDegrees = extraRotationDegrees
    ) ?: return@withContext null

    var cropped: Bitmap? = null
    var output: File? = null
    try {
        val x = (leftFrac.coerceIn(0f, 0.95f) * bitmap.width).roundToInt()
            .coerceIn(0, bitmap.width - 1)
        val y = (topFrac.coerceIn(0f, 0.95f) * bitmap.height).roundToInt()
            .coerceIn(0, bitmap.height - 1)
        val right = (rightFrac.coerceIn(0.05f, 1f) * bitmap.width).roundToInt()
            .coerceIn(x + 1, bitmap.width)
        val bottom = (bottomFrac.coerceIn(0.05f, 1f) * bitmap.height).roundToInt()
            .coerceIn(y + 1, bitmap.height)

        val width = (right - x).coerceAtLeast(1)
        val height = (bottom - y).coerceAtLeast(1)
        cropped = Bitmap.createBitmap(bitmap, x, y, width, height)

        output = File.createTempFile("label_cropped_", ".jpg", context.cacheDir)
        FileOutputStream(output).use { stream ->
            cropped.compress(Bitmap.CompressFormat.JPEG, 95, stream)
        }
        output
    } catch (_: Exception) {
        output?.delete()
        null
    } finally {
        if (cropped != null && cropped !== bitmap) {
            cropped.recycle()
        }
        bitmap.recycle()
    }
}
