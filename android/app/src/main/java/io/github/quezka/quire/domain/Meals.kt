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

/** kcal + grams of protein, carbs, fat (= desktop domain/meals.rs `Macros`) */
data class Macros(val kcal: Double = 0.0, val protein: Double = 0.0, val carbs: Double = 0.0, val fat: Double = 0.0) {
    fun forGrams(grams: Double) = Macros(kcal * grams / 100, protein * grams / 100, carbs * grams / 100, fat * grams / 100)
    operator fun plus(o: Macros) = Macros(kcal + o.kcal, protein + o.protein, carbs + o.carbs, fat + o.fat)
    fun rounded(): Macros {
        fun r(v: Double) = Math.round(v * 10) / 10.0
        return Macros(Math.round(kcal).toDouble(), r(protein), r(carbs), r(fat))
    }
}

/** a food per 100 g ; kept on this phone (recent + favourites), from open food facts or typed */
data class Food(val name: String, val brand: String = "", val barcode: String = "", val per100g: Macros,
                val servingG: Double? = null, val favourite: Boolean = false) {
    fun label() = if (brand.isBlank()) name else "$name · $brand"
}

enum class Aim { LOSE, KEEP, GAIN }

/** mifflin-st jeor x activity ; lose -400 | gain +300 ; >= 1200 kcal (= desktop `Body`) */
data class Body(val weightKg: Double, val heightCm: Double, val age: Int, val male: Boolean, val activity: Double, val aim: Aim) {
    fun dailyKcal(): Double {
        val bmr = 10 * weightKg + 6.25 * heightCm - 5 * age + if (male) 5.0 else -161.0
        val adjust = when (aim) { Aim.LOSE -> -400.0; Aim.KEEP -> 0.0; Aim.GAIN -> 300.0 }
        return Math.round(maxOf(bmr * activity + adjust, 1200.0)).toDouble()
    }
    fun goal() = Nutrition.goalFor(dailyKcal(), weightKg * if (aim == Aim.LOSE) 1.6 else 1.2)
}

object Nutrition {
    /** fat 30 % of kcal, carbs = rest */
    fun goalFor(kcal: Double, protein: Double): Macros {
        val fat = Math.round(kcal * 0.30 / 9).toDouble()
        val carbs = Math.round(maxOf((kcal - protein * 4 - fat * 9) / 4, 0.0)).toDouble()
        return Macros(kcal, Math.round(protein).toDouble(), carbs, fat)
    }

    fun totals(meals: List<Meal>) = meals.fold(Macros()) { t, m ->
        t + Macros(m.kcal ?: 0.0, m.protein ?: 0.0, m.carbs ?: 0.0, m.fat ?: 0.0)
    }
}
