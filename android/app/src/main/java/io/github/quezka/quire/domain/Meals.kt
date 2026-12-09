package io.github.quezka.quire.domain

import java.time.LocalDate

/** A planned meal (synced kind `meal`, = desktop domain/meals.py). */
data class Meal(
    val uid: String,
    val day: LocalDate,
    val slot: String,
    val title: String,
    val ingredients: String = "",
    val prepDay: LocalDate? = null,
    /** kcal, protein, carbs, fat (g); null = not counted (desktop 0.58+) */
    val kcal: Double? = null,
    val protein: Double? = null,
    val carbs: Double? = null,
    val fat: Double? = null,
)

object Meals {
    val SLOTS = listOf("breakfast", "lunch", "dinner", "snack")

    fun ingredientLines(text: String) = text.lines().map { it.trim().trimStart('-', '*', '•').trim() }.filter { it.isNotEmpty() }

    /** Every ingredient once (case ignored, first spelling kept) + how many meals need it; day then slot order. */
    fun shoppingList(meals: List<Meal>): List<Pair<String, Int>> {
        val seen = LinkedHashMap<String, Pair<String, Int>>()
        for (m in meals.sortedWith(compareBy({ it.day }, { SLOTS.indexOf(it.slot).let { i -> if (i < 0) 9 else i } }))) {
            for (item in ingredientLines(m.ingredients)) {
                val key = item.lowercase().split(Regex("\\s+")).joinToString(" ")
                seen[key] = seen[key]?.let { it.first to it.second + 1 } ?: (item to 1)
            }
        }
        return seen.values.toList()
    }

    fun weekStart(day: LocalDate): LocalDate = day.minusDays((day.dayOfWeek.value - 1).toLong())
}
