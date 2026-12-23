package com.foodlabelanalyzer.app.data.local

import android.content.Context
import com.foodlabelanalyzer.app.data.model.AnalyzeResponse
import com.foodlabelanalyzer.app.data.remote.ApiClient
import java.util.UUID
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer

/** Kullanıcının aktif profiline kaydettiği ürün analizi kaydı. */
@Serializable
data class SavedProduct(
    val id: String = UUID.randomUUID().toString(),
    @SerialName("profile_key") val profileKey: String,
    val name: String,
    @SerialName("saved_at_millis") val savedAtMillis: Long = System.currentTimeMillis(),
    @SerialName("analysis_response") val analysisResponse: AnalyzeResponse
)

/** Profil bazlı kaydedilen ürünleri cihazda SharedPreferences + JSON olarak saklar. */
class SavedProductStore(context: Context) {

    private val prefs = context.applicationContext.getSharedPreferences(
        PREFS_NAME,
        Context.MODE_PRIVATE
    )

    fun loadAll(): List<SavedProduct> {
        val raw = prefs.getString(KEY_SAVED_PRODUCTS, null) ?: return emptyList()
        return runCatching {
            ApiClient.json.decodeFromString(ListSerializer(SavedProduct.serializer()), raw)
        }.getOrDefault(emptyList())
    }

    fun loadForProfile(profileId: String?): List<SavedProduct> {
        val key = profileKeyFor(profileId)
        return loadAll()
            .filter { it.profileKey == key }
            .sortedByDescending { it.savedAtMillis }
    }

    fun saveProduct(product: SavedProduct): List<SavedProduct> {
        val updated = listOf(product) + loadAll().filterNot { it.id == product.id }
        persist(updated)
        return updated
            .filter { it.profileKey == product.profileKey }
            .sortedByDescending { it.savedAtMillis }
    }

    fun deleteProduct(productId: String, activeProfileId: String?): List<SavedProduct> {
        val updated = loadAll().filterNot { it.id == productId }
        persist(updated)
        val key = profileKeyFor(activeProfileId)
        return updated
            .filter { it.profileKey == key }
            .sortedByDescending { it.savedAtMillis }
    }

    fun deleteAllForProfile(profileId: String) {
        val key = profileKeyFor(profileId)
        val updated = loadAll().filterNot { it.profileKey == key }
        persist(updated)
    }

    private fun persist(items: List<SavedProduct>) {
        val encoded = ApiClient.json.encodeToString(ListSerializer(SavedProduct.serializer()), items)
        prefs.edit().putString(KEY_SAVED_PRODUCTS, encoded).apply()
    }

    companion object {
        private const val PREFS_NAME = "yenirmi_saved_products"
        private const val KEY_SAVED_PRODUCTS = "saved_products_json"
        const val GUEST_PROFILE_KEY = "__guest__"

        fun profileKeyFor(profileId: String?): String = profileId ?: GUEST_PROFILE_KEY
    }
}
