package com.foodlabelanalyzer.app.ui

import android.content.Context
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.ViewModel
import androidx.lifecycle.viewModelScope
import com.foodlabelanalyzer.app.data.local.UserProfile
import com.foodlabelanalyzer.app.data.local.UserProfileStore
import com.foodlabelanalyzer.app.data.model.AnalyzeRequest
import com.foodlabelanalyzer.app.data.model.AnalyzeResponse
import com.foodlabelanalyzer.app.data.model.CategoryInfo
import com.foodlabelanalyzer.app.data.model.OcrExtractResponse
import com.foodlabelanalyzer.app.data.model.ParsedLabelData
import com.foodlabelanalyzer.app.data.remote.ApiClient
import com.foodlabelanalyzer.app.data.remote.FoodLabelApi
import com.foodlabelanalyzer.app.data.remote.buildImagePart
import com.foodlabelanalyzer.app.data.remote.toUserFriendlyMessage
import java.io.File
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.launch

enum class ImageSlot {
    INGREDIENTS,
    NUTRITION
}

data class AppUiState(
    val profiles: List<UserProfile> = emptyList(),
    val activeProfile: UserProfile? = null,
    val ingredientsImage: File? = null,
    val nutritionImage: File? = null,
    val categories: List<CategoryInfo> = emptyList(),
    val categoriesLoading: Boolean = false,
    val isLoading: Boolean = false,
    val errorMessage: String? = null,
    val ocrDraft: OcrExtractResponse? = null,
    val analysisResponse: AnalyzeResponse? = null
)

