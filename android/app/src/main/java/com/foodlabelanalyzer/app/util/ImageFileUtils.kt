package com.foodlabelanalyzer.app.util

import android.content.Context
import android.net.Uri
import java.io.File
import java.io.FileOutputStream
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
