package com.foodlabelanalyzer.app.data.remote

import com.foodlabelanalyzer.app.data.model.AnalyzeFromImagesResponse
import com.foodlabelanalyzer.app.data.model.AnalyzeRequest
import com.foodlabelanalyzer.app.data.model.AnalyzeResponse
import com.foodlabelanalyzer.app.data.model.CategoryListResponse
import com.foodlabelanalyzer.app.data.model.OcrExtractResponse
import okhttp3.MultipartBody
import retrofit2.http.Body
import retrofit2.http.GET
import retrofit2.http.Multipart
import retrofit2.http.POST
import retrofit2.http.Part

/** FastAPI backend v1 uç noktalarının Retrofit tanımı. */
interface FoodLabelApi {

    @GET("categories")
    suspend fun getCategories(): CategoryListResponse

    @Multipart
    @POST("ocr/extract")
    suspend fun extractOcr(
        @Part ingredientsImage: MultipartBody.Part?,
        @Part nutritionImage: MultipartBody.Part?
    ): OcrExtractResponse

    @POST("analyze")
    suspend fun analyzeLabel(@Body request: AnalyzeRequest): AnalyzeResponse

    @POST("system/shutdown")
    fun shutdownBackend(): retrofit2.Call<okhttp3.ResponseBody>

    @Multipart
    @POST("analyze/from-images")
    suspend fun analyzeFromImages(
        @Part ingredientsImage: MultipartBody.Part?,
        @Part nutritionImage: MultipartBody.Part?,
        @Part("category_id") categoryId: okhttp3.RequestBody?
    ): AnalyzeFromImagesResponse
}
