package com.foodlabelanalyzer.app.ui.theme

import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable

private val LightColorScheme = lightColorScheme(
    primary = ForestGreen,
    onPrimary = PureWhite,
    primaryContainer = SageGreen,
    onPrimaryContainer = InkDark,
    secondary = SageGreen,
    onSecondary = InkDark,
    secondaryContainer = SoftSageSurface,
    onSecondaryContainer = InkDark,
    tertiary = SoftOrange,
    onTertiary = InkDark,
    tertiaryContainer = SoftOrangeSurface,
    onTertiaryContainer = InkDark,
    background = OffWhite,
    onBackground = InkDark,
    surface = OffWhite,
    onSurface = InkDark,
    surfaceVariant = SoftSageSurface,
    onSurfaceVariant = InkMuted,
    outline = SubtleBorder
)

@Composable
fun FoodLabelAnalyzerTheme(
    content: @Composable () -> Unit
) {
    MaterialTheme(
        colorScheme = LightColorScheme,
        typography = AppTypography,
        content = content
    )
}