/** Uygulama ekranları arasındaki görsel, OCR ve analiz durumunu yönetir. */
class AppViewModel(
    private val api: FoodLabelApi = ApiClient.api
) : ViewModel() {

    var uiState by mutableStateOf(AppUiState())
        private set

    private var profileStore: UserProfileStore? = null
    private var currentJob: Job? = null
    private var lastOperation: Operation? = null
    private var lastAnalyzeParsed: ParsedLabelData? = null
    private var lastAnalyzeCategoryId: String? = null

    private enum class Operation { OCR, ANALYZE }

    init {
        loadCategories()
    }

    /** Cihazda kayıtlı kullanıcı profillerini yerel depodan yükler. */
    fun initProfileStore(context: Context) {
        if (profileStore != null) return
        val store = UserProfileStore(context)
        profileStore = store
        val savedProfiles = store.loadProfiles()
        val savedActiveId = store.loadActiveProfileId()
        val active = savedProfiles.firstOrNull { it.id == savedActiveId }
        uiState = uiState.copy(
            profiles = savedProfiles,
            activeProfile = active
        )
    }

    fun selectProfile(profile: UserProfile?) {
        profileStore?.saveActiveProfileId(profile?.id)
        uiState = uiState.copy(activeProfile = profile)
    }

    fun saveProfile(profile: UserProfile, selectAfterSave: Boolean = true) {
        val current = uiState.profiles.toMutableList()
        val existingIndex = current.indexOfFirst { it.id == profile.id }
        if (existingIndex >= 0) {
            current[existingIndex] = profile
        } else {
            current.add(profile)
        }
        profileStore?.saveProfiles(current)
        val nextActive = when {
            selectAfterSave -> profile
            uiState.activeProfile?.id == profile.id -> profile
            else -> uiState.activeProfile
        }
        profileStore?.saveActiveProfileId(nextActive?.id)
        uiState = uiState.copy(
            profiles = current,
            activeProfile = nextActive
        )
    }

    fun deleteProfile(profileId: String) {
        val updated = uiState.profiles.filterNot { it.id == profileId }
        profileStore?.saveProfiles(updated)
        val nextActive = if (uiState.activeProfile?.id == profileId) {
            null
        } else {
            uiState.activeProfile
        }
        profileStore?.saveActiveProfileId(nextActive?.id)
        uiState = uiState.copy(
            profiles = updated,
            activeProfile = nextActive
        )
    }

    fun findProfileById(profileId: String): UserProfile? =
        uiState.profiles.firstOrNull { it.id == profileId }

    fun loadCategories() {
        if (uiState.categoriesLoading) return
        uiState = uiState.copy(categoriesLoading = true)
        viewModelScope.launch {
            try {
                val response = api.getCategories()
                uiState = uiState.copy(
                    categories = response.categories,
                    categoriesLoading = false
                )
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (_: Exception) {
                // Kategoriler yüklenemezse akış engellenmez; otomatik değerlendirme kullanılabilir.
                uiState = uiState.copy(categoriesLoading = false)
            }
        }
    }

    fun setImage(slot: ImageSlot, file: File) {
        uiState = when (slot) {
            ImageSlot.INGREDIENTS -> uiState.copy(
                ingredientsImage = file,
                errorMessage = null
            )
            ImageSlot.NUTRITION -> uiState.copy(
                nutritionImage = file,
                errorMessage = null
            )
        }
    }

    fun removeImage(slot: ImageSlot) {
        uiState = when (slot) {
            ImageSlot.INGREDIENTS -> uiState.copy(ingredientsImage = null)
            ImageSlot.NUTRITION -> uiState.copy(nutritionImage = null)
        }
    }

    fun clearError() {
        uiState = uiState.copy(errorMessage = null)
    }

    fun showLocalError(message: String) {
        uiState = uiState.copy(errorMessage = message)
    }

    fun resetWorkspace() {
        currentJob?.cancel()
        lastOperation = null
        lastAnalyzeParsed = null
        lastAnalyzeCategoryId = null
        uiState = uiState.copy(
            ingredientsImage = null,
            nutritionImage = null,
            isLoading = false,
            errorMessage = null,
            ocrDraft = null,
            analysisResponse = null
        )
    }

    fun extractOcr() {
        val ingredients = uiState.ingredientsImage
        val nutrition = uiState.nutritionImage
        if (ingredients == null && nutrition == null) {
            uiState = uiState.copy(
                errorMessage = "En az bir etiket fotoğrafı seçmelisiniz."
            )
            return
        }

        currentJob?.cancel()
        lastOperation = Operation.OCR
        lastAnalyzeParsed = null
        lastAnalyzeCategoryId = null
        uiState = uiState.copy(
            isLoading = true,
            errorMessage = null,
            ocrDraft = null,
            analysisResponse = null
        )

        currentJob = viewModelScope.launch {
            try {
                val response = api.extractOcr(
                    ingredientsImage = ingredients?.let {
                        buildImagePart("ingredients_image", it)
                    },
                    nutritionImage = nutrition?.let {
                        buildImagePart("nutrition_image", it)
                    }
                )
                uiState = uiState.copy(isLoading = false, ocrDraft = response)
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (exception: Exception) {
                uiState = uiState.copy(
                    isLoading = false,
                    errorMessage = exception.toUserFriendlyMessage()
                )
            }
        }
    }

    fun analyze(parsed: ParsedLabelData, categoryId: String?) {
        currentJob?.cancel()
        lastOperation = Operation.ANALYZE
        lastAnalyzeParsed = parsed
        lastAnalyzeCategoryId = categoryId
        uiState = uiState.copy(
            isLoading = true,
            errorMessage = null,
            analysisResponse = null
        )

        currentJob = viewModelScope.launch {
            try {
                val response = api.analyzeLabel(
                    AnalyzeRequest(
                        parsedLabel = parsed,
                        categoryId = categoryId,
                        userProfile = uiState.activeProfile?.toApiRequest()
                    )
                )
                uiState = uiState.copy(
                    isLoading = false,
                    analysisResponse = response
                )
            } catch (cancel: CancellationException) {
                throw cancel
            } catch (exception: Exception) {
                uiState = uiState.copy(
                    isLoading = false,
                    errorMessage = exception.toUserFriendlyMessage()
                )
            }
        }
    }

    fun retryOperation() {
        when (lastOperation) {
            Operation.OCR -> extractOcr()
            Operation.ANALYZE -> {
                val parsed = lastAnalyzeParsed
                if (parsed != null) {
                    analyze(parsed, lastAnalyzeCategoryId)
                }
            }
            null -> Unit
        }
    }

    fun cancelOperation() {
        currentJob?.cancel()
        currentJob = null
        uiState = uiState.copy(isLoading = false, errorMessage = null)
    }
}
