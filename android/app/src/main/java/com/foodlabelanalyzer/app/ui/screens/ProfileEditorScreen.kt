package com.foodlabelanalyzer.app.ui.screens

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.ExperimentalLayoutApi
import androidx.compose.foundation.layout.FlowRow
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.outlined.Check
import androidx.compose.material.icons.outlined.DeleteOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.FilterChip
import androidx.compose.material3.FilterChipDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Scaffold
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardCapitalization
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.foodlabelanalyzer.app.data.local.ProfileOption
import com.foodlabelanalyzer.app.data.local.ProfileOptions
import com.foodlabelanalyzer.app.data.local.UserProfile
import com.foodlabelanalyzer.app.ui.components.AppHeader
import com.foodlabelanalyzer.app.ui.components.PrimaryActionButton
import com.foodlabelanalyzer.app.ui.components.SectionHeading
import com.foodlabelanalyzer.app.ui.theme.DangerRed

/** Yeni profil oluşturma veya mevcut profili düzenleme ekranı. */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun ProfileEditorScreen(
    existingProfile: UserProfile?,
    defaultColorIndex: Int,
    onSave: (UserProfile) -> Unit,
    onDelete: ((String) -> Unit)? = null,
    onBack: () -> Unit
) {
    var name by remember(existingProfile?.id) { mutableStateOf(existingProfile?.name.orEmpty()) }
    var ageText by remember(existingProfile?.id) {
        mutableStateOf(existingProfile?.age?.toString().orEmpty())
    }
    var avatarColorIndex by remember(existingProfile?.id) {
        mutableIntStateOf(
            existingProfile?.avatarColorIndex
                ?: (defaultColorIndex % ProfileOptions.avatarPalette.size)
        )
    }
    var selectedConditions by remember(existingProfile?.id) {
        mutableStateOf(existingProfile?.healthConditions?.toSet().orEmpty())
    }
    var selectedGoal by remember(existingProfile?.id) {
        mutableStateOf(existingProfile?.goal ?: "balanced")
    }
    var selectedPreferences by remember(existingProfile?.id) {
        mutableStateOf(existingProfile?.preferences?.toSet().orEmpty())
    }
    var selectedAllergies by remember(existingProfile?.id) {
        mutableStateOf(existingProfile?.allergies?.toSet().orEmpty())
    }
    var nameError by remember { mutableStateOf(false) }
    var showDeleteDialog by remember { mutableStateOf(false) }

    val previewInitials = remember(name) {
        val parts = name.trim().split(Regex("\\s+")).filter { it.isNotBlank() }
        when {
            parts.isEmpty() -> "?"
            parts.size == 1 -> parts[0].take(1).uppercase()
            else -> (parts[0].take(1) + parts[1].take(1)).uppercase()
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
            AppHeader(
                title = if (existingProfile == null) "Yeni Profil" else "Profili Düzenle",
                onBack = onBack
            )

            Column(
                modifier = Modifier
                    .weight(1f)
                    .verticalScroll(rememberScrollState())
                    .padding(horizontal = 20.dp)
            ) {
                Spacer(modifier = Modifier.height(8.dp))

                // Canlı avatar önizlemesi ve renk seçici
                Column(
                    modifier = Modifier.fillMaxWidth(),
                    horizontalAlignment = Alignment.CenterHorizontally
                ) {
                    Box(
                        modifier = Modifier
                            .size(84.dp)
                            .clip(RoundedCornerShape(24.dp))
                            .background(ProfileOptions.avatarColor(avatarColorIndex)),
                        contentAlignment = Alignment.Center
                    ) {
                        Text(
                            text = previewInitials,
                            style = MaterialTheme.typography.headlineMedium.copy(
                                fontSize = 32.sp,
                                fontWeight = FontWeight.Bold
                            ),
                            color = Color.White
                        )
                    }
                    Spacer(modifier = Modifier.height(12.dp))
                    Row(
                        horizontalArrangement = Arrangement.spacedBy(10.dp),
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        ProfileOptions.avatarPalette.forEachIndexed { idx, color ->
                            val selected = idx == avatarColorIndex
                            Box(
                                modifier = Modifier
                                    .size(32.dp)
                                    .clip(CircleShape)
                                    .background(color)
                                    .then(
                                        if (selected) {
                                            Modifier.border(
                                                2.5.dp,
                                                MaterialTheme.colorScheme.onSurface,
                                                CircleShape
                                            )
                                        } else {
                                            Modifier
                                        }
                                    )
                                    .clickable { avatarColorIndex = idx },
                                contentAlignment = Alignment.Center
                            ) {
                                if (selected) {
                                    Icon(
                                        imageVector = Icons.Outlined.Check,
                                        contentDescription = null,
                                        tint = Color.White,
                                        modifier = Modifier.size(16.dp)
                                    )
                                }
                            }
                        }
                    }
                }

                Spacer(modifier = Modifier.height(18.dp))
                OutlinedTextField(
                    value = name,
                    onValueChange = {
                        name = it
                        if (nameError && it.isNotBlank()) nameError = false
                    },
                    label = { Text("Ad Soyad *") },
                    placeholder = { Text("Örn. Ali Yılmaz") },
                    isError = nameError,
                    supportingText = if (nameError) {
                        { Text("Lütfen en az bir ad girin.") }
                    } else null,
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(
                        capitalization = KeyboardCapitalization.Words
                    ),
                    modifier = Modifier.fillMaxWidth()
                )
                Spacer(modifier = Modifier.height(10.dp))
                OutlinedTextField(
                    value = ageText,
                    onValueChange = { input ->
                        ageText = input.filter { it.isDigit() }.take(3)
                    },
                    label = { Text("Yaş (opsiyonel)") },
                    placeholder = { Text("Örn. 23") },
                    singleLine = true,
                    keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number),
                    modifier = Modifier.fillMaxWidth()
                )

                SectionHeading(text = "Sağlık Durumları")
                Text(
                    text = "Varsa ilgili sağlık hassasiyetlerini seç; analizde öncelikli olarak kontrol edilir.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(8.dp))
                MultiSelectChipGroup(
                    options = ProfileOptions.healthConditions,
                    selectedIds = selectedConditions,
                    onToggle = { id ->
                        selectedConditions = if (id in selectedConditions) {
                            selectedConditions - id
                        } else {
                            selectedConditions + id
                        }
                    }
                )

                SectionHeading(text = "Beslenme Hedefi")
                Text(
                    text = "Protein, şeker, kalori ve porsiyon bilgilerini bu hedefe göre yorumlarız.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(8.dp))
                FlowRow(
                    horizontalArrangement = Arrangement.spacedBy(8.dp),
                    verticalArrangement = Arrangement.spacedBy(6.dp)
                ) {
                    ProfileOptions.goals.forEach { option ->
                        val isSelected = selectedGoal == option.id
                        FilterChip(
                            selected = isSelected,
                            onClick = { selectedGoal = option.id },
                            label = { Text(option.labelTr) },
                            colors = FilterChipDefaults.filterChipColors(
                                selectedContainerColor = MaterialTheme.colorScheme.primary,
                                selectedLabelColor = MaterialTheme.colorScheme.onPrimary
                            )
                        )
                    }
                }

                SectionHeading(text = "Besin Tercihleri")
                Text(
                    text = "Öncelik verdiğin besin kriterlerini seç; TGK sınırlarına göre öne çıkaralım.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(8.dp))
                MultiSelectChipGroup(
                    options = ProfileOptions.preferences,
                    selectedIds = selectedPreferences,
                    onToggle = { id ->
                        selectedPreferences = if (id in selectedPreferences) {
                            selectedPreferences - id
                        } else {
                            selectedPreferences + id
                        }
                    }
                )

                SectionHeading(text = "Alerji ve İntolerans")
                Text(
                    text = "İçindekiler listesinde veya 'eser miktarda' uyarısında eşleşme olduğunda seni uyarır.",
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant
                )
                Spacer(modifier = Modifier.height(8.dp))
                MultiSelectChipGroup(
                    options = ProfileOptions.allergies,
                    selectedIds = selectedAllergies,
                    onToggle = { id ->
                        selectedAllergies = if (id in selectedAllergies) {
                            selectedAllergies - id
                        } else {
                            selectedAllergies + id
                        }
                    }
                )

                Spacer(modifier = Modifier.height(24.dp))
                PrimaryActionButton(
                    text = if (existingProfile == null) "Profili Kaydet ve Başla" else "Değişiklikleri Kaydet",
                    onClick = {
                        val trimmed = name.trim()
                        if (trimmed.isEmpty()) {
                            nameError = true
                            return@PrimaryActionButton
                        }
                        val parsedAge = ageText.toIntOrNull()?.takeIf { it in 1..120 }
                        val saved = UserProfile(
                            id = existingProfile?.id ?: java.util.UUID.randomUUID().toString(),
                            name = trimmed,
                            age = parsedAge,
                            avatarColorIndex = avatarColorIndex,
                            healthConditions = ProfileOptions.healthConditions
                                .map { it.id }
                                .filter { it in selectedConditions },
                            goal = selectedGoal,
                            preferences = ProfileOptions.preferences
                                .map { it.id }
                                .filter { it in selectedPreferences },
                            allergies = ProfileOptions.allergies
                                .map { it.id }
                                .filter { it in selectedAllergies }
                        )
                        onSave(saved)
                    },
                    icon = Icons.Outlined.Check
                )

                if (existingProfile != null && onDelete != null) {
                    Spacer(modifier = Modifier.height(10.dp))
                    OutlinedButton(
                        onClick = { showDeleteDialog = true },
                        border = BorderStroke(1.dp, DangerRed),
                        shape = RoundedCornerShape(12.dp),
                        modifier = Modifier
                            .fillMaxWidth()
                            .height(48.dp)
                    ) {
                        Icon(
                            imageVector = Icons.Outlined.DeleteOutline,
                            contentDescription = null,
                            tint = DangerRed
                        )
                        Spacer(modifier = Modifier.size(8.dp))
                        Text(text = "Profili Sil", color = DangerRed)
                    }
                }

                Spacer(modifier = Modifier.height(28.dp))
            }
        }
    }

    if (showDeleteDialog && existingProfile != null && onDelete != null) {
        AlertDialog(
            onDismissRequest = { showDeleteDialog = false },
            title = { Text("Profil silinsin mi?") },
            text = { Text("${existingProfile.name} profili cihazdan kalıcı olarak silinecek.") },
            confirmButton = {
                TextButton(
                    onClick = {
                        showDeleteDialog = false
                        onDelete(existingProfile.id)
                    }
                ) {
                    Text("Sil", color = DangerRed)
                }
            },
            dismissButton = {
                TextButton(onClick = { showDeleteDialog = false }) {
                    Text("Vazgeç")
                }
            }
        )
    }
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun MultiSelectChipGroup(
    options: List<ProfileOption>,
    selectedIds: Set<String>,
    onToggle: (String) -> Unit
) {
    FlowRow(
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalArrangement = Arrangement.spacedBy(6.dp)
    ) {
        options.forEach { option ->
            val isSelected = option.id in selectedIds
            FilterChip(
                selected = isSelected,
                onClick = { onToggle(option.id) },
                label = { Text(option.labelTr) },
                colors = FilterChipDefaults.filterChipColors(
                    selectedContainerColor = MaterialTheme.colorScheme.primary,
                    selectedLabelColor = MaterialTheme.colorScheme.onPrimary
                )
            )
        }
    }
}
