package com.foodlabelanalyzer.app.util

import com.foodlabelanalyzer.app.data.model.AdditiveMention
import com.foodlabelanalyzer.app.data.model.NutritionFacts
import com.foodlabelanalyzer.app.data.model.NutritionValue
import java.math.BigDecimal
import java.math.RoundingMode
import java.util.Locale

private val E_CODE_PATTERN = Regex(
    """\bE[\s\-]?([1-9]\d{2,3}[a-zA-Z]?)\b(?!\s*(?:g|gr|mg|ml|kcal|kj)\b)""",
    RegexOption.IGNORE_CASE
)

/** İçindekiler metnindeki E-kodlarını backend ile aynı mantıkla çıkarır. */
fun extractAdditiveMentions(text: String): List<AdditiveMention> {
    if (text.isBlank()) return emptyList()
    val seen = mutableSetOf<String>()
    val result = mutableListOf<AdditiveMention>()

    E_CODE_PATTERN.findAll(text).forEach { match ->
        val suffix = match.groupValues[1]
        val normalized = if (suffix.last().isLetter()) {
            "E${suffix.dropLast(1)}${suffix.last().lowercase()}"
        } else {
            "E$suffix"
        }
        if (seen.add(normalized)) {
            result += AdditiveMention(code = normalized, rawText = match.value.trim())
        }
    }
    return result
}

/** Parantez içindeki virgülleri koruyarak içindekiler listesini ayırır. */
fun splitIngredientsRespectingParens(rawBlock: String): List<String> {
    if (rawBlock.isBlank()) return emptyList()

    val items = mutableListOf<String>()
    val current = StringBuilder()
    var depth = 0

    for (char in rawBlock) {
        when {
            char == '(' || char == '[' -> {
                depth += 1
                current.append(char)
            }
            char == ')' || char == ']' -> {
                depth = (depth - 1).coerceAtLeast(0)
                current.append(char)
            }
            (char == ',' || char == ';') && depth == 0 -> {
                val candidate = current.toString().trim(' ', '.')
                if (candidate.isNotEmpty()) items += candidate
                current.clear()
            }
            else -> current.append(char)
        }
    }

    val tail = current.toString().trim(' ', '.')
    if (tail.isNotEmpty()) items += tail
    return items
}

/** Kullanıcının sayı alanına yazdığı değeri (virgül veya nokta ondalık) sayıya çevirir. */
fun parseDecimalInput(input: String): Double? {
    val normalized = input.trim().replace(',', '.')
    if (normalized.isEmpty()) return null
    return normalized.toDoubleOrNull()
}

/** Sayısal değeri düzenleme alanında okunaklı biçimde gösterir. */
fun formatDecimalInput(value: Double?): String {
    if (value == null) return ""
    return BigDecimal.valueOf(value)
        .stripTrailingZeros()
        .toPlainString()
        .replace('.', ',')
}

fun formatReadableNumber(value: Double?): String {
    if (value == null) return "-"
    val formatted = BigDecimal.valueOf(value)
        .setScale(2, RoundingMode.HALF_UP)
        .stripTrailingZeros()
        .toPlainString()
    return formatted.replace('.', ',')
}

fun roundToTwoDecimals(value: Double): Double =
    BigDecimal.valueOf(value).setScale(2, RoundingMode.HALF_UP).toDouble()

private fun scaleValue(item: NutritionValue?, factor: Double): NutritionValue? {
    val value = item?.value ?: return null
    return item.copy(value = roundToTwoDecimals(value * factor), isDerived = true)
}

/** Porsiyon bazlı besin değerlerinden backend ile aynı şekilde 100 g/ml görünümü üretir. */
fun normalizePortionTo100(facts: NutritionFacts): NutritionFacts? {
    if (facts.referenceBasis != "per_portion") return null
    val portionSize = facts.portionSizeValue ?: return null
    val portionUnit = facts.portionSizeUnit ?: return null
    if (portionSize <= 0.0) return null

    val factor = 100.0 / portionSize
    val targetBasis = if (portionUnit == "ml") "per_100ml" else "per_100g"
    val targetLabel = if (targetBasis == "per_100ml") "100 ml" else "100 g"

    return NutritionFacts(
        referenceBasis = targetBasis,
        referenceLabel = "$targetLabel (porsiyondan hesaplandı)",
        portionSizeValue = facts.portionSizeValue,
        portionSizeUnit = facts.portionSizeUnit,
        energyKcal = scaleValue(facts.energyKcal, factor),
        energyKj = scaleValue(facts.energyKj, factor),
        fatG = scaleValue(facts.fatG, factor),
        saturatedFatG = scaleValue(facts.saturatedFatG, factor),
        carbohydrateG = scaleValue(facts.carbohydrateG, factor),
        sugarG = scaleValue(facts.sugarG, factor),
        fiberG = scaleValue(facts.fiberG, factor),
        proteinG = scaleValue(facts.proteinG, factor),
        saltG = scaleValue(facts.saltG, factor),
        sodiumG = scaleValue(facts.sodiumG, factor)
    )
}

/** Türkçe yerel ayardan bağımsız olarak küçük harfe çevirme yardımcı fonksiyonu. */
fun String.lowercaseInvariant(): String = lowercase(Locale.ROOT)
