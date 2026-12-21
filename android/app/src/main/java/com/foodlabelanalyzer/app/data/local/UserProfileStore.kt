package com.foodlabelanalyzer.app.data.local

import android.content.Context
import androidx.compose.ui.graphics.Color
import com.foodlabelanalyzer.app.data.model.UserProfileRequest
import java.util.UUID
import kotlinx.serialization.Serializable
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json

@Serializable
data class UserProfile(
    val id: String = UUID.randomUUID().toString(),
    val name: String,
    val age: Int? = null,
    val avatarColorIndex: Int = 0,
    val healthConditions: List<String> = emptyList(),
    val goal: String = "balanced",
    val preferences: List<String> = emptyList(),
    val allergies: List<String> = emptyList()
) {
    /** İlk isimden selamlama için kısa ad çıkarır ("Ali Yılmaz" -> "Ali"). */
    fun firstName(): String = name.trim().substringBefore(" ").ifBlank { name.trim() }

    /** Avatar dairesi için 1-2 harfli baş harf üretir. */
    fun initials(): String {
        val parts = name.trim().split(Regex("\\s+")).filter { it.isNotBlank() }
        return when {
            parts.isEmpty() -> "?"
            parts.size == 1 -> parts[0].take(1).uppercase()
            else -> (parts[0].take(1) + parts[1].take(1)).uppercase()
        }
    }

    /** Profil kartlarında gösterilecek kısa Türkçe etiket özetleri. */
    fun summaryTags(maxItems: Int = 3): List<String> {
        val tags = mutableListOf<String>()
        healthConditions.forEach { id ->
            ProfileOptions.labelFor(ProfileOptions.healthConditions, id)?.let { tags.add(it) }
        }
        if (goal != "balanced") {
            ProfileOptions.labelFor(ProfileOptions.goals, goal)?.let { tags.add(it) }
        }
        allergies.forEach { id ->
            ProfileOptions.labelFor(ProfileOptions.allergies, id)?.let { tags.add("$it alerjisi") }
        }
        preferences.forEach { id ->
            ProfileOptions.labelFor(ProfileOptions.preferences, id)?.let { tags.add(it) }
        }
        if (tags.isEmpty()) {
            tags.add("Dengeli Beslenmek")
        }
        return tags.distinct().take(maxItems)
    }

    fun toApiRequest(): UserProfileRequest = UserProfileRequest(
        name = firstName(),
        age = age,
        healthConditions = healthConditions,
        goal = goal,
        preferences = preferences,
        allergies = allergies
    )
}

data class ProfileOption(
    val id: String,
    val labelTr: String
)

/** Profil oluşturma ve gösterimde kullanılan sabit seçenek listeleri ve avatar paleti. */
object ProfileOptions {
    val healthConditions: List<ProfileOption> = listOf(
        ProfileOption("celiac", "Çölyak"),
        ProfileOption("diabetes", "Diyabet / Şeker"),
        ProfileOption("hypertension", "Hipertansiyon"),
        ProfileOption("heart_cholesterol", "Kalp / Kolesterol")
    )

    val goals: List<ProfileOption> = listOf(
        ProfileOption("balanced", "Dengeli Beslenmek"),
        ProfileOption("lose_weight", "Kilo Vermek"),
        ProfileOption("gain_weight", "Kilo Almak"),
        ProfileOption("build_muscle", "Kas Geliştirmek")
    )

    val preferences: List<ProfileOption> = listOf(
        ProfileOption("high_protein", "Yüksek Protein"),
        ProfileOption("low_sugar", "Düşük Şeker"),
        ProfileOption("low_salt", "Düşük Tuz"),
        ProfileOption("low_fat", "Düşük Yağ"),
        ProfileOption("high_fiber", "Yüksek Lif")
    )

    val allergies: List<ProfileOption> = listOf(
        ProfileOption("gluten", "Gluten"),
        ProfileOption("lactose", "Laktoz"),
        ProfileOption("milk_protein", "Süt Proteini"),
        ProfileOption("peanut", "Yer Fıstığı"),
        ProfileOption("tree_nuts", "Kuruyemiş")
    )

    val avatarPalette: List<Color> = listOf(
        Color(0xFF244C3B), // Orman Yeşili
        Color(0xFFC86D3B), // Sıcak Terrakota
        Color(0xFF2B6777), // Derin Petrol
        Color(0xFF7A3E65), // Mürdüm
        Color(0xFF3A5A8C), // Lacivert
        Color(0xFF7C8B3E)  // Zeytin Yeşili
    )

    fun avatarColor(index: Int): Color =
        avatarPalette[index.coerceIn(0, avatarPalette.lastIndex)]

    fun labelFor(options: List<ProfileOption>, id: String): String? =
        options.firstOrNull { it.id == id }?.labelTr
}

/** Kullanıcı profillerini cihazda kalıcı (offline) olarak SharedPreferences içinde saklar. */
class UserProfileStore(context: Context) {

    private val prefs = context.applicationContext.getSharedPreferences(
        PREFS_NAME,
        Context.MODE_PRIVATE
    )

    private val json = Json {
        ignoreUnknownKeys = true
        encodeDefaults = true
    }

    fun loadProfiles(): List<UserProfile> {
        val raw = prefs.getString(KEY_PROFILES, null) ?: return emptyList()
        return runCatching {
            json.decodeFromString(ListSerializer(UserProfile.serializer()), raw)
        }.getOrDefault(emptyList())
    }

    fun saveProfiles(profiles: List<UserProfile>) {
        val encoded = json.encodeToString(ListSerializer(UserProfile.serializer()), profiles)
        prefs.edit().putString(KEY_PROFILES, encoded).apply()
    }

    fun loadActiveProfileId(): String? = prefs.getString(KEY_ACTIVE_PROFILE_ID, null)

    fun saveActiveProfileId(profileId: String?) {
        val editor = prefs.edit()
        if (profileId == null) {
            editor.remove(KEY_ACTIVE_PROFILE_ID)
        } else {
            editor.putString(KEY_ACTIVE_PROFILE_ID, profileId)
        }
        editor.apply()
    }

    companion object {
        private const val PREFS_NAME = "neyiyorum_user_profiles"
        private const val KEY_PROFILES = "profiles_json"
        private const val KEY_ACTIVE_PROFILE_ID = "active_profile_id"
    }
}
