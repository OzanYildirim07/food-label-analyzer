package com.foodlabelanalyzer.app.data.remote

import com.foodlabelanalyzer.app.BuildConfig
import com.jakewharton.retrofit2.converter.kotlinx.serialization.asConverterFactory
import java.io.File
import java.io.IOException
import java.net.SocketTimeoutException
import java.util.concurrent.TimeUnit
import kotlinx.serialization.json.Json
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.MediaType.Companion.toMediaTypeOrNull
import okhttp3.MultipartBody
import okhttp3.OkHttpClient
import okhttp3.RequestBody.Companion.asRequestBody
import okhttp3.RequestBody.Companion.toRequestBody
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.HttpException
import retrofit2.Retrofit

/** Backend ile JSON ve görsel dosya iletişimini yöneten istemci. */
object ApiClient {

    val json: Json = Json {
        ignoreUnknownKeys = true
        isLenient = true
        coerceInputValues = true
        encodeDefaults = true
    }

    private val okHttpClient: OkHttpClient = OkHttpClient.Builder()
        .connectTimeout(15, TimeUnit.SECONDS)
        .writeTimeout(60, TimeUnit.SECONDS)
        // OCR işlemi CPU üzerinde (özellikle iki fotoğrafta) dakikalar sürebilir.
        .readTimeout(600, TimeUnit.SECONDS)
        .addInterceptor(
            HttpLoggingInterceptor().apply {
                level = if (BuildConfig.DEBUG) {
                    HttpLoggingInterceptor.Level.BASIC
                } else {
                    HttpLoggingInterceptor.Level.NONE
                }
            }
        )
        .build()

    private val retrofit: Retrofit = Retrofit.Builder()
        .baseUrl(normalizeBaseUrl(BuildConfig.API_BASE_URL))
        .client(okHttpClient)
        .addConverterFactory(json.asConverterFactory("application/json".toMediaType()))
        .build()

    val api: FoodLabelApi by lazy { retrofit.create(FoodLabelApi::class.java) }

    private fun normalizeBaseUrl(url: String): String {
        val trimmed = url.trim()
        return if (trimmed.endsWith("/")) trimmed else "$trimmed/"
    }
}

/** Görsel dosyasını multipart alanına uygun biçime dönüştürür. */
fun buildImagePart(fieldName: String, file: File): MultipartBody.Part {
    val extension = file.extension.lowercase()
    val mediaType = when (extension) {
        "png" -> "image/png"
        "webp" -> "image/webp"
        "bmp" -> "image/bmp"
        else -> "image/jpeg"
    }.toMediaTypeOrNull()

    val body = file.asRequestBody(mediaType)
    return MultipartBody.Part.createFormData(fieldName, file.name, body)
}

/** Opsiyonel kategori form alanı için RequestBody üretir. */
fun buildCategoryPart(categoryId: String?): okhttp3.RequestBody? {
    val value = categoryId?.trim().orEmpty()
    if (value.isEmpty()) return null
    return value.toRequestBody("text/plain".toMediaType())
}

/** Ağ, HTTP ve beklenmeyen hataları kullanıcıya gösterilecek Türkçe mesaja çevirir. */
fun Throwable.toUserFriendlyMessage(): String = when (this) {
    is HttpException -> {
        val rawBody = runCatching { response()?.errorBody()?.string() }.getOrNull()
        val apiError = rawBody?.let { body ->
            runCatching {
                ApiClient.json.decodeFromString(
                    com.foodlabelanalyzer.app.data.model.ApiErrorResponse.serializer(),
                    body
                )
            }.getOrNull()
        }
        when {
            apiError != null && !apiError.detail.isNullOrBlank() ->
                "${apiError.message} (${apiError.detail})"
            apiError != null -> apiError.message
            else -> "Sunucu hatası (HTTP ${code()})."
        }
    }
    is SocketTimeoutException ->
        "İstek zaman aşımına uğradı. Sunucu yoğun olabilir; lütfen tekrar deneyin."
    is IOException ->
        "Backend sunucusuna bağlanılamadı. Sunucunun çalıştığından ve API adresinin doğru olduğundan emin olun."
    else -> message?.takeIf { it.isNotBlank() } ?: "Beklenmeyen bir hata oluştu."
}
